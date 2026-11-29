import cv2

from conftest import blank_screen, make_icon, paste
from kingshot_bot import vision
from kingshot_bot.device import parse_focused_package
from kingshot_bot.humanize import jitter_point


def gray(i):
    return cv2.cvtColor(i, cv2.COLOR_BGR2GRAY)


def test_find_locates_icon():
    scr, icon = blank_screen(), make_icon(1)
    paste(scr, icon, 100, 200)
    m = vision.find(scr, gray(icon), "a")
    assert m and (m.x, m.y) == (100, 200) and m.score > 0.99
    assert m.center == (120, 220)


def test_find_returns_none_when_absent():
    assert vision.find(blank_screen(), gray(make_icon(1))) is None


def test_region_limits_search():
    scr, icon = blank_screen(), make_icon(2)
    paste(scr, icon, 100, 800)
    assert vision.find(scr, gray(icon), region=(0, 0, 1, 0.5)) is None
    m = vision.find(scr, gray(icon), region=(0, 0.5, 1, 0.5))
    assert m and (m.x, m.y) == (100, 800)


def test_find_all_non_overlapping():
    scr, icon = blank_screen(), make_icon(3)
    for x, y in [(10, 10), (200, 300), (400, 700)]:
        paste(scr, icon, x, y)
    ms = vision.find_all(scr, gray(icon))
    assert sorted((m.x, m.y) for m in ms) == [(10, 10), (200, 300), (400, 700)]


def test_library_rescales(tmp_path):
    icon = make_icon(4, size=80)
    cv2.imwrite(str(tmp_path / "x.png"), icon)
    lib = vision.TemplateLibrary(tmp_path, reference_width=1080)
    assert lib.get("x", 540).shape == (40, 40)
    assert lib.names() == ["x"]
    # screen at half resolution still matches the rescaled template
    scr = blank_screen(540, 960)
    paste(scr, cv2.resize(icon, (40, 40), interpolation=cv2.INTER_AREA), 50, 60)
    assert vision.find(scr, lib.get("x", 540), threshold=0.9)


def test_jitter_stays_inside_box(rng):
    m = vision.Match("a", 100, 100, 40, 20, 1.0)
    for _ in range(500):
        x, y = jitter_point(m, rng=rng)
        assert 100 <= x <= 140 and 100 <= y <= 120


def test_parse_focused_package():
    out = "  mCurrentFocus=Window{1a2b u0 com.example.game/com.unity3d.player.UnityPlayerActivity}"
    assert parse_focused_package(out) == "com.example.game"
    assert parse_focused_package("mCurrentFocus=null") is None
