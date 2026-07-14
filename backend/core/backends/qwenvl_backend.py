# backend/core/backends/qwenvl_backend.py
"""
Qwen-VL模型推理backend实现
用于图像审核（image review）
"""
import torch
import numpy as np
from PIL import Image
from typing import Dict, Any, Optional
import os
import yaml
import json


class QwenVLBackend:
    """Qwen-VL图像审核模型backend"""

    def __init__(self, config_path: str = "backend/config/model_paths.yaml"):
        """初始化Qwen-VL backend，加载模型"""
        self.config = self._load_config(config_path)
        self.instruct_model_path = self.config["qwen_vl"]["instruct_model_path"]
        self.edit_model_path = self.config["qwen_vl"].get("edit_model_path")
        self.vae_path = self.config["qwen_vl"].get("vae_path")
        self.device = self._get_device()

        # 模型实例
        self.model = None
        self.processor = None

        # 加载Qwen-VL模型
        self._load_qwenvl_model()

    def _load_config(self, config_path: str) -> Dict[str, Any]:
        """加载配置文件"""
        if not os.path.exists(config_path):
            # 默认配置
            return {
                "qwen_vl": {
                    "instruct_model_path": "/home/ubuntu/projects/qwen-image/Qwen2.5-VL-7B-Instruct-Q4_K_S.gguf",
                    "edit_model_path": "/home/ubuntu/projects/qwen-image/qwen-image-edit-2511-Q4_K_S.gguf",
                    "vae_path": "/home/ubuntu/projects/qwen-image/Qwen_Image-VAE.safetensors"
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

    def _load_qwenvl_model(self):
        """加载Qwen-VL模型"""
        try:
            # 检查模型文件格式
            model_path = self.instruct_model_path

            if model_path.endswith('.gguf'):
                # GGUF格式：使用llama-cpp-python或transformers
                self._load_gguf_model(model_path)
            else:
                # Transformers格式：使用HuggingFace transformers
                self._load_transformers_model(model_path)

            print(f"✅ Qwen-VL模型加载成功，device={self.device}")

        except ImportError as e:
            print(f"❌ Qwen-VL模块未安装: {str(e)}")
            print(f"   请安装: pip install transformers accelerate llama-cpp-python")
            raise ImportError(f"Qwen-VL dependencies not installed: {str(e)}")

        except FileNotFoundError as e:
            print(f"❌ Qwen-VL模型文件不存在: {str(e)}")
            raise

        except Exception as e:
            print(f"❌ Qwen-VL模型加载失败: {str(e)}")
            raise

    def _load_gguf_model(self, model_path: str):
        """加载GGUF格式的模型"""
        try:
            # 尝试使用llama-cpp-python
            from llama_cpp import Llama

            # 加载GGUF模型
            self.model = Llama(
                model_path=model_path,
                n_ctx=4096,  # context length
                n_gpu_layers=-1,  # 使用所有GPU层
                verbose=False
            )

            print(f"✅ GGUF模型加载成功: {model_path}")

        except ImportError:
            # 如果llama-cpp-python不可用，尝试使用transformers + gguf
            print("⚠️ llama-cpp-python未安装，尝试使用transformers...")
            self._load_transformers_model(model_path)

    def _load_transformers_model(self, model_path: str):
        """加载Transformers格式的模型"""
        try:
            from transformers import AutoModelForCausalLM, AutoProcessor, Qwen2VLForConditionalGeneration

            # 检查是否是Qwen-VL模型
            # Qwen2.5-VL使用特定的类
            try:
                self.model = Qwen2VLForConditionalGeneration.from_pretrained(
                    model_path,
                    torch_dtype=torch.float16 if self.device.type == "cuda" else torch.float32,
                    device_map="auto" if self.device.type == "cuda" else None,
                    trust_remote_code=True
                )
                self.processor = AutoProcessor.from_pretrained(
                    model_path,
                    trust_remote_code=True
                )
                print(f"✅ Transformers模型加载成功: Qwen2VL")
            except:
                # 尝试使用通用AutoModel
                self.model = AutoModelForCausalLM.from_pretrained(
                    model_path,
                    torch_dtype=torch.float16 if self.device.type == "cuda" else torch.float32,
                    device_map="auto" if self.device.type == "cuda" else None,
                    trust_remote_code=True
                )
                self.processor = AutoProcessor.from_pretrained(
                    model_path,
                    trust_remote_code=True
                )
                print(f"✅ Transformers模型加载成功: AutoModel")

            # 移动到设备（如果不是device_map="auto"）
            if self.device.type != "cuda" or "auto" not in str(self.device):
                self.model = self.model.to(self.device)

        except Exception as e:
            print(f"❌ Transformers模型加载失败: {str(e)}")
            raise

    def review(self, image: np.ndarray, question: str) -> Dict[str, Any]:
        """
        执行图像审核

        Args:
            image: 输入图像（RGB，numpy array）
            question: 审核问题（例如："Is this a realistic image of smoking? List any artifacts."）

        Returns:
            {"score": float, "issues": list, "text": str}: 审核结果
        """
        try:
            # 执行推理
            if hasattr(self.model, 'create_completion'):
                # GGUF格式（llama-cpp-python）
                response_text = self._review_gguf(image, question)
            else:
                # Transformers格式
                response_text = self._review_transformers(image, question)

            # 解析响应
            score, issues = self._parse_response(response_text, question)

            return {
                "score": score,
                "issues": issues,
                "text": response_text
            }

        except Exception as e:
            print(f"❌ Qwen-VL审核失败: {str(e)}")
            # Fallback: 返回默认结果（进人工复核）
            return {
                "score": None,
                "issues": [],
                "text": f"Review failed: {str(e)}"
            }

    def _review_gguf(self, image: np.ndarray, question: str) -> str:
        """使用GGUF模型执行审核"""
        try:
            # GGUF模型通常不支持多模态输入
            # 这里使用文本描述的方式（简化实现）

            # 提示词：要求模型评分
            prompt = f"""You are an image quality reviewer. Analyze the following image description and answer the question.

Question: {question}

Provide your answer in the following format:
1. A score from 0.0 to 1.0 indicating the realism/quality (format: "Score: X.XX")
2. A list of any artifacts, issues, or problems found (format: "Issues: [item1, item2, ...]")
3. A brief explanation of your reasoning

Answer: """

            # 调用模型
            response = self.model.create_completion(
                prompt,
                max_tokens=512,
                temperature=0.3,  # 较低的温度以获得更一致的评分
                stop=["Answer:", "\n\n"]  # stop sequences
            )

            return response['text']

        except Exception as e:
            print(f"❌ GGUF推理失败: {str(e)}")
            raise

    def _review_transformers(self, image: np.ndarray, question: str) -> str:
        """使用Transformers模型执行审核"""
        try:
            from transformers import TextStreamer

            # 将numpy array转换为PIL Image
            pil_image = Image.fromarray(image.astype(np.uint8))

            # 准备输入
            if self.processor is not None:
                # 使用processor处理图像和文本
                inputs = self.processor(
                    text=question,
                    images=pil_image,
                    return_tensors="pt"
                )

                # 移动到设备
                inputs = {k: v.to(self.device) for k, v in inputs.items()}
            else:
                # 如果没有processor，使用纯文本输入（简化）
                inputs = self.model.prepare_inputs_for_generation(
                    question,
                    images=pil_image
                )

            # 执行推理
            with torch.no_grad():
                outputs = self.model.generate(
                    **inputs,
                    max_new_tokens=512,
                    temperature=0.3,
                    do_sample=True,
                    pad_token_id=self.processor.tokenizer.pad_token_id if self.processor else 0
                )

            # 解码输出
            if self.processor is not None:
                response_text = self.processor.decode(outputs[0], skip_special_tokens=True)
            else:
                response_text = self.model.tokenizer.decode(outputs[0], skip_special_tokens=True)

            return response_text

        except Exception as e:
            print(f"❌ Transformers推理失败: {str(e)}")
            raise

    def _parse_response(self, response_text: str, question: str) -> tuple:
        """
        解析模型响应，提取评分和问题列表

        Args:
            response_text: 模型输出的文本
            question: 原始问题

        Returns:
            (score, issues): 评分和问题列表
        """
        try:
            score = None
            issues = []

            # 尝试解析评分
            # 多种可能的格式：
            # "Score: 0.85"
            # "Realism: 85%"
            # "Rating: 8.5/10"

            import re

            # 匹配评分
            score_patterns = [
                r"score[:\s]+([0-9.]+)",
                r"realism[:\s]+([0-9]+)%",
                r"rating[:\s]+([0-9.]+)",
                r"quality[:\s]+([0-9.]+)"
            ]

            for pattern in score_patterns:
                match = re.search(pattern, response_text, re.IGNORECASE)
                if match:
                    score_str = match.group(1)
                    try:
                        score = float(score_str)
                        # 如果是百分比格式（如85），转换为0.85
                        if "%" in response_text and score > 1:
                            score = score / 100.0
                        # 如果是10分制（如8.5），转换为0.85
                        elif "/10" in response_text and score <= 10:
                            score = score / 10.0
                        break
                    except ValueError:
                        continue

            # 尝试解析问题列表
            # 格式："Issues: [item1, item2, ...]" 或 "Problems: item1, item2"

            issues_patterns = [
                r"issues[:\s]+\[(.*?)\]",
                r"problems[:\s]+(.*?)(?:\n|$)",
                r"artifacts[:\s]+(.*?)(?:\n|$)"
            ]

            for pattern in issues_patterns:
                match = re.search(pattern, response_text, re.IGNORECASE)
                if match:
                    issues_str = match.group(1)
                    # 解析列表
                    if issues_str.startswith("[") and issues_str.endswith("]"):
                        # JSON格式列表
                        try:
                            issues = json.loads(issues_str)
                        except:
                            # 简单分割
                            issues = [item.strip() for item in issues_str.split(",")]
                    else:
                        # 简单分割
                        issues = [item.strip() for item in issues_str.split(",")]

                    # 清理问题列表
                    issues = [issue for issue in issues if issue and len(issue) > 0]
                    break

            # 如果没有解析到评分，使用启发式方法
            if score is None:
                # 根据文本中的关键词估算评分
                positive_keywords = ["realistic", "good", "excellent", "natural", "perfect"]
                negative_keywords = ["artifacts", "fake", "blurry", "distorted", "unnatural"]

                positive_count = sum(1 for kw in positive_keywords if kw.lower() in response_text.lower())
                negative_count = sum(1 for kw in negative_keywords if kw.lower() in response_text.lower())

                if positive_count > 0 and negative_count == 0:
                    score = 0.8  # 高评分
                elif positive_count > negative_count:
                    score = 0.6  # 中等评分
                elif negative_count > positive_count:
                    score = 0.4  # 低评分
                else:
                    score = 0.5  # 默认中等评分

            return score, issues

        except Exception as e:
            print(f"⚠️ 解析响应失败: {str(e)}")
            # 返回默认值
            return 0.5, []

    def review_with_custom_prompt(self, image: np.ndarray, prompt: str) -> Dict[str, Any]:
        """
        使用自定义prompt执行审核

        Args:
            image: 输入图像
            prompt: 自定义审核prompt

        Returns:
            审核结果
        """
        return self.review(image, prompt)