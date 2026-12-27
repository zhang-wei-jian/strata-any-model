#!/usr/bin/env bash
# 从 .orig 备份还原当前 Strata Control 文件。
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
exec bash "$HERE/install.sh" --restore "$@"
