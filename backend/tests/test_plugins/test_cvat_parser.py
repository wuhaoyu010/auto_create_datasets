# backend/tests/test_plugins/test_cvat_parser.py
"""
CVAT 解析插件单元测试

使用 mock CVAT 数据集验证解析功能。
"""
import pytest
import os
import tempfile
import zipfile
from pathlib import Path

from core.plugins.cvat_parser import CVATParserPlugin
from core.orchestrator.context import Context
from core.utils.cvat_parser import (
    parse_cvat_annotations,
    extract_cvat_zip,
    categorize_cvat_images,
    get_annotation_bbox
)


def create_mock_cvat_dataset():
    """
    创建 mock CVAT 数据集

    Returns:
        临时 zip 文件路径
    """
    # 创建临时目录
    temp_dir = tempfile.mkdtemp(prefix='mock_cvat_')

    # 创建 images 文件夹
    images_dir = os.path.join(temp_dir, 'images')
    os.makedirs(images_dir, exist_ok=True)

    # 创建 mock 图片文件
    for i in range(3):
        image_path = os.path.join(images_dir, f'image_{i}.jpg')
        with open(image_path, 'wb') as f:
            # 创建一个简单的图片文件（实际上不是真正的图片，但足够用于测试）
            f.write(b'\xFF\xD8\xFF\xE0' + b'\x00' * 100)  # JPEG 文件头

    # 创建 annotations.xml
    annotations_xml = '''<?xml version="1.0" encoding="utf-8"?>
<annotations>
  <image id="0" name="image_0.jpg" width="1920" height="1080">
    <box label="smoking" xtl="100.0" ytl="200.0" xbr="300.0" ybr="400.0" occluded="0">
      <attribute name="pose">front</attribute>
    </box>
    <polygon label="smoke" points="100,200;150,250;200,200;150,150" occluded="0">
    </polygon>
  </image>
  <image id="1" name="image_1.jpg" width="1920" height="1080">
    <box label="smoking" xtl="500.0" ytl="600.0" xbr="700.0" ybr="800.0" occluded="0">
    </box>
  </image>
  <image id="2" name="image_2.jpg" width="1920" height="1080">
    <!-- 无标注，模拟误报 -->
  </image>
</annotations>'''

    annotations_path = os.path.join(temp_dir, 'annotations.xml')
    with open(annotations_path, 'w', encoding='utf-8') as f:
        f.write(annotations_xml)

    # 创建 zip 文件
    zip_path = tempfile.mktemp(prefix='mock_cvat_', suffix='.zip')
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
        # 添加 annotations.xml
        zipf.write(annotations_path, 'annotations.xml')
        # 添加 images 文件夹中的图片
        for i in range(3):
            image_path = os.path.join(images_dir, f'image_{i}.jpg')
            zipf.write(image_path, f'images/image_{i}.jpg')

    # 清理临时目录（保留 zip 文件）
    import shutil
    shutil.rmtree(temp_dir, ignore_errors=True)

    return zip_path


