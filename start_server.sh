#!/bin/sh
# Dedicated server "Salt Horizon" for a Linux VPS. Opens UDP port 7777.
# Options: --port=7777 --slot=server1 --new --seed=12345
cd "$(dirname "$0")"
exec ./SaltHorizon.x86_64 --headless -- --server --slot=server1 "$@"
