# backend/api/routers/templates.py
from fastapi import APIRouter
from api.schemas.template import TemplateListResponse, Template
import yaml
import os
from pathlib import Path

router = APIRouter(prefix="/api/v1/templates", tags=["templates"])


@router.get("/", response_model=TemplateListResponse)
async def list_templates():
    """获取模板列表（SubTask 11.4）"""
    templates_dir = Path("backend/core/orchestrator/templates")
    templates = []

    # 遍历所有 .yaml 文件
    if templates_dir.exists():
        for template_file in templates_dir.glob("*.yaml"):
            try:
                with open(template_file, 'r', encoding='utf-8') as f:
                    config = yaml.safe_load(f)

                    template = Template(
                        name=config.get("name", template_file.stem),
                        category=config.get("category"),
                        nodes=config.get("nodes", []),
                        config=config.get("config", {})
                    )
                    templates.append(template)

            except Exception as e:
                # 跳过解析失败的模板
                continue

    return TemplateListResponse(templates=templates)