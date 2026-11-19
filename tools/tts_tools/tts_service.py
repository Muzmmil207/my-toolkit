import datetime
import os
import re
import uuid
from typing import Any

from django.conf import settings
from django.core.files.base import ContentFile
from django.utils import timezone

from . import edge_client
from . import elevenlabs_client
from .models import ElevenLabsKeyStatus, TTSGeneration, hash_api_key, mask_api_key


# Maximum characters per chunk for ElevenLabs requests
MAX_CHUNK_CHARS = 2500


def split_text_into_chunks(text: str, max_chars: int = MAX_CHUNK_CHARS) -> list[str]:
    """
    Split text into chunks on natural sentence or paragraph boundaries
    without exceeding max_chars.
    """
    text = text.strip()
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    # Split into paragraphs first
    paragraphs = text.split("\n")
    chunks: list[str] = []
    current_chunk = ""

    for paragraph in paragraphs:
        paragraph = paragraph.strip()
        if not paragraph:
            continue

        # If adding this paragraph fits, add it
        candidate = f"{current_chunk}\n{paragraph}".strip() if current_chunk else paragraph
        if len(candidate) <= max_chars:
            current_chunk = candidate
            continue

        # If current_chunk has content, push it before processing large paragraph
        if current_chunk:
            chunks.append(current_chunk)
            current_chunk = ""

        # If single paragraph is smaller than max_chars, it becomes the current_chunk
        if len(paragraph) <= max_chars:
            current_chunk = paragraph
            continue

        # Paragraph itself exceeds max_chars: split by sentence endings (.!?)
        sentence_regex = re.compile(r'(?<=[.!?])\s+')
        sentences = sentence_regex.split(paragraph)

        for sentence in sentences:
            sentence = sentence.strip()
            if not sentence:
                continue

            cand = f"{current_chunk} {sentence}".strip() if current_chunk else sentence
            if len(cand) <= max_chars:
                current_chunk = cand
                continue

            if current_chunk:
                chunks.append(current_chunk)
                current_chunk = ""

            # If a single sentence is abnormally long, break it by words
            if len(sentence) <= max_chars:
                current_chunk = sentence
            else:
                words = sentence.split(" ")
                for word in words:
                    cand_word = f"{current_chunk} {word}".strip() if current_chunk else word
                    if len(cand_word) <= max_chars:
                        current_chunk = cand_word
                    else:
                        if current_chunk:
                            chunks.append(current_chunk)
                        current_chunk = word

    if current_chunk:
        chunks.append(current_chunk)

    return chunks


