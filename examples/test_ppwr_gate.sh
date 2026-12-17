#!/usr/bin/env bash
set -euo pipefail

# 1. Compliant carton (40.18% void <= 50.00% legal ceiling) -> must exit 0
python3 audit_ppwr.py --check-box 300x220x150 --item 235x140x90:2

# 2. Oversized carton (75.33% void > 50.00% legal ceiling) -> must exit 1
if python3 audit_ppwr.py --check-box 400x300x200 --item 235x140x90:2; then
  echo "ERROR: non-compliant carton unexpectedly passed!"
  exit 1
fi
echo "OK: offline exact-integer EU PPWR Art. 24 gate passed both assertions."
