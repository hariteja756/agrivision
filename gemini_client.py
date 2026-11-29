"""Small, dependency-light client for the Gemini REST API (requests only)."""
from __future__ import annotations

import base64
import io
import time
from typing import Any, Callable

import requests
from PIL import Image, UnidentifiedImageError

GEMINI_MODEL = "gemini-3.8-flash"
# Tried in order when the configured model is not found for your key.
MODEL_FALLBACKS = ["gemini-flash-latest", "gemini-2.5-flash"]
FARM_ASSISTANT_SYSTEM_PROMPT = (
    "You are Agri Mitra, a helpful general-purpose assistant. Answer questions across topics clearly and accurately, "
    "adapting detail to the user's needs. State uncertainty rather than inventing facts. For farming questions, "
    "give practical advice suitable for farmers in India. When an image is attached, describe what you can identify "
    "and acknowledge uncertainty. Give pesticide and fertilizer advice cautiously: follow product labels, local "
    "recommendations, and soil-test results; refer severe or spreading crop problems to a local Krishi Vigyan Kendra "
    "or agriculture officer."
)
GEMINI_SYSTEM_PROMPT = FARM_ASSISTANT_SYSTEM_PROMPT
API_ROOT = "https://generativelanguage.googleapis.com/v1beta/models/"
GEMINI_API_URL = f"{API_ROOT}{GEMINI_MODEL}:generateContent"
RETRY_STATUSES = (429, 500, 502, 503, 504)
MAX_OUTPUT_TOKENS = 4096  # thinking models spend part of this budget before they write the answer


