import io
import json
from unittest.mock import MagicMock, patch

from django.test import Client, TestCase, override_settings
from django.urls import reverse

from core.tool_registry import get_registered_tools
from .api_client import (
    TranscriptAPIError,
    extract_video_id,
    fetch_transcript_from_api,
    get_default_api_key,
)
from .export_utils import (
    format_seconds_srt,
    format_seconds_vtt,
    generate_json_export,
    generate_srt,
    generate_txt,
    generate_vtt,
)
from .forms import TranscriptFetchForm, VideoMetadataFetchForm
from .metadata_api import (
    MetadataAPIError,
    build_metadata_fields,
    fetch_video_metadata,
    parse_iso8601_duration,
)
from .models import YouTubeTranscript, YouTubeVideoMetadata, format_seconds_to_timestamp


SAMPLE_RAW_API_DATA = {
    "id": "88QBQSWtiNM",
    "title": "How To Sell Digital Products On Shopify (2026 Tutorial)",
    "microformat": {
        "playerMicroformatRenderer": {
            "title": {"simpleText": "How To Sell Digital Products On Shopify (2026 Tutorial)"},
            "ownerChannelName": "How To Shopify",
            "category": "Howto & Style",
            "lengthSeconds": "311",
            "publishDate": "2024-01-02",
            "description": {"simpleText": "In this Shopify Tutorial I will show you..."},
        }
    },
    "availableLanguages": ["en"],
    "tracks": [
        {
            "language": "en",
            "transcript": [
                {"start": "0.44", "dur": "4", "text": "how to sell digital products on Shopify"},
                {"start": "2.71", "dur": "1.73", "text": "\n"},
                {"start": "2.72", "dur": "3.32", "text": "my name is Alias and in this video"},
            ],
        }
    ],
    "chapters": [
        {"start_time": 0, "title": "Intro"},
        {"start_time": 17, "title": "Digital Downloads"},
    ],
    "text": "how to sell digital products on Shopify my name is Alias and in this video",
}


class YouTubeToolsRegistryTests(TestCase):
    def test_tool_is_registered(self):
        tools = get_registered_tools()
        slugs = [t.slug for t in tools]
        self.assertIn("youtube_transcript", slugs)
        tool = next(t for t in tools if t.slug == "youtube_transcript")
        self.assertEqual(tool.name, "YouTube Video to Transcript")
        self.assertEqual(tool.category, "YouTube")
        self.assertEqual(tool.urlconf, "tools.youtube_tools.urls")

    def test_metadata_tool_is_registered(self):
        tools = get_registered_tools()
        tool = next(t for t in tools if t.slug == "youtube_metadata")
        self.assertEqual(tool.name, "YouTube Video Metadata")
        self.assertEqual(tool.category, "YouTube")
        self.assertEqual(tool.urlconf, "tools.youtube_tools.metadata_urls")

    def test_homepage_shows_youtube_category(self):
        client = Client()
        response = client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "YouTube Video to Transcript")
        self.assertContains(response, "YouTube")


class VideoIdExtractionTests(TestCase):
    def test_standard_watch_url(self):
        url = "https://www.youtube.com/watch?v=88QBQSWtiNM"
        self.assertEqual(extract_video_id(url), "88QBQSWtiNM")

    def test_watch_url_with_params(self):
        url = "https://www.youtube.com/watch?v=88QBQSWtiNM&t=120s&list=PL123"
        self.assertEqual(extract_video_id(url), "88QBQSWtiNM")

    def test_youtu_be_short_url(self):
        url = "https://youtu.be/88QBQSWtiNM?t=5s"
        self.assertEqual(extract_video_id(url), "88QBQSWtiNM")

    def test_embed_url(self):
        url = "https://www.youtube.com/embed/88QBQSWtiNM"
        self.assertEqual(extract_video_id(url), "88QBQSWtiNM")

    def test_shorts_url(self):
        url = "https://www.youtube.com/shorts/88QBQSWtiNM"
        self.assertEqual(extract_video_id(url), "88QBQSWtiNM")

    def test_raw_11_char_id(self):
        self.assertEqual(extract_video_id("88QBQSWtiNM"), "88QBQSWtiNM")

    def test_invalid_urls(self):
        self.assertIsNone(extract_video_id(""))
        self.assertIsNone(extract_video_id("https://google.com"))
        self.assertIsNone(extract_video_id("not-a-valid-id"))


