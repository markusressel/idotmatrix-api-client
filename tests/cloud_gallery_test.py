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

    def test_an_obfuscated_download_is_decoded(self):
        # GIVEN a GIF the way the server hands it out: Base64, backwards, URL encoded, with padding on both sides
        import base64
        import urllib.parse
        gif = b"GIF89a" + bytes(range(256)) * 3
        text = urllib.parse.quote(base64.b64encode(gif).decode()[::-1])
        served = ("x" * 32 + text + "y" * 32).encode()

        # WHEN it is decoded
        decoded = cloud_gallery.decode_download(served)

        # THEN it is the GIF, and a plain GIF is left alone
        self.assertEqual(gif, decoded)
        self.assertEqual(gif, cloud_gallery.decode_download(gif))

    def test_a_download_that_is_no_picture_is_refused(self):
        for content in (b"short", b"<html>" + b"a" * 100 + b"</html>", "ä".encode() * 40):
            with self.assertRaises(CloudError):
                cloud_gallery.decode_download(content)

    def test_an_obfuscated_file_in_the_cache_is_decoded_in_place(self):
        # GIVEN a file an earlier version saved as the server served it
        import base64
        import urllib.parse
        gif = b"GIF89a-data"
        served = ("x" * 32 + urllib.parse.quote(base64.b64encode(gif).decode()[::-1]) + "y" * 32).encode()
        item = CloudItem(7, "https://images.example/download/a", "gif", 64, 64, "日常_IDM", "")
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / item.file_name).write_bytes(served)

            # WHEN it is asked for
            with patch("urllib.request.urlopen") as urlopen:
                path = cloud_gallery.download(item, Path(tmp))

            # THEN it is fixed without a request
            urlopen.assert_not_called()
            self.assertEqual(gif, path.read_bytes())

    def test_a_broken_file_in_the_cache_is_downloaded_again(self):
        import base64
        import urllib.parse
        gif = b"GIF89a-data"
        served = ("x" * 32 + urllib.parse.quote(base64.b64encode(gif).decode()[::-1]) + "y" * 32).encode()
        item = CloudItem(7, "https://images.example/download/a", "gif", 64, 64, "日常_IDM", "")
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / item.file_name).write_bytes(b"not a picture")

            with patch("urllib.request.urlopen", return_value=_opened(served)):
                path = cloud_gallery.download(item, Path(tmp))

            self.assertEqual(gif, path.read_bytes())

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


class TestRequestInterval(TestBase):

    def test_the_time_until_the_next_request_counts_down_from_the_last_one(self):
        # GIVEN a request right now
        with patch.object(cloud_gallery, "_last_request", 0.0), patch("time.monotonic", return_value=100.0):
            cloud_gallery._wait_for_turn()

            # THEN the next one has to wait the whole interval
            self.assertEqual(cloud_gallery.MIN_REQUEST_INTERVAL_SECONDS, cloud_gallery.seconds_until_next_request())

        # WHEN 0.4 s passed, or more than the interval
        with patch.object(cloud_gallery, "_last_request", 100.0):
            with patch("time.monotonic", return_value=100.4):
                self.assertAlmostEqual(0.6, cloud_gallery.seconds_until_next_request())
            with patch("time.monotonic", return_value=105.0):
                self.assertEqual(0.0, cloud_gallery.seconds_until_next_request())


class TestConcurrentDownloads(TestBase):

    def test_a_file_that_is_being_downloaded_is_downloaded_once(self):
        import threading
        item = CloudItem(7, "https://images.example/7", "gif", 16, 16, "日常_IDM", "")
        started, release, requests = threading.Event(), threading.Event(), []

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, limit):
                return b"GIF89a" + b"\0" * 20

        def urlopen(request, timeout):
            requests.append(request.full_url)
            started.set()
            release.wait(5)
            return Response()

        with tempfile.TemporaryDirectory() as tmp, patch("urllib.request.urlopen", side_effect=urlopen), \
                patch.object(cloud_gallery, "_wait_for_turn"):
            # GIVEN a download that is on its way
            results = []
            first = threading.Thread(target=lambda: results.append(cloud_gallery.download(item, Path(tmp))))
            first.start()
            started.wait(5)

            # WHEN the same file is asked for again
            second = threading.Thread(target=lambda: results.append(cloud_gallery.download(item, Path(tmp))))
            second.start()
            release.set()
            first.join(5)
            second.join(5)

            # THEN there was one request, and both got the file
            self.assertEqual(["https://images.example/7"], requests)
            self.assertEqual([Path(tmp) / "cloud-7.gif"] * 2, results)
