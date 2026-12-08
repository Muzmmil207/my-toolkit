import datetime
import html
import io
import json
import os
import re
import urllib.error
from unittest.mock import MagicMock, patch

from django.core.cache import cache
from django.core.files.base import ContentFile
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from . import edge_client, elevenlabs_client, tts_service
from .models import ElevenLabsKeyStatus, TTSGeneration, TTSVoicePreset, hash_api_key, mask_api_key


class TestElevenLabsClient(TestCase):
    def test_hash_and_mask_api_key(self):
        key = "sk_1234567890abcdef12345678"
        h = hash_api_key(key)
        self.assertEqual(len(h), 64)
        m = mask_api_key(key)
        self.assertEqual(m, "sk_1...5678")

    @patch("urllib.request.urlopen")
    def test_fetch_subscription_info_success(self, mock_urlopen):
        mock_resp = MagicMock()
        mock_resp.read.return_value = json.dumps({
            "tier": "starter",
            "character_count": 2500,
            "character_limit": 30000,
            "next_character_count_reset_unix": 1750000000,
            "status": "active"
        }).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        info = elevenlabs_client.fetch_subscription_info("valid_key")
        self.assertEqual(info["character_count"], 2500)
        self.assertEqual(info["character_limit"], 30000)
        self.assertEqual(info["tier"], "starter")

    @patch("urllib.request.urlopen")
    def test_fetch_subscription_info_quota_exceeded(self, mock_urlopen):
        error_body = json.dumps({
            "detail": {"status": "quota_exceeded", "message": "You reached your limit"}
        }).encode("utf-8")
        fp = io.BytesIO(error_body)
        mock_urlopen.side_effect = urllib.error.HTTPError(
            url="http://test", code=429, msg="Too Many Requests", hdrs={}, fp=fp
        )

        with self.assertRaises(elevenlabs_client.ElevenLabsQuotaExceededError):
            elevenlabs_client.fetch_subscription_info("key_with_no_quota")

    @patch("urllib.request.urlopen")
    def test_synthesize_speech_success(self, mock_urlopen):
        mock_resp = MagicMock()
        mock_resp.read.return_value = b"\xff\xfb\x90\x00" * 20  # Mock MP3 frame bytes
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        audio = elevenlabs_client.synthesize_speech(
            text="Hello world",
            voice_id="21m00Tcm4TlvDq8ikWAM",
            api_key="valid_key",
        )
        self.assertTrue(len(audio) > 0)


