import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from writeback import *

PR = {"number": 7, "mergedAt": "2026-12-14T10:00:00Z"}

def test_org_only_with_label():
    assert target_group("org", ["memory:org"], "o/My.Repo") == "org"
    assert target_group("org", [], "o/My.Repo") == "repo-My-Repo"
    assert target_group("repo", ["memory:org"], "o/r") == "repo-r"

def test_episode_is_timestamped_and_marks_superseded():
    e = build_episode("Use pg", PR, ["Use mysql"], "repo-r")
    assert e["reference_time"] == PR["mergedAt"] and e["group_id"] == "repo-r"
    assert "[2026-12-14]" in e["episode_body"] and '"Use mysql"' in e["episode_body"] and "no longer true" in e["episode_body"]
    assert "supersedes" not in build_episode("x", PR, [], "org")["episode_body"]

def test_group_ids_valid():
    import re
    assert re.fullmatch(r"[A-Za-z0-9_-]+", repo_group("a/b:c.d"))

def test_limit():
    assert len(limit("x" * 100, 10)) < 40
