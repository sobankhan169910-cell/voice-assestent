import ipaddress
import hmac
import io
import os
import struct
import wave
from pathlib import Path
from typing import Annotated

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

import speech_recognition as sr
from src.speech_recognition import (
    SAMPLE_RATE,
    SAMPLE_WIDTH,
    TranscriptionError,
    UrduSpeechRecognizer,
)


MAX_AUDIO_BYTES = 3 * 1024 * 1024
MAX_REQUEST_BODY_BYTES = MAX_AUDIO_BYTES + 64 * 1024
MAX_RECORDING_SECONDS = 60
WEB_DIRECTORY = Path(__file__).resolve().parent / "web"
BEARER_SCHEME = HTTPBearer(auto_error=False)
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "media-src blob:; "
    "worker-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'"
)

load_dotenv()


class TranscriptionBodyLimitMiddleware:
    def __init__(self, app, max_body_bytes: int) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope.get("path") != "/api/transcribe":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        try:
            content_length = int(headers.get(b"content-length", b"0"))
        except ValueError:
            content_length = 0
        if content_length > self.max_body_bytes:
            await self._send_too_large(scope, receive, send)
            return

        body_chunks = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return

            chunk = message.get("body", b"")
            if len(body_chunks) + len(chunk) > self.max_body_bytes:
                await self._send_too_large(scope, receive, send)
                return
            body_chunks.extend(chunk)
            if not message.get("more_body", False):
                break

        request_body = bytes(body_chunks)
        body_replayed = False

        async def replay_receive():
            nonlocal body_replayed
            if not body_replayed:
                body_replayed = True
                return {
                    "type": "http.request",
                    "body": request_body,
                    "more_body": False,
                }
            return await receive()

        await self.app(scope, replay_receive, send)

    async def _send_too_large(self, scope, receive, send) -> None:
        headers = {
            "Cache-Control": "no-store",
            "Content-Security-Policy": CONTENT_SECURITY_POLICY,
            "Permissions-Policy": "microphone=(self)",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
        }
        if scope.get("scheme") == "https":
            headers["Strict-Transport-Security"] = "max-age=31536000"
        response = JSONResponse(
            {"detail": "The transcription request body is too large."},
            status_code=413,
            headers=headers,
        )
        await response(scope, receive, send)


def _configured_api_token(value: str | None) -> str | None:
    token = value if value is not None else os.getenv("API_BEARER_TOKEN")
    if not token:
        return None
    if len(token) < 32 or not token.isascii():
        raise RuntimeError("API_BEARER_TOKEN must be at least 32 ASCII characters.")
    return token


def _require_secure_transport(request: Request) -> None:
    if request.url.scheme == "https":
        return

    client_host = request.client.host if request.client is not None else ""
    try:
        is_loopback = ipaddress.ip_address(client_host).is_loopback
    except ValueError:
        is_loopback = False

    if not is_loopback:
        raise HTTPException(
            status_code=400,
            detail="HTTPS is required for remote transcription requests.",
        )


def _audio_data_from_wav(data: bytes) -> sr.AudioData:
    try:
        with wave.open(io.BytesIO(data), "rb") as wav_file:
            if wav_file.getnchannels() != 1:
                raise HTTPException(
                    status_code=422,
                    detail="Audio must be mono.",
                )
            if wav_file.getsampwidth() != SAMPLE_WIDTH:
                raise HTTPException(
                    status_code=422,
                    detail="Audio must use 16-bit PCM samples.",
                )
            if wav_file.getframerate() != SAMPLE_RATE:
                raise HTTPException(
                    status_code=422,
                    detail=f"Audio must be sampled at {SAMPLE_RATE} Hz.",
                )
            if wav_file.getcomptype() != "NONE":
                raise HTTPException(
                    status_code=422,
                    detail="Audio must be uncompressed PCM.",
                )

            frame_count = wav_file.getnframes()
            duration = frame_count / SAMPLE_RATE
            if frame_count == 0:
                raise HTTPException(status_code=422, detail="No audio was recorded.")
            if duration > MAX_RECORDING_SECONDS:
                raise HTTPException(
                    status_code=413,
                    detail=f"Recordings cannot exceed {MAX_RECORDING_SECONDS} seconds.",
                )

            pcm_data = wav_file.readframes(frame_count)
            if len(pcm_data) != frame_count * SAMPLE_WIDTH:
                raise HTTPException(
                    status_code=422,
                    detail="The WAV recording is incomplete.",
                )
    except (EOFError, struct.error, wave.Error) as error:
        raise HTTPException(
            status_code=422,
            detail="Upload a valid uncompressed WAV recording.",
        ) from error

    return sr.AudioData(pcm_data, SAMPLE_RATE, SAMPLE_WIDTH)


def create_app(
    api_token: str | None = None,
    recognizer: UrduSpeechRecognizer | None = None,
) -> FastAPI:
    token = _configured_api_token(api_token)
    speech_recognizer = recognizer or UrduSpeechRecognizer()

    app = FastAPI(
        title="Urdu Voice Typing API",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.add_middleware(
        TranscriptionBodyLimitMiddleware,
        max_body_bytes=MAX_REQUEST_BODY_BYTES,
    )

    def authenticate(
        request: Request,
        credentials: Annotated[
            HTTPAuthorizationCredentials | None,
            Depends(BEARER_SCHEME),
        ],
    ) -> None:
        _require_secure_transport(request)
        if token is None:
            raise HTTPException(
                status_code=503,
                detail="The server administrator has not configured the API token.",
            )
        if credentials is None or not hmac.compare_digest(
            credentials.credentials.encode("utf-8"),
            token.encode("utf-8"),
        ):
            raise HTTPException(
                status_code=401,
                detail="A valid bearer token is required.",
                headers={"WWW-Authenticate": "Bearer"},
            )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
        response.headers["Permissions-Policy"] = "microphone=(self)"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        if request.url.scheme == "https":
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.post("/api/transcribe")
    async def transcribe(
        audio: Annotated[UploadFile, File()],
        _: Annotated[None, Depends(authenticate)],
    ) -> dict[str, str]:
        try:
            data = await audio.read(MAX_AUDIO_BYTES + 1)
        finally:
            await audio.close()

        if len(data) > MAX_AUDIO_BYTES:
            raise HTTPException(
                status_code=413,
                detail="The audio upload is too large.",
            )

        audio_data = _audio_data_from_wav(data)
        try:
            text = await run_in_threadpool(speech_recognizer.transcribe, audio_data)
        except TranscriptionError as error:
            raise HTTPException(
                status_code=502,
                detail=f"Speech recognition failed: {error}",
            ) from error

        return {"text": text}

    app.mount("/", StaticFiles(directory=str(WEB_DIRECTORY), html=True), name="pwa")
    return app


app = create_app()
