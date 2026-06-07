"""
CUSUM 控制图引擎 - 累积和控制图算法实现
用于检测仪器均值持续偏移
"""
from dataclasses import dataclass
from typing import List, Tuple, Optional
import numpy as np


@dataclass
class CUSUMConfig:
    """CUSUM 控制图配置参数"""
    target_mean: float  # 目标均值（基线）
    target_std: float   # 目标标准差
    k: float = 0.5 # 允许偏移量（通常为 0.5 倍标准差）
    h: float = 5.0     # 控制限（通常为 5 倍标准差）


def compute_cusum(values: List[float], config: CUSUMConfig) -> Tuple[List[float], List[float]]:
    """
    计算 CUSUM 统计量序列

    Args:
        values: 观测值序列
        config: CUSUM 配置参数

    Returns:
        (cusum_pos, cusum_neg) 元组:
        - cusum_pos: 正向累积和（检测向上漂移）
        - cusum_neg: 负向累积和（检测向下漂移）
    """
    if len(values) == 0:
        return [], []

    # 如果未指定 k，默认使用 0.5 倍标准差
    if config.k <= 0:
        k = 0.5 * config.target_std
    else:
        k = config.k

    n = len(values)
    cusum_pos = [0.0] * n  # 正向累积和（检测向上漂移）
    cusum_neg = [0.0] * n  # 负向累积和（检测向下漂移）

    for i in range(n):
        # 计算相对于目标均值的偏差
        deviation = values[i] - config.target_mean

        if i == 0:
            # 第一个数据点
            cusum_pos[i] = max(0, deviation - k)
            cusum_neg[i] = min(0, deviation + k)
        else:
            # 递归计算累积和
            cusum_pos[i] = max(0, cusum_pos[i-1] + deviation - k)
            cusum_neg[i] = min(0, cusum_neg[i-1] + deviation + k)

    return cusum_pos, cusum_neg


def get_cusum_control_limits(config: CUSUMConfig) -> Tuple[float, float]:
    """
    计算 CUSUM 标准控制限

    Args:
        config: CUSUM 配置参数

    Returns:
        (upper_limit, lower_limit) 元组:
        - upper_limit: 上控制限
        - lower_limit: 下控制限
    """
    # CUSUM 控制限 = h * target_std（经典 V-mask 方法）
    upper_limit = config.h * config.target_std
    lower_limit = -config.h * config.target_std
    return upper_limit, lower_limit


def detect_cusum_shift(
    cusum_pos: List[float],
    cusum_neg: List[float],
    config: CUSUMConfig,
    values: Optional[List[float]] = None
) -> List[int]:
    """
    检测超出控制限的 CUSUM 漂移点索引

    Args:
        cusum_pos: 正向累积和序列
        cusum_neg: 负向累积和序列
        config: CUSUM 配置参数
        values: 原始观测值序列（可选，用于计算综合 CUSUM）

    Returns:
        检测到的漂移点索引列表
    """
    if len(cusum_pos) == 0:
        return []

    h = config.h * config.target_std
    drift_indices = []

    for i in range(len(cusum_pos)):
        # 检查是否超出控制限
        if cusum_pos[i] > h or cusum_neg[i] < -h:
            drift_indices.append(i)
        elif values is not None and len(values) > i:
            # 综合检测：正向或负向累积和超出限制
            combined = cusum_pos[i] - cusum_neg[i]
            if abs(combined) > h:
                drift_indices.append(i)

    return drift_indices


def compute_cusum_mask_values(
    values: List[float],
    config: CUSUMConfig
) -> List[float]:
    """
    计算 CUSUM 综合统计量（单值形式，便于可视化）

    Args:
        values: 观测值序列
        config: CUSUM 配置参数

    Returns:
        CUSUM 综合统计量序列（正值表示向上漂移，负值表示向下漂移）
    """
    cusum_pos, cusum_neg = compute_cusum(values, config)
    # 综合 CUSUM = 正向累积和 - 负向累积和
    return [p - n for p, n in zip(cusum_pos, cusum_neg)]


def get_cusum_decision_boundary(
    config: CUSUMConfig,
    window_size: int = 30
) -> Tuple[float, List[float]]:
    """
    获取 CUSUM 决策边界（V-mask 方法）

    Args:
        config: CUSUM 配置参数
        window_size: 回溯窗口大小

    Returns:
        (decision_boundary, reference_line) 元组
    """
    # V-mask 参数计算
    #决策边界斜率 = k
    # 决策边界与原点的距离 = h * target_std

    h = config.h * config.target_std
    k = config.k if config.k > 0 else 0.5 * config.target_std

    # 生成参考线（用于可视化 V-mask）
    reference_line = [h - k * i for i in range(window_size)]

    return h, reference_line


def analyze_cusum(
    values: List[float],
    config: CUSUMConfig
) -> dict:
    """
   完整 CUSUM 分析接口

    Args:
        values: 观测值序列
        config: CUSUM 配置参数

    Returns:
        包含以下键的字典:
        - cusum_pos: 正向累积和序列
        - cusum_neg: 负向累积和序列
        - cusum_combined: 综合累积和序列
        - drift_indices: 漂移点索引列表
        - control_limits: (上控限, 下控限) 元组
        - summary: 分析摘要
    """
    cusum_pos, cusum_neg = compute_cusum(values, config)
    cusum_combined = compute_cusum_mask_values(values, config)
    drift_indices = detect_cusum_shift(cusum_pos, cusum_neg, config, values)
    upper_limit, lower_limit = get_cusum_control_limits(config)

    # 计算统计摘要
    if len(values) > 0:
        current_cusum = cusum_combined[-1] if cusum_combined else 0
        max_cusum = max(cusum_combined) if cusum_combined else 0
        min_cusum = min(cusum_combined) if cusum_combined else 0
    else:
        current_cusum = max_cusum = min_cusum = 0

    # 判断状态
    if current_cusum > upper_limit:
        status = "向上漂移检测"
    elif current_cusum < lower_limit:
        status = "向下漂移检测"
    elif len(drift_indices) > 0:
        status = "历史漂移记录"
    else:
        status = "正常"

    summary = {
        "status": status,
        "current_cusum": current_cusum,
        "max_cusum": max_cusum,
        "min_cusum": min_cusum,
        "upper_control_limit": upper_limit,
        "lower_control_limit": lower_limit,
        "drift_points_count": len(drift_indices),
        "k": config.k,
        "h": config.h
    }

    return {
        "cusum_pos": cusum_pos,
        "cusum_neg": cusum_neg,
        "cusum_combined": cusum_combined,
        "drift_indices": drift_indices,
        "control_limits": (upper_limit, lower_limit),
        "summary": summary
    }