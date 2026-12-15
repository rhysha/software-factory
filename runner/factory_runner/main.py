import logging
import sys
import time

from . import flow, spawner
from .config import Config
from .gh import GH

log = logging.getLogger("factory")


def tick(cfg: Config, gh: GH) -> None:
    for repo, n, code, tail in spawner.finished(cfg):
        try:
            flow.reap(gh, repo, n, code, tail)
        except Exception:  # noqa: BLE001
            log.exception("reap %s#%s", repo, n)
    for repo in cfg.repos:
        try:
            flow.create_issues_for_approved(gh, repo)
            flow.promote_ready(gh, repo)
            flow.dispatch(gh, repo, lambda m, r, n: spawner.spawn(cfg, m, r, n), cfg.max_active_per_repo)
        except Exception:  # noqa: BLE001 - one bad repo must not stop the loop
            log.exception("tick failed for %s", repo)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = Config.from_env()
    if not cfg.repos:
        log.error("FACTORY_REPOS is empty (comma-separated owner/name list)")
        return 2
    gh = GH()
    log.info("factory-runner up: repos=%s max_active_per_repo=%d", cfg.repos, cfg.max_active_per_repo)
    while True:
        tick(cfg, gh)
        time.sleep(cfg.poll_seconds)


if __name__ == "__main__":
    sys.exit(main())
