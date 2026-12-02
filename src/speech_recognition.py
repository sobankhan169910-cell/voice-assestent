import threading
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import sounddevice as sd
else:
    try:
        import sounddevice as sd
    except ImportError:
        sd = None

import speech_recognition as sr

from src.text_formatter import ensure_urdu_script, format_urdu_text


SAMPLE_RATE = 16_000
CHANNELS = 1
SAMPLE_WIDTH = 2


class MicrophoneError(RuntimeError):
    """Raised when microphone capture cannot start or stop cleanly."""


class TranscriptionError(RuntimeError):
    """Raised when speech cannot be transcribed or the service is unavailable."""


class UrduSpeechRecognizer:
    def __init__(self) -> None:
        self._audio_chunks: list[bytes] = []
        self._stream: sd.InputStream | None = None
        self._lock = threading.Lock()

    @property
    def is_recording(self) -> bool:
        return self._stream is not None

    def start_recording(self) -> None:
        if sd is None:
            raise MicrophoneError(
                "Microphone recording is unavailable because the optional "
                "'sounddevice' package is not installed."
            )
        if self._stream is not None:
            raise MicrophoneError("A recording is already in progress.")

        with self._lock:
            self._audio_chunks.clear()

        stream: sd.InputStream | None = None
        try:
            stream = sd.InputStream(
                samplerate=SAMPLE_RATE,
                channels=CHANNELS,
                dtype="int16",
                callback=self._audio_callback,
            )
            stream.start()
        except Exception as error:
            cleanup_message = ""
            if stream is not None:
                try:
                    stream.close()
                except Exception as cleanup_error:
                    cleanup_message = f" Microphone cleanup also failed: {cleanup_error}"
            raise MicrophoneError(
                "Could not start the microphone. Check that a microphone is "
                f"connected and available to this app.{cleanup_message}"
            ) from error

        self._stream = stream

    def stop_recording(self) -> sr.AudioData:
        stream = self._stream
        if stream is None:
            raise MicrophoneError("There is no active recording.")

        try:
            try:
                stream.stop()
            finally:
                stream.close()
        except Exception as error:
            raise MicrophoneError("The microphone recording could not be stopped.") from error
        finally:
            self._stream = None

        with self._lock:
            audio_bytes = b"".join(self._audio_chunks)
            self._audio_chunks.clear()

        if not audio_bytes:
            raise TranscriptionError("No audio was captured. Please try again.")

        return sr.AudioData(audio_bytes, SAMPLE_RATE, SAMPLE_WIDTH)

    def transcribe(self, audio_data: sr.AudioData) -> str:
        recognizer = sr.Recognizer()
        try:
            result = recognizer.recognize_google(audio_data, language="ur-PK")
        except sr.UnknownValueError as error:
            raise TranscriptionError(
                "Speech was not clear enough to recognize. Please try again."
            ) from error
        except sr.RequestError as error:
            raise TranscriptionError(
                "Could not reach the speech-recognition service. Check your "
                "internet connection and try again."
            ) from error

        try:
            ensure_urdu_script(result)
        except ValueError as error:
            raise TranscriptionError(str(error)) from error

        return format_urdu_text(result)

    def _audio_callback(self, in_data, frame_count, time_info, status) -> None:
        with self._lock:
            self._audio_chunks.append(in_data.copy().tobytes())
