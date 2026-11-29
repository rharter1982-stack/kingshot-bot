"""Thin wrapper around `adb` for driving an Android emulator or phone."""

from __future__ import annotations

import logging
import re
import subprocess

import cv2
import numpy as np

log = logging.getLogger(__name__)


class DeviceError(RuntimeError):
    pass


class AdbDevice:
    """Sends taps/swipes/keys and grabs screenshots over ADB."""

    def __init__(self, serial: str | None = None, adb_path: str = "adb", dry_run: bool = False):
        self.serial = serial
        self.adb_path = adb_path
        self.dry_run = dry_run

    # -- low level ---------------------------------------------------------

    def _cmd(self, *args: str) -> list[str]:
        cmd = [self.adb_path]
        if self.serial:
            cmd += ["-s", self.serial]
        return cmd + list(args)

    def _raw(self, cmd: list[str], timeout: float = 15) -> subprocess.CompletedProcess:
        try:
            return subprocess.run(cmd, capture_output=True, timeout=timeout)
        except FileNotFoundError as e:
            raise DeviceError(f"adb not found at '{self.adb_path}'. Install Android platform-tools.") from e
        except subprocess.TimeoutExpired as e:
            raise DeviceError(f"adb timed out: {' '.join(cmd)}") from e

    def _run(self, *args: str, timeout: float = 30) -> bytes:
        proc = self._raw(self._cmd(*args), timeout=timeout)
        if proc.returncode != 0:
            raise DeviceError(f"adb failed ({proc.returncode}): {proc.stderr.decode(errors='replace').strip()}")
        return proc.stdout

    def shell(self, command: str, timeout: float = 30) -> str:
        return self._run("shell", command, timeout=timeout).decode(errors="replace")

    def _input(self, command: str) -> None:
        if self.dry_run:
            log.info("[dry-run] input %s", command)
            return
        self.shell(f"input {command}")

    # -- connection --------------------------------------------------------

    def connect(self) -> None:
        """For network serials like 127.0.0.1:5555 (most emulators), run `adb connect`."""
        if self.serial and ":" in self.serial:
            out = self._raw([self.adb_path, "connect", self.serial])
            log.info("adb connect: %s", out.stdout.decode(errors="replace").strip())

    def list_devices(self) -> list[str]:
        out = self._raw([self.adb_path, "devices"]).stdout.decode()
        return [line.split()[0] for line in out.splitlines()[1:] if line.strip().endswith("device")]

    # -- screen ------------------------------------------------------------

    def screenshot(self) -> np.ndarray:
        """Return the current screen as a BGR numpy array."""
        data = self._run("exec-out", "screencap", "-p", timeout=20)
        img = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise DeviceError("Could not decode screenshot (is the screen on / emulator running?)")
        return img

    def tap(self, x: int, y: int) -> None:
        self._input(f"tap {int(x)} {int(y)}")

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 300) -> None:
        self._input(f"swipe {int(x1)} {int(y1)} {int(x2)} {int(y2)} {int(duration_ms)}")

    def back(self) -> None:
        self._input("keyevent 4")

    # -- apps --------------------------------------------------------------

    def start_app(self, package: str) -> None:
        if self.dry_run:
            log.info("[dry-run] start %s", package)
            return
        self.shell(f"monkey -p {package} -c android.intent.category.LAUNCHER 1")

    def stop_app(self, package: str) -> None:
        if self.dry_run:
            log.info("[dry-run] stop %s", package)
            return
        self.shell(f"am force-stop {package}")

    def current_package(self) -> str | None:
        out = self.shell("dumpsys window | grep -E 'mCurrentFocus|mFocusedApp'")
        return parse_focused_package(out)

    def find_packages(self, needle: str) -> list[str]:
        out = self.shell("pm list packages")
        pkgs = [line.removeprefix("package:").strip() for line in out.splitlines()]
        return [p for p in pkgs if needle.lower() in p.lower()]


_FOCUS_RE = re.compile(r"\s([a-zA-Z0-9_.]+)/[a-zA-Z0-9_.$]+")


def parse_focused_package(dumpsys_output: str) -> str | None:
    m = _FOCUS_RE.search(dumpsys_output)
    return m.group(1) if m else None
