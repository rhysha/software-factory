import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "lib"))
from factory_runner import flow
from factory_runner.config import Config
from factory_runner import spawner
from factory_lib.plan import render_plan_comment, parse_meta


class FakeGH:
    def __init__(self):
        self.issues, self.cm, self.next, self.users = {}, {}, 100, {"alice"}

    def add(self, n, labels, body="", state="OPEN", reason=None, author="bob"):
        self.issues[n] = dict(number=n, labels=list(labels), body=body, state=state, stateReason=reason, author=author, title=f"i{n}")

    def issues_with_label(self, repo, l): return [dict(i) for i in self.issues.values() if l in i["labels"] and i["state"] == "OPEN"]
    def issue(self, repo, n): return dict(self.issues[n])
    def comments(self, repo, n): return [{"body": b} for b in self.cm.get(n, [])]
    def add_label(self, repo, n, l): self.issues[n]["labels"].append(l) if l not in self.issues[n]["labels"] else None
    def remove_label(self, repo, n, l): self.issues[n]["labels"] = [x for x in self.issues[n]["labels"] if x != l]
    def comment(self, repo, n, b): self.cm.setdefault(n, []).append(b)
    def user_exists(self, u): return u in self.users
    def create_issue(self, repo, title, body, labels, assignee):
        self.next += 1; self.add(self.next, labels, body); self.issues[self.next]["assignee"] = assignee; return self.next


def plan():
    t = lambda i, d, o: dict(id=i, title=i, body="b", acceptance_criteria=["ok"], depends_on=d, owner=o)
    return {"summary": "s", "tasks": [t("T2", ["T1"], "ghost"), t("T1", [], "alice")]}


def test_approval_creates_issues_in_order_with_owner_fallback():
    g = FakeGH(); g.add(1, [flow.APPROVED, flow.PLAN_POSTED], author="bob"); g.cm[1] = [render_plan_comment(plan())]
    assert flow.create_issues_for_approved(g, "o/r") == [101, 102]
    assert g.issues[101]["assignee"] == "alice" and g.issues[102]["assignee"] == "bob"   # ghost -> PRD author
    assert parse_meta(g.issues[102]["body"])["depends_on"] == [101]
    assert flow.PLANNED in g.issues[1]["labels"] and flow.APPROVED not in g.issues[1]["labels"]
    assert flow.READY not in g.issues[101]["labels"] and flow.BACKLOG in g.issues[101]["labels"]


def test_approval_without_plan_fails_visibly():
    g = FakeGH(); g.add(1, [flow.APPROVED])
    assert flow.create_issues_for_approved(g, "o/r") == []
    assert flow.FAILED in g.issues[1]["labels"] and g.cm[1]


def test_promote_only_when_deps_completed():
    g = FakeGH()
    g.add(10, [], state="OPEN"); g.add(11, [], state="CLOSED", reason="NOT_PLANNED"); g.add(12, [], state="CLOSED", reason="COMPLETED")
    meta = lambda d: f'<!-- factory:meta {{"depends_on": {d}}} -->'
    g.add(20, [flow.BACKLOG], meta([10])); g.add(21, [flow.BACKLOG], meta([11])); g.add(22, [flow.BACKLOG], meta([12])); g.add(23, [flow.BACKLOG], meta([]))
    assert sorted(flow.promote_ready(g, "o/r")) == [22, 23]
    assert flow.READY in g.issues[22]["labels"] and flow.READY not in g.issues[20]["labels"]


def test_dispatch_respects_cap():
    g = FakeGH(); calls = []
    g.add(1, [flow.READY]); g.add(2, [flow.READY]); g.add(3, [flow.PRD])
    assert flow.dispatch(g, "o/r", lambda *a: calls.append(a), 1) == [("plan", 3)]   # PRD planning first
    assert flow.dispatch(g, "o/r", lambda *a: calls.append(a), 1) == []              # cap reached (planning active)
    assert flow.dispatch(g, "o/r", lambda *a: calls.append(a), 2) == [("build", 1)]  # lowest number first, 1 slot left
    assert flow.RUNNING in g.issues[1]["labels"] and flow.READY not in g.issues[1]["labels"]


def test_dispatch_spawn_failure_marks_failed():
    g = FakeGH(); g.add(1, [flow.READY])
    def boom(*a): raise RuntimeError("no docker")
    assert flow.dispatch(g, "o/r", boom, 1) == []
    assert flow.FAILED in g.issues[1]["labels"] and flow.RUNNING not in g.issues[1]["labels"]


def test_reap():
    g = FakeGH(); g.add(1, [flow.RUNNING]); g.add(2, [flow.REVIEW])
    flow.reap(g, "o/r", 2, 0, "")                      # healthy: untouched
    assert g.issues[2]["labels"] == [flow.REVIEW]
    flow.reap(g, "o/r", 1, 137, "oom")                 # crashed
    assert g.issues[1]["labels"] == [flow.FAILED] and "137" in g.cm[1][0]


def test_run_args_no_secret_values_and_hardened():
    a = spawner.run_args(Config(), "build", "o/r", 5)
    assert "GH_TOKEN" in a and not any("=" in x and x.startswith(("GH_TOKEN", "CLAUDE")) for x in a)
    assert "--cap-drop" in a and "no-new-privileges" in a and a[-1] == "factory-worker:local"
