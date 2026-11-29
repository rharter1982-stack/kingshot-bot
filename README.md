# kingshot-bot

Automates the boring daily chores in **Kingshot** (collecting resources, alliance help, daily rewards, mail, and more)
by driving the game in an **Android emulator** on a PC. It uses ADB to tap and swipe, and OpenCV to find buttons on screen.

> ⚠️ **Read this first.** Automating the game is almost certainly against Kingshot's terms of service, and accounts
> can be banned. Use an account you're willing to lose. The randomized timing lowers the risk; it doesn't remove it.
> This project isn't affiliated with the game or its publisher.

## How it works

```
 iPhone ──(same game account)──┐
                               ▼
 PC: Android emulator running Kingshot  ◄── adb taps/swipes ──  kingshot-bot
                │                                                 ▲
                └──────────── adb screenshots ────────────────────┘
                                  (OpenCV finds your saved button images)
```

- **The bot runs on a PC, not the phone.** Link the iPhone account in the game's settings (game account, Apple, Google, etc.),
  then log into the same account in the emulator. Progress syncs through the game's servers.
- If someone opens the game on the phone, the emulator usually gets kicked off. The bot spots the
  "logged in elsewhere" dialog, waits (`kicked_wait_minutes`, default 30), then reconnects.
- Chores are **step lists in `config.yaml`**, so you can add or fix them without writing Python.
- Optional: when it's stuck on a screen it doesn't recognize, it can ask Claude (AI vision) what to tap.
  It's off by default and rate-limited, and it's told never to tap purchases.

## Setup

### 1. Emulator

Install **BlueStacks 5** or **LDPlayer 9** (Windows), or **MuMu** (Mac). Then:

- Set the resolution to **1080×1920 portrait** if the game allows it, or note whatever resolution you use.
- Turn on **ADB** in the emulator settings (BlueStacks: Settings → Advanced → Android Debug Bridge).
- Install Kingshot from the Play Store inside the emulator and log into the linked account.

### 2. ADB + Python

- Install [Android platform-tools](https://developer.android.com/tools/releases/platform-tools) (gives you `adb`), and put it on your PATH.
- Install Python 3.10+.

```bash
git clone <this repo> && cd kingshot-bot
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e .                                        # add [ai] for the Claude fallback: pip install -e ".[ai]"
cp config.example.yaml config.yaml
```

### 3. Connect

```bash
python -m kingshot_bot devices              # should list your emulator, e.g. 127.0.0.1:5555
python -m kingshot_bot find-package king    # prints the game's package name
```

Put both values in `config.yaml` (`device.serial` and `game.package`).

### 4. Capture button images (the main setup work)

The bot only knows a button by a picture of it. With the game open in the emulator:

```bash
python -m kingshot_bot tasks                            # lists which images each task still needs
python -m kingshot_bot capture system/home_anchor       # drag a box around a city-screen icon, press Enter
python -m kingshot_bot capture popups/close_x           # a popup's X button
python -m kingshot_bot capture city/resource_bubble     # a "collect" bubble over a building
python -m kingshot_bot test                             # match scores for every image vs. the current screen
```

See [`templates/README.md`](templates/README.md) for the folder layout and tips. Required to start:

- `system/home_anchor`: something that's always on the city screen
- `system/logged_in_elsewhere` and `system/reconnect`: the kicked-off dialog and its button
- `popups/*`: the X / Later / OK / Cancel buttons you want closed automatically

### 5. Try one task, then run

```bash
python -m kingshot_bot run --task collect_resources --dry-run   # looks and logs, doesn't tap
python -m kingshot_bot run --task collect_resources             # does it once
python -m kingshot_bot run                                      # runs everything on schedule
```

Stop it with Ctrl+C. It remembers when each task last ran (`state.json`).

## Writing tasks

```yaml
tasks:
  daily_tasks:
    every_minutes: 120
    steps:
      - tap: {template: nav/daily_tasks, timeout: 3, required: true}
      - wait: [1.5, 2.5]
      - tap_all: {template: buttons/claim, max: 10}
      - home
```

| Step | What it does |
|---|---|
| `tap: name` | Tap the image if it's on screen. Options: `timeout`, `required`, `threshold`, `region: [x, y, w, h]` (fractions of the screen) |
| `tap_all: {template, max}` | Tap every copy, re-checking the screen after each tap |
| `tap_point: [0.5, 0.9]` | Tap a spot (fractions of width and height) |
| `swipe: {from: [x,y], to: [x,y], ms}` | Swipe |
| `wait: 2` or `wait: [1, 3]` | Pause for a fixed or random time |
| `wait_for: {template, timeout}` | Wait until an image appears |
| `back` / `back: 3` | Press Android back |
| `home` | Go back to the city screen |
| `if_present: {template, then: [...], else: [...]}` | Branch |
| `repeat: {times, steps: [...]}` | Loop |

The tasks in `config.example.yaml` are **starting points**: they were written without access to the live game,
so watch each one with `--task` and adjust steps and waits.

## AI fallback (optional)

Set `ai_fallback.enabled: true` and `ANTHROPIC_API_KEY` in your environment. After two failed tries at getting home,
the bot sends a downscaled screenshot to Claude and asks for one action (tap / back / wait).
Capped at `max_calls_per_hour` (default 10). It costs a small amount per call, billed to your Anthropic account.

## Schedule & behavior

- Only runs during `active_hours` (default 7:00–24:00 local time).
- Plays in sessions (25–45 min) with breaks (5–20 min) between them.
- Task intervals vary by ±15%. Taps land at a random point inside each button, and pauses are random.
- A failed task is retried after 5 minutes. If the game isn't in the foreground, the bot relaunches it.

## Development

```bash
pip install -e ".[dev,ai]"
pytest
```

Tests use a fake device and synthetic screenshots, so they run without an emulator.

| File | Purpose |
|---|---|
| `kingshot_bot/device.py` | ADB wrapper (tap, swipe, screenshot, launch) |
| `kingshot_bot/vision.py` | Template matching, resolution scaling |
| `kingshot_bot/bot.py` | find/tap/wait helpers + recovery (popups, kicked off, relaunch) |
| `kingshot_bot/tasks/routine.py` | YAML step engine |
| `kingshot_bot/scheduler.py` | Timing, sessions/breaks, retries, state |
| `kingshot_bot/ai_fallback.py` | Optional Claude vision fallback |
| `kingshot_bot/cli.py` | Commands |
