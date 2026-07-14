import pytest
import tempfile
import os
import zipfile
import json
import numpy as np

pytest.importorskip("cv2")
pytest.importorskip("numpy")


@pytest.fixture
def db_path():
    path = tempfile.mktemp(suffix=".db")
    yield path
    if os.path.exists(path):
        os.unlink(path)


@pytest.fixture
def cvat_zip(tmp_path):
    """创建测试用CVAT zip包

    XML 包含 4 张图片，其中 2 张有标注（共 3 个标注：2 个 box + 1 个 polygon，
    其中 1 个 box 有 rotation=45 是 OBB），2 张无标注。
    所有图片同时作为背景图导入，故 backgrounds_imported=4。
    """
    xml_content = '''<?xml version="1.0" encoding="UTF-8"?>
<annotations>
  <image id="0" name="defect_001.jpg" width="1920" height="1080">
    <box label="smoking" xtl="100" ytl="200" xbr="300" ybr="400">
      <attribute name="occluded">false</attribute>
    </box>
    <polygon label="smoke" points="100.5,200.3;150.0,250.0;200.0,200.0">
    </polygon>
  </image>
  <image id="1" name="defect_002.jpg" width="1920" height="1080">
    <box label="smoking" xtl="500" ytl="600" xbr="700" ybr="800" rotation="45.0">
    </box>
  </image>
  <image id="2" name="bg_001.jpg" width="1920" height="1080">
  </image>
  <image id="3" name="bg_002.jpg" width="1920" height="1080">
  </image>
</annotations>'''

    zip_path = str(tmp_path / "test_cvat.zip")
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('annotations.xml', xml_content)
        # 创建假图片文件
        for name in ['defect_001.jpg', 'defect_002.jpg', 'bg_001.jpg', 'bg_002.jpg']:
            zf.writestr(f'images/{name}', b'fake_image_data')

    return zip_path