class YouTubeTranscriptModelTests(TestCase):
    def setUp(self):
        self.item = YouTubeTranscript.objects.create(
            video_id="88QBQSWtiNM",
            title="How To Sell Digital Products",
            channel_name="How To Shopify",
            duration_seconds=311,
            publish_date="2024-01-02",
            raw_data=SAMPLE_RAW_API_DATA,
        )

    def test_formatted_duration(self):
        self.assertEqual(self.item.formatted_duration, "05:11")
        self.assertEqual(format_seconds_to_timestamp(45), "00:45")
        self.assertEqual(format_seconds_to_timestamp(3665), "1:01:05")

    def test_clean_cues_filters_whitespace(self):
        cues = self.item.get_clean_cues()
        # Original has 3 cues, but middle one is "\n" so it should be filtered out
        self.assertEqual(len(cues), 2)
        self.assertEqual(cues[0]["text"], "how to sell digital products on Shopify")
        self.assertEqual(cues[0]["start"], 0.44)
        self.assertEqual(cues[0]["dur"], 4.0)
        self.assertEqual(cues[0]["start_formatted"], "00:00")
        self.assertEqual(cues[1]["text"], "my name is Alias and in this video")

    def test_available_languages_and_chapters(self):
        self.assertEqual(self.item.available_languages, ["en"])
        chapters = self.item.chapters
        self.assertEqual(len(chapters), 2)
        self.assertEqual(chapters[0]["title"], "Intro")
        self.assertEqual(chapters[1]["start_formatted"], "00:17")

    def test_get_full_text(self):
        text = self.item.get_full_text()
        self.assertIn("how to sell digital products", text)


class ExportUtilsTests(TestCase):
    def test_timestamp_formatting(self):
        self.assertEqual(format_seconds_srt(0.44), "00:00:00,440")
        self.assertEqual(format_seconds_srt(65.123), "00:01:05,123")
        self.assertEqual(format_seconds_vtt(0.44), "00:00:00.440")
        self.assertEqual(format_seconds_vtt(65.123), "00:01:05.123")

    def test_generate_srt(self):
        cues = [
            {"start": 0.5, "dur": 3.0, "end": 3.5, "text": "Hello world"},
            {"start": 4.0, "dur": 2.0, "end": 6.0, "text": "Next subtitle"},
        ]
        srt = generate_srt(cues)
        self.assertIn("1\n00:00:00,500 --> 00:00:03,500\nHello world", srt)
        self.assertIn("2\n00:00:04,000 --> 00:00:06,000\nNext subtitle", srt)

    def test_generate_vtt(self):
        cues = [{"start": 0.5, "dur": 3.0, "end": 3.5, "text": "Hello world"}]
        vtt = generate_vtt(cues)
        self.assertTrue(vtt.startswith("WEBVTT"))
        self.assertIn("00:00:00.500 --> 00:00:03.500", vtt)
        self.assertIn("Hello world", vtt)

    def test_generate_txt(self):
        item = YouTubeTranscript(raw_data=SAMPLE_RAW_API_DATA)
        txt = generate_txt(item, include_timestamps=False)
        self.assertIn("how to sell digital products", txt)

        timed_txt = generate_txt(item, include_timestamps=True)
        self.assertIn("[00:00] how to sell digital products", timed_txt)

    def test_generate_json_export(self):
        item = YouTubeTranscript(raw_data=SAMPLE_RAW_API_DATA)
        json_str = generate_json_export(item)
        parsed = json.loads(json_str)
        self.assertEqual(parsed["id"], "88QBQSWtiNM")


