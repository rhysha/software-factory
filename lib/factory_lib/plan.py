"""PRD plan model: schema, validation, comment rendering/parsing, issue bodies."""
import base64
import json
import re

PLAN_MARKER = "factory:plan"
META_MARKER = "factory:meta"
MAX_TASKS = 15

PLAN_SCHEMA = {
    "type": "object",
    "required": ["summary", "tasks"],
    "properties": {
        "summary": {"type": "string"},
        "tasks": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["id", "title", "body", "acceptance_criteria", "depends_on", "owner"],
                "properties": {
                    "id": {"type": "string", "description": "short local id like T1"},
                    "title": {"type": "string"},
                    "body": {"type": "string"},
                    "acceptance_criteria": {"type": "array", "items": {"type": "string"}},
                    "depends_on": {"type": "array", "items": {"type": "string"}},
                    "owner": {"type": "string", "description": "GitHub username, exactly one"},
                },
            },
        },
    },
}


def validate_plan(plan: dict) -> None:
    tasks = plan.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("plan has no tasks")
    if len(tasks) > MAX_TASKS:
        raise ValueError(f"too many tasks ({len(tasks)} > {MAX_TASKS})")
    ids = [t.get("id") for t in tasks]
    if len(set(ids)) != len(ids) or not all(ids):
        raise ValueError("task ids must be unique and non-empty")
    for t in tasks:
        if not t.get("title") or not t.get("acceptance_criteria"):
            raise ValueError(f"task {t.get('id')} needs a title and acceptance criteria")
        if not str(t.get("owner", "")).strip():
            raise ValueError(f"task {t['id']} needs exactly one owner")
        for d in t.get("depends_on", []):
            if d not in ids or d == t["id"]:
                raise ValueError(f"task {t['id']} has bad dependency {d!r}")
    topo_order(plan)  # raises on cycles


def topo_order(plan: dict) -> list[dict]:
    """Tasks ordered so dependencies come first. Raises ValueError on a cycle."""
    by_id = {t["id"]: t for t in plan["tasks"]}
    out, state = [], {}

    def visit(i):
        if state.get(i) == 2:
            return
        if state.get(i) == 1:
            raise ValueError("dependency cycle in plan")
        state[i] = 1
        for d in by_id[i].get("depends_on", []):
            visit(d)
        state[i] = 2
        out.append(by_id[i])

    for t in plan["tasks"]:
        visit(t["id"])
    return out


def render_plan_comment(plan: dict) -> str:
    lines = ["## Proposed plan", "", plan["summary"], ""]
    for t in plan["tasks"]:
        dep = ", ".join(t["depends_on"]) or "none"
        lines += [f"### {t['id']}: {t['title']}", f"- **Owner:** @{t['owner']}", f"- **Depends on:** {dep}", "- **Acceptance criteria:**"]
        lines += [f"  - [ ] {c}" for c in t["acceptance_criteria"]]
        lines.append("")
    blob = base64.b64encode(json.dumps(plan, separators=(",", ":")).encode()).decode()
    lines += [
        "---",
        "No issues have been created yet. To approve, add the label `factory:plan-approved` to this issue. "
        "To change the plan, edit the PRD and re-add `factory:prd`.",
        f"<!-- {PLAN_MARKER} {blob} -->",
    ]
    return "\n".join(lines)


def extract_plan(comment_body: str) -> dict | None:
    m = re.search(rf"<!-- {PLAN_MARKER} ([A-Za-z0-9+/=]+) -->", comment_body or "")
    if not m:
        return None
    try:
        return json.loads(base64.b64decode(m.group(1)))
    except ValueError:
        return None


def issue_body(task: dict, prd_number: int, dep_numbers: list[int]) -> str:
    meta = {"prd": prd_number, "depends_on": dep_numbers, "owner": task["owner"]}
    ac = "\n".join(f"- [ ] {c}" for c in task["acceptance_criteria"])
    deps = ", ".join(f"#{n}" for n in dep_numbers) or "none"
    return (f"{task['body']}\n\n## Acceptance criteria\n{ac}\n\n## Dependencies\n{deps}\n\n"
            f"**Owner:** @{task['owner']}  \nPart of PRD #{prd_number}.\n\n<!-- {META_MARKER} {json.dumps(meta)} -->")


def parse_meta(body: str) -> dict:
    m = re.search(rf"<!-- {META_MARKER} (\{{.*?\}}) -->", body or "", re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(1))
    except ValueError:
        return {}