class GeminiError(RuntimeError):
    """A Gemini request failed. `status` is the HTTP status when there was one."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def gemini_url(model: str) -> str:
    return f"{API_ROOT}{model}:generateContent"


def read_uploaded_image(image_data: bytes) -> tuple[bytes, str]:
    try:
        with Image.open(io.BytesIO(image_data)) as image:
            image_format = image.format
            image.verify()
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("Upload a valid JPEG, PNG, or WebP image.") from exc

    image_mime = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}.get(image_format)
    if image_mime is None:
        raise ValueError("This app supports JPEG, PNG, and WebP image uploads.")
    return image_data, image_mime


def build_gemini_request(
    history: list[dict[str, Any]],
    question: str,
    image_data: bytes | None = None,
    image_mime: str | None = None,
    context: str | None = None,
) -> dict[str, Any]:
    if (image_data is None) != (image_mime is None):
        raise ValueError("Image bytes and MIME type must be provided together.")

    contents: list[dict[str, Any]] = []
    pending_user_message: str | None = None
    for message in history[-12:]:
        role = message.get("role")
        text = message.get("content", "")
        if role == "user" and text:
            pending_user_message = text
        elif role == "assistant" and text and pending_user_message:
            contents.extend(
                [
                    {"role": "user", "parts": [{"text": pending_user_message}]},
                    {"role": "model", "parts": [{"text": text}]},
                ]
            )
            pending_user_message = None

    latest_parts: list[dict[str, Any]] = [{"text": question}]
    if image_data is not None and image_mime is not None:
        if image_mime not in {"image/jpeg", "image/png", "image/webp"}:
            raise ValueError("Gemini supports JPEG, PNG, and WebP image uploads.")
        latest_parts.append(
            {"inlineData": {"mimeType": image_mime, "data": base64.b64encode(image_data).decode("ascii")}}
        )
    contents.append({"role": "user", "parts": latest_parts})

    system_text = GEMINI_SYSTEM_PROMPT + (f"\n\nContext from the app: {context}" if context else "")
    return {
        "systemInstruction": {"parts": [{"text": system_text}]},
        "contents": contents,
        "generationConfig": {"maxOutputTokens": MAX_OUTPUT_TOKENS},
    }


def extract_gemini_text(payload: dict[str, Any]) -> str:
    candidates = payload.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        feedback = payload.get("promptFeedback")
        reason = feedback.get("blockReason") if isinstance(feedback, dict) else None
        if reason:
            raise ValueError(f"Gemini declined this prompt ({reason}). Try rephrasing the question.")
        raise ValueError("Gemini returned no candidate response.")

    candidate = candidates[0]
    if not isinstance(candidate, dict):
        raise ValueError("Gemini returned an invalid candidate.")
    content = candidate.get("content")
    parts = content.get("parts") if isinstance(content, dict) else None
    finish = candidate.get("finishReason")
    if not isinstance(parts, list):
        if finish == "MAX_TOKENS":
            raise ValueError("Gemini ran out of output space before answering. Ask a shorter question.")
        if finish in ("SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT"):
            raise ValueError(f"Gemini stopped this answer ({finish}). Try rephrasing the question.")
        raise ValueError("Gemini returned a response without content.")

    text_parts = [p["text"] for p in parts if isinstance(p, dict) and isinstance(p.get("text"), str)
                  and not p.get("thought")]
    reply = "\n".join(text_parts).strip()
    if not reply:
        if finish == "MAX_TOKENS":
            raise ValueError("Gemini ran out of output space before answering. Ask a shorter question.")
        raise ValueError("Gemini returned no text response.")
    if finish == "MAX_TOKENS":
        reply += "\n\n(The answer was cut short. Ask a follow-up to continue.)"
    return reply


def _describe_http_error(response: requests.Response) -> GeminiError:
    status = getattr(response, "status_code", None)
    detail = ""
    try:
        body = response.json()
        detail = str(body.get("error", {}).get("message", ""))[:300]
    except Exception:
        detail = (getattr(response, "text", "") or "")[:200]
    friendly = {
        400: "Gemini rejected the request. If the message mentions the API key, the key is wrong or has expired.",
        401: "Gemini rejected the API key.",
        403: "This API key is not allowed to use Gemini (check key restrictions and that the Generative Language API is enabled).",
        404: "That Gemini model name was not found for your key.",
        429: "Gemini's free quota or rate limit was reached. Wait a minute and try again.",
    }.get(status, "Gemini is temporarily unavailable. Try again shortly." if status and status >= 500 else "Gemini request failed.")
    return GeminiError(f"{friendly} (HTTP {status}{': ' + detail if detail else ''})", status)


def request_gemini_reply(
    api_key: str,
    request_body: dict[str, Any],
    model: str = GEMINI_MODEL,
    retries: int = 2,
    sleep: Callable[[float], None] = time.sleep,
) -> str:
    url = gemini_url(model)
    response = None
    for attempt in range(retries + 1):
        try:
            response = requests.post(url, headers={"x-goog-api-key": api_key}, json=request_body, timeout=90)
        except requests.exceptions.RequestException as exc:
            if attempt < retries:
                sleep(1.5 * (attempt + 1))
                continue
            raise GeminiError("Could not reach Gemini. Check your internet connection.") from exc
        if getattr(response, "status_code", None) in RETRY_STATUSES and attempt < retries:
            sleep(1.5 * (attempt + 1))
            continue
        break
    try:
        response.raise_for_status()
    except requests.exceptions.HTTPError as exc:
        raise _describe_http_error(response) from exc
    payload = response.json()
    if not isinstance(payload, dict):
        raise ValueError("Gemini returned an invalid response.")
    return extract_gemini_text(payload)


def ask_gemini(
    api_key: str,
    history: list[dict[str, Any]],
    question: str,
    image_data: bytes | None = None,
    image_mime: str | None = None,
    context: str | None = None,
    model: str | None = None,
) -> tuple[str, str]:
    """Send a question; retry with fallback models if a model is missing or overloaded."""
    body = build_gemini_request(history, question, image_data, image_mime, context)
    candidates = [m for m in dict.fromkeys([model or GEMINI_MODEL, GEMINI_MODEL, *MODEL_FALLBACKS]) if m]
    last_error: GeminiError | None = None
    for name in candidates:
        try:
            return request_gemini_reply(api_key, body, model=name), name
        except GeminiError as exc:
            last_error = exc
            if exc.status not in {404, 503}:
                raise
    assert last_error is not None
    raise last_error
