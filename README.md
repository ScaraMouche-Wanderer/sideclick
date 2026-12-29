<p align="center">
  <img src="assets/banner.svg" width="100%" alt="Sideclick — Virtual Mouse Studio and evdev Button Remapper" />
</p>

<p align="center">
  <a href="#how-it-works">How It Works</a> ·
  <a href="#components">Components</a> ·
  <a href="#setup">Setup</a> ·
  <a href="#ecosystem">Ecosystem</a>
</p>

Turn your mouse's extra side buttons (`BTN_BACK`, `BTN_FORWARD`, `BTN_SIDE`, etc.) into a **1× / 2× / 3× click command surface** on Linux/Wayland — complete with a **GTK4 Virtual Mouse Studio**, an `evdev`/`uinput` background daemon, and a tiny **GNOME Shell 51** focus bridge for per-application profiles.

<p align="center">
  <img src="packaging/hush-pro-m.png" width="380" alt="Sideclick mouse hardware artwork" />
</p>

---

## How It Works

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Click1: Side button pressed
    Click1 --> Passthrough: Timeout (single click)
    Click1 --> Click2: Pressed within double_click_ms
    Click2 --> DoubleAction: Timeout (double click)
    Click2 --> TripleAction: Pressed within double_click_ms
    TripleAction --> Idle
    DoubleAction --> Idle
    Passthrough --> Idle
```

The optional GNOME Shell extension writes the currently focused application's desktop ID to `~/.config/sideclick/focus-app`. The daemon matches that ID against your profile map so the same double-click can send `2x Esc` globally, media controls in a browser, or custom shortcuts in an editor — and falls back cleanly to `*` otherwise.

---

## Components

| File | Role |
| --- | --- |
| [`sideclick.py`](sideclick.py) | **GTK4 Virtual Mouse Studio** — visual button picker, action editor, DPI/accel profile helpers, live daemon controller |
| [`sideclickd.py`](sideclickd.py) | **`evdev` / `uinput` daemon** — low-latency side-button capture, single/double/triple click state machine, shortcut synthesis |
| [`sideclick_common.py`](sideclick_common.py) | Shared config schema, button/action labels, validation, and GNOME settings helpers |
| [`extension/sideclick@local/`](extension/sideclick@local/) | Minimal GNOME Shell 51 extension publishing focused app desktop ID |
| [`systemd/sideclickd.service`](systemd/sideclickd.service) | `systemd --user` service template |
| [`desktop/sideclick.desktop`](desktop/sideclick.desktop) | Desktop application launcher template |

---

## Setup

Requires **Linux**, **Python 3.10+**, `python-evdev`, **GTK 4** / PyGObject, and permission to read `/dev/input/event*` and write `/dev/uinput` (typically the `input` group + a udev rule).

```sh
git clone https://github.com/ScaraMouche-Wanderer/sideclick.git
cd sideclick

# Install app files
mkdir -p ~/.local/share/sideclick ~/.local/share/applications ~/.config/systemd/user
cp sideclick.py sideclickd.py sideclick_common.py ~/.local/share/sideclick/
cp -r packaging ~/.local/share/sideclick/
chmod +x ~/.local/share/sideclick/sideclick.py ~/.local/share/sideclick/sideclickd.py

# Install desktop launcher & user service
cp desktop/sideclick.desktop ~/.local/share/applications/
cp systemd/sideclickd.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now sideclickd.service

# Optional: GNOME Shell 51 per-app profile bridge
cp -r extension/sideclick@local ~/.local/share/gnome-shell/extensions/
```

Launch **Sideclick** from your application menu or run `python3 ~/.local/share/sideclick/sideclick.py`.

---

## Ecosystem

[**latto-studio**](https://github.com/ScaraMouche-Wanderer/latto-studio) ·
[**latto-focus**](https://github.com/ScaraMouche-Wanderer/latto-focus) ·
[**dock-studio**](https://github.com/ScaraMouche-Wanderer/dock-studio) ·
[**single-vault**](https://github.com/ScaraMouche-Wanderer/single-vault) ·
[**gnome-shell-tweaks**](https://github.com/ScaraMouche-Wanderer/gnome-shell-tweaks)
