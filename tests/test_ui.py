"""The interface, driven offscreen: both screens, the colours, the lock, the error messages."""

import time
from types import SimpleNamespace

import pytest

pytest.importorskip("PyQt6")
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from tilawah import paths  # noqa: E402
from tilawah.audio import NO_MIC_MESSAGE, SimulatedCapture  # noqa: E402
from tilawah.control import SessionController  # noqa: E402
from tilawah.data import ReferenceRepository, SettingsStore  # noqa: E402
from tilawah.stt import VerseDemoEngine  # noqa: E402
from tilawah.ui.app import build_controller  # noqa: E402
from tilawah.ui.bridge import ControllerBridge  # noqa: E402
from tilawah.ui.main_window import STATUS_READY, MainWindow  # noqa: E402
from tilawah.ui.sound import SoundPlayer  # noqa: E402
from tilawah.ui.verse_view import WordStyle  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def pump(app, cond, timeout=30.0):
    end = time.time() + timeout
    while time.time() < end:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    app.processEvents()
    return cond()


@pytest.fixture
def demo(app, tmp_path):
    args = SimpleNamespace(settings=tmp_path / "s.json", db=None, demo=True)
    bridge = ControllerBridge()
    ctrl = build_controller(args, bridge)
    ctrl.settings.values["hop_s"] = 0.05
    win = MainWindow(ctrl, bridge, SoundPlayer(paths.default_error_sound()))
    win.show()
    ctrl.preload_engine()
    assert pump(app, lambda: ctrl.engine_ready and win.selection.status.text() == STATUS_READY)
    yield win, ctrl, tmp_path
    ctrl.shutdown()
    win.close()


def test_selection_screen(demo):
    win, ctrl, _ = demo
    s = win.selection
    names = [s.surah_box.itemText(i) for i in range(s.surah_box.count())]
    assert [n.split(".")[0] for n in names] == ["1", "55", "114"]
    assert "Al-Fatiha" in names[0] and "Ar-Rahman" in names[1] and "An-Nas" in names[2]
    assert s.start_btn.isEnabled() and not s.resume_btn.isVisible()
    assert (s.from_verse.value(), s.to_verse.value()) == (1, 7)
    s.surah_box.setCurrentIndex(1)
    assert (s.from_verse.maximum(), s.to_verse.value()) == (78, 78)
    s.surah_box.setCurrentIndex(2)
    assert (s.from_verse.maximum(), s.to_verse.value()) == (6, 6)
    s.from_verse.setValue(4)
    assert s.to_verse.minimum() == 4
    req = s.read_choice()
    assert (req.surah_id, req.from_verse, req.to_verse) == (114, 4, 6)


def test_start_is_disabled_until_the_model_is_ready(app, tmp_path):
    class Slow(VerseDemoEngine):
        def load(self):
            time.sleep(0.4)

        @property
        def loaded(self):
            return False

    bridge = ControllerBridge()
    holder = {}
    settings = SettingsStore(tmp_path / "s.json")
    ctrl = SessionController(ReferenceRepository(paths.default_db_path()), settings, Slow(lambda: holder["c"]), bridge,
                             capture_factory=lambda c: SimulatedCapture())
    holder["c"] = ctrl
    win = MainWindow(ctrl, bridge, SoundPlayer(paths.default_error_sound()))
    win.show()
    assert not win.selection.start_btn.isEnabled() and "Loading" in win.selection.status.text()
    ctrl.preload_engine()
    assert pump(app, lambda: win.selection.start_btn.isEnabled())
    assert win.selection.status.text() == STATUS_READY
    ctrl.shutdown()
    win.close()


