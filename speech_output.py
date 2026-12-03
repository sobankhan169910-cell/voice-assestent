from io import BytesIO

from gtts import gTTS
from gtts.tts import gTTSError


class SpeechOutputError(Exception):
    """A safe, user-facing speech-synthesis failure."""


def create_speech_audio(text):
    if not isinstance(text, str) or not text.strip():
        raise SpeechOutputError("There is no response text to speak.")

    audio_buffer = BytesIO()
    try:
        gTTS(text=text, lang="en").write_to_fp(audio_buffer)
    except (gTTSError, OSError, RuntimeError, ValueError) as error:
        raise SpeechOutputError(
            "gTTS could not create audio. Check the internet connection."
        ) from error

    audio = audio_buffer.getvalue()
    if not audio:
        raise SpeechOutputError("gTTS returned empty audio.")
    return audio
