"""Read-only policy for the brain-reader proxy. Pure functions, no I/O."""
import re

# Graphiti group ids allow only letters, digits, "-" and "_" (no ":").
GROUP_RE = re.compile(r"^(org|repo-[A-Za-z0-9_-]+)$")
MAX_FACTS_CAP = 25
MAX_QUERY_LEN = 500


class PolicyError(ValueError):
    pass


def repo_group(repo_name: str) -> str:
    """'owner/My.Repo' or 'My.Repo' -> 'repo-My-Repo' (valid Graphiti group id)."""
    name = repo_name.rsplit("/", 1)[-1]
    return "repo-" + re.sub(r"[^A-Za-z0-9_-]", "-", name)


def validate_groups(group_ids: list[str]) -> list[str]:
    if not group_ids:
        raise PolicyError("group_ids must not be empty")
    if len(group_ids) > 5:
        raise PolicyError("too many group_ids")
    for g in group_ids:
        if not isinstance(g, str) or not GROUP_RE.match(g):
            raise PolicyError(f"group id not allowed: {g!r}")
    return list(dict.fromkeys(group_ids))


def clamp_max(n: int) -> int:
    return max(1, min(int(n), MAX_FACTS_CAP))


def clean_query(q: str) -> str:
    q = (q or "").strip()
    if not q:
        raise PolicyError("query must not be empty")
    return q[:MAX_QUERY_LEN]


def drop_superseded(facts: list[dict]) -> list[dict]:
    """Hide facts Graphiti has already invalidated (invalid_at set)."""
    return [f for f in facts if not f.get("invalid_at")]
