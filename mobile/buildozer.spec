[app]

# App name and package
title = CareerNova AI
package.name = careernova
package.domain = org.careernova

# Source files. Move this file next to main.py and run buildozer from there.
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json

# Version
version = 1.0.0

# Python and app requirements
requirements = python3,kivy,requests,urllib3,charset-normalizer,idna,certifi

# Android
android.permissions = INTERNET, ACCESS_NETWORK_STATE
android.api = 34
android.minapi = 24
android.ndk = 25b
android.archs = arm64-v8a, armeabi-v7a
android.allow_backup = True
android.accept_sdk_license = True

# Orientation and fullscreen
orientation = portrait
fullscreen = 0

# Icons and splash (optional; add your own files to mobile/data/)
# icon.filename = %(source.dir)s/data/icon.png
# presplash.filename = %(source.dir)s/data/icon.png

# Start on boot
android.wakelock = False

# Log level: 2 = info
log_level = 2

[buildozer]

log_level = 2
warn_on_root = 1
