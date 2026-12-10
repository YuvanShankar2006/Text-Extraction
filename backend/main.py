
import hashlib
import hmac
import logging
import os
from pathlib import Path
import secrets
import time
from typing import Any, Awaitable, Callable

from groq import Groq
import cv2
import fitz
import numpy as np
import pytesseract
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi import Form
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from starlette.responses import JSONResponse

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "front end"
MAX_UPLOAD_SIZE = 10 * 1024 * 1024
MAX_REQUEST_SIZE = MAX_UPLOAD_SIZE + 64 * 1024
SESSION_COOKIE_NAME = "text_extract_session"
SESSION_COOKIE_MAX_AGE = 15 * 60
SESSION_SIGNING_KEY = secrets.token_bytes(32)
PROTECTED_PATHS = {"/extract", "/llm"}

load_dotenv(BASE_DIR / ".env")

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper())
logger = logging.getLogger(__name__)

limiter = Limiter(key_func=get_remote_address)
client=Groq(api_key=os.getenv("GROQ_API_KEY"),)

app = FastAPI(title="TextExtract OCR API")
app.state.limiter = limiter


def rate_limit_exceeded_handler(
    request: Request,
    exc: RateLimitExceeded,
) -> JSONResponse:
    return JSONResponse(
        status_code=429,
        content={"detail": "Rate limit exceeded. Try again later."},
    )


app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)

tesseract_cmd = os.getenv("TESSERACT_CMD")
if tesseract_cmd:
    pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

def create_session_token() -> str:
    issued_at = str(int(time.time()))
    nonce = secrets.token_urlsafe(16)
    payload = f"{issued_at}.{nonce}"
    signature = hmac.new(
        SESSION_SIGNING_KEY,
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{payload}.{signature}"


def is_valid_session_token(token: str | None) -> bool:
    if not token:
        return False

    try:
        issued_at_text, nonce, signature = token.split(".")
        issued_at = int(issued_at_text)
    except ValueError:
        return False

    now = int(time.time())
    if issued_at > now or now - issued_at > SESSION_COOKIE_MAX_AGE:
        return False

    payload = f"{issued_at_text}.{nonce}"
    expected_signature = hmac.new(
        SESSION_SIGNING_KEY,
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(signature, expected_signature)


class RequestSecurityMiddleware:
    def __init__(self, app: Callable[..., Awaitable[None]]) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Callable, send: Callable) -> None:
        if scope["type"] != "http" or scope.get("path") not in PROTECTED_PATHS:
            await self.app(scope, receive, send)
            return

        request = Request(scope)
        if not is_valid_session_token(request.cookies.get(SESSION_COOKIE_NAME)):
            response = JSONResponse(
                status_code=403,
                content={"detail": "A valid session cookie is required."},
            )
            await response(scope, receive, send)
            return

        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > MAX_REQUEST_SIZE:
                    await self._payload_too_large(scope, receive, send)
                    return
            except ValueError:
                response = JSONResponse(
                    status_code=400,
                    content={"detail": "Invalid Content-Length header."},
                )
                await response(scope, receive, send)
                return

        body_chunks = []
        body_size = 0
        more_body = True
        while more_body:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            body_size += len(chunk)
            if body_size > MAX_REQUEST_SIZE:
                await self._payload_too_large(scope, receive, send)
                return
            body_chunks.append(chunk)
            more_body = message.get("more_body", False)

        chunk_index = 0

        async def replay_body() -> dict[str, Any]:
            nonlocal chunk_index
            if chunk_index < len(body_chunks):
                chunk = body_chunks[chunk_index]
                chunk_index += 1
                return {
                    "type": "http.request",
                    "body": chunk,
                    "more_body": chunk_index < len(body_chunks),
                }
            return {"type": "http.request", "body": b"", "more_body": False}

        await self.app(scope, replay_body, send)

    @staticmethod
    async def _payload_too_large(scope: dict[str, Any], receive: Callable, send: Callable) -> None:
        response = JSONResponse(
            status_code=413,
            content={"detail": "Request payload exceeds the allowed size."},
        )
        await response(scope, receive, send)


app.add_middleware(RequestSecurityMiddleware)

allowed_origins = [
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]
if allowed_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )


