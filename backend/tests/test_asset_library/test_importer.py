"""
CVATImporter 测试

使用临时数据库（复用 TaskStoreSQLite._init_db 初始化表结构），
并通过 ProjectManager 预置项目（含 smoking/smoke 类别，满足外键约束），
验证 parse_xml 与 import_zip 的全部行为，包括 OBB 旋转框支持。
"""
import os
import tempfile
import zipfile

import pytest


@pytest.fixture
def db_path():
    path = tempfile.mktemp(suffix=".db")
    yield path
    if os.path.exists(path):
        os.unlink(path)


@pytest.fixture
def setup(db_path):
    from api.models.store_sqlite import TaskStoreSQLite
    TaskStoreSQLite(db_path)
    from core.project.manager import ProjectManager
    from core.project.models import ClassSchema
    pm = ProjectManager(db_path)
    pm.create_project(
        "test",
        [
            ClassSchema("smoking", "box", "#FF0000"),
            ClassSchema("smoke", "polygon", "#00FF00"),
        ],
    )
    project_id = pm.list_projects()[0].project_id
    from core.asset_library.importer import CVATImporter
    return CVATImporter(db_path), project_id, db_path


def create_test_zip(zip_path, xml_content, image_files=None):
    """创建测试用 CVAT zip 包

    Args:
        zip_path: 输出 zip 文件路径
        xml_content: annotations.xml 内容
        image_files: dict，key 为图片文件名，value 为图片字节内容
    """
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("annotations.xml", xml_content)
        if image_files:
            for name, content in image_files.items():
                zf.writestr(f"images/{name}", content)


# ---------- parse_xml 测试 ----------


class TestParseXml:
    """parse_xml 方法测试"""

    def test_parse_xml_basic(self, setup):
        """解析含 box 和 polygon 的 XML，验证字段"""
        importer, _, _ = setup
        xml = """<annotations>
  <image id="0" name="img001.jpg" width="1920" height="1080">
    <box label="smoking" xtl="100" ytl="200" xbr="300" ybr="400">
      <attribute name="occluded">false</attribute>
    </box>
    <polygon label="smoke" points="100.5,200.3;150.0,250.0;200.0,200.0">
    </polygon>
  </image>
</annotations>"""
        images = importer.parse_xml(xml)

        assert len(images) == 1
        img = images[0]
        assert img["image_id"] == 0
        assert img["name"] == "img001.jpg"
        assert img["width"] == 1920
        assert img["height"] == 1080
        assert len(img["annotations"]) == 2

        # box 标注
        box = img["annotations"][0]
        assert box["label"] == "smoking"
        assert box["annotation_type"] == "box"
        assert box["xtl"] == 100.0
        assert box["ytl"] == 200.0
        assert box["xbr"] == 300.0
        assert box["ybr"] == 400.0
        assert box["rotation"] == 0.0
        assert box["points"] is None
        assert box["attributes"] == {"occluded": "false"}

        # polygon 标注
        polygon = img["annotations"][1]
        assert polygon["label"] == "smoke"
        assert polygon["annotation_type"] == "polygon"
        assert polygon["points"] == [
            (100.5, 200.3),
            (150.0, 250.0),
            (200.0, 200.0),
        ]
        assert polygon["xtl"] is None
        assert polygon["ytl"] is None
        assert polygon["xbr"] is None
        assert polygon["ybr"] is None
        assert polygon["rotation"] == 0.0

    def test_parse_xml_obb(self, setup):
        """解析含 rotation 属性的 box，验证 annotation_type 为 'obb' 且 rotation 正确"""
        importer, _, _ = setup
        xml = """<annotations>
  <image id="0" name="img001.jpg" width="1920" height="1080">
    <box label="smoking" xtl="500" ytl="600" xbr="700" ybr="800" rotation="45.0">
    </box>
  </image>
</annotations>"""
        images = importer.parse_xml(xml)

        assert len(images) == 1
        ann = images[0]["annotations"][0]
        assert ann["annotation_type"] == "obb"
        assert ann["rotation"] == 45.0
        assert ann["label"] == "smoking"
        assert ann["xtl"] == 500.0
        assert ann["ytl"] == 600.0
        assert ann["xbr"] == 700.0
        assert ann["ybr"] == 800.0

    def test_parse_xml_box_zero_rotation_is_box(self, setup):
        """rotation=0 的 box 仍为 'box' 而非 'obb'"""
        importer, _, _ = setup
        xml = """<annotations>
  <image id="0" name="img001.jpg" width="1920" height="1080">
    <box label="smoking" xtl="100" ytl="200" xbr="300" ybr="400" rotation="0">
    </box>
  </image>
</annotations>"""
        images = importer.parse_xml(xml)
        ann = images[0]["annotations"][0]
        assert ann["annotation_type"] == "box"
        assert ann["rotation"] == 0.0

    def test_parse_xml_no_annotations(self, setup):
        """解析无标注的图片，annotations 为空列表"""
        importer, _, _ = setup
        xml = """<annotations>
  <image id="1" name="img002.jpg" width="1920" height="1080">
  </image>
</annotations>"""
        images = importer.parse_xml(xml)

        assert len(images) == 1
        img = images[0]
        assert img["image_id"] == 1
        assert img["name"] == "img002.jpg"
        assert img["annotations"] == []

    def test_parse_xml_attributes(self, setup):
        """验证 attribute 解析正确"""
        importer, _, _ = setup
        xml = """<annotations>
  <image id="0" name="img001.jpg" width="1920" height="1080">
    <box label="smoking" xtl="100" ytl="200" xbr="300" ybr="400">
      <attribute name="occluded">true</attribute>
      <attribute name="truncated">false</attribute>
      <attribute name="note">smoking event</attribute>
    </box>
    <polygon label="smoke" points="100.5,200.3;150.0,250.0;200.0,200.0">
      <attribute name="occluded">false</attribute>
      <attribute name="confidence">0.95</attribute>
    </polygon>
  </image>
</annotations>"""
        images = importer.parse_xml(xml)
        anns = images[0]["annotations"]

        box_attrs = anns[0]["attributes"]
        assert box_attrs == {
            "occluded": "true",
            "truncated": "false",
            "note": "smoking event",
        }

        polygon_attrs = anns[1]["attributes"]
        assert polygon_attrs == {
            "occluded": "false",
            "confidence": "0.95",
        }

    def test_parse_xml_multiple_images(self, setup):
        """解析多张图片，验证返回顺序与数量"""
        importer, _, _ = setup
        xml = """<annotations>
  <image id="0" name="img001.jpg" width="1920" height="1080">
    <box label="smoking" xtl="100" ytl="200" xbr="300" ybr="400"/>
  </image>
  <image id="1" name="img002.jpg" width="1920" height="1080"/>
  <image id="2" name="img003.jpg" width="800" height="600">
    <polygon label="smoke" points="10,10;20,20;30,10"/>
  </image>
</annotations>"""
        images = importer.parse_xml(xml)

        assert len(images) == 3
        assert images[0]["image_id"] == 0
        assert images[1]["image_id"] == 1
        assert images[2]["image_id"] == 2
        assert len(images[0]["annotations"]) == 1
        assert len(images[1]["annotations"]) == 0
        assert len(images[2]["annotations"]) == 1
        assert images[2]["width"] == 800
        assert images[2]["height"] == 600


