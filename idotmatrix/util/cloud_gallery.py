"""
The cloud gallery of the official iDotMatrix app: a list of animations the vendor offers for each screen size.

The API is described in `docs/DEVICE-PROTOCOL.md` ("Cloud gallery of the app"). The functions block while they wait
for the server, call them with `asyncio.to_thread` from async code. The server is not ours: requests are spaced at least
`MIN_REQUEST_INTERVAL_SECONDS` apart, and what was downloaded stays in the cache folder.
"""
import base64
import hashlib
import json
import logging
import random
import re
import string
import threading
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

logging = logging.getLogger(__name__)

API_URL = "https://manage.heaton.com.cn/api/rm/getMaterialUnderCategory"
USER_AGENT = "okhttp/4.12.0"
# the key of the signature and of the encryption, both use the same string
_KEY = b"Jy47rzJAgKMfrcc92PamyyukQqB7wmFu"
_IV = b"0000000000000000"

# the categories of the gallery: the name the server knows and a name to show
CATEGORIES = (("日常", "Daily"), ("节日", "Holidays"), ("表情", "Emoji"), ("创意", "Creative"), ("商业", "Business"))
# the animation sizes that have their own lists, the other screens get the generic one
LIST_SIZES = ((16, 16), (32, 32), (64, 64), (32, 8), (64, 16))
GENERIC_CATEGORY = "iDotMatrix"
PAGE_SIZE = 20
MIN_REQUEST_INTERVAL_SECONDS = 1.0
REQUEST_TIMEOUT_SECONDS = 30
MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024

_request_lock = threading.Lock()
_last_request = 0.0
# one download of a file at a time: a second one waits for the first and then takes its file
_download_locks: dict[Path, threading.Lock] = {}
_download_locks_lock = threading.Lock()


class CloudError(Exception):
    """The gallery could not be read."""


@dataclass(frozen=True)
class CloudItem:
    file_id: int
    url: str
    format: str
    width: int
    height: int
    category: str
    uploaded: str

    @property
    def file_name(self) -> str:
        return f"cloud-{self.file_id}.{self.format}"


@dataclass(frozen=True)
class CloudPage:
    items: list[CloudItem]
    page: int
    total_pages: int
    total_count: int


def category_name(category: str, width: int, height: int) -> str:
    """The name of the list for a category and a screen size."""
    return f"{category}_IDM" if (width, height) in LIST_SIZES else GENERIC_CATEGORY


def _url_encode(text: str) -> str:
    # like Java's URLEncoder, but & = and ? stay
    return urllib.parse.quote_plus(text, safe="&=?")


def _query_string(params: dict[str, str]) -> str:
    return "&".join(f"{key}={value}" for key, value in sorted(params.items()))


def _aes(data: bytes, encrypt: bool) -> bytes:
    cipher = Cipher(algorithms.AES(_KEY), modes.CBC(_IV))
    if encrypt:
        padder = padding.PKCS7(128).padder()
        encryptor = cipher.encryptor()
        return encryptor.update(padder.update(data) + padder.finalize()) + encryptor.finalize()
    decryptor = cipher.decryptor()
    unpadder = padding.PKCS7(128).unpadder()
    return unpadder.update(decryptor.update(data) + decryptor.finalize()) + unpadder.finalize()


def build_request(params: dict[str, str], timestamp: str, nonce: str) -> tuple[str, bytes]:
    """The URL and the body of a list request."""
    signed = dict(params, random=nonce, timestamp=timestamp, app_key=_KEY.decode())
    sign = hashlib.md5(_url_encode(_query_string(signed)).encode()).hexdigest()
    body = base64.b64encode(_aes(_url_encode(_query_string(params)).encode(), True))
    return f"{API_URL}?sign={sign}&timestamp={timestamp}&random={nonce}", body


def parse_response(raw: bytes) -> dict:
    """The data of a list response, or a `CloudError`."""
    try:
        answer = json.loads(_aes(base64.b64decode(raw), False))
    except Exception as e:
        raise CloudError(f"the answer of the server is not readable: {e}") from e
    if answer.get("status") != 0:
        raise CloudError(f"the server says: {answer.get('msg') or answer.get('status')}")
    return answer["data"]


def seconds_until_next_request() -> float:
    """How long the next request waits for its turn (0 if it can go now), f.e. to show a countdown."""
    with _request_lock:
        return max(0.0, _last_request + MIN_REQUEST_INTERVAL_SECONDS - time.monotonic())


def _wait_for_turn() -> None:
    global _last_request
    with _request_lock:
        wait = _last_request + MIN_REQUEST_INTERVAL_SECONDS - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_request = time.monotonic()


