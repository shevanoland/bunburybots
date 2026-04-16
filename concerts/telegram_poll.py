import json
import os
from typing import Any, Dict, List
from urllib.parse import urlencode
from urllib.request import Request, urlopen

HELP_REPLY_TEXTS = {"start", "/start", "help", "/help"}

REQUEST_TIMEOUT_SECONDS = 20


def _get_token() -> str:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("Missing TELEGRAM_BOT_TOKEN")
    return token


def _api_get(method: str, params: Dict[str, Any]) -> Dict[str, Any]:
    token = _get_token()
    url = f"https://api.telegram.org/bot{token}/{method}?{urlencode(params)}"
    req = Request(url, method="GET")
    with urlopen(req, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        return json.loads(response.read().decode("utf-8"))


def get_updates(offset: int | None = None, limit: int = 10) -> List[Dict[str, Any]]:
    params: Dict[str, Any] = {"limit": limit, "timeout": 5}
    if offset is not None:
        params["offset"] = offset
    payload = _api_get("getUpdates", params)
    return payload.get("result", [])


def extract_band_replies(updates: List[Dict[str, Any]], expected_chat_id: str | None = None) -> tuple[int | None, List[Dict[str, str]]]:
    latest_update_id = None
    replies: List[Dict[str, str]] = []

    for item in updates:
        latest_update_id = item.get("update_id", latest_update_id)
        message = item.get("message") or {}
        text = (message.get("text") or "").strip()
        chat = message.get("chat") or {}
        chat_id = str(chat.get("id")) if chat.get("id") is not None else None

        if expected_chat_id and chat_id != str(expected_chat_id):
            continue
        if not text:
            continue
        normalized = text.lower()
        reply_type = "help" if normalized in HELP_REPLY_TEXTS else "band"
        replies.append({"type": reply_type, "text": text})

    return latest_update_id, replies
