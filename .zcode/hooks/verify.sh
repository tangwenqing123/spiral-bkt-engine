#!/usr/bin/env bash
# 完成门认可的验证命令（spiral-bkt-engine 版）——收尾声称「完成」前跑一次。
# 用法：bash .zcode/hooks/verify.sh | tee .verify/last-run.txt
# 口径：冒烟=test_auth.py（快、无真实 LLM 依赖）；全量=仓库根跑 .venv/Scripts/python.exe -m pytest tests/ -q
#（115 测试约 11 分钟、真实 LLM 链路含内——交付前以全量为准；冒烟绿≠全量绿，完成门只查记录新鲜度、不保证验证深度）。
set -e
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
mkdir -p .verify
PY="$ROOT/.venv/Scripts/python.exe"
echo "=== verify(spiral-bkt-engine) @ $(date '+%Y-%m-%dT%H:%M:%S') ==="
"$PY" -m pytest tests/test_auth.py -q --no-header
echo "VERIFY: SMOKE PASS (test_auth.py) — 全量口径见本文件头注释"