class KeyRotationManager:
    """
    Manages ElevenLabs API keys from settings/env, synchronizing usage
    and tracking quota exhaustion and lockout timestamps.
    """

    def __init__(self):
        raw_keys = getattr(settings, "ELEVENLABS_API_KEYS", [])
        if isinstance(raw_keys, str):
            raw_keys = [k.strip() for k in raw_keys.split(",") if k.strip()]
        self.configured_keys: list[str] = [k.strip() for k in raw_keys if k and k.strip()]

    def sync_keys_with_db(self) -> list[tuple[str, ElevenLabsKeyStatus]]:
        """
        Sync configured API keys with ElevenLabsKeyStatus records in DB.
        Returns a list of (raw_key, status_record) tuples.
        """
        results = []
        for key in self.configured_keys:
            k_hash = hash_api_key(key)
            masked = mask_api_key(key)
            status_rec, _ = ElevenLabsKeyStatus.objects.get_or_create(
                key_hash=k_hash,
                defaults={"masked_key": masked},
            )

            # Check if key status needs refresh (e.g. checked > 6 hours ago or never checked)
            needs_check = False
            if not status_rec.last_checked_at:
                needs_check = True
            elif timezone.now() - status_rec.last_checked_at > datetime.timedelta(hours=6):
                needs_check = True

            if needs_check:
                try:
                    info = elevenlabs_client.fetch_subscription_info(key)
                    status_rec.tier = info.get("tier", "")
                    status_rec.character_count = info.get("character_count", status_rec.character_count)
                    status_rec.character_limit = info.get("character_limit", status_rec.character_limit)
                    reset_unix = info.get("next_reset_unix")
                    if reset_unix:
                        status_rec.reset_at = datetime.datetime.fromtimestamp(reset_unix, tz=datetime.timezone.utc)
                    status_rec.is_exhausted = (status_rec.character_count >= status_rec.character_limit)
                    status_rec.last_checked_at = timezone.now()
                    status_rec.save()
                except (elevenlabs_client.ElevenLabsQuotaExceededError, elevenlabs_client.ElevenLabsAuthError) as err:
                    if isinstance(err, elevenlabs_client.ElevenLabsQuotaExceededError):
                        status_rec.mark_exhausted()
                    status_rec.last_checked_at = timezone.now()
                    status_rec.save()
                except Exception:
                    # Ignore temporary connection errors during sync
                    pass

            results.append((key, status_rec))
        return results

    def get_eligible_keys(self) -> list[tuple[str, ElevenLabsKeyStatus]]:
        """Return all keys that are currently eligible (not exhausted)."""
        synced = self.sync_keys_with_db()
        eligible = []
        for raw_key, rec in synced:
            if rec.is_currently_eligible():
                eligible.append((raw_key, rec))
        return eligible

    def pick_best_key(self, required_chars: int) -> tuple[str, ElevenLabsKeyStatus] | None:
        """
        Select the best key:
        1. An eligible key whose remaining quota is >= required_chars.
        2. If none fits the full text, the eligible key with the most remaining characters.
        """
        eligible = self.get_eligible_keys()
        if not eligible:
            return None

        # Look for a key that can accommodate the entire text
        for raw_key, rec in eligible:
            if rec.remaining_quota >= required_chars:
                return raw_key, rec

        # Otherwise pick the key with the largest remaining quota
        eligible.sort(key=lambda item: item[1].remaining_quota, reverse=True)
        return eligible[0]


