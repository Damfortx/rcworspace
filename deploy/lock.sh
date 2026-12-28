#!/usr/bin/env bash
# Fija versiones y huellas de todo lo que entra en la imagen (deploy/requirements.txt), partiendo de lo que ya usa el .venv.
set -euo pipefail
cd "$(dirname "$0")/.."
T=$(mktemp); trap 'rm -f "$T"' EXIT
uv pip freeze -p .venv/bin/python | grep -v '^-e' > "$T"
uv pip compile deploy/requirements.in -c "$T" --generate-hashes --python-version 3.11 --python-platform x86_64-manylinux_2_28 --only-binary :all: \
  --no-annotate --custom-compile-command deploy/lock.sh -o deploy/requirements.txt
