import os
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse

from core.tool_registry import get_registered_tools, get_tool_by_slug, get_tool_categories
from tools.audio_tools.forms import SaveLessonForm
from tools.audio_tools.manifest import PRONUNCIATION_PLAYER, TOOLS
from tools.audio_tools.models import SavedLesson
from tools.audio_tools.srt_utils import (
    parse_srt,
    seconds_to_timecode,
    timecode_to_seconds,
)
from tools.audio_tools.views import MAX_UPLOAD_BYTES

SAMPLE_SRT_CONTENT = """1
00:00:01,000 --> 00:00:04,500
Hello, welcome to this pronunciation practice lesson.

2
00:00:05,000 --> 00:00:09,200
<i>Shadowing</i> helps you master English rhythm and intonation.
"""


class ManifestRegistrationTests(TestCase):
    """Test tool manifest definition and platform registration."""

    def test_manifest_attributes(self):
        self.assertEqual(PRONUNCIATION_PLAYER.slug, "pronunciation_player")
        self.assertEqual(PRONUNCIATION_PLAYER.name, "Pronunciation & Shadowing Player")
        self.assertEqual(PRONUNCIATION_PLAYER.category, "Audio")
        self.assertIn("shadowing", PRONUNCIATION_PLAYER.keywords)
        self.assertIn(PRONUNCIATION_PLAYER, TOOLS)

    def test_tool_discovered_by_registry(self):
        registered = get_registered_tools()
        slugs = [t.slug for t in registered]
        self.assertIn("pronunciation_player", slugs)

        tool = get_tool_by_slug("pronunciation_player")
        self.assertIsNotNone(tool)
        self.assertEqual(tool.slug, "pronunciation_player")

        categories = get_tool_categories()
        self.assertIn("Audio", categories)


class SrtUtilsTests(TestCase):
    """Test Python-side SRT parsing and timecode conversions."""

    def test_timecode_to_seconds(self):
        self.assertAlmostEqual(timecode_to_seconds("00:00:00,000"), 0.0)
        self.assertAlmostEqual(timecode_to_seconds("00:01:23,456"), 83.456)
        self.assertAlmostEqual(timecode_to_seconds("01:00:00.500"), 3600.5)
        # WebVTT allows omitting the hours component
        self.assertAlmostEqual(timecode_to_seconds("01:23.456"), 83.456)

    def test_timecode_to_seconds_invalid(self):
        with self.assertRaises(ValueError):
            timecode_to_seconds("not-a-timestamp")

    def test_seconds_to_timecode(self):
        self.assertEqual(seconds_to_timecode(0), "00:00:00,000")
        self.assertEqual(seconds_to_timecode(83.456), "00:01:23,456")
        self.assertEqual(seconds_to_timecode(3661.125), "01:01:01,125")
        # Rounding up must carry into the next minute/hour, not clamp at 999ms
        self.assertEqual(seconds_to_timecode(59.9996), "00:01:00,000")
        self.assertEqual(seconds_to_timecode(3599.9999), "01:00:00,000")

    def test_parse_srt_valid(self):
        cues = parse_srt(SAMPLE_SRT_CONTENT)
        self.assertEqual(len(cues), 2)
        self.assertEqual(cues[0]["index"], 1)
        self.assertEqual(cues[0]["start"], 1.0)
        self.assertEqual(cues[0]["end"], 4.5)
        self.assertEqual(cues[0]["text"], "Hello, welcome to this pronunciation practice lesson.")
        # HTML tag stripped:
        self.assertEqual(cues[1]["text"], "Shadowing helps you master English rhythm and intonation.")

    def test_parse_webvtt_without_hours(self):
        vtt = "WEBVTT\n\n00:01.000 --> 00:02.500\nHello there.\n"
        cues = parse_srt(vtt)
        self.assertEqual(len(cues), 1)
        self.assertAlmostEqual(cues[0]["start"], 1.0)
        self.assertAlmostEqual(cues[0]["end"], 2.5)
        self.assertEqual(cues[0]["text"], "Hello there.")

    def test_parse_srt_empty_or_malformed(self):
        self.assertEqual(parse_srt(""), [])
        self.assertEqual(parse_srt("Just random text without timecodes"), [])


