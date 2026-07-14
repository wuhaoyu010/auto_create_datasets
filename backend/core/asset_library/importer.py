"""
CVATImporter - CVAT 数据集导入器

解析 CVAT 格式的 annotations.xml，提取缺陷样本（box/polygon/OBB旋转框）
和无标注背景图，分别存入 DefectStore 与 BackgroundStore。

与 core/utils/cvat_parser.py 的区别：
- 本模块面向资产库导入流程，直接产出 DefectSample / BackgroundImage 记录；
- 支持 OBB（box 的 rotation 属性非 0 时标记为 "obb"）；
- 返回 dict 而非 dataclass，便于 JSON 序列化存储。
"""
from __future__ import annotations

import hashlib
import os
import tempfile
import uuid
import xml.etree.ElementTree as ET
import zipfile
from typing import Optional

import cv2
import numpy as np

from core.asset_library.background_store import BackgroundStore
from core.asset_library.defect_store import DefectStore
from core.config import settings
from core.logging_config import get_logger

logger = get_logger("core.asset_library.importer")


class CVATImporter:
    """CVAT 数据集导入器：解析 XML，提取缺陷样本和背景图，存储到数据库"""

    def __init__(self, db_path: str, extracted_dir: Optional[str] = None):
        """初始化，创建 DefectStore 和 BackgroundStore 实例

        Args:
            db_path: SQLite 数据库文件路径
            extracted_dir: 缺陷抠图输出目录，None 时使用 settings.EXTRACTED_DEFECTS_DIR
        """
        self.db_path = db_path
        self.defect_store = DefectStore(db_path)
        self.background_store = BackgroundStore(db_path)
        self.extracted_dir = extracted_dir or settings.EXTRACTED_DEFECTS_DIR
        os.makedirs(self.extracted_dir, exist_ok=True)

    def parse_xml(self, xml_content: str) -> list[dict]:
        """解析 CVAT annotations.xml 内容

        Args:
            xml_content: annotations.xml 文件内容字符串

        Returns:
            图片列表，每个图片是 dict：
            {
                "image_id": int,
                "name": str,
                "width": int,
                "height": int,
                "annotations": [
                    {
                        "label": str,
                        "annotation_type": "box" | "polygon" | "obb",
                        "xtl": float, "ytl": float, "xbr": float, "ybr": float,
                        "rotation": float,  # OBB 旋转角度，默认 0
                        "points": [(x, y), ...],  # polygon
                        "attributes": {key: value}
                    }
                ]
            }

        注意：box 元素如果有 rotation 属性且非 0，则 annotation_type 为 "obb"
        """
        root = ET.fromstring(xml_content)
        images: list[dict] = []

        for image_elem in root.findall("image"):
            image_id = int(image_elem.get("id"))
            name = image_elem.get("name")
            width = int(image_elem.get("width"))
            height = int(image_elem.get("height"))

            annotations: list[dict] = []

            # 解析 box 标注（含 OBB）
            for box_elem in image_elem.findall("box"):
                rotation_str = box_elem.get("rotation")
                rotation = float(rotation_str) if rotation_str is not None else 0.0
                annotation_type = "obb" if rotation != 0.0 else "box"

                annotation = {
                    "label": box_elem.get("label"),
                    "annotation_type": annotation_type,
                    "xtl": float(box_elem.get("xtl")),
                    "ytl": float(box_elem.get("ytl")),
                    "xbr": float(box_elem.get("xbr")),
                    "ybr": float(box_elem.get("ybr")),
                    "rotation": rotation,
                    "points": None,
                    "attributes": self._parse_attributes(box_elem),
                }
                annotations.append(annotation)

            # 解析 polygon 标注
            for polygon_elem in image_elem.findall("polygon"):
                points_str = polygon_elem.get("points")
                points: list[tuple[float, float]] = []
                if points_str:
                    for point_str in points_str.split(";"):
                        x_str, y_str = point_str.split(",")
                        points.append((float(x_str), float(y_str)))

                annotation = {
                    "label": polygon_elem.get("label"),
                    "annotation_type": "polygon",
                    "xtl": None,
                    "ytl": None,
                    "xbr": None,
                    "ybr": None,
                    "rotation": 0.0,
                    "points": points,
                    "attributes": self._parse_attributes(polygon_elem),
                }
                annotations.append(annotation)

            images.append(
                {
                    "image_id": image_id,
                    "name": name,
                    "width": width,
                    "height": height,
                    "annotations": annotations,
                }
            )

        return images

    @staticmethod
    def _parse_attributes(elem) -> dict:
        """解析元素的 <attribute> 子元素为 dict"""
        attrs: dict[str, str] = {}
        for attr_elem in elem.findall("attribute"):
            attr_name = attr_elem.get("name")
            attr_value = attr_elem.text or ""
            attrs[attr_name] = attr_value
        return attrs

    def import_zip(
        self,
        zip_path: str,
        project_id: str,
        extract_dir: str = None,
    ) -> dict:
        """导入 CVAT zip 包

        流程：
        1. 解压 zip 到 extract_dir（或临时目录）
        2. 查找 annotations.xml
        3. 解析 XML
        4. 对每个有标注的图片：
           - 图片本身作为背景图存入 BackgroundStore（source="cvat_import"）
           - 每个标注作为缺陷样本存入 DefectStore
        5. 对每个无标注的图片：
           - 作为背景图存入 BackgroundStore（source="cvat_import"）

        Args:
            zip_path: CVAT zip 包路径
            project_id: 项目ID
            extract_dir: 解压目录，为 None 时使用临时目录。

        生命周期说明：
            extract_dir 由调用方管理。如果 extract_dir 为 None，将创建一个
            临时目录（tempfile.mkdtemp）并返回其路径，但本方法不会自动清理
            ——因为解压出的图片路径会被 DefectStore / BackgroundStore 引用，
            立即删除会导致后续读取失败。调用方应在使用完毕（不再引用其中的
            图片）后自行删除该目录。

        Returns:
            {
                "total_images": int,
                "defects_imported": int,
                "backgrounds_imported": int,
                "extract_dir": str
            }
        """
        # 1. 解压 zip
        logger.info(f"开始导入CVAT zip: {zip_path}")
        if extract_dir is None:
            extract_dir = tempfile.mkdtemp(prefix="cvat_import_")
        else:
            os.makedirs(extract_dir, exist_ok=True)

        with zipfile.ZipFile(zip_path, "r") as zip_ref:
            zip_ref.extractall(extract_dir)

        logger.info(f"CVAT数据解压到: {extract_dir}")

        # 2. 查找 annotations.xml
        annotations_path: Optional[str] = None
        for root, _dirs, files in os.walk(extract_dir):
            if "annotations.xml" in files:
                annotations_path = os.path.join(root, "annotations.xml")
                break

        if not annotations_path:
            raise FileNotFoundError(
                f"annotations.xml not found in {zip_path}"
            )

        # 3. 解析 XML
        with open(annotations_path, "r", encoding="utf-8") as f:
            xml_content = f.read()
        images = self.parse_xml(xml_content)
        logger.info(f"解析到 {len(images)} 张图片")

        # 4 & 5. 导入图片与标注
        defects_imported = 0
        backgrounds_imported = 0

        for image_info in images:
            image_path = self._resolve_image_path(extract_dir, image_info["name"])

            # 所有图片都作为背景图导入
            self.background_store.add(
                project_id=project_id,
                image_path=image_path,
                width=image_info["width"],
                height=image_info["height"],
                source="cvat_import",
                metadata={
                    "source_image": image_info["name"],
                    "image_id": image_info["image_id"],
                },
            )
            backgrounds_imported += 1

            # 有标注的图片：每个标注作为缺陷样本导入
            for annotation in image_info["annotations"]:
                self._extract_defect(
                    annotation, image_info, project_id, image_path
                )
                defects_imported += 1

        result = {
            "total_images": len(images),
            "defects_imported": defects_imported,
            "backgrounds_imported": backgrounds_imported,
            "extract_dir": extract_dir,
        }
        logger.info(f"导入完成: {result}")
        return result

    @staticmethod
    def _resolve_image_path(extract_dir: str, image_name: str) -> str:
        """解析图片在磁盘上的路径：优先 images/ 子目录，回退到解压根目录

        Args:
            extract_dir: 解压根目录
            image_name: 图片文件名

        Returns:
            图片绝对路径（若文件不存在也返回优先路径，保证可追溯）
        """
        # 优先 images/ 子目录
        images_dir = os.path.join(extract_dir, "images")
        candidate = os.path.join(images_dir, image_name)
        if os.path.exists(candidate):
            return candidate

        # 回退到解压根目录
        root_candidate = os.path.join(extract_dir, image_name)
        if os.path.exists(root_candidate):
            return root_candidate

        # 文件不存在时返回 images/ 路径作为默认值
        return candidate

    def _extract_defect(
        self,
        annotation: dict,
        image_info: dict,
        project_id: str,
        image_path: str,
    ) -> dict:
        """将单个标注转换为 DefectStore.add 的参数并存储

        流程：
        1. 计算 bbox 宽高
        2. 调用 _extract_and_save_defect_png 抠出缺陷PNG（带alpha通道）
        3. 存入 DefectStore（extracted_png_path 指向抠图结果）

        Args:
            annotation: 解析后的标注 dict
            image_info: 图片信息 dict
            project_id: 项目ID
            image_path: 图片在磁盘上的路径

        Returns:
            存储的 DefectSample 的 dict 表示
        """
        annotation_type = annotation["annotation_type"]

        # 计算 bbox 宽高
        width, height = self._compute_bbox_size(annotation)

        # angle: OBB 取 rotation 值，其他为 0
        angle = annotation.get("rotation", 0.0) if annotation_type == "obb" else 0.0

        # metadata 存储 source_image 与 image_id
        metadata = {
            "source_image": image_info["name"],
            "image_id": image_info["image_id"],
        }

        # 抠出缺陷PNG（带alpha通道），保存到 extracted_dir
        extracted_png_path = self._extract_and_save_defect_png(
            annotation=annotation,
            image_path=image_path,
            project_id=project_id,
        )

        sample = self.defect_store.add(
            project_id=project_id,
            class_name=annotation["label"],
            annotation_type=annotation_type,
            source_image_path=image_path,
            source_annotation=annotation,
            extracted_png_path=extracted_png_path,
            angle=angle,
            width=width,
            height=height,
            metadata=metadata,
        )

        return {
            "defect_id": sample.defect_id,
            "project_id": sample.project_id,
            "class_name": sample.class_name,
            "annotation_type": sample.annotation_type,
            "source_image_path": sample.source_image_path,
            "source_annotation": sample.source_annotation,
            "extracted_png_path": sample.extracted_png_path,
            "angle": sample.angle,
            "width": sample.width,
            "height": sample.height,
            "metadata": sample.metadata,
            "created_at": sample.created_at,
        }

    def _extract_and_save_defect_png(
        self,
        annotation: dict,
        image_path: str,
        project_id: str,
    ) -> Optional[str]:
        """从源图像中抠出缺陷区域，保存为带 alpha 通道的 PNG。

        支持的标注类型：
        - box: 直接裁剪 bbox 矩形区域，整块作为不透明
        - obb: 旋转矩形，使用 warpAffine 旋转后裁剪
        - polygon: 用多边形生成 mask，bbox 裁剪 + alpha 通道

        Args:
            annotation: 标注 dict
            image_path: 源图像路径
            project_id: 项目ID（用于组织输出目录）

        Returns:
            抠图PNG的绝对路径；失败时返回 None 并记录警告
        """
        try:
            if not image_path or not os.path.exists(image_path):
                logger.warning(f"源图像不存在，跳过抠图: {image_path}")
                return None

            image = cv2.imread(image_path, cv2.IMREAD_COLOR)
            if image is None:
                logger.warning(f"无法读取图像，跳过抠图: {image_path}")
                return None

            annotation_type = annotation.get("annotation_type", "box")
            defect_id = uuid.uuid4().hex
            project_dir = os.path.join(self.extracted_dir, project_id)
            os.makedirs(project_dir, exist_ok=True)
            output_path = os.path.join(project_dir, f"{defect_id}.png")

            if annotation_type == "box":
                png = self._crop_box(image, annotation)
            elif annotation_type == "obb":
                png = self._crop_obb(image, annotation)
            elif annotation_type == "polygon":
                png = self._crop_polygon(image, annotation)
            else:
                logger.warning(f"不支持的标注类型，跳过抠图: {annotation_type}")
                return None

            if png is None or png.size == 0:
                logger.warning(f"抠图结果为空: {annotation}")
                return None

            cv2.imwrite(output_path, png)
            logger.debug(f"缺陷抠图已保存: {output_path}")
            return output_path

        except Exception as e:
            logger.warning(f"抠图失败，将使用占位图: {e}")
            return None

    @staticmethod
    def _crop_box(image: np.ndarray, annotation: dict) -> np.ndarray:
        """裁剪轴对齐 bbox 区域，整块不透明。"""
        xtl = int(round(annotation["xtl"]))
        ytl = int(round(annotation["ytl"]))
        xbr = int(round(annotation["xbr"]))
        ybr = int(round(annotation["ybr"]))
        h, w = image.shape[:2]
        xtl = max(0, min(xtl, w - 1))
        ytl = max(0, min(ytl, h - 1))
        xbr = max(1, min(xbr, w))
        ybr = max(1, min(ybr, h))
        crop = image[ytl:ybr, xtl:xbr]
        if crop.size == 0:
            return None
        # 转 BGRA，整块不透明
        png = cv2.cvtColor(crop, cv2.COLOR_BGR2BGRA)
        return png

    @staticmethod
    def _crop_obb(image: np.ndarray, annotation: dict) -> np.ndarray:
        """裁剪旋转 bbox 区域。

        使用 getRectSubPix 提取旋转矩形区域，整块不透明。
        """
        xtl = float(annotation["xtl"])
        ytl = float(annotation["ytl"])
        xbr = float(annotation["xbr"])
        ybr = float(annotation["ybr"])
        rotation = float(annotation.get("rotation", 0.0))
        center = ((xtl + xbr) / 2.0, (ytl + ybr) / 2.0)
        width = max(1, int(round(xbr - xtl)))
        height = max(1, int(round(ybr - ytl)))
        try:
            crop = cv2.getRectSubPix(
                image,
                (width, height),
                center,
                angle=rotation,
            )
        except Exception:
            # getRectSubPix 不支持 angle 参数时的回退：用 warpAffine
            M = cv2.getRotationMatrix2D(center, rotation, 1.0)
            rotated = cv2.warpAffine(image, M, (image.shape[1], image.shape[0]))
            crop = rotated[
                int(round(min(ytl, ybr))):int(round(max(ytl, ybr))),
                int(round(min(xtl, xbr))):int(round(max(xtl, xbr))),
            ]
        if crop is None or crop.size == 0:
            return None
        png = cv2.cvtColor(crop, cv2.COLOR_BGR2BGRA)
        return png

    @staticmethod
    def _crop_polygon(image: np.ndarray, annotation: dict) -> np.ndarray:
        """用多边形生成 mask，bbox 裁剪 + alpha 通道。"""
        points = annotation.get("points") or []
        if not points:
            return None
        h, w = image.shape[:2]
        pts = np.array([[int(round(x)), int(round(y))] for x, y in points], dtype=np.int32)
        mask = np.zeros((h, w), dtype=np.uint8)
        cv2.fillPoly(mask, [pts], 255)

        xs = pts[:, 0]
        ys = pts[:, 1]
        x_min = max(0, int(xs.min()))
        x_max = min(w, int(xs.max()) + 1)
        y_min = max(0, int(ys.min()))
        y_max = min(h, int(ys.max()) + 1)
        if x_max <= x_min or y_max <= y_min:
            return None

        crop = image[y_min:y_max, x_min:x_max]
        mask_crop = mask[y_min:y_max, x_min:x_max]
        png = cv2.cvtColor(crop, cv2.COLOR_BGR2BGRA)
        png[:, :, 3] = mask_crop
        return png

    def import_directory(
        self,
        dataset_dir: str,
        project_id: str,
    ) -> dict:
        """导入本地 CVAT 格式目录。

        与 import_zip 相同的流程，但直接读取磁盘上已存在的目录，
        适用于服务器上已解压的数据集（支持合并数据集场景）。

        目录结构要求：
            dataset_dir/
            ├── annotations.xml
            └── images/
                ├── 001.jpg
                ├── 002.jpg
                └── ...

        Args:
            dataset_dir: 数据集根目录（包含 annotations.xml）
            project_id: 项目ID

        Returns:
            {
                "total_images": int,
                "defects_imported": int,
                "backgrounds_imported": int,
                "extract_dir": str
            }

        Raises:
            FileNotFoundError: annotations.xml 不存在
        """
        logger.info(f"开始导入本地CVAT目录: {dataset_dir}")
        if not os.path.isdir(dataset_dir):
            raise FileNotFoundError(f"目录不存在: {dataset_dir}")

        # 查找 annotations.xml
        annotations_path: Optional[str] = None
        for root, _dirs, files in os.walk(dataset_dir):
            if "annotations.xml" in files:
                annotations_path = os.path.join(root, "annotations.xml")
                break

        if not annotations_path:
            raise FileNotFoundError(
                f"annotations.xml not found in {dataset_dir}"
            )

        # 解析 XML
        with open(annotations_path, "r", encoding="utf-8") as f:
            xml_content = f.read()
        images = self.parse_xml(xml_content)
        logger.info(f"解析到 {len(images)} 张图片")

        # 导入图片与标注
        defects_imported = 0
        backgrounds_imported = 0

        for image_info in images:
            image_path = self._resolve_image_path(dataset_dir, image_info["name"])

            # 所有图片都作为背景图导入
            self.background_store.add(
                project_id=project_id,
                image_path=image_path,
                width=image_info["width"],
                height=image_info["height"],
                source="cvat_directory",
                metadata={
                    "source_image": image_info["name"],
                    "image_id": image_info["image_id"],
                    "source_dir": dataset_dir,
                },
            )
            backgrounds_imported += 1

            # 有标注的图片：每个标注作为缺陷样本导入（含抠图）
            for annotation in image_info["annotations"]:
                self._extract_defect(
                    annotation, image_info, project_id, image_path
                )
                defects_imported += 1

        result = {
            "total_images": len(images),
            "defects_imported": defects_imported,
            "backgrounds_imported": backgrounds_imported,
            "extract_dir": dataset_dir,
        }
        logger.info(f"目录导入完成: {result}")
        return result

    @staticmethod
    def _compute_bbox_size(annotation: dict) -> tuple[Optional[int], Optional[int]]:
        """根据标注类型计算 bbox 宽高

        Args:
            annotation: 标注 dict

        Returns:
            (width, height)，box/obb 为 xbr-xtl/ybr-ytl，
            polygon 为点的边界框宽高
        """
        annotation_type = annotation["annotation_type"]
        if annotation_type in ("box", "obb"):
            xtl = annotation.get("xtl")
            ytl = annotation.get("ytl")
            xbr = annotation.get("xbr")
            ybr = annotation.get("ybr")
            if None in (xtl, ytl, xbr, ybr):
                return None, None
            return int(round(xbr - xtl)), int(round(ybr - ytl))
        elif annotation_type == "polygon":
            points = annotation.get("points") or []
            if not points:
                return None, None
            xs = [p[0] for p in points]
            ys = [p[1] for p in points]
            return int(round(max(xs) - min(xs))), int(round(max(ys) - min(ys)))
        return None, None
