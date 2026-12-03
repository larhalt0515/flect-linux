"""User settings for the engine layer, read at call time.

File: $XDG_CONFIG_HOME/flect/settings.json (default ~/.config/flect/settings.json)
Missing or broken file -> defaults. Unknown keys are ignored; only known
keys are overridden.
"""

import json
import os
from pathlib import Path

DEFAULTS: dict = {
    "jpeg_quality": 90,
    "webp_quality": 85,
    "png_compress_level": 6,
    "video_audio_bitrate_kbps": 128,
    "ocr_lang": None,
}

_KNOWN = set(DEFAULTS)


def settings_path() -> Path:
    """Resolve the settings file path at call time (env-swappable in tests)."""
    base = os.environ.get("XDG_CONFIG_HOME")
    root = Path(base) if base else Path.home() / ".config"
    return root / "flect" / "settings.json"


def load_settings() -> dict:
    cfg = dict(DEFAULTS)
    p = settings_path()
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return cfg
    if not isinstance(data, dict):
        return cfg
    for key, value in data.items():
        if key in _KNOWN:
            cfg[key] = value
    return cfg
