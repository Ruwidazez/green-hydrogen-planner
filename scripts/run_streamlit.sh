#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
exec python -m streamlit run app.py --server.port "${PORT:-5000}" --server.address 0.0.0.0
