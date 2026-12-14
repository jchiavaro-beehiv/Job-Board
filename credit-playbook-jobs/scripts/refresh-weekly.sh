#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
backup_dir=$(mktemp -d)
trap 'rm -rf -- "$backup_dir"' EXIT

validate() {
  python3 - "$1" <<'PY'
from datetime import date
from pathlib import Path
import json
import re
import sys

data = json.loads(Path(sys.argv[1]).read_text())
date.fromisoformat(data["checkedAt"])
jobs = data["jobs"]
if not isinstance(jobs, list) or not jobs:
    raise SystemExit("Expected a nonempty list of jobs.")
for job in jobs:
    for field in ("company", "type", "title", "location", "url"):
        if not isinstance(job.get(field), str) or not job[field].strip():
            raise SystemExit(f"Missing or invalid job field: {field}")
    if not job["url"].startswith("https://") or re.search(r"\bCLOs?\b", job["title"], re.I):
        raise SystemExit(f"Invalid listing: {job['title']}")
print(f"Verified {len(jobs):,} listings in {sys.argv[1]}")
PY
}

successful_feeds=0
refresh_feed() {
  local script=$1 snapshot=$2
  cp "$snapshot" "$backup_dir/$(basename "$snapshot")"
  if python3 "$script" && validate "$snapshot"; then
    successful_feeds=$((successful_feeds + 1))
  else
    cp "$backup_dir/$(basename "$snapshot")" "$snapshot"
    echo "::warning file=$snapshot::Feed refresh failed. The previous snapshot was kept."
    validate "$snapshot"
  fi
}

refresh_feed scripts/refresh/refresh.py public/jobs.json
refresh_feed scripts/refresh/refresh_structured.py public/structured-jobs.json
refresh_feed scripts/refresh/refresh_gap.py public/gap-jobs.json

if (( successful_feeds == 0 )); then
  echo "::error::All job feeds failed. No deployment was requested."
  exit 1
fi
echo "Successfully refreshed $successful_feeds of 3 job feeds."
