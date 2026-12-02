import asyncio
import io
import unittest
import wave
from unittest.mock import patch

from httpx import ASGITransport, AsyncByteStream, AsyncClient
import speech_recognition as sr

from server import MAX_AUDIO_BYTES, MAX_REQUEST_BODY_BYTES, create_app


API_TOKEN = "test-only-token-with-at-least-32-characters"


class OversizedChunkedBody(AsyncByteStream):
    async def __aiter__(self):
        boundary = b"stream-limit"
        prefix = (
            b"--"
            + boundary
            + b"\r\nContent-Disposition: form-data; name=\"audio\"; "
            b"filename=\"recording.wav\"\r\nContent-Type: audio/wav\r\n\r\n"
        )
        yield prefix + b"x" * (MAX_REQUEST_BODY_BYTES - len(prefix))
        yield b"x"
        yield b"\r\n--" + boundary + b"--\r\n"

    async def aclose(self) -> None:
        return None


def make_wav(
    sample_rate: int = 16_000,
    channels: int = 1,
    frames: int = 1600,
) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(channels)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(b"\x00\x00" * channels * frames)
    return buffer.getvalue()


class TranscriptionAPITests(unittest.TestCase):
    def setUp(self) -> None:
        self.app = create_app(api_token=API_TOKEN)
        self.headers = {"Authorization": f"Bearer {API_TOKEN}"}

    def request(
        self,
        method: str,
        path: str,
        app=None,
        base_url: str = "https://testserver",
        client: tuple[str, int] = ("127.0.0.1", 12345),
        **kwargs,
    ):
        async def send_request():
            transport = ASGITransport(app=app or self.app, client=client)
            async with AsyncClient(
                transport=transport,
                base_url=base_url,
            ) as async_client:
                return await async_client.request(method, path, **kwargs)

        return asyncio.run(send_request())

    def test_requires_bearer_token(self) -> None:
        response = self.request(
            "POST",
            "/api/transcribe",
            files={"audio": ("sample.wav", make_wav(), "audio/wav")},
        )

        self.assertEqual(response.status_code, 401)

    def test_rejects_non_https_remote_requests(self) -> None:
        response = self.request(
            "POST",
            "/api/transcribe",
            app=create_app(api_token=API_TOKEN),
            base_url="http://testserver",
            client=("198.51.100.10", 12345),
            headers=self.headers,
            files={"audio": ("sample.wav", make_wav(), "audio/wav")},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("HTTPS", response.json()["detail"])

    @patch("src.speech_recognition.sr.Recognizer.recognize_google")
    def test_reuses_urdu_recognizer_for_valid_wav(self, recognize_google) -> None:
        recognize_google.return_value = "سلام   دنیا"

        response = self.request(
            "POST",
            "/api/transcribe",
            headers=self.headers,
            files={"audio": ("recording.wav", make_wav(), "audio/wav")},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"text": "سلام دنیا۔"})
        audio_data = recognize_google.call_args.args[0]
        self.assertIsInstance(audio_data, sr.AudioData)
        self.assertEqual(audio_data.sample_rate, 16_000)
        recognize_google.assert_called_once_with(audio_data, language="ur-PK")

    @patch("src.speech_recognition.sr.Recognizer.recognize_google")
    def test_allows_loopback_http_for_local_development(self, recognize_google) -> None:
        recognize_google.return_value = "سلام دنیا"

        response = self.request(
            "POST",
            "/api/transcribe",
            base_url="http://127.0.0.1:8000",
            headers=self.headers,
            files={"audio": ("recording.wav", make_wav(), "audio/wav")},
        )

        self.assertEqual(response.status_code, 200)

    def test_rejects_unsupported_audio_format(self) -> None:
        response = self.request(
            "POST",
            "/api/transcribe",
            headers=self.headers,
            files={
                "audio": (
                    "recording.wav",
                    make_wav(sample_rate=44_100),
                    "audio/wav",
                )
            },
        )

        self.assertEqual(response.status_code, 422)
        self.assertIn("16000 Hz", response.json()["detail"])

    def test_rejects_oversized_upload(self) -> None:
        response = self.request(
            "POST",
            "/api/transcribe",
            headers=self.headers,
            files={
                "audio": (
                    "recording.wav",
                    b"x" * (MAX_AUDIO_BYTES + 1),
                    "audio/wav",
                )
            },
        )

        self.assertEqual(response.status_code, 413)

    def test_rejects_oversized_request_body_before_parsing_multipart(self) -> None:
        response = self.request(
            "POST",
            "/api/transcribe",
            headers=self.headers,
            content=b"x" * (MAX_REQUEST_BODY_BYTES + 1),
        )

        self.assertEqual(response.status_code, 413)

    def test_limits_chunked_requests_without_content_length(self) -> None:
        response = self.request(
            "POST",
            "/api/transcribe",
            headers={
                **self.headers,
                "Content-Type": "multipart/form-data; boundary=stream-limit",
            },
            content=OversizedChunkedBody(),
        )

        self.assertEqual(response.status_code, 413)

    def test_serves_pwa_with_security_headers(self) -> None:
        response = self.request("GET", "/")

        self.assertEqual(response.status_code, 200)
        self.assertIn('lang="ur"', response.text)
        self.assertEqual(response.headers["x-frame-options"], "DENY")
        self.assertIn("microphone=(self)", response.headers["permissions-policy"])

        manifest = self.request("GET", "/manifest.webmanifest")
        self.assertEqual(manifest.status_code, 200)
        self.assertIn('"display": "standalone"', manifest.text)
        self.assertEqual(
            self.request("GET", "/icons/icon-192.png").status_code,
            200,
        )
        self.assertEqual(self.request("GET", "/sw.js").status_code, 200)

    def test_api_is_unavailable_without_configured_secret(self) -> None:
        response = self.request(
            "POST",
            "/api/transcribe",
            app=create_app(api_token=""),
            headers=self.headers,
            files={"audio": ("recording.wav", make_wav(), "audio/wav")},
        )

        self.assertEqual(response.status_code, 503)


if __name__ == "__main__":
    unittest.main()
