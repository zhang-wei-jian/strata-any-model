#!/usr/bin/env bash
# 自动定位所有 Strata Control 目录（components/control/<active> 以及安装目录自带的 control/），按代码特征打补丁。
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)

if [ -n "${STRATA_COMPONENTS_DIR:-}" ]; then
  BASE="$STRATA_COMPONENTS_DIR/control"
elif [ -n "${LOCALAPPDATA:-}" ]; then
  BASE="$(cygpath -u "$LOCALAPPDATA" 2>/dev/null || echo "$LOCALAPPDATA")/Strata/components/control"
else
  BASE="${XDG_DATA_HOME:-$HOME/.local/share}/strata/components/control"
fi

VER="${STRATA_CONTROL_VERSION:-}"
if [ -z "$VER" ] && [ -f "$BASE/active.json" ]; then
  VER=$(sed -n 's/.*"folder"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$BASE/active.json" | head -n 1)
fi

PY=""
for cand in \
  "${VER:+$BASE/$VER/python/python.exe}" \
  "${VER:+$BASE/$VER/python/bin/python3}" \
  "$(command -v python3 || true)" \
  "$(command -v python || true)"; do
  if [ -n "$cand" ] && [ -x "$cand" ]; then PY="$cand"; break; fi
done
[ -n "$PY" ] || { echo "找不到可用的 Python"; exit 1; }

SCRIPT="$HERE/patch_control.py"
if command -v cygpath >/dev/null 2>&1; then
  SCRIPT=$(cygpath -w "$SCRIPT")
fi

EXTRA=()
if [ -n "${STRATA_CONTROL_VERSION:-}" ]; then
  EXTRA+=(--version "$STRATA_CONTROL_VERSION")
fi

"$PY" "$SCRIPT" "${EXTRA[@]}" "$@"
