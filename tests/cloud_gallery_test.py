import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from idotmatrix.util import cloud_gallery
from idotmatrix.util.cloud_gallery import CloudError, CloudItem
from tests import TestBase


def _response(data: dict | None = None, status: int = 0, msg: str = "ok") -> bytes:
    import base64
    answer = {"status": status, "msg": msg, "data": data}
    return base64.b64encode(cloud_gallery._aes(json.dumps(answer).encode(), True))


def _opened(content: bytes) -> MagicMock:
    response = MagicMock()
    response.read.return_value = content
    opened = MagicMock()
    opened.__enter__.return_value = response
    return opened


class TestCloudGallery(TestBase):

    def setUp(self):
        super().setUp()
        patcher = patch("idotmatrix.util.cloud_gallery.MIN_REQUEST_INTERVAL_SECONDS", 0)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_lists_exist_for_the_sizes_of_the_app_only(self):
        self.assertEqual("日常_IDM", cloud_gallery.category_name("日常", 64, 64))
        self.assertEqual("节日_IDM", cloud_gallery.category_name("节日", 32, 8))
        self.assertEqual("iDotMatrix", cloud_gallery.category_name("日常", 48, 24))

    def test_a_request_is_signed_and_encrypted_like_the_app_does(self):
        # GIVEN the parameters of a list
        params = {"page": "1", "appid": "140", "category_name": "日常_IDM"}

        # WHEN the request is built
        url, body = cloud_gallery.build_request(params, "1700000000", "abcdEFG1")

        # THEN the URL carries the signature, the time and the random string
        self.assertTrue(url.startswith(cloud_gallery.API_URL + "?sign="))
        self.assertTrue(url.endswith("&timestamp=1700000000&random=abcdEFG1"))
        self.assertEqual(32, len(url.split("sign=")[1].split("&")[0]))
        # AND the body is the sorted parameters, encrypted
        import base64
        plain = cloud_gallery._aes(base64.b64decode(body), False).decode()
        self.assertEqual("appid=140&category_name=%E6%97%A5%E5%B8%B8_IDM&page=1", plain)

    def test_an_answer_with_an_error_status_raises(self):
        with self.assertRaises(CloudError) as raised:
            cloud_gallery.parse_response(_response(None, status=1, msg="bad sign"))
        self.assertIn("bad sign", str(raised.exception))

    def test_an_unreadable_answer_raises(self):
        with self.assertRaises(CloudError):
            cloud_gallery.parse_response(b"not encrypted")

    def test_a_page_of_the_list_is_read(self):
        # GIVEN an answer with two records, one of them without a link
        data = {"totalCount": 45, "totalPage": 3, "pageNo": 2, "pageSize": 20, "records": [
            {"file_id": 7, "file_path": "https://images.example/download/a", "format": "gif", "width": 64,
             "height": 64, "category_name": "日常_IDM", "uploadtime": "2024-06-12 16:44:58"},
            {"file_id": 8, "file_path": "", "format": "gif"},
        ]}

        # WHEN the list is asked for
        with patch("urllib.request.urlopen", return_value=_opened(_response(data))) as urlopen:
            page = cloud_gallery.list_items("日常", 64, 64, page=2)

        # THEN the records with a link are the items
        self.assertEqual([7], [item.file_id for item in page.items])
        self.assertEqual((2, 3, 45), (page.page, page.total_pages, page.total_count))
        self.assertEqual("cloud-7.gif", page.items[0].file_name)
        self.assertEqual("okhttp/4.12.0", urlopen.call_args.args[0].get_header("User-agent"))

    def test_a_network_error_is_a_cloud_error(self):
        with patch("urllib.request.urlopen", side_effect=OSError("no route")):
            with self.assertRaises(CloudError):
                cloud_gallery.list_items("日常", 64, 64)

    def test_a_download_is_kept_and_not_repeated(self):
        item = CloudItem(7, "https://images.example/download/a", "gif", 64, 64, "日常_IDM", "")
        with tempfile.TemporaryDirectory() as tmp:
            with patch("urllib.request.urlopen", return_value=_opened(b"GIF89a-data")) as urlopen:
                first = cloud_gallery.download(item, Path(tmp) / "cache")
                second = cloud_gallery.download(item, Path(tmp) / "cache")

            self.assertEqual(first, second)
            self.assertEqual(b"GIF89a-data", first.read_bytes())
            self.assertEqual(1, urlopen.call_count)
            self.assertEqual(["cloud-7.gif"], [p.name for p in (Path(tmp) / "cache").iterdir()])

    def test_odd_downloads_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            for item in (CloudItem(1, "http://insecure.example/a", "gif", 1, 1, "", ""),
                         CloudItem(2, "https://images.example/a", "../x", 1, 1, "", "")):
                with self.assertRaises(CloudError):
                    cloud_gallery.download(item, Path(tmp))
            with patch("urllib.request.urlopen", return_value=_opened(b"")):
                with self.assertRaises(CloudError):
                    cloud_gallery.download(CloudItem(3, "https://images.example/a", "gif", 1, 1, "", ""), Path(tmp))


if __name__ == "__main__":
    unittest.main()
