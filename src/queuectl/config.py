import json
import os
from typing import Any, Dict

CONFIG_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.json")

DEFAULT_CONFIG: Dict[str, Any] = {
    "max_retries": 3,
    "backoff_base": 2
}

def load_config() -> Dict[str, Any]:
    if not os.path.exists(CONFIG_FILE):
        save_config(DEFAULT_CONFIG)
    try:
        with open(CONFIG_FILE, "r") as f:
            return json.load(f)
    except (json.JSONDecodeError, FileNotFoundError):
        save_config(DEFAULT_CONFIG)
        return DEFAULT_CONFIG

def save_config(cfg: Dict[str, Any]) -> None:
    with open(CONFIG_FILE, "w") as f:
        json.dump(cfg, f, indent=2)

def set_config(key: str, value: Any) -> None:
    cfg = load_config()
    cfg[key] = value
    save_config(cfg)



