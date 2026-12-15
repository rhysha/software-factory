"""Thin GitHub client over the `gh` CLI (auth via GH_TOKEN env)."""
import json
import subprocess


class GH:
    def _run(self, *args: str, stdin: str | None = None) -> str:
        r = subprocess.run(["gh", *args], input=stdin, capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            raise RuntimeError(f"gh {' '.join(args[:3])} failed: {r.stderr.strip()[:300]}")
        return r.stdout

    def issues_with_label(self, repo: str, label: str) -> list[dict]:
        out = self._run("issue", "list", "-R", repo, "--label", label, "--state", "open", "--limit", "100",
                        "--json", "number,title,body,author,labels")
        res = json.loads(out)
        for i in res:
            i["labels"] = [l["name"] for l in i["labels"]]
            i["author"] = (i.get("author") or {}).get("login", "")
        return res

    def issue(self, repo: str, n: int) -> dict:
        i = json.loads(self._run("issue", "view", str(n), "-R", repo, "--json", "number,title,body,author,labels,state,stateReason"))
        i["labels"] = [l["name"] for l in i["labels"]]
        i["author"] = (i.get("author") or {}).get("login", "")
        return i

    def comments(self, repo: str, n: int) -> list[dict]:
        return json.loads(self._run("issue", "view", str(n), "-R", repo, "--json", "comments"))["comments"]

    def add_label(self, repo: str, n: int, label: str) -> None:
        self._run("issue", "edit", str(n), "-R", repo, "--add-label", label)

    def remove_label(self, repo: str, n: int, label: str) -> None:
        self._run("issue", "edit", str(n), "-R", repo, "--remove-label", label)

    def comment(self, repo: str, n: int, body: str) -> None:
        self._run("issue", "comment", str(n), "-R", repo, "--body-file", "-", stdin=body)

    def create_issue(self, repo: str, title: str, body: str, labels: list[str], assignee: str | None) -> int:
        args = ["issue", "create", "-R", repo, "--title", title, "--body-file", "-"]
        for l in labels:
            args += ["--label", l]
        if assignee:
            args += ["--assignee", assignee]
        url = self._run(*args, stdin=body).strip().splitlines()[-1]
        return int(url.rstrip("/").rsplit("/", 1)[-1])

    def user_exists(self, login: str) -> bool:
        try:
            self._run("api", f"users/{login}", "--silent")
            return True
        except RuntimeError:
            return False

    def ensure_labels(self, repo: str, labels: dict[str, str]) -> None:
        """Create missing labels. Only called after the human has opted in (see README)."""
        for name, color in labels.items():
            subprocess.run(["gh", "label", "create", name, "-R", repo, "--color", color, "--force"],
                           capture_output=True, text=True, timeout=60)