def preprocess_image(image):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    denoised = cv2.GaussianBlur(gray, (3, 3), 0)
    return cv2.threshold(
        denoised,
        0,
        255,
        cv2.THRESH_BINARY + cv2.THRESH_OTSU
    )[1]


def extract_from_image(image):
    processed = preprocess_image(image)
    return pytesseract.image_to_string(
        processed,
        lang="eng",
        config="--psm 6"
    )

def noise_reducer(content: str = "No Content Recieved"):
    chat_completion = client.chat.completions.create(
        messages=[
            {
                "role": "system",
                "content": (
                    "You are an OCR post-processing assistant. Clean and reconstruct noisy text extracted from an image.\n"
                    "Rules:\n"
                    "1. Fix broken words, stray symbols, spacing errors, and obvious character misreads (e.g., '0' for 'O', '1' for 'l').\n"
                    "2. Preserve the original meaning, tone, and facts. Do not summarize, rewrite, or add new information.\n"
                    "3. Present the text in a clean, structured layout using standard line breaks and paragraph spacing where needed for readability.\n"
                    "4. Output plain text only. Do not use any Markdown formatting such as **bold**, *italics*, headers (#), or bullet points.\n"
                    "5. Respond ONLY with the cleaned text. Do not include greetings, explanations, or conversational filler."
                )

            },
            {
                "role": "user",
                "content": content,
            }
        ],
        model="openai/gpt-oss-20b"
    )
    return (chat_completion.choices[0].message.content)



@app.get("/")
@limiter.shared_limit("10/minute", scope="text-extract")
def home(request: Request):
    response = FileResponse(FRONTEND_DIR / "index.html")
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=create_session_token(),
        max_age=SESSION_COOKIE_MAX_AGE,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="strict",
        path="/",
    )
    return response


@app.post("/llm")
@limiter.shared_limit("10/minute", scope="text-extract")
def llm_revise(request: Request, content: str = Form(...)):
    cleaned_text = noise_reducer(content)
    return {"deciphered_text": cleaned_text}


@app.post("/extract")
@limiter.shared_limit("10/minute", scope="text-extract")
async def extract_text(request: Request, file: UploadFile = File(...)):
    allowed_types = [
        "image/png",
        "image/jpeg",
        "application/pdf"
    ]

    if file.content_type not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file type"
        )

    try:
        contents = await file.read(MAX_UPLOAD_SIZE + 1)
        if len(contents) > MAX_UPLOAD_SIZE:
            raise HTTPException(
                status_code=413,
                detail="File exceeds 10 MB limit"
            )

        if file.content_type == "application/pdf":
            actual_type = (
                "application/pdf"
                if b"%PDF-" in contents[:1024]
                else None
            )
        elif contents.startswith(b"\x89PNG\r\n\x1a\n"):
            actual_type = "image/png"
        elif contents.startswith(b"\xff\xd8\xff"):
            actual_type = "image/jpeg"
        else:
            actual_type = None

        if actual_type != file.content_type:
            raise HTTPException(
                status_code=400,
                detail="File content does not match its declared type",
            )

        if file.content_type == "application/pdf":
            with fitz.open(stream=contents, filetype="pdf") as document:
                pages = []
                for page_number, page in enumerate(document):
                    pix = page.get_pixmap(
                        matrix=fitz.Matrix(2, 2),
                        alpha=False
                    )
                    image_bytes = pix.tobytes("png")
                    image = cv2.imdecode(
                        np.frombuffer(image_bytes, dtype=np.uint8),
                        cv2.IMREAD_COLOR
                    )
                    if image is None:
                        raise HTTPException(
                            status_code=400,
                            detail="Could not render PDF page"
                        )
                    text = extract_from_image(image)
                    pages.append(f"--- Page {page_number + 1} ---\n{text}")
            extracted_text = "\n\n".join(pages)
        else:
            image = cv2.imdecode(
                np.frombuffer(contents, dtype=np.uint8),
                cv2.IMREAD_COLOR
            )
            if image is None:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid image file"
                )
            extracted_text = extract_from_image(image)

        return {
            "filename": file.filename,
            "extracted_text": extracted_text,
            "message": "OCR completed successfully"
        }

    except HTTPException:
        raise
    except Exception:
        logger.exception("OCR processing failed")
        raise HTTPException(
            status_code=500,
            detail="OCR processing failed"
        )


app.mount("/", StaticFiles(directory=FRONTEND_DIR), name="frontend")
