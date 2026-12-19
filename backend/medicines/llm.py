"""Read a prescription with a vision LLM through any OpenAI-compatible chat-completions API.

Defaults to Google's Gemini API (it has a free tier), but Groq, OpenRouter, a local Ollama etc. work
by changing LLM_BASE_URL / LLM_MODEL. The LLM only *reads* the medicine names off the photo; the
company and generic name always come from our own database (see matching.py), so the model can't
invent a manufacturer.
"""
import base64
import io
import json
import re
import socket
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

from django.conf import settings
from PIL import Image

PROMPT = (
    "You are reading a photo of a doctor's prescription (printed or handwritten; it may be in "
    "English or Bangla). List every medicine the doctor prescribed.\n"
    "Rules:\n"
    "- Copy the medicine name exactly as written (brand name, or generic name if that is what is written).\n"
    "- Do NOT guess or correct a name you cannot read; skip it instead.\n"
    "- Do NOT add medicines that are not on the page, and do not name manufacturers.\n"
    "- Ignore patient details, doctor details, dates, diagnoses, tests and advice.\n"
    "Reply with JSON only, no other text, in exactly this shape:\n"
    '{"medicines": [{"name": "Napa", "strength": "500 mg", "line": "Tab. Napa 500mg 1+0+1"}]}\n'
    '"strength" is "" when not written. "line" is the full line as written on the prescription. '
    'If there are no medicines, reply {"medicines": []}.'
)


class LLMError(Exception):
    """The LLM engine failed. `status` is the HTTP status the API should answer with.
    `busy` marks a temporary overload on the provider's side (HTTP 500/502/503/504), worth retrying."""

    def __init__(self, message: str, status: int = 502, busy: bool = False):
        super().__init__(message)
        self.status = status
        self.busy = busy


def is_configured() -> bool:
    return bool(settings.LLM_API_KEY)


def info() -> dict:
    on = is_configured()
    return {
        "enabled": on,
        "model": settings.LLM_MODEL if on else "",
        "host": (urlparse(settings.LLM_BASE_URL).hostname or "") if on else "",  # who receives the photo
    }


def _data_url(img: Image.Image) -> str:
    longest = max(img.size)
    if longest > settings.LLM_MAX_SIDE:
        f = settings.LLM_MAX_SIDE / longest
        img = img.resize((round(img.width * f), round(img.height * f)), Image.LANCZOS)
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=88)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def _parse(text: str) -> list[dict]:
    """The model is asked for JSON only, but may wrap it in ```json fences or add a sentence."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I)
    try:
        data = json.loads(text)
    except ValueError:
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            raise LLMError("The AI model's answer could not be understood. Try again.") from None
        try:
            data = json.loads(m.group())
        except ValueError:
            raise LLMError("The AI model's answer could not be understood. Try again.") from None
    items = data.get("medicines") if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise LLMError("The AI model's answer could not be understood. Try again.")
    out = []
    for it in items:
        if isinstance(it, str):
            it = {"name": it}
        if not isinstance(it, dict):
            continue
        name = str(it.get("name") or "").strip()
        if not name:
            continue
        strength = str(it.get("strength") or "").strip()
        line = str(it.get("line") or "").strip() or f"{name} {strength}".strip()
        out.append({"name": name[:120], "strength": strength[:60], "line": line[:200]})
    return out[:60]


def _post(payload: dict) -> dict:
    url = settings.LLM_BASE_URL.rstrip("/") + "/chat/completions"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {settings.LLM_API_KEY}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=settings.LLM_TIMEOUT) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        code = e.code
        if code == 429:
            raise LLMError("The free AI quota is used up for now. Wait a minute and try again.", 429) from None
        if code in (401, 403):
            raise LLMError("The AI service rejected the API key. The site owner must check LLM_API_KEY.", 502) from None
        if code == 404:
            raise LLMError("The AI model name is not available. The site owner must check LLM_MODEL.", 502) from None
        if code == 400:
            raise LLMError("The AI service could not accept this image. Try a smaller or clearer photo.", 502) from None
        if code in (500, 502, 503, 504):
            raise LLMError("The free AI service is busy right now (high demand). Please try again in a few seconds.", 503, busy=True) from None
        raise LLMError(f"The AI service is having trouble (error {code}). Try again later.", 502) from None
    except (socket.timeout, TimeoutError):
        raise LLMError("The AI model took too long to answer. Try again.", 504) from None
    except (urllib.error.URLError, OSError):
        raise LLMError("Could not reach the AI service. Try again later.", 502) from None
    except ValueError:
        raise LLMError("The AI service sent an unreadable answer. Try again.", 502) from None


def _post_with_retry(payload: dict) -> dict:
    """Free tiers often answer 503 "overloaded" for a moment: wait a little and ask again."""
    delay = 1.0
    for attempt in range(settings.LLM_RETRIES + 1):
        try:
            return _post(payload)
        except LLMError as e:
            if not e.busy or attempt == settings.LLM_RETRIES:
                raise
            time.sleep(delay)
            delay *= 2


def _ask(model: str, content: list) -> dict:
    return _post_with_retry({
        "model": model, "temperature": 0, "max_tokens": 2048,
        "messages": [{"role": "user", "content": content}],
    })


def read_medicines(img: Image.Image) -> list[dict]:
    """Return [{"name", "strength", "line"}, ...] as read by the vision model."""
    if not is_configured():
        raise LLMError("The AI engine is not set up on this server (LLM_API_KEY is missing).", 503)
    parts = [
        {"type": "text", "text": PROMPT},
        {"type": "image_url", "image_url": {"url": _data_url(img)}},
    ]
    try:
        data = _ask(settings.LLM_MODEL, parts)
    except LLMError as e:
        # Still overloaded after the retries: try the backup model, if the owner configured one.
        if not (e.busy and settings.LLM_FALLBACK_MODEL):
            raise
        data = _ask(settings.LLM_FALLBACK_MODEL, parts)
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise LLMError("The AI model returned an empty answer. Try again.") from None
    if isinstance(content, list):  # some providers return a list of parts
        content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
    if not isinstance(content, str) or not content.strip():
        raise LLMError("The AI model returned an empty answer. Try again.")
    return _parse(content)
