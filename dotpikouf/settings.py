"""Versioned desktop preferences. Project settings live inside the scene."""

import json
import os
from pathlib import Path
import tempfile

from .shortcut_defs import DEFAULT_SHORTCUTS, conflicts, keymap

DEFAULT_LAYOUT = {"tools":"left", "inspector":"right", "timeline":"bottom"}

DEFAULTS = {
    "version": 1, "language": "en", "theme": "dark", "startup": "sample", "grid": False,
    "new_width": 160, "new_height": 100, "new_fps": 12, "new_frames": 48, "export_scale": 1,
    "layout": DEFAULT_LAYOUT, "shortcuts": DEFAULT_SHORTCUTS,
}
LIMITS = {"new_width": (16, 512), "new_height": (16, 512), "new_fps": (1, 20),
          "new_frames": (1, 240), "export_scale": (1, 8)}

def data_home():
    override = os.environ.get("DOTPIKOUF_DATA_DIR")
    if override:
        return Path(override)
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "DotPikouf"

def validate(values):
    settings = DEFAULTS.copy()
    settings["layout"] = DEFAULT_LAYOUT.copy()
    settings["shortcuts"] = DEFAULT_SHORTCUTS.copy()
    for key, (low, high) in LIMITS.items():
        value = values.get(key)
        if type(value) is int and low <= value <= high:
            settings[key] = value
    if values.get("theme") in ("dark", "light"):
        settings["theme"] = values["theme"]
    if values.get("language") in ("en", "ja"):
        settings["language"] = values["language"]
    if values.get("startup") in ("sample", "blank"):
        settings["startup"] = values["startup"]
    if type(values.get("grid")) is bool:
        settings["grid"] = values["grid"]
    layout = values.get("layout")
    if isinstance(layout,dict):
        for key,target in DEFAULT_LAYOUT.items():
            if layout.get(key) in (("top","bottom") if key=="timeline" else ("left","right")):
                settings["layout"][key]=layout[key]
    if isinstance(values.get("shortcuts"),dict):
        try:
            keys = keymap(values["shortcuts"])
            if not conflicts(keys):
                settings["shortcuts"] = keys
        except ValueError:
            pass
    return settings

def load():
    path = data_home() / "settings.json"
    try:
        with path.open("r", encoding="utf-8") as stream:
            contents = json.loads(stream.read(65537))
        if isinstance(contents, dict) and type(contents.get("version")) is int and contents["version"] == 1:
            return validate(contents)
    except (OSError, ValueError, RecursionError):
        pass
    return validate({})

def save(values):
    directory = data_home()
    directory.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".settings-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(validate(values), stream, indent=2)
            stream.write("\n")
        os.replace(temporary, directory / "settings.json")
    finally:
        Path(temporary).unlink(missing_ok=True)
