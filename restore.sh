#!/usr/bin/env bash
# 用 install.sh 留下的 .orig 备份还原官方文件。
set -euo pipefail
VER="${STRATA_CONTROL_VERSION:-0.1.75.2}"
DST="${LOCALAPPDATA:?}/Strata/components/control/$VER/strata_control"
for f in model_scan.py discovery.py ../setup.py; do
  if [ -f "$DST/$f.orig" ]; then mv -f "$DST/$f.orig" "$DST/$f"; echo "$f：已还原"; else echo "$f：没有备份，跳过"; fi
done
echo "完成。请重启 Strata。"