class TestCVATParserUtils:
    """测试 CVAT 解析工具函数"""

    def test_parse_cvat_annotations(self):
        """测试解析 annotations.xml"""
        xml_content = '''<?xml version="1.0" encoding="utf-8"?>
<annotations>
  <image id="0" name="test.jpg" width="1920" height="1080">
    <box label="smoking" xtl="100.0" ytl="200.0" xbr="300.0" ybr="400.0" occluded="0">
      <attribute name="pose">front</attribute>
    </box>
  </image>
</annotations>'''

        images = parse_cvat_annotations(xml_content)

        assert len(images) == 1
        assert 0 in images
        assert images[0].name == "test.jpg"
        assert images[0].width == 1920
        assert images[0].height == 1080
        assert len(images[0].annotations) == 1

        annotation = images[0].annotations[0]
        assert annotation.label == "smoking"
        assert annotation.annotation_type == "box"
        assert annotation.xtl == 100.0
        assert annotation.ytl == 200.0
        assert annotation.xbr == 300.0
        assert annotation.ybr == 400.0
        assert annotation.attributes["pose"] == "front"

    def test_parse_cvat_polygon(self):
        """测试解析 polygon 标注"""
        xml_content = '''<?xml version="1.0" encoding="utf-8"?>
<annotations>
  <image id="0" name="test.jpg" width="1920" height="1080">
    <polygon label="smoke" points="100,200;150,250;200,200;150,150" occluded="0">
    </polygon>
  </image>
</annotations>'''

        images = parse_cvat_annotations(xml_content)

        assert len(images) == 1
        annotation = images[0].annotations[0]
        assert annotation.label == "smoke"
        assert annotation.annotation_type == "polygon"
        assert annotation.points == [(100.0, 200.0), (150.0, 250.0), (200.0, 200.0), (150.0, 150.0)]

    def test_categorize_cvat_images(self):
        """测试分类有效标注和误报"""
        xml_content = '''<?xml version="1.0" encoding="utf-8"?>
<annotations>
  <image id="0" name="valid.jpg" width="1920" height="1080">
    <box label="smoking" xtl="100.0" ytl="200.0" xbr="300.0" ybr="400.0" occluded="0">
    </box>
  </image>
  <image id="1" name="rejected.jpg" width="1920" height="1080">
    <!-- 无标注 -->
  </image>
</annotations>'''

        images = parse_cvat_annotations(xml_content)
        valid_images, rejected_images = categorize_cvat_images(images)

        assert len(valid_images) == 1
        assert len(rejected_images) == 1
        assert valid_images[0].name == "valid.jpg"
        assert rejected_images[0].name == "rejected.jpg"

    def test_get_annotation_bbox_for_box(self):
        """测试获取 box 标注的边界框"""
        from core.utils.cvat_parser import CVATAnnotation

        annotation = CVATAnnotation(
            label="smoking",
            annotation_type="box",
            xtl=100.0,
            ytl=200.0,
            xbr=300.0,
            ybr=400.0
        )

        xtl, ytl, xbr, ybr = get_annotation_bbox(annotation)
        assert xtl == 100.0
        assert ytl == 200.0
        assert xbr == 300.0
        assert ybr == 400.0

    def test_get_annotation_bbox_for_polygon(self):
        """测试获取 polygon 标注的边界框"""
        from core.utils.cvat_parser import CVATAnnotation

        annotation = CVATAnnotation(
            label="smoke",
            annotation_type="polygon",
            points=[(100.0, 200.0), (150.0, 250.0), (200.0, 150.0), (150.0, 100.0)]
        )

        xtl, ytl, xbr, ybr = get_annotation_bbox(annotation)
        assert xtl == 100.0  # min x
        assert ytl == 100.0  # min y
        assert xbr == 200.0  # max x
        assert ybr == 250.0  # max y

    def test_parse_cvat_annotations_deduplicates_same_box(self):
        """同一图片中标签和坐标完全相同的 box 只保留一个"""
        xml_content = '''<?xml version="1.0" encoding="utf-8"?>
<annotations>
  <image id="0" name="test.jpg" width="1920" height="1080">
    <box label="smoking" xtl="100.0" ytl="200.0" xbr="300.0" ybr="400.0"/>
    <box label="smoking" xtl="100.0" ytl="200.0" xbr="300.0" ybr="400.0"/>
    <box label="smoking" xtl="100.0" ytl="200.0" xbr="300.0" ybr="400.0"/>
  </image>
</annotations>'''

        images = parse_cvat_annotations(xml_content)
        assert len(images[0].annotations) == 1

    def test_parse_cvat_annotations_does_not_deduplicate_different_labels(self):
        """坐标相同但标签不同的 box 不去重"""
        xml_content = '''<?xml version="1.0" encoding="utf-8"?>
<annotations>
  <image id="0" name="test.jpg" width="1920" height="1080">
    <box label="gzzc" xtl="2262.0" ytl="36.0" xbr="2329.0" ybr="224.0"/>
    <box label="person" xtl="2262.0" ytl="36.0" xbr="2329.0" ybr="224.0"/>
  </image>
</annotations>'''

        images = parse_cvat_annotations(xml_content)
        assert len(images[0].annotations) == 2

    def test_parse_cvat_annotations_deduplicates_same_polygon(self):
        """同一图片中标签和坐标完全相同的 polygon 只保留一个"""
        xml_content = '''<?xml version="1.0" encoding="utf-8"?>
<annotations>
  <image id="0" name="test.jpg" width="1920" height="1080">
    <polygon label="smoke" points="100,200;150,250;200,200;150,150"/>
    <polygon label="smoke" points="100,200;150,250;200,200;150,150"/>
  </image>
</annotations>'''

        images = parse_cvat_annotations(xml_content)
        assert len(images[0].annotations) == 1