class ModelAndStorageTests(TestCase):
    """Test SavedLesson model creation, dictionary output, and file cleanup."""

    def setUp(self):
        audio_content = b"fake-audio-bytes-for-test"
        srt_content = SAMPLE_SRT_CONTENT.encode("utf-8")

        self.audio_file = SimpleUploadedFile("speech.mp3", audio_content, content_type="audio/mpeg")
        self.srt_file = SimpleUploadedFile("transcript.srt", srt_content, content_type="text/plain")

    def test_create_and_delete_saved_lesson(self):
        lesson = SavedLesson.objects.create(
            title="Test Pronunciation Drill",
            audio_file=self.audio_file,
            srt_file=self.srt_file,
            duration_seconds=9.2,
            cue_count=2,
        )

        self.assertEqual(str(lesson), "Test Pronunciation Drill")
        audio_path = lesson.audio_file.path
        srt_path = lesson.srt_file.path

        self.assertTrue(os.path.exists(audio_path))
        self.assertTrue(os.path.exists(srt_path))

        data = lesson.to_dict()
        self.assertEqual(data["title"], "Test Pronunciation Drill")
        self.assertEqual(data["cue_count"], 2)
        self.assertTrue(data["audio_url"].endswith(".mp3"))

        # Deleting the lesson should remove files from disk
        lesson.delete()
        self.assertFalse(os.path.exists(audio_path))
        self.assertFalse(os.path.exists(srt_path))


class FormValidationTests(TestCase):
    """Test SaveLessonForm validation rules."""

    def test_valid_form(self):
        audio = SimpleUploadedFile("dialogue.mp3", b"audio-data", content_type="audio/mpeg")
        srt = SimpleUploadedFile("dialogue.srt", SAMPLE_SRT_CONTENT.encode("utf-8"), content_type="text/plain")
        form = SaveLessonForm(
            data={"title": "Valid Lesson", "duration_seconds": 10.0, "cue_count": 2},
            files={"audio_file": audio, "srt_file": srt},
        )
        self.assertTrue(form.is_valid(), form.errors)
        instance = form.save()
        self.assertEqual(instance.cue_count, 2)
        instance.delete()

    def test_invalid_audio_extension(self):
        bad_audio = SimpleUploadedFile("danger.exe", b"binary", content_type="application/octet-stream")
        srt = SimpleUploadedFile("dialogue.srt", SAMPLE_SRT_CONTENT.encode("utf-8"), content_type="text/plain")
        form = SaveLessonForm(
            data={"title": "Invalid Lesson"},
            files={"audio_file": bad_audio, "srt_file": srt},
        )
        self.assertFalse(form.is_valid())
        self.assertIn("audio_file", form.errors)

    def test_webvtt_file_is_accepted(self):
        audio = SimpleUploadedFile("speech.wav", b"riff-wav-data", content_type="audio/wav")
        vtt = SimpleUploadedFile(
            "dialogue.vtt",
            b"WEBVTT\n\n00:01.000 --> 00:02.500\nHello there.\n",
            content_type="text/vtt",
        )
        form = SaveLessonForm(
            data={"title": "VTT Lesson"},
            files={"audio_file": audio, "srt_file": vtt},
        )
        self.assertTrue(form.is_valid(), form.errors)
        instance = form.save()
        self.assertEqual(instance.cue_count, 1)
        instance.delete()

    def test_invalid_srt_content(self):
        audio = SimpleUploadedFile("speech.wav", b"riff-wav-data", content_type="audio/wav")
        bad_srt = SimpleUploadedFile("dialogue.srt", b"No timestamps here at all", content_type="text/plain")
        form = SaveLessonForm(
            data={"title": "Bad SRT Lesson"},
            files={"audio_file": audio, "srt_file": bad_srt},
        )
        self.assertFalse(form.is_valid())
        self.assertIn("srt_file", form.errors)


