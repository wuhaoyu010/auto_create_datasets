#!/usr/bin/env python3
"""Phase 5 部署验证脚本

在服务器上执行：
1. 检查后端服务状态
2. 列出项目和素材
3. 创建 blend_mode=seamless 的作业
4. 运行作业
5. 等待完成并汇报结果

用法：
    cd ~/projects/auto_create_datasets/backend
    .venv/bin/python scripts/phase5_test.py
"""
import json
import os
import sys
import time

# 确保能 import 项目模块
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import requests

BASE = "http://127.0.0.1:8080/api/v1/synthesis"
TIMEOUT = 30


def step(msg):
    print(f"\n{'='*60}\n{msg}\n{'='*60}")


def main():
    # 1. 检查后端服务
    step("1. 检查后端服务状态")
    try:
        r = requests.get(f"{BASE}/projects/", timeout=5)
        print(f"服务状态: HTTP {r.status_code}")
        projects = r.json()
        print(f"项目数量: {len(projects)}")
    except Exception as e:
        print(f"ERROR: 后端服务未运行或不可达: {e}")
        print("请先启动后端服务: cd ~/projects/auto_create_datasets/backend && .venv/bin/python -m uvicorn api.main:app --host 0.0.0.0 --port 8000 &")
        sys.exit(1)

    if not projects:
        print("ERROR: 没有项目，请先导入数据集")
        sys.exit(1)

    # 2. 找到有素材的项目
    step("2. 列出项目及素材数量")
    target_project = None
    for p in projects:
        pid = p.get("project_id") or p.get("id")
        name = p.get("name", "")
        # 查询该项目的背景图和缺陷
        try:
            # 通过 list jobs 间接确认项目可用，或直接尝试创建作业
            print(f"  项目: {name} (id={pid})")
        except Exception as e:
            print(f"  查询失败: {e}")
            continue
        # 选第一个 active 项目
        if target_project is None:
            target_project = (pid, name)

    if not target_project:
        print("ERROR: 没有可用项目")
        sys.exit(1)

    pid, pname = target_project
    print(f"\n选择项目: {pname} (id={pid})")

    # 3. 创建 blend_mode=seamless 的作业
    step("3. 创建 blend_mode=seamless 作业")
    job_payload = {
        "project_id": pid,
        "config": {
            "target_count": 10,
            "multi_defect": True,
            "max_defects_per_image": 2,
            "aug_preset": "none",
            "enable_review": False,
            "enable_auto_filter": False,
            "export_formats": ["yolo"],
            "blend_mode": "seamless",
        },
    }
    print(f"请求体: {json.dumps(job_payload, ensure_ascii=False, indent=2)}")
    try:
        r = requests.post(f"{BASE}/jobs/", json=job_payload, timeout=TIMEOUT)
        print(f"创建作业状态: HTTP {r.status_code}")
        if r.status_code != 200:
            print(f"ERROR: {r.text}")
            sys.exit(1)
        job = r.json()
        job_id = job.get("job_id") or job.get("id")
        print(f"作业ID: {job_id}")
        print(f"作业详情: total_tasks={job.get('total_tasks')}, pending={job.get('pending')}")
    except Exception as e:
        print(f"ERROR: 创建作业失败: {e}")
        sys.exit(1)

    if not job_id:
        print("ERROR: 未获取到 job_id")
        print(f"返回内容: {json.dumps(job, ensure_ascii=False)}")
        sys.exit(1)

    # 4. 运行作业
    step("4. 启动作业执行")
    try:
        r = requests.post(f"{BASE}/jobs/{job_id}/run", timeout=TIMEOUT)
        print(f"启动状态: HTTP {r.status_code}")
        print(f"返回: {r.text[:500]}")
    except Exception as e:
        print(f"ERROR: 启动作业失败: {e}")
        sys.exit(1)

    # 5. 轮询等待完成
    step("5. 等待作业完成")
    max_wait = 600  # 10 分钟
    waited = 0
    while waited < max_wait:
        try:
            r = requests.get(f"{BASE}/jobs/{job_id}", timeout=TIMEOUT)
            if r.status_code != 200:
                print(f"查询作业状态失败: HTTP {r.status_code}")
                time.sleep(10)
                waited += 10
                continue
            job_status = r.json()
            status = job_status.get("status", "unknown")
            completed = job_status.get("completed", 0)
            failed = job_status.get("failed", 0)
            total = job_status.get("total_tasks", 0)
            pending = job_status.get("pending", 0)
            running = job_status.get("running", 0)
            print(f"  [{waited}s] status={status}, completed={completed}/{total}, failed={failed}, pending={pending}, running={running}")

            if status in ("completed", "failed"):
                break
            if pending == 0 and running == 0:
                print("  所有子任务已结束")
                break
        except Exception as e:
            print(f"查询异常: {e}")
        time.sleep(10)
        waited += 10

    # 6. 汇报结果
    step("6. 最终结果")
    try:
        r = requests.get(f"{BASE}/jobs/{job_id}", timeout=TIMEOUT)
        job_final = r.json()
        print(f"作业最终状态: {json.dumps(job_final, ensure_ascii=False, indent=2)}")
    except Exception as e:
        print(f"查询最终状态失败: {e}")

    # 7. 查找合成结果文件
    step("7. 查找合成结果文件")
    # 合成结果通常在 data/synthesis_output/ 或 DB_PATH 同级的 synthesis_output
    candidates = [
        os.path.expanduser("~/projects/auto_create_datasets/backend/data/synthesis_output"),
        os.path.expanduser("~/projects/auto_create_datasets/data/synthesis_output"),
        os.path.expanduser("~/projects/auto_create_datasets/backend/synthesis_output"),
    ]
    for d in candidates:
        if os.path.isdir(d):
            files = sorted([f for f in os.listdir(d) if f.endswith(".jpg")])
            # 只看最近修改的文件（5分钟内）
            recent = []
            for f in files:
                fp = os.path.join(d, f)
                mtime = os.path.getmtime(fp)
                if time.time() - mtime < 600:  # 10分钟内
                    recent.append((f, os.path.getsize(fp)))
            print(f"目录 {d}:")
            print(f"  总文件数: {len(files)}")
            print(f"  最近10分钟生成的: {len(recent)}")
            for f, sz in recent[:10]:
                print(f"    {f} ({sz} bytes)")

    print(f"\n作业ID: {job_id}")
    print("完成！请查看合成结果图片对比效果。")


if __name__ == "__main__":
    main()
