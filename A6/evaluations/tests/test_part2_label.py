"""Tests for the labelling: my marks are read right and the numbers are right. No key needed. python evaluations/tests/test_part2_label.py"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))   # the top folder, where a6_setup.py is
import a6_setup                                              # noqa: E402,F401  (finds the other folders)
import part2_label as L                                      # noqa: E402


def test_the_marks_are_read():
    assert L.marks("## 1\n\n**Mark:** Pass\n\n## 2\n\n**Mark:** fail, not sure\n\n## 3\n\n**Mark:** \n") == {1: True, 2: False}


def test_kappa():
    c = L.compare([True] * 18 + [False] * 2, [True] * 20)    # a judge that passes everything catches nothing
    assert c["agreement"] == 0.9 and abs(c["kappa"]) < 1e-9
    assert L.compare([True, False], [True, False])["kappa"] == 1
    c = L.compare([True] * 25 + [False] * 25, [True] * 20 + [False] * 5 + [True] * 10 + [False] * 15)
    assert round(c["agreement"], 2) == 0.7 and round(c["kappa"], 2) == 0.4


def test_only_the_date_question_changed():
    from tasks import TASKS, criterion
    judged = [t["id"] for t in TASKS if "criterion" in t]
    assert [t for t in judged if criterion(t, "v1") != criterion(t, "v2")] == ["T04", "T05"]
    assert "due_date" in criterion("T04", "v2") and "due_date" not in criterion("T04", "v1")


def test_the_sheet_does_not_say_which_reply_is_which():
    rows = L.items()
    text = L.sheet(rows)
    assert len(rows) == 20 and sum(r["changed"] for r in rows) == 2
    assert not any(r["source"] in text for r in rows)


if __name__ == "__main__":
    tests = [f for n, f in list(globals().items()) if n.startswith("test_")]
    for f in tests:
        f()
        print("ok", f.__name__)
    print(f"{len(tests)} passed")
