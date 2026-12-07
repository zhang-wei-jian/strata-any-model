#!/usr/bin/env bash
# 让 Strata 接受微调/第三方 GGUF。只替换与官方原版完全一致的文件，替换前备份为 .orig。
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
VER="${STRATA_CONTROL_VERSION:-0.1.75.2}"
SRC="$HERE/files/$VER/strata_control"
SUMS="$HERE/files/$VER/SHA256SUMS.orig"
DST="${LOCALAPPDATA:?需要在 Windows 的 Git Bash 中运行}/Strata/components/control/$VER/strata_control"

[ -d "$SRC" ] || { echo "不支持的 Control 版本：$VER"; exit 1; }
[ -d "$DST" ] || { echo "找不到安装目录：$DST"; exit 1; }

for f in model_scan.py discovery.py ../setup.py; do
  cur=$(sha256sum < "$DST/$f" | cut -d' ' -f1)   # stdin: with a backslash in the path, sha256sum puts a \ in front of the hash
  new=$(sha256sum < "$SRC/$f" | cut -d' ' -f1)
  orig=$(grep -F " *$(basename "$f")" "$SUMS" | cut -d' ' -f1)
  [ -n "$orig" ] || { echo "$f：SHA256SUMS.orig 里没有记录"; exit 1; }
  if [ "$cur" = "$new" ]; then echo "$f：已是修改版，跳过"; continue; fi
  if [ "$cur" != "$orig" ]; then echo "$f：与官方 $VER 原版不一致，停止，未做任何修改"; exit 1; fi
  [ -f "$DST/$f.orig" ] || cp "$DST/$f" "$DST/$f.orig"
  cp "$SRC/$f" "$DST/$f"
  echo "$f：已替换（备份 $f.orig）"
done
echo "完成。请完全退出 Strata（含托盘图标）后重新打开。"
