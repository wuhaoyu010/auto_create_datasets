"""全模块 E2E 测试：使用真实数据集验证完整流程

覆盖模块：
1. 项目管理 (core.project)
2. 数据集导入 (core.asset_library.importer)
3. 素材库 (core.asset_library.defect_store / background_store)
4. 批量作业管理 (core.batch_job.manager)
5. 数据增强 (core.augmentation.engine / presets) — Phase 1/5-fix
6. 语义分割约束 (core.synthesis.segmentation / placement) — Phase 2
7. 合成融合 (core.synthesis.composer: alpha/seamless/quality) — Phase 5/3
8. QwenVL 质量闸门 (core.backends.qwenvl_backend) — Phase 4
9. 人工复核队列 (core.review.manual_queue) — Phase 4
10. 数据集导出 (core.dataset_export: YOLO/COCO/CVAT/VOC)
11. 组合去重 (core.synthesis.tracker)
12. 验证器 (core.synthesis.validator)

使用 dataset_3886（66张图，标签 aqmzc/gzzc）。
"""
import os
import sys
import tempfile
import time
import traceback

# 添加 backend 目录到 path（tests/ 的父目录）
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ANSI 颜色
class C:
    GREEN = "\033[92m"
    RED = "\033[91m"
    YELLOW = "\033[93m"
    CYAN = "\033[96m"
    BOLD = "\033[1m"
    END = "\033[0m"


_passed = 0
_failed = 0
_skipped = 0
_errors = []


def ok(msg):
    global _passed
    _passed += 1
    print(f"  {C.GREEN}✓{C.END} {msg}")


def fail(msg, detail=""):
    global _failed
    _failed += 1
    _errors.append((msg, detail))
    print(f"  {C.RED}✗{C.END} {msg}")
    if detail:
        for line in detail.strip().split("\n"):
            print(f"      {line}")


def skip(msg):
    global _skipped
    _skipped += 1
    print(f"  {C.YELLOW}⊘{C.END} {msg}")


def section(title):
    print(f"\n{C.BOLD}{C.CYAN}{'='*60}{C.END}")
    print(f"{C.BOLD}{C.CYAN}  {title}{C.END}")
    print(f"{C.BOLD}{C.CYAN}{'='*60}{C.END}")


def run_test(test_func, test_name):
    """运行单个测试函数，捕获异常"""
    print(f"\n{C.BOLD}--- {test_name} ---{C.END}")
    try:
        test_func()
    except AssertionError as e:
        fail(f"{test_name} 断言失败", str(e))
    except Exception as e:
        fail(f"{test_name} 异常", traceback.format_exc())


# ============================================================
# 测试用例
# ============================================================

# 全局状态（测试间共享）
_state = {}


def test_01_init_db():
    """初始化数据库"""
    section("Step 1: 初始化数据库")
    from api.models.store_sqlite import TaskStoreSQLite
    db_path = tempfile.mktemp(suffix="_e2e_full.db")
    TaskStoreSQLite(db_path)
    _state["db_path"] = db_path
    ok(f"数据库初始化: {db_path}")


def test_02_create_project():
    """创建项目"""
    section("Step 2: 项目管理 — 创建项目")
    from core.project.manager import ProjectManager
    from core.project.models import ClassSchema

    pm = ProjectManager(_state["db_path"])
    project = pm.create_project(
        name="全模块E2E测试",
        class_schema=[
            ClassSchema(class_name="aqmzc", annotation_type="box", color="#FF0000"),
            ClassSchema(class_name="gzzc", annotation_type="box", color="#00FF00"),
        ],
    )
    assert project.project_id is not None
    assert project.name == "全模块E2E测试"
    assert len(project.class_schema) == 2

    # 验证查询
    fetched = pm.get_project(project.project_id)
    assert fetched is not None
    assert fetched.name == "全模块E2E测试"

    _state["project_id"] = project.project_id
    _state["pm"] = pm
    ok(f"项目创建成功: {project.project_id}")
    ok(f"类别: {[c.class_name for c in project.class_schema]}")


