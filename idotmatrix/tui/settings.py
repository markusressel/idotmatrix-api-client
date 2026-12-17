import json
import logging
import os
import shutil
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from idotmatrix.util.device_material import SLOTS
from idotmatrix.util.image_utils import ResizeMode
from idotmatrix.util.color_utils import parse_color_rgb
from idotmatrix.util.overlay import POSITIONS, TextOverlay

logging = logging.getLogger(__name__)

COLOR_CHOICES = ("auto", "256", "128", "64", "32", "16")
RESIZE_CHOICES = tuple(mode.value for mode in ResizeMode)
LABEL_CHOICES = ("none", "name", "text")
FORMAT_CHOICES = ("png", "raw")
PALETTE_CHOICES = ("auto", "on", "off")
DEFAULT_MAX_COLOR_ERROR = 5.0
DEFAULT_SLIDESHOW_TIME_SECONDS = 10
DEFAULT_THEME = "nord"
MAX_REMEMBERED_SELECTIONS = 200


@dataclass
class Options:
    """How files are converted for the display."""
    colors: str = "auto"
    max_size_kb: int | None = None
    resize_mode: str = "fill"
    label: str = "none"
    label_text: str = ""
    label_position: str = "bottom-left"
    # how pictures are processed and sent
    image_format: str = "png"  # still pictures as PNG files or raw RGB data
    palette: str = "auto"  # reduce to a palette: auto is "yes" for animations and "no" for pictures
    shared_palette: bool = False  # one palette for all frames of an animation, avoids flicker, may band
    max_color_error: float = DEFAULT_MAX_COLOR_ERROR  # what "auto" colors may lose
    background: str = "#000000"  # fills transparency and the bars around a picture that does not fill the display

    def __post_init__(self):
        # a session file may come from another version or be edited by hand
        if self.colors not in COLOR_CHOICES:
            self.colors = "auto"
        if self.resize_mode not in RESIZE_CHOICES:
            self.resize_mode = "fill"
        if self.label not in LABEL_CHOICES:
            self.label = "none"
        if not isinstance(self.label_text, str):
            self.label_text = ""
        if self.label_position not in POSITIONS:
            self.label_position = "bottom-left"
        if not isinstance(self.max_size_kb, int) or isinstance(self.max_size_kb, bool) or self.max_size_kb < 1:
            self.max_size_kb = None
        if self.image_format not in FORMAT_CHOICES:
            self.image_format = "png"
        if self.palette not in PALETTE_CHOICES:
            self.palette = "auto"
        self.shared_palette = self.shared_palette is True
        if (not isinstance(self.max_color_error, (int, float)) or isinstance(self.max_color_error, bool)
                or not 0 <= self.max_color_error <= 100):
            self.max_color_error = DEFAULT_MAX_COLOR_ERROR
        if not _is_color(self.background):
            self.background = "#000000"

    @property
    def colors_value(self) -> int | str:
        return self.colors if self.colors == "auto" else int(self.colors)

    @property
    def png(self) -> bool:
        return self.image_format == "png"

    @property
    def background_rgb(self) -> tuple[int, int, int]:
        return parse_color_rgb(self.background)

    def palletize_for(self, animated: bool) -> bool:
        """Whether to reduce to a palette. The same defaults as the library: yes for animations, no for pictures."""
        return animated if self.palette == "auto" else self.palette == "on"

    @property
    def resize(self) -> ResizeMode:
        return ResizeMode[self.resize_mode.upper()]

    def overlay_for(self, path: str | Path) -> TextOverlay | None:
        """The label of a file, or None."""
        if self.label == "name":
            return TextOverlay(Path(path).stem, position=self.label_position)
        if self.label == "text" and self.label_text:
            return TextOverlay(self.label_text, position=self.label_position)
        return None

    @property
    def key(self) -> tuple:
        """All options, to tell results of the conversion with other options apart (`summary` leaves some out)."""
        return tuple(asdict(self).values())

    def summary(self) -> str:
        parts = [f"colors {self.colors}", f"{self.resize_mode}"]
        if self.max_size_kb:
            parts.append(f"max {self.max_size_kb} KB")
        if self.image_format != "png":
            parts.append("raw images")
        if self.label != "none":
            parts.append("label: " + ("file name" if self.label == "name" else repr(self.label_text)))
        return ", ".join(parts)


@dataclass
class KnownDevice:
    """A display that was connected to before."""
    address: str
    name: str = ""
    last_connected: float | None = None  # seconds since the epoch

    @property
    def title(self) -> str:
        return self.name or "iDotMatrix"


