# backend/core/utils/cvat_parser.py
"""
CVAT 数据集解析工具函数

解析 CVAT 格式的 annotations.xml 文件，提取图片标注信息。
"""
from __future__ import annotations
import xml.etree.ElementTree as ET
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass
import zipfile
import tempfile
import os


@dataclass
class CVATAnnotation:
    """单个标注对象的数据结构"""
    label: str
    annotation_type: str  # "box" or "polygon"
    # For box
    xtl: Optional[float] = None  # top-left x
    ytl: Optional[float] = None  # top-left y
    xbr: Optional[float] = None  # bottom-right x
    ybr: Optional[float] = None  # bottom-right y
    # For polygon
    points: Optional[List[Tuple[float, float]]] = None
    # Attributes
    attributes: Dict[str, str] = None

    def __post_init__(self):
        if self.attributes is None:
            self.attributes = {}


@dataclass
class CVATImage:
    """单张图片及其标注的数据结构"""
    image_id: int
    name: str
    width: int
    height: int
    annotations: List[CVATAnnotation]

    def has_annotations(self) -> bool:
        """检查图片是否有标注"""
        return len(self.annotations) > 0


def _annotation_key(annotation: CVATAnnotation) -> tuple:
    """生成标注去重 key（标签 + 类型 + 坐标，保留 2 位小数避免浮点抖动）。"""
    if annotation.annotation_type == 'box':
        return (
            annotation.label,
            annotation.annotation_type,
            round(annotation.xtl, 2),
            round(annotation.ytl, 2),
            round(annotation.xbr, 2),
            round(annotation.ybr, 2),
        )
    elif annotation.annotation_type == 'polygon' and annotation.points:
        return (
            annotation.label,
            annotation.annotation_type,
            tuple((round(x, 2), round(y, 2)) for x, y in annotation.points),
        )
    return (annotation.label, annotation.annotation_type)


def _deduplicate_annotations(annotations: List[CVATAnnotation]) -> List[CVATAnnotation]:
    """去除标签和坐标完全重复的标注（保留第一个）。"""
    seen: set[tuple] = set()
    result: List[CVATAnnotation] = []
    for annotation in annotations:
        key = _annotation_key(annotation)
        if key in seen:
            continue
        seen.add(key)
        result.append(annotation)
    return result


def parse_cvat_annotations(xml_content: str) -> Dict[int, CVATImage]:
    """
    解析 CVAT annotations.xml 内容

    Args:
        xml_content: annotations.xml 文件内容

    Returns:
        字典，key 为 image id，value 为 CVATImage 对象

    Example:
        >>> xml = '''<annotations>
        ...   <image id="0" name="test.jpg" width="1920" height="1080">
        ...     <box label="smoking" xtl="100" ytl="200" xbr="300" ybr="400"/>
        ...   </image>
        ... </annotations>'''
        >>> images = parse_cvat_annotations(xml)
        >>> images[0].annotations[0].label
        'smoking'
    """
    root = ET.fromstring(xml_content)
    images = {}

    for image_elem in root.findall('image'):
        # 解析图片基本信息
        image_id = int(image_elem.get('id'))
        name = image_elem.get('name')
        width = int(image_elem.get('width'))
        height = int(image_elem.get('height'))

        annotations = []

        # 解析 box 标注
        for box_elem in image_elem.findall('box'):
            annotation = CVATAnnotation(
                label=box_elem.get('label'),
                annotation_type='box',
                xtl=float(box_elem.get('xtl')),
                ytl=float(box_elem.get('ytl')),
                xbr=float(box_elem.get('xbr')),
                ybr=float(box_elem.get('ybr')),
                attributes={}
            )
            # 解析属性
            for attr_elem in box_elem.findall('attribute'):
                attr_name = attr_elem.get('name')
                attr_value = attr_elem.text or ''
                annotation.attributes[attr_name] = attr_value
            annotations.append(annotation)

        # 解析 polygon 标注
        for polygon_elem in image_elem.findall('polygon'):
            points_str = polygon_elem.get('points')
            points = []
            for point_str in points_str.split(';'):
                x, y = point_str.split(',')
                points.append((float(x), float(y)))

            annotation = CVATAnnotation(
                label=polygon_elem.get('label'),
                annotation_type='polygon',
                points=points,
                attributes={}
            )
            # 解析属性
            for attr_elem in polygon_elem.findall('attribute'):
                attr_name = attr_elem.get('name')
                attr_value = attr_elem.text or ''
                annotation.attributes[attr_name] = attr_value
            annotations.append(annotation)

        # 单图内去重：标签 + 坐标完全相同
        annotations = _deduplicate_annotations(annotations)

        images[image_id] = CVATImage(
            image_id=image_id,
            name=name,
            width=width,
            height=height,
            annotations=annotations
        )

    return images


def extract_cvat_zip(zip_path: str) -> Tuple[str, Dict[int, CVATImage]]:
    """
    解压 CVAT zip 包并解析 annotations.xml

    Args:
        zip_path: CVAT zip 包路径

    Returns:
        (临时目录路径, 图片标注字典)
    """
    # 创建临时目录
    temp_dir = tempfile.mkdtemp(prefix='cvat_extract_')

    # 解压 zip 包
    with zipfile.ZipFile(zip_path, 'r') as zip_ref:
        zip_ref.extractall(temp_dir)

    # 查找 annotations.xml
    annotations_path = None
    for root, dirs, files in os.walk(temp_dir):
        if 'annotations.xml' in files:
            annotations_path = os.path.join(root, 'annotations.xml')
            break

    if not annotations_path:
        raise FileNotFoundError(f"annotations.xml not found in {zip_path}")

    # 解析 annotations.xml
    with open(annotations_path, 'r', encoding='utf-8') as f:
        xml_content = f.read()

    images = parse_cvat_annotations(xml_content)

    return temp_dir, images


def categorize_cvat_images(images: Dict[int, CVATImage]) -> Tuple[List[CVATImage], List[CVATImage]]:
    """
    将图片分类为有效标注和误报（无标注）

    Args:
        images: 图片标注字典

    Returns:
        (valid_images, rejected_images)
    """
    valid_images = []
    rejected_images = []

    for image in images.values():
        if image.has_annotations():
            valid_images.append(image)
        else:
            rejected_images.append(image)

    return valid_images, rejected_images


def get_annotation_bbox(annotation: CVATAnnotation) -> Tuple[float, float, float, float]:
    """
    获取标注的边界框（统一 box 和 polygon）

    Args:
        annotation: 标注对象

    Returns:
        (xtl, ytl, xbr, ybr) 边界框坐标

    Raises:
        ValueError: 不支持的标注类型
    """
    if annotation.annotation_type == 'box':
        return (annotation.xtl, annotation.ytl, annotation.xbr, annotation.ybr)
    elif annotation.annotation_type == 'polygon' and annotation.points:
        # 计算 polygon 的边界框
        xs = [p[0] for p in annotation.points]
        ys = [p[1] for p in annotation.points]
        return (min(xs), min(ys), max(xs), max(ys))
    else:
        raise ValueError(f"Unsupported annotation type: {annotation.annotation_type}")