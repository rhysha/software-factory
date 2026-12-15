import json, subprocess, sys, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "worker")); sys.path.insert(0, str(ROOT / "lib"))
from factory_worker import risk, checks, brain, claude_run, gitops, build


def test_risk_levels():
    assert risk.score([(5, 1, "src/a.py"), (10, 0, "tests/test_a.py")])["level"] == "low"
    r = risk.score([(200, 0, ".github/workflows/x.yml"), (300, 10, "src/auth/login.py")])
    assert r["level"] == "high" and "CI workflow changed" in r["reasons"] and "no test files changed" in r["reasons"]
    assert risk.score([])["score"] == 0


def test_numstat_binary():
    assert risk.parse_numstat("-\t-\timg.png\n3\t1\ta.py") == [(0, 0, "img.png"), (3, 1, "a.py")]


def test_detect_commands(tmp_path):
    assert checks.detect_commands(tmp_path) == {"test": None, "lint": None}
    (tmp_path / "package.json").write_text('{"scripts":{"test":"x","lint":"y"}}')
    assert checks.detect_commands(tmp_path) == {"test": "npm test --silent", "lint": "npm run lint --silent"}
    (tmp_path / ".factory.json").write_text('{"test":"make t"}')
    assert checks.detect_commands(tmp_path) == {"test": "make t", "lint": None}


def test_checks_run(tmp_path):
    assert checks.run("exit 3", tmp_path)[0] == 3
    assert checks.run("sleep 5", tmp_path, timeout=1)[0] == 124


def test_brain_group_and_format():
    assert brain.repo_group("acme/my.repo:x") == "repo-my-repo-x"
    assert brain.format_facts([{"fact": "uses pg", "valid_at": "2026-01-02T00:00:00Z"}, {}]) == "- uses pg  (as of 2026-01-02)"


def test_brain_unreachable_is_soft():
    assert "brain unavailable" in brain.fetch("http://127.0.0.1:9/mcp/", "o/r", "q")


def test_claude_cmd_flags():
    c = claude_run.build_cmd(pathlib.Path("/m.json"), "build", 5)
    assert "--strict-mcp-config" in c and "--bare" not in c and c[c.index("--mcp-config") + 1] == "/m.json"
    assert "Bash(git push*)" in c[c.index("--disallowedTools"):]
    p = claude_run.build_cmd(pathlib.Path("/m.json"), "plan", 5, {"type": "object"})
    assert p[p.index("--tools") + 1] == "Read,Glob,Grep" and "--json-schema" in p and "Edit" not in p


def test_claude_env_drops_github_token(monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "x"); monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "y")
    e = claude_run.clean_env()
    assert "GH_TOKEN" not in e and e["CLAUDE_CODE_OAUTH_TOKEN"] == "y"


def test_git_token_never_in_remote(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    assert gitops.auth_header("tok").startswith("Authorization: basic ")
    try:
        gitops.git("clone", "https://127.0.0.1:9/x.git", str(tmp_path / "c"), token="SECRETTOK")
    except RuntimeError as e:
        assert "SECRETTOK" not in str(e)


def test_prompt_includes_failure():
    p = build.build_prompt({"number": 1, "title": "t", "body": "AC"}, "- fact", "boom")
    assert "- fact" in p and "boom" in p and "#1" in p
