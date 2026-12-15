# agent-factory: a central-brain software factory

One VM, Docker Compose. A PRD becomes small GitHub Issues; a human approves the plan; headless
**Claude Code** builds each issue in a fresh container and opens a PR; when a human merges it, the
decisions are written back into a shared memory (**Graphiti on FalkorDB**) that every later run reads.

```
prds/*.md or issue [factory:prd] ──► plan comment ──► human adds [factory:plan-approved]
        ──► issues (backlog) ──► [factory:ready] once dependencies are merged
        ──► worker container ──► PR [factory:review] ──► human merges ──► memory write-back
```

## What runs where

| Piece | What it does |
|---|---|
| `falkordb` | Graph DB, persistent volume `falkordb_data`, web UI on `127.0.0.1:3000` |
| `graphiti-mcp` | Graphiti MCP server (`zepai/knowledge-graph-mcp:1.1.5-standalone`), `127.0.0.1:8000`. **No auth, no read-only mode** |
| `brain-reader` | Search-only MCP proxy. Exposes only `search_memory_facts` / `search_nodes`, only for groups `org` and `repo-<name>`. **The only memory endpoint agents can reach** |
| `factory-runner` | Polls GitHub, runs the label state machine, starts one worker container per issue |
| `factory-worker` (image) | Per-issue sandbox: git, `gh`, gitleaks, Claude Code. Built by compose, started by the runner |
| self-hosted GitHub runner (host) | Runs `factory-writeback.yml`; the only writer to Graphiti |

Networks: Graphiti/FalkorDB are on `backend`; worker containers are on `agents` with `brain-reader`
(which is on both). Workers cannot reach Graphiti directly. Group ids use `org` and `repo-<name>`
(Graphiti group ids allow only letters, digits, `-`, `_`; never `:`).

## Setup

Prerequisites on the VM: Docker + Compose v2, `gh`, Node 22+, Python 3.10+, [gitleaks](https://github.com/gitleaks/gitleaks) (for the write-back job).

1. **Secrets.** `cp .env.example .env`, then fill it in. **Never commit `.env`** (it is in `.gitignore`).
   - `CLAUDE_CODE_OAUTH_TOKEN`: run `claude setup-token` on any machine you are logged in on (needs a Claude subscription) and paste the token. The runner never uses `--bare`, because bare mode ignores this token.
   - `OPENAI_API_KEY`: used by Graphiti for extraction and embeddings.
   - `GH_TOKEN`: fine-grained token on the target repos with Issues, Pull requests, Contents = read/write.
   - `FACTORY_REPOS=owner/name,...`, and keep `MAX_ACTIVE_PER_REPO=1` (one subscription runs out fast).
2. **Validate and build.**
   ```bash
   docker compose config -q
   docker compose build          # also builds factory-worker (scale: 0, never started by `up`)
   docker compose up -d
   ```
3. **Labels** (changes GitHub, so you run it): `scripts/create-labels.sh owner/name` for each target repo.
4. **Workflows.** Copy `.github/workflows/prd-intake.yml` and `factory-writeback.yml` into each target repo.
   Add the repo secret `CLAUDE_CODE_OAUTH_TOKEN` (used by write-back).
5. **Self-hosted runner for write-back** (GitHub-hosted runners cannot reach a private Graphiti). On the VM:
   - Register a runner with label `factory` (repo Settings → Actions → Runners → New self-hosted runner), run it as a service.
   - Put this repo at `/opt/agent-factory` (or set `FACTORY_HOME` in the runner's environment), then:
     `python3 -m venv .venv-writeback && .venv-writeback/bin/pip install -r writeback/requirements.txt`
   - `npm i -g @anthropic-ai/claude-code` and install `gitleaks` on the VM host.
   - Only use self-hosted runners with private repos or with fork PR workflows disabled.

## PRD → PR in plain words

1. **Write a PRD** from `prds/TEMPLATE.md`. Push it to `prds/` on `main` (the `prd-intake` workflow opens an issue), or just open an issue and label it `factory:prd`.
2. **Plan.** The runner starts a read-only Claude session (no code changes, no issues created). It reads the PRD and the brain's facts and posts a **plan comment**: small tasks, each with acceptance criteria, dependencies and one owner.
3. **You approve** by adding `factory:plan-approved`. Nothing is created before that. (To change the plan, edit the PRD and re-add `factory:prd`.)
4. **Issues** are created in dependency order, labeled `factory:backlog`. If a task's owner isn't a real GitHub user, the PRD issue's author gets it.
5. **Ready.** An issue becomes `factory:ready` only when every issue it depends on is closed as completed (its PR merged). At most `MAX_ACTIVE_PER_REPO` run at once.
6. **Build.** A fresh container clones the repo, makes `factory/issue-N`, fetches `org` + `repo-<name>` facts from brain-reader, and runs `claude -p` with the acceptance criteria. Then it runs tests, the linter, `gitleaks stdin` on the diff only, and a diff risk score. If checks fail it gives Claude one chance to fix them.
7. **Result.** Pass: PR opened with `Closes #N`, checks table and risk score, issue/PR labeled `factory:review`. Fail: the issue gets a comment explaining why and `factory:failed`.
8. **Merge and remember.** After a human merges to `main`, the write-back job distills the diff and review comments into at most 5 short decisions, secret-scans them, and writes them to Graphiti with the merge timestamp. Old facts that a decision contradicts are named in the episode so Graphiti marks them invalid. `org` memory is written **only if the PR has the label `memory:org`** (a `memory:org` label on the issue is copied to the PR).

Test and lint commands come from `.factory.json` (`{"test": "...", "lint": "..."}`) in the target repo, else are auto-detected (`npm test`/`npm run lint`, `pytest`, `ruff`, `make test`/`make lint`).

## Security notes

- The runner mounts `/var/run/docker.sock`: that is root-equivalent on the VM. Use a dedicated VM.
- The GitHub token is never given to Claude (it is removed from Claude's environment and passed to git only as a per-command header). Claude's tool list denies `git push`, `gh`, `curl`, `wget`, web fetch.
- Claude's only MCP server is `brain-reader` (`--strict-mcp-config --mcp-config`).
- Graphiti and the FalkorDB UI are bound to `127.0.0.1` only. Do not publish them.

## Tests

```bash
python3 -m venv .venv && .venv/bin/pip install -r worker/requirements.txt pytest
.venv/bin/python -m pytest brain-reader lib runner worker writeback -q
```

## Assumptions (search for `ASSUMPTION` in the code)

- Self-hosted runner label is `factory`, factory code lives in `$FACTORY_HOME` (`/opt/agent-factory`).
- Supersession relies on Graphiti's own contradiction handling plus explicit wording in the episode; the MCP server has no "set invalid_at" tool.
- Dependencies count as merged when the dependency issue is closed as *completed* (the PR's `Closes #N` does this).
