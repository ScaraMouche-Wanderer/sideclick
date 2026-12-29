#!/usr/bin/env python3
"""Shared configuration, shortcut parsing, device discovery, and service helpers for Sideclick."""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "sideclick"
CONFIG_FILE = CONFIG_DIR / "config.json"
FOCUS_FILE = CONFIG_DIR / "focus-app"
PID_FILE = CONFIG_DIR / "sideclickd.pid"
LOG_FILE = CONFIG_DIR / "sideclickd.log"
STATE_FILE = CONFIG_DIR / "daemon-state.json"

SYSTEMD_USER_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "systemd" / "user"
SYSTEMD_UNIT_NAME = "sideclickd.service"
SYSTEMD_UNIT_FILE = SYSTEMD_USER_DIR / SYSTEMD_UNIT_NAME

EXTENSION_UUID = "sideclick@local"
EXTENSION_DIR = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "gnome-shell" / "extensions" / EXTENSION_UUID

BUTTONS = {
    "BTN_SIDE": "Side button 1 (usually Back · BTN_SIDE)",
    "BTN_EXTRA": "Side button 2 (usually Forward · BTN_EXTRA)",
    "BTN_BACK": "Back button (BTN_BACK)",
    "BTN_FORWARD": "Forward button (BTN_FORWARD)",
}

ACTION_IDS = ["passthrough", "shortcut", "command", "dpi_cycle", "none"]
SINGLE_ACTION_LABELS = ["Default Back / Forward", "Keyboard shortcut", "Run command", "Cycle DPI stage", "Disabled (do nothing)"]
DOUBLE_ACTION_IDS = ["none", "passthrough", "shortcut", "command", "dpi_cycle"]
DOUBLE_ACTION_LABELS = ["Off (instant single click)", "Default Back / Forward", "Keyboard shortcut", "Run command", "Cycle DPI stage"]
TRIPLE_ACTION_IDS = ["none", "passthrough", "shortcut", "command", "dpi_cycle"]
TRIPLE_ACTION_LABELS = ["Off (disabled)", "Default Back / Forward", "Keyboard shortcut", "Run command", "Cycle DPI stage"]
DEFAULT_DPI_STAGES = [800, 1200, 1600, 2400, 3200]

