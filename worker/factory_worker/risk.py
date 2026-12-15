"""Diff risk score 0-100 from `git diff --numstat` rows. Pure."""
import re

SENSITIVE = [
    (r"(^|/)\.github/workflows/", 25, "CI workflow changed"),
    (r"(^|/)(Dockerfile|docker-compose[^/]*\.ya?ml)$", 15, "container/deploy config changed"),
    (r"(^|/)(auth|security|crypto|payment|billing|secrets?)[^/]*", 20, "auth/security/payment path"),
    (r"(^|/)(migrations?|schema)[^/]*", 15, "database migration/schema"),
    (r"(^|/)(package-lock\.json|yarn\.lock|poetry\.lock|requirements[^/]*\.txt|go\.sum|Cargo\.lock|pnpm-lock\.yaml)$", 10, "dependency set changed"),
    (r"(^|/)\.env", 30, "env file touched"),
]
TEST_RE = re.compile(r"(^|/)(tests?|__tests__|spec)/|(_test|\.test|\.spec)\.[a-z]+$")


def score(rows: list[tuple[int, int, str]]) -> dict:
    """rows: (added, deleted, path). Returns {score, level, reasons}."""
    reasons, s = [], 0
    changed = sum(a + d for a, d, _ in rows)
    s += min(30, changed // 20)                       # size: 20 lines = 1 point, cap 30
    if changed > 300:
        reasons.append(f"large diff ({changed} lines)")
    if len(rows) > 15:
        s += 10
        reasons.append(f"many files ({len(rows)})")
    for pat, pts, why in SENSITIVE:
        if any(re.search(pat, p) for _, _, p in rows):
            s += pts
            reasons.append(why)
    src = [r for r in rows if not TEST_RE.search(r[2])]
    if src and not any(TEST_RE.search(r[2]) for r in rows):
        s += 10
        reasons.append("no test files changed")
    if any(d > 0 and a == 0 and TEST_RE.search(p) and d > 20 for a, d, p in rows):
        s += 15
        reasons.append("tests deleted")
    s = min(100, s)
    return {"score": s, "level": "high" if s >= 60 else "medium" if s >= 30 else "low", "reasons": reasons}


def parse_numstat(text: str) -> list[tuple[int, int, str]]:
    rows = []
    for line in text.splitlines():
        parts = line.split("\t", 2)
        if len(parts) == 3:
            a, d, p = parts
            rows.append((int(a) if a.isdigit() else 0, int(d) if d.isdigit() else 0, p))  # '-' = binary
    return rows
