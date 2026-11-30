# Heroku development roadmap

## Stage 1 — Foundation
- Kivy app shell, local SQLite chat history, personality settings, model consent gate.
- Phone overview screen clearly reports that native telemetry is not yet connected.
- CI builds an ARMv7 APK artifact.

## Stage 2 — Android bridge
- Implement battery percentage/charging/temperature and memory statistics with Android APIs.
- Brightness read/write with user permission and Android system settings fallback.
- Use Android app picker for file access; never silently scan private files.

## Stage 3 — Offline inference
- Benchmark ARMv7-compatible runtimes on real 32-bit devices.
- Select a tiny quantized model based on latency, RAM, license, and quality.
- Show model name, exact size, checksum, source, storage/RAM estimate, and explicit consent before download.
- Verify checksum before loading; support cancel, retry, delete, and offline operation.

## Stage 4 — Assistant
- Replace honest starter reply with local inference adapter.
- Keep phone actions deterministic native tools; the model interprets requests and explains results.
- Store conversation locally; provide clear-history/export controls.
- File/app integrations use Android's document picker and explicit per-feature permissions.

## Non-goals for initial scaffold
- No cloud chat/API.
- No fabricated battery or RAM values.
- No automatic downloads or silent file access.
- No claiming that phone actions succeeded unless Android confirms.
