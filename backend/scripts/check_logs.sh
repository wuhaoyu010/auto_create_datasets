#!/bin/bash
# 检查后端日志中的泊松融合执行情况
echo "=== 检查 seamlessClone 相关日志 ==="
grep -i "seamless\|fallback\|color_match\|mask" /tmp/backend.log 2>/dev/null | tail -30

echo ""
echo "=== 检查 worker 执行日志 ==="
grep -i "worker\|compose\|blend" /tmp/backend.log 2>/dev/null | tail -30

echo ""
echo "=== 完整后端日志（最近50行）==="
tail -50 /tmp/backend.log 2>/dev/null