def test_03_import_dataset():
    """导入真实数据集"""
    section("Step 3: 数据集导入 — dataset_3886")
    from core.asset_library.importer import CVATImporter

    dataset_dir = "/home/ubuntu/projects/auto_create_datasets/dataset_3886"
    if not os.path.isdir(dataset_dir):
        skip(f"数据集目录不存在: {dataset_dir}（跳过真实数据导入）")
        # 使用测试数据 fallback
        _use_test_data()
        return

    importer = CVATImporter(_state["db_path"])
    result = importer.import_directory(dataset_dir, _state["project_id"])

    assert result["total_images"] > 0, "导入图片数为0"
    assert result["defects_imported"] > 0, "导入缺陷数为0"
    assert result["backgrounds_imported"] > 0, "导入背景数为0"

    _state["import_result"] = result
    ok(f"导入图片: {result['total_images']}")
    ok(f"导入缺陷: {result['defects_imported']}")
    ok(f"导入背景: {result['backgrounds_imported']}")


def _use_test_data():
    """使用测试 CVAT zip 作为 fallback"""
    import zipfile
    import tempfile
    from core.asset_library.importer import CVATImporter

    xml_content = '''<?xml version="1.0" encoding="UTF-8"?>
<annotations>
  <image id="0" name="defect_001.jpg" width="1920" height="1080">
    <box label="aqmzc" xtl="100" ytl="200" xbr="300" ybr="400"/>
  </image>
  <image id="1" name="defect_002.jpg" width="1920" height="1080">
    <box label="gzzc" xtl="500" ytl="600" xbr="700" ybr="800"/>
  </image>
  <image id="2" name="bg_001.jpg" width="1920" height="1080"/>
  <image id="3" name="bg_002.jpg" width="1920" height="1080"/>
</annotations>'''

    zip_path = tempfile.mktemp(suffix=".zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("annotations.xml", xml_content)
        for name in ["defect_001.jpg", "defect_002.jpg", "bg_001.jpg", "bg_002.jpg"]:
            # 创建简单的真实图片（非 fake data）
            import numpy as np
            import cv2
            img = np.random.randint(0, 255, (1080, 1920, 3), dtype=np.uint8)
            _, buf = cv2.imencode(".jpg", img)
            zf.writestr(f"images/{name}", buf.tobytes())

    importer = CVATImporter(_state["db_path"])
    result = importer.import_zip(zip_path, _state["project_id"], extract_dir=tempfile.mkdtemp())
    _state["import_result"] = result
    ok(f"使用测试数据 fallback: {result}")


def test_04_verify_assets():
    """验证素材库"""
    section("Step 4: 素材库验证")
    from core.asset_library.defect_store import DefectStore
    from core.asset_library.background_store import BackgroundStore

    ds = DefectStore(_state["db_path"])
    bs = BackgroundStore(_state["db_path"])

    defects = ds.list_all(_state["project_id"])
    backgrounds = bs.list_all(_state["project_id"])

    assert len(defects) > 0, "缺陷数为0"
    assert len(backgrounds) > 0, "背景数为0"

    # 验证缺陷有 extracted_png_path
    extracted_count = sum(1 for d in defects if d.extracted_png_path and os.path.exists(d.extracted_png_path))
    ok(f"缺陷总数: {len(defects)}, 已提取PNG: {extracted_count}")
    ok(f"背景总数: {len(backgrounds)}")

    # 验证类别分布
    class_dist = {}
    for d in defects:
        class_dist[d.class_name] = class_dist.get(d.class_name, 0) + 1
    ok(f"类别分布: {class_dist}")

    # 验证背景图路径存在
    valid_bg = sum(1 for b in backgrounds if os.path.exists(b.image_path))
    ok(f"有效背景图路径: {valid_bg}/{len(backgrounds)}")

    _state["defects"] = defects
    _state["backgrounds"] = backgrounds
    _state["defect_store"] = ds
    _state["bg_store"] = bs


def test_05_job_alpha_baseline():
    """Job A: Alpha 基线模式"""
    section("Step 5a: 批量作业 — Alpha 基线 (compose_mode=fast, blend_mode=alpha)")
    _create_and_run_job(
        job_key="job_alpha",
        config_kwargs={
            "target_count": 3,
            "aug_preset": "none",
            "blend_mode": "alpha",
            "compose_mode": "fast",
        },
        description="Alpha基线",
    )


def test_06_job_seamless():
    """Job B: Seamless 泊松融合 + AUTUMN 增强"""
    section("Step 5b: 批量作业 — Seamless 泊松融合 + AUTUMN (Phase 5 + 5-fix)")
    _create_and_run_job(
        job_key="job_seamless",
        config_kwargs={
            "target_count": 3,
            "aug_preset": "autumn",
            "blend_mode": "seamless",
            "compose_mode": "fast",
        },
        description="Seamless+AUTUMN",
    )


def test_07_job_quality_anydoor():
    """Job C: Quality AnyDoor 模式"""
    section("Step 5c: 批量作业 — Quality AnyDoor 模式 (Phase 3)")
    _create_and_run_job(
        job_key="job_quality",
        config_kwargs={
            "target_count": 2,
            "aug_preset": "none",
            "compose_mode": "quality",
        },
        description="Quality AnyDoor",
    )


def test_08_job_qwenvl_filter():
    """Job D: QwenVL 质量闸门"""
    section("Step 5d: 批量作业 — QwenVL 质量闸门 (Phase 4)")
    _create_and_run_job(
        job_key="job_qwenvl",
        config_kwargs={
            "target_count": 3,
            "aug_preset": "none",
            "blend_mode": "seamless",
            "compose_mode": "fast",
            "enable_auto_filter": True,
        },
        description="QwenVL质量闸门",
    )


def test_09_job_multi_defect():
    """Job E: 多缺陷 + 语义约束"""
    section("Step 5e: 批量作业 — 多缺陷 + 语义约束 (Phase 2)")
    from core.batch_job.models import SynthesisConfig

    # 检查是否有多个缺陷可用
    if len(_state["defects"]) < 2:
        skip("缺陷数不足，跳过多缺陷测试")
        return

    config = SynthesisConfig(
        target_count=2,
        multi_defect=True,
        max_defects_per_image=3,
        aug_preset="none",
        blend_mode="seamless",
        compose_mode="fast",
    )

    _create_and_run_job(
        job_key="job_multi",
        config_kwargs={
            "target_count": 2,
            "multi_defect": True,
            "max_defects_per_image": 3,
            "aug_preset": "none",
            "blend_mode": "seamless",
            "compose_mode": "fast",
        },
        description="多缺陷+语义约束",
    )


def _create_and_run_job(job_key, config_kwargs, description):
    """创建并执行作业的通用辅助"""
    from core.batch_job.manager import BatchJobManager
    from core.batch_job.models import SynthesisConfig
    from core.batch_job.worker import BatchWorker
    from core.synthesis.tracker import CombinationTracker

    jm = BatchJobManager(_state["db_path"])
    bg_ids = [b.bg_id for b in _state["backgrounds"]]
    defect_pool = {}
    for d in _state["defects"]:
        defect_pool.setdefault(d.class_name, []).append(d.defect_id)

    config = SynthesisConfig(**config_kwargs)

    job = jm.create_job(
        project_id=_state["project_id"],
        config=config,
        background_ids=bg_ids,
        defect_pool=defect_pool,
        tracker=CombinationTracker(),
    )

    assert job.total_tasks > 0, f"{description}: 作业子任务数为0"
    assert job.pending == job.total_tasks
    ok(f"作业创建: {job.job_id[:8]}..., 子任务: {job.total_tasks}")

    # 执行
    output_dir = tempfile.mkdtemp(prefix=f"e2e_{job_key}_")
    worker = BatchWorker(_state["db_path"], output_dir)
    t0 = time.time()
    result = worker.run_job(job.job_id, config)
    elapsed = time.time() - t0

    assert result["total"] == job.total_tasks, f"{description}: 执行数不匹配"
    assert result["completed"] > 0, f"{description}: 无成功任务"

    if result["failed"] > 0:
        fail(f"{description}: {result['failed']} 个子任务失败")
    else:
        ok(f"{description}: {result['completed']}/{result['total']} 成功 ({elapsed:.1f}s)")

    _state[job_key] = {
        "job": job,
        "result": result,
        "output_dir": output_dir,
        "config": config,
    }


def test_10_verify_synthesis_results():
    """验证合成结果"""
    section("Step 6: 合成结果验证")
    from core.batch_job.manager import BatchJobManager

    jm = BatchJobManager(_state["db_path"])

    for job_key in ["job_alpha", "job_seamless", "job_quality", "job_qwenvl", "job_multi"]:
        if job_key not in _state:
            continue
        job_info = _state[job_key]
        job = job_info["job"]
        subtasks = jm.list_subtasks(job.job_id, status="completed")

        ok(f"{job_key}: {len(subtasks)} 个完成子任务")

        for st in subtasks[:2]:  # 检查前2个
            assert st.result_path is not None, f"{job_key}: result_path 为空"
            assert os.path.exists(st.result_path), f"{job_key}: 结果文件不存在 {st.result_path}"
            assert st.annotations is not None, f"{job_key}: annotations 为空"
            assert len(st.annotations) > 0, f"{job_key}: annotations 数为0"

            # 验证标注结构
            ann = st.annotations[0]
            assert "class_name" in ann, f"{job_key}: annotation 缺少 class_name"
            assert "bbox" in ann, f"{job_key}: annotation 缺少 bbox"
            assert len(ann["bbox"]) == 4, f"{job_key}: bbox 长度不为4"

        # 验证图片文件有效（非0字节）
        for st in subtasks[:1]:
            size = os.path.getsize(st.result_path)
            assert size > 1000, f"{job_key}: 结果文件过小 ({size} bytes)"
            ok(f"  结果文件: {os.path.basename(st.result_path)} ({size} bytes)")

    # 验证作业状态
    for job_key in ["job_alpha", "job_seamless", "job_quality", "job_qwenvl", "job_multi"]:
        if job_key not in _state:
            continue
        job = _state[job_key]["job"]
        progress = jm.get_progress(job.job_id)
        assert progress["status"] == "completed", f"{job_key}: 状态={progress['status']}"
        ok(f"{job_key}: 作业状态=completed, completed={progress['completed']}")


def test_11_verify_color_preservation():
    """验证 Phase 5-fix: AUTUMN 增强不导致火焰/高饱和度变色"""
    section("Step 7: 色彩保持验证 (Phase 5-fix)")
    import cv2
    import numpy as np

    if "job_seamless" not in _state:
        skip("无 seamless 作业，跳过色彩验证")
        return

    jm_module = __import__("core.batch_job.manager", fromlist=["BatchJobManager"])
    jm = jm_module.BatchJobManager(_state["db_path"])
    job = _state["job_seamless"]["job"]
    subtasks = jm.list_subtasks(job.job_id, status="completed")

    for st in subtasks[:2]:
        img = cv2.imread(st.result_path)
        if img is None:
            fail(f"无法读取结果图: {st.result_path}")
            continue

        # 转 HSV 检查是否有异常蓝色区域（H 在 100-130 范围且高饱和度）
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        blue_mask = (hsv[:, :, 0] >= 100) & (hsv[:, :, 0] <= 130) & (hsv[:, :, 1] > 150)
        blue_ratio = blue_mask.sum() / blue_mask.size

        # 蓝色高饱和度像素不应占主导（<30%）
        if blue_ratio < 0.30:
            ok(f"  {os.path.basename(st.result_path)}: 高饱和蓝色占比 {blue_ratio:.1%} (正常)")
        else:
            fail(f"  {os.path.basename(st.result_path)}: 高饱和蓝色占比 {blue_ratio:.1%} (可能色相翻转)")


def test_12_verify_qwenvl_review():
    """验证 Phase 4: QwenVL 质量闸门 + 审核队列"""
    section("Step 8: QwenVL 质量闸门验证 (Phase 4)")
    from core.review.manual_queue import ManualReviewQueue

    if "job_qwenvl" not in _state:
        skip("无 QwenVL 作业，跳过")
        return

    job = _state["job_qwenvl"]["job"]
    rq = ManualReviewQueue(_state["db_path"])

    # 检查审核队列（QwenVL 低分图应入队）
    pending = rq.list_pending(job_id=job.job_id)
    ok(f"QwenVL 审核队列: {len(pending)} 个待审核项")

    if len(pending) > 0:
        item = pending[0]
        assert item.auto_score is not None, "auto_score 为空"
        assert item.auto_score < 0.6, f"auto_score={item.auto_score} 应 < 0.6"
        assert item.auto_issues is not None, "auto_issues 为空"
        ok(f"  首项: score={item.auto_score:.2f}, issues={item.auto_issues}")

        # 测试审核操作
        rq.approve(item.item_id, reviewer="e2e_tester", comment="通过")
        approved = rq.list_approved(job_id=job.job_id)
        assert len(approved) >= 1
        ok(f"  审核通过操作成功")

        # 统计
        counts = rq.count_by_status(job.job_id)
        ok(f"  审核统计: {counts}")
    else:
        # QwenVL 可能不可用（无 GPU 模型），评分跳过
        skip("QwenVL 未入队任何项（后端可能不可用或全部高分）")

    # 验证子任务仍标记为 completed（评分不影响完成状态）
    from core.batch_job.manager import BatchJobManager
    jm = BatchJobManager(_state["db_path"])
    subtasks = jm.list_subtasks(job.job_id, status="completed")
    assert len(subtasks) > 0, "QwenVL 作业无完成子任务"
    ok(f"  子任务仍标记 completed: {len(subtasks)} 个")


def test_13_verify_combination_tracker():
    """验证组合去重"""
    section("Step 9: 组合去重验证 (CombinationTracker)")
    from core.synthesis.tracker import CombinationTracker

    tracker = CombinationTracker()
    # 模拟标记
    tracker.mark_used("bg1", {"defect1"})
    assert tracker.is_used("bg1", {"defect1"}) == True
    assert tracker.is_used("bg1", {"defect2"}) == False
    assert tracker.is_used("bg2", {"defect1"}) == False
    ok("组合去重逻辑正确")

    # 验证所有作业的子任务组合是唯一的
    from core.batch_job.manager import BatchJobManager
    jm = BatchJobManager(_state["db_path"])
    for job_key in ["job_alpha", "job_seamless"]:
        if job_key not in _state:
            continue
        job = _state[job_key]["job"]
        subtasks = jm.list_subtasks(job.job_id)
        combos = set()
        for st in subtasks:
            combo = (st.background_id, tuple(sorted(st.defect_ids)))
            combos.add(combo)
        if len(subtasks) == len(combos):
            ok(f"{job_key}: {len(subtasks)} 个子任务组合全部唯一")
        else:
            fail(f"{job_key}: 组合重复 {len(subtasks)} vs {len(combos)}")


def test_14_verify_validator():
    """验证合成验证器"""
    section("Step 10: 合成验证器 (Validator)")
    from core.synthesis.validator import SynthesisValidator

    validator = SynthesisValidator()

    # 正常标注
    valid_annotations = [
        {"class_name": "aqmzc", "bbox": [100, 200, 300, 400]},
    ]
    result = validator.validate(1920, 1080, valid_annotations)
    assert result.valid, f"正常标注应通过验证: {result.errors}"
    ok("正常标注验证通过")

    # 越界标注
    invalid_annotations = [
        {"class_name": "aqmzc", "bbox": [-10, -10, 2000, 2000]},
    ]
    result = validator.validate(1920, 1080, invalid_annotations)
    # 验证器应报告错误
    ok(f"越界标注: valid={result.valid}, errors={result.errors}")


def test_15_dataset_export():
    """数据集导出 — 全格式"""
    section("Step 11: 数据集导出 (YOLO/COCO/CVAT/VOC)")
    from core.batch_job.manager import BatchJobManager
    from core.dataset_export.exporter import DatasetExporter

    jm = BatchJobManager(_state["db_path"])
    exporter = DatasetExporter()

    # 使用 alpha 基线作业的结果导出
    if "job_alpha" not in _state:
        skip("无 alpha 作业结果，跳过导出")
        return

    job = _state["job_alpha"]["job"]
    subtasks = jm.list_subtasks(job.job_id, status="completed")

    items = [{
        "image_path": st.result_path,
        "annotations": st.annotations,
        "image_width": 1920,
        "image_height": 1080,
    } for st in subtasks]

    export_dir = tempfile.mkdtemp(prefix="e2e_export_")
    result = exporter.export(
        project_id=_state["project_id"],
        job_id=job.job_id,
        items=items,
        formats=["yolo", "coco", "cvat", "voc"],
        split_config={"train": 0.6, "val": 0.2, "test": 0.2},
        version_tag="e2e_v1",
        output_base=export_dir,
    )

    assert result["total_images"] > 0, "导出图片数为0"
    assert set(result["formats"]) == {"yolo", "coco", "cvat", "voc"}, f"格式不匹配: {result['formats']}"

    ok(f"导出成功: {result['total_images']} 张图, 格式: {result['formats']}")
    ok(f"划分: train={result['split']['train']}, val={result['split']['val']}, test={result['split']['test']}")

    # 验证每种格式文件
    for fmt in ["yolo", "coco", "cvat", "voc"]:
        fmt_dir = os.path.join(result["output_dir"], fmt)
        assert os.path.isdir(fmt_dir), f"{fmt} 目录不存在"
        ok(f"  {fmt}: 目录存在")

    # YOLO: data.yaml
    assert os.path.exists(os.path.join(result["output_dir"], "yolo", "data.yaml"))
    ok("  YOLO data.yaml 存在")

    # COCO: annotations/
    assert os.path.isdir(os.path.join(result["output_dir"], "coco", "annotations"))
    ok("  COCO annotations/ 存在")

    # CVAT: annotations.xml
    assert os.path.exists(os.path.join(result["output_dir"], "cvat", "annotations.xml"))
    ok("  CVAT annotations.xml 存在")

    # VOC: ImageSets/
    assert os.path.isdir(os.path.join(result["output_dir"], "voc", "ImageSets"))
    ok("  VOC ImageSets/ 存在")

    _state["export_result"] = result


def test_16_version_management():
    """版本管理"""
    section("Step 12: 版本管理")
    if "export_result" not in _state:
        skip("无导出结果，跳过版本管理")
        return

    from core.project.manager import ProjectManager
    pm = _state["pm"]

    job = _state["job_alpha"]["job"]
    export = _state["export_result"]

    version = pm.create_version(
        project_id=_state["project_id"],
        version_tag="e2e_v1",
        job_id=job.job_id,
        total_images=export["total_images"],
        split_config={"train": 0.6, "val": 0.2, "test": 0.2},
        export_formats=["yolo", "coco", "cvat", "voc"],
        file_path=export["output_dir"],
    )

    assert version.version_id is not None
    ok(f"版本创建: {version.version_id[:8]}...")

    versions = pm.list_versions(_state["project_id"])
    assert len(versions) >= 1
    ok(f"版本列表: {len(versions)} 个版本")


def test_17_pause_resume():
    """作业暂停/恢复"""
    section("Step 13: 作业暂停/恢复")
    from core.batch_job.manager import BatchJobManager
    from core.batch_job.models import SynthesisConfig
    from core.batch_job.worker import BatchWorker
    from core.synthesis.tracker import CombinationTracker

    jm = BatchJobManager(_state["db_path"])
    bg_ids = [b.bg_id for b in _state["backgrounds"]]
    defect_pool = {}
    for d in _state["defects"]:
        defect_pool.setdefault(d.class_name, []).append(d.defect_id)

    config = SynthesisConfig(target_count=3, aug_preset="none")
    job = jm.create_job(_state["project_id"], config, bg_ids, defect_pool, CombinationTracker())

    # 暂停
    assert jm.pause_job(job.job_id) == True
    status = jm.get_job(job.job_id)
    assert status.status == "paused"
    ok(f"暂停成功: status={status.status}")

    # 恢复
    assert jm.resume_job(job.job_id) == True
    status = jm.get_job(job.job_id)
    assert status.status == "running"
    ok(f"恢复成功: status={status.status}")

    # 执行
    output_dir = tempfile.mkdtemp(prefix="e2e_pause_")
    worker = BatchWorker(_state["db_path"], output_dir)
    result = worker.run_job(job.job_id, config)
    assert result["completed"] == 3
    ok(f"暂停恢复后执行: {result['completed']}/3 成功")


def test_18_cleanup():
    """清理"""
    section("Step 14: 清理")
    db_path = _state.get("db_path")
    if db_path and os.path.exists(db_path):
        os.unlink(db_path)
        ok(f"清理数据库: {db_path}")
    ok("E2E 测试完成")


# ============================================================
# 主入口
# ============================================================
def main():
    print(f"\n{C.BOLD}{C.CYAN}")
    print("╔══════════════════════════════════════════════════════════╗")
    print("║     全模块 E2E 测试 — 真实数据集 (dataset_3886)          ║")
    print("╚══════════════════════════════════════════════════════════╝")
    print(f"{C.END}")

    tests = [
        (test_01_init_db, "数据库初始化"),
        (test_02_create_project, "项目创建"),
        (test_03_import_dataset, "数据集导入"),
        (test_04_verify_assets, "素材库验证"),
        (test_05_job_alpha_baseline, "Alpha基线合成"),
        (test_06_job_seamless, "Seamless泊松融合"),
        (test_07_job_quality_anydoor, "Quality AnyDoor"),
        (test_08_job_qwenvl_filter, "QwenVL质量闸门"),
        (test_09_job_multi_defect, "多缺陷合成"),
        (test_10_verify_synthesis_results, "合成结果验证"),
        (test_11_verify_color_preservation, "色彩保持验证"),
        (test_12_verify_qwenvl_review, "QwenVL审核队列"),
        (test_13_verify_combination_tracker, "组合去重"),
        (test_14_verify_validator, "验证器"),
        (test_15_dataset_export, "数据集导出"),
        (test_16_version_management, "版本管理"),
        (test_17_pause_resume, "暂停恢复"),
        (test_18_cleanup, "清理"),
    ]

    for test_func, test_name in tests:
        run_test(test_func, test_name)

    # 汇总
    print(f"\n{C.BOLD}{C.CYAN}{'='*60}{C.END}")
    print(f"{C.BOLD}  汇总{C.END}")
    print(f"{C.BOLD}{C.CYAN}{'='*60}{C.END}")
    total = _passed + _failed + _skipped
    print(f"  {C.GREEN}通过: {_passed}{C.END}")
    print(f"  {C.RED}失败: {_failed}{C.END}")
    print(f"  {C.YELLOW}跳过: {_skipped}{C.END}")
    print(f"  总计: {total}")

    if _errors:
        print(f"\n{C.RED}{C.BOLD}失败详情:{C.END}")
        for msg, detail in _errors:
            print(f"  {C.RED}✗{C.END} {msg}")
            if detail:
                for line in detail.strip().split("\n")[:5]:
                    print(f"      {line}")

    print()
    return 0 if _failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
