import numpy as np
import pytest

from tilawah.audio import (NO_MIC_MESSAGE, AudioCapture, AudioCaptureError, AudioWindow, SimulatedCapture,
                           SpeechGate, rms)


def loud(n=4000, a=0.1):
    return np.full(n, a, dtype=np.float32)


def quiet(n=4000):
    return np.zeros(n, dtype=np.float32)


def test_rms():
    assert rms(np.zeros(0, dtype=np.float32)) == 0.0
    assert rms(loud(100, 0.5)) == pytest.approx(0.5)


def test_gate_hangover_keeps_the_short_silence_after_speech():
    g = SpeechGate(0.008, 500, 250)  # 2 hangover frames
    assert not g.is_speech(quiet()) and not g.voiced
    assert g.is_speech(loud()) and g.voiced
    assert g.is_speech(quiet()) and not g.voiced   # hangover 1
    assert g.is_speech(quiet())                    # hangover 2
    assert not g.is_speech(quiet())                # over
    g.is_speech(loud())
    g.reset()
    assert not g.is_speech(quiet())


def test_window_keeps_only_the_latest_frames():
    w = AudioWindow(max_frames=4, frame_ms=250)
    assert w.empty and w.snapshot().size == 0 and w.duration_s == 0
    for i in range(6):
        w.append(np.full(10, i, dtype=np.float32))
    assert w.duration_s == 1.0 and w.snapshot().size == 40
    assert w.snapshot()[0] == 2 and w.snapshot()[-1] == 5   # frames 0 and 1 dropped
    v = w.version
    w.clear()
    assert w.empty and w.version == v + 1


def test_window_trailing_silence():
    w = AudioWindow(24, 250)
    w.append(loud(10), voiced=True)
    assert w.trailing_silence_s == 0
    w.append(quiet(10), voiced=False)
    w.append(quiet(10), voiced=False)
    assert w.trailing_silence_s == 0.5
    w.append(loud(10), voiced=True)
    assert w.trailing_silence_s == 0


def test_window_trim_before():
    w = AudioWindow(24, 250)
    for i in range(8):  # 2.0s total (0.25s per frame)
        w.append(np.full(10, i, dtype=np.float32))
    w.trim_before(0.6, inclusive=False)  # floor(0.6 / 0.25) = 2 frames dropped
    assert w.duration_s == pytest.approx(1.5)
    assert w.snapshot()[0] == 2
    w.trim_before(0.6, inclusive=True)   # ceil(0.6 / 0.25) = 3 frames dropped
    assert w.duration_s == pytest.approx(0.75)
    assert w.snapshot()[0] == 5


def test_simulated_capture_unplug_and_replug():
    c = SimulatedCapture(interval_s=0)
    c.start()
    assert c.get_frame(0.1) is not None and not c.failed()
    c.unplug()
    assert c.failed() and c.get_frame(0.01) is None
    with pytest.raises(AudioCaptureError):
        c.start()
    c.replug()
    c.start()
    assert not c.failed() and c.get_frame(0.1).size == 4000


def test_simulated_capture_without_a_device():
    with pytest.raises(AudioCaptureError) as e:
        SimulatedCapture(no_device=True).start()
    assert str(e.value) == NO_MIC_MESSAGE


def _has_input_device():
    try:
        import sounddevice as sd

        return any(d["max_input_channels"] > 0 for d in sd.query_devices())
    except Exception:
        return False


@pytest.mark.skipif(_has_input_device(), reason="this computer has a microphone")
def test_real_capture_reports_a_missing_microphone_politely():
    cap = AudioCapture()
    with pytest.raises(AudioCaptureError) as e:
        cap.start()
    assert str(e.value) in (NO_MIC_MESSAGE, "The audio library could not be loaded. Please reinstall the application.")
    assert not cap.failed() and cap.get_frame(0.01) is None and cap.level() == 0.0
    cap.stop()  # harmless when nothing is open


def test_real_capture_queue_drops_the_oldest_frame_when_full():
    cap = AudioCapture(queue_size=3)
    for i in range(5):
        cap._callback(np.full((10, 1), i, dtype=np.float32), 10, None, None)
    got = [cap.get_frame(0.01) for _ in range(3)]
    assert [int(g[0]) for g in got] == [2, 3, 4] and cap.get_frame(0.01) is None
    assert cap.level() > 0


def test_real_capture_drain_frames_returns_all_queued_nonblocking():
    cap = AudioCapture(queue_size=10)
    for i in range(4):
        cap._callback(np.full((10, 1), i, dtype=np.float32), 10, None, None)
    drained = cap.drain_frames()
    assert [int(f[0]) for f in drained] == [0, 1, 2, 3]
    assert cap.drain_frames() == []


def test_a_busy_microphone_is_not_reported_as_missing(monkeypatch):
    sd = pytest.importorskip("sounddevice")

    class Boom(sd.PortAudioError):
        pass

    def fake_query(device=None, kind=None):
        if kind == "input":
            return {"max_input_channels": 1}
        return [{"max_input_channels": 1}]

    def bad_stream(*a, **k):
        raise Boom("device busy")

    monkeypatch.setattr(sd, "query_devices", fake_query)
    monkeypatch.setattr(sd, "InputStream", bad_stream)
    from tilawah.audio import MIC_BUSY_MESSAGE

    with pytest.raises(AudioCaptureError) as e:
        AudioCapture().start()
    assert str(e.value) == MIC_BUSY_MESSAGE
