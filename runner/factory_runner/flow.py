"""Issue-state machine. All GitHub access goes through the `gh` object (fakeable)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib"))
from factory_lib.plan import extract_plan, issue_body, parse_meta, topo_order, validate_plan  # noqa: E402

PRD, PLANNING, PLAN_POSTED = "factory:prd", "factory:planning", "factory:plan-posted"
APPROVED, PLANNED = "factory:plan-approved", "factory:planned"
BACKLOG, READY, RUNNING = "factory:backlog", "factory:ready", "factory:running"
REVIEW, FAILED = "factory:review", "factory:failed"
ALL_LABELS = {PRD: "5319e7", PLANNING: "fbca04", PLAN_POSTED: "0e8a16", APPROVED: "0e8a16", PLANNED: "c5def5",
              BACKLOG: "ededed", READY: "1d76db", RUNNING: "fbca04", REVIEW: "0e8a16", FAILED: "b60205",
              "memory:org": "bfd4f2"}


def active_count(gh, repo) -> int:
    n = {i["number"] for l in (RUNNING, PLANNING) for i in gh.issues_with_label(repo, l)}
    return len(n)


def create_issues_for_approved(gh, repo: str) -> list[int]:
    """Human added factory:plan-approved -> create the issues (labeled backlog)."""
    created = []
    for prd in gh.issues_with_label(repo, APPROVED):
        n = prd["number"]
        if PLANNED in prd["labels"]:
            gh.remove_label(repo, n, APPROVED)
            continue
        # ASSUMPTION: partial failure while creating issues is reported, not auto-resumed (avoids duplicates).
        plan = next((p for c in reversed(gh.comments(repo, n)) if (p := extract_plan(c.get("body", "")))), None)
        try:
            if plan is None:
                raise ValueError("no plan comment found on this issue")
            validate_plan(plan)
            numbers: dict[str, int] = {}
            for t in topo_order(plan):
                owner = t["owner"].lstrip("@")
                if not gh.user_exists(owner):      # fall back to the PRD issue's author
                    owner = prd["author"]
                body = issue_body({**t, "owner": owner}, n, [numbers[d] for d in t["depends_on"]])
                numbers[t["id"]] = gh.create_issue(repo, f"{t['title']}", body, [BACKLOG], owner)
                created.append(numbers[t["id"]])
        except Exception as e:  # noqa: BLE001 - report to the human, don't loop
            gh.comment(repo, n, f"Could not create issues from the plan: `{e}`. Issues created before the error: "
                                f"{', '.join('#%d' % x for x in created) or 'none'}. Fix and re-add the label.")
            gh.remove_label(repo, n, APPROVED)
            gh.add_label(repo, n, FAILED)
            continue
        gh.comment(repo, n, "Created issues: " + ", ".join(f"#{x}" for x in numbers.values())
                   + ". They become `factory:ready` once their dependencies are merged.")
        gh.remove_label(repo, n, APPROVED)
        gh.remove_label(repo, n, PLAN_POSTED)
        gh.add_label(repo, n, PLANNED)
    return created


def dep_merged(gh, repo: str, n: int) -> bool:
    i = gh.issue(repo, n)
    return i["state"] == "CLOSED" and (i.get("stateReason") or "").upper() == "COMPLETED"


def promote_ready(gh, repo: str) -> list[int]:
    """backlog -> ready, only when every dependency issue is closed as completed (its PR merged)."""
    out = []
    for i in gh.issues_with_label(repo, BACKLOG):
        deps = parse_meta(i["body"]).get("depends_on", [])
        if all(dep_merged(gh, repo, d) for d in deps):
            gh.add_label(repo, i["number"], READY)
            gh.remove_label(repo, i["number"], BACKLOG)
            out.append(i["number"])
    return out


def dispatch(gh, repo: str, spawn, max_active: int) -> list[tuple[str, int]]:
    """Start PRD planning and ready issues while under the per-repo cap. spawn(mode, repo, n)."""
    started = []
    slots = max_active - active_count(gh, repo)
    queue = [("plan", i) for i in gh.issues_with_label(repo, PRD)] + \
            [("build", i) for i in sorted(gh.issues_with_label(repo, READY), key=lambda x: x["number"])]
    for mode, i in queue:
        if slots <= 0:
            break
        n = i["number"]
        gh.add_label(repo, n, PLANNING if mode == "plan" else RUNNING)
        gh.remove_label(repo, n, PRD if mode == "plan" else READY)
        try:
            spawn(mode, repo, n)
        except Exception as e:  # noqa: BLE001
            gh.comment(repo, n, f"Factory could not start the worker: `{e}`")
            gh.remove_label(repo, n, PLANNING if mode == "plan" else RUNNING)
            gh.add_label(repo, n, FAILED)
            continue
        slots -= 1
        started.append((mode, n))
    return started


def reap(gh, repo: str, number: int, exit_code: int, log_tail: str) -> None:
    """A worker container exited. If it died without moving the labels, mark failed."""
    labels = gh.issue(repo, number)["labels"]
    if exit_code == 0 and (REVIEW in labels or FAILED in labels or PLAN_POSTED in labels):
        return
    if RUNNING in labels or PLANNING in labels:
        gh.comment(repo, number, f"Worker exited with code {exit_code} without finishing.\n\n```\n{log_tail[-1500:]}\n```")
        for l in (RUNNING, PLANNING):
            if l in labels:
                gh.remove_label(repo, number, l)
        gh.add_label(repo, number, FAILED)
