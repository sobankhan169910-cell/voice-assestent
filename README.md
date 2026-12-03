# Urdu Voice Typing

A lightweight Flask web app and installable Progressive Web App (PWA) for Urdu
speech-to-text. It uses the browser's Web Speech API with the `ur-PK` language
setting, so the Flask server does not record, upload, or store audio.

Speech recognition availability varies by browser. Current Chrome and Edge
desktop/mobile browsers are the recommended options. If the browser does not
support Web Speech API, the app leaves the text editor, Copy Text, and Clear
Text available and displays a compatibility message. Recognition may require
an internet connection and browser-provider audio processing.

## Run locally

Use Python 3.10 or later:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

Open <http://127.0.0.1:5000>. On macOS/Linux, create and activate the
environment with `python3 -m venv .venv` and `source .venv/bin/activate`.
Microphone and service-worker features require a secure context: `localhost`
is accepted for local development; deployed sites must use HTTPS.

## Push the project to GitHub

Create an empty GitHub repository, then from this project directory run:

```bash
git add -A
git commit -m "Refactor to Flask PWA"
git branch -M main
git push -u origin main
```

If this local project does not already have the GitHub repository as its
`origin`, add it first:

```bash
git remote add origin https://github.com/YOUR-USERNAME/YOUR-REPOSITORY.git
```

GitHub stores the source code; GitHub Pages cannot run a Flask application.
Use PythonAnywhere (or another Python WSGI host) to serve the web app.

## Deploy on PythonAnywhere

1. Push the project to GitHub as above.
2. In a PythonAnywhere **Bash console**, clone the repository and create a
   virtual environment. Replace the URL and Python version with your own:

   ```bash
   cd ~
   git clone https://github.com/YOUR-USERNAME/YOUR-REPOSITORY.git voice-assistant
   cd ~/voice-assistant
   mkvirtualenv --python=/usr/bin/python3.11 voice-assistant
   pip install -r requirements.txt
   ```

   If you already cloned the repository, use `git pull` inside its directory.
3. Open the **Web** tab and create a **Manual configuration** web app using
   the same Python version as the virtual environment.
4. In the Web tab, set **Source code** to
   `/home/YOUR-USERNAME/voice-assistant` and **Virtualenv** to
   `/home/YOUR-USERNAME/.virtualenvs/voice-assistant`.
5. Open the WSGI configuration file linked on the Web tab, replace its
   contents with the following, and update the username/project path:

   ```python
   import os
   import sys

   project_path = "/home/YOUR-USERNAME/voice-assistant"
   if project_path not in sys.path:
       sys.path.insert(0, project_path)

   from app import app as application
   ```

   The included `wsgi.py` provides the equivalent entry point when the host
   configuration is set to use it.
6. In the Web tab's **Static files** section, add the URL `/static/` and map it
   to `/home/YOUR-USERNAME/voice-assistant/static`.
7. Click **Reload**, then open the HTTPS URL shown in the Web tab.

To deploy later updates, pull the changes in the Bash console and reload the
web app:

```bash
cd ~/voice-assistant
git pull
pip install -r requirements.txt
```

## PWA use and limitations

Open the HTTPS site in a supported browser and grant microphone access when
prompted. Tap **Mic On** to begin listening; **Mic Off** stops it. Edit the
Urdu transcript, then use **Copy Text** or **Clear Text**. Use the browser's
install prompt or its **Install app / Add to Home screen** menu where
available.

The service worker caches the app shell for offline reopening. Speech
recognition itself needs a supported browser and may need network access. The
PWA microphone only works while the browser/PWA is open; it cannot overlay
other apps.

## Project layout

- `app.py` — Flask application and routes.
- `wsgi.py` — PythonAnywhere-compatible WSGI entry point.
- `templates/index.html` — Urdu user interface.
- `static/app.js` — browser speech recognition, transcript, and PWA controls.
- `static/manifest.json` and `static/service-worker.js` — PWA installation
  metadata and offline app-shell caching.
- `requirements.txt` — Flask runtime dependency.

## Separate Android/Kivy companion

An optional native Android app is in [android_app/](./android_app/). It keeps
this Flask app and its lightweight requirements unchanged. The Kivy screen,
Android speech-recognition service, overlay permission flow, and Buildozer
instructions are documented in [android_app/README.md](./android_app/README.md).
Build and test the APK under Linux or WSL2; Android overlay and microphone
behavior requires a real Android device or emulator.
