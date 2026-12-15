import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import pytest
from factory_lib.plan import *

def T(i, deps=(), owner="al", ac=("works",)):
    return {"id": i, "title": i, "body": "b", "acceptance_criteria": list(ac), "depends_on": list(deps), "owner": owner}

def P(*t): return {"summary": "s", "tasks": list(t)}

def test_valid_and_order():
    p = P(T("T2", ["T1"]), T("T1"))
    validate_plan(p)
    assert [t["id"] for t in topo_order(p)] == ["T1", "T2"]

@pytest.mark.parametrize("plan", [
    P(), P(T("A"), T("A")), P(T("A", ["B"])), P(T("A", ["A"])),
    P(T("A", ["B"]), T("B", ["A"])), P(T("A", ac=())), P(T("A", owner=" ")),
    P(*[T(f"T{i}") for i in range(16)]),
])
def test_invalid(plan):
    with pytest.raises(ValueError):
        validate_plan(plan)

def test_comment_roundtrip():
    p = P(T("T1"), T("T2", ["T1"]))
    c = render_plan_comment(p)
    assert "factory:plan-approved" in c and extract_plan(c) == p
    assert extract_plan("nothing") is None
    assert extract_plan("<!-- factory:plan !!! -->") is None

def test_issue_meta_roundtrip():
    b = issue_body(T("T1"), 7, [3, 4])
    assert parse_meta(b) == {"prd": 7, "depends_on": [3, 4], "owner": "al"}
    assert "- [ ] works" in b
    assert parse_meta("") == {} and parse_meta("<!-- factory:meta {bad -->") == {}
