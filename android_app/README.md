# Android Kivy companion app

This is a separate Android app; the Flask PWA in the repository is unchanged.
The Kivy screen has a large mic control, an editable RTL transcript, a dark
theme, and controls for clearing text and enabling the floating mic.

The floating button is an Android application-overlay view created by the
Python-for-Android foreground service. The service uses Android
`SpeechRecognizer` with `ur-PK`, keeps an ongoing notification while active,
and saves transcript updates in the app's private data directory. Recognition
providers may need an internet connection and can process audio remotely.
Text without Arabic-script letters is rejected rather than shown as Urdu.

## Build on Linux or WSL2

Buildozer does not build Android packages natively on Windows. Use Linux or
WSL2 with Java, Android SDK/NDK tooling, and Buildozer installed. From this
directory, build and install a debug APK:

```bash
python3 -m pip install --user buildozer
buildozer android debug
buildozer android deploy run
```

The first build downloads the Android toolchain. Connect an Android device with
USB debugging enabled, or use an Android emulator for deployment.

## First use and permissions

1. Open the Android app and tap **Mic On** or **فلوٹنگ مائیک آن کریں**.
2. Grant microphone and notification permissions.
3. In Android Settings, enable **Display over other apps** for this app, then
   return and tap the control again.
4. The foreground-service notification and floating mic remain while the
   service is active. Tap the floating mic to start/stop Urdu recognition.
   The large in-app mic control does the same.
5. To stop the overlay service, reopen the app and tap
   **فلوٹنگ مائیک بند کریں**. Android may also stop it from its active-apps
   controls.

The service must be started by the user while the app is visible. Android
restricts starting microphone foreground services from the background, and
users can revoke overlay or microphone access at any time. A foreground
service makes the floating control resilient to ordinary app backgrounding,
but cannot guarantee that Android or a device vendor will never stop it.
