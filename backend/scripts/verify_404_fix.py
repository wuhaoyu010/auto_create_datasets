#!/usr/bin/env python3
"""验证 404 修复：检查后端 API 和前端状态"""
import subprocess
import json
import sys

def run_ssh(cmd: str) -> str:
    """执行 SSH 命令并返回输出"""
    result = subprocess.run(
        ["ssh", "ubuntu@10.110.3.158", cmd],
        capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60
    )
    return result.stdout + result.stderr

def main():
    print("=== 1. 后端 API: 获取作业列表 ===")
    jobs_raw = run_ssh("curl -sL http://localhost:8080/api/v1/synthesis/jobs/")
    try:
        jobs_data = json.loads(jobs_raw.strip())
        jobs = jobs_data.get("items", jobs_data) if isinstance(jobs_data, dict) else jobs_data
        if not jobs:
            print("  没有作业数据")
            return
        print(f"  共 {len(jobs)} 个作业")
        for j in jobs[:3]:
            jid = j.get("job_id", "NO_ID")
            status = j.get("status", "?")
            total = j.get("total_tasks", 0)
            print(f"  - job_id={jid}, status={status}, total={total}")

        # 测试第一个作业的子任务端点
        first_job_id = jobs[0].get("job_id", "")
        if not first_job_id:
            print("\n  警告: 第一个作业没有 job_id 字段!")
            return

        print(f"\n=== 2. 测试子任务端点: /synthesis/jobs/{first_job_id}/tasks ===")
        tasks_raw = run_ssh(f"curl -sL -w '\\nHTTP_CODE:%{{http_code}}' http://localhost:8080/api/v1/synthesis/jobs/{first_job_id}/tasks")
        # 分离 body 和 HTTP code
        if "HTTP_CODE:" in tasks_raw:
            body, http_code = tasks_raw.rsplit("HTTP_CODE:", 1)
            http_code = http_code.strip()
        else:
            body, http_code = tasks_raw, "?"

        print(f"  HTTP 状态码: {http_code}")
        try:
            tasks_data = json.loads(body.strip())
            if isinstance(tasks_data, dict):
                total = tasks_data.get("total", 0)
                items = tasks_data.get("items", [])
                print(f"  返回: total={total}, items={len(items)}")
            elif isinstance(tasks_data, list):
                print(f"  返回: {len(tasks_data)} 个子任务")
        except json.JSONDecodeError:
            print(f"  返回内容: {body[:200]}")

        # 测试 undefined job_id (应该返回 404)
        print(f"\n=== 3. 测试 undefined 路径 (应该 404) ===")
        undef_raw = run_ssh("curl -sL -o /dev/null -w '%{http_code}' http://localhost:8080/api/v1/synthesis/jobs/undefined/tasks")
        print(f"  /jobs/undefined/tasks -> HTTP {undef_raw.strip()}")

        # 测试前端
        print(f"\n=== 4. 前端 Vite 状态 ===")
        frontend_status = run_ssh("fuser 3000/tcp 2>/dev/null && echo 'LISTENING' || echo 'NOT_LISTENING'")
        print(f"  Port 3000: {frontend_status.strip()}")

        # 检查 uvicorn 访问日志
        print(f"\n=== 5. Uvicorn 访问日志 (最近10条) ===")
        log_status = run_ssh("tail -20 /tmp/uvicorn.log | grep -E 'INFO.*GET|INFO.*POST' | tail -10")
        if log_status.strip():
            for line in log_status.strip().split("\n"):
                print(f"  {line.strip()}")
        else:
            print("  (暂无访问日志)")

        # 通过 Vite 代理测试
        print(f"\n=== 6. 通过 Vite 代理 (port 3000) 测试 ===")
        proxy_jobs = run_ssh("curl -sL http://localhost:3000/api/v1/synthesis/jobs/")
        try:
            proxy_data = json.loads(proxy_jobs.strip())
            proxy_jobs_list = proxy_data.get("items", proxy_data) if isinstance(proxy_data, dict) else proxy_data
            if proxy_jobs_list:
                proxy_jid = proxy_jobs_list[0].get("job_id", "")
                print(f"  Vite proxy -> job_id: {proxy_jid}")
                if proxy_jid:
                    proxy_tasks = run_ssh(f"curl -sL -o /dev/null -w '%{{http_code}}' http://localhost:3000/api/v1/synthesis/jobs/{proxy_jid}/tasks")
                    print(f"  Vite proxy tasks endpoint -> HTTP {proxy_tasks.strip()}")
        except json.JSONDecodeError:
            print(f"  Vite proxy 返回非 JSON: {proxy_jobs[:200]}")

    except json.JSONDecodeError as e:
        print(f"  JSON 解析失败: {e}")
        print(f"  原始输出: {jobs_raw[:500]}")

if __name__ == "__main__":
    main()
