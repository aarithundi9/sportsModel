#!/bin/bash
# Open NBA datasets from github.com/shufinskiy/nba_data (Apache-2.0), built from NBA.com,
# data.nba.com and pbpstats.com by that project:
#   matchups_<y>   who guarded whom, per game (2017+)
#   shotdetail_<y> every shot with court x/y, distance, zone
#   pbpstats_<y>   possessions with start type and duration
#   nbastatsv3_<y> NBA.com play-by-play (v3)
# <y> = the season's starting year (2024 = 2024-25). Regular season and playoffs ("_po_").
# Saves compressed archives to data/nba_data/ (untrusted downloads: nothing here is run).
set -e
cd "$(dirname "$0")/.."
OUT=data/nba_data; mkdir -p "$OUT"
LIST=$(curl -sf https://raw.githubusercontent.com/shufinskiy/nba_data/main/list_data.txt)
for kind in matchups shotdetail pbpstats nbastatsv3; do
  for y in $(seq 2015 2025); do
    for name in "${kind}_${y}" "${kind}_po_${y}"; do
      url=$(echo "$LIST" | awk -F= -v n="$name" '$1==n{print $2}')
      [ -z "$url" ] && continue
      [ -s "$OUT/$name.tar.xz" ] && continue
      curl -sfL --retry 3 -o "$OUT/$name.tar.xz.part" "$url" && mv "$OUT/$name.tar.xz.part" "$OUT/$name.tar.xz" && echo "got $name"
    done
  done
done
echo done
