# Text-to-Speech Studio (`tools.tts_tools`)

A multi-provider Text-to-Speech tool featuring **ElevenLabs AI Voice Synthesis** with multi-key quota management, automatic period-aware lockout, and seamless auto-fallback to free **Microsoft Edge Neural Speech (`edge-tts`)**.

---

## Features

- **Multi-Key ElevenLabs Rotation & Failover**:
  - Configure multiple ElevenLabs API keys in `ELEVENLABS_API_KEYS` (comma-separated).
  - Automatically queries `/v1/user/subscription` for remaining quota and billing reset dates.
  - Quota and lockout states persist across server restarts in SQLite (`ElevenLabsKeyStatus`).
  - Automatically rotates to the next available key when monthly quota is exhausted.
  - Performs mid-generation chunk handover so longer texts synthesize uninterrupted.
- **Live ElevenLabs Voice Library**:
  - Search and page through the shared Voice Library (9,000+ voices) from the workbench.
  - **Aidan** (`EOVAuWqgSZN2Oel78Psj`) is the default ElevenLabs voice.
  - Switch between the shared Library and your own account voices.
  - Free keys can browse the Library but cannot synthesize Library voices via the API; the workbench shows a warning and the API error. Use **My Voices** or Edge, or upgrade ElevenLabs.
  - Models come from `GET /v1/models` and are filtered to text-to-speech models.
- **Free Local Neural Voice Option (`edge-tts`)**:
  - Full Microsoft Edge Neural voice catalog with zero API keys and zero cost.
  - Automatic seamless fallback to Edge-TTS if all ElevenLabs keys are exhausted.
  - Rate, pitch, and volume adjustments.
- **Persistent Voice Presets**:
  - Save custom tuning profiles (voice ID, stability, similarity boost, style, rate, pitch) in SQLite.
  - Mark any preset as Default to load automatically on workbench launch.
- **Smart Long-Text Chunking & Audio Stitching**:
  - Automatically splits lengthy articles or chapters at sentence/paragraph boundaries without word cutoff.
  - Stitches chunks via binary MP3 frame concatenation into one seamless output file.
- **Interactive Workbench**:
  - Asynchronous AJAX generation with live status spinner (no full page reload).
  - Direct text input + drag-and-drop file upload for `.txt` and `.md` files.
  - Embedded audio player with playback speed controls (0.75x to 1.5x), time scrubber, and direct MP3 download.
  - Generation history list with replay, metadata preview, and disk-safe deletion.

---

## Configuration

In your `.env` file (or system environment), add your ElevenLabs API keys separated by commas:

```env
ELEVENLABS_API_KEYS=sk_xxxxxxxxxxxxxxxxxxxx,sk_yyyyyyyyyyyyyyyyyyyy
```

If no keys are configured, the tool runs directly using the free Microsoft Edge Neural voice engine.

---

## Running the Tool

1. Ensure dependencies and migrations are up to date:
   ```powershell
   uv sync
   uv run python manage.py migrate
   ```

2. Start the local server:
   ```powershell
   uv run python manage.py runserver 127.0.0.1:8000
   ```

3. Open [http://127.0.0.1:8000/tools/text_to_speech/](http://127.0.0.1:8000/tools/text_to_speech/) or navigate from the toolkit home page.

---

## Testing

Run the test suite:
```powershell
uv run python manage.py test tools.tts_tools
```
