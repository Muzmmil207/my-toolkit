import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .downloader import (
    DownloadError,
    _build_options,
    _human_size,
    download_video,
    probe_video,
    read_progress,
    resolve_stored_file,
    start_progress,
)
from .forms import YouTubeDownloadForm, YouTubeDownloadSelectForm
from .models import YouTubeDownload


SAMPLE_INFO = {
    "id": "88QBQSWtiNM",
    "title": "Test Video",
    "channel": "Test Channel",
    "duration": 65,
    "thumbnail": "https://i.ytimg.com/vi/88QBQSWtiNM/hqdefault.jpg",
    "webpage_url": "https://www.youtube.com/watch?v=88QBQSWtiNM",
    "formats": [
        {
            "format_id": "137",
            "ext": "mp4",
            "height": 1080,
            "vcodec": "avc1.640028",
            "acodec": "none",
            "fps": 30,
            "filesize": 1_000_000,
            "tbr": 4000,
        },
        {
            "format_id": "251",
            "ext": "webm",
            "height": None,
            "vcodec": "none",
            "acodec": "opus",
            "abr": 160,
            "filesize": 200_000,
            "tbr": 160,
        },
        {
            "format_id": "18",
            "ext": "mp4",
            "height": 360,
            "vcodec": "avc1",
            "acodec": "mp4a",
            "filesize": 300_000,
            "tbr": 500,
        },
        {
            "format_id": "sb0",
            "ext": "mhtml",
            "height": None,
            "vcodec": "none",
            "acodec": "none",
            "format_note": "storyboard",
        },
    ],
}


def fake_ytdlp(info=None, capture=None):
    class FakeYoutubeDL:
        def __init__(self, options):
            self.options = options
            if capture is not None:
                capture.append(options)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=True):
            if download and info is not None:
                target = Path(self.options["paths"]["home"])
                path = target / "Test Video [88QBQSWtiNM].mp4"
                path.write_bytes(b"video-bytes")
                result = dict(info)
                result["requested_downloads"] = [{"filepath": str(path)}]
                return result
            return info

    return SimpleNamespace(
        YoutubeDL=FakeYoutubeDL,
        utils=SimpleNamespace(YoutubeDLError=DownloadError),
    )


class DownloadFormTests(TestCase):
    def test_accepts_watch_url(self):
        form = YouTubeDownloadForm(data={"video_input": "https://youtu.be/88QBQSWtiNM"})
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data["video_input"], "88QBQSWtiNM")

    def test_rejects_invalid_input(self):
        form = YouTubeDownloadForm(data={"video_input": "not-a-link"})
        self.assertFalse(form.is_valid())
        self.assertIn("video_input", form.errors)

    def test_select_form_accepts_probe_fields(self):
        form = YouTubeDownloadSelectForm(
            data={
                "video_input": "88QBQSWtiNM",
                "format_id": "137",
                "mode": "video",
                "needs_audio": "1",
                "label": "1080p MP4",
            }
        )
        self.assertTrue(form.is_valid())
        self.assertTrue(form.cleaned_data["needs_audio"])

    def test_select_form_rejects_bad_format_id(self):
        form = YouTubeDownloadSelectForm(
            data={"video_input": "88QBQSWtiNM", "format_id": "137 +evil", "mode": "video"}
        )
        self.assertFalse(form.is_valid())
        self.assertIn("format_id", form.errors)


class ProbeTests(TestCase):
    def test_probe_lists_dynamic_formats_and_sizes(self):
        with patch("tools.youtube_tools.downloader.yt_dlp", fake_ytdlp(SAMPLE_INFO)):
            result = probe_video("88QBQSWtiNM")

        self.assertEqual(result["title"], "Test Video")
        self.assertEqual(result["duration_display"], "01:05")
        self.assertEqual(len(result["video_formats"]), 2)
        self.assertEqual(len(result["audio_formats"]), 1)

        best = result["video_formats"][0]
        self.assertEqual(best["label"], "1080p")
        self.assertTrue(best["needs_audio"])
        self.assertIn("H.264", best["detail"])
        self.assertTrue(best["size_display"].startswith("~"))

        audio = result["audio_formats"][0]
        self.assertEqual(audio["label"], "160 kbps WEBM")
        self.assertFalse(audio["needs_audio"])

    def test_probe_wraps_errors(self):
        class BrokenYDL:
            def __init__(self, options):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def extract_info(self, url, download=False):
                raise DownloadError("ERROR: Video unavailable")

        fake = SimpleNamespace(
            YoutubeDL=BrokenYDL,
            utils=SimpleNamespace(YoutubeDLError=DownloadError),
        )
        with patch("tools.youtube_tools.downloader.yt_dlp", fake):
            with self.assertRaises(DownloadError) as ctx:
                probe_video("88QBQSWtiNM")
        self.assertIn("Video unavailable", str(ctx.exception))


