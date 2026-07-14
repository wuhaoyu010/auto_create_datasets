"""
CombinationTracker - 组合去重跟踪器

跟踪已使用的 (背景ID, 缺陷ID集合) 组合，避免生成重复的合成图片。
同样的背景 + 同样的缺陷组合视为重复。
"""


class CombinationTracker:
    """组合去重跟踪器：跟踪已使用的(背景ID, 缺陷ID集合)组合"""

    def __init__(self):
        self._used: set[str] = set()  # 存储组合的哈希key

    @staticmethod
    def _make_key(bg_id: str, defect_ids: frozenset[str]) -> str:
        """生成组合的唯一key

        Args:
            bg_id: 背景图ID
            defect_ids: 缺陷ID的不可变集合

        Returns:
            组合key字符串，格式: "bg_id|sorted_defect_ids_joined_by_comma"
        """
        sorted_ids = sorted(defect_ids)
        return f"{bg_id}|{','.join(sorted_ids)}"

    def is_used(self, bg_id: str, defect_ids: set[str]) -> bool:
        """检查组合是否已使用"""
        key = self._make_key(bg_id, frozenset(defect_ids))
        return key in self._used

    def mark_used(self, bg_id: str, defect_ids: set[str]) -> None:
        """标记组合为已使用"""
        key = self._make_key(bg_id, frozenset(defect_ids))
        self._used.add(key)

    def reset(self) -> None:
        """重置所有记录"""
        self._used.clear()

    @property
    def count(self) -> int:
        """已记录的组合数量"""
        return len(self._used)
