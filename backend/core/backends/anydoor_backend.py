# backend/core/backends/anydoor_backend.py
"""
AnyDoor模型推理backend实现
用于对象插入（object insertion）
"""
import torch
import cv2
import einops
import numpy as np
from PIL import Image
from typing import Dict, Any, Tuple, Optional
import os
import yaml
import random


class AnyDoorBackend:
    """AnyDoor对象插入模型backend"""

    def __init__(self, config_path: str = "backend/config/model_paths.yaml"):
        """初始化AnyDoor backend，加载模型"""
        self.config = self._load_config(config_path)
        self.dinov2_path = self.config["anydoor"]["dinov2_path"]
        self.checkpoint_path = self.config["anydoor"]["checkpoint_path"]
        self.safetensors_path = self.config["anydoor"].get("safetensors_path")
        self.device = self._get_device()

        # 模型和采样器
        self.model = None
        self.ddim_sampler = None

        # 加载AnyDoor模型
        self._load_anydoor_model()

    def _load_config(self, config_path: str) -> Dict[str, Any]:
        """加载配置文件"""
        if not os.path.exists(config_path):
            # 默认配置
            return {
                "anydoor": {
                    "dinov2_path": "/home/ubuntu/projects/AnyDoor/models/dinov2_vitg14_pretrain.pth",
                    "checkpoint_path": "/home/ubuntu/projects/AnyDoor/models/epoch=1-step=8687.ckpt",
                    "safetensors_path": "/home/ubuntu/projects/AnyDoor/models/epoch=1-step=8687.safetensors"
                }
            }

        with open(config_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)

    def _get_device(self) -> torch.device:
        """获取推理设备"""
        if torch.cuda.is_available():
            return torch.device("cuda")
        elif torch.backends.mps.is_available():
            return torch.device("mps")
        else:
            return torch.device("cpu")

    def _load_anydoor_model(self):
        """加载AnyDoor模型"""
        try:
            # 设置OpenCV线程数（防止多线程冲突）
            cv2.setNumThreads(0)
            cv2.ocl.setUseOpenCL(False)

            # 导入AnyDoor相关模块
            # 注意：ldm/modules/encoders/modules.py 模块级代码中加载
            # configs/anydoor.yaml（已在服务器上补丁为绝对路径）。
            # dinov2/hubconf.py 需要在 sys.path 中。
            import sys
            anydoor_path = "/home/ubuntu/projects/AnyDoor"
            if anydoor_path not in sys.path:
                sys.path.insert(0, anydoor_path)
            # dinov2 的 hubconf.py 需要在 sys.path 中
            dinov2_path = os.path.join(anydoor_path, "dinov2")
            if dinov2_path not in sys.path:
                sys.path.insert(0, dinov2_path)

            from cldm.model import create_model, load_state_dict
            from cldm.ddim_hacked import DDIMSampler
            from cldm.hack import disable_verbosity
            from omegaconf import OmegaConf

            # 禁用verbose输出
            disable_verbosity()

            # 加载配置文件
            config_file = os.path.join(anydoor_path, "configs/inference.yaml")
            if os.path.exists(config_file):
                config = OmegaConf.load(config_file)
                model_ckpt = config.pretrained_model
                model_config = config.config_file
                # inference.yaml 中的路径是相对路径，需转换为绝对路径
                if not os.path.isabs(model_ckpt):
                    model_ckpt = os.path.join(anydoor_path, model_ckpt)
                if not os.path.isabs(model_config):
                    model_config = os.path.join(anydoor_path, model_config)
            else:
                # 使用默认配置
                model_ckpt = self.checkpoint_path
                model_config = os.path.join(anydoor_path, "configs/anydoor.yaml")

            # 创建模型
            self.model = create_model(model_config).cpu()

            # 加载权重
            if self.safetensors_path and os.path.exists(self.safetensors_path):
                # 使用safetensors格式
                from safetensors.torch import load_file
                state_dict = load_file(self.safetensors_path)
                self.model.load_state_dict(state_dict, strict=False)
            elif os.path.exists(model_ckpt):
                # 使用checkpoint格式
                state_dict = load_state_dict(model_ckpt, location='cpu')
                self.model.load_state_dict(state_dict, strict=False)
            else:
                raise FileNotFoundError(f"Model checkpoint not found: {model_ckpt}")

            # 移动到GPU
            self.model = self.model.to(self.device)

            # 创建DDIM采样器
            self.ddim_sampler = DDIMSampler(self.model)

            print(f"✅ AnyDoor模型加载成功，device={self.device}")

        except ImportError as e:
            print(f"❌ AnyDoor模块未安装或导入失败: {str(e)}")
            print(f"   请确保AnyDoor项目在: /home/ubuntu/projects/AnyDoor")
            raise ImportError(f"AnyDoor module not available: {str(e)}")

        except FileNotFoundError as e:
            print(f"❌ AnyDoor模型文件不存在: {str(e)}")
            raise

        except Exception as e:
            print(f"❌ AnyDoor模型加载失败: {str(e)}")
            raise

    def insert(
        self,
        background: np.ndarray,
        object: np.ndarray,
        placement: Dict[str, Any],
        config: Dict[str, Any]
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        执行对象插入

        Args:
            background: 背景图像（RGB，numpy array）
            object: 对象图像（RGBA或RGB，numpy array）
            placement: 放置位置配置，包含：
                - bbox: [x, y, width, height]
                - anchor: 位置锚点
                - scale: 缩放比例
            config: 其他配置，包含：
                - guidance_scale: 引导系数（默认4.5）
                - ddim_steps: DDIM步数（默认50）
                - control_strength: 控制强度（默认1.0）

        Returns:
            (composed_image, composed_mask): 合成图像和mask
        """
        try:
            # 准备参考图像和mask
            ref_image, ref_mask = self._prepare_reference(object)

            # 准备目标图像和mask
            tar_image, tar_mask = self._prepare_target(background, placement)

            # 获取推理参数
            guidance_scale = config.get("guidance_scale", 4.5)
            ddim_steps = config.get("ddim_steps", 50)
            control_strength = config.get("control_strength", 1.0)
            seed = config.get("seed", random.randint(0, 65535))

            # 执行推理
            gen_image = self._inference_single_image(
                ref_image, ref_mask, tar_image, tar_mask,
                guidance_scale=guidance_scale,
                ddim_steps=ddim_steps,
                strength=control_strength,
                seed=seed
            )

            # 创建合成mask
            composed_mask = self._create_composed_mask(gen_image, tar_image, placement)

            return gen_image, composed_mask

        except Exception as e:
            print(f"❌ AnyDoor对象插入失败: {str(e)}")
            # Fallback: 简单粘贴
            return self._simple_paste_fallback(background, object, placement)

    def _prepare_reference(self, object: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """准备参考图像和mask"""
        # 如果对象图像是RGBA格式
        if object.shape[2] == 4:
            # 提取RGB和alpha通道
            ref_image = object[:, :, :3]
            ref_mask = (object[:, :, 3] > 128).astype(np.uint8)
        else:
            # 如果没有alpha通道，假设整个图像都是对象
            ref_image = object
            ref_mask = np.ones(object.shape[:2], dtype=np.uint8)

        # 转换为RGB格式（如果是BGR）
        ref_image = cv2.cvtColor(ref_image, cv2.COLOR_BGR2RGB) if ref_image.shape[2] == 3 else ref_image

        return ref_image, ref_mask

    def _prepare_target(
        self,
        background: np.ndarray,
        placement: Dict[str, Any]
    ) -> Tuple[np.ndarray, np.ndarray]:
        """准备目标图像和mask"""
        # 背景图像转换为RGB
        tar_image = cv2.cvtColor(background, cv2.COLOR_BGR2RGB) if background.shape[2] == 3 else background

        # 从placement创建目标mask
        bbox = placement.get("bbox", [0, 0, tar_image.shape[1], tar_image.shape[0]])
        x, y, w, h = bbox

        # 创建目标mask（标记需要插入的区域）
        tar_mask = np.zeros(tar_image.shape[:2], dtype=np.uint8)
        tar_mask[y:y+h, x:x+w] = 255

        return tar_image, tar_mask

    def _inference_single_image(
        self,
        ref_image: np.ndarray,
        ref_mask: np.ndarray,
        tar_image: np.ndarray,
        tar_mask: np.ndarray,
        guidance_scale: float = 4.5,
        ddim_steps: int = 50,
        strength: float = 1.0,
        seed: int = -1
    ) -> np.ndarray:
        """执行单张图像的AnyDoor推理"""
        try:
            # 导入辅助函数
            from datasets.data_utils import (
                get_bbox_from_mask, expand_bbox, expand_image_mask,
                pad_to_square, box2squre, box_in_box, sobel
            )

            # ===== 处理参考图像 =====
            ref_box_yyxx = get_bbox_from_mask(ref_mask)

            # 过滤mask
            ref_mask_3 = np.stack([ref_mask, ref_mask, ref_mask], -1)
            masked_ref_image = ref_image * ref_mask_3 + np.ones_like(ref_image) * 255 * (1 - ref_mask_3)

            y1, y2, x1, x2 = ref_box_yyxx
            masked_ref_image = masked_ref_image[y1:y2, x1:x2, :]
            ref_mask = ref_mask[y1:y2, x1:x2]

            # 扩展图像和mask
            ratio = random.randint(12, 13) / 10
            masked_ref_image, ref_mask = expand_image_mask(masked_ref_image, ref_mask, ratio=ratio)
            ref_mask_3 = np.stack([ref_mask, ref_mask, ref_mask], -1)

            # 转换为正方形并resize
            masked_ref_image = pad_to_square(masked_ref_image, pad_value=255, random=False)
            masked_ref_image = cv2.resize(masked_ref_image.astype(np.uint8), (224, 224)).astype(np.uint8)

            ref_mask_3 = pad_to_square(ref_mask_3 * 255, pad_value=0, random=False)
            ref_mask_3 = cv2.resize(ref_mask_3.astype(np.uint8), (224, 224)).astype(np.uint8)
            ref_mask = ref_mask_3[:, :, 0]

            # 创建collage图像
            ref_mask_3 = np.stack([ref_mask, ref_mask, ref_mask], -1)
            ref_image_collage = sobel(masked_ref_image, ref_mask / 255)

            # ===== 处理目标图像 =====
            tar_box_yyxx = get_bbox_from_mask(tar_mask)
            tar_box_yyxx = expand_bbox(tar_mask, tar_box_yyxx, ratio=[1.1, 1.2])

            # Crop
            tar_box_yyxx_crop = expand_bbox(tar_image, tar_box_yyxx, ratio=[1.5, 3])
            tar_box_yyxx_crop = box2squre(tar_image, tar_box_yyxx_crop)
            y1, y2, x1, x2 = tar_box_yyxx_crop

            cropped_target_image = tar_image[y1:y2, x1:x2, :]
            tar_box_yyxx = box_in_box(tar_box_yyxx, tar_box_yyxx_crop)
            y1, y2, x1, x2 = tar_box_yyxx

            # Collage
            ref_image_collage = cv2.resize(ref_image_collage, (x2 - x1, y2 - y1))
            ref_mask_compose = cv2.resize(ref_mask.astype(np.uint8), (x2 - x1, y2 - y1))
            ref_mask_compose = (ref_mask_compose > 128).astype(np.uint8)

            collage = cropped_target_image.copy()
            collage[y1:y2, x1:x2, :] = ref_image_collage

            collage_mask = cropped_target_image.copy() * 0.0
            collage_mask[y1:y2, x1:x2, :] = 1.0

            # Pad和resize
            H1, W1 = collage.shape[0], collage.shape[1]
            cropped_target_image = pad_to_square(cropped_target_image, pad_value=0, random=False).astype(np.uint8)
            collage = pad_to_square(collage, pad_value=0, random=False).astype(np.uint8)
            collage_mask = pad_to_square(collage_mask, pad_value=-1, random=False).astype(np.uint8)

            H2, W2 = collage.shape[0], collage.shape[1]
            cropped_target_image = cv2.resize(cropped_target_image, (512, 512)).astype(np.float32)
            collage = cv2.resize(collage, (512, 512)).astype(np.float32)
            collage_mask = (cv2.resize(collage_mask, (512, 512)).astype(np.float32) > 0.5).astype(np.float32)

            # 归一化
            masked_ref_image_aug = masked_ref_image / 255
            cropped_target_image = cropped_target_image / 127.5 - 1.0
            collage = collage / 127.5 - 1.0
            collage = np.concatenate([collage, collage_mask[:, :, :1]], -1)

            # ===== 推理 =====
            if seed >= 0:
                random.seed(seed)

            num_samples = 1

            control = torch.from_numpy(collage.copy()).float().to(self.device)
            control = torch.stack([control for _ in range(num_samples)], dim=0)
            control = einops.rearrange(control, 'b h w c -> b c h w').clone()

            clip_input = torch.from_numpy(masked_ref_image_aug.copy()).float().to(self.device)
            clip_input = torch.stack([clip_input for _ in range(num_samples)], dim=0)
            clip_input = einops.rearrange(clip_input, 'b h w c -> b c h w').clone()

            H, W = 512, 512

            cond = {
                "c_concat": [control],
                "c_crossattn": [self.model.get_learned_conditioning(clip_input)]
            }
            un_cond = {
                "c_concat": [control],
                "c_crossattn": [self.model.get_learned_conditioning([torch.zeros((1, 3, 224, 224))] * num_samples)]
            }
            shape = (4, H // 8, W // 8)

            self.model.control_scales = [strength] * 13

            samples, intermediates = self.ddim_sampler.sample(
                ddim_steps, num_samples,
                shape, cond, verbose=False, eta=0.0,
                unconditional_guidance_scale=guidance_scale,
                unconditional_conditioning=un_cond
            )

            x_samples = self.model.decode_first_stage(samples)
            x_samples = (einops.rearrange(x_samples, 'b c h w -> b h w c') * 127.5 + 127.5).cpu().numpy()

            pred = x_samples[0]
            pred = np.clip(pred, 0, 255)

            # Crop back
            sizes = np.array([H1, W1, H2, W2])
            tar_box_yyxx_crop = np.array(tar_box_yyxx_crop)
            gen_image = self._crop_back(pred, tar_image, sizes, tar_box_yyxx_crop)

            return gen_image

        except Exception as e:
            print(f"❌ AnyDoor推理失败: {str(e)}")
            raise

    def _crop_back(
        self,
        pred: np.ndarray,
        tar_image: np.ndarray,
        extra_sizes: np.ndarray,
        tar_box_yyxx_crop: np.ndarray
    ) -> np.ndarray:
        """将预测结果裁剪回原始尺寸"""
        H1, W1, H2, W2 = extra_sizes
        y1, y2, x1, x2 = tar_box_yyxx_crop
        pred = cv2.resize(pred, (int(W2), int(H2)))
        m = 5  # margin pixel

        if W1 == H1:
            tar_image[int(y1+m):int(y2-m), int(x1+m):int(x2-m), :] = pred[m:-m, m:-m]
            return tar_image

        if W1 < W2:
            pad1 = int((W2 - W1) / 2)
            pad2 = int(W2 - W1 - pad1)
            pred = pred[:, pad1:-pad2, :]
        else:
            pad1 = int((H2 - H1) / 2)
            pad2 = int(H2 - H1 - pad1)
            pred = pred[pad1:-pad2, :, :]

        gen_image = tar_image.copy()
        gen_image[int(y1+m):int(y2-m), int(x1+m):int(x2-m), :] = pred[m:-m, m:-m]
        return gen_image

    def _create_composed_mask(
        self,
        gen_image: np.ndarray,
        tar_image: np.ndarray,
        placement: Dict[str, Any]
    ) -> np.ndarray:
        """创建合成mask"""
        # 简化实现：返回整个插入区域的mask
        bbox = placement.get("bbox", [0, 0, gen_image.shape[1], gen_image.shape[0]])
        x, y, w, h = bbox

        mask = np.zeros(gen_image.shape[:2], dtype=np.uint8)
        mask[int(y):int(y+h), int(x):int(x+w)] = 255

        return mask

    def _simple_paste_fallback(
        self,
        background: np.ndarray,
        object: np.ndarray,
        placement: Dict[str, Any]
    ) -> Tuple[np.ndarray, np.ndarray]:
        """简单粘贴fallback"""
        result = background.copy()
        bbox = placement.get("bbox", [0, 0, object.shape[1], object.shape[0]])
        x, y, w, h = [int(v) for v in bbox]

        # 简单粘贴（支持alpha混合）
        if object.shape[2] == 4:
            obj_rgb = object[:, :, :3]
            alpha = object[:, :, 3:4] / 255.0

            # 确保区域大小匹配
            obj_h, obj_w = obj_rgb.shape[:2]
            if y + obj_h <= result.shape[0] and x + obj_w <= result.shape[1]:
                bg_region = result[y:y+obj_h, x:x+obj_w]
                blended = (obj_rgb * alpha + bg_region * (1 - alpha)).astype(np.uint8)
                result[y:y+obj_h, x:x+obj_w] = blended

                # 创建mask
                mask = np.zeros(result.shape[:2], dtype=np.uint8)
                mask[y:y+obj_h, x:x+obj_w] = object[:, :, 3]
            else:
                # 尺寸不匹配，缩放
                obj_resized = cv2.resize(object, (w, h))
                obj_rgb = obj_resized[:, :, :3]
                alpha = obj_resized[:, :, 3:4] / 255.0
                bg_region = result[y:y+h, x:x+w]
                blended = (obj_rgb * alpha + bg_region * (1 - alpha)).astype(np.uint8)
                result[y:y+h, x:x+w] = blended

                mask = np.zeros(result.shape[:2], dtype=np.uint8)
                mask[y:y+h, x:x+w] = obj_resized[:, :, 3]
        else:
            # 无alpha通道，直接粘贴
            obj_resized = cv2.resize(object, (w, h))
            result[y:y+h, x:x+w] = obj_resized

            mask = np.zeros(result.shape[:2], dtype=np.uint8)
            mask[y:y+h, x:x+w] = 255

        return result, mask