def synthesize_and_save(
    text: str,
    provider: str = "elevenlabs",
    voice_id: str | None = None,
    voice_name: str | None = None,
    model_id: str = "eleven_multilingual_v2",
    settings_dict: dict[str, Any] | None = None,
) -> tuple[TTSGeneration, dict[str, Any]]:
    """
    Synthesize text to speech using ElevenLabs (with multi-key failover) or Edge-TTS.
    Preserves exact unformatted raw text in the database record.
    Returns (TTSGeneration record, metadata_dict).
    """
    original_text = text
    cleaned_for_synth = text.strip() if text else ""
    if not cleaned_for_synth:
        raise ValueError("Cannot synthesize empty text.")

    total_chars = len(original_text)
    chunks = split_text_into_chunks(cleaned_for_synth)
    audio_chunks: list[bytes] = []
    keys_used_set: set[str] = set()
    fallback_occurred = False
    provider_used = provider

    if provider == "elevenlabs":
        key_manager = KeyRotationManager()
        eligible_keys = key_manager.get_eligible_keys()

        if not eligible_keys:
            # All ElevenLabs keys are exhausted or none configured -> auto fallback to Edge-TTS
            fallback_occurred = True
            provider_used = "edge_tts"
        else:
            # We have at least one eligible key
            current_candidate = key_manager.pick_best_key(total_chars)
            active_key, active_rec = current_candidate

            elevenlabs_voice_id = voice_id or elevenlabs_client.DEFAULT_VOICE_ID

            for chunk_idx, chunk in enumerate(chunks):
                chunk_len = len(chunk)
                chunk_synthesized = False

                while not chunk_synthesized:
                    if not active_key:
                        # No keys left for remaining chunks -> fallback to Edge-TTS
                        fallback_occurred = True
                        provider_used = "edge_tts"
                        remaining_text = " ".join(chunks[chunk_idx:])
                        edge_audio = edge_client.synthesize_speech(
                            text=remaining_text,
                            voice_id="en-US-JennyNeural",
                        )
                        audio_chunks.append(edge_audio)
                        chunk_synthesized = True
                        break

                    try:
                        audio_bytes = elevenlabs_client.synthesize_speech(
                            text=chunk,
                            voice_id=elevenlabs_voice_id,
                            api_key=active_key,
                            model_id=model_id,
                            settings=settings_dict,
                        )
                        audio_chunks.append(audio_bytes)
                        keys_used_set.add(active_rec.masked_key)

                        # Update quota usage in DB
                        active_rec.character_count += chunk_len
                        if active_rec.character_count >= active_rec.character_limit:
                            active_rec.mark_exhausted()
                        else:
                            active_rec.save(update_fields=["character_count", "updated_at"])

                        chunk_synthesized = True

                    except (elevenlabs_client.ElevenLabsQuotaExceededError, elevenlabs_client.ElevenLabsAuthError):
                        # Key ran out of quota or auth failed: mark exhausted and rotate to next key
                        active_rec.mark_exhausted()

                        next_candidate = key_manager.pick_best_key(total_chars - chunk_idx * MAX_CHUNK_CHARS)
                        if next_candidate and next_candidate[0] != active_key:
                            active_key, active_rec = next_candidate
                        else:
                            # No more eligible keys available
                            active_key = None
                            active_rec = None

                if fallback_occurred:
                    break

    # If provider is edge_tts (either directly requested or via fallback)
    if provider_used == "edge_tts":
        edge_voice_id = voice_id if (voice_id and not fallback_occurred) else "en-US-JennyNeural"
        if not audio_chunks:
            # Edge-TTS synthesis for all chunks
            rate = settings_dict.get("rate", "+0%") if settings_dict else "+0%"
            pitch = settings_dict.get("pitch", "+0Hz") if settings_dict else "+0Hz"
            volume = settings_dict.get("volume", "+0%") if settings_dict else "+0%"

            for chunk in chunks:
                audio_bytes = edge_client.synthesize_speech(
                    text=chunk,
                    voice_id=edge_voice_id,
                    rate=rate,
                    pitch=pitch,
                    volume=volume,
                )
                audio_chunks.append(audio_bytes)

    # Stitch audio chunks (binary MP3 concatenation)
    full_audio = b"".join(audio_chunks)
    file_size = len(full_audio)

    # Approximate duration in seconds for 128kbps MP3 (128,000 bits/sec = 16,000 bytes/sec)
    approx_duration = round(file_size / 16000.0, 2)

    # Save to model
    display_title = original_text[:60].strip()
    if len(original_text) > 60:
        display_title += "..."

    # A fallback to Edge-TTS uses Jenny, not the requested ElevenLabs voice.
    if provider_used == "edge_tts":
        if fallback_occurred:
            effective_voice_id = "en-US-JennyNeural"
            effective_voice_name = "Jenny"
        else:
            effective_voice_id = voice_id or "en-US-JennyNeural"
            effective_voice_name = voice_name or voice_id or "Jenny"
    else:
        effective_voice_id = voice_id or elevenlabs_client.DEFAULT_VOICE_ID
        effective_voice_name = voice_name or voice_id or elevenlabs_client.DEFAULT_VOICE_NAME

    resolved_voice_name = effective_voice_name[:100]
    keys_used_str = ", ".join(sorted(keys_used_set)) if keys_used_set else ""

    generation = TTSGeneration(
        title=display_title,
        text=original_text,
        character_count=total_chars,
        provider_requested=provider,
        provider_used=provider_used,
        fallback_occurred=fallback_occurred,
        keys_used=keys_used_str,
        voice_id=effective_voice_id[:100],
        voice_name=resolved_voice_name,
        duration_seconds=approx_duration,
        file_size_bytes=file_size,
    )

    filename = f"tts_{uuid.uuid4().hex[:12]}.mp3"
    generation.audio_file.save(filename, ContentFile(full_audio), save=True)

    metadata = {
        "provider_requested": provider,
        "provider_used": provider_used,
        "fallback_occurred": fallback_occurred,
        "keys_used": keys_used_str,
        "character_count": total_chars,
        "file_size_bytes": file_size,
        "duration_seconds": approx_duration,
    }

    return generation, metadata
