"""Command line: python -m kingshot_bot <command>"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import cv2

from . import vision
from .bot import Bot
from .config import load_config
from .device import AdbDevice, DeviceError


def _device(cfg, dry_run=False) -> AdbDevice:
    d = AdbDevice(cfg["device"]["serial"], cfg["device"]["adb_path"], dry_run=dry_run)
    d.connect()
    return d


def cmd_devices(cfg, args):
    devs = AdbDevice(adb_path=cfg["device"]["adb_path"]).list_devices()
    print("\n".join(devs) if devs else "No devices. Is the emulator running with ADB enabled?")


def cmd_find_package(cfg, args):
    for p in _device(cfg).find_packages(args.needle):
        print(p)


def cmd_screenshot(cfg, args):
    img = _device(cfg).screenshot()
    cv2.imwrite(args.output, img)
    print(f"saved {args.output} ({img.shape[1]}x{img.shape[0]})")


def cmd_capture(cfg, args):
    """Crop a template from a live screenshot (or a saved one with --from)."""
    img = cv2.imread(args.source) if args.source else _device(cfg).screenshot()
    if img is None:
        sys.exit(f"could not read {args.source}")
    if args.box:
        x, y, w, h = (int(v) for v in args.box.split(","))
    else:
        # GUI: drag a box, press Enter/Space. Needs a desktop (not headless OpenCV).
        x, y, w, h = cv2.selectROI("drag a box around the button, then press Enter", img, showCrosshair=False)
        cv2.destroyAllWindows()
    if w == 0 or h == 0:
        sys.exit("no box selected")
    out = Path(cfg["vision"]["templates_dir"]) / f"{args.name}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), img[y:y + h, x:x + w])
    if img.shape[1] != cfg["vision"]["reference_width"]:
        print(f"warning: screen width {img.shape[1]} != vision.reference_width "
              f"{cfg['vision']['reference_width']}; update config.yaml")
    print(f"saved {out}")


def cmd_test(cfg, args):
    """Show how well a template matches the current screen."""
    img = cv2.imread(args.source) if args.source else _device(cfg).screenshot()
    lib = vision.TemplateLibrary(cfg["vision"]["templates_dir"], cfg["vision"]["reference_width"])
    names = [args.name] if args.name else lib.names()
    thr = cfg["vision"]["threshold"]
    annotated = img.copy()
    for name in names:
        tpl = lib.get(name, img.shape[1])
        score, (x, y) = vision.best_score(img, tpl)
        hit = score >= thr
        print(f"{'MATCH' if hit else '  -  '}  {score:.3f}  {name}  at {x},{y}")
        if hit:
            h, w = tpl.shape[:2]
            cv2.rectangle(annotated, (x, y), (x + w, y + h), (0, 255, 0), 3)
            cv2.putText(annotated, name, (x, max(20, y - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
    if args.output:
        cv2.imwrite(args.output, annotated)
        print(f"annotated image: {args.output}")


def cmd_tap(cfg, args):
    _device(cfg).tap(args.x, args.y)


def _build(cfg, dry_run: bool):
    from .tasks import tasks_from_config

    ai = None
    if cfg["ai_fallback"]["enabled"]:
        from .ai_fallback import AiFallback

        a = cfg["ai_fallback"]
        ai = AiFallback(a["model"], a["effort"], a["max_calls_per_hour"])
    bot = Bot(_device(cfg, dry_run), cfg, ai=ai)
    return bot, tasks_from_config(cfg)


def cmd_run(cfg, args):
    from .scheduler import Scheduler

    bot, tasks = _build(cfg, args.dry_run)
    if args.task:
        match = [t for t in tasks if t.name == args.task]
        if not match:
            sys.exit(f"no task named {args.task}; have: {', '.join(t.name for t in tasks)}")
        bot.ready()
        match[0].run(bot)
        bot.go_home()
        print(f"{args.task}: done")
        return
    Scheduler(bot, tasks, cfg).run_forever()


def cmd_tasks(cfg, args):
    from .tasks import tasks_from_config

    lib = vision.TemplateLibrary(cfg["vision"]["templates_dir"])
    for t in tasks_from_config(cfg):
        missing = sorted({n for n in _templates_in(t.steps) if not lib.has(n)})
        flag = "" if t.enabled else " (disabled)"
        print(f"{t.name}{flag}: every {t.interval_minutes:g} min")
        if missing:
            print(f"    missing templates: {', '.join(missing)}")


def _templates_in(steps):
    for step in steps or []:
        if isinstance(step, dict):
            for kind, arg in step.items():
                if isinstance(arg, str) and kind in ("tap", "tap_all", "wait_for"):
                    yield arg
                elif isinstance(arg, dict):
                    if "template" in arg:
                        yield arg["template"]
                    for key in ("then", "else", "steps"):
                        yield from _templates_in(arg.get(key))


def main(argv=None):
    p = argparse.ArgumentParser(prog="kingshot_bot")
    p.add_argument("-c", "--config", default="config.yaml")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("devices", help="list connected ADB devices").set_defaults(fn=cmd_devices)

    s = sub.add_parser("find-package", help="search installed app package names")
    s.add_argument("needle")
    s.set_defaults(fn=cmd_find_package)

    s = sub.add_parser("screenshot", help="save a screenshot")
    s.add_argument("-o", "--output", default="screen.png")
    s.set_defaults(fn=cmd_screenshot)

    s = sub.add_parser("capture", help="crop a new template image")
    s.add_argument("name", help="e.g. popups/close_x or city/resource_bubble")
    s.add_argument("--box", help="x,y,w,h instead of the GUI picker")
    s.add_argument("--from", dest="source", help="crop from a saved screenshot instead of the device")
    s.set_defaults(fn=cmd_capture)

    s = sub.add_parser("test", help="check template match scores against the screen")
    s.add_argument("name", nargs="?")
    s.add_argument("--from", dest="source")
    s.add_argument("-o", "--output", help="save an annotated image")
    s.set_defaults(fn=cmd_test)

    s = sub.add_parser("tap", help="tap a pixel")
    s.add_argument("x", type=int)
    s.add_argument("y", type=int)
    s.set_defaults(fn=cmd_tap)

    s = sub.add_parser("run", help="run the bot")
    s.add_argument("--task", help="run one task once and exit")
    s.add_argument("--dry-run", action="store_true", help="look but don't tap")
    s.set_defaults(fn=cmd_run)

    sub.add_parser("tasks", help="list tasks and missing templates").set_defaults(fn=cmd_tasks)

    args = p.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s", datefmt="%H:%M:%S")
    try:
        args.fn(load_config(args.config), args)
    except DeviceError as e:
        sys.exit(f"error: {e}")


if __name__ == "__main__":
    main()
