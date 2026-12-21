#!/usr/bin/env bash
# Full pipeline after downloads complete.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=.venv/bin/python
$PY scripts/build_enriched.py KXNBAGAME KXNFLGAME KXNBASPREAD KXNFLSPREAD
$PY scripts/validate_join.py KXNBAGAME KXNFLGAME KXNBASPREAD KXNFLSPREAD | tee reports/validate_join.txt
$PY scripts/check_alignment.py nba > reports/alignment_nba.txt 2>/dev/null
$PY scripts/check_alignment.py nfl > reports/alignment_nfl.txt 2>/dev/null
$PY scripts/run_longshot.py KXNBAGAME KXNBASPREAD KXNFLGAME KXNFLSPREAD
$PY scripts/run_late_calibration.py KXNBAGAME KXNFLGAME
$PY scripts/run_blowout.py nba
$PY scripts/run_blowout.py nfl
$PY scripts/make_candle_targets.py nba nfl
$PY scripts/collect_candles.py data/candle_targets.parquet
$PY scripts/reprice_quotes.py nba > /dev/null
$PY scripts/reprice_quotes.py nfl > /dev/null
echo PIPELINE DONE