# ---------- import_zip 测试 ----------


class TestImportZip:
    """import_zip 方法测试"""

    @pytest.fixture
    def test_zip_path(self, tmp_path):
        """创建测试用 zip 包，返回路径"""
        zip_path = tmp_path / "test_cvat.zip"
        xml = """<annotations>
  <image id="0" name="img001.jpg" width="1920" height="1080">
    <box label="smoking" xtl="100" ytl="200" xbr="300" ybr="400">
      <attribute name="occluded">false</attribute>
    </box>
    <box label="smoking" xtl="500" ytl="600" xbr="700" ybr="800" rotation="45.0">
    </box>
    <polygon label="smoke" points="100.5,200.3;150.0,250.0;200.0,200.0">
    </polygon>
  </image>
  <image id="1" name="img002.jpg" width="1920" height="1080">
  </image>
</annotations>"""
        # 假图片内容（字节）
        image_files = {
            "img001.jpg": b"\xff\xd8\xff\xe0fake_image_data_img001",
            "img002.jpg": b"\xff\xd8\xff\xe0fake_image_data_img002",
        }
        create_test_zip(str(zip_path), xml, image_files)
        return str(zip_path)

    def test_import_zip(self, setup, test_zip_path, tmp_path):
        """导入 zip 包后验证返回统计"""
        importer, project_id, _ = setup
        extract_dir = str(tmp_path / "extracted")

        result = importer.import_zip(
            test_zip_path, project_id, extract_dir=extract_dir
        )

        assert result["total_images"] == 2
        # img001 有 3 个标注（box + obb + polygon），img002 无标注
        assert result["defects_imported"] == 3
        # 两张图片都作为背景图导入
        assert result["backgrounds_imported"] == 2
        assert result["extract_dir"] == extract_dir
        # 解压目录存在
        assert os.path.exists(extract_dir)

    def test_import_zip_uses_temp_dir_when_none(self, setup, test_zip_path):
        """extract_dir 为 None 时使用临时目录"""
        importer, project_id, _ = setup

        result = importer.import_zip(test_zip_path, project_id, extract_dir=None)

        assert os.path.exists(result["extract_dir"])
        assert result["total_images"] == 2

    def test_import_zip_defects_stored(self, setup, test_zip_path, tmp_path):
        """导入后用 DefectStore 验证缺陷样本已存储"""
        importer, project_id, _ = setup
        extract_dir = str(tmp_path / "extracted")

        importer.import_zip(test_zip_path, project_id, extract_dir=extract_dir)

        # 通过 DefectStore 验证
        all_defects = importer.defect_store.list_all(project_id)
        assert len(all_defects) == 3

        # 验证类别分布：2 个 smoking（box + obb），1 个 smoke（polygon）
        smoking_count = sum(1 for d in all_defects if d.class_name == "smoking")
        smoke_count = sum(1 for d in all_defects if d.class_name == "smoke")
        assert smoking_count == 2
        assert smoke_count == 1

        # 验证 annotation_type 分布
        types = {d.annotation_type for d in all_defects}
        assert "box" in types
        assert "obb" in types
        assert "polygon" in types

        # 验证 source_annotation 已存储（含完整标注 dict）
        obb_defect = next(d for d in all_defects if d.annotation_type == "obb")
        assert obb_defect.source_annotation is not None
        assert obb_defect.source_annotation["annotation_type"] == "obb"
        assert obb_defect.source_annotation["rotation"] == 45.0
        # angle 取自 OBB 的 rotation
        assert obb_defect.angle == 45.0
        # width/height 从 bbox 计算
        assert obb_defect.width == 200  # 700 - 500
        assert obb_defect.height == 200  # 800 - 600
        # metadata 包含 source_image 与 image_id
        assert obb_defect.metadata["source_image"] == "img001.jpg"
        assert obb_defect.metadata["image_id"] == 0

        # 普通 box 的 angle 应为 0
        box_defect = next(d for d in all_defects if d.annotation_type == "box")
        assert box_defect.angle == 0.0
        assert box_defect.width == 200  # 300 - 100
        assert box_defect.height == 200  # 400 - 200

        # polygon 的 width/height 从点的边界框计算
        polygon_defect = next(d for d in all_defects if d.annotation_type == "polygon")
        # points: (100.5,200.3),(150.0,250.0),(200.0,200.0)
        # bbox: x [100.5, 200.0] -> 99.5 -> round 100
        #       y [200.0, 250.0] -> 50.0 -> 50
        assert polygon_defect.width == 100  # round(200.0 - 100.5) = round(99.5) = 100
        assert polygon_defect.height == 50  # 250.0 - 200.0
        assert polygon_defect.angle == 0.0

    def test_import_zip_backgrounds_stored(self, setup, test_zip_path, tmp_path):
        """导入后用 BackgroundStore 验证背景图已存储（有标注的图片也作为背景图导入）"""
        importer, project_id, _ = setup
        extract_dir = str(tmp_path / "extracted")

        importer.import_zip(test_zip_path, project_id, extract_dir=extract_dir)

        all_bgs = importer.background_store.list_all(project_id)
        assert len(all_bgs) == 2

        # 验证 source 字段
        for bg in all_bgs:
            assert bg.source == "cvat_import"

        # 验证图片路径包含解压目录
        for bg in all_bgs:
            assert extract_dir in bg.image_path
            assert "images" in bg.image_path

        # 验证 metadata 包含 source_image 与 image_id
        source_names = {bg.metadata.get("source_image") for bg in all_bgs}
        assert source_names == {"img001.jpg", "img002.jpg"}

        # 验证宽高
        for bg in all_bgs:
            assert bg.width == 1920
            assert bg.height == 1080

    def test_import_zip_no_annotation_image_as_background(
        self, setup, test_zip_path, tmp_path
    ):
        """无标注图片作为背景图导入（且不产生缺陷样本）"""
        importer, project_id, _ = setup
        extract_dir = str(tmp_path / "extracted")

        result = importer.import_zip(
            test_zip_path, project_id, extract_dir=extract_dir
        )

        # img002 无标注，应作为背景图导入
        all_bgs = importer.background_store.list_all(project_id)
        img002_bg = next(
            bg for bg in all_bgs if "img002.jpg" in bg.image_path
        )
        assert img002_bg is not None
        assert img002_bg.source == "cvat_import"

        # img002 对应的 image_id 为 1
        assert img002_bg.metadata["image_id"] == 1

        # 确认 img002 未产生任何缺陷样本：所有缺陷的 source_image 应为 img001
        all_defects = importer.defect_store.list_all(project_id)
        source_images = {d.metadata.get("source_image") for d in all_defects}
        assert source_images == {"img001.jpg"}

    def test_import_zip_image_path_resolution(self, setup, tmp_path):
        """验证图片路径优先 images/ 子目录"""
        importer, project_id, _ = setup
        zip_path = tmp_path / "test_cvat.zip"
        xml = """<annotations>
  <image id="0" name="img001.jpg" width="1920" height="1080">
    <box label="smoking" xtl="100" ytl="200" xbr="300" ybr="400"/>
  </image>
</annotations>"""
        image_files = {"img001.jpg": b"fake_content"}
        create_test_zip(str(zip_path), xml, image_files)

        extract_dir = str(tmp_path / "extracted")
        importer.import_zip(str(zip_path), project_id, extract_dir=extract_dir)

        all_bgs = importer.background_store.list_all(project_id)
        assert len(all_bgs) == 1
        # 路径应包含 images 子目录
        assert all_bgs[0].image_path == os.path.join(
            extract_dir, "images", "img001.jpg"
        )
        # 文件实际存在
        assert os.path.exists(all_bgs[0].image_path)

    def test_import_zip_missing_annotations_raises(self, setup, tmp_path):
        """zip 包中无 annotations.xml 时应抛出 FileNotFoundError"""
        importer, project_id, _ = setup
        zip_path = tmp_path / "bad.zip"
        with zipfile.ZipFile(str(zip_path), "w") as zf:
            zf.writestr("images/img001.jpg", b"fake")

        with pytest.raises(FileNotFoundError):
            importer.import_zip(
                str(zip_path), project_id, extract_dir=str(tmp_path / "out")
            )

    def test_import_zip_extract_dir_created(self, setup, test_zip_path, tmp_path):
        """指定的 extract_dir 不存在时应自动创建"""
        importer, project_id, _ = setup
        extract_dir = str(tmp_path / "nested" / "deep" / "extracted")
        assert not os.path.exists(extract_dir)

        result = importer.import_zip(
            test_zip_path, project_id, extract_dir=extract_dir
        )

        assert os.path.exists(extract_dir)
        assert result["extract_dir"] == extract_dir


