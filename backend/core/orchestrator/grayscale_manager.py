"""
灰度配置管理器（Task 19.2 & 19.3）
支持灰度流量分配和统计对比
"""
import yaml
import random
import hashlib
from typing import Dict, Any, Optional, List
from pathlib import Path
from datetime import datetime, timedelta
from collections import defaultdict


class GrayscaleManager:
    """灰度配置管理器"""

    def __init__(self, config_path: str = "backend/config/grayscale.yaml"):
        """
        初始化灰度管理器

        Args:
            config_path: 灰度配置文件路径
        """
        self.config_path = Path(config_path)
        self.config = self._load_config()
        self.stats: Dict[str, Dict[str, Any]] = defaultdict(lambda: defaultdict(list))

    def _load_config(self) -> Dict[str, Any]:
        """加载灰度配置"""
        if not self.config_path.exists():
            # 返回默认配置
            return {
                'grayscale_config': {
                    'enabled': False,
                    'templates': {}
                }
            }

        with open(self.config_path, encoding='utf-8') as f:
            return yaml.safe_load(f)

    def is_enabled(self) -> bool:
        """检查灰度发布是否启用"""
        return self.config.get('grayscale_config', {}).get('enabled', False)

    def select_template_version(
        self,
        template_name: str,
        user_id: Optional[str] = None,
        region: Optional[str] = None
    ) -> str:
        """
        根据灰度配置选择模板版本

        Args:
            template_name: 模板名称
            user_id: 用户ID（可选）
            region: 地域（可选）

        Returns:
            选择的模板版本（"v1" 或 "v2"）
        """
        if not self.is_enabled():
            return "v1"  # 灰度未启用，返回稳定版本

        template_config = self.config['grayscale_config']['templates'].get(template_name)
        if not template_config:
            return "v1"  # 模板未配置灰度，返回稳定版本

        grayscale_percentage = template_config.get('percentage', 0)
        if grayscale_percentage == 0:
            return "v1"  # 灰度流量为0，返回稳定版本

        # 检查灰度条件
        conditions = template_config.get('conditions', [])
        if conditions and self._match_conditions(conditions, user_id, region):
            return template_config['grayscale_version']

        # 基于流量百分比分配
        # 使用用户ID或随机数进行分配
        if user_id:
            # 基于用户ID哈希进行稳定分配
            hash_value = int(hashlib.md5(user_id.encode()).hexdigest(), 16)
            percentage_value = (hash_value % 100)
        else:
            # 随机分配
            percentage_value = random.randint(0, 99)

        if percentage_value < grayscale_percentage:
            return template_config['grayscale_version']
        else:
            return template_config['stable_version']

    def _match_conditions(
        self,
        conditions: List[Dict[str, Any]],
        user_id: Optional[str],
        region: Optional[str]
    ) -> bool:
        """
        检查是否满足灰度条件

        Args:
            conditions: 灰度条件列表
            user_id: 用户ID
            region: 地域

        Returns:
            是否满足条件
        """
        for condition in conditions:
            condition_type = condition.get('type')
            condition_value = condition.get('value')

            if condition_type == 'user_id_prefix':
                if user_id and user_id.startswith(condition_value):
                    return True

            elif condition_type == 'region':
                if region and region == condition_value:
                    return True

        return False

    def record_task_stats(
        self,
        template_name: str,
        template_version: str,
        success: bool,
        duration: float,
        error: Optional[str] = None
    ) -> None:
        """
        记录任务执行统计数据（Task 19.3）

        Args:
            template_name: 模板名称
            template_version: 模板版本
            success: 是否成功
            duration: 执行时长（秒）
            error: 错误信息（可选）
        """
        timestamp = datetime.utcnow()
        stat_key = f"{template_name}_{template_version}"

        self.stats[stat_key]['success'].append(success)
        self.stats[stat_key]['duration'].append(duration)
        self.stats[stat_key]['timestamp'].append(timestamp)

        if error:
            self.stats[stat_key]['errors'].append(error)

    def get_version_stats(
        self,
        template_name: str,
        version: str,
        window_seconds: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        获取指定版本的统计数据

        Args:
            template_name: 模板名称
            version: 模板版本
            window_seconds: 统计窗口（秒），默认为配置的窗口

        Returns:
            统计数据字典 {
                total_tasks, success_count, failure_count, success_rate,
                avg_duration, error_count, last_updated
            }
        """
        stat_key = f"{template_name}_{version}"

        # 获取统计窗口
        if window_seconds is None:
            window_seconds = self.config['grayscale_config']['stats']['window']

        cutoff_time = datetime.utcnow() - timedelta(seconds=window_seconds)

        # 筛选窗口内的数据
        timestamps = self.stats[stat_key]['timestamp']
        success_data = self.stats[stat_key]['success']
        duration_data = self.stats[stat_key]['duration']
        errors_data = self.stats[stat_key].get('errors', [])

        # 筛选窗口内的数据
        window_success = []
        window_duration = []
        window_errors = []

        for i, ts in enumerate(timestamps):
            if ts >= cutoff_time:
                window_success.append(success_data[i])
                window_duration.append(duration_data[i])

        for i, ts in enumerate(timestamps):
            if ts >= cutoff_time and i < len(errors_data):
                window_errors.append(errors_data[i])

        # 计算统计指标
        total_tasks = len(window_success)
        success_count = sum(window_success)
        failure_count = total_tasks - success_count
        success_rate = (success_count / total_tasks * 100) if total_tasks > 0 else 0.0
        avg_duration = (sum(window_duration) / len(window_duration)) if window_duration else 0.0
        error_count = len(window_errors)

        return {
            'total_tasks': total_tasks,
            'success_count': success_count,
            'failure_count': failure_count,
            'success_rate': success_rate,
            'avg_duration': avg_duration,
            'error_count': error_count,
            'last_updated': datetime.utcnow().isoformat()
        }

    def compare_version_stats(
        self,
        template_name: str
    ) -> Dict[str, Any]:
        """
        对比两个版本的统计数据（Task 19.3核心）

        Args:
            template_name: 模板名称

        Returns:
            对比数据字典 {
                v1_stats, v2_stats, differences, recommendation
            }
        """
        template_config = self.config['grayscale_config']['templates'].get(template_name)
        if not template_config:
            raise ValueError(f"Template {template_name} not configured for grayscale")

        v1 = template_config['stable_version']
        v2 = template_config['grayscale_version']

        # 获取统计数据
        v1_stats = self.get_version_stats(template_name, v1)
        v2_stats = self.get_version_stats(template_name, v2)

        # 计算差异
        differences = {
            'success_rate_diff': v2_stats['success_rate'] - v1_stats['success_rate'],
            'avg_duration_diff': v2_stats['avg_duration'] - v1_stats['avg_duration'],
            'failure_rate_diff': (
                (v2_stats['failure_count'] / v2_stats['total_tasks'] * 100 if v2_stats['total_tasks'] > 0 else 0) -
                (v1_stats['failure_count'] / v1_stats['total_tasks'] * 100 if v1_stats['total_tasks'] > 0 else 0)
            )
        }

        # 生成推荐
        recommendation = self._generate_recommendation(v1_stats, v2_stats, differences)

        return {
            'template_name': template_name,
            'v1_stats': v1_stats,
            'v2_stats': v2_stats,
            'differences': differences,
            'recommendation': recommendation
        }

    def _generate_recommendation(
        self,
        v1_stats: Dict[str, Any],
        v2_stats: Dict[str, Any],
        differences: Dict[str, Any]
    ) -> str:
        """
        基于统计数据生成灰度发布推荐

        Args:
            v1_stats: v1版本统计
            v2_stats: v2版本统计
            differences: 差异统计

        Returns:
            推荐字符串
        """
        # 样本数阈值
        sample_threshold = self.config['grayscale_config']['strategy']['auto_rollback']['sample_threshold']

        if v2_stats['total_tasks'] < sample_threshold:
            return "insufficient_samples"

        # 失败率阈值
        failure_rate_threshold = self.config['grayscale_config']['strategy']['auto_rollback']['failure_rate_threshold']

        v2_failure_rate = (v2_stats['failure_count'] / v2_stats['total_tasks'] * 100)

        if v2_failure_rate > failure_rate_threshold:
            return "rollback_recommended"

        # 成功率提升阈值
        success_rate_threshold = self.config['grayscale_config']['strategy']['auto_expand']['success_rate_threshold']

        if v2_stats['success_rate'] > success_rate_threshold and differences['success_rate_diff'] > 0:
            return "expand_recommended"

        if differences['success_rate_diff'] > 5.0 and differences['avg_duration_diff'] < 0:
            return "promote_recommended"

        return "continue_monitoring"

    def update_grayscale_percentage(
        self,
        template_name: str,
        new_percentage: int
    ) -> None:
        """
        更新灰度流量百分比

        Args:
            template_name: 模板名称
            new_percentage: 新的百分比（0-100）
        """
        if not (0 <= new_percentage <= 100):
            raise ValueError("Percentage must be between 0 and 100")

        self.config['grayscale_config']['templates'][template_name]['percentage'] = new_percentage

        # 保存配置
        with open(self.config_path, 'w', encoding='utf-8') as f:
            yaml.dump(self.config, f, default_flow_style=False)

    def rollback_to_stable(self, template_name: str) -> None:
        """
        回滚到稳定版本（将灰度流量设置为0）

        Args:
            template_name: 模板名称
        """
        self.update_grayscale_percentage(template_name, 0)

    def promote_to_stable(self, template_name: str) -> None:
        """
        将灰度版本提升为稳定版本（将灰度流量设置为100）

        Args:
            template_name: 模板名称
        """
        template_config = self.config['grayscale_config']['templates'].get(template_name)
        if not template_config:
            raise ValueError(f"Template {template_name} not configured for grayscale")

        # 将灰度版本设置为新的稳定版本
        grayscale_version = template_config['grayscale_version']

        # 更新配置
        self.config['grayscale_config']['templates'][template_name]['stable_version'] = grayscale_version
        self.config['grayscale_config']['templates'][template_name]['grayscale_version'] = f"v{int(grayscale_version[1:]) + 1}"
        self.config['grayscale_config']['templates'][template_name]['percentage'] = 0

        # 保存配置
        with open(self.config_path, 'w', encoding='utf-8') as f:
            yaml.dump(self.config, f, default_flow_style=False)