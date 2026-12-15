"""Starts/reaps one fresh worker container per issue via the docker CLI."""
import json
import re
import subprocess
import time
from datetime import datetime, timezone

from .config import Config

# Secrets are passed by NAME (inherited from the runner's env), never on the command line.
PASS_ENV = ["GH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN"]


def _docker(*args: str, check=True) -> str:
    r = subprocess.run(["docker", *args], capture_output=True, text=True, timeout=120)
    if check and r.returncode != 0:
        raise RuntimeError(f"docker {args[0]} failed: {r.stderr.strip()[:300]}")
    return r.stdout.strip()


def container_name(mode: str, repo: str, n: int) -> str:
    slug = re.sub(r"[^A-Za-z0-9_.-]", "-", repo)
    return f"factory-{mode}-{slug}-{n}-{int(time.time())}"


# ASSUMPTION: 4g memory / 512 pids per worker is enough; tune for your repos.
def run_args(cfg: Config, mode: str, repo: str, n: int) -> list[str]:
    args = ["run", "-d", "--name", container_name(mode, repo, n),
            "--label", "factory=1", "--label", f"factory.repo={repo}", "--label", f"factory.issue={n}",
            "--label", f"factory.mode={mode}",
            "--network", cfg.docker_network,
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--memory", "4g", "--pids-limit", "512",
            "-e", f"FACTORY_MODE={mode}", "-e", f"FACTORY_REPO={repo}", "-e", f"FACTORY_ISSUE={n}",
            "-e", f"BRAIN_URL={cfg.brain_url}", "-e", f"WORKER_TIMEOUT_S={cfg.worker_timeout_s}"]
    for name in PASS_ENV:
        args += ["-e", name]
    return args + [cfg.worker_image]


def spawn(cfg: Config, mode: str, repo: str, n: int) -> str:
    return _docker(*run_args(cfg, mode, repo, n))


def finished(cfg: Config):
    """Yield (repo, issue, exit_code, log_tail) for exited worker containers, removing them.
    Also kills containers that exceeded the timeout."""
    for cid in _docker("ps", "-q", "--filter", "label=factory=1", "--filter", "status=running").split():
        info = json.loads(_docker("inspect", cid))[0]
        started = datetime.fromisoformat(info["State"]["StartedAt"].replace("Z", "+00:00"))
        if (datetime.now(timezone.utc) - started).total_seconds() > cfg.worker_timeout_s + 300:
            _docker("kill", cid, check=False)
    for cid in _docker("ps", "-aq", "--filter", "label=factory=1", "--filter", "status=exited").split():
        info = json.loads(_docker("inspect", cid))[0]
        labels = info["Config"]["Labels"]
        r = subprocess.run(["docker", "logs", "--tail", "40", cid], capture_output=True, text=True)
        logs = (r.stdout + r.stderr).strip()  # tracebacks go to stderr
        yield labels["factory.repo"], int(labels["factory.issue"]), info["State"]["ExitCode"], logs
        _docker("rm", cid, check=False)
