#!/usr/bin/env python3
"""检查 AnyDoor 依赖是否可用"""
import sys
sys.path.insert(0, '/home/ubuntu/projects/AnyDoor')

modules = [
    ('cldm.model', 'create_model'),
    ('cldm.ddim_hacked', 'DDIMSampler'),
    ('cldm.hack', 'disable_verbosity'),
    ('omegaconf', 'OmegaConf'),
    ('datasets.data_utils', 'get_bbox_from_mask'),
    ('einops', None),
    ('safetensors.torch', 'load_file'),
]

for mod_name, attr in modules:
    try:
        mod = __import__(mod_name, fromlist=[attr] if attr else [])
        if attr:
            getattr(mod, attr)
        print(f"{mod_name} OK")
    except Exception as e:
        print(f"{mod_name} FAIL: {e}")
