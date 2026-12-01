#!/bin/bash
set -euo pipefail
cd /app
python3 /tests/grade.py --repo-dir /app --tests-dir /tests --logs-dir /logs/verifier
