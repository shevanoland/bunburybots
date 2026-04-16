import json
from pathlib import Path
from typing import Any, Dict

BASE_DIR = Path(__file__).resolve().parent
STATE_DIR = BASE_DIR / ".state"
TELEGRAM_STATE_PATH = STATE_DIR / "telegram.json"


def _ensure_state_dir() -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)


def load_state(path: Path = TELEGRAM_STATE_PATH) -> Dict[str, Any]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_state(data: Dict[str, Any], path: Path = TELEGRAM_STATE_PATH) -> None:
    _ensure_state_dir()
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True)
