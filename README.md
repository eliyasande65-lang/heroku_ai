# Heroku - offline phone houseboy (Kivy + llama.cpp)

Developed by Elias Sande. Runs fully offline on 32-bit (armeabi-v7a) and 64-bit Android phones.

## Build the APK
1. Create a GitHub repo and upload everything in this folder (keep the `.github` folder).
2. Open the **Actions** tab -> *Build Heroku APK* -> **Run workflow** (it also runs on every push).
3. Two jobs run: **engine** (compiles llama.cpp's `llama-server` for ARM, ~10 min) and **apk**
   (Buildozer, 20-40 min the first time). Download the `heroku-apk` artifact when it finishes.
4. If something fails, download the `build-log` artifact or read the "Show errors" step.

If the engine job fails the APK still builds; the app then shows "engine missing" in chat.
You can rebuild the engine from a different llama.cpp tag via *Run workflow -> llama_ref*.

Note: the 32-bit engine is built with `-DGGML_LLAMAFILE=OFF` because llama.cpp's llamafile/sgemm.cpp
kernels use fp16 NEON intrinsics that 32-bit ARM lacks (error: `use of undeclared identifier 'vld1q_f16'`).

## First launch
The app checks your RAM, recommends a model (Turbo 135M / **Balanced 360M** / Smart 0.5B), asks you to
confirm, downloads it once from Hugging Face, then chats offline.

## What is where
- `main.py` app + engine/model wiring  |  `ui/heroku.kv` layout  |  `ui/screens.py` screen logic
- `core/router.py` instant commands (battery, ram, storage, brightness, open app, "who made you")
- `core/engine.py` runs `llama-server` and streams tokens  |  `core/models.py` tiers + resumable download
- `core/persona.py` AI name/tone/identity prompt  |  `core/store.py` settings + chat history (JSON)
- `core/files.py` connected text files (keyword search)  |  `core/sysinfo.py` Android phone state
- `tests/` desktop tests with a fake engine: `python3 -m unittest discover -s tests`

## Things to know
- Brightness control needs a one-time "modify system settings" permission (button on the Home tab).
- Android blocks apps from killing other apps, so "tasks" means guidance plus phone stats.
- Settings > Engine diagnostics shows the engine path, last error and log: send it if chat will not start.
