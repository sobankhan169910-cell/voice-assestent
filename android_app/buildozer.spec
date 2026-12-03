[app]

title = Urdu Voice Typing
package.name = typing
package.domain = org.urduvoice
source.dir = .
source.include_exts = py,kv,png,jpg,atlas,ttf,otf
version = 0.1.0
requirements = python3,kivy,pyjnius,android
orientation = portrait
fullscreen = 0

services = overlay:services/overlay.py:foreground:sticky:foregroundServiceType=microphone

android.api = 35
android.minapi = 26
android.ndk = 25b
android.archs = arm64-v8a
android.permissions = INTERNET,RECORD_AUDIO,SYSTEM_ALERT_WINDOW,FOREGROUND_SERVICE,FOREGROUND_SERVICE_MICROPHONE,POST_NOTIFICATIONS
android.accept_sdk_license = True

[buildozer]
log_level = 2
warn_on_root = 1
