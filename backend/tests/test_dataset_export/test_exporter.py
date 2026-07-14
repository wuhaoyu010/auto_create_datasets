"""
数据集导出器测试

验证数据集划分、多格式导出（YOLO/COCO/CVAT/VOC）与打包功能。
"""
import json
import os
import xml.etree.ElementTree as ET
import zipfile

import pytest
import yaml

from core.dataset_export.exporter import DatasetExporter
from core.dataset_export.formatters.coco import COCOFormatter
from core.dataset_export.formatters.cvat import CVATFormatter
from core.dataset_export.formatters.voc import VOCFormatter
from core.dataset_export.formatters.yolo import YOLOFormatter
from core.dataset_export.packager import Packager
from core.dataset_export.splitter import DatasetSplitter


@pytest.fixture
def sample_items():
    """创建测试用的数据集项"""
    items = []
    for i in range(20):
        items.append({
            "image_path": f"/fake/path/img_{i}.jpg",
            "annotations": [
                {"class_name": "smoke", "bbox": [100, 200, 300, 400]},
                {"class_name": "smoking", "bbox": [500, 600, 700, 800]},
            ],
            "image_width": 1920,
            "image_height": 1080,
        })
    return items


@pytest.fixture
def exporter():
    return DatasetExporter()


@pytest.fixture
def tmp_output(tmp_path):
    return str(tmp_path / "exports")


# ---------------------------------------------------------------------------
# DatasetSplitter 测试
# ---------------------------------------------------------------------------


def test_splitter_basic(sample_items):
    """验证划分比例（20 项 7:2:1 → 14/4/2）"""
    splitter = DatasetSplitter()
    result = splitter.split(sample_items)

    assert len(result["train"]) == 14
    assert len(result["val"]) == 4
    assert len(result["test"]) == 2
    # 总数不变
    total = len(result["train"]) + len(result["val"]) + len(result["test"])
    assert total == len(sample_items)
    # 无重复项
    all_paths = []
    for split in ("train", "val", "test"):
        all_paths.extend(item["image_path"] for item in result[split])
    assert len(set(all_paths)) == len(sample_items)


def test_splitter_with_seed(sample_items):
    """使用相同 seed 验证可复现性"""
    splitter = DatasetSplitter()
    result1 = splitter.split(sample_items, seed=42)
    result2 = splitter.split(sample_items, seed=42)

    paths1 = [item["image_path"] for item in result1["train"]]
    paths2 = [item["image_path"] for item in result2["train"]]
    assert paths1 == paths2

    paths1 = [item["image_path"] for item in result1["val"]]
    paths2 = [item["image_path"] for item in result2["val"]]
    assert paths1 == paths2

    paths1 = [item["image_path"] for item in result1["test"]]
    paths2 = [item["image_path"] for item in result2["test"]]
    assert paths1 == paths2


# ---------------------------------------------------------------------------
# YOLOFormatter 测试
# ---------------------------------------------------------------------------