# Fallback Linux KEY_* / BTN_* codes used for validation when python-evdev is absent.
FALLBACK_ECODES = {
    "KEY_ESC": 1, "KEY_1": 2, "KEY_2": 3, "KEY_3": 4, "KEY_4": 5, "KEY_5": 6,
    "KEY_6": 7, "KEY_7": 8, "KEY_8": 9, "KEY_9": 10, "KEY_0": 11,
    "KEY_MINUS": 12, "KEY_EQUAL": 13, "KEY_BACKSPACE": 14, "KEY_TAB": 15,
    "KEY_Q": 16, "KEY_W": 17, "KEY_E": 18, "KEY_R": 19, "KEY_T": 20,
    "KEY_Y": 21, "KEY_U": 22, "KEY_I": 23, "KEY_O": 24, "KEY_P": 25,
    "KEY_LEFTBRACE": 26, "KEY_RIGHTBRACE": 27, "KEY_ENTER": 28, "KEY_LEFTCTRL": 29,
    "KEY_A": 30, "KEY_S": 31, "KEY_D": 32, "KEY_F": 33, "KEY_G": 34,
    "KEY_H": 35, "KEY_J": 36, "KEY_K": 37, "KEY_L": 38, "KEY_SEMICOLON": 39,
    "KEY_APOSTROPHE": 40, "KEY_GRAVE": 41, "KEY_LEFTSHIFT": 42, "KEY_BACKSLASH": 43,
    "KEY_Z": 44, "KEY_X": 45, "KEY_C": 46, "KEY_V": 47, "KEY_B": 48,
    "KEY_N": 49, "KEY_M": 50, "KEY_COMMA": 51, "KEY_DOT": 52, "KEY_SLASH": 53,
    "KEY_RIGHTSHIFT": 54, "KEY_KPASTERISK": 55, "KEY_LEFTALT": 56, "KEY_SPACE": 57,
    "KEY_CAPSLOCK": 58, "KEY_F1": 59, "KEY_F2": 60, "KEY_F3": 61, "KEY_F4": 62,
    "KEY_F5": 63, "KEY_F6": 64, "KEY_F7": 65, "KEY_F8": 66, "KEY_F9": 67,
    "KEY_F10": 68, "KEY_NUMLOCK": 69, "KEY_SCROLLLOCK": 70, "KEY_KP7": 71,
    "KEY_KP8": 72, "KEY_KP9": 73, "KEY_KPMINUS": 74, "KEY_KP4": 75,
    "KEY_KP5": 76, "KEY_KP6": 77, "KEY_KPPLUS": 78, "KEY_KP1": 79,
    "KEY_KP2": 80, "KEY_KP3": 81, "KEY_KP0": 82, "KEY_KPDOT": 83,
    "KEY_F11": 87, "KEY_F12": 88, "KEY_KPENTER": 96, "KEY_RIGHTCTRL": 97,
    "KEY_KPSLASH": 98, "KEY_SYSRQ": 99, "KEY_RIGHTALT": 100, "KEY_HOME": 102,
    "KEY_UP": 103, "KEY_PAGEUP": 104, "KEY_LEFT": 105, "KEY_RIGHT": 106,
    "KEY_END": 107, "KEY_DOWN": 108, "KEY_PAGEDOWN": 109, "KEY_INSERT": 110,
    "KEY_DELETE": 111, "KEY_MUTE": 113, "KEY_VOLUMEDOWN": 114, "KEY_VOLUMEUP": 115,
    "KEY_PAUSE": 119, "KEY_LEFTMETA": 125, "KEY_RIGHTMETA": 126, "KEY_COMPOSE": 127,
    "KEY_COPY": 133, "KEY_PASTE": 135, "KEY_CUT": 137, "KEY_NEXTSONG": 163,
    "KEY_PLAYPAUSE": 164, "KEY_PREVIOUSSONG": 165, "KEY_STOPCD": 166,
    "KEY_F13": 183, "KEY_F14": 184, "KEY_F15": 185, "KEY_F16": 186,
    "KEY_F17": 187, "KEY_F18": 188, "KEY_F19": 189, "KEY_F20": 190,
    "KEY_F21": 191, "KEY_F22": 192, "KEY_F23": 193, "KEY_F24": 194,
    "KEY_BRIGHTNESSDOWN": 224, "KEY_BRIGHTNESSUP": 225,
    "KEY_CALC": 140, "KEY_SLEEP": 142, "KEY_FILE": 144, "KEY_WWW": 150,
    "KEY_SUSPEND": 205, "KEY_SEARCH": 217, "KEY_SWITCHVIDEOMODE": 227,
    "KEY_MICMUTE": 248, "KEY_TOUCHPAD_TOGGLE": 530,
    "BTN_SIDE": 0x113, "BTN_EXTRA": 0x114, "BTN_FORWARD": 0x115, "BTN_BACK": 0x116,
}

MODIFIER_MAP = {
    "CTRL": ("KEY_LEFTCTRL", "Ctrl"),
    "CONTROL": ("KEY_LEFTCTRL", "Ctrl"),
    "LCTRL": ("KEY_LEFTCTRL", "Ctrl"),
    "LEFTCTRL": ("KEY_LEFTCTRL", "Ctrl"),
    "RCTRL": ("KEY_RIGHTCTRL", "RCtrl"),
    "RIGHTCTRL": ("KEY_RIGHTCTRL", "RCtrl"),
    "ALT": ("KEY_LEFTALT", "Alt"),
    "LALT": ("KEY_LEFTALT", "Alt"),
    "LEFTALT": ("KEY_LEFTALT", "Alt"),
    "RALT": ("KEY_RIGHTALT", "AltGr"),
    "ALTGR": ("KEY_RIGHTALT", "AltGr"),
    "RIGHTALT": ("KEY_RIGHTALT", "AltGr"),
    "SHIFT": ("KEY_LEFTSHIFT", "Shift"),
    "LSHIFT": ("KEY_LEFTSHIFT", "Shift"),
    "LEFTSHIFT": ("KEY_LEFTSHIFT", "Shift"),
    "RSHIFT": ("KEY_RIGHTSHIFT", "RShift"),
    "RIGHTSHIFT": ("KEY_RIGHTSHIFT", "RShift"),
    "SUPER": ("KEY_LEFTMETA", "Super"),
    "META": ("KEY_LEFTMETA", "Super"),
    "WIN": ("KEY_LEFTMETA", "Super"),
    "MOD4": ("KEY_LEFTMETA", "Super"),
    "LSUPER": ("KEY_LEFTMETA", "Super"),
    "RSUPER": ("KEY_RIGHTMETA", "RSuper"),
}

