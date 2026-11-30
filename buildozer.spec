[app]
title = Heroku
package.name = heroku
package.domain = org.elias
source.dir = .
source.include_exts = py,kv,png,json
source.exclude_dirs = tests, bin, libs, .github, .buildozer, engine-dl, llama.cpp, docs
version = 1.0.0
requirements = python3,kivy==2.3.0,pyjnius,android,openssl,certifi
icon.filename = %(source.dir)s/assets/icon.png
orientation = portrait
fullscreen = 0

android.permissions = INTERNET,QUERY_ALL_PACKAGES,WRITE_SETTINGS
android.api = 33
android.minapi = 24
android.ndk = 25b
android.accept_sdk_license = True
android.archs = arm64-v8a, armeabi-v7a
android.allow_backup = True

# Offline AI engine (llama-server), built by the "engine" job in the GitHub workflow.
# Named lib*.so so Android unpacks it into the app's native library folder, the one place it may run.
android.add_libs_armeabi_v7a = libs/armeabi-v7a/libllamaserver.so
android.add_libs_arm64_v8a = libs/arm64-v8a/libllamaserver.so

p4a.branch = v2024.01.21

[buildozer]
log_level = 2
warn_on_root = 1
