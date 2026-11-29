"""Small, dependency-light client for the Groq chat completions API."""
from __future__ import annotations

import base64
import time
from typing import Any, Callable

import requests

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "qwen/qwen3.8-27b"
GROQ_VISION_MODEL = "qwen/qwen3.8-27b"
RETRY_STATUSES = (429, 500, 502, 503, 504)
GROQ_SYSTEM_PROMPT = (
    "You are a helpful, general-purpose AI assistant. Answer questions across topics clearly and accurately. "
    "Adapt your level of detail to the request, and state uncertainty rather than inventing facts. "
    "For farming questions, give practical, cautious advice and recommend local expertise for severe crop problems."
)


class GroqError(RuntimeError):
    """A Groq request failed. `status` is the HTTP status when there was one."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def build_groq_request(
    history: list[dict[str, Any]],
    question: str,
    image_data: bytes | None = None,
    image_mime: str | None = None,
    context: str | None = None,
) -> dict[str, Any]:
    if (image_data is None) != (image_mime is None):
        raise ValueError("Image bytes and MIME type must be provided together.")
    if image_mime is not None and image_mime not in {"image/jpeg", "image/png", "image/webp"}:
        raise ValueError("Groq supports JPEG, PNG, and WebP image uploads.")

    system_text = GROQ_SYSTEM_PROMPT + (f"\n\nContext from the app: {context}" if context else "")
    messages: list[dict[str, Any]] = [{"role": "system", "content": system_text}]
    for message in history[-12:]:
        role = message.get("role")
        text = message.get("content", "")
        if role in {"user", "assistant"} and isinstance(text, str) and text:
            messages.append({"role": role, "content": text})

    if image_data is not None and image_mime is not None:
        image_url = f"data:{image_mime};base64,{base64.b64encode(image_data).decode('ascii')}"
        user_content: str | list[dict[str, Any]] = [
            {"type": "text", "text": question},
            {"type": "image_url", "image_url": {"url": image_url}},
        ]
    else:
        user_content = question
    messages.append({"role": "user", "content": user_content})
    return {"messages": messages, "max_tokens": 4096}


def extract_groq_text(payload: dict[str, Any]) -> str:
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise ValueError("Groq returned no choice response.")
    message = choices[0].get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise ValueError("Groq returned no text response.")
    return content.strip()


def _describe_http_error(response: requests.Response) -> GroqError:
    status = getattr(response, "status_code", None)
    detail = ""
    try:
        body = response.json()
        error = body.get("error", {})
        detail = str(error.get("message", "") if isinstance(error, dict) else error)[:300]
    except Exception:
        detail = (getattr(response, "text", "") or "")[:200]

    friendly = {
        400: "Groq rejected the request. Check the selected model and request format.",
        401: "Groq rejected the API key.",
        403: "This API key is not allowed to use the requested Groq model.",
        404: "The requested Groq model or endpoint was not found.",
        429: "Groq's rate limit or quota was reached. Wait a moment and try again.",
    }.get(status, "Groq is temporarily unavailable. Try again shortly."
           if status and status >= 500 else "Groq request failed.")
    return GroqError(f"{friendly} (HTTP {status}{': ' + detail if detail else ''})", status)


def request_groq_reply(
    api_key: str,
    request_body: dict[str, Any],
    model: str = GROQ_MODEL,
    retries: int = 2,
    sleep: Callable[[float], None] = time.sleep,
) -> str:
    body = {**request_body, "model": model}
    response = None
    for attempt in range(retries + 1):
        try:
            response = requests.post(
                GROQ_API_URL,
                headers={"Authorization": f"Bearer {api_key}"},
                json=body,
                timeout=90,
            )
        except requests.exceptions.RequestException as exc:
            if attempt < retries:
                sleep(1.5 * (attempt + 1))
                continue
            raise GroqError("Could not reach Groq. Check your internet connection.") from exc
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
        raise ValueError("Groq returned an invalid response.")
    return extract_groq_text(payload)


def ask_groq(
    api_key: str,
    history: list[dict[str, Any]],
    question: str,
    image_data: bytes | None = None,
    image_mime: str | None = None,
    context: str | None = None,
    model: str | None = None,
) -> tuple[str, str]:
    body = build_groq_request(history, question, image_data, image_mime, context)
    if image_data is not None and (model is None or model == GROQ_MODEL):
        used_model = GROQ_VISION_MODEL
    else:
        used_model = model or GROQ_MODEL
    return request_groq_reply(api_key, body, model=used_model), used_model