KEY_ALIASES = {
    "ESC": "ESC", "ESCAPE": "ESC",
    "ENTER": "ENTER", "RETURN": "ENTER", "KP_ENTER": "KPENTER",
    "SPACE": "SPACE", "SPACEBAR": "SPACE",
    "TAB": "TAB", "ISO_LEFT_TAB": "TAB",
    "BACKSPACE": "BACKSPACE", "BS": "BACKSPACE",
    "DELETE": "DELETE", "DEL": "DELETE",
    "INSERT": "INSERT", "INS": "INSERT",
    "UP": "UP", "DOWN": "DOWN", "LEFT": "LEFT", "RIGHT": "RIGHT",
    "HOME": "HOME", "END": "END",
    "PAGEUP": "PAGEUP", "PGUP": "PAGEUP", "PAGE_UP": "PAGEUP", "PRIOR": "PAGEUP",
    "PAGEDOWN": "PAGEDOWN", "PGDN": "PAGEDOWN", "PAGE_DOWN": "PAGEDOWN", "NEXT": "PAGEDOWN",
    "PRINT": "SYSRQ", "PRINTSCREEN": "SYSRQ", "PRTSC": "SYSRQ", "SYSRQ": "SYSRQ",
    "CAPS": "CAPSLOCK", "CAPSLOCK": "CAPSLOCK", "CAPS_LOCK": "CAPSLOCK",
    "PAUSE": "PAUSE", "BREAK": "PAUSE",
    "MENU": "COMPOSE", "COMPOSE": "COMPOSE",
    "-": "MINUS", "MINUS": "MINUS",
    "=": "EQUAL", "EQUAL": "EQUAL", "EQUALS": "EQUAL",
    "+": "KPPLUS", "PLUS": "KPPLUS",
    "[": "LEFTBRACE", "BRACKETLEFT": "LEFTBRACE", "LEFTBRACE": "LEFTBRACE",
    "]": "RIGHTBRACE", "BRACKETRIGHT": "RIGHTBRACE", "RIGHTBRACE": "RIGHTBRACE",
    "\\": "BACKSLASH", "BACKSLASH": "BACKSLASH",
    ";": "SEMICOLON", "SEMICOLON": "SEMICOLON",
    "'": "APOSTROPHE", "APOSTROPHE": "APOSTROPHE", "QUOTE": "APOSTROPHE",
    "`": "GRAVE", "GRAVE": "GRAVE", "BACKTICK": "GRAVE", "TILDE": "GRAVE",
    ",": "COMMA", "COMMA": "COMMA",
    ".": "DOT", "DOT": "DOT", "PERIOD": "DOT",
    "/": "SLASH", "SLASH": "SLASH",
    "XF86AUDIORAISEVOLUME": "VOLUMEUP", "AUDIORAISEVOLUME": "VOLUMEUP", "VOLUMEUP": "VOLUMEUP", "VOLUP": "VOLUMEUP",
    "XF86AUDIOLOWERVOLUME": "VOLUMEDOWN", "AUDIOLOWERVOLUME": "VOLUMEDOWN", "VOLUMEDOWN": "VOLUMEDOWN", "VOLDOWN": "VOLUMEDOWN",
    "XF86AUDIOMUTE": "MUTE", "AUDIOMUTE": "MUTE", "MUTE": "MUTE",
    "XF86AUDIOMICMUTE": "MICMUTE", "AUDIOMICMUTE": "MICMUTE", "MICMUTE": "MICMUTE",
    "XF86AUDIOPLAY": "PLAYPAUSE", "AUDIOPLAY": "PLAYPAUSE", "PLAYPAUSE": "PLAYPAUSE", "PLAY": "PLAYPAUSE",
    "XF86AUDIONEXT": "NEXTSONG", "AUDIONEXT": "NEXTSONG", "NEXTSONG": "NEXTSONG",
    "XF86AUDIOPREV": "PREVIOUSSONG", "AUDIOPREV": "PREVIOUSSONG", "PREVIOUSSONG": "PREVIOUSSONG", "PREVSONG": "PREVIOUSSONG",
    "XF86AUDIOSTOP": "STOPCD", "AUDIOSTOP": "STOPCD", "STOPCD": "STOPCD",
    "XF86MONBRIGHTNESSUP": "BRIGHTNESSUP", "MONBRIGHTNESSUP": "BRIGHTNESSUP", "BRIGHTNESSUP": "BRIGHTNESSUP",
    "XF86MONBRIGHTNESSDOWN": "BRIGHTNESSDOWN", "MONBRIGHTNESSDOWN": "BRIGHTNESSDOWN", "BRIGHTNESSDOWN": "BRIGHTNESSDOWN",
    "XF86CALCULATOR": "CALC", "CALCULATOR": "CALC", "CALC": "CALC",
    "XF86EXPLORER": "FILE", "EXPLORER": "FILE", "FILE": "FILE",
    "XF86TOUCHPADTOGGLE": "TOUCHPAD_TOGGLE", "TOUCHPADTOGGLE": "TOUCHPAD_TOGGLE", "TOUCHPAD_TOGGLE": "TOUCHPAD_TOGGLE",
    "XF86DISPLAY": "SWITCHVIDEOMODE", "DISPLAY": "SWITCHVIDEOMODE", "SWITCHVIDEOMODE": "SWITCHVIDEOMODE",
    "XF86SLEEP": "SLEEP", "SLEEP": "SLEEP",
    "XF86SUSPEND": "SUSPEND", "SUSPEND": "SUSPEND",
    "XF86WWW": "WWW", "WWW": "WWW",
    "XF86SEARCH": "SEARCH", "SEARCH": "SEARCH",
}

