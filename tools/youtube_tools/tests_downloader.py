import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .downloader import (
    DownloadError,
    _build_options,
    download_video,
    resolve_stored_file,
)
from .forms import YouTubeDownloadForm
from .models import YouTubeDownload


class DownloadFormTests(TestCase):
    def test_accepts_watch_url(self):
        form = YouTubeDownloadForm(
            data={"video_input": "https://youtu.be/88QBQSWtiNM", "mode": "video", "quality": "720"}
        )
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data["video_input"], "88QBQSWtiNM")

    def test_rejects_invalid_input(self):
        form = YouTubeDownloadForm(data={"video_input": "not-a-link", "mode": "video", "quality": "720"})
        self.assertFalse(form.is_valid())
        self.assertIn("video_input", form.errors)

    def test_rejects_unknown_mode(self):
        form = YouTubeDownloadForm(
            data={"video_input": "88QBQSWtiNM", "mode": "gif", "quality": "720"}
        )
        self.assertFalse(form.is_valid())
        self.assertIn("mode", form.errors)


class DownloadOptionsTests(TestCase):
    def test_video_quality_selector(self):
        options = _build_options(Path("."), "video", "720")
        self.assertEqual(options["format"], "bv*[height<=720]+ba/b[height<=720]/b")
        self.assertEqual(options["merge_output_format"], "mp4")

    def test_best_video_selector(self):
        options = _build_options(Path("."), "video", "best")
        self.assertEqual(options["format"], "bv*+ba/b")

    def test_audio_postprocessor(self):
        options = _build_options(Path("."), "audio", "720")
        self.assertEqual(options["format"], "bestaudio/best")
        self.assertEqual(options["postprocessors"][0]["preferredcodec"], "mp3")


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


class FakeYoutubeDL:
    def __init__(self, options):
        self.options = options

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def extract_info(self, url, download=True):
        target = Path(self.options["paths"]["home"])
        path = target / "Test Video [88QBQSWtiNM].mp4"
        path.write_bytes(b"video-bytes")
        return {
            "id": "88QBQSWtiNM",
            "title": "Test Video",
            "channel": "Test Channel",
            "duration": 65,
            "thumbnail": "https://i.ytimg.com/vi/88QBQSWtiNM/hqdefault.jpg",
            "webpage_url": url,
            "requested_downloads": [{"filepath": str(path)}],
        }


class DownloadFunctionTests(TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.override = override_settings(MEDIA_ROOT=self.temp_dir.name)
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(self.temp_dir.cleanup)

    def test_download_returns_model_fields(self):
        fake_ytdlp = SimpleNamespace(YoutubeDL=FakeYoutubeDL, utils=SimpleNamespace(DownloadError=DownloadError))
        with patch("tools.youtube_tools.downloader.yt_dlp", fake_ytdlp):
            result = download_video("88QBQSWtiNM", mode="video", quality="720")

        self.assertEqual(result["title"], "Test Video")
        self.assertEqual(result["channel"], "Test Channel")
        self.assertEqual(result["duration_seconds"], 65)
        self.assertEqual(result["file_size"], len(b"video-bytes"))
        self.assertTrue(result["file_path"].endswith(".mp4"))
        self.assertFalse(Path(result["file_path"]).is_absolute())
        self.assertTrue(resolve_stored_file(result["file_path"]).is_file())

    def test_download_error_is_wrapped(self):
        class FailingYDL(FakeYoutubeDL):
            def extract_info(self, url, download=True):
                raise DownloadError("ERROR: Video unavailable")

        fake_ytdlp = SimpleNamespace(YoutubeDL=FailingYDL, utils=SimpleNamespace(DownloadError=DownloadError))
        with patch("tools.youtube_tools.downloader.yt_dlp", fake_ytdlp):
            with self.assertRaises(DownloadError) as ctx:
                download_video("88QBQSWtiNM")

        self.assertIn("Video unavailable", str(ctx.exception))


class DownloaderViewTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.override = override_settings(MEDIA_ROOT=self.temp_dir.name)
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(self.temp_dir.cleanup)

    def test_index_get(self):
        response = self.client.get(reverse("youtube_downloader:index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "YouTube Video Downloader")
        self.assertContains(response, "No downloads yet")

    @patch("tools.youtube_tools.views.download_video")
    def test_post_creates_record_and_redirects(self, mock_download):
        mock_download.return_value = {
            "video_id": "88QBQSWtiNM",
            "title": "Test Video",
            "channel": "Test Channel",
            "duration_seconds": 65,
            "mode": "video",
            "quality": "720",
            "file_path": "token/Test Video [88QBQSWtiNM].mp4",
            "file_size": 11,
            "thumbnail_url": "",
            "webpage_url": "https://www.youtube.com/watch?v=88QBQSWtiNM",
        }

        response = self.client.post(
            reverse("youtube_downloader:index"),
            {"video_input": "88QBQSWtiNM", "mode": "video", "quality": "720"},
        )
        record = YouTubeDownload.objects.get(video_id="88QBQSWtiNM")
        self.assertRedirects(response, f"{reverse('youtube_downloader:index')}?new={record.pk}")

    @patch("tools.youtube_tools.views.download_video")
    def test_post_error_is_shown(self, mock_download):
        mock_download.side_effect = DownloadError("Video unavailable")
        response = self.client.post(
            reverse("youtube_downloader:index"),
            {"video_input": "88QBQSWtiNM", "mode": "video", "quality": "720"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Video unavailable")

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