class DownloadOptionsTests(TestCase):
    def test_selector_is_used(self):
        options = _build_options(Path("."), "137+bestaudio/best")
        self.assertEqual(options["format"], "137+bestaudio/best")
        self.assertIn("outtmpl", options)

    def test_progress_hook_is_wired(self):
        hook = lambda event: None
        options = _build_options(Path("."), "137", progress=hook)
        self.assertEqual(options["progress_hooks"], [hook])


class ProgressTrackingTests(TestCase):
    def test_single_file_progress(self):
        hook = start_progress("token-12345678")
        hook({"status": "downloading", "downloaded_bytes": 500, "total_bytes": 1000, "speed": 2048, "eta": 12})
        state = read_progress("token-12345678")
        self.assertEqual(state["status"], "downloading")
        self.assertEqual(state["percent"], 50.0)
        self.assertEqual(state["speed"], "2.0 KB/s")
        self.assertEqual(state["eta"], "00:12")

        hook({"status": "finished"})
        self.assertEqual(read_progress("token-12345678")["status"], "processing")

    def test_merged_streams_progress_across_files(self):
        hook = start_progress("token-abcdef12", files_total=2)
        hook({"status": "downloading", "downloaded_bytes": 1000, "total_bytes": 1000})
        self.assertEqual(read_progress("token-abcdef12")["percent"], 50.0)

        hook({"status": "finished"})
        hook({"status": "downloading", "downloaded_bytes": 500, "total_bytes": 1000})
        self.assertEqual(read_progress("token-abcdef12")["percent"], 75.0)

        hook({"status": "finished"})
        self.assertEqual(read_progress("token-abcdef12")["status"], "processing")

    def test_unknown_token(self):
        self.assertEqual(read_progress("never-started")["status"], "unknown")

    def test_human_size(self):
        self.assertEqual(_human_size(None), "Unknown")
        self.assertEqual(_human_size(500), "500 B")
        self.assertEqual(_human_size(1536), "1.5 KB")
        self.assertEqual(_human_size(1536, approx=True), "~1.5 KB")


class YouTubeDownloadModelTests(TestCase):
    def test_formatted_fields(self):
        record = YouTubeDownload(
            video_id="88QBQSWtiNM",
            title="Test",
            duration_seconds=65,
            file_size=1536,
            mode="audio",
        )
        self.assertEqual(record.formatted_duration, "01:05")
        self.assertEqual(record.formatted_size, "1.5 KB")
        self.assertTrue(record.is_audio)


