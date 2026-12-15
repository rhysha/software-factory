import os
import sys

from . import build, planmode


def main() -> int:
    mode, repo, n = os.environ["FACTORY_MODE"], os.environ["FACTORY_REPO"], int(os.environ["FACTORY_ISSUE"])
    token = os.environ["GH_TOKEN"]
    url = os.environ.get("BRAIN_URL", "http://brain-reader:8080/mcp/")
    timeout = int(os.environ.get("WORKER_TIMEOUT_S", "3600"))
    fn = {"plan": planmode.run, "build": build.run}[mode]
    return fn(repo, n, url, token, timeout)


if __name__ == "__main__":
    sys.exit(main())