class TestVoiceLibrary(TestCase):
    def setUp(self):
        cache.clear()

    def test_default_voice_is_aidan(self):
        self.assertEqual(elevenlabs_client.DEFAULT_VOICE_ID, "EOVAuWqgSZN2Oel78Psj")
        self.assertEqual(elevenlabs_client.get_default_voices()[0]["name"], "Aidan")

    @patch("urllib.request.urlopen")
    def test_fetch_shared_voices_parses_and_paginates(self, mock_urlopen):
        mock_resp = MagicMock()
        mock_resp.read.return_value = json.dumps({
            "voices": [{
                "voice_id": "vid1",
                "name": "Aidan",
                "accent": "american",
                "gender": "male",
                "age": "young",
                "use_case": "conversational",
                "descriptive": "social media",
                "category": "professional",
            }],
            "has_more": True,
            "total_count": 9000,
        }).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        result = elevenlabs_client.fetch_shared_voices("key", search="aidan", page=1)

        self.assertEqual(result["voices"][0]["voice_id"], "vid1")
        self.assertEqual(result["voices"][0]["labels"], "american, male, young, conversational, social media")
        self.assertTrue(result["has_more"])
        self.assertEqual(result["total_count"], 9000)
        req = mock_urlopen.call_args[0][0]
        self.assertIn("/v1/shared-voices", req.full_url)
        self.assertIn("search=aidan", req.full_url)
        self.assertIn("page=1", req.full_url)
        self.assertEqual(req.get_header("Xi-api-key"), "key")

    @patch("urllib.request.urlopen")
    def test_fetch_shared_voices_surfaces_http_error(self, mock_urlopen):
        body = json.dumps({
            "detail": {"status": "missing_permissions", "message": "Voice Library is not available on your plan"}
        }).encode("utf-8")
        mock_urlopen.side_effect = urllib.error.HTTPError(
            "http://test", 403, "Forbidden", {}, io.BytesIO(body)
        )

        with self.assertRaises(elevenlabs_client.ElevenLabsError) as ctx:
            elevenlabs_client.fetch_shared_voices("key")

        self.assertIn("Voice Library is not available", str(ctx.exception))

    @patch("urllib.request.urlopen")
    def test_fetch_models_filters_tts_capable_and_orders(self, mock_urlopen):
        mock_resp = MagicMock()
        mock_resp.read.return_value = json.dumps([
            {"model_id": "eleven_multilingual_v2", "name": "Multilingual v2", "can_do_text_to_speech": True},
            {"model_id": "eleven_english_sts_v2", "name": "STS", "can_do_text_to_speech": False},
            {"model_id": "eleven_v3", "name": "v3", "can_do_text_to_speech": True},
            {"model_id": "eleven_v4", "name": "v4", "can_do_text_to_speech": True, "requires_alpha_access": True},
        ]).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        models = elevenlabs_client.fetch_models("key")

        self.assertEqual([m["model_id"] for m in models], ["eleven_v3", "eleven_multilingual_v2"])
        self.assertEqual(elevenlabs_client.pick_default_model(models), "eleven_v3")

    @patch("urllib.request.urlopen")
    def test_fetch_account_voices(self, mock_urlopen):
        mock_resp = MagicMock()
        mock_resp.read.return_value = json.dumps({
            "voices": [{
                "voice_id": "acc1",
                "name": "Rachel",
                "category": "premade",
                "labels": {"accent": "american"},
            }]
        }).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        voices = elevenlabs_client.fetch_voices("key", use_cache=False)

        self.assertEqual(voices[0]["voice_id"], "acc1")
        self.assertEqual(voices[0]["labels"], "american")
        req = mock_urlopen.call_args[0][0]
        self.assertIn("/v1/voices", req.full_url)


class TestEdgeClient(TestCase):
    def test_get_default_voices(self):
        voices = edge_client.get_default_voices()
        self.assertTrue(len(voices) > 0)
        voice_ids = [v["voice_id"] for v in voices]
        self.assertIn("en-US-JennyNeural", voice_ids)

    def test_resolve_voice_id_falls_back_for_non_edge_ids(self):
        self.assertEqual(edge_client.resolve_voice_id("en-US-GuyNeural"), "en-US-GuyNeural")
        self.assertEqual(edge_client.resolve_voice_id("EOVAuWqgSZN2Oel78Psj"), "en-US-JennyNeural")
        self.assertEqual(edge_client.resolve_voice_id(""), "en-US-JennyNeural")

    def test_synthesize_speech_edge(self):
        # Edge-TTS live call or async communication test
        audio = edge_client.synthesize_speech("Unit testing edge tts.", voice_id="en-US-JennyNeural")
        self.assertTrue(len(audio) > 0)
        self.assertIsInstance(audio, bytes)


