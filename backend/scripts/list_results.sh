#!/bin/bash
# 列出最近生成的合成结果
echo "=== 作业状态 ==="
curl -s "http://127.0.0.1:8080/api/v1/synthesis/jobs/f2d9cbbf2e0b470cb14b78c9c20afb5e" | python3 -m json.tool

echo ""
echo "=== 最近10分钟生成的合成结果 ==="
find ~/projects/auto_create_datasets/backend/data/synthesis_output -name "*.jpg" -mmin -10 -printf "%f %s bytes %T+\n" 2>/dev/null | sort

echo ""
echo "=== 所有合成结果（按时间倒序，前15个）==="
ls -lt ~/projects/auto_create_datasets/backend/data/synthesis_output/*.jpg 2>/dev/null | head -15