class ViewsTests(TestCase):
    """Test HTTP endpoints and templates for the pronunciation player."""

    def setUp(self):
        self.client = Client()

    def test_player_view_renders_ok(self):
        url = reverse("pronunciation_player:player")
        self.assertEqual(url, "/tools/pronunciation_player/")

        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tools/audio_tools/player.html")
        content = response.content.decode("utf-8")
        self.assertIn("Pronunciation &amp; Shadowing Player", content)
        self.assertIn("Loop Sentence", content)
        self.assertIn("Auto-Pause", content)
        self.assertIn("sample_speech.wav", content)
        self.assertIn("sample_speech.srt", content)
        self.assertIn("srt_parser.js", content)
        self.assertIn("player.js", content)

    def test_homepage_shows_pronunciation_tool_card(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        content = response.content.decode("utf-8")
        self.assertIn("Pronunciation &amp; Shadowing Player", content)
        self.assertIn("/tools/pronunciation_player/", content)

    def test_save_and_load_and_delete_lesson_ajax(self):
        audio = SimpleUploadedFile("drill.mp3", b"test-audio-bytes", content_type="audio/mpeg")
        srt = SimpleUploadedFile("drill.srt", SAMPLE_SRT_CONTENT.encode("utf-8"), content_type="text/plain")

        # 1. Save Lesson AJAX
        save_url = reverse("pronunciation_player:save_lesson")
        save_res = self.client.post(
            save_url,
            {"title": "AJAX Drill", "audio_file": audio, "srt_file": srt},
            headers={"x-requested-with": "XMLHttpRequest"},
        )
        self.assertEqual(save_res.status_code, 200)
        data = save_res.json()
        self.assertTrue(data["success"])
        lesson_id = data["lesson"]["id"]

        # 2. Load Lesson JSON with SRT content
        load_url = reverse("pronunciation_player:load_lesson", args=[lesson_id])
        load_res = self.client.get(f"{load_url}?content=1")
        self.assertEqual(load_res.status_code, 200)
        load_data = load_res.json()
        self.assertTrue(load_data["success"])
        self.assertEqual(load_data["lesson"]["title"], "AJAX Drill")
        self.assertIn("Shadowing", load_data["lesson"]["srt_content"])

        # 3. Delete Lesson AJAX
        delete_url = reverse("pronunciation_player:delete_lesson", args=[lesson_id])
        delete_res = self.client.post(
            delete_url,
            headers={"x-requested-with": "XMLHttpRequest"},
        )
        self.assertEqual(delete_res.status_code, 200)
        delete_data = delete_res.json()
        self.assertTrue(delete_data["success"])

        # 4. Verify gone
        self.assertFalse(SavedLesson.objects.filter(id=lesson_id).exists())

    def test_oversized_upload_rejected(self):
        save_url = reverse("pronunciation_player:save_lesson")
        response = self.client.post(
            save_url,
            {},
            CONTENT_LENGTH=str(MAX_UPLOAD_BYTES + 1),
            headers={"x-requested-with": "XMLHttpRequest"},
        )
        self.assertEqual(response.status_code, 413)
        self.assertFalse(response.json()["success"])

    def test_load_lesson_returns_utf8_srt_content(self):
        srt = SimpleUploadedFile(
            "unicode.srt",
            "1\n00:00:01,000 --> 00:00:02,000\nCaf\u00e9 \u2014 na\u00efve r\u00e9sum\u00e9\n".encode("utf-8"),
            content_type="text/plain",
        )
        lesson = SavedLesson.objects.create(
            title="Unicode Lesson",
            audio_file=SimpleUploadedFile("unicode.mp3", b"audio", content_type="audio/mpeg"),
            srt_file=srt,
        )
        try:
            load_url = reverse("pronunciation_player:load_lesson", args=[lesson.id])
            response = self.client.get(f"{load_url}?content=1")
            self.assertEqual(response.status_code, 200)
            self.assertIn("Caf\u00e9 \u2014 na\u00efve r\u00e9sum\u00e9", response.json()["lesson"]["srt_content"])
        finally:
            lesson.delete()

    def test_load_nonexistent_lesson_404(self):
        load_url = reverse("pronunciation_player:load_lesson", args=[99999])
        response = self.client.get(load_url)
        self.assertEqual(response.status_code, 404)
        self.assertFalse(response.json()["success"])
