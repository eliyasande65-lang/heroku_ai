# Heroku AI

**Heroku** is an offline-first mobile phone houseboy built with Python and Kivy.

- Developer: Elias Sande
- Android target: ARMv7 (`armeabi-v7a`) first, with 32-bit device support as the primary compatibility goal
- Priorities: low latency, small footprint, privacy, useful phone guidance, and friendly conversation

## Project status

Initial scaffold: Kivy UI, local chat history, phone dashboard, personalization settings, model-download consent screen, and GitHub Actions APK build workflow.

The on-device language model and native Android system bridge are separate integration milestones. Heroku must not claim a model is loaded or a phone action succeeded unless the corresponding component reports success.

## Run locally

Install Python and Kivy for your platform, then:

```bash
python main.py
```

## Build Android APK

Push to `main` or manually dispatch the `Android APK` workflow. The workflow uses Buildozer/python-for-android and uploads the APK as a workflow artifact.

## Privacy

Chat history is stored locally on the device. The initial scaffold does not upload conversations or include a remote chat service.
