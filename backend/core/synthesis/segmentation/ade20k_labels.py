"""
segmentation.ade20k_labels - ADE20K 语义分割类别标签

定义 ADE20K 数据集的 150 个语义类别标签，以及用于缺陷放置约束的
语义区域分组（将细粒度类别归并为可配置的"区域组"）。

标签顺序与 ADE20K 官方 objectInfo150.txt 一致，索引 0-149。
"""
from typing import List, Dict


# ADE20K 150 类完整标签（索引 0-149）
# 来源: https://docs.ultralytics.com/datasets/semantic/ade20k
ADE20K_LABELS: List[str] = [
    "wall",              # 0
    "building",          # 1
    "sky",               # 2
    "floor",             # 3
    "tree",              # 4
    "ceiling",           # 5
    "road",              # 6
    "bed",               # 7
    "windowpane",        # 8
    "grass",             # 9
    "cabinet",           # 10
    "sidewalk",          # 11
    "person",            # 12
    "earth",             # 13
    "door",              # 14
    "table",             # 15
    "mountain",          # 16
    "plant",             # 17
    "curtain",           # 18
    "chair",             # 19
    "car",               # 20
    "water",             # 21
    "painting",          # 22
    "sofa",              # 23
    "shelf",             # 24
    "house",             # 25
    "sea",               # 26
    "mirror",            # 27
    "rug",               # 28
    "field",             # 29
    "armchair",          # 30
    "seat",              # 31
    "fence",             # 32
    "desk",              # 33
    "rock",              # 34
    "wardrobe",          # 35
    "lamp",              # 36
    "bathtub",           # 37
    "railing",           # 38
    "cushion",           # 39
    "base",              # 40
    "box",               # 41
    "column",            # 42
    "signboard",         # 43
    "chest of drawers",  # 44
    "counter",           # 45
    "sand",              # 46
    "sink",              # 47
    "skyscraper",        # 48
    "fireplace",         # 49
    "refrigerator",      # 50
    "grandstand",        # 51
    "path",              # 52
    "stairs",            # 53
    "runway",            # 54
    "case",              # 55
    "pool table",        # 56
    "pillow",            # 57
    "screen door",       # 58
    "stairway",          # 59
    "river",             # 60
    "bridge",            # 61
    "bookcase",          # 62
    "blind",             # 63
    "coffee table",      # 64
    "toilet",            # 65
    "flower",            # 66
    "book",              # 67
    "hill",              # 68
    "bench",             # 69
    "countertop",        # 70
    "stove",             # 71
    "palm",              # 72
    "kitchen island",    # 73
    "computer",          # 74
    "swivel chair",      # 75
    "boat",              # 76
    "bar",               # 77
    "arcade machine",    # 78
    "hovel",             # 79
    "bus",               # 80
    "towel",             # 81
    "light",             # 82
    "truck",             # 83
    "tower",             # 84
    "chandelier",        # 85
    "awning",            # 86
    "streetlight",       # 87
    "booth",             # 88
    "television receiver",  # 89
    "airplane",          # 90
    "dirt track",        # 91
    "apparel",           # 92
    "pole",              # 93
    "land",              # 94
    "bannister",         # 95
    "escalator",         # 96
    "ottoman",           # 97
    "bottle",            # 98
    "buffet",            # 99
    "poster",            # 100
    "stage",             # 101
    "van",               # 102
    "ship",              # 103
    "fountain",          # 104
    "conveyor belt",     # 105
    "canopy",            # 106
    "washer",            # 107
    "plaything",         # 108
    "swimming pool",     # 109
    "stool",             # 110
    "barrel",            # 111
    "basket",            # 112
    "waterfall",         # 113
    "tent",              # 114
    "bag",               # 115
    "minibike",          # 116
    "cradle",            # 117
    "oven",              # 118
    "ball",              # 119
    "food",              # 120
    "step",              # 121
    "tank",              # 122
    "trade name",        # 123
    "microwave",         # 124
    "pot",               # 125
    "animal",            # 126
    "bicycle",           # 127
    "lake",              # 128
    "dishwasher",        # 129
    "screen",            # 130
    "blanket",           # 131
    "sculpture",         # 132
    "hood",              # 133
    "sconce",            # 134
    "vase",              # 135
    "traffic light",     # 136
    "tray",              # 137
    "ashcan",            # 138
    "fan",               # 139
    "pier",              # 140
    "crt screen",        # 141
    "plate",             # 142
    "monitor",           # 143
    "bulletin board",    # 144
    "shower",            # 145
    "radiator",          # 146
    "glass",             # 147
    "clock",             # 148
    "flag",              # 149
]


# 语义区域分组：将细粒度类别归并为可配置的"区域组"
# 在 class_schema 的 allowed_regions 中可使用组名或具体类别名
REGION_GROUPS: Dict[str, List[str]] = {
    # 室外地面类（火、烟头等可放置）
    "ground_outdoor": [
        "road", "earth", "grass", "dirt track", "sand", "land",
        "field", "sidewalk", "path", "runway",
    ],
    # 室内地面类
    "ground_indoor": [
        "floor", "rug",
    ],
    # 桌面/台面类（手机、烟头等可放置）
    "surface_table": [
        "table", "desk", "counter", "countertop", "coffee table",
        "pool table", "kitchen island", "bar", "buffet",
    ],
    # 垂直表面类（裂缝、涂鸦等可放置）
    "vertical_surface": [
        "wall", "ceiling", "fence", "door",
    ],
    # 天空类（火、液体等不可放置）
    "sky": [
        "sky",
    ],
    # 水面类
    "water_surface": [
        "water", "sea", "river", "lake", "swimming pool", "waterfall",
    ],
}


def get_label_name(label_idx: int) -> str:
    """根据索引获取类别名，索引越界返回 'unknown'"""
    if 0 <= label_idx < len(ADE20K_LABELS):
        return ADE20K_LABELS[label_idx]
    return "unknown"


def expand_regions(regions: List[str]) -> set:
    """展开区域组，返回包含组名和具体类别名的完整集合

    Args:
        regions: 用户配置的 allowed_regions 列表，可包含组名和具体类别名

    Returns:
        展开后的类别名集合
    """
    result = set()
    for r in regions:
        result.add(r)
        if r in REGION_GROUPS:
            result.update(REGION_GROUPS[r])
    return result
