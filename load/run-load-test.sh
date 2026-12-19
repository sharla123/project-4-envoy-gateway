#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 || "$1" == */* || "$1" == *\\* || "$1" != *.txt ]]; then
    echo "Usage: bash load/run-load-test.sh result-name.txt" >&2
    exit 1
fi

load_directory=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
result="$load_directory/results/$1"
hey_bin="${HEY_BIN:-hey}"

if [[ -e "$result" ]]; then
    echo "Choose a new result filename to preserve the current capture." >&2
    exit 1
fi

mkdir -p "$load_directory/results"
"$hey_bin" -n 100 -c 1 -q 4 http://127.0.0.1:10000/api/tables | tee "$result"