def list_items(category: str, width: int, height: int, page: int = 1, count: int = PAGE_SIZE) -> CloudPage:
    """
    One page of the animations of a category.

    Args:
        category: One of the first values of `CATEGORIES`.
        width: Width of the screen.
        height: Height of the screen.
        page: The page, starting with 1.
        count: How many animations a page has.
    Raises:
        CloudError: If the server cannot be reached or does not give a list.
    """
    params = {
        "appid": "140", "sort": "1", "page": str(page), "count": str(count),
        "category_name": category_name(category, width, height), "type": "动画", "label": "ALL,",
        "width": str(width), "height": str(height), "filter_tags": "IDM_", "file_lang": "none,en",
    }
    nonce = "".join(random.choices(string.ascii_letters + string.digits, k=8))
    url, body = build_request(params, str(int(time.time())), nonce)
    request = urllib.request.Request(url, data=body, headers={"Content-Type": "text/plain; charset=utf-8",
                                                              "User-Agent": USER_AGENT})
    _wait_for_turn()
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            data = parse_response(response.read())
    except OSError as e:
        raise CloudError(f"could not reach the server: {e}") from e
    items = [
        CloudItem(file_id=int(record["file_id"]), url=record["file_path"], format=record.get("format") or "gif",
                  width=int(record.get("width") or width), height=int(record.get("height") or height),
                  category=record.get("category_name") or "", uploaded=record.get("uploadtime") or "")
        for record in data.get("records") or []
        if record.get("file_id") is not None and record.get("file_path")
    ]
    return CloudPage(items=items, page=int(data.get("pageNo") or page), total_pages=int(data.get("totalPage") or 1),
                     total_count=int(data.get("totalCount") or len(items)))


_IMAGE_MAGIC = (b"GIF8", b"\x89PNG", b"\xff\xd8\xff")


def looks_like_image(content: bytes) -> bool:
    return content.startswith(_IMAGE_MAGIC)


def decode_download(content: bytes) -> bytes:
    """
    The file behind a link. The server does not give the picture itself: it is Base64, written backwards, URL encoded
    and with 32 characters of padding on each side. A picture is passed through unchanged.

    Raises:
        CloudError: If the content is neither a picture nor in that format.
    """
    if looks_like_image(content):
        return content
    try:
        text = content.decode("ascii")
        if len(text) <= 64:
            raise ValueError("too short")
        text = urllib.parse.unquote(text[32:-32].replace("+", "-"))[::-1]
        picture = base64.b64decode("".join(text.split()), validate=True)
    except Exception as e:
        raise CloudError(f"the download is not a picture and cannot be decoded: {e}") from e
    if not looks_like_image(picture):
        raise CloudError("the decoded download is not a picture")
    return picture


def cached(item: CloudItem, folder: Path) -> Path | None:
    """The file of an item if it was downloaded already (no request). A file an earlier version saved as the server
    served it is decoded in place, a damaged one is not used."""
    path = folder / item.file_name
    if not path.is_file():
        return None
    kept = path.read_bytes()
    if looks_like_image(kept):
        return path
    try:
        _write(path, decode_download(kept))
    except CloudError:
        return None
    return path


def download(item: CloudItem, folder: Path) -> Path:
    """
    Downloads an item into a folder, unless it is already there.

    Raises:
        CloudError: If it cannot be downloaded.
    """
    if not re.fullmatch(r"[A-Za-z0-9]{1,8}", item.format):
        raise CloudError(f"unknown file format {item.format!r}")
    with _download_locks_lock:
        lock = _download_locks.setdefault(folder / item.file_name, threading.Lock())
    with lock:
        return _download(item, folder)


def _download(item: CloudItem, folder: Path) -> Path:
    path = cached(item, folder)
    if path is not None:
        return path
    path = folder / item.file_name
    if not item.url.startswith("https://"):
        raise CloudError(f"not a download link: {item.url}")
    request = urllib.request.Request(item.url, headers={"User-Agent": USER_AGENT})
    _wait_for_turn()
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            content = response.read(MAX_DOWNLOAD_BYTES + 1)
    except OSError as e:
        raise CloudError(f"could not download {item.file_name}: {e}") from e
    if not content or len(content) > MAX_DOWNLOAD_BYTES:
        raise CloudError(f"{item.file_name} is empty or too large")
    content = decode_download(content)
    _write(path, content)
    return path


def _write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(path.suffix + ".part")
    partial.write_bytes(content)
    partial.replace(path)
