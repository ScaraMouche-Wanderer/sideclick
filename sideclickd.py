#!/usr/bin/env python3
"""evdev/uinput remapping service for Sideclick mouse button actions."""
from __future__ import annotations

import math
import os
import select
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

try:
    from evdev import InputDevice, UInput, ecodes, list_devices
except ImportError:
    InputDevice = None  # type: ignore[assignment]
    UInput = None  # type: ignore[assignment]
    ecodes = None  # type: ignore[assignment]
    list_devices = None  # type: ignore[assignment]

from sideclick_common import (
    BUTTONS,
    CONFIG_DIR,
    CONFIG_FILE,
    PID_FILE,
    STATE_FILE,
    active_dpi_value,
    dpi_scale_factor,
    is_virtual_device_name,
    load_config,
    normalize_dpi_config,
    parse_shortcut_sequence,
    read_focus_app,
    resolve_action,
    running_daemon_pid,
    save_config,
    write_daemon_state,
)

BUTTON_CODE_TO_NAME = (
    {getattr(ecodes, name): name for name in BUTTONS} if ecodes is not None else {}
)

_STOP_REQUESTED = False


def _handle_signal(_signum, _frame):
    global _STOP_REQUESTED
    _STOP_REQUESTED = True


def _config_mtime() -> float:
    try:
        return CONFIG_FILE.stat().st_mtime
    except OSError:
        return 0.0


def find_device(config: dict) -> InputDevice | None:
    target_name = (config.get("device_name") or "").strip()
    target_path = (config.get("device_path") or "").strip()

    candidates: list[str] = []
    if target_path and Path(target_path).exists():
        candidates.append(target_path)
    for path in sorted(list_devices()):
        if path not in candidates:
            candidates.append(path)

    fallback_device: InputDevice | None = None
    for candidate in candidates:
        device = None
        try:
            device = InputDevice(candidate)
            name = device.name or Path(candidate).name
            if name.startswith("Sideclick:"):
                device.close()
                continue
            if is_virtual_device_name(name) and name != target_name:
                device.close()
                continue
            keys = set(device.capabilities().get(ecodes.EV_KEY, []))
            if not any(code in keys for code in BUTTON_CODE_TO_NAME):
                device.close()
                continue

            if not target_name:
                return device
            if name == target_name:
                if target_path and candidate == target_path:
                    return device
                if fallback_device is None:
                    fallback_device = device
                    continue
            device.close()
        except (OSError, PermissionError):
            if device is not None:
                try:
                    device.close()
                except OSError:
                    pass
            continue
    return fallback_device


