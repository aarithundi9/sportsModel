#!/bin/bash
# nflverse open NFL data (github releases): play-by-play with EPA/win prob, schedules with
# closing lines, weekly player stats, Next Gen Stats, snap counts, injuries.
set -e
cd "$(dirname "$0")/../data/nflverse"
B=https://github.com/nflverse/nflverse-data/releases/download
for y in $(seq 2015 2025); do
  [ -s pbp_$y.parquet ] || curl -sfL -o pbp_$y.parquet $B/pbp/play_by_play_$y.parquet
  [ -s snaps_$y.parquet ] || curl -sfL -o snaps_$y.parquet $B/snap_counts/snap_counts_$y.parquet || true
  [ -s injuries_$y.parquet ] || curl -sfL -o injuries_$y.parquet $B/injuries/injuries_$y.parquet || true
  echo "season $y done"
done
curl -sfL -o player_stats.parquet $B/player_stats/player_stats.parquet || true
for t in passing receiving rushing; do curl -sfL -o ngs_$t.parquet $B/nextgen_stats/ngs_$t.parquet || true; done
curl -sfL -o games.csv https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv
ls -la; echo done
