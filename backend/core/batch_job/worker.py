"""BatchWorker - 批量作业Worker

执行单个子任务的完整流程：
加载背景图 → 加载缺陷PNG → 数据增强 → 合成 → 验证 → 保存结果。

Worker 不维护状态，每次 execute 调用都是独立的；run_job 循环拉取
pending 子任务并依次执行，结束后统一更新作业状态。
"""
import logging
import os
from typing import Optional

import cv2
import numpy as np

from core.asset_library.background_store import BackgroundStore
from core.asset_library.defect_store import DefectStore
from core.augmentation.engine import AugmentationEngine
from core.augmentation.presets import (
    AugmentationParams,
    Lighting,
    Season,
    Weather,
    merge_presets,
)
from core.batch_job.manager import BatchJobManager
from core.batch_job.models import SubTask, SynthesisConfig
from core.logging_config import get_logger
from core.review.manual_queue import ManualReviewQueue
from core.synthesis.composer import SynthesisComposer
from core.synthesis.segmentation.semantic_cache import SemanticCache

logger = get_logger("core.batch_job.worker")


class BatchWorker:
    """批量作业Worker：执行单个子任务"""

    def __init__(self, db_path: str, output_dir: str = "data/synthesis_output"):
        """
        Args:
            db_path: 数据库路径
            output_dir: 合成结果输出目录
        """
        self.db_path = db_path
        self.output_dir = output_dir
        self.job_manager = BatchJobManager(db_path)
        self.defect_store = DefectStore(db_path)
        self.background_store = BackgroundStore(db_path)
        self.aug_engine = AugmentationEngine()
        self.composer = SynthesisComposer()
        os.makedirs(output_dir, exist_ok=True)
        # 语义分割（懒加载，首次使用时才加载 OneFormer 模型，避免无 GPU 场景启动开销）
        self._segmenter = None
        semantic_cache_dir = os.path.join(
            os.path.dirname(os.path.abspath(output_dir)), "semantic_cache"
        )
        self._semantic_cache = SemanticCache(cache_dir=semantic_cache_dir)
        # AnyDoor 后端（懒加载，仅 compose_mode="quality" 时才加载）
        self._anydoor_backend = None
        # QwenVL 后端（懒加载，仅 enable_auto_filter=True 时才加载）
        self._qwenvl_backend = None
        # 人工复核队列（低分图入队）
        self._review_queue = ManualReviewQueue(db_path)

    def execute(self, subtask: SubTask, config: SynthesisConfig = None) -> bool:
        """执行单个子任务

        流程：
        1. 加载背景图（从BackgroundStore获取路径，cv2.imread读取）
        2. 加载缺陷PNG（从DefectStore获取extracted_png_path，cv2.imread读取，保留alpha通道）
        3. 数据增强（如果config.aug_preset不为None，对背景图应用增强）
        4. 合成（调用SynthesisComposer.compose）
        5. 验证合成结果（检查SynthesisResult.validation.valid）
        6. 保存合成图片到output_dir
        7. 更新子任务状态（completed/failed）

        Args:
            subtask: 子任务
            config: 合成配置（可选，如果为None则不增强）

        Returns:
            True表示成功，False表示失败
        """
        try:
            # 1. 加载背景图
            bg = self.background_store.get(subtask.background_id)
            if bg is None:
                raise ValueError(f"背景图不存在: {subtask.background_id}")

            bg_image = cv2.imread(bg.image_path)
            if bg_image is None:
                # 如果文件不存在，创建一个占位图（测试用）
                bg_image = np.full((1080, 1920, 3), 128, dtype=np.uint8)

            # 2. 数据增强移到合成后执行（见步骤6），避免缺陷与背景光照割裂

            # 3. 加载缺陷PNG
            defects = []
            for defect_id in subtask.defect_ids:
                defect = self.defect_store.get(defect_id)
                if defect is None:
                    logger.warning(f"缺陷样本不存在: {defect_id}")
                    continue

                if defect.extracted_png_path and os.path.exists(defect.extracted_png_path):
                    defect_png = cv2.imread(defect.extracted_png_path, cv2.IMREAD_UNCHANGED)
                else:
                    # 创建占位缺陷PNG（测试用）
                    defect_png = self._create_placeholder_defect(defect)

                defects.append((defect_id, defect_png, defect.class_name))

            if not defects:
                raise ValueError("没有可用的缺陷样本")

            # 3.5 语义分割（带缓存，用于区域约束）
            # 仅当 config 配置了 class_allowed_regions 时才执行分割，
            # 避免无约束作业的额外开销
            semantic_map = None
            class_constraints = None
            if config and config.class_allowed_regions:
                class_constraints = self._build_class_constraints(config)
                if class_constraints:  # 有有效约束才分割
                    semantic_map = self._get_semantic_map(
                        subtask.background_id, bg_image
                    )
                    if semantic_map is None:
                        logger.warning(
                            "语义分割不可用，fallback 到无约束放置"
                            "（background_id=%s）",
                            subtask.background_id,
                        )

            # 4. 合成
            # 融合模式：config.blend_mode 为 None/空 时默认 "alpha"（向后兼容）
            blend_mode = (config.blend_mode if config and config.blend_mode else "alpha")
            # 合成模式：config.compose_mode 为 None/空 时默认 "fast"（向后兼容）
            compose_mode = (config.compose_mode if config and config.compose_mode else "fast")
            # quality 模式需要 AnyDoor 后端；懒加载，失败时 composer 内部会 fallback 到 seamless
            if compose_mode == "quality":
                anydoor = self._get_anydoor_backend()
                if anydoor is not None:
                    self.composer.set_anydoor_backend(anydoor)
                else:
                    logger.warning(
                        "AnyDoor 后端不可用，compose_mode='quality' "
                        "将 fallback 到 seamless 融合"
                    )
            result = self.composer.compose(
                bg_image, defects,
                semantic_map=semantic_map,
                class_constraints=class_constraints,
                blend_mode=blend_mode,
                compose_mode=compose_mode,
            )

            # 5. 验证
            if not result.success:
                raise ValueError("合成失败")

            if result.validation and not result.validation.valid:
                logger.warning(f"验证有错误: {result.validation.errors}")
                # 若包含全黑/极暗亮度错误，则判定子任务失败
                brightness_errors = [
                    e for e in result.validation.errors
                    if "平均亮度过低" in e or "全黑图像" in e
                ]
                if brightness_errors:
                    raise ValueError(f"合成结果亮度异常: {brightness_errors}")

            # 6. 合成后整体增强（缺陷与背景一起变化，避免光照割裂）
            if config and config.aug_preset and config.aug_preset != "none":
                result.image = self._apply_augmentation(result.image, config.aug_preset)

            # 7. 保存
            output_path = os.path.join(self.output_dir, f"{subtask.task_id}.jpg")
            cv2.imwrite(output_path, result.image)

            # 7.5 QwenVL 质量评分（enable_auto_filter=True 时执行）
            # 评分失败不影响子任务完成；低分图入人工复核队列
            if config and config.enable_auto_filter:
                try:
                    review_result = self._review_image(result.image)
                    review_score = review_result.get("score")
                    review_issues = review_result.get("issues", [])

                    if review_score is not None:
                        logger.info(
                            "子任务 %s QwenVL 评分: %.2f, issues: %s",
                            subtask.task_id, review_score, review_issues
                        )
                        # 低分入审核队列（阈值 0.6，对应 10 分制 6 分）
                        if review_score < 0.6:
                            self._review_queue.enqueue(
                                job_id=subtask.job_id,
                                task_id=subtask.task_id,
                                image_path=output_path,
                                annotations=result.annotations,
                                auto_score=review_score,
                                auto_issues=review_issues,
                            )
                            logger.info(
                                "子任务 %s 评分 %.2f < 0.6，入审核队列",
                                subtask.task_id, review_score
                            )
                except Exception as e:
                    logger.warning(
                        "QwenVL 评分失败（不影响子任务完成）: %s", e
                    )

            # 8. 更新状态
            self.job_manager.update_subtask_status(
                task_id=subtask.task_id,
                status="completed",
                result_path=output_path,
                annotations=result.annotations,
            )

            return True

        except Exception as e:
            logger.error(f"子任务执行失败 {subtask.task_id}: {e}", exc_info=True)
            error_detail = f"{type(e).__name__}: {str(e)}"
            self.job_manager.update_subtask_status(
                task_id=subtask.task_id,
                status="failed",
                error=error_detail
            )
            return False

    def _get_semantic_map(
        self, background_id: str, bg_image: np.ndarray
    ) -> Optional[np.ndarray]:
        """获取背景图的语义分割图（带缓存）

        首次对某背景图调用时跑 OneFormer 分割并缓存到磁盘，
        后续调用直接读缓存（<10ms）。

        Args:
            background_id: 背景图ID（用作缓存键）
            bg_image: 背景图 BGR (H, W, 3)

        Returns:
            semantic_map [H, W] int32（ADE20K 类别索引），或 None（分割不可用时）
        """
        # 1. 查缓存
        cached = self._semantic_cache.get(background_id)
        if cached is not None:
            return cached

        # 2. 调 OneFormer（懒加载，避免 import 时加载 torch/transformers）
        if self._segmenter is None:
            try:
                from core.synthesis.segmentation import OneFormerSegmenter
                self._segmenter = OneFormerSegmenter.get_instance()
            except Exception as e:
                logger.warning("OneFormer 模块加载失败: %s", e)
                return None

        semantic_map = self._segmenter.segment(bg_image)
        if semantic_map is not None:
            self._semantic_cache.set(background_id, semantic_map)
        return semantic_map

    def _get_anydoor_backend(self):
        """懒加载 AnyDoor 后端

        仅在 compose_mode="quality" 时调用。首次调用时加载 AnyDoor 模型
        （需要 GPU 和 /home/ubuntu/projects/AnyDoor 项目），后续复用实例。
        加载失败返回 None，composer 会自动 fallback 到 seamless 融合。

        Returns:
            AnyDoorBackend 实例，或 None（不可用时）
        """
        if self._anydoor_backend is None:
            try:
                from core.backends.anydoor_backend import AnyDoorBackend
                self._anydoor_backend = AnyDoorBackend()
                logger.info("AnyDoor 后端加载成功")
            except Exception as e:
                logger.warning("AnyDoor 后端加载失败: %s", e)
                return None
        return self._anydoor_backend

    def _get_qwenvl_backend(self):
        """懒加载 QwenVL 后端

        仅在 config.enable_auto_filter=True 时调用。首次调用时加载 QwenVL 模型
        （需要 GPU 和模型文件），后续复用实例。
        加载失败返回 None，评分逻辑会跳过（不影响子任务完成）。

        Returns:
            QwenVLBackend 实例，或 None（不可用时）
        """
        if self._qwenvl_backend is None:
            try:
                from core.backends.qwenvl_backend import QwenVLBackend
                self._qwenvl_backend = QwenVLBackend()
                logger.info("QwenVL 后端加载成功")
            except Exception as e:
                logger.warning("QwenVL 后端加载失败: %s", e)
                return None
        return self._qwenvl_backend

    def _review_image(self, image: np.ndarray) -> dict:
        """用 QwenVL 评估合成质量

        检查合成图像中是否有明显不合理的合成痕迹（位置/光照/边缘）。
        评分失败时返回 score=None，不影响子任务完成。

        Args:
            image: BGR 图像（worker 内部格式）

        Returns:
            {"score": float|None, "issues": list, "text": str}
            score 范围 0.0-1.0，None 表示评分失败
        """
        backend = self._get_qwenvl_backend()
        if backend is None:
            return {"score": None, "issues": [], "text": "QwenVL backend unavailable"}

        # BGR → RGB（QwenVLBackend.review 需要 RGB 输入）
        rgb_image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)

        question = (
            "请评估这张图像中是否有明显不合理的合成痕迹。"
            "检查：1.物体位置是否合理 2.光照是否一致 3.边缘是否自然。"
            "返回 JSON: {\"score\": 1-10, \"issues\": [\"问题1\", ...]}"
        )

        try:
            return backend.review(rgb_image, question)
        except Exception as e:
            logger.warning("QwenVL review 调用失败: %s", e)
            return {"score": None, "issues": [], "text": f"Review failed: {e}"}

    def _build_class_constraints(self, config: SynthesisConfig) -> Optional[dict]:
        """从 config.class_allowed_regions 构造 per-class 放置约束

        Args:
            config: 合成配置

        Returns:
            {class_name: PlacementConstraints} 或 None（无约束时）
        """
        if not config or not config.class_allowed_regions:
            return None
        from core.synthesis.placement.constraints import PlacementConstraints
        result = {}
        for class_name, regions in config.class_allowed_regions.items():
            if regions:  # 非空才创建约束
                result[class_name] = PlacementConstraints(allowed_regions=regions)
        return result if result else None

    def _apply_augmentation(self, image: np.ndarray, preset: str) -> np.ndarray:
        """应用增强预设

        Args:
            image: BGR图像
            preset: 预设名称 (random/spring/summer/autumn/winter/daylight/
                    golden_hour/low_light/backlight/rain/fog/night)

        Returns:
            增强后的图像。random  preset 下若连续多次抽到极暗组合，
            则放弃本次增强，返回原图。
        """
        from core.augmentation.engine import AugmentationTooDarkError

        if preset == "random":
            # 对 random 预设做重抽，避免单次抽到极暗组合导致黑图
            max_retries = 3
            for attempt in range(1, max_retries + 1):
                try:
                    augmented, _ = self.aug_engine.random_augment(image)
                    return augmented
                except AugmentationTooDarkError as e:
                    logger.warning(
                        "random 增强第 %d/%d 次抽到极暗预设: %s", attempt, max_retries, e
                    )
            logger.warning(
                "random 增强连续 %d 次抽到极暗预设，放弃增强并返回原图", max_retries
            )
            return image

        # 根据预设名称选择对应的枚举值
        season_map = {
            "spring": Season.SPRING,
            "summer": Season.SUMMER,
            "autumn": Season.AUTUMN,
            "winter": Season.WINTER,
        }
        lighting_map = {
            "daylight": Lighting.DAYLIGHT,
            "golden_hour": Lighting.GOLDEN_HOUR,
            "low_light": Lighting.LOW_LIGHT,
            "backlight": Lighting.BACKLIGHT,
        }
        weather_map = {
            "rain": Weather.RAIN,
            "fog": Weather.FOG,
            "night": Weather.NIGHT,
        }

        season = season_map.get(preset)
        lighting = lighting_map.get(preset)
        weather = weather_map.get(preset)

        if season:
            params = merge_presets(season=season)
        elif lighting:
            params = merge_presets(lighting=lighting)
        elif weather:
            params = merge_presets(weather=weather)
        else:
            return image  # 未知预设，不增强

        try:
            augmented, _ = self.aug_engine.augment(image, params)
            return augmented
        except AugmentationTooDarkError as e:
            logger.warning("%s 预设增强后图像过暗，返回原图: %s", preset, e)
            return image

    def _create_placeholder_defect(self, defect) -> np.ndarray:
        """创建占位缺陷PNG（当extracted_png_path不存在时用于测试）"""
        w = defect.width or 30
        h = defect.height or 30
        png = np.zeros((h, w, 4), dtype=np.uint8)
        png[:, :, 2] = 255  # Red
        png[:, :, 3] = 255  # Full opacity
        return png

    def run_job(self, job_id: str, config: SynthesisConfig = None) -> dict:
        """运行整个作业：循环执行所有待处理子任务

        Args:
            job_id: 作业ID
            config: 合成配置

        Returns:
            {"total": int, "completed": int, "failed": int}
        """
        completed = 0
        failed = 0

        while True:
            subtask = self.job_manager.get_next_subtask(job_id)
            if subtask is None:
                break

            success = self.execute(subtask, config)
            if success:
                completed += 1
            else:
                failed += 1

        self.job_manager.update_job_status(job_id)

        return {"total": completed + failed, "completed": completed, "failed": failed}