VIRTUAL_DEVICE_NAMES = ("ydotoold virtual device",)


def _ecode_table():
    try:
        from evdev import ecodes
        return ecodes.ecodes
    except ImportError:
        return FALLBACK_ECODES


def default_profile():
    return {
        name: {
            "single": {"type": "passthrough"},
            "double": {"type": "none"},
            "triple": {"type": "none"},
        }
        for name in BUTTONS
    }


def default_dpi_config():
    return {
        "base_dpi": 1200,
        "active_stage": 1,
        "stages": list(DEFAULT_DPI_STAGES),
        "accel_profile": "default",
    }


def normalize_dpi_config(raw: dict | None) -> dict:
    dpi = dict(default_dpi_config())
    if isinstance(raw, dict):
        stages = raw.get("stages")
        if isinstance(stages, list) and len(stages) >= 2:
            cleaned = [max(400, min(3200, int(v))) for v in stages[:5]]
            while len(cleaned) < 5:
                cleaned.append(DEFAULT_DPI_STAGES[len(cleaned)])
            dpi["stages"] = cleaned
        try:
            dpi["base_dpi"] = max(400, min(3200, int(raw.get("base_dpi", 1200))))
        except (TypeError, ValueError):
            dpi["base_dpi"] = 1200
        try:
            idx = int(raw.get("active_stage", 1))
        except (TypeError, ValueError):
            idx = 1
        dpi["active_stage"] = max(0, min(len(dpi["stages"]) - 1, idx))
        accel = str(raw.get("accel_profile", "default")).strip()
        dpi["accel_profile"] = accel if accel in ("default", "flat") else "default"
    return dpi


def active_dpi_value(config: dict) -> int:
    dpi = normalize_dpi_config(config.get("dpi"))
    return dpi["stages"][dpi["active_stage"]]


def dpi_scale_factor(config: dict) -> float:
    dpi = normalize_dpi_config(config.get("dpi"))
    target = dpi["stages"][dpi["active_stage"]]
    base = max(400, dpi["base_dpi"])
    return max(0.25, min(4.0, target / float(base)))


def apply_gnome_accel_profile(profile: str) -> bool:
    if profile not in ("default", "flat") or not shutil.which("gsettings"):
        return False
    try:
        res = subprocess.run(
            ["gsettings", "set", "org.gnome.desktop.peripherals.mouse", "accel-profile", profile],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2,
        )
        return res.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def read_gnome_volume_step(default: int = 6) -> int:
    if not shutil.which("gsettings"):
        return default
    try:
        res = subprocess.run(
            ["gsettings", "get", "org.gnome.settings-daemon.plugins.media-keys", "volume-step"],
            capture_output=True, text=True, timeout=2,
        )
        if res.returncode == 0:
            return max(1, min(20, int(res.stdout.strip())))
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return default


