import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import pytest
from policy import *


def test_repo_group_sanitizes():
    assert repo_group("acme/My.Repo") == "repo-My-Repo"
    assert ":" not in repo_group("a:b")


@pytest.mark.parametrize("g", ["org", "repo-x", "repo-a_b-1"])
def test_valid(g):
    assert validate_groups([g]) == [g]


@pytest.mark.parametrize("g", ["repo:x", "main", "", "repo-", "org2", "repo-a b", "../x"])
def test_invalid(g):
    with pytest.raises(PolicyError):
        validate_groups([g])


def test_empty_and_dedupe():
    with pytest.raises(PolicyError):
        validate_groups([])
    assert validate_groups(["org", "org"]) == ["org"]


def test_clamp_and_query():
    assert clamp_max(10_000) == MAX_FACTS_CAP and clamp_max(0) == 1
    with pytest.raises(PolicyError):
        clean_query("   ")
    assert len(clean_query("x" * 9999)) == MAX_QUERY_LEN


def test_drop_superseded():
    assert drop_superseded([{"fact": "a", "invalid_at": None}, {"fact": "b", "invalid_at": "2026-01-01"}]) == [{"fact": "a", "invalid_at": None}]
