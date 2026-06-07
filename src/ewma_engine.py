"""
EWMA 控制图引擎 - 指数加权移动平均控制图算法实现
对持续性漂移敏感，适用于检测较小但持续的偏移
"""
from dataclasses import dataclass
from typing import List, Tuple, Optional
import numpy as np


@dataclass
class EWMAConfig:
    """EWMA 控制图配置参数"""
    target_mean: float  # 目标均值（基线）
    target_std: float   # 目标标准差
    lambda_: float = 0.2  # 平滑系数（通常0.1~0.3，值越大对近期数据越敏感）
    L: float = 3.0 # 控制限倍数（通常 2.5~3）


def compute_ewma(values: List[float], config: EWMAConfig) -> List[float]:
    """
    计算 EWMA 统计量序列

    EWMA 递归公式：
    z_i = λ * x_i + (1-λ) * z_{i-1}
    其中 z_0 = target_mean

    Args:
        values: 观测值序列
        config: EWMA 配置参数

    Returns:
        EWMA 统计量序列
    """
    if len(values) == 0:
        return []

    # 如果未指定 lambda，默认使用 0.2
    if config.lambda_ <= 0 or config.lambda_ >= 1:
        lambda_val = 0.2
    else:
        lambda_val = config.lambda_

    n = len(values)
    ewma_values = [0.0] * n

    for i in range(n):
        if i == 0:
            # 第一个数据点：EWMA = λ * x_0 + (1-λ) * target_mean
            ewma_values[i] = lambda_val * values[i] + (1 - lambda_val) * config.target_mean
        else:
            # 递归计算 EWMA
            ewma_values[i] = lambda_val * values[i] + (1 - lambda_val) * ewma_values[i - 1]

    return ewma_values


def get_ewma_control_limits(config: EWMAConfig, n: int) -> Tuple[List[float], List[float]]:
    """
    计算 EWMA 动态控制限

    控制限公式：
    UCL_i = target_mean + L * σ * sqrt(λ/(2-λ)) * sqrt(1-(1-λ)^(2i))
    LCL_i = target_mean - L * σ * sqrt(λ/(2-λ)) * sqrt(1-(1-λ)^(2i))

    随着 i 增加，控制限逐渐收紧并趋于稳定

    Args:
        config: EWMA 配置参数
        n: 数据点数量

    Returns:
        (ucl_list, lcl_list) 元组：上下控制限序列
    """
    if config.lambda_ <= 0 or config.lambda_ >= 1:
        lambda_val = 0.2
    else:
        lambda_val = config.lambda_

    # 稳定状态控制限系数
    steady_state_factor = config.L * config.target_std * np.sqrt(lambda_val / (2 - lambda_val))

    ucl_list = []
    lcl_list = []

    for i in range(1, n + 1):
        # 渐变系数：随着 i 增加逐渐趋近 1
        convergence_factor = np.sqrt(1 - (1 - lambda_val) ** (2 * i))
        ucl = config.target_mean + steady_state_factor * convergence_factor
        lcl = config.target_mean - steady_state_factor * convergence_factor
        ucl_list.append(ucl)
        lcl_list.append(lcl)

    return ucl_list, lcl_list


def detect_ewma_shift(
    ewma_values: List[float],
    config: EWMAConfig,
    values: Optional[List[float]] = None
) -> List[int]:
    """
    检测超出 EWMA 控制限的点索引

    Args:
        ewma_values: EWMA 统计量序列
        config: EWMA 配置参数
        values: 原始观测值序列（可选）

    Returns:
        检测到的漂移点索引列表
    """
    if len(ewma_values) == 0:
        return []

    n = len(ewma_values)
    ucl_list, lcl_list = get_ewma_control_limits(config, n)

    drift_indices = []
    for i in range(n):
        if ucl_list[i] is not None and lcl_list[i] is not None:
            if ewma_values[i] > ucl_list[i] or ewma_values[i] < lcl_list[i]:
                drift_indices.append(i)

    return drift_indices


def compute_ewma_steady_state_limit(config: EWMAConfig) -> Tuple[float, float]:
    """
    计算 EWMA 稳定状态控制限（不考虑渐变系数）

    Args:
        config: EWMA 配置参数

    Returns:
        (ucl, lcl) 元组：稳定状态下下的上下控制限
    """
    if config.lambda_ <= 0 or config.lambda_ >= 1:
        lambda_val = 0.2
    else:
        lambda_val = config.lambda_

    steady_state_factor = config.L * config.target_std * np.sqrt(lambda_val / (2 - lambda_val))
    ucl = config.target_mean + steady_state_factor
    lcl = config.target_mean - steady_state_factor

    return ucl, lcl


def analyze_ewma(
    values: List[float],
    config: EWMAConfig
) -> dict:
    """
    完整 EWMA 分析接口

    Args:
        values: 观测值序列
        config: EWMA 配置参数

    Returns:
        包含以下键的字典:
        - ewma_values: EWMA 统计量序列
        - drift_indices: 漂移点索引列表
        - ucl_list: 上控制限序列
        - lcl_list: 下控制限序列
        - control_limits: (稳定态上控限, 稳定态下控限) 元组
        - summary: 分析摘要
    """
    ewma_values = compute_ewma(values, config)
    drift_indices = detect_ewma_shift(ewma_values, config, values)
    ucl_list, lcl_list = get_ewma_control_limits(config, len(values))
    steady_ucl, steady_lcl = compute_ewma_steady_state_limit(config)

    # 计算统计摘要
    if len(values) > 0:
        current_ewma = ewma_values[-1] if ewma_values else 0
        max_ewma = max(ewma_values) if ewma_values else 0
        min_ewma = min(ewma_values) if ewma_values else 0
        mean_value = np.mean(values)
        std_value = np.std(values)
    else:
        current_ewma = max_ewma = min_ewma = mean_value = std_value = 0

    # 判断状态
    if current_ewma > steady_ucl:
        status = "向上漂移检测"
    elif current_ewma < steady_lcl:
        status = "向下漂移检测"
    elif len(drift_indices) > 0:
        status = "历史漂移记录"
    else:
        status = "正常"

    summary = {
        "status": status,
        "current_ewma": current_ewma,
        "max_ewma": max_ewma,
        "min_ewma": min_ewma,
        "mean_value": mean_value,
        "std_value": std_value,
        "steady_upper_control_limit": steady_ucl,
        "steady_lower_control_limit": steady_lcl,
        "drift_points_count": len(drift_indices),
        "lambda": config.lambda_,
        "L": config.L
    }

    return {
        "ewma_values": ewma_values,
        "drift_indices": drift_indices,
        "ucl_list": ucl_list,
        "lcl_list": lcl_list,
        "control_limits": (steady_ucl, steady_lcl),
        "summary": summary
    }