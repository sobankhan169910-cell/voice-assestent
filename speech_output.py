from io import BytesIO

from requests.exceptions import RequestException


class _MissingGTTSError(Exception):
    pass


try:
    from gtts import gTTS
    from gtts.tts import gTTSError
except ImportError:
    gTTS = None
    gTTSError = _MissingGTTSError


class SpeechOutputError(Exception):
    """A safe, user-facing speech-synthesis failure."""


def create_speech_audio(text):
    if gTTS is None:
        raise SpeechOutputError("gTTS is not installed.")
    if not isinstance(text, str) or not text.strip():
        raise SpeechOutputError("There is no response text to speak.")

    audio_buffer = BytesIO()
    try:
        gTTS(text=text, lang="en").write_to_fp(audio_buffer)
    except (gTTSError, OSError, RequestException, RuntimeError, ValueError) as error:
        raise SpeechOutputError(
            "gTTS could not create audio. Check the internet connection."
        ) from error

    audio = audio_buffer.getvalue()
    if not audio:
        raise SpeechOutputError("gTTS returned empty audio.")
    return audio