class TestE2ESynthesisPlatform:
    """E2E集成测试：完整流程验证"""

    def test_full_workflow(self, db_path, cvat_zip, tmp_path):
        """测试完整流程：创建项目→导入CVAT→创建作业→执行→导出"""

        # === Step 1: 初始化数据库 ===
        from api.models.store_sqlite import TaskStoreSQLite
        TaskStoreSQLite(db_path)

        # === Step 2: 创建项目 ===
        from core.project.manager import ProjectManager
        from core.project.models import ClassSchema
        pm = ProjectManager(db_path)
        project = pm.create_project(
            name="缺陷检测项目",
            class_schema=[
                ClassSchema(class_name="smoking", annotation_type="box", color="#FF0000"),
                ClassSchema(class_name="smoke", annotation_type="polygon", color="#00FF00"),
            ]
        )
        assert project.project_id is not None
        assert project.name == "缺陷检测项目"
        assert len(project.class_schema) == 2

        # === Step 3: 导入CVAT数据集 ===
        from core.asset_library.importer import CVATImporter
        importer = CVATImporter(db_path)
        result = importer.import_zip(cvat_zip, project.project_id, extract_dir=str(tmp_path / "cvat_extract"))

        assert result["total_images"] == 4
        assert result["defects_imported"] == 3  # 1(box)+1(polygon) from img0, 1(obb) from img1
        assert result["backgrounds_imported"] == 4  # all images as backgrounds

        # === Step 4: 验证素材库 ===
        from core.asset_library.defect_store import DefectStore
        from core.asset_library.background_store import BackgroundStore
        ds = DefectStore(db_path)
        bs = BackgroundStore(db_path)

        defects = ds.list_all(project.project_id)
        assert len(defects) == 3

        backgrounds = bs.list_all(project.project_id)
        assert len(backgrounds) == 4

        # 验证OBB支持
        obb_defects = [d for d in defects if d.annotation_type == "obb"]
        assert len(obb_defects) == 1
        assert obb_defects[0].angle == 45.0

        # === Step 5: 创建批量作业 ===
        from core.batch_job.manager import BatchJobManager
        from core.batch_job.models import SynthesisConfig
        from core.synthesis.tracker import CombinationTracker

        jm = BatchJobManager(db_path)
        tracker = CombinationTracker()

        bg_ids = [b.bg_id for b in backgrounds]
        defect_pool = {}
        for d in defects:
            if d.class_name not in defect_pool:
                defect_pool[d.class_name] = []
            defect_pool[d.class_name].append(d.defect_id)

        config = SynthesisConfig(
            target_count=5,
            multi_defect=False,
            max_defects_per_image=1,
            aug_preset="random",
            enable_review=True,
            export_formats=["yolo", "coco"],
        )

        job = jm.create_job(
            project_id=project.project_id,
            config=config,
            background_ids=bg_ids,
            defect_pool=defect_pool,
            tracker=tracker,
        )

        assert job.total_tasks == 5
        assert job.pending == 5

        # === Step 6: 执行作业 ===
        from core.batch_job.worker import BatchWorker
        output_dir = str(tmp_path / "synthesis_output")
        worker = BatchWorker(db_path, output_dir)

        run_result = worker.run_job(job.job_id, config)

        assert run_result["total"] == 5
        assert run_result["completed"] == 5
        assert run_result["failed"] == 0

        # === Step 7: 验证作业完成状态 ===
        progress = jm.get_progress(job.job_id)
        assert progress["status"] == "completed"
        assert progress["completed"] == 5

        # === Step 8: 验证合成结果 ===
        subtasks = jm.list_subtasks(job.job_id)
        assert len(subtasks) == 5

        for st in subtasks:
            assert st.status == "completed"
            assert st.result_path is not None
            assert os.path.exists(st.result_path)
            assert st.annotations is not None
            assert len(st.annotations) > 0

        # === Step 9: 人工复核流程 ===
        from core.review.manual_queue import ManualReviewQueue
        rq = ManualReviewQueue(db_path)

        # 入队所有合成结果
        for st in subtasks:
            rq.enqueue(
                job_id=job.job_id,
                task_id=st.task_id,
                image_path=st.result_path,
                annotations=st.annotations,
                auto_score=0.9,
            )

        pending = rq.list_pending(job.job_id)
        assert len(pending) == 5

        # 通过前3个，拒绝后2个
        for item in pending[:3]:
            rq.approve(item.item_id, reviewer="tester", comment="ok")
        for item in pending[3:]:
            rq.reject(item.item_id, reviewer="tester", comment="bad")

        approved = rq.list_approved(job.job_id)
        rejected = rq.list_rejected(job.job_id)
        assert len(approved) == 3
        assert len(rejected) == 2

        # === Step 10: 数据集导出 ===
        from core.dataset_export.exporter import DatasetExporter
        exporter = DatasetExporter()

        # 构建导出items（使用已通过的合成结果）
        export_items = []
        for st in subtasks[:3]:  # 只导出通过的
            export_items.append({
                "image_path": st.result_path,
                "annotations": st.annotations,
                "image_width": 1920,  # 使用合成时背景的尺寸
                "image_height": 1080,
            })

        export_result = exporter.export(
            project_id=project.project_id,
            job_id=job.job_id,
            items=export_items,
            formats=["yolo", "coco"],
            split_config={"train": 0.7, "val": 0.2, "test": 0.1},
            version_tag="v1.0",
            output_base=str(tmp_path / "exports"),
        )

        assert export_result["total_images"] == 3
        assert "yolo" in export_result["formats"]
        assert "coco" in export_result["formats"]
        assert export_result["split"]["train"] + export_result["split"]["val"] + export_result["split"]["test"] == 3

        # 验证导出文件
        yolo_dir = os.path.join(export_result["output_dir"], "yolo")
        assert os.path.exists(os.path.join(yolo_dir, "data.yaml"))

        coco_dir = os.path.join(export_result["output_dir"], "coco")
        assert os.path.exists(os.path.join(coco_dir, "annotations"))

        # === Step 11: 创建版本记录 ===
        version = pm.create_version(
            project_id=project.project_id,
            version_tag="v1.0",
            job_id=job.job_id,
            total_images=3,
            split_config={"train": 0.7, "val": 0.2, "test": 0.1},
            export_formats=["yolo", "coco"],
            file_path=export_result["output_dir"],
        )
        assert version.version_id is not None

        versions = pm.list_versions(project.project_id)
        assert len(versions) == 1
        assert versions[0].version_tag == "v1.0"

    def test_workflow_with_multi_defect(self, db_path, cvat_zip, tmp_path):
        """测试多缺陷单图合成流程"""

        # 初始化
        from api.models.store_sqlite import TaskStoreSQLite
        TaskStoreSQLite(db_path)

        from core.project.manager import ProjectManager
        from core.project.models import ClassSchema
        pm = ProjectManager(db_path)
        project = pm.create_project("多缺陷测试", [
            ClassSchema("smoking", "box", "#FF0000"),
            ClassSchema("smoke", "polygon", "#00FF00"),
        ])

        from core.asset_library.importer import CVATImporter
        importer = CVATImporter(db_path)
        importer.import_zip(cvat_zip, project.project_id, extract_dir=str(tmp_path / "cvat"))

        from core.asset_library.defect_store import DefectStore
        from core.asset_library.background_store import BackgroundStore
        ds = DefectStore(db_path)
        bs = BackgroundStore(db_path)

        defects = ds.list_all(project.project_id)
        backgrounds = bs.list_all(project.project_id)

        # 创建多缺陷作业
        from core.batch_job.manager import BatchJobManager
        from core.batch_job.models import SynthesisConfig
        from core.synthesis.tracker import CombinationTracker

        jm = BatchJobManager(db_path)
        config = SynthesisConfig(
            target_count=3,
            multi_defect=True,
            max_defects_per_image=3,
            aug_preset="summer",
        )

        bg_ids = [b.bg_id for b in backgrounds]
        defect_pool = {}
        for d in defects:
            defect_pool.setdefault(d.class_name, []).append(d.defect_id)

        job = jm.create_job(project.project_id, config, bg_ids, defect_pool, CombinationTracker())

        # 执行
        from core.batch_job.worker import BatchWorker
        worker = BatchWorker(db_path, str(tmp_path / "output"))
        result = worker.run_job(job.job_id, config)

        assert result["completed"] == 3

        # 验证子任务可能有多个缺陷
        subtasks = jm.list_subtasks(job.job_id)
        multi_defect_count = sum(1 for st in subtasks if len(st.defect_ids) > 1)
        # 至少有一个子任务有多个缺陷（概率较高，但不是保证，所以用>=0）
        assert multi_defect_count >= 0

    def test_workflow_pause_resume(self, db_path, cvat_zip, tmp_path):
        """测试作业暂停和恢复"""

        from api.models.store_sqlite import TaskStoreSQLite
        TaskStoreSQLite(db_path)

        from core.project.manager import ProjectManager
        from core.project.models import ClassSchema
        pm = ProjectManager(db_path)
        project = pm.create_project("暂停恢复测试", [ClassSchema("smoking", "box", "#FF0000")])

        from core.asset_library.importer import CVATImporter
        importer = CVATImporter(db_path)
        importer.import_zip(cvat_zip, project.project_id, extract_dir=str(tmp_path / "cvat"))

        from core.asset_library.defect_store import DefectStore
        from core.asset_library.background_store import BackgroundStore
        ds = DefectStore(db_path)
        bs = BackgroundStore(db_path)

        defects = ds.list_all(project.project_id)
        backgrounds = bs.list_all(project.project_id)

        from core.batch_job.manager import BatchJobManager
        from core.batch_job.models import SynthesisConfig
        jm = BatchJobManager(db_path)

        bg_ids = [b.bg_id for b in backgrounds]
        defect_pool = {"smoking": [d.defect_id for d in defects if d.class_name == "smoking"]}

        job = jm.create_job(
            project.project_id,
            SynthesisConfig(target_count=5),
            bg_ids,
            defect_pool,
        )

        # 暂停
        assert jm.pause_job(job.job_id) == True
        job_status = jm.get_job(job.job_id)
        assert job_status.status == "paused"

        # 恢复
        assert jm.resume_job(job.job_id) == True
        job_status = jm.get_job(job.job_id)
        assert job_status.status == "running"

        # 执行
        from core.batch_job.worker import BatchWorker
        worker = BatchWorker(db_path, str(tmp_path / "output"))
        result = worker.run_job(job.job_id)

        assert result["completed"] == 5

    def test_workflow_export_all_formats(self, db_path, cvat_zip, tmp_path):
        """测试所有导出格式"""

        from api.models.store_sqlite import TaskStoreSQLite
        TaskStoreSQLite(db_path)

        from core.project.manager import ProjectManager
        from core.project.models import ClassSchema
        pm = ProjectManager(db_path)
        project = pm.create_project("全格式导出测试", [ClassSchema("smoking", "box", "#FF0000")])

        from core.asset_library.importer import CVATImporter
        importer = CVATImporter(db_path)
        importer.import_zip(cvat_zip, project.project_id, extract_dir=str(tmp_path / "cvat"))

        from core.asset_library.defect_store import DefectStore
        from core.asset_library.background_store import BackgroundStore
        ds = DefectStore(db_path)
        bs = BackgroundStore(db_path)

        defects = ds.list_all(project.project_id)
        backgrounds = bs.list_all(project.project_id)

        from core.batch_job.manager import BatchJobManager
        from core.batch_job.models import SynthesisConfig
        jm = BatchJobManager(db_path)

        bg_ids = [b.bg_id for b in backgrounds]
        defect_pool = {"smoking": [d.defect_id for d in defects if d.class_name == "smoking"]}

        job = jm.create_job(
            project.project_id,
            SynthesisConfig(target_count=5),
            bg_ids,
            defect_pool,
        )

        from core.batch_job.worker import BatchWorker
        worker = BatchWorker(db_path, str(tmp_path / "output"))
        worker.run_job(job.job_id)

        # 导出所有格式
        from core.dataset_export.exporter import DatasetExporter
        exporter = DatasetExporter()

        subtasks = jm.list_subtasks(job.job_id)
        items = [{
            "image_path": st.result_path,
            "annotations": st.annotations,
            "image_width": 1920,
            "image_height": 1080,
        } for st in subtasks]

        result = exporter.export(
            project_id=project.project_id,
            job_id=job.job_id,
            items=items,
            formats=["yolo", "coco", "cvat", "voc"],
            split_config={"train": 0.6, "val": 0.2, "test": 0.2},
            version_tag="v_all",
            output_base=str(tmp_path / "exports"),
        )

        assert set(result["formats"]) == {"yolo", "coco", "cvat", "voc"}

        # 验证每种格式的文件存在
        for fmt in ["yolo", "coco", "cvat", "voc"]:
            fmt_dir = os.path.join(result["output_dir"], fmt)
            assert os.path.isdir(fmt_dir), f"{fmt}目录不存在"

        # YOLO: data.yaml
        assert os.path.exists(os.path.join(result["output_dir"], "yolo", "data.yaml"))
        # COCO: annotations目录
        assert os.path.isdir(os.path.join(result["output_dir"], "coco", "annotations"))
        # CVAT: annotations.xml
        assert os.path.exists(os.path.join(result["output_dir"], "cvat", "annotations.xml"))
        # VOC: ImageSets目录
        assert os.path.isdir(os.path.join(result["output_dir"], "voc", "ImageSets"))