def test_a_full_session_with_a_mistake(app, demo):
    win, ctrl, tmp = demo
    win.selection.surah_box.setCurrentIndex(0)
    QTest.mouseClick(win.selection.start_btn, Qt.MouseButton.LeftButton)
    assert win.stack.currentWidget() is win.recitation
    vv, banner = win.recitation.verse_view, win.recitation.banner
    assert pump(app, lambda: vv.error_index() is not None)          # the pretend reciter makes a mistake
    assert vv.error_index() == 5
    assert "Mistake: wrong word in this verse." in banner.text() and "Recite the highlighted verse again." in banner.text()
    assert all(vv.style_of(i) == WordStyle.CORRECT for i in range(4))       # verse 1 confirmed
    assert vv.style_of(4) == WordStyle.NEXT and vv.style_of(5) == WordStyle.ERROR
    assert all(vv.style_of(i) == WordStyle.UPCOMING for i in range(8, 29))  # later verses untouched while locked
    assert pump(app, lambda: vv.error_index() is None)               # corrected
    assert pump(app, lambda: "Completed" in banner.text())
    assert all(vv.style_of(i) == WordStyle.CORRECT for i in range(29))
    assert "Well done" in banner.text()
    QTest.mouseClick(win.recitation.back_btn, Qt.MouseButton.LeftButton)
    assert pump(app, lambda: win.stack.currentWidget() is win.selection)
    assert win.selection.resume_btn.isVisible() and win.selection.resume_btn.text() == "Resume: Al-Fatiha 7"


def test_stop_returns_to_selection_and_offers_resume(app, demo):
    win, ctrl, _ = demo
    win.selection.surah_box.setCurrentIndex(1)
    QTest.mouseClick(win.selection.start_btn, Qt.MouseButton.LeftButton)
    vv = win.recitation.verse_view
    assert pump(app, lambda: sum(vv.style_of(i) == WordStyle.CORRECT for i in range(len(vv._words))) >= 25)
    QTest.mouseClick(win.recitation.stop_btn, Qt.MouseButton.LeftButton)
    assert pump(app, lambda: win.stack.currentWidget() is win.selection)
    assert win.selection.resume_btn.isVisible()
    assert win.selection.resume_btn.text().startswith("Resume: Ar-Rahman ")
    req = ctrl.resume_request()
    assert req.surah_id == 55 and req.from_verse >= 2
    QTest.mouseClick(win.selection.resume_btn, Qt.MouseButton.LeftButton)   # resume starts at that verse
    assert win.stack.currentWidget() is win.recitation
    assert pump(app, lambda: len(win.recitation.verse_view._words) > 0)
    assert win.recitation.verse_view._words[0].verse_no == req.from_verse


def test_no_microphone_shows_the_message_on_the_selection_screen(app, tmp_path):
    bridge = ControllerBridge()
    holder = {}
    ctrl = SessionController(ReferenceRepository(paths.default_db_path()), SettingsStore(tmp_path / "s.json"),
                             VerseDemoEngine(lambda: holder["c"]), bridge,
                             capture_factory=lambda c: SimulatedCapture(no_device=True))
    holder["c"] = ctrl
    win = MainWindow(ctrl, bridge, SoundPlayer(paths.default_error_sound()))
    win.show()
    ctrl.preload_engine()
    assert pump(app, lambda: win.selection.start_btn.isEnabled())
    QTest.mouseClick(win.selection.start_btn, Qt.MouseButton.LeftButton)
    assert pump(app, lambda: win.stack.currentWidget() is win.selection and win.selection.error.isVisible())
    assert win.selection.error.text() == NO_MIC_MESSAGE
    ctrl.shutdown()
    win.close()


def test_a_damaged_reference_file_blocks_start(app, tmp_path):
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"garbage")
    bridge = ControllerBridge()
    ctrl = SessionController(ReferenceRepository(bad), SettingsStore(tmp_path / "s.json"),
                             VerseDemoEngine(lambda: None), bridge)
    win = MainWindow(ctrl, bridge, SoundPlayer(paths.default_error_sound()))
    win.show()
    assert not win.selection.start_btn.isEnabled()
    assert "could not be verified" in win.selection.error.text()
    win.close()


def test_verse_view_layout_is_right_to_left_and_inside_the_widget(app, demo):
    win, ctrl, _ = demo
    vv = win.recitation.verse_view
    words = ctrl.repo.load_words(55, 1, 78)
    win.show_recitation()
    win.resize(1024, 640)
    vv.set_words(words)
    app.processEvents()
    rects = [vv.word_rect(i) for i in range(len(words))]
    assert all(r is not None for r in rects)
    assert all(0 <= r.left() and r.right() <= vv.width() for r in rects)
    first_line = [r for r in rects if r.top() == rects[0].top()]
    xs = [r.left() for r in first_line]
    assert xs == sorted(xs, reverse=True) and len(first_line) > 3          # words run from right to left
    for a, b in zip(rects, rects[1:]):                                      # no two words overlap
        assert not a.intersects(b)
    assert vv.minimumHeight() > win.recitation.scroll.viewport().height()   # long surah scrolls


