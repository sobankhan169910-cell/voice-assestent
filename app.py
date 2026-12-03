import base64

from flask import Flask, jsonify, render_template, request, send_from_directory

from action_router import route_action
from command_language import is_supported_command_script
from speech_output import SpeechOutputError, create_speech_audio


app = Flask(__name__)


class TrainingDataError(Exception):
    """The local classifier or its training data is unavailable."""


def get_command_processor():
    try:
        from command_nlu import (
            TrainingDataError as ClassifierTrainingDataError,
            get_command_processor as load_command_processor,
        )
    except (ImportError, OSError) as error:
        raise TrainingDataError(
            "The classifier needs openpyxl and scikit-learn; install them "
            "separately to enable command processing."
        ) from error

    try:
        return load_command_processor()
    except ClassifierTrainingDataError as error:
        raise TrainingDataError(str(error)) from error


@app.get("/")
def home():
    return render_template("index.html")


@app.post("/api/command")
def command():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Please send a valid command."}), 400

    command_text = payload.get("command")
    if not isinstance(command_text, str) or not command_text.strip():
        return jsonify({"error": "A command cannot be empty."}), 400
    if len(command_text) > 1000:
        return jsonify({"error": "Commands cannot exceed 1,000 characters."}), 413

    if not is_supported_command_script(command_text):
        response = jsonify(
            {
                "command": "Unsupported script rejected.",
                "action": "unrecognized",
                "target": None,
                "status": "Please use English or Roman Urdu in Latin script.",
            }
        )
        response.headers["Cache-Control"] = "no-store"
        return response

    try:
        classification = get_command_processor().process(command_text.strip())
        result = route_action(classification)
    except TrainingDataError as error:
        app.logger.error("Local command model unavailable: %s", error)
        response = jsonify({"error": str(error)})
        response.status_code = 503
        response.headers["Cache-Control"] = "no-store"
        return response

    try:
        audio = create_speech_audio(result["status"])
    except SpeechOutputError as error:
        app.logger.warning("Voice response unavailable: %s", error)
        result["audio_error"] = str(error)
    else:
        result["audio_base64"] = base64.b64encode(audio).decode("ascii")

    response = jsonify(result)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/service-worker.js")
def service_worker():
    response = send_from_directory(
        app.static_folder,
        "service-worker.js",
        mimetype="application/javascript",
    )
    response.headers["Service-Worker-Allowed"] = "/"
    response.headers["Cache-Control"] = "no-cache"
    return response


@app.after_request
def add_security_headers(response):
    response.headers["Permissions-Policy"] = "microphone=(self)"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    return response


if __name__ == "__main__":
    app.run(debug=True)
