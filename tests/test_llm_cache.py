"""Phase 10: one content-addressed cache for every model call (approved 2026-12-02).
Same request -> the stored answer, no model call; the cache is committed to git."""
import json

import pytest

from pipeline.llm import cached_runner

REQ = dict(system="sys", user="hello", schema={"type": "object"}, model="m1")


class Fake:
    def __init__(self, answers):
        self.answers, self.calls = list(answers), 0

    def __call__(self, **kw):
        self.calls += 1
        return self.answers.pop(0)


def test_second_identical_call_uses_the_stored_answer(tmp_path):
    fake = Fake([{"a": 1}, {"a": 2}])
    run = cached_runner(fake, tmp_path)
    assert run(**REQ) == {"a": 1} and run(**REQ) == {"a": 1}
    assert fake.calls == 1


@pytest.mark.parametrize("field,value", [("system", "x"), ("user", "x"), ("model", "m2"),
                                         ("schema", {"type": "array"})])
def test_plant_any_change_in_the_request_is_a_new_call(tmp_path, field, value):
    fake = Fake([{"a": 1}, {"a": 2}])
    run = cached_runner(fake, tmp_path)
    run(**REQ)
    assert run(**{**REQ, field: value}) == {"a": 2} and fake.calls == 2


def test_no_answer_is_not_stored(tmp_path):
    """None = the model answered without the format: never cached, the next run asks again."""
    fake = Fake([None, {"a": 1}])
    run = cached_runner(fake, tmp_path)
    assert run(**REQ) is None and run(**REQ) == {"a": 1} and fake.calls == 2


def test_errors_are_not_stored(tmp_path):
    def boom(**kw):
        raise RuntimeError("usage limit")
    with pytest.raises(RuntimeError):
        cached_runner(boom, tmp_path)(**REQ)
    assert not list(tmp_path.rglob("*.json"))


def test_cache_file_is_stable_json_with_the_model(tmp_path):
    run = cached_runner(Fake([{"b": 2, "a": 1}]), tmp_path)
    run(**REQ)
    files = list(tmp_path.rglob("*.json"))
    assert len(files) == 1
    data = json.loads(files[0].read_text(encoding="utf-8"))
    assert data == {"model": "m1", "answer": {"a": 1, "b": 2}}
    assert files[0].read_text(encoding="utf-8").index('"a"') < files[0].read_text().index('"b"')


def test_broken_cache_file_is_asked_again_not_a_crash(tmp_path):
    fake = Fake([{"a": 1}, {"a": 3}])
    run = cached_runner(fake, tmp_path)
    run(**REQ)
    next(tmp_path.rglob("*.json")).write_text("{broken", encoding="utf-8")
    assert run(**REQ) == {"a": 3} and fake.calls == 2


@pytest.mark.parametrize("stored", ["null", "[1, 2]", "\"text\""])
def test_plant_cached_non_object_is_asked_again(tmp_path, stored):
    fake = Fake([{"a": 1}, {"a": 5}])
    run = cached_runner(fake, tmp_path)
    run(**REQ)
    next(tmp_path.rglob("*.json")).write_text('{"model": "m1", "answer": %s}' % stored)
    assert run(**REQ) == {"a": 5}


def test_timeout_does_not_change_the_key(tmp_path):
    fake = Fake([{"a": 1}])
    run = cached_runner(fake, tmp_path)
    run(**REQ, timeout=10)
    assert run(**REQ, timeout=999) == {"a": 1} and fake.calls == 1


def test_no_temp_files_left_behind(tmp_path):
    cached_runner(Fake([{"a": 1}]), tmp_path)(**REQ)
    assert not [p for p in tmp_path.rglob("*") if p.is_file() and p.suffix != ".json"]