@override_settings(ELEVENLABS_API_KEYS=[])
class TestTTSService(TestCase):
    def test_split_text_into_chunks(self):
        # Short text should return a single chunk
        chunks = tts_service.split_text_into_chunks("Short single paragraph text.")
        self.assertEqual(len(chunks), 1)

        # Very long text should split cleanly on sentences
        long_paragraph = "This is sentence one. " * 150
        chunks = tts_service.split_text_into_chunks(long_paragraph, max_chars=500)
        self.assertTrue(len(chunks) > 1)
        for chunk in chunks:
            self.assertLessEqual(len(chunk), 500)

    @override_settings(ELEVENLABS_API_KEYS=["key_alpha_123", "key_beta_456"])
    def test_key_rotation_selection(self):
        # Set up Key Alpha with 200 chars remaining
        k1_hash = hash_api_key("key_alpha_123")
        rec1 = ElevenLabsKeyStatus.objects.create(
            key_hash=k1_hash,
            masked_key="key_..._123",
            character_count=9800,
            character_limit=10000,
            is_exhausted=False,
            last_checked_at=timezone.now(),
        )

        # Set up Key Beta with 5000 chars remaining
        k2_hash = hash_api_key("key_beta_456")
        rec2 = ElevenLabsKeyStatus.objects.create(
            key_hash=k2_hash,
            masked_key="key_..._456",
            character_count=5000,
            character_limit=10000,
            is_exhausted=False,
            last_checked_at=timezone.now(),
        )

        manager = tts_service.KeyRotationManager()
        eligible = manager.get_eligible_keys()
        self.assertEqual(len(eligible), 2)

        # For text of 1000 chars, Alpha doesn't fit (only 200 remaining), Beta should be picked
        best = manager.pick_best_key(1000)
        self.assertIsNotNone(best)
        self.assertEqual(best[0], "key_beta_456")

    @override_settings(ELEVENLABS_API_KEYS=["key_exhausted_999"])
    @patch("tools.tts_tools.edge_client.synthesize_speech")
    def test_auto_fallback_to_edge_when_all_keys_exhausted(self, mock_edge_synth):
        mock_edge_synth.return_value = b"\xff\xfb\x90\x00" * 30

        k_hash = hash_api_key("key_exhausted_999")
        ElevenLabsKeyStatus.objects.create(
            key_hash=k_hash,
            masked_key="key_..._999",
            character_count=10000,
            character_limit=10000,
            is_exhausted=True,
            reset_at=timezone.now() + datetime.timedelta(days=15),
            last_checked_at=timezone.now(),
        )

        generation, meta = tts_service.synthesize_and_save(
            text="Testing seamless failover.",
            provider="elevenlabs",
        )
        self.assertEqual(generation.provider_used, "edge_tts")
        self.assertTrue(generation.fallback_occurred)
        self.assertTrue(meta["fallback_occurred"])
        self.assertTrue(mock_edge_synth.called)

    @override_settings(ELEVENLABS_API_KEYS=["key_alpha_123"])
    @patch("tools.tts_tools.elevenlabs_client.synthesize_speech")
    def test_service_uses_aidan_as_default_voice(self, mock_synth):
        mock_synth.return_value = b"\xff\xfb\x90\x00" * 20
        ElevenLabsKeyStatus.objects.create(
            key_hash=hash_api_key("key_alpha_123"),
            masked_key="key_..._123",
            character_count=0,
            character_limit=10000,
            is_exhausted=False,
            last_checked_at=timezone.now(),
        )

        generation, _ = tts_service.synthesize_and_save(text="Hello default voice.", provider="elevenlabs")

        self.assertEqual(generation.provider_used, "elevenlabs")
        self.assertEqual(generation.voice_id, elevenlabs_client.DEFAULT_VOICE_ID)
        self.assertEqual(generation.voice_name, "Aidan")

    @patch("tools.tts_tools.edge_client.synthesize_speech")
    def test_unformatted_raw_text_preserved_verbatim(self, mock_edge_synth):
        mock_edge_synth.return_value = b"\xff\xfb\x90\x00" * 20
        raw_text = "  \n\nLine 1: 'Hello \"World\"'!\n\tLine 2: Tabbed text.\nLine 3: Trailing spaces.   \n"

        generation, _ = tts_service.synthesize_and_save(
            text=raw_text,
            provider="edge_tts",
        )

        # Ensure exact unformatted text is saved without strip or modification
        self.assertEqual(generation.text, raw_text)
        self.assertEqual(generation.character_count, len(raw_text))

    @patch("tools.tts_tools.edge_client.synthesize_speech")
    def test_edge_rejects_elevenlabs_voice_id(self, mock_edge_synth):
        mock_edge_synth.return_value = b"\xff\xfb\x90\x00" * 20

        generation, _ = tts_service.synthesize_and_save(
            text="Hi there.",
            provider="edge_tts",
            voice_id="EOVAuWqgSZN2Oel78Psj",
            voice_name="Aidan",
        )

        self.assertEqual(mock_edge_synth.call_args.kwargs["voice_id"], "en-US-JennyNeural")
        self.assertEqual(generation.voice_id, "en-US-JennyNeural")
        self.assertEqual(generation.voice_name, "Jenny")


