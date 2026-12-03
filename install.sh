#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if [[ -x .tooling/node/bin/node ]]; then
  export PATH="$(pwd)/.tooling/node/bin:${PATH}"
fi

for command in node npm uv; do
  if ! command -v "$command" >/dev/null 2>&1; then
    echo "Missing '${command}'. Install it and re-run." >&2
    exit 1
  fi
done

node_major="$(node -p "process.versions.node.split('.')[0]")"
if (( node_major < 22 )); then
  echo "Node.js 22+ is required (found $(node -v))." >&2
  exit 1
fi

npm install
uv sync --project services/core --extra dev

echo "Installed. Start the app with: npm run dev"