# ---------- _extract_defect 测试 ----------


class TestExtractDefect:
    """_extract_defect 方法测试"""

    def test_extract_defect_returns_dict(self, setup):
        """验证 _extract_defect 返回 dict 表示，且字段正确"""
        importer, project_id, _ = setup
        annotation = {
            "label": "smoking",
            "annotation_type": "obb",
            "xtl": 100.0,
            "ytl": 200.0,
            "xbr": 300.0,
            "ybr": 400.0,
            "rotation": 30.0,
            "points": None,
            "attributes": {"occluded": "false"},
        }
        image_info = {
            "image_id": 5,
            "name": "img005.jpg",
            "width": 1920,
            "height": 1080,
            "annotations": [annotation],
        }
        image_path = "/data/images/img005.jpg"

        result = importer._extract_defect(
            annotation, image_info, project_id, image_path
        )

        assert result["defect_id"]
        assert result["project_id"] == project_id
        assert result["class_name"] == "smoking"
        assert result["annotation_type"] == "obb"
        assert result["source_image_path"] == image_path
        assert result["source_annotation"] == annotation
        assert result["angle"] == 30.0
        assert result["width"] == 200  # 300 - 100
        assert result["height"] == 200  # 400 - 200
        assert result["metadata"] == {
            "source_image": "img005.jpg",
            "image_id": 5,
        }
        assert result["created_at"] is not None

    def test_extract_defect_box_angle_zero(self, setup):
        """非 OBB 的 box 标注，angle 应为 0"""
        importer, project_id, _ = setup
        annotation = {
            "label": "smoking",
            "annotation_type": "box",
            "xtl": 100.0,
            "ytl": 200.0,
            "xbr": 300.0,
            "ybr": 400.0,
            "rotation": 0.0,
            "points": None,
            "attributes": {},
        }
        image_info = {
            "image_id": 1,
            "name": "img.jpg",
            "width": 1920,
            "height": 1080,
            "annotations": [annotation],
        }

        result = importer._extract_defect(
            annotation, image_info, project_id, "/img.jpg"
        )

        assert result["angle"] == 0.0
        assert result["annotation_type"] == "box"
