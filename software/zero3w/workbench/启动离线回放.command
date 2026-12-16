#!/bin/sh
set -eu
cd "$(dirname "$0")"
echo '小鸭任务台 · 回放历史状态与合成视频。关闭时在终端按 Control+C。'
exec python3 -IB live/server.py --demo --browse --port 0
