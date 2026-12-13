"""Per-step timing for the ingest log line."""

from app.pipeline.timing import StageTimer


def test_accumulates_time_per_named_step(monkeypatch):
    clock = iter([0.0, 1.5, 1.5, 4.0, 4.0, 4.5])
    monkeypatch.setattr("app.pipeline.timing.time.monotonic", lambda: next(clock))
    t = StageTimer()
    with t.step("render"):
        pass
    with t.step("save"):
        pass
    with t.step("render"):
        pass
    assert t.seconds("render") == 2.0   # 1.5 + 0.5
    assert t.seconds("save") == 2.5


def test_unknown_step_is_zero():
    assert StageTimer().seconds("ocr") == 0.0


def test_summary_lists_steps_in_first_use_order(monkeypatch):
    clock = iter([0.0, 2.0, 2.0, 3.25])
    monkeypatch.setattr("app.pipeline.timing.time.monotonic", lambda: next(clock))
    t = StageTimer()
    with t.step("render"):
        pass
    with t.step("save"):
        pass
    assert t.summary() == "render 2.00s, save 1.25s"


def test_step_is_recorded_even_when_it_raises(monkeypatch):
    clock = iter([0.0, 7.0])
    monkeypatch.setattr("app.pipeline.timing.time.monotonic", lambda: next(clock))
    t = StageTimer()
    try:
        with t.step("ocr"):
            raise RuntimeError("x")
    except RuntimeError:
        pass
    assert t.seconds("ocr") == 7.0