class DownloadFunctionTests(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.override = override_settings(MEDIA_ROOT=self.temp_dir.name)
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(self.temp_dir.cleanup)

    def test_download_returns_model_fields(self):
        captured = []
        with patch("tools.youtube_tools.downloader.yt_dlp", fake_ytdlp(SAMPLE_INFO, capture=captured)):
            result = download_video(
                "88QBQSWtiNM", format_id="137", mode="video", needs_audio=True, label="1080p"
            )

        self.assertEqual(captured[0]["format"], "137+bestaudio/best")
        self.assertEqual(result["title"], "Test Video")
        self.assertEqual(result["channel"], "Test Channel")
        self.assertEqual(result["duration_seconds"], 65)
        self.assertEqual(result["quality"], "1080p")
        self.assertEqual(result["file_size"], len(b"video-bytes"))
        self.assertTrue(result["file_path"].endswith(".mp4"))
        self.assertFalse(Path(result["file_path"]).is_absolute())
        self.assertTrue(resolve_stored_file(result["file_path"]).is_file())

    def test_audio_selector_has_no_merge(self):
        captured = []
        with patch("tools.youtube_tools.downloader.yt_dlp", fake_ytdlp(SAMPLE_INFO, capture=captured)):
            download_video("88QBQSWtiNM", format_id="251", mode="audio")

        self.assertEqual(captured[0]["format"], "251")

    def test_download_error_is_wrapped(self):
        class FailingYDL:
            def __init__(self, options):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def extract_info(self, url, download=True):
                raise DownloadError("ERROR: Video unavailable")

        fake = SimpleNamespace(
            YoutubeDL=FailingYDL,
            utils=SimpleNamespace(YoutubeDLError=DownloadError),
        )
        with patch("tools.youtube_tools.downloader.yt_dlp", fake):
            with self.assertRaises(DownloadError) as ctx:
                download_video("88QBQSWtiNM", format_id="137", mode="video", needs_audio=True)

        self.assertIn("Video unavailable", str(ctx.exception))


class DownloaderViewTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.override = override_settings(MEDIA_ROOT=self.temp_dir.name)
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(self.temp_dir.cleanup)

    @patch("tools.youtube_tools.views.probe_video")
    def test_fetch_step_shows_formats(self, mock_probe):
        mock_probe.return_value = {
            "video_id": "88QBQSWtiNM",
            "title": "Test Video",
            "channel": "Test Channel",
            "duration_seconds": 65,
            "duration_display": "01:05",
            "thumbnail": "",
            "webpage_url": "https://www.youtube.com/watch?v=88QBQSWtiNM",
            "video_formats": [
                {
                    "format_id": "137",
                    "mode": "video",
                    "needs_audio": True,
                    "label": "1080p MP4",
                    "detail": "MP4 · H.264",
                    "size_display": "~1.2 MB",
                }
            ],
            "audio_formats": [],
        }

        response = self.client.post(reverse("youtube_downloader:index"), {"video_input": "88QBQSWtiNM"})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Choose a format")
        self.assertContains(response, "1080p MP4")
        self.assertContains(response, "~1.2 MB")
        mock_probe.assert_called_once_with("88QBQSWtiNM")

    @patch("tools.youtube_tools.views.probe_video")
    def test_fetch_error_is_shown(self, mock_probe):
        mock_probe.side_effect = DownloadError("Video unavailable")
        response = self.client.post(reverse("youtube_downloader:index"), {"video_input": "88QBQSWtiNM"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Video unavailable")

    @patch("tools.youtube_tools.views.download_video")
    def test_download_step_creates_record(self, mock_download):
        mock_download.return_value = {
            "video_id": "88QBQSWtiNM",
            "title": "Test Video",
            "channel": "Test Channel",
            "duration_seconds": 65,
            "mode": "video",
            "quality": "1080p MP4",
            "file_path": "token/Test Video [88QBQSWtiNM].mp4",
            "file_size": 11,
            "thumbnail_url": "",
            "webpage_url": "https://www.youtube.com/watch?v=88QBQSWtiNM",
        }

        response = self.client.post(
            reverse("youtube_downloader:index"),
            {
                "video_input": "88QBQSWtiNM",
                "format_id": "137",
                "mode": "video",
                "needs_audio": "1",
                "label": "1080p MP4",
            },
        )
        record = YouTubeDownload.objects.get(video_id="88QBQSWtiNM")
        self.assertRedirects(response, f"{reverse('youtube_downloader:index')}?new={record.pk}")
        mock_download.assert_called_once_with(
            video_id="88QBQSWtiNM",
            format_id="137",
            mode="video",
            needs_audio=True,
            label="1080p MP4",
            progress=None,
        )

    @patch("tools.youtube_tools.views.download_video")
    def test_ajax_download_returns_redirect_json(self, mock_download):
        mock_download.return_value = {
            "video_id": "88QBQSWtiNM",
            "title": "Test Video",
            "channel": "Test Channel",
            "duration_seconds": 65,
            "mode": "video",
            "quality": "1080p MP4",
            "file_path": "token/Test Video [88QBQSWtiNM].mp4",
            "file_size": 11,
            "thumbnail_url": "",
            "webpage_url": "https://www.youtube.com/watch?v=88QBQSWtiNM",
        }

        response = self.client.post(
            reverse("youtube_downloader:index"),
            {
                "video_input": "88QBQSWtiNM",
                "format_id": "137",
                "mode": "video",
                "needs_audio": "1",
                "label": "1080p MP4",
                "progress_token": "token-12345678",
            },
            headers={"x-requested-with": "XMLHttpRequest"},
        )

        record = YouTubeDownload.objects.get(video_id="88QBQSWtiNM")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["redirect"], f"{reverse('youtube_downloader:index')}?new={record.pk}")
        self.assertTrue(callable(mock_download.call_args.kwargs["progress"]))
        self.assertEqual(read_progress("token-12345678")["status"], "starting")

    @patch("tools.youtube_tools.views.download_video")
    def test_ajax_download_error_returns_json(self, mock_download):
        mock_download.side_effect = DownloadError("Format unavailable")
        response = self.client.post(
            reverse("youtube_downloader:index"),
            {"video_input": "88QBQSWtiNM", "format_id": "137", "mode": "video", "needs_audio": "1"},
            headers={"x-requested-with": "XMLHttpRequest"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"], "Format unavailable")

    def test_progress_endpoint(self):
        start_progress("token-12345678")
        response = self.client.get(reverse("youtube_downloader:progress", kwargs={"token": "token-12345678"}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "starting")

    @patch("tools.youtube_tools.views.probe_video")
    @patch("tools.youtube_tools.views.download_video")
    def test_download_error_keeps_formats_visible(self, mock_download, mock_probe):
        mock_download.side_effect = DownloadError("Format unavailable")
        mock_probe.return_value = {
            "video_id": "88QBQSWtiNM",
            "title": "Test Video",
            "channel": "",
            "duration_seconds": 0,
            "duration_display": "00:00",
            "thumbnail": "",
            "webpage_url": "",
            "video_formats": [
                {
                    "format_id": "137",
                    "mode": "video",
                    "needs_audio": True,
                    "label": "1080p MP4",
                    "detail": "MP4 · H.264",
                    "size_display": "Unknown",
                }
            ],
            "audio_formats": [],
        }

        response = self.client.post(
            reverse("youtube_downloader:index"),
            {"video_input": "88QBQSWtiNM", "format_id": "137", "mode": "video", "needs_audio": "1"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Format unavailable")
        self.assertContains(response, "Choose a format")

    def test_index_get(self):
        response = self.client.get(reverse("youtube_downloader:index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "YouTube Video Downloader")
        self.assertContains(response, "Fetch formats")
        self.assertContains(response, "No downloads yet")

    def test_file_download(self):
        path = Path(self.temp_dir.name) / "youtube_downloads" / "token" / "video.mp4"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"video-bytes")
        record = YouTubeDownload.objects.create(
            video_id="88QBQSWtiNM",
            title="Test",
            file_path="token/video.mp4",
            file_size=len(b"video-bytes"),
        )

        response = self.client.get(reverse("youtube_downloader:file", kwargs={"pk": record.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), b"video-bytes")
        self.assertIn("attachment;", response["Content-Disposition"])

    def test_file_outside_downloads_folder_is_404(self):
        secret = Path(self.temp_dir.name) / "secret.txt"
        secret.write_text("secret", encoding="utf-8")
        record = YouTubeDownload.objects.create(
            video_id="88QBQSWtiNM",
            title="Traversal",
            file_path="../secret.txt",
        )

        response = self.client.get(reverse("youtube_downloader:file", kwargs={"pk": record.pk}))
        self.assertEqual(response.status_code, 404)

    def test_delete_removes_file_and_record(self):
        path = Path(self.temp_dir.name) / "youtube_downloads" / "token" / "video.mp4"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"video-bytes")
        record = YouTubeDownload.objects.create(
            video_id="88QBQSWtiNM",
            title="Test",
            file_path="token/video.mp4",
        )

        response = self.client.post(reverse("youtube_downloader:delete", kwargs={"pk": record.pk}))
        self.assertRedirects(response, reverse("youtube_downloader:index"))
        self.assertFalse(YouTubeDownload.objects.filter(pk=record.pk).exists())
        self.assertFalse(path.exists())
