#!/usr/bin/env bash
# Creates the factory labels in a repo. This changes GitHub: run it yourself, once per repo.
# Usage: scripts/create-labels.sh owner/name
set -euo pipefail
repo="${1:?usage: create-labels.sh owner/name}"
while IFS='|' read -r name color desc; do
  gh label create "$name" -R "$repo" --color "$color" --description "$desc" --force
done <<'LABELS'
factory:prd|5319e7|PRD issue: factory will post a plan comment
factory:planning|fbca04|Factory is drafting a plan
factory:plan-posted|0e8a16|Plan comment posted, waiting for a human
factory:plan-approved|0e8a16|Human approved the plan: create the issues
factory:planned|c5def5|Issues were created from this PRD
factory:backlog|ededed|Waiting for dependencies to be merged
factory:ready|1d76db|Factory may start work
factory:running|fbca04|Factory worker is running
factory:review|0e8a16|PR opened, needs human review
factory:failed|b60205|Factory run failed, see comment
memory:org|bfd4f2|On a PR: write its decisions to the shared org memory
LABELS
