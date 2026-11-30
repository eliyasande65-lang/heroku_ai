[app]
title = Heroku
package.name = heroku
package.domain = ke.elias.sande
source.dir = .
source.include_exts = py,kv,png,jpg,jpeg,atlas,json,txt
version = 0.1.0
requirements = python3,kivy
android.icon.filename = %(source.dir)s/assets/heroku_icon.png
orientation = portrait
fullscreen = 0
android.api = 35
android.minapi = 21
android.ndk = 25b
android.archs = armeabi-v7a, arm64-v8a
android.permissions = INTERNET
android.accept_sdk_license = True
android.private_storage = True
android.allow_backup = False
p4a.bootstrap = sdl2
# Pin python-for-android to the upstream fix for the pip 26.3 venv failure.
p4a.branch = develop
p4a.commit = 699e62353398b08aaa18eb6695b6cc49c4628f69

[buildozer]
log_level = 2
warn_on_root = 1
