import os
from dataclasses import dataclass, field


def _int(name, default):
    return int(os.environ.get(name, default))


@dataclass
class Config:
    repos: list[str] = field(default_factory=list)          # "owner/name"
    poll_seconds: int = 60
    max_active_per_repo: int = 1                             # one subscription runs out fast
    worker_image: str = "factory-worker:local"
    docker_network: str = "factory_agents"
    brain_url: str = "http://brain-reader:8080/mcp/"
    worker_timeout_s: int = 3600

    @classmethod
    def from_env(cls) -> "Config":
        repos = [r.strip() for r in os.environ.get("FACTORY_REPOS", "").split(",") if r.strip()]
        return cls(
            repos=repos,
            poll_seconds=_int("POLL_SECONDS", 60),
            max_active_per_repo=_int("MAX_ACTIVE_PER_REPO", 1),
            worker_image=os.environ.get("WORKER_IMAGE", "factory-worker:local"),
            docker_network=os.environ.get("AGENT_NETWORK", "factory_agents"),
            brain_url=os.environ.get("BRAIN_URL", "http://brain-reader:8080/mcp/"),
            worker_timeout_s=_int("WORKER_TIMEOUT_S", 3600),
        )