def apply_gnome_volume_step(step: int) -> bool:
    clamped = max(1, min(20, int(step)))
    if not shutil.which("gsettings"):
        return False
    try:
        res = subprocess.run(
            ["gsettings", "set", "org.gnome.settings-daemon.plugins.media-keys", "volume-step", str(clamped)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2,
        )
        return res.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def default_config():
    return {
        "device_name": "",
        "device_path": "",
        "double_click_ms": 300,
        "pair_back_forward": True,
        "dpi": default_dpi_config(),
        "profiles": {"*": default_profile()},
    }


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def load_config(path: Path = CONFIG_FILE) -> dict:
    if not path.exists():
        return default_config()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return default_config()
        data.setdefault("device_name", "")
        data.setdefault("device_path", "")
        data.setdefault("double_click_ms", 300)
        data.setdefault("pair_back_forward", True)
        data["dpi"] = normalize_dpi_config(data.get("dpi"))
        profiles = data.setdefault("profiles", {})
        if not isinstance(profiles, dict):
            profiles = {}
            data["profiles"] = profiles
        base = profiles.setdefault("*", default_profile())
        for btn in BUTTONS:
            btn_cfg = base.setdefault(btn, {
                "single": {"type": "passthrough"},
                "double": {"type": "none"},
                "triple": {"type": "none"},
            })
            btn_cfg.setdefault("single", {"type": "passthrough"})
            btn_cfg.setdefault("double", {"type": "none"})
            btn_cfg.setdefault("triple", {"type": "none"})
        return data
    except (OSError, json.JSONDecodeError):
        return default_config()


def save_config(data: dict, path: Path = CONFIG_FILE) -> None:
    _atomic_write(path, json.dumps(data, indent=2) + "\n")


def action_summary(action: dict, fallback_label: str = "Default") -> str:
    kind = (action or {}).get("type", "passthrough")
    if kind == "passthrough":
        return fallback_label
    if kind == "none":
        return "Off"
    if kind == "dpi_cycle":
        return "Cycle DPI"
    if kind == "shortcut":
        text = (action.get("shortcut") or "").strip()
        return text or "Set shortcut"
    if kind == "command":
        cmd = (action.get("command") or "").strip()
        if not cmd:
            return "Set command"
        return cmd if len(cmd) <= 18 else cmd[:15] + "..."
    return fallback_label


def resolve_action(config: dict, button_name: str, gesture: str, app_id: str = "") -> dict:
    profiles = config.get("profiles", {})
    base_profile = profiles.get("*", {})
    if app_id and app_id in profiles:
        app_profile = profiles[app_id]
        btn_cfg = app_profile.get(button_name)
        if isinstance(btn_cfg, dict) and gesture in btn_cfg:
            return btn_cfg[gesture]
    base_btn = base_profile.get(button_name)
    if isinstance(base_btn, dict) and gesture in base_btn:
        return base_btn[gesture]
    return {"type": "passthrough" if gesture == "single" else "none"}


def _split_shortcut_tokens(spec: str) -> list[str]:
    text = spec.strip()
    if not text:
        return []
    # Support both "Ctrl+Shift+T" and GTK-style "<Control><Shift>t".
    if "<" in text and ">" in text:
        tokens = []
        idx = 0
        while idx < len(text):
            if text[idx] == "<":
                end = text.find(">", idx + 1)
                if end == -1:
                    break
                tokens.append(text[idx + 1 : end].strip())
                idx = end + 1
            else:
                rest = text[idx:].strip()
                if rest:
                    tokens.extend(t for t in rest.split("+") if t)
                break
        return [t for t in tokens if t]

    tokens = []
    current = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "+":
            if current:
                tokens.append("".join(current).strip())
                current = []
            elif i == len(text) - 1 or (tokens and text[i - 1] == "+"):
                # Trailing '+' or '++' represents the '+' key itself.
                tokens.append("+")
        else:
            current.append(ch)
        i += 1
    if current:
        tokens.append("".join(current).strip())
    return [t for t in tokens if t]


def parse_shortcut(spec: str, table: dict | None = None) -> tuple[list[int], int, str]:
    """Parse a human-readable shortcut into (modifier_keycodes, main_keycode, normalized_label)."""
    codes = table if table is not None else _ecode_table()
    parts = _split_shortcut_tokens(spec)
    if not parts:
        raise ValueError("Enter a shortcut such as Ctrl+W or Super+Left")

    modifiers: list[int] = []
    mod_labels: list[str] = []
    main_code: int | None = None
    main_label = ""

    for raw in parts:
        upper = raw.upper().replace(" ", "")
        if upper in MODIFIER_MAP:
            ecode_name, pretty = MODIFIER_MAP[upper]
            code = codes.get(ecode_name)
            if code is None:
                raise ValueError(f"Unsupported modifier: {raw}")
            if isinstance(code, list):
                code = code[0]
            if code not in modifiers:
                modifiers.append(code)
                mod_labels.append(pretty)
            continue

        if main_code is not None:
            raise ValueError("Use only one non-modifier key in a shortcut")

        mapped = KEY_ALIASES.get(upper, upper)
        candidate_name = mapped if mapped.startswith(("KEY_", "BTN_")) else f"KEY_{mapped}"
        code = codes.get(candidate_name)
        if isinstance(code, list):
            code = code[0]
        if code is None:
            raise ValueError(f"Unknown key name: {raw}")
        main_code = int(code)
        main_label = raw if len(raw) > 1 and not raw.isupper() else mapped.title() if len(mapped) > 1 else mapped

    if main_code is None:
        if len(modifiers) == 1 and mod_labels[0] in ("Super", "RSuper") and not spec.strip().endswith("+"):
            return [], modifiers[0], mod_labels[0]
        raise ValueError("Shortcut needs a main key, for example Ctrl+W")

    normalized = "+".join([*mod_labels, main_label])
    return modifiers, main_code, normalized


def parse_shortcut_sequence(spec: str, table: dict | None = None) -> tuple[list[tuple[list[int], int]], str]:
    """Parse a shortcut chord or multi-tap sequence (e.g. 'Super', '2x Super', 'Super, Super')."""
    text = spec.strip()
    if not text:
        raise ValueError("Enter a shortcut such as Ctrl+W, Super, or 2x Super")

    steps: list[tuple[list[int], int]] = []
    labels: list[str] = []
    for raw_part in text.split(","):
        part = raw_part.strip()
        if not part:
            raise ValueError("Empty step in shortcut sequence")
        repeat = 1
        match = re.match(r"^\s*([1-5])\s*(?:x|\*|×|\s)\s*(.+)$", part, flags=re.IGNORECASE)
        if match:
            repeat = int(match.group(1))
            part = match.group(2).strip()
        mods, main, label = parse_shortcut(part, table=table)
        for _ in range(repeat):
            steps.append((mods, main))
        labels.append(f"{repeat}x {label}" if repeat > 1 else label)

    return steps, ", ".join(labels)


def is_virtual_device_name(name: str) -> bool:
    lower = name.lower()
    return name.startswith("Sideclick:") or lower in VIRTUAL_DEVICE_NAMES


def discover_devices(include_virtual: bool = False) -> tuple[list[dict], str | None]:
    """Return (devices, error_message) where each device has name, path, buttons, virtual, phys."""
    try:
        from evdev import InputDevice, ecodes, list_devices
    except ImportError:
        return [], "python-evdev is not installed (run: sudo pacman -S python-evdev)"

    devices = []
    permission_denied = False
    for path in sorted(list_devices()):
        dev = None
        try:
            dev = InputDevice(path)
            name = dev.name or Path(path).name
            if name.startswith("Sideclick:"):
                continue
            virtual = is_virtual_device_name(name)
            if virtual and not include_virtual:
                continue
            keys = set(dev.capabilities().get(ecodes.EV_KEY, []))
            supported = [btn for btn in BUTTONS if getattr(ecodes, btn) in keys]
            if supported:
                devices.append({
                    "name": name,
                    "path": path,
                    "buttons": supported,
                    "virtual": virtual,
                    "phys": getattr(dev, "phys", "") or "",
                })
        except PermissionError:
            permission_denied = True
        except OSError:
            continue
        finally:
            if dev is not None:
                try:
                    dev.close()
                except OSError:
                    pass

    devices.sort(key=lambda item: (item["virtual"], item["name"].casefold(), item["path"]))
    if not devices and permission_denied:
        return [], "Permission denied reading /dev/input/event* (check input group or udev rules)"
    return devices, None


def installed_apps() -> list[tuple[str, str]]:
    """Return sorted [(desktop_id, display_name)] across standard XDG, Flatpak, and Snap dirs."""
    search_roots = [
        Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "applications",
        Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "flatpak/exports/share/applications",
        Path("/var/lib/flatpak/exports/share/applications"),
        Path("/usr/local/share/applications"),
        Path("/usr/share/applications"),
        Path("/var/lib/snapd/desktop/applications"),
    ]
    seen: dict[str, str] = {}
    for root in search_roots:
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*.desktop")):
            try:
                rel = path.relative_to(root)
                desktop_id = "-".join(rel.parts) if len(rel.parts) > 1 else path.name
                in_entry = False
                name = ""
                hidden = False
                no_display = False
                app_type = ""
                for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                    stripped = line.strip()
                    if not stripped or stripped.startswith("#"):
                        continue
                    if stripped.startswith("[") and stripped.endswith("]"):
                        in_entry = stripped == "[Desktop Entry]"
                        continue
                    if not in_entry or "=" not in stripped:
                        continue
                    key, val = stripped.split("=", 1)
                    if key == "Name" and not name:
                        name = val.strip()
                    elif key == "NoDisplay":
                        no_display = val.strip().lower() == "true"
                    elif key == "Hidden":
                        hidden = val.strip().lower() == "true"
                    elif key == "Type":
                        app_type = val.strip()
                if hidden or no_display or (app_type and app_type != "Application"):
                    continue
                seen.setdefault(desktop_id, name or path.stem)
            except OSError:
                continue
    return sorted(seen.items(), key=lambda item: (item[1].casefold(), item[0].casefold()))


def read_focus_app(path: Path = FOCUS_FILE) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def write_daemon_state(status: str, detail: str = "", device_name: str = "", device_path: str = "",
                       pid: int | None = None, path: Path = STATE_FILE) -> None:
    payload = {
        "status": status,
        "detail": detail,
        "device_name": device_name,
        "device_path": device_path,
        "pid": pid if pid is not None else os.getpid(),
        "updated_at": time.time(),
    }
    try:
        _atomic_write(path, json.dumps(payload, indent=2) + "\n")
    except OSError:
        pass


def read_daemon_state(path: Path = STATE_FILE) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _systemd_available() -> bool:
    if not shutil.which("systemctl"):
        return False
    res = subprocess.run(
        ["systemctl", "--user", "show-environment"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2,
    )
    return res.returncode == 0


def _pid_is_sideclickd(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    cmdline_file = Path(f"/proc/{pid}/cmdline")
    try:
        cmdline = cmdline_file.read_bytes().decode("utf-8", errors="replace")
        return "sideclickd.py" in cmdline
    except OSError:
        return True


def running_daemon_pid(pid_file: Path = PID_FILE) -> int | None:
    try:
        pid = int(pid_file.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None
    if _pid_is_sideclickd(pid):
        return pid
    return None


def ensure_systemd_unit(daemon_script: Path, unit_file: Path = SYSTEMD_UNIT_FILE) -> None:
    python_bin = "/usr/bin/python3" if Path("/usr/bin/python3").exists() else sys.executable
    unit_content = f"""[Unit]
Description=Sideclick Mouse Button Remapper
After=graphical-session.target
PartOf=graphical-session.target

[Service]
Type=simple
ExecStart={python_bin} {daemon_script.resolve()}
Restart=on-failure
RestartSec=2
StandardOutput=append:{LOG_FILE}
StandardError=append:{LOG_FILE}

[Install]
WantedBy=graphical-session.target
"""
    existing = ""
    try:
        existing = unit_file.read_text(encoding="utf-8")
    except OSError:
        pass
    if existing != unit_content:
        _atomic_write(unit_file, unit_content)
        if _systemd_available():
            subprocess.run(["systemctl", "--user", "daemon-reload"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)


def is_daemon_running() -> tuple[bool, str]:
    """Return (running, source) where source is 'systemd', 'pid', or ''."""
    if running_daemon_pid() is not None:
        return True, "systemd" if SYSTEMD_UNIT_FILE.exists() else "pid"
    if SYSTEMD_UNIT_FILE.exists() and _systemd_available():
        res = subprocess.run(
            ["systemctl", "--user", "is-active", SYSTEMD_UNIT_NAME],
            capture_output=True, text=True, timeout=2,
        )
        if res.returncode == 0 and res.stdout.strip() == "active":
            return True, "systemd"
    return False, ""


def start_daemon(daemon_script: Path) -> tuple[bool, str]:
    running, _ = is_daemon_running()
    if running:
        return True, "Already running"
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    if _systemd_available():
        ensure_systemd_unit(daemon_script)
        res = subprocess.run(
            ["systemctl", "--user", "start", SYSTEMD_UNIT_NAME],
            capture_output=True, text=True, timeout=5,
        )
        if res.returncode == 0:
            return True, "Started via systemd --user"
        err = res.stderr.strip() or res.stdout.strip() or f"exit {res.returncode}"
        return False, f"systemd start failed: {err}"

    python_bin = "/usr/bin/python3" if Path("/usr/bin/python3").exists() else sys.executable
    with LOG_FILE.open("a", encoding="utf-8") as log:
        subprocess.Popen(
            [python_bin, str(daemon_script.resolve())],
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            start_new_session=True,
        )
    return True, "Started background process"


def stop_daemon() -> tuple[bool, str]:
    stopped_any = False
    if _systemd_available():
        res = subprocess.run(
            ["systemctl", "--user", "is-active", SYSTEMD_UNIT_NAME],
            capture_output=True, text=True, timeout=2,
        )
        if res.returncode == 0:
            stop_res = subprocess.run(
                ["systemctl", "--user", "stop", SYSTEMD_UNIT_NAME],
                capture_output=True, text=True, timeout=5,
            )
            if stop_res.returncode == 0:
                stopped_any = True
    pid = running_daemon_pid()
    if pid is not None:
        try:
            os.kill(pid, signal.SIGTERM)
            for _ in range(20):
                if not _pid_is_sideclickd(pid):
                    break
                time.sleep(0.05)
            stopped_any = True
        except OSError:
            pass
    return True, "Stopped" if stopped_any else "Already stopped"


def is_autostart_enabled() -> bool:
    if not _systemd_available():
        return False
    res = subprocess.run(
        ["systemctl", "--user", "is-enabled", SYSTEMD_UNIT_NAME],
        capture_output=True, text=True, timeout=2,
    )
    return res.returncode == 0 and res.stdout.strip() == "enabled"


def set_autostart(enabled: bool, daemon_script: Path) -> tuple[bool, str]:
    if not _systemd_available():
        return False, "systemd --user is not available in this session"
    ensure_systemd_unit(daemon_script)
    action = "enable" if enabled else "disable"
    res = subprocess.run(
        ["systemctl", "--user", action, SYSTEMD_UNIT_NAME],
        capture_output=True, text=True, timeout=5,
    )
    if res.returncode == 0:
        return True, "Auto-start enabled" if enabled else "Auto-start disabled"
    return False, (res.stderr.strip() or res.stdout.strip() or f"systemctl {action} failed")


def system_diagnostics() -> dict:
    try:
        import evdev  # noqa: F401
        evdev_ok = True
    except ImportError:
        evdev_ok = False

    uinput_path = Path("/dev/uinput")
    uinput_exists = uinput_path.exists()
    uinput_rw = uinput_exists and os.access(uinput_path, os.R_OK | os.W_OK)

    ext_installed = (EXTENSION_DIR / "metadata.json").is_file() and (EXTENSION_DIR / "extension.js").is_file()
    ext_enabled = False
    if ext_installed and shutil.which("gnome-extensions"):
        res = subprocess.run(
            ["gnome-extensions", "info", EXTENSION_UUID],
            capture_output=True, text=True, timeout=2,
        )
        if res.returncode == 0:
            ext_enabled = bool(re.search(r"(?:Enabled:\s*Yes|State:\s*(?:ENABLED|ACTIVE))", res.stdout))

    return {
        "evdev_ok": evdev_ok,
        "uinput_exists": uinput_exists,
        "uinput_rw": uinput_rw,
        "extension_installed": ext_installed,
        "extension_enabled": ext_enabled,
        "systemd_ok": _systemd_available(),
    }
