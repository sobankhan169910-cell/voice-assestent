# NOVA AI Voice Commands

This Flask Progressive Web App classifies voice and typed commands locally
using a custom intent model and entity tagger trained from an Excel workbook.
It does not call an external language-model API. English and Roman Urdu in
Latin script are supported; Arabic-script commands are rejected.

The browser sends finalized voice transcripts and typed commands to
`POST /api/command`. The Flask process predicts an intent, target device,
entities, and whether confirmation is required. `action_router.py` dispatches
the nine trained intents through one registry. `gTTS` turns the result status
into English MP3 audio for the browser; it requires internet access and sends
that status text to Google's speech service.

The requirements file intentionally contains only Flask, gTTS, and requests.
The app remains available without the optional classifier packages, but
command processing returns an explicit error until `openpyxl` and
`scikit-learn` are installed separately.

## Run locally

Use Python 3.10 or later:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

By default, the app loads:

```text
%USERPROFILE%\Downloads\personal_agent_training_data (3).xlsx
```

To use another workbook, set `COMMAND_DATASET_PATH` before starting Flask:

```powershell
$env:COMMAND_DATASET_PATH = "C:\path\to\commands.xlsx"
python app.py
```

The workbook must contain `utterance`, `intent`, `entities`, `target_device`,
and `requires_confirmation` columns. Entity annotations use
`entity_name:value|entity_name:value`, for example
`contact:Alex|message:running late`. The app trains models from the workbook
when the first command arrives and keeps them in memory until Flask restarts.
The workbook is intentionally not copied into the repository.

Intent, target-device, and confirmation prediction use character n-gram
TF-IDF features with local logistic-regression classifiers. Entity spans train
a BIO token tagger; entity-annotated utterance patterns provide an additional
local extraction path for new names, files, and search phrases.

gTTS requires an internet connection. If audio synthesis is unavailable, the
command result still appears as text with a voice-output warning. Browser
playback can also be blocked by autoplay policy; use the audio controls.

Open <http://127.0.0.1:5000>. Microphone and service-worker features require a
secure context: `localhost` is accepted for local development; deployed sites
must use HTTPS. Speech recognition availability and language behavior vary by
browser and may require internet access.

## Local command behavior

The workbook trains intent classes such as `search_file`, `open_app`,
`manage_file`, `send_whatsapp`, `play_youtube`, `close_app`,
`system_control`, `mobile_control`, and `greeting_status`. The API returns the
predicted intent, extracted entities, target device, confidence, and
confirmation flag. YouTube search and WhatsApp helper URLs are generated when
their required entities are present.

YouTube open/search commands automatically navigate to the matching YouTube
page. WhatsApp message links remain confirmation-based. The PC and Android
executors for app, file, system, and device actions are not configured yet;
those actions return an explicit status instead of running a guessed command.

## Deploy

GitHub Pages cannot run a Flask application. Use PythonAnywhere or another
Python WSGI host. Deploy the application code and install the dependencies
from `requirements.txt`. Keep the training workbook outside the repository,
copy it to the host through your own trusted method, and set
`COMMAND_DATASET_PATH` to its path in the web app environment. Reload the
Flask application after changing the workbook or environment variable.

For PythonAnywhere, use a Bash console to install the project:

```bash
cd ~
git clone https://github.com/YOUR-USERNAME/YOUR-REPOSITORY.git voice-assistant
cd ~/voice-assistant
mkvirtualenv --python=/usr/bin/python3.11 voice-assistant
pip install -r requirements.txt
```

Set `COMMAND_DATASET_PATH` in the web app environment to the workbook path.
In the Web tab, configure the source directory and virtual environment, then
use a WSGI entry point like:

```python
import os
import sys

project_path = "/home/YOUR-USERNAME/voice-assistant"
if project_path not in sys.path:
    sys.path.insert(0, project_path)

from app import app as application
```

PythonAnywhere or another host needs internet access for gTTS; otherwise text
processing continues and the console reports that voice output is unavailable.

## PWA use and limitations

Open the HTTPS site in a supported browser and grant microphone access when
prompted. Tap **Start listening** to speak a command, or type English or Roman
Urdu in the command field and press **Send**. Both methods use the same local
classifier and show the parsed intent and entities.

The PWA microphone works only while the browser/PWA is open; it cannot overlay
other apps. The service worker caches the app shell for offline reopening, but
command classification requires the Flask server and configured workbook.

## Project layout

- `app.py` — Flask API and PWA routes.
- `command_language.py` — supported-script checks and text normalization.
- `command_nlu.py` — Excel loading, local intent/device/confirmation models,
  entity training, and structured classification results.
- `action_router.py` — registry connecting each trained intent to its handler.
- `speech_output.py` — gTTS response-to-MP3 synthesis.
- `wsgi.py` — WSGI entry point.
- `templates/index.html` — command console.
- `static/app.js` — browser speech recognition, API requests, playback, and
  action status/log.
- `static/manifest.json` and `static/service-worker.js` — PWA metadata and
  app-shell caching.
- `requirements.txt` — Flask, workbook, classifier, and speech dependencies.

## Separate Android/Kivy companion

An optional native Android app is in [android_app/](./android_app/). It keeps
this Flask app and its requirements separate. Build and test the APK under
Linux or WSL2; Android overlay and microphone behavior requires a real Android
device or emulator.