class Remapper:
    def __init__(self, device: InputDevice):
        self.device = device
        caps = device.capabilities(absinfo=True)
        caps.pop(ecodes.EV_SYN, None)
        keys = set(caps.get(ecodes.EV_KEY, []))
        keys.update(BUTTON_CODE_TO_NAME.keys())
        key_max = getattr(ecodes, "KEY_MAX", 0x2FF)
        for code in ecodes.KEY.keys():
            if isinstance(code, int) and 0 < code < key_max:
                keys.add(code)
        caps[ecodes.EV_KEY] = sorted(keys)
        self.ui = UInput(caps, name=f"Sideclick: {device.name}", vendor=0x1, product=0x1)
        self.pending: dict[int, tuple[int, dict, str]] = {}
        self.deadlines: dict[int, float] = {}
        self.down: set[int] = set()
        self.passthrough_down: set[int] = set()
        cfg = load_config()
        self.dpi_scale = dpi_scale_factor(cfg)
        self.acc_x = 0.0
        self.acc_y = 0.0
        self._dirty_syn = False

    def _refresh_dpi_scale(self, config: dict | None = None) -> None:
        cfg = config if config is not None else load_config()
        new_scale = dpi_scale_factor(cfg)
        if abs(new_scale - self.dpi_scale) >= 1e-4:
            self.dpi_scale = new_scale
            self.acc_x = 0.0
            self.acc_y = 0.0

    def _scale_rel_delta(self, axis: str, value: int) -> int:
        if abs(self.dpi_scale - 1.0) < 1e-4:
            return value
        if axis == "x":
            self.acc_x += value * self.dpi_scale
            eps = 1e-9 if self.acc_x > 0 else (-1e-9 if self.acc_x < 0 else 0.0)
            out = int(math.trunc(self.acc_x + eps))
            self.acc_x -= out
            return out
        self.acc_y += value * self.dpi_scale
        eps = 1e-9 if self.acc_y > 0 else (-1e-9 if self.acc_y < 0 else 0.0)
        out = int(math.trunc(self.acc_y + eps))
        self.acc_y -= out
        return out

    def _cycle_dpi(self) -> None:
        cfg = load_config()
        dpi = normalize_dpi_config(cfg.get("dpi"))
        stages = dpi["stages"]
        dpi["active_stage"] = (dpi["active_stage"] + 1) % len(stages)
        cfg["dpi"] = dpi
        save_config(cfg)
        self._refresh_dpi_scale(cfg)
        new_dpi = stages[dpi["active_stage"]]
        write_daemon_state(
            "running",
            f"Remapping {self.device.name} · {new_dpi} DPI",
            self.device.name or "",
            self.device.path or "",
        )
        if shutil.which("notify-send"):
            try:
                subprocess.Popen(
                    [
                        "notify-send", "-a", "Sideclick", "-t", "1200",
                        "-h", "string:x-canonical-private-synchronous:sideclick-dpi",
                        "Sideclick DPI", f"Stage {dpi['active_stage'] + 1}: {new_dpi} DPI",
                    ],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
                )
            except OSError:
                pass

    def _emit_button(self, code: int) -> None:
        self.ui.write(ecodes.EV_KEY, code, 1)
        self.ui.syn()
        self.ui.write(ecodes.EV_KEY, code, 0)
        self.ui.syn()

    def _emit_action(self, action: dict, original_code: int) -> None:
        kind = action.get("type", "passthrough")
        if kind == "none":
            return
        if kind == "passthrough":
            self._emit_button(original_code)
        elif kind == "shortcut":
            try:
                steps, _ = parse_shortcut_sequence(action.get("shortcut", ""))
                multi = len(steps) > 1
                for i, (modifiers, main) in enumerate(steps):
                    if i > 0:
                        time.sleep(0.065)
                    for code in modifiers:
                        self.ui.write(ecodes.EV_KEY, code, 1)
                    self.ui.write(ecodes.EV_KEY, main, 1)
                    self.ui.syn()
                    if multi:
                        time.sleep(0.015)
                    self.ui.write(ecodes.EV_KEY, main, 0)
                    for code in reversed(modifiers):
                        self.ui.write(ecodes.EV_KEY, code, 0)
                    self.ui.syn()
            except ValueError as error:
                print(f"Sideclick shortcut error: {error}", file=sys.stderr, flush=True)
        elif kind == "dpi_cycle":
            self._cycle_dpi()
        elif kind == "command":
            command = (action.get("command") or "").strip()
            if command:
                try:
                    subprocess.Popen(command, shell=True, start_new_session=True)
                except OSError as error:
                    print(f"Sideclick command error: {error}", file=sys.stderr, flush=True)

    def _handle_press(self, code: int) -> None:
        button_name = BUTTON_CODE_TO_NAME[code]
        config = load_config()
        app_id = read_focus_app()
        single_action = resolve_action(config, button_name, "single", app_id)
        double_action = resolve_action(config, button_name, "double", app_id)
        triple_action = resolve_action(config, button_name, "triple", app_id)

        if (
            code not in self.pending
            and single_action.get("type", "passthrough") == "passthrough"
            and double_action.get("type", "none") in ("passthrough", "none")
            and triple_action.get("type", "none") in ("passthrough", "none")
        ):
            self.passthrough_down.add(code)
            self.ui.write(ecodes.EV_KEY, code, 1)
            self.ui.syn()
            return

        self.down.add(code)

    def _handle_release(self, code: int) -> None:
        if code in self.passthrough_down:
            self.passthrough_down.discard(code)
            self.ui.write(ecodes.EV_KEY, code, 0)
            self.ui.syn()
            return

        if code not in self.down:
            return
        self.down.discard(code)

        self._flush_pending_clicks()
        now = time.monotonic()
        button_name = BUTTON_CODE_TO_NAME[code]

        if code in self.pending:
            count, config, app_id = self.pending[code]
            new_count = count + 1
            if new_count == 2:
                triple_action = resolve_action(config, button_name, "triple", app_id)
                if triple_action.get("type", "none") != "none":
                    delay = max(0.15, min(0.8, float(config.get("double_click_ms", 300)) / 1000.0))
                    self.pending[code] = (2, config, app_id)
                    self.deadlines[code] = now + delay
                    return
                self.pending.pop(code)
                self.deadlines.pop(code, None)
                self._emit_action(resolve_action(config, button_name, "double", app_id), code)
                return

            self.pending.pop(code)
            self.deadlines.pop(code, None)
            self._emit_action(resolve_action(config, button_name, "triple", app_id), code)
            return

        config = load_config()
        app_id = read_focus_app()
        double_action = resolve_action(config, button_name, "double", app_id)
        triple_action = resolve_action(config, button_name, "triple", app_id)
        if double_action.get("type", "none") == "none" and triple_action.get("type", "none") == "none":
            self._emit_action(resolve_action(config, button_name, "single", app_id), code)
            return

        delay = max(0.15, min(0.8, float(config.get("double_click_ms", 300)) / 1000.0))
        self.pending[code] = (1, config, app_id)
        self.deadlines[code] = now + delay

    def _flush_pending_clicks(self) -> None:
        now = time.monotonic()
        for code in list(self.pending):
            if now >= self.deadlines.get(code, 0):
                count, config, app_id = self.pending.pop(code)
                self.deadlines.pop(code, None)
                button_name = BUTTON_CODE_TO_NAME[code]
                gesture = "single" if count == 1 else "double"
                self._emit_action(resolve_action(config, button_name, gesture, app_id), code)

    _flush_single_clicks = _flush_pending_clicks

    def run(self, initial_target: tuple[str, str]) -> str:
        self.device.grab()
        write_daemon_state(
            "running",
            f"Remapping {self.device.name}",
            self.device.name or "",
            self.device.path or "",
        )
        print(f"Sideclick is handling {self.device.name} ({self.device.path}).", flush=True)
        last_mtime = _config_mtime()

        try:
            while not _STOP_REQUESTED:
                now = time.monotonic()
                next_deadline = min(self.deadlines.values(), default=now + 0.5)
                timeout = max(0.0, min(0.5, next_deadline - now))
                ready, _, _ = select.select([self.device.fd], [], [], timeout)

                if ready:
                    ev_rel = getattr(ecodes, "EV_REL", 2)
                    rel_x = getattr(ecodes, "REL_X", 0)
                    rel_y = getattr(ecodes, "REL_Y", 1)
                    for event in self.device.read():
                        if event.type == ecodes.EV_KEY and event.code in BUTTON_CODE_TO_NAME:
                            if event.value == 1:
                                self._handle_press(event.code)
                            elif event.value == 0:
                                self._handle_release(event.code)
                            elif event.value == 2 and event.code in self.passthrough_down:
                                self.ui.write(ecodes.EV_KEY, event.code, 2)
                                self.ui.syn()
                            continue
                        if event.type == ev_rel and event.code in (rel_x, rel_y):
                            scaled = self._scale_rel_delta("x" if event.code == rel_x else "y", event.value)
                            if scaled != 0:
                                self.ui.write(event.type, event.code, scaled)
                                self._dirty_syn = True
                            continue
                        if event.type != ecodes.EV_SYN:
                            self.ui.write(event.type, event.code, event.value)
                            self._dirty_syn = True
                        elif event.code == ecodes.SYN_REPORT and self._dirty_syn:
                            self.ui.syn()
                            self._dirty_syn = False

                self._flush_pending_clicks()

                current_mtime = _config_mtime()
                if current_mtime != last_mtime:
                    last_mtime = current_mtime
                    updated = load_config()
                    self._refresh_dpi_scale(updated)
                    new_target = (
                        (updated.get("device_name") or "").strip(),
                        (updated.get("device_path") or "").strip(),
                    )
                    if new_target != initial_target:
                        print("Sideclick: device selection changed, reconnecting...", flush=True)
                        return "reconfigure"
            return "stopped"
        finally:
            for code in list(self.passthrough_down):
                try:
                    self.ui.write(ecodes.EV_KEY, code, 0)
                    self.ui.syn()
                except OSError:
                    pass
            try:
                self.device.ungrab()
            except OSError:
                pass
            try:
                self.ui.close()
            except OSError:
                pass
            try:
                self.device.close()
            except OSError:
                pass