def test_yolo_formatter(sample_items, tmp_path):
    """导出 YOLO 格式，验证目录结构和 data.yaml"""
    formatter = YOLOFormatter()
    splitter = DatasetSplitter()
    split_data = splitter.split(sample_items, seed=42)
    output_dir = str(tmp_path / "yolo")

    yaml_path = formatter.format(output_dir, split_data, ["smoke", "smoking"])

    # 验证目录结构
    for split_name in ("train", "val", "test"):
        assert os.path.isdir(os.path.join(output_dir, "images", split_name))
        assert os.path.isdir(os.path.join(output_dir, "labels", split_name))

    # 验证 data.yaml
    assert os.path.isfile(yaml_path)
    with open(yaml_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    assert data["nc"] == 2
    assert data["names"] == ["smoke", "smoking"]
    assert data["train"] == "images/train"
    assert data["val"] == "images/val"
    assert data["test"] == "images/test"

    # 验证生成了标签文件
    train_labels = os.listdir(os.path.join(output_dir, "labels", "train"))
    assert len(train_labels) == 14


def test_yolo_label_format(tmp_path):
    """验证 YOLO 标签文件内容（归一化坐标）"""
    formatter = YOLOFormatter()
    items = [
        {
            "image_path": "/fake/path/img_0.jpg",
            "annotations": [
                {"class_name": "smoke", "bbox": [100, 200, 300, 400]},
                {"class_name": "smoking", "bbox": [500, 600, 700, 800]},
            ],
            "image_width": 1920,
            "image_height": 1080,
        }
    ]
    split_data = {"train": items, "val": [], "test": []}
    output_dir = str(tmp_path / "yolo")

    formatter.format(output_dir, split_data, ["smoke", "smoking"])

    label_file = os.path.join(output_dir, "labels", "train", "img_0.txt")
    assert os.path.isfile(label_file)

    with open(label_file, "r", encoding="utf-8") as f:
        lines = f.read().strip().split("\n")

    assert len(lines) == 2

    # 第一行: smoke → class_id 0（标签保留 6 位小数，容差放宽到 1e-5）
    parts = lines[0].split()
    assert len(parts) == 5
    assert parts[0] == "0"
    cx, cy, w, h = (float(x) for x in parts[1:])
    assert cx == pytest.approx(200 / 1920, abs=1e-5)
    assert cy == pytest.approx(300 / 1080, abs=1e-5)
    assert w == pytest.approx(200 / 1920, abs=1e-5)
    assert h == pytest.approx(200 / 1080, abs=1e-5)

    # 第二行: smoking → class_id 1
    parts = lines[1].split()
    assert parts[0] == "1"
    cx, cy, w, h = (float(x) for x in parts[1:])
    assert cx == pytest.approx(600 / 1920, abs=1e-5)
    assert cy == pytest.approx(700 / 1080, abs=1e-5)
    assert w == pytest.approx(200 / 1920, abs=1e-5)
    assert h == pytest.approx(200 / 1080, abs=1e-5)


# ---------------------------------------------------------------------------
# COCOFormatter 测试
# ---------------------------------------------------------------------------


def test_coco_formatter(sample_items, tmp_path):
    """导出 COCO 格式，验证 JSON 结构"""
    formatter = COCOFormatter()
    splitter = DatasetSplitter()
    split_data = splitter.split(sample_items, seed=42)
    output_dir = str(tmp_path / "coco")

    json_paths = formatter.format(output_dir, split_data, ["smoke", "smoking"])

    # 验证生成了 3 个 JSON 文件
    assert len(json_paths) == 3
    for jp in json_paths:
        assert os.path.isfile(jp)

    # 验证 annotations 目录
    assert os.path.isdir(os.path.join(output_dir, "annotations"))
    assert os.path.isdir(os.path.join(output_dir, "images"))

    for jp in json_paths:
        with open(jp, "r", encoding="utf-8") as f:
            data = json.load(f)
        # 验证 JSON 顶层结构
        assert "info" in data
        assert "licenses" in data
        assert "images" in data
        assert "annotations" in data
        assert "categories" in data
        # 验证 categories
        assert len(data["categories"]) == 2
        assert data["categories"][0]["name"] == "smoke"
        assert data["categories"][1]["name"] == "smoking"
        assert data["categories"][0]["id"] == 1
        assert data["categories"][1]["id"] == 2


def test_coco_annotations(tmp_path):
    """验证 COCO annotations 的完整字段"""
    formatter = COCOFormatter()
    items = [
        {
            "image_path": "/fake/path/img_0.jpg",
            "annotations": [
                {"class_name": "smoke", "bbox": [100, 200, 300, 400]},
            ],
            "image_width": 1920,
            "image_height": 1080,
        }
    ]
    split_data = {"train": items, "val": [], "test": []}
    output_dir = str(tmp_path / "coco")

    formatter.format(output_dir, split_data, ["smoke"])

    json_path = os.path.join(output_dir, "annotations", "instances_train.json")
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # 验证 images
    assert len(data["images"]) == 1
    img = data["images"][0]
    assert img["file_name"] == "img_0.jpg"
    assert img["width"] == 1920
    assert img["height"] == 1080

    # 验证 annotations
    assert len(data["annotations"]) == 1
    ann = data["annotations"][0]
    assert "id" in ann
    assert "image_id" in ann
    assert "category_id" in ann
    assert "bbox" in ann
    assert "area" in ann
    assert "segmentation" in ann
    assert "iscrowd" in ann

    # bbox: [x, y, width, height]
    assert ann["bbox"] == [100, 200, 200, 200]
    assert ann["area"] == 40000
    assert ann["segmentation"] == []
    assert ann["iscrowd"] == 0
    assert ann["category_id"] == 1  # smoke → id 1
    assert ann["image_id"] == img["id"]


# ---------------------------------------------------------------------------
# CVATFormatter 测试
# ---------------------------------------------------------------------------


def test_cvat_formatter(sample_items, tmp_path):
    """导出 CVAT XML，验证 XML 结构"""
    formatter = CVATFormatter()
    splitter = DatasetSplitter()
    split_data = splitter.split(sample_items, seed=42)
    output_dir = str(tmp_path / "cvat")

    xml_path = formatter.format(output_dir, split_data, ["smoke", "smoking"])

    assert os.path.isfile(xml_path)
    assert os.path.isdir(os.path.join(output_dir, "images"))

    tree = ET.parse(xml_path)
    root = tree.getroot()

    assert root.tag == "annotations"
    images = root.findall("image")
    # 所有图片（train+val+test）都写入同一个 XML
    assert len(images) == len(sample_items)

    for img_elem in images:
        assert "id" in img_elem.attrib
        assert "name" in img_elem.attrib
        assert "width" in img_elem.attrib
        assert "height" in img_elem.attrib
        boxes = img_elem.findall("box")
        assert len(boxes) == 2
        for box in boxes:
            assert "label" in box.attrib
            assert "xtl" in box.attrib
            assert "ytl" in box.attrib
            assert "xbr" in box.attrib
            assert "ybr" in box.attrib

    # 验证 image id 从 0 开始且连续
    ids = sorted(int(img.get("id")) for img in images)
    assert ids == list(range(len(sample_items)))


# ---------------------------------------------------------------------------
# VOCFormatter 测试
# ---------------------------------------------------------------------------


def test_voc_formatter(sample_items, tmp_path):
    """导出 VOC 格式，验证目录结构"""
    formatter = VOCFormatter()
    splitter = DatasetSplitter()
    split_data = splitter.split(sample_items, seed=42)
    output_dir = str(tmp_path / "voc")

    imagesets_dir = formatter.format(output_dir, split_data, ["smoke", "smoking"])

    # 验证目录结构
    assert os.path.isdir(os.path.join(output_dir, "JPEGImages"))
    assert os.path.isdir(os.path.join(output_dir, "Annotations"))
    assert os.path.isdir(os.path.join(output_dir, "ImageSets", "Main"))

    # 验证 ImageSets 文件
    assert os.path.isfile(os.path.join(imagesets_dir, "train.txt"))
    assert os.path.isfile(os.path.join(imagesets_dir, "val.txt"))
    assert os.path.isfile(os.path.join(imagesets_dir, "test.txt"))

    # 验证 XML 文件数量
    xml_files = os.listdir(os.path.join(output_dir, "Annotations"))
    assert len(xml_files) == len(sample_items)

    # 验证 train.txt 行数
    with open(os.path.join(imagesets_dir, "train.txt"), "r", encoding="utf-8") as f:
        lines = f.read().strip().split("\n")
    assert len(lines) == 14


def test_voc_xml_content(tmp_path):
    """验证 VOC XML 文件内容"""
    formatter = VOCFormatter()
    items = [
        {
            "image_path": "/fake/path/img_0.jpg",
            "annotations": [
                {"class_name": "smoke", "bbox": [100, 200, 300, 400]},
                {"class_name": "smoking", "bbox": [500, 600, 700, 800]},
            ],
            "image_width": 1920,
            "image_height": 1080,
        }
    ]
    split_data = {"train": items, "val": [], "test": []}
    output_dir = str(tmp_path / "voc")

    formatter.format(output_dir, split_data, ["smoke", "smoking"])

    xml_path = os.path.join(output_dir, "Annotations", "img_0.xml")
    assert os.path.isfile(xml_path)

    tree = ET.parse(xml_path)
    root = tree.getroot()

    assert root.tag == "annotation"
    assert root.find("folder").text == "JPEGImages"
    assert root.find("filename").text == "img_0.jpg"

    size = root.find("size")
    assert size.find("width").text == "1920"
    assert size.find("height").text == "1080"
    assert size.find("depth").text == "3"

    assert root.find("segmented").text == "0"

    objects = root.findall("object")
    assert len(objects) == 2

    obj1 = objects[0]
    assert obj1.find("name").text == "smoke"
    bndbox1 = obj1.find("bndbox")
    assert bndbox1.find("xmin").text == "100"
    assert bndbox1.find("ymin").text == "200"
    assert bndbox1.find("xmax").text == "300"
    assert bndbox1.find("ymax").text == "400"

    obj2 = objects[1]
    assert obj2.find("name").text == "smoking"
    bndbox2 = obj2.find("bndbox")
    assert bndbox2.find("xmin").text == "500"
    assert bndbox2.find("ymin").text == "600"
    assert bndbox2.find("xmax").text == "700"
    assert bndbox2.find("ymax").text == "800"


# ---------------------------------------------------------------------------
# Packager 测试
# ---------------------------------------------------------------------------


def test_packager(tmp_path):
    """验证 zip 打包"""
    packager = Packager()

    # 创建测试目录结构
    src_dir = tmp_path / "dataset"
    src_dir.mkdir()
    (src_dir / "file1.txt").write_text("hello", encoding="utf-8")
    (src_dir / "file2.txt").write_text("world", encoding="utf-8")
    sub_dir = src_dir / "sub"
    sub_dir.mkdir()
    (sub_dir / "nested.txt").write_text("nested", encoding="utf-8")

    zip_path = str(tmp_path / "output.zip")
    result = packager.pack(str(src_dir), zip_path)

    assert result == zip_path
    assert os.path.isfile(zip_path)

    # 验证 zip 内容
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
        assert "file1.txt" in names
        assert "file2.txt" in names
        assert os.path.join("sub", "nested.txt") in names or "sub/nested.txt" in names
        # 验证文件内容
        assert zf.read("file1.txt").decode("utf-8") == "hello"


def test_packager_default_zip_path(tmp_path):
    """验证不指定 zip_path 时在同级生成 zip"""
    packager = Packager()
    src_dir = tmp_path / "dataset"
    src_dir.mkdir()
    (src_dir / "file1.txt").write_text("hello", encoding="utf-8")

    result = packager.pack(str(src_dir))

    assert result == str(tmp_path / "dataset.zip")
    assert os.path.isfile(result)


# ---------------------------------------------------------------------------
# DatasetExporter 测试
# ---------------------------------------------------------------------------


def test_exporter_export_all(sample_items, exporter, tmp_output):
    """导出所有格式"""
    result = exporter.export(
        project_id="test_project",
        job_id="test_job_12345",
        items=sample_items,
        formats=["yolo", "coco", "cvat", "voc"],
        output_base=tmp_output,
    )

    assert result["total_images"] == 20
    assert set(result["formats"]) == {"yolo", "coco", "cvat", "voc"}

    output_dir = result["output_dir"]
    assert os.path.isdir(output_dir)
    # 验证各格式目录与关键文件
    assert os.path.isfile(os.path.join(output_dir, "yolo", "data.yaml"))
    assert os.path.isdir(os.path.join(output_dir, "coco", "annotations"))
    assert os.path.isfile(os.path.join(output_dir, "cvat", "annotations.xml"))
    assert os.path.isdir(os.path.join(output_dir, "voc", "ImageSets", "Main"))


def test_exporter_split_info(sample_items, exporter, tmp_output):
    """验证返回的 split 信息"""
    result = exporter.export(
        project_id="test_project",
        job_id="test_job_12345",
        items=sample_items,
        formats=["yolo"],
        split_config={"train": 0.7, "val": 0.2, "test": 0.1},
        output_base=tmp_output,
    )

    assert result["split"]["train"] == 14
    assert result["split"]["val"] == 4
    assert result["split"]["test"] == 2


def test_exporter_class_names(sample_items, exporter, tmp_output):
    """验证类别自动收集"""
    result = exporter.export(
        project_id="test_project",
        job_id="test_job_12345",
        items=sample_items,
        formats=["yolo", "coco"],
        output_base=tmp_output,
    )

    output_dir = result["output_dir"]

    # 验证 YOLO data.yaml 中的类别
    yaml_path = os.path.join(output_dir, "yolo", "data.yaml")
    with open(yaml_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    assert data["names"] == ["smoke", "smoking"]
    assert data["nc"] == 2

    # 验证 COCO categories
    coco_path = os.path.join(
        output_dir, "coco", "annotations", "instances_train.json"
    )
    with open(coco_path, "r", encoding="utf-8") as f:
        coco_data = json.load(f)
    categories = coco_data["categories"]
    assert len(categories) == 2
    assert categories[0]["name"] == "smoke"
    assert categories[1]["name"] == "smoking"