class TranscriptFormTests(TestCase):
    def test_valid_form(self):
        form = TranscriptFetchForm(data={"video_input": "https://youtu.be/88QBQSWtiNM"})
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data["video_input"], "88QBQSWtiNM")

    def test_invalid_form(self):
        form = TranscriptFetchForm(data={"video_input": "invalid-link"})
        self.assertFalse(form.is_valid())
        self.assertIn("video_input", form.errors)


class TranscriptViewTests(TestCase):
    def setUp(self):
        self.client = Client()

    def test_index_get(self):
        response = self.client.get(reverse("youtube_tools:index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "YouTube Video to Transcript")
        self.assertContains(response, "Enter YouTube Video")

    def test_index_get_prefills_video_input(self):
        response = self.client.get(reverse("youtube_tools:index"), {"video_input": "88QBQSWtiNM"})
        self.assertContains(response, 'value="88QBQSWtiNM"')

    @patch("tools.youtube_tools.views.fetch_transcript_from_api")
    def test_index_post_success(self, mock_fetch):
        mock_fetch.return_value = SAMPLE_RAW_API_DATA

        response = self.client.post(
            reverse("youtube_tools:index"),
            {"video_input": "https://www.youtube.com/watch?v=88QBQSWtiNM"},
        )
        self.assertEqual(response.status_code, 302)

        record = YouTubeTranscript.objects.get(video_id="88QBQSWtiNM")
        self.assertEqual(record.title, "How To Sell Digital Products On Shopify (2026 Tutorial)")
        self.assertRedirects(response, reverse("youtube_tools:transcript_detail", kwargs={"pk": record.pk}))

    @patch("tools.youtube_tools.views.fetch_transcript_from_api")
    def test_index_post_api_error(self, mock_fetch):
        mock_fetch.side_effect = TranscriptAPIError("Video unavailable or no captions.")

        response = self.client.post(
            reverse("youtube_tools:index"),
            {"video_input": "https://www.youtube.com/watch?v=88QBQSWtiNM"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Video unavailable or no captions.")

    def test_detail_view(self):
        item = YouTubeTranscript.objects.create(
            video_id="88QBQSWtiNM",
            title="How To Sell Digital Products",
            duration_seconds=311,
            raw_data=SAMPLE_RAW_API_DATA,
        )
        response = self.client.get(reverse("youtube_tools:transcript_detail", kwargs={"pk": item.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "How To Sell Digital Products")
        self.assertContains(response, "Timed Captions")
        self.assertContains(response, "Clean Text")
        self.assertContains(response, "Chapters (2)")

    def test_export_txt(self):
        item = YouTubeTranscript.objects.create(
            video_id="88QBQSWtiNM",
            title="Shopify Guide",
            raw_data=SAMPLE_RAW_API_DATA,
        )
        response = self.client.get(
            reverse("youtube_tools:transcript_export", kwargs={"pk": item.pk, "export_format": "txt"})
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/plain; charset=utf-8")
        self.assertIn('attachment; filename="shopify-guide.txt"', response["Content-Disposition"])
        self.assertContains(response, "how to sell digital products")

    def test_export_srt(self):
        item = YouTubeTranscript.objects.create(
            video_id="88QBQSWtiNM",
            title="Shopify Guide",
            raw_data=SAMPLE_RAW_API_DATA,
        )
        response = self.client.get(
            reverse("youtube_tools:transcript_export", kwargs={"pk": item.pk, "export_format": "srt"})
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("00:00:00,440 --> 00:00:04,440", response.content.decode("utf-8"))

    def test_export_vtt(self):
        item = YouTubeTranscript.objects.create(
            video_id="88QBQSWtiNM",
            title="Shopify Guide",
            raw_data=SAMPLE_RAW_API_DATA,
        )
        response = self.client.get(
            reverse("youtube_tools:transcript_export", kwargs={"pk": item.pk, "export_format": "vtt"})
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("WEBVTT", response.content.decode("utf-8"))

    def test_export_json(self):
        item = YouTubeTranscript.objects.create(
            video_id="88QBQSWtiNM",
            title="Shopify Guide",
            raw_data=SAMPLE_RAW_API_DATA,
        )
        response = self.client.get(
            reverse("youtube_tools:transcript_export", kwargs={"pk": item.pk, "export_format": "json"})
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/json; charset=utf-8")

    def test_delete_view(self):
        item = YouTubeTranscript.objects.create(
            video_id="88QBQSWtiNM",
            title="To Delete",
            raw_data=SAMPLE_RAW_API_DATA,
        )
        response = self.client.post(reverse("youtube_tools:transcript_delete", kwargs={"pk": item.pk}))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(YouTubeTranscript.objects.filter(pk=item.pk).exists())


SAMPLE_VIDEO_PAYLOAD = {
    "id": "88QBQSWtiNM",
    "snippet": {
        "publishedAt": "2024-01-02T03:04:05Z",
        "channelId": "UC1234567890",
        "title": "How To Sell Digital Products On Shopify (2026 Tutorial)",
        "description": "In this Shopify Tutorial I will show you how to sell digital products.",
        "thumbnails": {
            "default": {"url": "https://i.ytimg.com/vi/88QBQSWtiNM/default.jpg"},
            "high": {"url": "https://i.ytimg.com/vi/88QBQSWtiNM/hqdefault.jpg"},
            "maxres": {"url": "https://i.ytimg.com/vi/88QBQSWtiNM/maxresdefault.jpg"},
        },
        "channelTitle": "How To Shopify",
        "tags": ["shopify", "digital products"],
    },
    "contentDetails": {
        "duration": "PT5M11S",
        "dimension": "2d",
        "definition": "hd",
        "caption": "true",
    },
    "statistics": {"viewCount": "1234567", "likeCount": "4200", "commentCount": "310"},
}


def _mock_http_response(payload: dict) -> MagicMock:
    response = MagicMock()
    response.__enter__.return_value = response
    response.__exit__.return_value = False
    response.read.return_value = json.dumps(payload).encode("utf-8")
    return response


class MetadataDurationTests(TestCase):
    def test_iso8601_durations(self):
        cases = {
            "PT45S": 45,
            "PT3M20S": 200,
            "PT1H5M": 3900,
            "PT1H23M45S": 5025,
            "PT0S": 0,
            "P0D": 0,
            "": 0,
            "not-a-duration": 0,
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(parse_iso8601_duration(value), expected)


class MetadataPayloadTests(TestCase):
    def test_build_metadata_fields(self):
        fields = build_metadata_fields(SAMPLE_VIDEO_PAYLOAD)
        self.assertEqual(fields["video_id"], "88QBQSWtiNM")
        self.assertEqual(fields["title"], "How To Sell Digital Products On Shopify (2026 Tutorial)")
        self.assertEqual(fields["channel_title"], "How To Shopify")
        self.assertEqual(fields["duration_seconds"], 311)
        self.assertEqual(fields["view_count"], 1234567)
        self.assertEqual(fields["tags"], ["shopify", "digital products"])
        self.assertIsNotNone(fields["published_at"])

    def test_missing_statistics_and_duration_default_to_zero(self):
        fields = build_metadata_fields({"id": "88QBQSWtiNM", "snippet": {"title": "No stats"}})
        self.assertEqual(fields["view_count"], 0)
        self.assertEqual(fields["duration_seconds"], 0)
        self.assertIsNone(fields["published_at"])


@override_settings(YOUTUBE_DATA_API_KEY="")
class MetadataAPITests(TestCase):
    def test_missing_api_key(self):
        with self.assertRaises(MetadataAPIError) as ctx:
            fetch_video_metadata("88QBQSWtiNM")
        self.assertIn("YOUTUBE_DATA_API_KEY", str(ctx.exception))

    @override_settings(YOUTUBE_DATA_API_KEY="secret-key")
    @patch("tools.youtube_tools.metadata_api.urllib.request.urlopen")
    def test_success(self, mock_urlopen):
        mock_urlopen.return_value = _mock_http_response({"items": [SAMPLE_VIDEO_PAYLOAD]})
        item = fetch_video_metadata("88QBQSWtiNM")
        self.assertEqual(item["id"], "88QBQSWtiNM")

    @override_settings(YOUTUBE_DATA_API_KEY="secret-key")
    @patch("tools.youtube_tools.metadata_api.urllib.request.urlopen")
    def test_no_items_returns_error(self, mock_urlopen):
        mock_urlopen.return_value = _mock_http_response({"items": []})
        with self.assertRaises(MetadataAPIError) as ctx:
            fetch_video_metadata("88QBQSWtiNM")
        self.assertIn("No video found", str(ctx.exception))

    @override_settings(YOUTUBE_DATA_API_KEY="secret-key")
    @patch("tools.youtube_tools.metadata_api.urllib.request.urlopen")
    def test_quota_exceeded(self, mock_urlopen):
        import urllib.error

        body = {"error": {"message": "Quota exceeded", "errors": [{"reason": "quotaExceeded"}]}}
        mock_urlopen.side_effect = urllib.error.HTTPError(
            "https://www.googleapis.com/youtube/v3/videos?key=secret-key",
            403,
            "Forbidden",
            {},
            io.BytesIO(json.dumps(body).encode("utf-8")),
        )
        with self.assertRaises(MetadataAPIError) as ctx:
            fetch_video_metadata("88QBQSWtiNM")
        message = str(ctx.exception)
        self.assertIn("quota", message.lower())
        self.assertNotIn("secret-key", message)


class VideoMetadataFormTests(TestCase):
    def test_extracts_video_id(self):
        form = VideoMetadataFetchForm(data={"video_input": "https://youtu.be/88QBQSWtiNM"})
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data["video_input"], "88QBQSWtiNM")

    def test_rejects_invalid_input(self):
        form = VideoMetadataFetchForm(data={"video_input": "invalid-link"})
        self.assertFalse(form.is_valid())
        self.assertIn("video_input", form.errors)


class YouTubeVideoMetadataModelTests(TestCase):
    def setUp(self):
        self.video = YouTubeVideoMetadata.objects.create(**build_metadata_fields(SAMPLE_VIDEO_PAYLOAD))

    def test_stored_fields(self):
        self.assertEqual(self.video.title, "How To Sell Digital Products On Shopify (2026 Tutorial)")
        self.assertEqual(self.video.view_count, 1234567)
        self.assertEqual(self.video.tags, ["shopify", "digital products"])

    def test_formatted_properties(self):
        self.assertEqual(self.video.formatted_duration, "05:11")
        self.assertEqual(self.video.formatted_views, "1,234,567")
        self.assertEqual(self.video.formatted_likes, "4,200")
        self.assertEqual(self.video.formatted_comments, "310")
        self.assertEqual(self.video.definition, "HD")
        self.assertEqual(self.video.dimension, "2D")
        self.assertTrue(self.video.has_captions)
        self.assertEqual(self.video.tags_comma_separated, "shopify, digital products")
        self.assertEqual(
            self.video.best_thumbnail_url,
            "https://i.ytimg.com/vi/88QBQSWtiNM/maxresdefault.jpg",
        )

    def test_thumbnail_fallback_and_missing_stats(self):
        video = YouTubeVideoMetadata.objects.create(
            video_id="abcdefghijk",
            thumbnails={"medium": {"url": "https://i.ytimg.com/vi/abcdefghijk/mqdefault.jpg"}},
            raw_data={},
        )
        self.assertEqual(video.best_thumbnail_url, "https://i.ytimg.com/vi/abcdefghijk/mqdefault.jpg")
        self.assertEqual(video.like_count, 0)
        self.assertEqual(video.formatted_likes, "0")


class MetadataViewTests(TestCase):
    def setUp(self):
        self.client = Client()

    def test_index_get(self):
        response = self.client.get(reverse("youtube_metadata:index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "YouTube Video Metadata")
        self.assertContains(response, "Get Metadata")

    @patch("tools.youtube_tools.views.fetch_video_metadata")
    def test_post_creates_record(self, mock_fetch):
        mock_fetch.return_value = SAMPLE_VIDEO_PAYLOAD

        response = self.client.post(
            reverse("youtube_metadata:index"),
            {"video_input": "https://www.youtube.com/watch?v=88QBQSWtiNM"},
        )
        self.assertEqual(response.status_code, 302)

        record = YouTubeVideoMetadata.objects.get(video_id="88QBQSWtiNM")
        self.assertRedirects(response, reverse("youtube_metadata:detail", kwargs={"pk": record.pk}))

    @patch("tools.youtube_tools.views.fetch_video_metadata")
    def test_cached_record_skips_api(self, mock_fetch):
        record = YouTubeVideoMetadata.objects.create(**build_metadata_fields(SAMPLE_VIDEO_PAYLOAD))

        response = self.client.post(
            reverse("youtube_metadata:index"),
            {"video_input": "88QBQSWtiNM"},
        )
        self.assertRedirects(response, reverse("youtube_metadata:detail", kwargs={"pk": record.pk}))
        mock_fetch.assert_not_called()

    @patch("tools.youtube_tools.views.fetch_video_metadata")
    def test_force_refresh_updates_existing(self, mock_fetch):
        record = YouTubeVideoMetadata.objects.create(video_id="88QBQSWtiNM", title="Old title")
        mock_fetch.return_value = SAMPLE_VIDEO_PAYLOAD

        response = self.client.post(
            reverse("youtube_metadata:index"),
            {"video_input": "88QBQSWtiNM", "force_refresh": "on"},
        )
        self.assertEqual(response.status_code, 302)
        mock_fetch.assert_called_once()

        record.refresh_from_db()
        self.assertEqual(record.title, "How To Sell Digital Products On Shopify (2026 Tutorial)")
        self.assertEqual(YouTubeVideoMetadata.objects.count(), 1)

    @patch("tools.youtube_tools.views.fetch_video_metadata")
    def test_post_api_error(self, mock_fetch):
        mock_fetch.side_effect = MetadataAPIError("YouTube Data API quota exceeded for today.")

        response = self.client.post(
            reverse("youtube_metadata:index"),
            {"video_input": "88QBQSWtiNM"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "quota exceeded")

    def test_detail_view(self):
        record = YouTubeVideoMetadata.objects.create(**build_metadata_fields(SAMPLE_VIDEO_PAYLOAD))

        response = self.client.get(reverse("youtube_metadata:detail", kwargs={"pk": record.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "How To Sell Digital Products On Shopify")
        self.assertContains(response, "Download Thumbnail")
        self.assertContains(response, "Properties")
        self.assertContains(response, "video_input=88QBQSWtiNM")

    def test_delete_view(self):
        record = YouTubeVideoMetadata.objects.create(video_id="88QBQSWtiNM", title="To Delete")

        response = self.client.post(reverse("youtube_metadata:delete", kwargs={"pk": record.pk}))
        self.assertRedirects(response, reverse("youtube_metadata:index"))
        self.assertFalse(YouTubeVideoMetadata.objects.filter(pk=record.pk).exists())

    def test_thumbnail_without_url_returns_404(self):
        record = YouTubeVideoMetadata.objects.create(video_id="88QBQSWtiNM", thumbnails={})
        response = self.client.get(reverse("youtube_metadata:thumbnail", kwargs={"pk": record.pk}))
        self.assertEqual(response.status_code, 404)

    @patch("tools.youtube_tools.views.urllib.request.urlopen")
    def test_thumbnail_download(self, mock_urlopen):
        record = YouTubeVideoMetadata.objects.create(**build_metadata_fields(SAMPLE_VIDEO_PAYLOAD))
        image_response = MagicMock()
        image_response.__enter__.return_value = image_response
        image_response.__exit__.return_value = False
        image_response.read.return_value = b"\xff\xd8\xff\xe0fake-jpeg"
        image_response.headers.get.return_value = "image/jpeg"
        mock_urlopen.return_value = image_response

        response = self.client.get(reverse("youtube_metadata:thumbnail", kwargs={"pk": record.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/jpeg")
        self.assertIn("attachment; filename=", response["Content-Disposition"])
        self.assertTrue(response["Content-Disposition"].endswith('-thumbnail.jpg"'))