def main() -> int:
    if ecodes is None or InputDevice is None or UInput is None or list_devices is None:
        msg = "python-evdev is not installed (run: sudo pacman -S python-evdev)"
        print(f"Sideclick: {msg}", file=sys.stderr, flush=True)
        write_daemon_state("error", msg)
        return 1

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    existing_pid = running_daemon_pid()
    if existing_pid is not None and existing_pid != os.getpid():
        print(f"Sideclick daemon is already running (PID {existing_pid}).", file=sys.stderr, flush=True)
        return 1

    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    PID_FILE.write_text(str(os.getpid()), encoding="utf-8")
    waiting_logged = False

    try:
        while not _STOP_REQUESTED:
            config = load_config()
            target = (
                (config.get("device_name") or "").strip(),
                (config.get("device_path") or "").strip(),
            )
            device = find_device(config)
            if device is None:
                if not waiting_logged:
                    msg = f"Waiting for mouse '{target[0]}'..." if target[0] else "Waiting for a compatible mouse..."
                    print(f"Sideclick: {msg}", flush=True)
                    write_daemon_state("waiting", msg, target[0], target[1])
                    waiting_logged = True
                for _ in range(6):
                    if _STOP_REQUESTED:
                        break
                    time.sleep(0.25)
                continue

            waiting_logged = False
            try:
                reason = Remapper(device).run(target)
                if reason == "stopped":
                    break
            except OSError as error:
                print(f"Sideclick: device disconnected or busy ({error}); waiting to reconnect...", file=sys.stderr, flush=True)
                write_daemon_state("waiting", f"Device disconnected ({error}); waiting...", target[0], target[1])
                try:
                    device.close()
                except OSError:
                    pass
                for _ in range(6):
                    if _STOP_REQUESTED:
                        break
                    time.sleep(0.25)
        write_daemon_state("stopped", "Remapping stopped")
        return 0
    except Exception as error:
        print(f"Sideclick: {error}", file=sys.stderr, flush=True)
        write_daemon_state("error", str(error))
        return 1
    finally:
        for path in (PID_FILE,):
            try:
                if path.exists() and path.read_text(encoding="utf-8").strip() == str(os.getpid()):
                    path.unlink()
            except OSError:
                pass
        if STATE_FILE.exists():
            state = None
            try:
                import json
                state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            except OSError:
                pass
            if isinstance(state, dict) and state.get("status") == "running":
                write_daemon_state("stopped", "Remapping stopped")


if __name__ == "__main__":
    sys.exit(main())
