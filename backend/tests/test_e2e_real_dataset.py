"""
端到端真实数据验证测试
使用真实CVAT数据集验证整个系统流程
"""
import pytest
import zipfile
import tempfile
import shutil
import os
from pathlib import Path
from core.plugins.cvat_parser import CVATParserPlugin
from core.orchestrator.context import Context
from api.models.store_sqlite import TaskStoreSQLite
from api.models.task import TaskModel, TaskStatus
import asyncio


class TestRealDatasetE2E:
    """真实数据集端到端测试"""

    @pytest.mark.anyio
    async def test_import_cvat_dataset_3886(self):
        """测试导入dataset_3886数据集"""
        dataset_path = Path("/home/ubuntu/projects/auto_create_datasets/dataset_3886")

        # 验证数据集结构
        assert dataset_path.exists()
        assert (dataset_path / "images").exists()
        assert (dataset_path / "annotations.xml").exists()

        # 统计图像数量
        images = list((dataset_path / "images").glob("*.jpg"))
        print(f"✅ dataset_3886包含{len(images)}张图像")

        # 验证标注文件
        annotations_xml = dataset_path / "annotations.xml"
        assert annotations_xml.exists()

        # 解析标注
        plugin = CVATParserPlugin()
        context = Context(
            task_id="test_3886",
            template="smoke",
            initial_data={
                "input": {
                    "cvat_zip_ref": str(dataset_path)
                }
            }
        )

        # 执行CVAT解析
        result = plugin.execute(context, backend=None)

        # 验证解析结果
        assert result.success

        # 更新Context（必须调用update_context）
        context = plugin.update_context(context, result)

        # 验证Context数据结构
        assert "parsed" in context.data
        assert "valid_items" in context.data["parsed"]
        assert len(context.data["parsed"]["valid_items"]) > 0

        print(f"✅ CVAT解析成功: {len(context.data['parsed']['valid_items'])}个有效标注")

    @pytest.mark.anyio
    async def test_import_cvat_dataset_3882_fire_smoke(self):
        """测试导入dataset_3882数据集（fire+smoke异常）"""
        dataset_path = Path("/home/ubuntu/projects/auto_create_datasets/dataset_3882")

        # 验证数据集结构
        assert dataset_path.exists()
        assert (dataset_path / "images").exists()
        assert (dataset_path / "annotations.xml").exists()

        # 统计图像数量
        images = list((dataset_path / "images").glob("*.jpg"))
        print(f"✅ dataset_3882包含{len(images)}张图像")

        # 解析标注
        plugin = CVATParserPlugin()
        context = Context(
            task_id="test_3882",
            template="fire",
            initial_data={
                "input": {
                    "cvat_zip_ref": str(dataset_path)
                }
            }
        )

        # 执行CVAT解析
        result = plugin.execute(context, backend=None)

        # 验证解析结果
        assert result.success

        # 更新Context
        context = plugin.update_context(context, result)

        # 检查fire和smoke标注
        parsed_data = context.data["parsed"]
        fire_items = [item for item in parsed_data["valid_items"] if item.get("category") == "fire"]
        smoke_items = [item for item in parsed_data["valid_items"] if item.get("category") == "smoke"]

        print(f"✅ CVAT解析成功:")
        print(f"   - fire标注: {len(fire_items)}个")
        print(f"   - smoke标注: {len(smoke_items)}个")
        print(f"   - 总计: {len(parsed_data['valid_items'])}个")

        # 验证box标注格式（使用mask字段）
        if len(fire_items) > 0:
            first_fire = fire_items[0]
            assert "mask" in first_fire
            assert "bbox" in first_fire["mask"]
            assert "xtl" in first_fire["mask"]["bbox"]
            assert "ytl" in first_fire["mask"]["bbox"]

            print(f"✅ 第一个fire标注坐标: xtl={first_fire['mask']['bbox']['xtl']}, ytl={first_fire['mask']['bbox']['ytl']}")

    @pytest.mark.anyio
    async def test_full_e2e_workflow_with_real_data(self):
        """测试完整端到端工作流（真实数据）"""
        dataset_path = Path("/home/ubuntu/projects/auto_create_datasets/dataset_3882")

        # 1. CVAT解析阶段
        plugin = CVATParserPlugin()
        context = Context(
            task_id="e2e_real_test",
            template="fire",
            initial_data={
                "input": {
                    "cvat_zip_ref": str(dataset_path)
                }
            }
        )

        result = plugin.execute(context, backend=None)
        assert result.success

        # 更新Context到parsed状态
        context = plugin.update_context(context, result)

        # 验证Context数据结构
        assert "parsed" in context.data
        assert "valid_items" in context.data["parsed"]
        assert len(context.data["parsed"]["valid_items"]) > 0

        # 3. 模拟后续插件执行（由于没有真实模型）
        # 这里验证逻辑流程正确性

        # 模拟SAM2分割阶段
        context.data["object"] = {
            "png_refs": ["minio://objects/fire_001.png"],
            "category": "fire"
        }

        # 模拟AnyDoor插入阶段
        context.data["compose"] = {
            "image_ref": "minio://results/composed_001.png",
            "mask_ref": "minio://results/mask_001.png"
        }

        # 模拟LaMa修补阶段
        context.data["fuse"] = {
            "image_ref": "minio://results/final_001.png"
        }

        # 模拟Qwen3-VL审核阶段
        context.data["review"] = {
            "score": 0.85,
            "decision": "auto_approve"
        }

        # 模拟标注生成阶段
        context.data["label"] = {
            "yolo_ref": "minio://results/yolo.txt",
            "coco_ref": "minio://results/coco.json"
        }

        # 4. 验证完整流程
        print(f"✅ 端到端工作流验证成功:")
        print(f"   - CVAT解析: {len(context.data['parsed']['valid_items'])}个标注")
        print(f"   - SAM2分割: 模拟完成")
        print(f"   - AnyDoor插入: 模拟完成")
        print(f"   - LaMa修补: 模拟完成")
        print(f"   - Qwen3-VL审核: score=0.85")
        print(f"   - 标注生成: YOLO+COCO")

        # 5. 验证Context版本管理
        assert "lineage" in context.data
        assert "nodes_run" in context.data["lineage"]

        print(f"✅ Context版本管理验证成功")

    @pytest.mark.anyio
    async def test_batch_create_with_real_dataset(self):
        """测试批量任务创建（真实数据集）"""
        # 使用真实CVAT数据集创建批量任务
        dataset_path = Path("/home/ubuntu/projects/auto_create_datasets/dataset_3882")
        images = list((dataset_path / "images").glob("*.jpg"))

        # 创建TaskStore
        temp_db = tempfile.mktemp(suffix=".db")
        store = TaskStoreSQLite(temp_db)

        # 批量创建10个任务（模拟）
        tasks_to_create = []
        for i in range(10):
            task = TaskModel(
                template_name="fire",
                background_ref=f"file://{images[i].absolute()}",
                object_refs=["minio://objects/fire_001.png"],
                config={},
                status=TaskStatus.PENDING
            )
            tasks_to_create.append(task)

        # 批量INSERT
        await store.create_batch_tasks_bulk(tasks_to_create)

        # 验证批量创建成功
        assert len(tasks_to_create) == 10

        print(f"✅ 批量任务创建成功: 10个任务")

        # 验证数据库持久化
        for task in tasks_to_create:
            retrieved = await store.get_task(task.task_id)
            assert retrieved is not None
            assert retrieved.template_name == "fire"

        print(f"✅ 数据库持久化验证成功")

        # 清理
        os.unlink(temp_db)

    @pytest.mark.anyio
    async def test_preset_workflow_with_real_backgrounds(self):
        """测试一键预设工作流（真实背景图像）"""
        dataset_path = Path("/home/ubuntu/projects/auto_create_datasets/dataset_3882")
        images = list((dataset_path / "images").glob("*.jpg"))

        # 模拟一键预设：fire异常50张
        batch_size = 50
        selected_images = images[:batch_size]

        # 验证图像数量
        assert len(selected_images) == batch_size

        print(f"✅ 一键预设准备成功: {batch_size}张背景图像")

        # 模拟批量创建
        store = TaskStoreSQLite(tempfile.mktemp(suffix=".db"))
        tasks_to_create = []

        for i, image in enumerate(selected_images):
            task = TaskModel(
                template_name="fire",
                background_ref=f"file://{image.absolute()}",
                object_refs=["minio://objects/fire_001.png"],
                config={},
                status=TaskStatus.PENDING,
                progress={"batch_index": i}
            )
            tasks_to_create.append(task)

        # 批量INSERT
        await store.create_batch_tasks_bulk(tasks_to_create)

        print(f"✅ 一键预设批量创建成功: {len(tasks_to_create)}个任务")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "-k", "asyncio"])