def test_error_underline_colour_is_never_the_only_cue(app, demo):
    win, ctrl, _ = demo
    vv = win.recitation.verse_view
    vv.set_words(ctrl.repo.load_words(1, 1, 1))
    vv.mark_error(2)
    assert vv.style_of(2) == WordStyle.ERROR and vv.style_of(0) == WordStyle.NEXT
    img = vv.grab().toImage()
    r = vv.word_rect(2)
    underline_y = int(r.bottom() - vv.PAD_Y + 2)
    reds = sum(1 for x in range(int(r.left()), int(r.right())) if img.pixelColor(x, underline_y).red() > 150
               and img.pixelColor(x, underline_y).green() < 90)
    assert reds > 10


def test_window_close_stops_the_session_thread(app, demo):
    win, ctrl, _ = demo
    QTest.mouseClick(win.selection.start_btn, Qt.MouseButton.LeftButton)
    assert pump(app, lambda: ctrl.state_name.value in ("LISTENING", "LOCKED"))
    win.close()
    assert ctrl._thread is None or not ctrl._thread.is_alive()


def test_verse_stepper_buttons_step_and_disable_at_the_limits(app, demo):
    win, _, _ = demo
    s = win.selection
    click = lambda b: QTest.mouseClick(b, Qt.MouseButton.LeftButton)  # noqa: E731
    # Al-Fatiha 1..7: nothing before verse 1 on "From", nothing after verse 7 on "To"
    assert (s.from_verse.value(), s.to_verse.value()) == (1, 7)
    assert not s.from_dec.isEnabled() and s.from_inc.isEnabled()
    assert s.to_dec.isEnabled() and not s.to_inc.isEnabled()
    click(s.from_inc)
    click(s.from_inc)
    assert s.from_verse.value() == 3 and s.to_verse.minimum() == 3     # "To" can never go below "From"
    assert s.from_dec.isEnabled() and "5 verses" in s._range_badge.text()
    click(s.to_dec)
    click(s.to_dec)
    click(s.to_dec)
    click(s.to_dec)
    assert s.to_verse.value() == 3 and not s.to_dec.isEnabled()         # stops at the "From" verse
    assert s._range_badge.text() == "1 verse" and s.from_inc.isEnabled()
    click(s.to_inc)
    assert s.to_verse.value() == 4 and s.to_dec.isEnabled()
    s.from_verse.setValue(7)
    assert not s.from_inc.isEnabled() and not s.to_inc.isEnabled()      # both stop at the last verse
    # choosing another surah resets the range and the buttons
    s.surah_box.setCurrentIndex(1)
    assert (s.from_verse.value(), s.to_verse.value()) == (1, 78) and not s.to_inc.isEnabled()
    assert s.read_choice().to_verse == 78


def test_surah_dropdown_lists_every_surah_with_its_verse_count(app, demo):
    win, _, _ = demo
    box = win.selection.surah_box
    assert [box.itemText(i).split("   ·   ")[1] for i in range(box.count())] == ["7 verses", "78 verses", "6 verses"]
    box.showPopup()
    app.processEvents()
    assert box.view().isVisible()
    box.hidePopup()
    app.processEvents()
    assert not box.view().isVisible()


def test_al_fatiha_verse_7_shows_waqf_tah_and_highlights_each_half(app, demo):
    win, ctrl, _ = demo
    vv = win.recitation.verse_view
    words = ctrl.repo.load_words(1, 7, 7)
    vv.set_words(words)
    # First half (words 0..3 ending at عليهم) highlighted; second half (4..8) upcoming
    assert all(vv.style_of(i) == WordStyle.NEXT for i in range(4))
    assert all(vv.style_of(i) == WordStyle.UPCOMING for i in range(4, 9))
    assert ("waqf", None, "ط") in vv._items
    waqf_pos = vv._items.index(("waqf", None, "ط"))
    assert vv._items[waqf_pos - 1][1] == 3  # right after the first عَلَيهِم
    # Confirming the first 4 words moves bold highlight to the second half (4..8)
    for i in range(4):
        vv.mark_correct(i)
    assert all(vv.style_of(i) == WordStyle.CORRECT for i in range(4))
    assert all(vv.style_of(i) == WordStyle.NEXT for i in range(4, 9))