@dataclass
class Session:
    """What is remembered between runs."""
    folder: str = ""
    address: str | None = None
    options: Options = field(default_factory=Options)
    slots: list[int] = field(default_factory=lambda: list(SLOTS))
    display_time: int = DEFAULT_SLIDESHOW_TIME_SECONDS
    brightness: int = 100
    devices: list[KnownDevice] = field(default_factory=list)
    theme: str = DEFAULT_THEME
    # the selected name and its row of the folders that were browsed, the most recent last
    selections: dict[str, dict] = field(default_factory=dict)
    # what was entered on the control pages, by feature and field
    controls: dict[str, dict] = field(default_factory=dict)
    draw_color: str = "#ff0000"

    def __post_init__(self):
        # an address that is tried, but did not connect yet, is not saved: the one before it is
        self._untried_fallback: str | None = None
        self._trying = False

    def try_address(self, address: str) -> None:
        """Makes `address` the display to connect to; it is saved for the next runs once a connection to it worked."""
        if not self._trying:
            self._untried_fallback = self.address
            self._trying = True
        self.address = address

    def remember_selection(self, folder: str | Path, name: str, index: int) -> None:
        key = str(folder)
        self.selections.pop(key, None)
        self.selections[key] = {"name": name, "index": index}
        while len(self.selections) > MAX_REMEMBERED_SELECTIONS:
            del self.selections[next(iter(self.selections))]

    def selection(self, folder: str | Path) -> tuple[str, int] | None:
        remembered = self.selections.get(str(folder))
        return (remembered["name"], remembered["index"]) if remembered else None

    def remember(self, address: str, name: str = "", now: float | None = None) -> None:
        """Adds a device that was connected, or updates it, and makes it the one to connect to next time."""
        known = self.device(address)
        if known is None:
            known = KnownDevice(address)
            self.devices.append(known)
        known.name = name or known.name
        known.last_connected = time.time() if now is None else now
        self.address = address
        self._trying = False

    def forget(self, address: str) -> None:
        self.devices = [device for device in self.devices if device.address != address]
        if self.address == address:
            self.address = None
        if self._untried_fallback == address:
            self._untried_fallback = None

    def device(self, address: str | None) -> KnownDevice | None:
        return next((device for device in self.devices if device.address == address), None)

    @staticmethod
    def default_path() -> Path:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        return base / "idotmatrix-tui" / "session.json"

    @classmethod
    def load(cls, path: Path | None = None) -> "Session":
        path = path or cls.default_path()
        try:
            raw = json.loads(path.read_text())
            options = raw.get("options") or {}
            known = {name for name in Options.__dataclass_fields__}
            slots = [slot for slot in raw.get("slots", []) if isinstance(slot, int) and slot in SLOTS]
            return cls(
                folder=str(raw.get("folder") or ""),
                address=raw.get("address") or None,
                options=Options(**{key: value for key, value in options.items() if key in known}),
                slots=sorted(set(slots)) or list(SLOTS),
                display_time=_int_in(raw.get("display_time"), 1, 65535, DEFAULT_SLIDESHOW_TIME_SECONDS),
                brightness=_int_in(raw.get("brightness"), 5, 100, 100),
                devices=_devices(raw.get("devices")),
                selections=_selections(raw.get("selections")),
                controls=_controls(raw.get("controls")),
                draw_color=_color_or(raw.get("draw_color"), "#ff0000"),
                theme=raw["theme"] if isinstance(raw.get("theme"), str) and raw["theme"] else DEFAULT_THEME,
            )
        except FileNotFoundError:
            return cls()
        except (OSError, ValueError, TypeError, AttributeError) as e:
            # the defaults are saved over it later: keep what may have been edited by hand
            backup = path.with_name(path.name + ".broken")
            try:
                shutil.copyfile(path, backup)
                logging.warning(f"ignoring the session file {path}, a copy is in {backup}: {e}")
            except OSError:
                logging.warning(f"ignoring the session file {path}: {e}")
            return cls()

    def save(self, path: Path | None = None) -> None:
        path = path or self.default_path()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            saved = asdict(self) | ({"address": self._untried_fallback} if self._trying else {})
            path.write_text(json.dumps(saved, indent=2))
        except OSError as e:
            logging.warning(f"could not save the session to {path}: {e}")


def _devices(raw) -> list[KnownDevice]:
    devices = []
    for item in raw if isinstance(raw, list) else []:
        if isinstance(item, dict) and isinstance(item.get("address"), str) and item["address"]:
            last = item.get("last_connected")
            devices.append(KnownDevice(
                address=item["address"],
                name=item["name"] if isinstance(item.get("name"), str) else "",
                last_connected=float(last) if isinstance(last, (int, float)) and not isinstance(last, bool) else None,
            ))
    return devices


def _selections(raw) -> dict[str, dict]:
    selections = {}
    for folder, item in (raw if isinstance(raw, dict) else {}).items():
        if isinstance(item, dict) and isinstance(item.get("name"), str) and isinstance(item.get("index"), int):
            selections[str(folder)] = {"name": item["name"], "index": max(item["index"], 0)}
    return dict(list(selections.items())[-MAX_REMEMBERED_SELECTIONS:])


def _controls(raw) -> dict[str, dict]:
    return {str(feature): dict(values) for feature, values in (raw if isinstance(raw, dict) else {}).items()
            if isinstance(values, dict)}


def _color_or(value, default: str) -> str:
    return value if _is_color(value) else default


def _is_color(value) -> bool:
    try:
        return isinstance(value, str) and parse_color_rgb(value) is not None
    except (ValueError, TypeError):
        return False


def _int_in(value, low: int, high: int, default: int) -> int:
    if isinstance(value, int) and not isinstance(value, bool) and low <= value <= high:
        return value
    return default