class TestCVATParserPlugin:
    """测试 CVAT 解析插件"""

    @pytest.fixture
    def mock_cvat_zip(self):
        """创建 mock CVAT zip 数据集"""
        zip_path = create_mock_cvat_dataset()
        yield zip_path
        # 清理
        if os.path.exists(zip_path):
            os.remove(zip_path)

    def test_plugin_validate_input_success(self, mock_cvat_zip):
        """测试 validate_input 成功"""
        plugin = CVATParserPlugin()
        context = Context(
            task_id="test_task",
            template="smoking",
            initial_data={
                "input": {
                    "cvat_zip_ref": mock_cvat_zip
                }
            }
        )

        result = plugin.validate_input(context)
        assert result.valid
        assert len(result.missing_fields) == 0

    def test_plugin_validate_input_missing_field(self):
        """测试 validate_input 缺少字段"""
        plugin = CVATParserPlugin()
        context = Context(
            task_id="test_task",
            template="smoking",
            initial_data={}
        )

        result = plugin.validate_input(context)
        assert not result.valid
        assert "input" in result.missing_fields

    def test_plugin_execute_success(self, mock_cvat_zip):
        """测试 execute 成功"""
        plugin = CVATParserPlugin()
        context = Context(
            task_id="test_task",
            template="smoking",
            initial_data={
                "input": {
                    "cvat_zip_ref": mock_cvat_zip
                }
            }
        )

        result = plugin.execute(context, backend=None)
        assert result.success
        assert result.data["total_images"] == 3
        assert result.data["valid_count"] == 2  # image_0 和 image_1 有标注
        assert result.data["rejected_count"] == 1  # image_2 无标注

        # 验证 valid_items
        valid_items = result.data["valid_items"]
        assert len(valid_items) == 3  # image_0 有 2 个标注，image_1 有 1 个标注

        # 验证 rejected_items
        rejected_items = result.data["rejected_items"]
        assert len(rejected_items) == 1
        assert rejected_items[0]["image_name"] == "image_2.jpg"
        assert rejected_items[0]["reason"] == "no_annotations"

    def test_plugin_update_context(self, mock_cvat_zip):
        """测试 update_context"""
        plugin = CVATParserPlugin()
        context = Context(
            task_id="test_task",
            template="smoking",
            initial_data={
                "input": {
                    "cvat_zip_ref": mock_cvat_zip
                }
            }
        )

        result = plugin.execute(context, backend=None)
        updated_context = plugin.update_context(context, result)

        # 验证 parsed 字段
        parsed = updated_context.data["parsed"]
        assert "valid_items" in parsed
        assert "rejected_items" in parsed
        assert parsed["valid_count"] == 2
        assert parsed["rejected_count"] == 1

        # 验证 lineage
        lineage = updated_context.data["lineage"]
        assert len(lineage["nodes_run"]) == 1
        assert lineage["nodes_run"][0]["node"] == "N1"
        assert lineage["nodes_run"][0]["plugin"] == "cvat_parser"
        assert lineage["nodes_run"][0]["success"]

    def test_plugin_fallback_raises_error(self):
        """测试 fallback 抛出异常"""
        plugin = CVATParserPlugin()
        context = Context(
            task_id="test_task",
            template="smoking",
            initial_data={}
        )

        with pytest.raises(NotImplementedError):
            plugin.fallback(context, backend=None)

    def test_plugin_execute_with_invalid_zip(self):
        """测试 execute 处理无效 zip 文件"""
        plugin = CVATParserPlugin()
        context = Context(
            task_id="test_task",
            template="smoking",
            initial_data={
                "input": {
                    "cvat_zip_ref": "/nonexistent/path.zip"
                }
            }
        )

        result = plugin.execute(context, backend=None)
        assert not result.success
        assert "not found" in result.error.lower()


class TestCVATParserEndToEnd:
    """端到端测试"""

    @pytest.fixture
    def mock_cvat_zip(self):
        """创建 mock CVAT zip 数据集"""
        zip_path = create_mock_cvat_dataset()
        yield zip_path
        # 清理
        if os.path.exists(zip_path):
            os.remove(zip_path)

    def test_full_pipeline(self, mock_cvat_zip):
        """测试完整的解析流程"""
        # 创建插件
        plugin = CVATParserPlugin()

        # 创建 Context
        context = Context(
            task_id="test_task",
            template="smoking",
            initial_data={
                "input": {
                    "cvat_zip_ref": mock_cvat_zip
                }
            }
        )

        # 验证输入
        validation_result = plugin.validate_input(context)
        assert validation_result.valid

        # 执行解析
        execution_result = plugin.execute(context, backend=None)
        assert execution_result.success

        # 更新 Context
        updated_context = plugin.update_context(context, execution_result)

        # 验证最终结果
        parsed = updated_context.data["parsed"]

        # 验证有效标注项
        assert len(parsed["valid_items"]) >= 1
        for item in parsed["valid_items"]:
            assert "image_ref" in item
            assert "mask" in item
            assert "category" in item
            assert item["mask"]["label"] in ["smoking", "smoke"]

        # 验证误报项
        assert len(parsed["rejected_items"]) >= 0
        for item in parsed["rejected_items"]:
            assert item["reason"] == "no_annotations"