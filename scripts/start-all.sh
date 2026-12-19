#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 ]]; then
    echo "Usage: bash scripts/start-all.sh /path/to/project-2" >&2
    exit 1
fi

project_two=$(cd "$1" && pwd)
project_four=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)

cd "$project_two"
docker compose up -d project-db spark-master spark-worker

cd "$project_four"
docker compose up -d
docker compose ps