@override_settings(ELEVENLABS_API_KEYS=[])
class TestTTSViews(TestCase):
    def setUp(self):
        self.client = Client()

    def test_index_view(self):
        resp = self.client.get("/tools/text_to_speech/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Text-to-Speech Studio")
        self.assertContains(resp, "ElevenLabs (AI Cloud)")
        self.assertContains(resp, "Microsoft Edge (Free Neural)")

    def test_preset_settings_embedded_as_valid_json(self):
        TTSVoicePreset.objects.create(
            name="Rate Preset", provider="edge_tts", voice_id="en-US-GuyNeural",
            voice_name="Guy", settings_json={"rate": "+30%", "pitch": "+0Hz"},
        )
        body = self.client.get("/tools/text_to_speech/").content.decode("utf-8")
        settings_attr = re.search(r'data-settings="([^"]*)"', body).group(1)
        self.assertEqual(json.loads(html.unescape(settings_attr)), {"rate": "+30%", "pitch": "+0Hz"})

    def test_generate_rejects_unknown_provider(self):
        resp = self.client.post(
            "/tools/text_to_speech/api/generate/",
            data=json.dumps({"text": "hello", "provider": "bogus"}),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(TTSGeneration.objects.exists())

    def test_generate_rejects_non_dict_json(self):
        resp = self.client.post(
            "/tools/text_to_speech/api/generate/",
            data="[]",
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)

    def test_list_voices_edge(self):
        resp = self.client.get("/tools/text_to_speech/api/voices/?provider=edge_tts")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "success")
        self.assertTrue(len(data["voices"]) > 0)

    @patch("tools.tts_tools.elevenlabs_client.fetch_shared_voices")
    def test_list_voices_library_success(self, mock_fetch):
        mock_fetch.return_value = {
            "voices": [{"voice_id": "vid1", "name": "Aidan", "labels": "", "category": "library"}],
            "has_more": True,
            "total_count": 9000,
            "page": 0,
        }
        resp = self.client.get("/tools/text_to_speech/api/voices/?source=library")

        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "success")
        self.assertEqual(data["voices"][0]["voice_id"], "vid1")
        self.assertTrue(data["has_more"])

    @patch("tools.tts_tools.elevenlabs_client.fetch_voices")
    def test_list_voices_account_search(self, mock_fetch):
        mock_fetch.return_value = [
            {"voice_id": "v1", "name": "Rachel", "labels": "calm", "category": "premade"},
            {"voice_id": "v2", "name": "Adam", "labels": "deep", "category": "premade"},
        ]
        resp = self.client.get("/tools/text_to_speech/api/voices/?source=account&search=adam")

        self.assertEqual([v["voice_id"] for v in resp.json()["voices"]], ["v2"])

    @patch("tools.tts_tools.elevenlabs_client.fetch_shared_voices")
    def test_list_voices_refresh_bypasses_cache(self, mock_fetch):
        mock_fetch.return_value = {"voices": [], "has_more": False, "total_count": 0, "page": 0}
        self.client.get("/tools/text_to_speech/api/voices/?source=library&refresh=1")

        self.assertFalse(mock_fetch.call_args.kwargs["use_cache"])

    @patch("tools.tts_tools.elevenlabs_client.fetch_shared_voices")
    def test_list_voices_library_error_is_visible(self, mock_fetch):
        mock_fetch.side_effect = elevenlabs_client.ElevenLabsError("Voice Library requires a paid plan")
        resp = self.client.get("/tools/text_to_speech/api/voices/?source=library")

        self.assertEqual(resp.status_code, 502)
        self.assertEqual(resp.json()["status"], "error")
        self.assertIn("paid plan", resp.json()["message"])

    @patch("tools.tts_tools.edge_client.synthesize_speech")
    def test_generate_speech_ajax(self, mock_edge_synth):
        mock_edge_synth.return_value = b"\xff\xfb\x90\x00" * 25

        payload = {
            "text": "Hello, this is a test speech generation.",
            "provider": "edge_tts",
            "voice_id": "en-US-JennyNeural",
            "voice_name": "Jenny",
            "settings": {"rate": "+0%", "pitch": "+0Hz"},
        }
        resp = self.client.post(
            "/tools/text_to_speech/api/generate/",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "success")
        self.assertIn("generation", data)
        self.assertEqual(data["generation"]["provider_used"], "edge_tts")

        gen_id = data["generation"]["id"]
        self.assertTrue(TTSGeneration.objects.filter(pk=gen_id).exists())

    @patch("tools.tts_tools.edge_client.synthesize_speech")
    def test_generate_speech_preserves_unformatted_text_verbatim(self, mock_edge_synth):
        mock_edge_synth.return_value = b"\xff\xfb\x90\x00" * 25
        raw_text = "  Paragraph 1\n\n\tIndented line with 'quotes' & special <characters>.\nTrailing text.  "

        payload = {
            "text": raw_text,
            "provider": "edge_tts",
            "voice_id": "en-US-JennyNeural",
            "voice_name": "Jenny",
            "settings": {"rate": "+0%", "pitch": "+0Hz"},
        }
        resp = self.client.post(
            "/tools/text_to_speech/api/generate/",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["generation"]["text"], raw_text)

        saved = TTSGeneration.objects.get(pk=data["generation"]["id"])
        self.assertEqual(saved.text, raw_text)

    def test_index_renders_raw_text_holder_and_buttons(self):
        gen = TTSGeneration.objects.create(
            title="Clip with raw text",
            text="Raw verbatim content\nLine 2",
            character_count=28,
            provider_used="edge_tts",
            voice_id="en-US-JennyNeural",
            voice_name="Jenny",
        )
        gen.audio_file.save("test_view.mp3", ContentFile(b"fake audio bytes"), save=True)
        try:
            resp = self.client.get("/tools/text_to_speech/")
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, "raw-text-content")
            self.assertContains(resp, "copy-history-btn")
            self.assertContains(resp, "load-history-btn")
            self.assertContains(resp, "Raw verbatim content\nLine 2")
        finally:
            if gen.audio_file and os.path.exists(gen.audio_file.path):
                os.remove(gen.audio_file.path)

    def test_preset_rejects_non_dict_json(self):
        resp = self.client.post(
            "/tools/text_to_speech/api/presets/",
            data="[]",
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)

    def test_manage_preset_and_delete(self):
        payload = {
            "name": "My Custom Voice",
            "provider": "elevenlabs",
            "voice_id": "21m00Tcm4TlvDq8ikWAM",
            "voice_name": "Rachel",
            "model_id": "eleven_multilingual_v2",
            "settings": {"stability": 0.65, "similarity_boost": 0.8},
            "is_default": True,
        }
        resp = self.client.post(
            "/tools/text_to_speech/api/presets/",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "success")
        preset_id = data["preset"]["id"]

        preset = TTSVoicePreset.objects.get(pk=preset_id)
        self.assertEqual(preset.name, "My Custom Voice")
        self.assertTrue(preset.is_default)

        # Delete preset
        del_resp = self.client.post(f"/tools/text_to_speech/api/presets/{preset_id}/delete/")
        self.assertEqual(del_resp.status_code, 200)
        self.assertFalse(TTSVoicePreset.objects.filter(pk=preset_id).exists())

    def test_delete_generation_cleans_file(self):
        gen = TTSGeneration.objects.create(
            title="Clip for deletion",
            text="Delete me",
            character_count=9,
            provider_used="edge_tts",
            voice_id="en-US-JennyNeural",
            voice_name="Jenny",
        )
        gen.audio_file.save("test_delete.mp3", ContentFile(b"fake audio bytes"), save=True)
        file_path = gen.audio_file.path
        self.assertTrue(os.path.exists(file_path))

        resp = self.client.post(f"/tools/text_to_speech/api/generations/{gen.pk}/delete/")
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(TTSGeneration.objects.filter(pk=gen.pk).exists())
        self.assertFalse(os.path.exists(file_path))
