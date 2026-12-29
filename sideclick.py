#!/usr/bin/env python3
"""GTK4 Virtual Mouse Studio and service controller for Sideclick."""
from __future__ import annotations

import copy
import math
from pathlib import Path

import cairo
import gi
gi.require_version("Gdk", "4.0")
gi.require_version("Gio", "2.0")
gi.require_version("Gtk", "4.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango

from sideclick_common import (
    ACTION_IDS,
    BUTTONS,
    CONFIG_FILE,
    DOUBLE_ACTION_IDS,
    DOUBLE_ACTION_LABELS,
    LOG_FILE,
    SINGLE_ACTION_LABELS,
    TRIPLE_ACTION_IDS,
    TRIPLE_ACTION_LABELS,
    action_summary,
    active_dpi_value,
    apply_gnome_accel_profile,
    apply_gnome_volume_step,
    default_profile,
    discover_devices,
    dpi_scale_factor,
    installed_apps,
    is_autostart_enabled,
    is_daemon_running,
    load_config,
    normalize_dpi_config,
    parse_shortcut,
    parse_shortcut_sequence,
    read_daemon_state,
    read_focus_app,
    read_gnome_volume_step,
    save_config,
    set_autostart,
    start_daemon,
    stop_daemon,
    system_diagnostics,
)

DAEMON_SCRIPT = Path(__file__).with_name("sideclickd.py")
MOUSE_IMAGE_PATH = Path(__file__).resolve().parent / "packaging" / "hush-pro-m.png"

QUICK_PRESETS = [
    ("Default", None),
    ("App Drawer", "2x Super"),
    ("Overview", "Super"),
    ("Close Tab", "Ctrl+W"),
    ("Reopen Tab", "Ctrl+Shift+T"),
    ("Cycle DPI", "__dpi_cycle__"),
    ("Vol +", "VolumeUp"),
    ("Vol -", "VolumeDown"),
    ("Mute", "Mute"),
    ("Play/Pause", "PlayPause"),
]

COMPACT_PRESETS = [
    ("App Drawer", "2x Super"),
    ("Overview", "Super"),
    ("Close Tab", "Ctrl+W"),
    ("Cycle DPI", "__dpi_cycle__"),
    ("Mute", "Mute"),
]

APP_CSS = b"""
.sideclick-window {
  background-color: #050507;
  color: #f6f6f8;
}
.sideclick-window headerbar.sideclick-header {
  background-color: #08090c;
  border-bottom: 1px solid #261d14;
  box-shadow: none;
  padding-top: 4px;
  padding-bottom: 4px;
}
.sideclick-brand {
  color: #ffffff;
  font-size: 14px;
  font-weight: 800;
  letter-spacing: 2.2px;
}
.sideclick-subbrand {
  color: #ffd000;
  font-size: 10px;
  font-weight: 800;
  letter-spacing: 1.6px;
}
.top-strip {
  background-color: #090a0e;
  border-bottom: 1px solid #221a12;
  padding: 10px 20px;
}
.strip-label {
  color: #ff9f1c;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.9px;
}
.studio-body {
  background-color: #050507;
  padding: 18px 22px 16px 22px;
}
.mouse-stage {
  background-image: radial-gradient(circle at 58% 45%, #19140d 0%, #0b0b0f 56%, #060608 100%);
  border: 1px solid #2b2217;
  border-radius: 22px;
  padding: 16px;
}
.sideclick-window button.slot-pill {
  background-color: #0c0d12;
  border: 1px solid #2a241c;
  border-radius: 14px;
  padding: 10px 14px;
}
.sideclick-window button.slot-pill:hover {
  background-color: #161412;
  border-color: #ff8c00;
}
.sideclick-window button.slot-pill.selected {
  background-image: linear-gradient(120deg, alpha(#ff6b00, 0.24), alpha(#ffd400, 0.18));
  border-width: 2px;
  border-style: solid;
  border-color: #ff9900;
}
.slot-pill-title {
  color: #ffffff;
  font-size: 13px;
  font-weight: 700;
}
.slot-pill-sub {
  color: #ffd400;
  font-size: 12px;
  font-weight: 700;
}
.inspector-pane {
  background-image: linear-gradient(155deg, #0b0c10 0%, #0f1014 100%);
  border: 1px solid #2b2319;
  border-radius: 22px;
  padding: 20px;
}
.inspector-eyebrow {
  color: #ff8c00;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 1.6px;
}
.inspector-title {
  color: #ffffff;
  font-size: 22px;
  font-weight: 800;
}
.inspector-sub {
  color: #a8aebc;
  font-size: 12px;
}
.gesture-card {
  background-color: #07080b;
  border: 1px solid #241e17;
  border-radius: 16px;
  padding: 12px 14px;
}
.gesture-card-active {
  border-color: #ff8c00;
}
.gesture-title {
  color: #ffd400;
  font-size: 12px;
  font-weight: 800;
  letter-spacing: 1px;
}
.setting-title {
  color: #ffffff;
  font-weight: 700;
}
.setting-description {
  color: #a6acb8;
  font-size: 12px;
}
.footer-warn {
  color: #ffd000;
  font-size: 12px;
  font-weight: 700;
}
.status-dot {
  border-radius: 999px;
  min-width: 9px;
  min-height: 9px;
}
.dot-active {
  background-color: #ffd400;
  box-shadow: 0 0 9px #ff8c00;
}
.dot-warn {
  background-color: #ff7b00;
}
.dot-off {
  background-color: #565b66;
}
.status-pill {
  background-color: #0d0e13;
  border: 1px solid #2d251b;
  border-radius: 999px;
  padding: 4px 12px;
}
.status-text {
  color: #f4ead5;
  font-size: 12px;
  font-weight: 600;
}
.health-chip {
  border-radius: 999px;
  padding: 3px 10px;
  font-size: 11px;
  font-weight: 700;
}
.chip-ok {
  background-color: alpha(#ff9900, 0.16);
  color: #ffd400;
  border: 1px solid alpha(#ff9900, 0.45);
}
.chip-warn {
  background-color: alpha(#ff5500, 0.18);
  color: #ff9f43;
  border: 1px solid alpha(#ff5500, 0.48);
}
.chip-muted {
  background-color: #141418;
  color: #ffd400;
  border: 1px solid #382c1d;
}
.sideclick-window entry,
.sideclick-window spinbutton,
.sideclick-window dropdown > button {
  color: #ffffff;
  background-color: #0b0c10;
  border: 1px solid #352b1f;
  border-radius: 10px;
  min-height: 36px;
}
.sideclick-window entry:focus,
.sideclick-window spinbutton:focus,
.sideclick-window dropdown > button:focus,
.sideclick-window button:focus-visible,
.sideclick-window switch:focus-visible {
  border-color: #ffd400;
  outline: 2px solid alpha(#ffd400, 0.50);
  outline-offset: 1px;
}
.sideclick-window entry.invalid {
  border-color: #ff3b30;
  box-shadow: 0 0 0 2px alpha(#ff3b30, 0.25);
}
.sideclick-window button:not(.titlebutton) {
  color: #f6f6f8;
  background-color: #14151b;
  border: 1px solid #332a1f;
  border-radius: 10px;
  font-weight: 600;
  padding: 5px 11px;
}
.sideclick-window button:not(.titlebutton):hover:not(:disabled) {
  background-color: #211a12;
  border-color: #ff8c00;
}
.sideclick-window button:disabled {
  opacity: 0.45;
}
.sideclick-window button.preset-chip {
  background-color: #111217;
  border: 1px solid #33291d;
  border-radius: 999px;
  padding: 3px 10px;
  font-size: 11px;
  font-weight: 700;
  color: #f0e6d2;
  min-height: 24px;
}
.sideclick-window button.preset-chip:hover {
  background-color: #261b0e;
  border-color: #ffd400;
  color: #ffd400;
}
.sideclick-window button.code-tab {
  background-color: #0c0d11;
  border: 1px solid #2e251a;
  border-radius: 999px;
  padding: 4px 10px;
  font-size: 11px;
}
.sideclick-window button.code-tab.active {
  background-color: alpha(#ff8c00, 0.20);
  border-color: #ffd400;
  color: #ffd400;
}
.sideclick-window button.record-active {
  background-color: #3a1805;
  border-color: #ff6b00;
  color: #ffd400;
}
.fn-record-panel {
  background-color: #0b0c10;
  border: 1px solid #3b2a14;
  border-radius: 12px;
  padding: 8px 10px;
}
.sideclick-window togglebutton.fn-mod-btn {
  background-color: #14151b;
  border: 1px solid #332a1f;
  border-radius: 999px;
  padding: 2px 9px;
  font-size: 11px;
  font-weight: 700;
  color: #cfd4df;
  min-height: 24px;
}
.sideclick-window togglebutton.fn-mod-btn:checked {
  background-color: alpha(#ff8c00, 0.25);
  border-color: #ffd400;
  color: #ffd400;
}
.sideclick-window button.fn-key-btn {
  background-color: #121319;
  border: 1px solid #2e251a;
  border-radius: 8px;
  padding: 3px 6px;
  font-size: 11px;
  font-weight: 700;
  color: #f3ead6;
  min-height: 26px;
}
.sideclick-window button.fn-key-btn:hover {
  background-color: #261b0e;
  border-color: #ffd400;
  color: #ffd400;
}
.sideclick-window button.danger-button:hover:not(:disabled) {
  background-color: #381515;
  border-color: #ff4d4d;
}
.sideclick-window headerbar.sideclick-header button.accent-button,
.sideclick-window button.accent-button {
  color: #080604;
  background-color: #ff8c00;
  background-image: linear-gradient(100deg, #ff5e00 0%, #ff9900 52%, #ffd400 100%);
  border: none;
  border-radius: 999px;
  padding: 7px 16px;
  font-weight: 800;
}
.sideclick-window headerbar.sideclick-header button.accent-button:hover:not(:disabled),
.sideclick-window button.accent-button:hover:not(:disabled) {
  background-image: linear-gradient(100deg, #ff7a24 0%, #ffb31a 52%, #ffe64d 100%);
}
.sideclick-window headerbar.sideclick-header button.stop-button,
.sideclick-window button.stop-button {
  color: #ffd400;
  background-color: alpha(#ff8c00, 0.16);
  border: 1px solid #ff9900;
  border-radius: 999px;
  padding: 7px 16px;
  font-weight: 800;
}
.sideclick-window button.stop-button:hover:not(:disabled) {
  background-color: alpha(#ff3b30, 0.18);
  border-color: #ff5545;
  color: #ffb4ad;
}
.sideclick-window switch {
  background-color: #181a21;
  border: 1px solid #382e22;
  border-radius: 999px;
}
.sideclick-window switch:checked {
  background-image: linear-gradient(100deg, #ff6b00, #ffd400);
  border-color: #ffd400;
}
.sideclick-window switch slider {
  background-color: #ffffff;
}
.sideclick-popover contents {
  background-color: #0b0c10;
  border: 1px solid #3b2d1d;
  border-radius: 14px;
  padding: 12px;
}
.sideclick-popover list {
  background-color: transparent;
}
.sideclick-popover row {
  border-radius: 8px;
  padding: 6px 8px;
}
.sideclick-popover row:hover {
  background-color: #1c1711;
}
.dpi-hero {
  background-image: linear-gradient(125deg, #161108 0%, #0d0e12 65%, #120d08 100%);
  border: 1px solid #4a3316;
  border-radius: 18px;
  padding: 18px 20px;
}
.dpi-readout {
  color: #ffd400;
  font-size: 38px;
  font-weight: 800;
}
.dpi-unit {
  color: #ff9900;
  font-size: 14px;
  font-weight: 800;
  letter-spacing: 1.5px;
}
.sideclick-window button.dpi-stage-btn {
  background-color: #0e0f14;
  border: 1px solid #2c2419;
  border-radius: 12px;
  padding: 8px 6px;
}
.sideclick-window button.dpi-stage-btn:hover {
  background-color: #1c160e;
  border-color: #ff8c00;
}
.sideclick-window button.dpi-stage-btn.active {
  background-image: linear-gradient(145deg, alpha(#ff6b00, 0.28), alpha(#ffd400, 0.22));
  border-width: 2px;
  border-style: solid;
  border-color: #ffd400;
}
.dpi-stage-num {
  color: #ff9f1c;
  font-size: 10px;
  font-weight: 800;
}
.dpi-stage-val {
  color: #ffffff;
  font-size: 14px;
  font-weight: 800;
}
.sideclick-window scale trough {
  background-color: #181a22;
  border-radius: 999px;
  min-height: 8px;
  margin: 6px 0;
}
.sideclick-window scale highlight {
  background-image: linear-gradient(90deg, #ff5e00, #ff9900, #ffd400);
  border-radius: 999px;
}
.sideclick-window scale slider {
  background-color: #ffd400;
  border: 2px solid #080604;
  border-radius: 999px;
  min-width: 18px;
  min-height: 18px;
  margin: -5px;
}
"""

MODIFIER_KEYVALS = {
    Gdk.KEY_Control_L, Gdk.KEY_Control_R,
    Gdk.KEY_Alt_L, Gdk.KEY_Alt_R, Gdk.KEY_ISO_Level3_Shift,
    Gdk.KEY_Shift_L, Gdk.KEY_Shift_R,
    Gdk.KEY_Super_L, Gdk.KEY_Super_R,
    Gdk.KEY_Meta_L, Gdk.KEY_Meta_R,
    Gdk.KEY_Hyper_L, Gdk.KEY_Hyper_R,
}

GDK_KEY_ALIASES = {
    "plus": "+",
    "minus": "-",
    "equal": "=",
    "bracketleft": "[",
    "bracketright": "]",
    "backslash": "\\",
    "semicolon": ";",
    "apostrophe": "'",
    "grave": "`",
    "comma": ",",
    "period": ".",
    "slash": "/",
    "Return": "Enter",
    "Escape": "Esc",
    "BackSpace": "Backspace",
    "Prior": "PageUp",
    "Next": "PageDown",
    "ISO_Left_Tab": "Tab",
    "exclam": "1",
    "at": "2",
    "numbersign": "3",
    "dollar": "4",
    "percent": "5",
    "asciicircum": "6",
    "ampersand": "7",
    "asterisk": "8",
    "parenleft": "9",
    "parenright": "0",
    "underscore": "-",
    "Delete": "Delete",
    "Insert": "Insert",
    "AudioRaiseVolume": "VolumeUp",
    "AudioLowerVolume": "VolumeDown",
    "AudioMute": "Mute",
    "AudioMicMute": "MicMute",
    "AudioPlay": "PlayPause",
    "AudioNext": "NextSong",
    "AudioPrev": "PreviousSong",
    "AudioStop": "StopCD",
    "MonBrightnessUp": "BrightnessUp",
    "MonBrightnessDown": "BrightnessDown",
    "Calculator": "Calc",
    "Explorer": "Explorer",
    "TouchpadToggle": "TouchpadToggle",
    "Display": "Display",
}

FN_MEDIA_KEYS = [
    ("Vol +", "VolumeUp"),
    ("Vol −", "VolumeDown"),
    ("Mute", "Mute"),
    ("Mic Mute", "MicMute"),
    ("Play/Pause", "PlayPause"),
    ("Prev", "PreviousSong"),
    ("Next", "NextSong"),
    ("Bright +", "BrightnessUp"),
    ("Bright −", "BrightnessDown"),
    ("Print", "Print"),
    ("Calc", "Calc"),
    ("Search", "Search"),
]


def format_recorded_shortcut(keyval: int, state: Gdk.ModifierType) -> str | None:
    if keyval in MODIFIER_KEYVALS:
        return None
    parts: list[str] = []
    if state & Gdk.ModifierType.CONTROL_MASK:
        parts.append("Ctrl")
    if state & Gdk.ModifierType.ALT_MASK:
        parts.append("Alt")
    if state & Gdk.ModifierType.SHIFT_MASK:
        parts.append("Shift")
    if state & (Gdk.ModifierType.SUPER_MASK | Gdk.ModifierType.META_MASK):
        parts.append("Super")

    raw_name = Gdk.keyval_name(keyval) or ""
    if not raw_name:
        return None
    key_name = GDK_KEY_ALIASES.get(raw_name, raw_name)
    if len(key_name) == 1 and key_name.isalpha():
        key_name = key_name.upper()
    candidate = "+".join([*parts, key_name])
    parse_shortcut(candidate)
    return candidate


def _rounded_rect(cr: cairo.Context, x: float, y: float, w: float, h: float, r: float) -> None:
    r = min(r, w / 2.0, h / 2.0)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


class VirtualMouseCanvas(Gtk.DrawingArea):
    """Interactive real-photo mouse visualizer with exact button contours and DPI hotspot."""

    BASE_W = 400.0
    BASE_H = 340.0
    IMG_X = 68.0
    IMG_Y = 2.0
    IMG_SIZE = 312.0

    # Exact silver button contours in 1100x1100 hush-pro-m.png coordinates.
    FORWARD_IMG_POLY = [
        (344.0, 355.0), (352.0, 360.0), (353.0, 405.0), (354.5, 450.0),
        (357.0, 502.0), (338.0, 502.0), (336.0, 455.0), (335.0, 405.0),
        (337.0, 370.0),
    ]
    BACK_IMG_POLY = [
        (338.5, 510.0), (358.5, 510.0), (362.5, 555.0), (367.5, 602.0),
        (373.5, 653.0), (365.0, 658.0), (354.0, 648.0), (346.5, 620.0),
        (342.0, 580.0), (339.5, 542.0),
    ]

    def __init__(self, on_select_slot):
        super().__init__()
        self._on_select_slot = on_select_slot
        self.selected_slot = "back"
        self.hovered_slot: str | None = None
        self.service_active = False
        self.forward_remapped = False
        self.back_remapped = False
        self.active_dpi = 1200
        self.device_label = "Amkette Hush Pro Epic M"
        self._mouse_surface: cairo.ImageSurface | None = None
        if MOUSE_IMAGE_PATH.is_file():
            try:
                self._mouse_surface = cairo.ImageSurface.create_from_png(str(MOUSE_IMAGE_PATH))
            except cairo.Error:
                self._mouse_surface = None

        self.set_content_width(380)
        self.set_content_height(335)
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.set_draw_func(self._draw)

        click = Gtk.GestureClick()
        click.connect("pressed", self._on_pressed)
        self.add_controller(click)

        motion = Gtk.EventControllerMotion()
        motion.connect("motion", self._on_motion)
        motion.connect("leave", self._on_leave)
        self.add_controller(motion)

    def set_state(self, selected_slot: str, service_active: bool,
                  forward_remapped: bool, back_remapped: bool,
                  active_dpi: int, device_label: str) -> None:
        next_state = (selected_slot, service_active, forward_remapped, back_remapped, active_dpi, device_label)
        cur_state = (
            self.selected_slot, self.service_active,
            self.forward_remapped, self.back_remapped, self.active_dpi, self.device_label,
        )
        if next_state == cur_state:
            return
        self.selected_slot = selected_slot
        self.service_active = service_active
        self.forward_remapped = forward_remapped
        self.back_remapped = back_remapped
        self.active_dpi = active_dpi
        self.device_label = device_label
        self.queue_draw()

    def _img_pt(self, ix: float, iy: float) -> tuple[float, float]:
        s = self.IMG_SIZE / 1100.0
        return self.IMG_X + ix * s, self.IMG_Y + iy * s

    def _transform(self, width: float, height: float) -> tuple[float, float, float]:
        scale = min(width / self.BASE_W, height / self.BASE_H)
        ox = (width - self.BASE_W * scale) / 2.0
        oy = (height - self.BASE_H * scale) / 2.0
        return scale, ox, oy

    def _hit_slot(self, wx: float, wy: float) -> str | None:
        w = max(1, self.get_width())
        h = max(1, self.get_height())
        scale, ox, oy = self._transform(w, h)
        x = (wx - ox) / scale
        y = (wy - oy) / scale

        # Forward thumb button + left badge
        if (156 <= x <= 180 and 98 <= y <= 145) or (6 <= x <= 106 and 106 <= y <= 144):
            return "forward"
        # Back thumb button + left badge
        if (156 <= x <= 184 and 146 <= y <= 194) or (6 <= x <= 106 and 152 <= y <= 190):
            return "back"
        # Scroll wheel / DPI sensor + right badge
        if (224 <= x <= 258 and 44 <= y <= 104) or (290 <= x <= 394 and 52 <= y <= 94):
            return "dpi"
        return None

    def _on_motion(self, _ctrl, x: float, y: float) -> None:
        slot = self._hit_slot(x, y)
        if slot != self.hovered_slot:
            self.hovered_slot = slot
            self.set_cursor_from_name("pointer" if slot else None)
            self.queue_draw()

    def _on_leave(self, _ctrl) -> None:
        if self.hovered_slot is not None:
            self.hovered_slot = None
            self.set_cursor_from_name(None)
            self.queue_draw()

    def _on_pressed(self, _gesture, _n_press: int, x: float, y: float) -> None:
        slot = self._hit_slot(x, y)
        if slot:
            self.selected_slot = slot
            self.queue_draw()
            self._on_select_slot(slot)

    def _trace_poly(self, cr: cairo.Context, pts: list[tuple[float, float]]) -> None:
        cr.new_path()
        for i, (px, py) in enumerate(pts):
            if i == 0:
                cr.move_to(px, py)
            else:
                cr.line_to(px, py)
        cr.close_path()

    def _draw(self, _area, cr: cairo.Context, width: int, height: int) -> None:
        scale, ox, oy = self._transform(float(width), float(height))
        cr.save()
        cr.translate(ox, oy)
        cr.scale(scale, scale)

        cx = 224.0
        cy = 158.0

        # Warm electric orange / yellow studio spotlight underglow
        aura = cairo.RadialGradient(cx, cy + 8, 16, cx, cy + 8, 152)
        if self.service_active:
            aura.add_color_stop_rgba(0.0, 1.0, 0.52, 0.0, 0.34)
            aura.add_color_stop_rgba(0.50, 1.0, 0.83, 0.0, 0.14)
        else:
            aura.add_color_stop_rgba(0.0, 1.0, 0.45, 0.0, 0.14)
            aura.add_color_stop_rgba(0.55, 0.90, 0.65, 0.0, 0.05)
        aura.add_color_stop_rgba(1.0, 0.02, 0.02, 0.03, 0.0)
        cr.set_source(aura)
        cr.arc(cx, cy + 8, 152, 0, 2 * math.pi)
        cr.fill()

        # Grounded contact shadow beneath the mouse
        cr.save()
        cr.translate(cx, 298)
        cr.scale(1.0, 0.22)
        shadow = cairo.RadialGradient(0, 0, 10, 0, 0, 92)
        shadow.add_color_stop_rgba(0.0, 0.0, 0.0, 0.0, 0.88)
        shadow.add_color_stop_rgba(1.0, 0.0, 0.0, 0.0, 0.0)
        cr.set_source(shadow)
        cr.arc(0, 0, 92, 0, 2 * math.pi)
        cr.fill()
        cr.restore()

        if self._mouse_surface is not None:
            img_scale = self.IMG_SIZE / float(self._mouse_surface.get_width())
            cr.save()
            cr.translate(self.IMG_X, self.IMG_Y)
            cr.scale(img_scale, img_scale)
            cr.set_source_surface(self._mouse_surface, 0, 0)
            cr.get_source().set_filter(cairo.FILTER_BEST)
            cr.paint()
            cr.restore()

            fwd_pts = [self._img_pt(ix, iy) for ix, iy in self.FORWARD_IMG_POLY]
            back_pts = [self._img_pt(ix, iy) for ix, iy in self.BACK_IMG_POLY]
            wx1, wy1 = self._img_pt(572.0, 165.0)
            wx2, wy2 = self._img_pt(641.0, 340.0)
            wheel_rect = (wx1, wy1, wx2 - wx1, wy2 - wy1)
        else:
            self._draw_fallback_mouse(cr, cx)
            fwd_pts = [(164, 114), (173, 114), (173, 148), (164, 148)]
            back_pts = [(164, 154), (173, 154), (173, 190), (164, 190)]
            wheel_rect = (214.0, 48.0, 20.0, 48.0)

        # Interactive Thumb Button Contour Highlights + Callouts
        self._draw_contour_button(
            cr,
            slot="forward",
            pts=fwd_pts,
            badge_x=8.0, badge_y=108.0,
            num="1", title="FORWARD",
            remapped=self.forward_remapped,
        )
        self._draw_contour_button(
            cr,
            slot="back",
            pts=back_pts,
            badge_x=8.0, badge_y=154.0,
            num="2", title="BACK",
            remapped=self.back_remapped,
        )
        self._draw_dpi_callout(cr, wheel_rect)

        # Mouse name caption at bottom of stage
        cr.save()
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(10.5)
        label = self.device_label if len(self.device_label) <= 32 else self.device_label[:29] + "..."
        ext = cr.text_extents(label)
        cr.set_source_rgba(1.0, 0.83, 0.25, 0.90) if self.service_active else cr.set_source_rgba(0.68, 0.70, 0.76, 0.85)
        cr.move_to(cx - ext.width / 2.0, 329)
        cr.show_text(label)
        cr.restore()

        cr.restore()

    def _draw_fallback_mouse(self, cr: cairo.Context, cx: float) -> None:
        cr.new_path()
        cr.move_to(cx, 30)
        cr.curve_to(272, 30, 294, 56, 298, 116)
        cr.curve_to(303, 188, 302, 250, 278, 290)
        cr.curve_to(260, 312, 188, 312, 168, 288)
        cr.curve_to(148, 256, 148, 194, 152, 128)
        cr.curve_to(156, 62, 176, 30, cx, 30)
        cr.close_path()
        grad = cairo.LinearGradient(150, 30, 295, 310)
        grad.add_color_stop_rgb(0.0, 0.14, 0.14, 0.17)
        grad.add_color_stop_rgb(1.0, 0.05, 0.05, 0.07)
        cr.set_source(grad)
        cr.fill_preserve()
        cr.set_source_rgba(1.0, 0.55, 0.0, 0.55)
        cr.set_line_width(1.5)
        cr.stroke()

    def _draw_dpi_callout(self, cr: cairo.Context, wheel_rect: tuple[float, float, float, float]) -> None:
        wx, wy, ww, wh = wheel_rect
        selected = self.selected_slot == "dpi"
        hovered = self.hovered_slot == "dpi"
        dpi_norm = max(0.0, min(1.0, (self.active_dpi - 400.0) / 2800.0))

        # Scroll wheel / DPI LED ring (tracks entire physical wheel bay)
        if selected or hovered or self.service_active:
            cr.save()
            if selected or hovered:
                _rounded_rect(cr, wx - 4.0, wy - 4.0, ww + 8.0, wh + 8.0, 11.0)
                cr.set_source_rgba(1.0, 0.56, 0.0, 0.24 if selected else 0.14)
                cr.fill()
            _rounded_rect(cr, wx - 1.5, wy - 1.5, ww + 3.0, wh + 3.0, 9.5)
            if selected:
                wgrad = cairo.LinearGradient(wx, wy, wx, wy + wh)
                wgrad.add_color_stop_rgba(0.0, 1.0, 0.88, 0.0, 0.24 + 0.14 * dpi_norm)
                wgrad.add_color_stop_rgba(1.0, 1.0, 0.42, 0.0, 0.24 + 0.14 * dpi_norm)
                cr.set_source(wgrad)
                cr.fill_preserve()
                cr.set_source_rgb(1.0, 0.86, 0.0)
                cr.set_line_width(1.7)
            elif hovered:
                cr.set_source_rgba(1.0, 0.62, 0.0, 0.20)
                cr.fill_preserve()
                cr.set_source_rgb(1.0, 0.74, 0.10)
                cr.set_line_width(1.4)
            else:
                cr.set_source_rgba(1.0, 0.55 + 0.30 * dpi_norm, 0.0, 0.42 + 0.30 * dpi_norm)
                cr.set_line_width(1.3)
            cr.stroke()
            cr.restore()

        # Straight leader line aligned with the wheel vertical center
        bx = 294.0
        bw = 98.0
        bh = 34.0
        mid_wy = wy + wh * 0.50
        by = mid_wy - bh / 2.0
        mid_by = by + bh / 2.0

        cr.save()
        if selected:
            cr.set_source_rgba(1.0, 0.84, 0.0, 0.98)
        elif hovered:
            cr.set_source_rgba(1.0, 0.62, 0.0, 0.88)
        else:
            cr.set_source_rgba(0.75, 0.55, 0.25, 0.70)
        cr.set_line_width(1.6 if selected else 1.1)
        cr.move_to(wx + ww + 2, mid_wy)
        cr.line_to(bx, mid_by)
        cr.stroke()
        cr.arc(wx + ww + 2, mid_wy, 2.5 if selected else 2.0, 0, 2 * math.pi)
        cr.fill()
        cr.restore()

        # DPI Badge on right
        _rounded_rect(cr, bx, by, bw, bh, 10)
        if selected:
            bgrad = cairo.LinearGradient(bx, by, bx + bw, by + bh)
            bgrad.add_color_stop_rgba(0.0, 1.0, 0.42, 0.0, 0.28)
            bgrad.add_color_stop_rgba(1.0, 1.0, 0.84, 0.0, 0.20)
            cr.set_source(bgrad)
            cr.fill_preserve()
            cr.set_source_rgb(1.0, 0.76, 0.0)
            cr.set_line_width(1.7)
            cr.stroke()
        elif hovered:
            cr.set_source_rgba(0.16, 0.11, 0.06, 0.92)
            cr.fill_preserve()
            cr.set_source_rgb(1.0, 0.60, 0.0)
            cr.set_line_width(1.3)
            cr.stroke()
        else:
            cr.set_source_rgba(0.05, 0.05, 0.07, 0.92)
            cr.fill_preserve()
            cr.set_source_rgba(0.45, 0.34, 0.16, 0.9)
            cr.set_line_width(1.1)
            cr.stroke()

        cr.save()
        cr.arc(bx + 15, by + 17, 8.5, 0, 2 * math.pi)
        if selected:
            cr.set_source_rgb(1.0, 0.82, 0.0)
        else:
            cr.set_source_rgb(0.85, 0.45, 0.0)
        cr.fill()
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(9.5)
        cr.set_source_rgb(0.04, 0.03, 0.02) if selected else cr.set_source_rgb(1.0, 0.96, 0.88)
        ext_n = cr.text_extents("3")
        cr.move_to(bx + 15 - ext_n.width / 2.0, by + 17 + ext_n.height / 2.0)
        cr.show_text("3")

        cr.set_font_size(10.0)
        cr.set_source_rgb(1.0, 0.95, 0.80) if selected else cr.set_source_rgb(0.95, 0.82, 0.35)
        cr.move_to(bx + 28, by + 21)
        cr.show_text(f"{self.active_dpi} DPI")
        cr.restore()

    def _draw_contour_button(
        self, cr: cairo.Context, slot: str,
        pts: list[tuple[float, float]],
        badge_x: float, badge_y: float,
        num: str, title: str, remapped: bool,
    ) -> None:
        selected = self.selected_slot == slot
        hovered = self.hovered_slot == slot

        # Outer halo matching exact button contour
        cr.save()
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        if selected or hovered:
            self._trace_poly(cr, pts)
            cr.set_source_rgba(1.0, 0.52, 0.0, 0.34 if selected else 0.22)
            cr.set_line_width(7.0)
            cr.stroke()

        self._trace_poly(cr, pts)
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        min_y, max_y = min(ys), max(ys)
        mid_by = (min_y + max_y) / 2.0
        left_edge_x = sum(sorted(xs)[:3]) / 3.0

        if selected:
            grad = cairo.LinearGradient(min(xs), min_y, max(xs), max_y)
            grad.add_color_stop_rgba(0.0, 1.0, 0.85, 0.0, 0.82)
            grad.add_color_stop_rgba(1.0, 1.0, 0.38, 0.0, 0.82)
            cr.set_source(grad)
            cr.fill_preserve()
            cr.set_source_rgb(1.0, 0.95, 0.72)
            cr.set_line_width(1.6)
            cr.stroke()
        elif hovered:
            cr.set_source_rgba(1.0, 0.62, 0.0, 0.55)
            cr.fill_preserve()
            cr.set_source_rgb(1.0, 0.85, 0.15)
            cr.set_line_width(1.4)
            cr.stroke()
        elif remapped:
            cr.set_source_rgba(1.0, 0.68, 0.0, 0.28)
            cr.fill_preserve()
            cr.set_source_rgba(1.0, 0.80, 0.0, 0.92)
            cr.set_line_width(1.4)
            cr.stroke()
        else:
            cr.set_source_rgba(1.0, 0.65, 0.0, 0.10)
            cr.fill_preserve()
            cr.set_source_rgba(1.0, 0.72, 0.25, 0.58)
            cr.set_line_width(1.1)
            cr.stroke()
        cr.restore()

        # Leader line from callout pill to left contour edge
        mid_badge_y = badge_y + 17.0
        cr.save()
        if selected:
            cr.set_source_rgba(1.0, 0.84, 0.0, 0.98)
        elif hovered:
            cr.set_source_rgba(1.0, 0.60, 0.0, 0.85)
        else:
            cr.set_source_rgba(0.75, 0.55, 0.25, 0.65)
        cr.set_line_width(1.6 if selected else 1.1)
        cr.move_to(badge_x + 96, mid_badge_y)
        cr.line_to(badge_x + 118, mid_badge_y)
        cr.line_to(badge_x + 132, mid_by)
        cr.line_to(left_edge_x - 1.5, mid_by)
        cr.stroke()

        cr.arc(left_edge_x - 1.5, mid_by, 2.5 if selected else 2.0, 0, 2 * math.pi)
        cr.fill()
        cr.restore()

        # Callout badge on left
        _rounded_rect(cr, badge_x, badge_y, 96, 34, 10)
        if selected:
            bgrad = cairo.LinearGradient(badge_x, badge_y, badge_x + 96, badge_y + 34)
            bgrad.add_color_stop_rgba(0.0, 1.0, 0.42, 0.0, 0.26)
            bgrad.add_color_stop_rgba(1.0, 1.0, 0.84, 0.0, 0.18)
            cr.set_source(bgrad)
            cr.fill_preserve()
            cr.set_source_rgb(1.0, 0.74, 0.0)
            cr.set_line_width(1.7)
            cr.stroke()
        elif hovered:
            cr.set_source_rgba(0.16, 0.11, 0.06, 0.92)
            cr.fill_preserve()
            cr.set_source_rgb(1.0, 0.60, 0.0)
            cr.set_line_width(1.3)
            cr.stroke()
        else:
            cr.set_source_rgba(0.05, 0.05, 0.07, 0.92)
            cr.fill_preserve()
            cr.set_source_rgba(0.32, 0.25, 0.16, 0.9)
            cr.set_line_width(1.1)
            cr.stroke()

        # Number circle inside callout
        cr.save()
        cr.arc(badge_x + 16, badge_y + 17, 9, 0, 2 * math.pi)
        if selected:
            cgrad = cairo.LinearGradient(badge_x + 7, badge_y + 8, badge_x + 25, badge_y + 26)
            cgrad.add_color_stop_rgb(0.0, 1.0, 0.84, 0.0)
            cgrad.add_color_stop_rgb(1.0, 1.0, 0.45, 0.0)
            cr.set_source(cgrad)
        elif remapped:
            cr.set_source_rgb(0.85, 0.45, 0.0)
        else:
            cr.set_source_rgb(0.16, 0.15, 0.14)
        cr.fill()
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(10.0)
        cr.set_source_rgb(0.04, 0.03, 0.02) if selected else cr.set_source_rgb(0.96, 0.93, 0.86)
        ext_n = cr.text_extents(num)
        cr.move_to(badge_x + 16 - ext_n.width / 2.0, badge_y + 17 + ext_n.height / 2.0)
        cr.show_text(num)

        cr.set_font_size(10.2)
        cr.set_source_rgb(1.0, 0.95, 0.80) if selected else cr.set_source_rgb(0.80, 0.78, 0.74)
        cr.move_to(badge_x + 31, badge_y + 21)
        cr.show_text(title)
        cr.restore()


class SideclickWindow(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application):
        super().__init__(application=app, title="Sideclick")
        self.add_css_class("sideclick-window")
        self.set_default_size(960, 680)

        self.config = load_config()
        self.devices: list[dict] = []
        self.device_error: str | None = None
        self.installed_app_map: dict[str, str] = {}
        self.profile_ids: list[str] = ["*"]
        self.selected_slot = "back"
        self.advanced_code = "BTN_SIDE"
        self._updating = False
        self._recording_target: str | None = None
        self._tick_count = 0
        self._diag_cache = system_diagnostics()
        self._autostart_cache = is_autostart_enabled()
        self._last_cfg_mtime = self._config_mtime()

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.set_child(outer)

        # Header Bar: Brand + Live Status Pill + Start/Stop + Settings Gear
        header = Gtk.HeaderBar()
        header.add_css_class("sideclick-header")

        brand_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        brand_box.set_margin_start(8)
        brand_lbl = Gtk.Label(label="SIDECLICK", xalign=0)
        brand_lbl.add_css_class("sideclick-brand")
        sub_lbl = Gtk.Label(label="MOUSE STUDIO", xalign=0)
        sub_lbl.add_css_class("sideclick-subbrand")
        brand_box.append(brand_lbl)
        brand_box.append(sub_lbl)
        header.pack_start(brand_box)

        status_pill = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        status_pill.add_css_class("status-pill")
        self.status_dot = Gtk.Box()
        self.status_dot.add_css_class("status-dot")
        self.status_dot.add_css_class("dot-off")
        self.status_dot.set_valign(Gtk.Align.CENTER)
        self.status_label = Gtk.Label(label="Stopped")
        self.status_label.add_css_class("status-text")
        status_pill.append(self.status_dot)
        status_pill.append(self.status_label)
        header.set_title_widget(status_pill)

        self.settings_btn = Gtk.MenuButton(icon_name="emblem-system-symbolic")
        self.settings_btn.set_tooltip_text("Settings, autostart, diagnostics & logs")
        self.settings_btn.set_popover(self._build_settings_popover())
        header.pack_end(self.settings_btn)

        self.service_button = Gtk.Button(label="Enable Remapping")
        self.service_button.add_css_class("accent-button")
        self.service_button.connect("clicked", self._toggle_service)
        header.pack_end(self.service_button)
        self.set_titlebar(header)

        # Capture keyboard shortcuts during Record mode
        key_controller = Gtk.EventControllerKey()
        key_controller.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        key_controller.connect("key-pressed", self._on_window_key_pressed)
        self.add_controller(key_controller)

        # Slim Top Control Strip: Device + Profile
        top_strip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=18)
        top_strip.add_css_class("top-strip")

        dev_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, hexpand=True)
        dev_lbl = Gtk.Label(label="MOUSE")
        dev_lbl.add_css_class("strip-label")
        self.device_dropdown = self._make_dropdown(["Auto-detect mouse"])
        self.device_dropdown.set_hexpand(True)
        self.device_dropdown.connect("notify::selected", self._device_changed)
        refresh_btn = Gtk.Button(icon_name="view-refresh-symbolic")
        refresh_btn.set_tooltip_text("Rescan connected mice")
        refresh_btn.connect("clicked", lambda *_: self._refresh_devices())
        dev_box.append(dev_lbl)
        dev_box.append(self.device_dropdown)
        dev_box.append(refresh_btn)

        prof_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, hexpand=True)
        prof_lbl = Gtk.Label(label="PROFILE")
        prof_lbl.add_css_class("strip-label")
        self.profile_dropdown = self._make_dropdown(["All Applications"])
        self.profile_dropdown.set_hexpand(True)
        self.profile_dropdown.connect("notify::selected", self._profile_changed)
        self.add_app_button = Gtk.MenuButton(icon_name="list-add-symbolic")
        self.add_app_button.set_tooltip_text("Add app-specific profile")
        self.add_app_button.set_popover(self._build_app_picker_popover())
        self.remove_profile_button = Gtk.Button(icon_name="user-trash-symbolic")
        self.remove_profile_button.add_css_class("danger-button")
        self.remove_profile_button.set_tooltip_text("Remove app profile")
        self.remove_profile_button.connect("clicked", self._remove_profile)
        prof_box.append(prof_lbl)
        prof_box.append(self.profile_dropdown)
        prof_box.append(self.add_app_button)
        prof_box.append(self.remove_profile_button)

        top_strip.append(dev_box)
        top_strip.append(prof_box)
        outer.append(top_strip)

        # Main 2-Pane Studio Body
        studio = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=18, vexpand=True)
        studio.add_css_class("studio-body")
        outer.append(studio)

        # Left Pane: Interactive Virtual Mouse + 3 Summary Selector Pills
        left_pane = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        left_pane.add_css_class("mouse-stage")
        left_pane.set_size_request(406, -1)

        self.mouse_canvas = VirtualMouseCanvas(self._select_slot)
        left_pane.append(self.mouse_canvas)

        pills_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, homogeneous=True)
        self.slot_buttons: dict[str, Gtk.Button] = {}
        self.slot_sublabels: dict[str, Gtk.Label] = {}
        for slot, title in (("forward", "1 · Forward"), ("back", "2 · Back"), ("dpi", "3 · DPI")):
            btn = Gtk.Button()
            btn.add_css_class("slot-pill")
            btn.connect("clicked", lambda _b, s=slot: self._select_slot(s))
            vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            t_lbl = Gtk.Label(label=title, xalign=0)
            t_lbl.add_css_class("slot-pill-title")
            s_lbl = Gtk.Label(label="Default" if slot != "dpi" else "1200 DPI", xalign=0)
            s_lbl.add_css_class("slot-pill-sub")
            s_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            vbox.append(t_lbl)
            vbox.append(s_lbl)
            btn.set_child(vbox)
            pills_row.append(btn)
            self.slot_buttons[slot] = btn
            self.slot_sublabels[slot] = s_lbl
        left_pane.append(pills_row)
        studio.append(left_pane)

        # Right Pane: Stacked Button Studio / DPI & Precision Studio
        right_pane = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, hexpand=True)
        right_pane.add_css_class("inspector-pane")
        studio.append(right_pane)

        self.right_stack = Gtk.Stack()
        self.right_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.right_stack.set_transition_duration(150)
        self.right_stack.set_vexpand(True)
        right_pane.append(self.right_stack)

        button_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, vexpand=True)
        self.right_stack.add_named(button_page, "button")

        header_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        eyebrow_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.inspector_eyebrow = Gtk.Label(label="SELECTED THUMB BUTTON", xalign=0, hexpand=True)
        self.inspector_eyebrow.add_css_class("inspector-eyebrow")
        self.code_badge = Gtk.Label(label="BTN_SIDE")
        self.code_badge.add_css_class("health-chip")
        self.code_badge.add_css_class("chip-muted")
        eyebrow_row.append(self.inspector_eyebrow)
        eyebrow_row.append(self.code_badge)

        self.inspector_title = Gtk.Label(label="Back Button", xalign=0)
        self.inspector_title.add_css_class("inspector-title")
        self.inspector_sub = Gtk.Label(label="Configure single, double, and triple-click actions.", xalign=0, wrap=True)
        self.inspector_sub.add_css_class("inspector-sub")
        header_box.append(eyebrow_row)
        header_box.append(self.inspector_title)
        header_box.append(self.inspector_sub)
        button_page.append(header_box)

        # Optional 4-code switcher shown only when "Sync Back/Forward" is disabled in Settings
        self.advanced_code_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.advanced_code_buttons: dict[str, Gtk.Button] = {}
        for code in BUTTONS:
            btn = Gtk.Button(label=code)
            btn.add_css_class("code-tab")
            btn.connect("clicked", lambda _b, c=code: self._select_advanced_code(c))
            self.advanced_code_bar.append(btn)
            self.advanced_code_buttons[code] = btn
        button_page.append(self.advanced_code_bar)

        # Gesture Editors (Single, Double & Triple Click) inside scrollable area
        gestures_scroller = Gtk.ScrolledWindow(vexpand=True)
        gestures_scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        gestures_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        gestures_scroller.set_child(gestures_box)
        button_page.append(gestures_scroller)

        self.gesture_ui: dict[str, dict] = {}
        gesture_specs = (
            ("single", "SINGLE CLICK", SINGLE_ACTION_LABELS),
            ("double", "DOUBLE CLICK", DOUBLE_ACTION_LABELS),
            ("triple", "TRIPLE CLICK", TRIPLE_ACTION_LABELS),
        )
        for gesture, g_title, labels in gesture_specs:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            card.add_css_class("gesture-card")

            top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            lbl = Gtk.Label(label=g_title, xalign=0)
            lbl.add_css_class("gesture-title")
            lbl.set_size_request(110, -1)

            kind_dd = Gtk.DropDown.new_from_strings(labels)
            kind_dd.set_hexpand(True)
            kind_dd.connect("notify::selected", self._action_kind_changed, gesture)
            top_row.append(lbl)
            top_row.append(kind_dd)
            card.append(top_row)

            input_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            entry_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            entry = Gtk.Entry(hexpand=True)
            entry.connect("changed", self._action_text_changed, gesture)
            rec_btn = Gtk.ToggleButton(label="Record keys")
            rec_btn.set_tooltip_text("Press any key (including F1–F24 / Fn) or pick a function key below")
            rec_btn.connect("toggled", self._record_toggled, gesture)
            fn_btn = Gtk.MenuButton(label="Fn")
            fn_btn.set_tooltip_text("Pick F1–F24 or laptop Fn / media keys with optional modifiers")
            fn_btn.set_popover(self._build_fn_popover(gesture))
            entry_row.append(entry)
            entry_row.append(rec_btn)
            entry_row.append(fn_btn)
            input_box.append(entry_row)

            fn_record_panel, fn_mod_toggles = self._build_inline_fn_panel(gesture)
            fn_record_panel.set_visible(False)
            input_box.append(fn_record_panel)

            # Quick presets row (2 rows on Single Click, compact 1 row on Double/Triple Click)
            preset_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            if gesture == "single":
                p_hdr = Gtk.Label(label="QUICK ASSIGN", xalign=0)
                p_hdr.add_css_class("strip-label")
                preset_box.append(p_hdr)
            preset_flow = Gtk.FlowBox()
            preset_flow.set_selection_mode(Gtk.SelectionMode.NONE)
            preset_flow.set_homogeneous(False)
            preset_flow.set_row_spacing(5)
            preset_flow.set_column_spacing(6)
            preset_flow.set_min_children_per_line(5)
            preset_flow.set_max_children_per_line(5)
            items = QUICK_PRESETS if gesture == "single" else COMPACT_PRESETS
            for p_label, p_keys in items:
                chip = Gtk.Button(label=p_label)
                chip.add_css_class("preset-chip")
                tip = (
                    "Restore default Back / Forward" if p_keys is None
                    else "Cycle through DPI stages" if p_keys == "__dpi_cycle__"
                    else p_keys
                )
                chip.set_tooltip_text(tip)
                chip.connect("clicked", lambda _b, g=gesture, k=p_keys: self._apply_preset(g, k))
                preset_flow.insert(chip, -1)
            preset_box.append(preset_flow)

            hint = Gtk.Label(label="", xalign=0, wrap=True)
            hint.add_css_class("setting-description")
            hint.set_visible(False)

            card.append(input_box)
            card.append(preset_box)
            card.append(hint)
            gestures_box.append(card)
            self.gesture_ui[gesture] = {
                "card": card,
                "kind": kind_dd,
                "input_box": input_box,
                "entry": entry,
                "rec_btn": rec_btn,
                "fn_btn": fn_btn,
                "fn_panel": fn_record_panel,
                "fn_mods": fn_mod_toggles,
                "presets": preset_box,
                "hint": hint,
            }

        self.right_stack.add_named(self._build_dpi_page(), "dpi")

        # Subtle bottom status footer inside right pane
        self.footer_hint = Gtk.Label(label="", xalign=0, wrap=True)
        self.footer_hint.add_css_class("setting-description")
        right_pane.append(self.footer_hint)

        self._refresh_apps_index()
        self._rebuild_profile_dropdown(select_id="*")
        self._refresh_devices()
        self._sync_slot_selection_ui()
        self._refresh_health_and_service()
        GLib.timeout_add(750, self._tick)

    def _config_mtime(self) -> float:
        try:
            return CONFIG_FILE.stat().st_mtime
        except OSError:
            return 0.0

    def _build_dpi_page(self) -> Gtk.Box:
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, vexpand=True)

        header_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        eyebrow_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        eb = Gtk.Label(label="OPTICAL SENSOR · POINTER SPEED", xalign=0, hexpand=True)
        eb.add_css_class("inspector-eyebrow")
        self.dpi_speed_badge = Gtk.Label(label="1.00× SPEED")
        self.dpi_speed_badge.add_css_class("health-chip")
        self.dpi_speed_badge.add_css_class("chip-ok")
        eyebrow_row.append(eb)
        eyebrow_row.append(self.dpi_speed_badge)
        ttl = Gtk.Label(label="DPI & Precision Studio", xalign=0)
        ttl.add_css_class("inspector-title")
        sub = Gtk.Label(
            label="Pick an active DPI stage, tune sensitivity smoothly, or bind Cycle DPI to a side button.",
            xalign=0,
            wrap=True,
        )
        sub.add_css_class("inspector-sub")
        header_box.append(eyebrow_row)
        header_box.append(ttl)
        header_box.append(sub)
        page.append(header_box)

        # Hero readout + live slider card
        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        hero.add_css_class("dpi-hero")

        readout_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        readout_left = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, hexpand=True)
        self.dpi_readout_label = Gtk.Label(label="1200", xalign=0)
        self.dpi_readout_label.add_css_class("dpi-readout")
        unit = Gtk.Label(label="DPI", xalign=0)
        unit.add_css_class("dpi-unit")
        unit.set_valign(Gtk.Align.END)
        unit.set_margin_bottom(7)
        readout_left.append(self.dpi_readout_label)
        readout_left.append(unit)

        self.dpi_stage_pill = Gtk.Label(label="STAGE 2 / 5")
        self.dpi_stage_pill.add_css_class("health-chip")
        self.dpi_stage_pill.add_css_class("chip-muted")
        self.dpi_stage_pill.set_valign(Gtk.Align.CENTER)
        step_minus = Gtk.Button(label="−100")
        step_minus.add_css_class("preset-chip")
        step_minus.set_valign(Gtk.Align.CENTER)
        step_minus.connect("clicked", lambda *_: self._nudge_dpi(-100))
        step_plus = Gtk.Button(label="+100")
        step_plus.add_css_class("preset-chip")
        step_plus.set_valign(Gtk.Align.CENTER)
        step_plus.connect("clicked", lambda *_: self._nudge_dpi(100))
        readout_row.append(readout_left)
        readout_row.append(step_minus)
        readout_row.append(step_plus)
        readout_row.append(self.dpi_stage_pill)
        hero.append(readout_row)

        self.dpi_scale_widget = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 400, 3200, 100)
        self.dpi_scale_widget.set_draw_value(False)
        for mark in (400, 800, 1200, 1600, 2400, 3200):
            self.dpi_scale_widget.add_mark(mark, Gtk.PositionType.BOTTOM, str(mark))
        self.dpi_scale_widget.connect("value-changed", self._dpi_slider_changed)
        hero.append(self.dpi_scale_widget)
        page.append(hero)

        # 5 Interactive DPI Stage Pills
        stages_hdr = Gtk.Label(label="DPI STAGES (CLICK TO SWITCH ACTIVE STAGE)", xalign=0)
        stages_hdr.add_css_class("strip-label")
        page.append(stages_hdr)

        stages_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, homogeneous=True)
        self.dpi_stage_buttons: list[Gtk.Button] = []
        self.dpi_stage_val_labels: list[Gtk.Label] = []
        for idx in range(5):
            btn = Gtk.Button()
            btn.add_css_class("dpi-stage-btn")
            btn.connect("clicked", lambda _b, i=idx: self._dpi_stage_clicked(i))
            vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            num_lbl = Gtk.Label(label=f"STAGE {idx + 1}", xalign=0.5)
            num_lbl.add_css_class("dpi-stage-num")
            val_lbl = Gtk.Label(label="1200", xalign=0.5)
            val_lbl.add_css_class("dpi-stage-val")
            vbox.append(num_lbl)
            vbox.append(val_lbl)
            btn.set_child(vbox)
            stages_row.append(btn)
            self.dpi_stage_buttons.append(btn)
            self.dpi_stage_val_labels.append(val_lbl)
        page.append(stages_row)

        # Sensor Baseline + Pointer Acceleration card
        sensor_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        sensor_card.add_css_class("gesture-card")

        base_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        base_lbl = Gtk.Label(label="Mouse baseline DPI", xalign=0, hexpand=True)
        base_lbl.add_css_class("setting-title")
        self.base_dpi_values = [800, 1000, 1200, 1600, 2400]
        self.base_dpi_dropdown = Gtk.DropDown.new_from_strings([f"{v} DPI" for v in self.base_dpi_values])
        self.base_dpi_dropdown.connect("notify::selected", self._base_dpi_changed)
        base_row.append(base_lbl)
        base_row.append(self.base_dpi_dropdown)
        sensor_card.append(base_row)

        accel_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        accel_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        accel_lbl = Gtk.Label(label="Raw 1:1 Precision (Flat acceleration)", xalign=0)
        accel_lbl.add_css_class("setting-title")
        accel_sub = Gtk.Label(label="Disables GNOME pointer acceleration for consistent DPI tracking.", xalign=0, wrap=True)
        accel_sub.add_css_class("setting-description")
        accel_col.append(accel_lbl)
        accel_col.append(accel_sub)
        self.accel_switch = Gtk.Switch()
        self.accel_switch.set_valign(Gtk.Align.CENTER)
        self.accel_switch.connect("state-set", self._accel_toggled)
        accel_row.append(accel_col)
        accel_row.append(self.accel_switch)
        sensor_card.append(accel_row)
        page.append(sensor_card)

        # Quick helper to bind DPI Cycle to Forward Double-Click
        cycle_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        cycle_lbl = Gtk.Label(label="Cycle DPI with your mouse", xalign=0, hexpand=True)
        cycle_lbl.add_css_class("setting-description")
        self.bind_cycle_btn = Gtk.Button(label="Bind to Forward 2×")
        self.bind_cycle_btn.set_tooltip_text("Assign Cycle DPI stage to Forward button double-click")
        self.bind_cycle_btn.connect("clicked", self._bind_cycle_dpi)
        cycle_row.append(cycle_lbl)
        cycle_row.append(self.bind_cycle_btn)
        page.append(cycle_row)

        return page

    def _make_dropdown(self, items: list[str]) -> Gtk.DropDown:
        dd = Gtk.DropDown.new_from_strings(items)
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", lambda _f, item: item.set_child(
            Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END, max_width_chars=24)
        ))
        factory.connect("bind", lambda _f, item: item.get_child().set_text(item.get_item().get_string()))
        dd.set_factory(factory)
        return dd

    # ---------- Popovers (Settings & App Picker) ----------

    def _build_settings_popover(self) -> Gtk.Popover:
        pop = Gtk.Popover()
        pop.add_css_class("sideclick-popover")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_size_request(360, -1)

        title = Gtk.Label(label="Studio Settings & Diagnostics", xalign=0)
        title.add_css_class("setting-title")
        box.append(title)

        # Multi-click interval
        dc_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        dc_lbl = Gtk.Label(label="Multi-click interval (ms)", xalign=0, hexpand=True)
        dc_lbl.add_css_class("setting-description")
        dc_lbl.set_tooltip_text("Time window between consecutive clicks for double and triple click")
        self.interval_spin = Gtk.SpinButton.new_with_range(150, 800, 10)
        self.interval_spin.set_value(self.config.get("double_click_ms", 300))
        self.interval_spin.connect("value-changed", self._interval_changed)
        dc_row.append(dc_lbl)
        dc_row.append(self.interval_spin)
        box.append(dc_row)

        # GNOME Volume step (%)
        vol_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        vol_lbl = Gtk.Label(label="Volume key step (%)", xalign=0, hexpand=True)
        vol_lbl.add_css_class("setting-description")
        vol_lbl.set_tooltip_text("Percentage change per VolumeUp / VolumeDown press (GNOME media-keys)")
        self.volume_step_spin = Gtk.SpinButton.new_with_range(1, 20, 1)
        self.volume_step_spin.set_value(read_gnome_volume_step())
        self.volume_step_spin.connect("value-changed", self._volume_step_changed)
        vol_row.append(vol_lbl)
        vol_row.append(self.volume_step_spin)
        box.append(vol_row)

        # Sync Back/Forward Linux codes
        sync_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        sync_lbl = Gtk.Label(label="Sync USB & Bluetooth codes\n(pair BTN_SIDE/BACK & EXTRA/FORWARD)", xalign=0, hexpand=True)
        sync_lbl.add_css_class("setting-description")
        self.sync_codes_switch = Gtk.Switch()
        self.sync_codes_switch.set_valign(Gtk.Align.CENTER)
        self.sync_codes_switch.set_active(bool(self.config.get("pair_back_forward", True)))
        self.sync_codes_switch.connect("state-set", self._sync_codes_toggled)
        sync_row.append(sync_lbl)
        sync_row.append(self.sync_codes_switch)
        box.append(sync_row)

        # Auto-start on login
        auto_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        auto_lbl = Gtk.Label(label="Auto-start remapping on login", xalign=0, hexpand=True)
        auto_lbl.add_css_class("setting-description")
        self.autostart_switch = Gtk.Switch()
        self.autostart_switch.set_valign(Gtk.Align.CENTER)
        self.autostart_switch.connect("state-set", self._autostart_toggled)
        auto_row.append(auto_lbl)
        auto_row.append(self.autostart_switch)
        box.append(auto_row)

        # System health chips
        self.health_box = Gtk.FlowBox()
        self.health_box.set_selection_mode(Gtk.SelectionMode.NONE)
        self.health_box.set_row_spacing(6)
        self.health_box.set_column_spacing(6)
        box.append(self.health_box)

        self.diag_hint = Gtk.Label(label="", xalign=0, wrap=True)
        self.diag_hint.add_css_class("setting-description")
        box.append(self.diag_hint)

        # Footer note + Open Log
        note = Gtk.Label(
            label=f"Run command executes via sh -c with your user privileges.\nConfig: {CONFIG_FILE}",
            xalign=0,
            wrap=True,
        )
        note.add_css_class("setting-description")
        box.append(note)

        log_btn = Gtk.Button(label="Open daemon log")
        log_btn.connect("clicked", self._open_log_file)
        box.append(log_btn)

        pop.set_child(box)
        return pop

    def _open_log_file(self, *_args) -> None:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        if not LOG_FILE.exists():
            LOG_FILE.write_text("No log entries yet.\n", encoding="utf-8")
        launcher = Gtk.FileLauncher.new(Gio.File.new_for_path(str(LOG_FILE)))
        launcher.launch(self, None, None)

    def _build_app_picker_popover(self) -> Gtk.Popover:
        pop = Gtk.Popover()
        pop.add_css_class("sideclick-popover")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_size_request(330, 320)

        self.app_search_entry = Gtk.SearchEntry(placeholder_text="Search installed apps...")
        self.app_search_entry.connect("search-changed", self._filter_app_picker)

        scroller = Gtk.ScrolledWindow(vexpand=True)
        self.app_picker_list = Gtk.ListBox()
        self.app_picker_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self.app_picker_list.connect("row-activated", self._on_app_picked, pop)
        scroller.set_child(self.app_picker_list)

        box.append(self.app_search_entry)
        box.append(scroller)
        pop.set_child(box)
        return pop

    def _build_inline_fn_panel(self, gesture: str) -> tuple[Gtk.Box, dict[str, Gtk.ToggleButton]]:
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        panel.add_css_class("fn-record-panel")

        mod_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        mod_lbl = Gtk.Label(label="FUNCTION KEYS", xalign=0)
        mod_lbl.add_css_class("strip-label")
        mod_row.append(mod_lbl)

        mods: dict[str, Gtk.ToggleButton] = {}
        for mod_name in ("Ctrl", "Alt", "Shift", "Super"):
            tbtn = Gtk.ToggleButton(label=mod_name)
            tbtn.add_css_class("fn-mod-btn")
            mod_row.append(tbtn)
            mods[mod_name] = tbtn

        spacer = Gtk.Box(hexpand=True)
        mod_row.append(spacer)
        panel.append(mod_row)

        grid = Gtk.Grid(row_spacing=5, column_spacing=5, column_homogeneous=True)
        for i in range(1, 13):
            key_name = f"F{i}"
            btn = Gtk.Button(label=key_name)
            btn.add_css_class("fn-key-btn")
            btn.connect("clicked", lambda _b, g=gesture, k=key_name: self._insert_fn_key(g, k, mods))
            grid.attach(btn, (i - 1) % 6, (i - 1) // 6, 1, 1)
        panel.append(grid)

        return panel, mods

    def _build_fn_popover(self, gesture: str) -> Gtk.Popover:
        pop = Gtk.Popover()
        pop.add_css_class("sideclick-popover")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_size_request(330, -1)

        mod_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        mod_lbl = Gtk.Label(label="MODIFIERS", xalign=0, hexpand=True)
        mod_lbl.add_css_class("strip-label")
        mod_row.append(mod_lbl)
        mods: dict[str, Gtk.ToggleButton] = {}
        for mod_name in ("Ctrl", "Alt", "Shift", "Super"):
            tbtn = Gtk.ToggleButton(label=mod_name)
            tbtn.add_css_class("fn-mod-btn")
            mod_row.append(tbtn)
            mods[mod_name] = tbtn
        box.append(mod_row)

        f1_lbl = Gtk.Label(label="F1 – F12", xalign=0)
        f1_lbl.add_css_class("strip-label")
        box.append(f1_lbl)
        grid1 = Gtk.Grid(row_spacing=4, column_spacing=4, column_homogeneous=True)
        for i in range(1, 13):
            key_name = f"F{i}"
            btn = Gtk.Button(label=key_name)
            btn.add_css_class("fn-key-btn")
            btn.connect("clicked", lambda _b, g=gesture, k=key_name: self._insert_fn_key(g, k, mods, pop))
            grid1.attach(btn, (i - 1) % 6, (i - 1) // 6, 1, 1)
        box.append(grid1)

        f2_lbl = Gtk.Label(label="F13 – F24", xalign=0)
        f2_lbl.add_css_class("strip-label")
        box.append(f2_lbl)
        grid2 = Gtk.Grid(row_spacing=4, column_spacing=4, column_homogeneous=True)
        for i in range(13, 25):
            key_name = f"F{i}"
            btn = Gtk.Button(label=key_name)
            btn.add_css_class("fn-key-btn")
            btn.connect("clicked", lambda _b, g=gesture, k=key_name: self._insert_fn_key(g, k, mods, pop))
            grid2.attach(btn, (i - 13) % 6, (i - 13) // 6, 1, 1)
        box.append(grid2)

        fn_lbl = Gtk.Label(label="LAPTOP FN & MEDIA KEYS", xalign=0)
        fn_lbl.add_css_class("strip-label")
        box.append(fn_lbl)
        grid3 = Gtk.Grid(row_spacing=4, column_spacing=4, column_homogeneous=True)
        for idx, (label, key_name) in enumerate(FN_MEDIA_KEYS):
            btn = Gtk.Button(label=label)
            btn.add_css_class("fn-key-btn")
            btn.set_tooltip_text(key_name)
            btn.connect("clicked", lambda _b, g=gesture, k=key_name: self._insert_fn_key(g, k, mods, pop))
            grid3.attach(btn, idx % 4, idx // 4, 1, 1)
        box.append(grid3)

        pop.set_child(box)
        return pop

    def _insert_fn_key(self, gesture: str, key_name: str,
                       mods: dict[str, Gtk.ToggleButton], popover: Gtk.Popover | None = None) -> None:
        parts = [name for name in ("Ctrl", "Alt", "Shift", "Super") if mods[name].get_active()]
        parts.append(key_name)
        combo = "+".join(parts)
        for tbtn in mods.values():
            tbtn.set_active(False)
        ui = self.gesture_ui[gesture]
        ui["entry"].set_text(combo)
        if popover is not None:
            popover.popdown()
        if ui["rec_btn"].get_active():
            ui["rec_btn"].set_active(False)

    # ---------- Device & Profile Management ----------

    def _refresh_apps_index(self) -> None:
        apps = installed_apps()
        self.installed_app_map = dict(apps)
        while (child := self.app_picker_list.get_first_child()) is not None:
            self.app_picker_list.remove(child)
        for desktop_id, name in apps:
            row = Gtk.ListBoxRow()
            row._desktop_id = desktop_id  # type: ignore[attr-defined]
            row._search_key = f"{name} {desktop_id}".casefold()  # type: ignore[attr-defined]
            vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            lbl = Gtk.Label(label=name, xalign=0)
            lbl.add_css_class("setting-title")
            sub = Gtk.Label(label=desktop_id, xalign=0)
            sub.add_css_class("setting-description")
            vbox.append(lbl)
            vbox.append(sub)
            row.set_child(vbox)
            self.app_picker_list.append(row)

    def _filter_app_picker(self, entry: Gtk.SearchEntry) -> None:
        query = entry.get_text().strip().casefold()
        row = self.app_picker_list.get_first_child()
        while row is not None:
            key = getattr(row, "_search_key", "")
            row.set_visible(not query or query in key)
            row = row.get_next_sibling()

    def _on_app_picked(self, _listbox, row: Gtk.ListBoxRow, popover: Gtk.Popover) -> None:
        app_id = getattr(row, "_desktop_id", "")
        popover.popdown()
        if not app_id:
            return
        if app_id not in self.config["profiles"]:
            base = self.config["profiles"].get("*", default_profile())
            self.config["profiles"][app_id] = copy.deepcopy(base)
            save_config(self.config)
        self._rebuild_profile_dropdown(select_id=app_id)

    def _rebuild_profile_dropdown(self, select_id: str | None = None) -> None:
        self._updating = True
        configured = [pid for pid in self.config.get("profiles", {}) if pid != "*"]
        configured.sort(key=lambda pid: (self.installed_app_map.get(pid, pid).casefold(), pid.casefold()))
        self.profile_ids = ["*", *configured]
        labels = ["All Applications (Default)"] + [
            f"{self.installed_app_map.get(pid, pid)} ({pid})" for pid in configured
        ]
        self.profile_dropdown.set_model(Gtk.StringList.new(labels))
        idx = self.profile_ids.index(select_id) if select_id in self.profile_ids else 0
        self.profile_dropdown.set_selected(idx)
        self._updating = False
        self._load_current_button()

    def _selected_profile_id(self) -> str:
        idx = self.profile_dropdown.get_selected()
        return self.profile_ids[idx] if idx < len(self.profile_ids) else "*"

    def _remove_profile(self, *_args) -> None:
        pid = self._selected_profile_id()
        if pid == "*":
            return
        self.config["profiles"].pop(pid, None)
        save_config(self.config)
        self._rebuild_profile_dropdown(select_id="*")

    def _refresh_devices(self) -> None:
        self._updating = True
        self.devices, self.device_error = discover_devices(include_virtual=False)
        labels = ["Auto-detect mouse (USB / BT)"] + [
            f"{dev['name']} ({Path(dev['path']).name})" for dev in self.devices
        ]
        self.device_dropdown.set_model(Gtk.StringList.new(labels))

        saved_name = (self.config.get("device_name") or "").strip()
        saved_path = (self.config.get("device_path") or "").strip()
        selected_idx = 0
        if saved_name:
            for i, dev in enumerate(self.devices, start=1):
                if dev["name"] == saved_name and (not saved_path or dev["path"] == saved_path):
                    selected_idx = i
                    break
            else:
                for i, dev in enumerate(self.devices, start=1):
                    if dev["name"] == saved_name:
                        selected_idx = i
                        break
        self.device_dropdown.set_selected(selected_idx)
        self._updating = False
        self._load_current_button()

    def _device_changed(self, widget: Gtk.DropDown, _param) -> None:
        if self._updating:
            return
        idx = widget.get_selected()
        if idx == 0 or idx > len(self.devices):
            self.config["device_name"] = ""
            self.config["device_path"] = ""
        else:
            dev = self.devices[idx - 1]
            self.config["device_name"] = dev["name"]
            self.config["device_path"] = dev["path"]
        save_config(self.config)
        self._load_current_button()

    def _profile_changed(self, *_args) -> None:
        if not self._updating:
            if self.selected_slot == "dpi":
                self._load_dpi_studio()
            else:
                self._load_current_button()

    # ---------- Virtual Mouse & Button Slot Mapping ----------

    def _active_device_buttons(self) -> set[str]:
        idx = self.device_dropdown.get_selected()
        if 0 < idx <= len(self.devices):
            return set(self.devices[idx - 1]["buttons"])
        if len(self.devices) == 1:
            return set(self.devices[0]["buttons"])
        return set()

    def _codes_for_slot(self, slot: str) -> list[str]:
        if not self.config.get("pair_back_forward", True):
            return [self.advanced_code]
        detected = self._active_device_buttons()
        if slot == "back":
            if "BTN_SIDE" in detected and "BTN_BACK" not in detected:
                return ["BTN_SIDE"]
            if "BTN_BACK" in detected and "BTN_SIDE" not in detected:
                return ["BTN_BACK"]
            return ["BTN_SIDE", "BTN_BACK"]
        # forward
        if "BTN_EXTRA" in detected and "BTN_FORWARD" not in detected:
            return ["BTN_EXTRA"]
        if "BTN_FORWARD" in detected and "BTN_EXTRA" not in detected:
            return ["BTN_FORWARD"]
        return ["BTN_EXTRA", "BTN_FORWARD"]

    def _select_slot(self, slot: str) -> None:
        if self._recording_target is not None:
            self.gesture_ui[self._recording_target]["rec_btn"].set_active(False)
        self.selected_slot = slot
        if slot != "dpi" and not self.config.get("pair_back_forward", True):
            self.advanced_code = "BTN_SIDE" if slot == "back" else "BTN_EXTRA"
        self._sync_slot_selection_ui()
        if slot == "dpi":
            self.right_stack.set_visible_child_name("dpi")
            self._load_dpi_studio()
        else:
            self.right_stack.set_visible_child_name("button")
            self._load_current_button()

    def _select_advanced_code(self, code: str) -> None:
        self.advanced_code = code
        self.selected_slot = "back" if code in ("BTN_SIDE", "BTN_BACK") else "forward"
        self._sync_slot_selection_ui()
        self.right_stack.set_visible_child_name("button")
        self._load_current_button()

    def _load_dpi_studio(self) -> None:
        self._updating = True
        dpi = normalize_dpi_config(self.config.get("dpi"))
        stages = dpi["stages"]
        active_idx = dpi["active_stage"]
        active_val = stages[active_idx]
        scale = dpi_scale_factor(self.config)

        self.dpi_readout_label.set_text(str(active_val))
        self.dpi_stage_pill.set_text(f"STAGE {active_idx + 1} / {len(stages)}")
        self.dpi_speed_badge.set_text(f"{scale:.2f}× SPEED")
        self.dpi_scale_widget.set_value(float(active_val))

        for i, btn in enumerate(self.dpi_stage_buttons):
            self.dpi_stage_val_labels[i].set_text(str(stages[i]))
            if i == active_idx:
                btn.add_css_class("active")
            else:
                btn.remove_css_class("active")

        base = dpi["base_dpi"]
        base_idx = self.base_dpi_values.index(base) if base in self.base_dpi_values else 2
        self.base_dpi_dropdown.set_selected(base_idx)
        self.accel_switch.set_active(dpi["accel_profile"] == "flat")

        pid = self._selected_profile_id()
        fwd_codes = self._codes_for_slot("forward")
        fwd_double = self._get_action_for_codes(pid, fwd_codes, "double")
        if fwd_double.get("type") == "dpi_cycle":
            self.bind_cycle_btn.set_label("Bound: Forward 2× ✓")
        else:
            self.bind_cycle_btn.set_label("Bind to Forward 2×")

        self._updating = False
        self._update_virtual_mouse_visuals()

    def _save_dpi_config(self, dpi: dict) -> None:
        self.config["dpi"] = normalize_dpi_config(dpi)
        save_config(self.config)
        self._last_cfg_mtime = self._config_mtime()
        self._load_dpi_studio()

    def _dpi_stage_clicked(self, idx: int) -> None:
        dpi = normalize_dpi_config(self.config.get("dpi"))
        dpi["active_stage"] = idx
        self._save_dpi_config(dpi)

    def _nudge_dpi(self, delta: int) -> None:
        dpi = normalize_dpi_config(self.config.get("dpi"))
        cur = dpi["stages"][dpi["active_stage"]]
        dpi["stages"][dpi["active_stage"]] = max(400, min(3200, cur + delta))
        self._save_dpi_config(dpi)

    def _dpi_slider_changed(self, scale: Gtk.Scale) -> None:
        if self._updating:
            return
        val = int(round(scale.get_value() / 100.0) * 100)
        dpi = normalize_dpi_config(self.config.get("dpi"))
        dpi["stages"][dpi["active_stage"]] = max(400, min(3200, val))
        self._save_dpi_config(dpi)

    def _base_dpi_changed(self, dd: Gtk.DropDown, _param) -> None:
        if self._updating:
            return
        idx = dd.get_selected()
        if 0 <= idx < len(self.base_dpi_values):
            dpi = normalize_dpi_config(self.config.get("dpi"))
            dpi["base_dpi"] = self.base_dpi_values[idx]
            self._save_dpi_config(dpi)

    def _accel_toggled(self, _switch: Gtk.Switch, state: bool) -> bool:
        if self._updating:
            return False
        profile = "flat" if state else "default"
        apply_gnome_accel_profile(profile)
        dpi = normalize_dpi_config(self.config.get("dpi"))
        dpi["accel_profile"] = profile
        self._save_dpi_config(dpi)
        return False

    def _bind_cycle_dpi(self, *_args) -> None:
        pid = self._selected_profile_id()
        profile = self.config["profiles"].setdefault(pid, {})
        for code in self._codes_for_slot("forward"):
            profile.setdefault(code, {})["double"] = {"type": "dpi_cycle"}
        save_config(self.config)
        self._last_cfg_mtime = self._config_mtime()
        self._load_dpi_studio()

    def _sync_slot_selection_ui(self) -> None:
        paired = bool(self.config.get("pair_back_forward", True))
        self.advanced_code_bar.set_visible(not paired)
        for slot, btn in self.slot_buttons.items():
            if slot == self.selected_slot:
                btn.add_css_class("selected")
            else:
                btn.remove_css_class("selected")
        for code, btn in self.advanced_code_buttons.items():
            if code == self.advanced_code:
                btn.add_css_class("active")
            else:
                btn.remove_css_class("active")

    def _get_action_for_codes(self, pid: str, codes: list[str], gesture: str) -> dict:
        profiles = self.config.get("profiles", {})
        profile = profiles.get(pid, {})
        for code in codes:
            act = profile.get(code, {}).get(gesture)
            if act is not None:
                return act
        base = profiles.get("*", {})
        for code in codes:
            act = base.get(code, {}).get(gesture)
            if act is not None:
                return act
        return {"type": "passthrough" if gesture == "single" else "none"}

    def _load_current_button(self) -> None:
        self._updating = True
        pid = self._selected_profile_id()
        self.remove_profile_button.set_sensitive(pid != "*")

        paired = bool(self.config.get("pair_back_forward", True))
        slot = self.selected_slot if self.selected_slot in ("back", "forward") else "back"
        codes = self._codes_for_slot(slot)
        if paired:
            title = "Thumb Back Button" if slot == "back" else "Thumb Forward Button"
            self.inspector_eyebrow.set_text("BUTTON 2 · LOWER THUMB" if slot == "back" else "BUTTON 1 · UPPER THUMB")
        else:
            title = BUTTONS[self.advanced_code]
            self.inspector_eyebrow.set_text("INDIVIDUAL LINUX CODE")

        self.inspector_title.set_text(title)
        self.code_badge.set_text(" · ".join(codes))

        for gesture in ("single", "double", "triple"):
            action = self._get_action_for_codes(pid, codes, gesture)
            ui = self.gesture_ui[gesture]
            id_list = self._action_ids_for_gesture(gesture)
            kind_id = action.get("type", "passthrough" if gesture == "single" else "none")
            idx = id_list.index(kind_id) if kind_id in id_list else 0
            ui["kind"].set_selected(idx)
            val = action.get("shortcut", "") if kind_id == "shortcut" else action.get("command", "") if kind_id == "command" else ""
            ui["entry"].set_text(val)
            self._apply_gesture_ui_state(gesture, kind_id, val)

        self._updating = False
        self._update_virtual_mouse_visuals()

    def _apply_gesture_ui_state(self, gesture: str, kind_id: str, value: str) -> None:
        ui = self.gesture_ui[gesture]
        entry: Gtk.Entry = ui["entry"]
        rec_btn: Gtk.ToggleButton = ui["rec_btn"]
        fn_btn: Gtk.MenuButton = ui["fn_btn"]
        fn_panel: Gtk.Box = ui["fn_panel"]
        presets: Gtk.Box = ui["presets"]
        input_box: Gtk.Box = ui["input_box"]
        hint: Gtk.Label = ui["hint"]
        card: Gtk.Box = ui["card"]

        entry.remove_css_class("invalid")
        hint.set_visible(False)

        if kind_id in ("passthrough", "none", "dpi_cycle"):
            input_box.set_visible(False)
            rec_btn.set_active(False)
            fn_panel.set_visible(False)
            presets.set_visible(gesture == "single")
            if kind_id == "dpi_cycle":
                card.add_css_class("gesture-card-active")
            else:
                card.remove_css_class("gesture-card-active")
            return

        input_box.set_visible(True)
        card.add_css_class("gesture-card-active")
        if kind_id == "shortcut":
            entry.set_placeholder_text("Shortcut (e.g. Ctrl+W, F5, 2x Super)")
            rec_btn.set_visible(True)
            fn_btn.set_visible(True)
            fn_panel.set_visible(rec_btn.get_active())
            presets.set_visible(True)
            if value.strip():
                try:
                    parse_shortcut_sequence(value)
                except ValueError as err:
                    entry.add_css_class("invalid")
                    hint.set_text(str(err))
                    hint.set_visible(True)
        else:
            entry.set_placeholder_text("Shell command (e.g. notify-send Hello)")
            rec_btn.set_visible(False)
            rec_btn.set_active(False)
            fn_btn.set_visible(False)
            fn_panel.set_visible(False)
            presets.set_visible(False)

    def _action_ids_for_gesture(self, gesture: str) -> list[str]:
        if gesture == "single":
            return ACTION_IDS
        if gesture == "double":
            return DOUBLE_ACTION_IDS
        return TRIPLE_ACTION_IDS

    def _save_gesture(self, gesture: str) -> None:
        if self._updating:
            return
        ui = self.gesture_ui[gesture]
        id_list = self._action_ids_for_gesture(gesture)
        kind_id = id_list[ui["kind"].get_selected()]
        val = ui["entry"].get_text().strip()
        action: dict[str, str] = {"type": kind_id}
        if kind_id == "shortcut":
            action["shortcut"] = val
        elif kind_id == "command":
            action["command"] = val
        self._apply_gesture_ui_state(gesture, kind_id, val)

        pid = self._selected_profile_id()
        profile = self.config["profiles"].setdefault(pid, {})
        for code in self._codes_for_slot(self.selected_slot):
            profile.setdefault(code, {})[gesture] = dict(action)
        save_config(self.config)
        self._last_cfg_mtime = self._config_mtime()
        self._update_virtual_mouse_visuals()

    def _action_kind_changed(self, _dd, _param, gesture: str) -> None:
        if not self._updating:
            self._save_gesture(gesture)

    def _action_text_changed(self, _entry, gesture: str) -> None:
        if not self._updating:
            self._save_gesture(gesture)

    def _apply_preset(self, gesture: str, shortcut: str | None) -> None:
        ui = self.gesture_ui[gesture]
        id_list = self._action_ids_for_gesture(gesture)
        if shortcut is None:
            ui["kind"].set_selected(id_list.index("passthrough"))
            ui["entry"].set_text("")
            return
        if shortcut == "__dpi_cycle__":
            ui["kind"].set_selected(id_list.index("dpi_cycle"))
            ui["entry"].set_text("")
            return
        self._updating = True
        ui["kind"].set_selected(id_list.index("shortcut"))
        ui["entry"].set_text(shortcut)
        self._updating = False
        self._save_gesture(gesture)

    def _record_toggled(self, button: Gtk.ToggleButton, gesture: str) -> None:
        ui = self.gesture_ui[gesture]
        hint: Gtk.Label = ui["hint"]
        fn_panel: Gtk.Box = ui["fn_panel"]
        if button.get_active():
            if self._recording_target and self._recording_target != gesture:
                self.gesture_ui[self._recording_target]["rec_btn"].set_active(False)
            self._recording_target = gesture
            button.add_css_class("record-active")
            button.set_label("Press keys...")
            fn_panel.set_visible(True)
            hint.set_text("Press any key (F1–F24, Fn, shortcuts) or pick F1–F12 above. GNOME steals Super — type '2x Super'.")
            hint.set_visible(True)
        else:
            if self._recording_target == gesture:
                self._recording_target = None
            button.remove_css_class("record-active")
            button.set_label("Record keys")
            fn_panel.set_visible(False)
            for tbtn in ui["fn_mods"].values():
                tbtn.set_active(False)
            val = ui["entry"].get_text().strip()
            hint.set_visible(False)
            if val:
                try:
                    parse_shortcut_sequence(val)
                except ValueError as err:
                    hint.set_text(str(err))
                    hint.set_visible(True)

    def _on_window_key_pressed(self, _ctrl, keyval: int, _keycode: int, state: Gdk.ModifierType) -> bool:
        if self._recording_target is None:
            return False
        gesture = self._recording_target
        ui = self.gesture_ui[gesture]
        mods = ui["fn_mods"]
        combined_state = state
        if mods["Ctrl"].get_active():
            combined_state |= Gdk.ModifierType.CONTROL_MASK
        if mods["Alt"].get_active():
            combined_state |= Gdk.ModifierType.ALT_MASK
        if mods["Shift"].get_active():
            combined_state |= Gdk.ModifierType.SHIFT_MASK
        if mods["Super"].get_active():
            combined_state |= Gdk.ModifierType.SUPER_MASK
        if keyval == Gdk.KEY_Escape and not (
            combined_state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK | Gdk.ModifierType.SHIFT_MASK | Gdk.ModifierType.SUPER_MASK)
        ):
            ui["rec_btn"].set_active(False)
            return True
        try:
            formatted = format_recorded_shortcut(keyval, combined_state)
        except ValueError as err:
            ui["hint"].set_text(str(err))
            ui["hint"].set_visible(True)
            return True
        if formatted is None:
            return True
        ui["entry"].set_text(formatted)
        ui["rec_btn"].set_active(False)
        return True

    def _update_virtual_mouse_visuals(self) -> None:
        pid = self._selected_profile_id()
        fwd_codes = ["BTN_EXTRA", "BTN_FORWARD"] if self.config.get("pair_back_forward", True) else [self.advanced_code if self.selected_slot == "forward" else "BTN_EXTRA"]
        back_codes = ["BTN_SIDE", "BTN_BACK"] if self.config.get("pair_back_forward", True) else [self.advanced_code if self.selected_slot == "back" else "BTN_SIDE"]

        fwd_s = self._get_action_for_codes(pid, fwd_codes, "single")
        fwd_d = self._get_action_for_codes(pid, fwd_codes, "double")
        fwd_t = self._get_action_for_codes(pid, fwd_codes, "triple")
        back_s = self._get_action_for_codes(pid, back_codes, "single")
        back_d = self._get_action_for_codes(pid, back_codes, "double")
        back_t = self._get_action_for_codes(pid, back_codes, "triple")

        def pill_text(single_act: dict, double_act: dict, triple_act: dict) -> str:
            parts = [action_summary(single_act, "Default")]
            d_kind = double_act.get("type", "none")
            if d_kind != "none" and not (
                d_kind == "passthrough" and single_act.get("type", "passthrough") == "passthrough"
            ):
                parts.append(f"2× {action_summary(double_act, 'Default')}")
            t_kind = triple_act.get("type", "none")
            if t_kind != "none":
                parts.append(f"3× {action_summary(triple_act, 'Default')}")
            return " · ".join(parts)

        self.slot_sublabels["forward"].set_text(pill_text(fwd_s, fwd_d, fwd_t))
        self.slot_sublabels["back"].set_text(pill_text(back_s, back_d, back_t))
        cur_dpi = active_dpi_value(self.config)
        cur_scale = dpi_scale_factor(self.config)
        self.slot_sublabels["dpi"].set_text(f"{cur_dpi} DPI ({cur_scale:.2f}×)")

        def is_remapped(s: dict, d: dict, t: dict) -> bool:
            return (
                s.get("type", "passthrough") != "passthrough"
                or d.get("type", "none") not in ("none", "passthrough")
                or t.get("type", "none") != "none"
            )

        fwd_remapped = is_remapped(fwd_s, fwd_d, fwd_t)
        back_remapped = is_remapped(back_s, back_d, back_t)

        idx = self.device_dropdown.get_selected()
        if 0 < idx <= len(self.devices):
            dev_lbl = self.devices[idx - 1]["name"]
        elif self.devices:
            dev_lbl = self.devices[0]["name"]
        else:
            dev_lbl = "Virtual Preview · No mouse detected"

        running, _ = is_daemon_running()
        self.mouse_canvas.set_state(
            selected_slot=self.selected_slot,
            service_active=running,
            forward_remapped=fwd_remapped,
            back_remapped=back_remapped,
            active_dpi=cur_dpi,
            device_label=dev_lbl,
        )

    # ---------- Settings & Service Status ----------

    def _interval_changed(self, widget: Gtk.SpinButton) -> None:
        self.config["double_click_ms"] = int(widget.get_value())
        save_config(self.config)

    def _volume_step_changed(self, widget: Gtk.SpinButton) -> None:
        if not self._updating:
            apply_gnome_volume_step(int(widget.get_value()))

    def _sync_codes_toggled(self, _switch: Gtk.Switch, state: bool) -> bool:
        self.config["pair_back_forward"] = bool(state)
        save_config(self.config)
        self._sync_slot_selection_ui()
        self._load_current_button()
        return False

    def _autostart_toggled(self, _switch: Gtk.Switch, state: bool) -> bool:
        if self._updating:
            return False
        ok, msg = set_autostart(state, DAEMON_SCRIPT)
        if not ok:
            self.diag_hint.set_text(msg)
            self._updating = True
            self.autostart_switch.set_active(not state)
            self._updating = False
            return True
        self._autostart_cache = is_autostart_enabled()
        self._refresh_health_and_service(refresh_slow=True)
        return False

    def _toggle_service(self, *_args) -> None:
        running, _ = is_daemon_running()
        if running:
            stop_daemon()
        else:
            ok, msg = start_daemon(DAEMON_SCRIPT)
            if not ok:
                self.status_label.set_text(msg)
        self._refresh_health_and_service(refresh_slow=True)

    def _add_chip(self, label: str, ok: bool, tooltip: str) -> None:
        chip = Gtk.Label(label=label)
        chip.add_css_class("health-chip")
        chip.add_css_class("chip-ok" if ok else "chip-warn")
        chip.set_tooltip_text(tooltip)
        self.health_box.insert(chip, -1)

    def _refresh_health_and_service(self, refresh_slow: bool = False) -> None:
        if refresh_slow:
            self._diag_cache = system_diagnostics()
            self._autostart_cache = is_autostart_enabled()
        diag = self._diag_cache

        while (child := self.health_box.get_first_child()) is not None:
            self.health_box.remove(child)
        self._add_chip(
            "evdev ready" if diag["evdev_ok"] else "evdev missing",
            diag["evdev_ok"],
            "python-evdev installed" if diag["evdev_ok"] else "Run: sudo pacman -S python-evdev",
        )
        self._add_chip(
            "uinput ready" if diag["uinput_rw"] else "uinput blocked",
            diag["uinput_rw"],
            "/dev/uinput writable" if diag["uinput_rw"] else "Install udev rule and re-login",
        )
        ext_ok = diag["extension_installed"] and diag["extension_enabled"]
        self._add_chip(
            "Focus bridge on" if ext_ok else "Focus bridge off",
            ext_ok,
            "GNOME extension active" if ext_ok else "Log out/in & run: gnome-extensions enable sideclick@local",
        )

        notes = []
        if not diag["evdev_ok"]:
            notes.append("Install python-evdev: sudo pacman -S python-evdev")
        if self.device_error and diag["evdev_ok"]:
            notes.append(self.device_error)
        self.diag_hint.set_text("  ·  ".join(notes))
        self.diag_hint.set_visible(bool(notes))

        running, _source = is_daemon_running()
        state = read_daemon_state()
        status = state.get("status", "")
        detail = state.get("detail", "")

        self.status_dot.remove_css_class("dot-active")
        self.status_dot.remove_css_class("dot-warn")
        self.status_dot.remove_css_class("dot-off")
        self.service_button.remove_css_class("accent-button")
        self.service_button.remove_css_class("stop-button")

        if running:
            self.service_button.set_label("Remapping On")
            self.service_button.add_css_class("stop-button")
            if status == "waiting":
                self.status_dot.add_css_class("dot-warn")
                self.status_label.set_text(detail or "Waiting for mouse...")
            else:
                self.status_dot.add_css_class("dot-active")
                dev = state.get("device_name") or "Mouse"
                self.status_label.set_text(f"Active · {dev}")
        else:
            self.service_button.set_label("Enable Remapping")
            self.service_button.add_css_class("accent-button")
            self.status_dot.add_css_class("dot-off")
            if status == "error":
                self.status_label.set_text(detail or "Daemon error")
            elif not diag["evdev_ok"]:
                self.status_label.set_text("Install python-evdev")
            else:
                self.status_label.set_text("Stopped")

        can_start = running or (diag["evdev_ok"] and diag["uinput_rw"])
        self.service_button.set_sensitive(can_start)
        self.service_button.set_tooltip_text(
            "" if can_start else "Install python-evdev and ensure /dev/uinput access (see Settings ⚙)"
        )

        self._updating = True
        self.autostart_switch.set_sensitive(diag["systemd_ok"])
        self.autostart_switch.set_active(self._autostart_cache)
        self._updating = False

        focused = read_focus_app()
        footer_parts = []
        if not diag["evdev_ok"]:
            footer_parts.append("Setup needed: sudo pacman -S python-evdev")
        if focused:
            footer_parts.append(f"Focused app: {focused}")
        elif not ext_ok:
            footer_parts.append("Per-app profiles need sideclick@local enabled (Settings ⚙)")
        self.footer_hint.remove_css_class("footer-warn")
        self.footer_hint.remove_css_class("setting-description")
        if not diag["evdev_ok"] or not diag["uinput_rw"]:
            self.footer_hint.add_css_class("footer-warn")
        else:
            self.footer_hint.add_css_class("setting-description")
        self.footer_hint.set_text("  ·  ".join(footer_parts))

        self._update_virtual_mouse_visuals()

    def _tick(self) -> bool:
        self._tick_count += 1
        mtime = self._config_mtime()
        if mtime != self._last_cfg_mtime:
            self._last_cfg_mtime = mtime
            self.config = load_config()
            if self.selected_slot == "dpi":
                self._load_dpi_studio()
            else:
                self._load_current_button()
        self._refresh_health_and_service(refresh_slow=(self._tick_count % 6 == 0))
        return GLib.SOURCE_CONTINUE


class SideclickApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="io.github.sideclick.Sideclick", flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_startup(self) -> None:
        Gtk.Application.do_startup(self)
        settings = Gtk.Settings.get_default()
        if settings:
            if hasattr(Gtk, "InterfaceColorScheme") and settings.find_property("gtk-interface-color-scheme"):
                settings.set_property("gtk-interface-color-scheme", Gtk.InterfaceColorScheme.DARK)
            else:
                settings.set_property("gtk-application-prefer-dark-theme", True)
        self._css_provider = Gtk.CssProvider()
        self._css_provider.load_from_data(APP_CSS)
        display = Gdk.Display.get_default()
        if display is not None:
            Gtk.StyleContext.add_provider_for_display(
                display,
                self._css_provider,
                Gtk.STYLE_PROVIDER_PRIORITY_USER + 1,
            )

    def do_activate(self) -> None:
        window = self.props.active_window or SideclickWindow(self)
        window.present()


if __name__ == "__main__":
    SideclickApp().run()
