#!/usr/bin/env bash
# Nightly data check: Codex reads bookings.csv and writes a JSON report. No chat, no questions.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p reports
out="reports/data-check-$(date +%F).json"
codex exec \
  --sandbox read-only \
  --output-schema scripts/data_check.schema.json \
  -o "$out" \
  "Check bookings.csv for data problems. Report: how many data rows you checked; every double booking
(same stylist, overlapping times, neither cancelled) with the booking ids; booking ids with a missing price;
booking ids whose whole row appears more than once; and how many rows are cancelled. Do not edit files." \
  < /dev/null
echo "Report saved to $out"
