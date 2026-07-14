"""
E2E测试：完整批量任务创建流程
从CVAT数据集导入→批量任务创建
"""
import pytest
from pathlib import Path
from api.models.store_sqlite import TaskStoreSQLite
from api.models.dataset import DatasetModel, ImportModel
from core.utils.cvat_parser import extract_cvat_zip, parse_cvat_annotations, categorize_cvat_images
from api.models.task import TaskModel, TaskStatus
import tempfile
import os


@pytest.mark.anyio
async def test_e2e_cvat_import_to_batch_task():
    """测试完整流程：CVAT数据集导入→批量任务创建"""
    # 使用真实数据集（假设在远程服务器）
    dataset_path = Path("/home/ubuntu/projects/auto_create_datasets/dataset_3886")

    # 如果本地测试，使用模拟数据集
    if not dataset_path.exists():
        # 创建模拟CVAT数据集
        temp_dataset_dir = tempfile.mkdtemp(prefix='mock_cvat_')
        images_dir = Path(temp_dataset_dir) / "images"
        images_dir.mkdir(parents=True, exist_ok=True)

        # 创建模拟annotations.xml
        annotations_xml = """
        <annotations>
            <image id="0" name="test_0.jpg" width="1920" height="1080">
                <box label="smoking" xtl="100" ytl="200" xbr="300" ybr="400"/>
            </image>
            <image id="1" name="test_1.jpg" width="1920" height="1080">
                <box label="smoke" xtl="150" ytl="250" xbr="350" ybr="450"/>
            </image>
        </annotations>
        """

        with open(Path(temp_dataset_dir) / "annotations.xml", 'w', encoding='utf-8') as f:
            f.write(annotations_xml)

        # 创建模拟图片文件（空文件）
        for i in range(2):
            Path(images_dir / f"test_{i}.jpg").touch()

        dataset_path = Path(temp_dataset_dir)

    # Step 1: 解析CVAT数据集
    annotations_path = dataset_path / "annotations.xml"
    with open(annotations_path, 'r', encoding='utf-8') as f:
        xml_content = f.read()

    images = parse_cvat_annotations(xml_content)
    valid_images, rejected_images = categorize_cvat_images(images)

    # 验证解析结果
    assert len(images) >= 1
    assert len(valid_images) >= 1

    # Step 2: 创建数据集元数据
    temp_db = tempfile.mktemp(suffix=".db")
    store = TaskStoreSQLite(temp_db)

    dataset = DatasetModel(
        name="test_dataset_e2e",
        total_images=len(images),
        valid_annotations=len(valid_images),
        rejected_annotations=len(rejected_images),
        import_path=str(dataset_path),
        status="imported"
    )

    created_dataset = await store.create_dataset(dataset)
    assert created_dataset.dataset_id == dataset.dataset_id

    # Step 3: 从数据集创建批量任务
    tasks_to_create = []

    for image_id, cvat_image in images.items():
        if not cvat_image.has_annotations():
            continue

        # 提取背景图路径
        background_ref = f"file://{os.path.join(str(dataset_path), 'images', cvat_image.name)}"

        # 提取标注对象（多标签支持）
        object_refs = []
        for annotation in cvat_image.annotations:
            object_refs.append(f"cvat://{dataset.dataset_id}/{image_id}/{annotation.label}")

        # 创建任务
        first_label = cvat_image.annotations[0].label
        task = TaskModel(
            template_name=first_label,
            background_ref=background_ref,
            object_refs=object_refs,
            config={},
            status=TaskStatus.PENDING,
            progress={"dataset_id": dataset.dataset_id, "image_id": image_id}
        )
        tasks_to_create.append(task)

    # 批量INSERT
    await store.create_batch_tasks_bulk(tasks_to_create)

    # 验证批量任务创建
    assert len(tasks_to_create) >= 1
    for task in tasks_to_create:
        retrieved = await store.get_task(task.task_id)
        assert retrieved is not None
        assert retrieved.template_name in ["smoking", "smoke"]
        assert retrieved.progress.get("dataset_id") == dataset.dataset_id

    print(f"✅ E2E测试成功：创建了{len(tasks_to_create)}个批量任务")

    # 清理
    os.unlink(temp_db)


@pytest.mark.anyio
async def test_multi_label_dataset_support():
    """测试多标签数据集支持"""
    # 创建模拟多标签数据集
    temp_dataset_dir = tempfile.mkdtemp(prefix='multi_label_')
    images_dir = Path(temp_dataset_dir) / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    # 创建包含多个标签的annotations.xml
    annotations_xml = """
    <annotations>
        <image id="0" name="multi_0.jpg" width="1920" height="1080">
            <box label="smoking" xtl="100" ytl="200" xbr="300" ybr="400"/>
            <box label="smoke" xtl="150" ytl="250" xbr="350" ybr="450"/>
            <box label="phone" xtl="200" ytl="300" xbr="400" ybr="500"/>
        </image>
    </annotations>
    """

    with open(Path(temp_dataset_dir) / "annotations.xml", 'w', encoding='utf-8') as f:
        f.write(annotations_xml)

    # 创建模拟图片文件
    Path(images_dir / "multi_0.jpg").touch()

    # 解析多标签数据集
    with open(Path(temp_dataset_dir) / "annotations.xml", 'r', encoding='utf-8') as f:
        xml_content = f.read()

    images = parse_cvat_annotations(xml_content)

    # 验证多标签支持
    assert len(images) == 1
    assert len(images[0].annotations) == 3
    assert images[0].annotations[0].label == "smoking"
    assert images[0].annotations[1].label == "smoke"
    assert images[0].annotations[2].label == "phone"

    print(f"✅ 多标签数据集支持验证成功：支持smoking、smoke、phone标签")

    # 清理
    os.rmdir(images_dir)
    os.rmdir(temp_dataset_dir)