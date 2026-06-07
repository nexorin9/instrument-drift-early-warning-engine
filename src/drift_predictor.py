"""
漂移预测模块 - 基于线性回归/指数平滑预测仪器漂移趋势和下次超限时间
"""
import logging
from typing import List, Optional, Tuple, Dict
from datetime import datetime, timedelta

import numpy as np

from .data_models import (
    PredictionResult,
    ControlChartConfig,
    SPCMethod,
)

logger = logging.getLogger(__name__)


def estimate_drift_velocity(values: List[float], window_size: int = 20) -> float:
    """
    估算均值漂移速度（单位：结果值/数据点）

    通过滑动窗口比较前半段和后半段的均值差异，计算漂移速度。

    Args:
        values: 观测值序列
        window_size: 用于比较的窗口大小（默认20）

    Returns:
        漂移速度（结果值/数据点），正值表示向上漂移，负值表示向下漂移
    """
    if len(values) < window_size * 2:
        # 数据不足，用全部数据做简单线性回归
        if len(values) < 10:
            return 0.0
        indices = np.arange(len(values))
        coeffs = np.polyfit(indices, values, 1)
        return float(coeffs[0])

    # 使用后半段和前半段的均值差异作为漂移量
    mid = len(values) // 2
    first_window = values[:mid][-window_size:]
    second_window = values[mid:][-window_size:]

    first_mean = np.mean(first_window)
    second_mean = np.mean(second_window)

    # 漂移速度 = 均值差异 / 窗口大小
    velocity = (second_mean - first_mean) / window_size
    return float(velocity)


def predict_next_drift_time(
    values: List[float],
    config: ControlChartConfig,
    alert_indices: List[int],
    timestamps: Optional[List[datetime]] = None,
) -> Tuple[Optional[datetime], float]:
    """
    用线性回归估算下次超限时间

    Args:
        values: 观测值序列
        config: 控制图配置（含 target_mean, target_std）
        alert_indices: 已检测到的漂移点索引列表
        timestamps: 时间戳序列（可选）

    Returns:
        (预测超限时间, 置信度)
    """
    if len(values) < 10:
        logger.warning("数据点不足，无法进行趋势预测")
        return None, 0.0

    # 用线性回归拟合数据趋势
    indices = np.arange(len(values))
    coeffs = np.polyfit(indices, values, 1)
    slope = coeffs[0]  # 斜率即漂移速度
    intercept = coeffs[1]

    # 计算拟合优度 R²
    predicted = coeffs[0] * indices + coeffs[1]
    ss_res = np.sum((values - predicted) ** 2)
    ss_tot = np.sum((values - np.mean(values)) ** 2)
    r_squared = 1 - (ss_res / ss_tot) if ss_tot > 0 else 0.0

    # 置信度基于 R² 和数据量
    confidence = min(r_squared * (len(values) / 200.0), 1.0)

    if abs(slope) < 1e-10:
        logger.info("数据趋势平稳，无明显漂移方向")
        return None, float(confidence)

    # 计算距离超限还需要多少个数据点
    target_upper = config.target_mean + config.target_std * 2
    target_lower = config.target_mean - config.target_std * 2

    # 根据漂移方向判断哪个限值先超
    if slope > 0:
        # 向上漂移，检查上控制限
        if slope > 0:
            remaining_points_upper = (target_upper - values[-1]) / slope if slope > 0 else float('inf')
            remaining = max(remaining_points_upper, 0)
        else:
            remaining = float('inf')
    else:
        # 向下漂移，检查下控制限
        remaining_points_lower = (values[-1] - target_lower) / abs(slope) if slope< 0 else float('inf')
        remaining = max(remaining_points_lower, 0)

    if remaining == float('inf') or remaining< 0:
        logger.info("数据未呈现明确超限趋势")
        return None, float(confidence)

    # 估算超限时间
    if timestamps and len(timestamps) >= 2:
        # 计算平均时间间隔
        time_span = (timestamps[-1] - timestamps[0]).total_seconds()
        avg_interval = time_span / (len(timestamps) - 1) if len(timestamps) > 1 else 86400
        predicted_time = timestamps[-1] + timedelta(seconds=avg_interval * remaining)
    else:
        # 无时间戳，按数据点估算（假设每天1个数据点）
        predicted_time = datetime.now() + timedelta(days=remaining)

    logger.info(
        f"预测下次超限:约 {remaining:.1f} 个数据点后, "
        f"置信度 {confidence:.2%}"
    )
    return predicted_time, float(confidence)


def predict_maintenance_window(
    values: List[float],
    config: ControlChartConfig,
    current_idx: Optional[int] = None,
    timestamps: Optional[List[datetime]] = None,
) -> PredictionResult:
    """
    预测下次超限时间，维护窗口

    Args:
        values: 观测值序列
        config: 控制图配置
        current_idx: 当前数据点索引（默认使用最后一个）
        timestamps: 时间戳序列（可选）

    Returns:
        PredictionResult 预测结果
    """
    instrument_id = getattr(config, 'instrument_id', '')
    test_item = getattr(config, 'test_item', '')

    if current_idx is None:
        current_idx = len(values) - 1

    #估算漂移速度
    velocity = estimate_drift_velocity(values)
    target_std = config.target_std

    # 用线性回归获取趋势参数
    indices = np.arange(len(values))
    coeffs = np.polyfit(indices, values, 1)
    slope = coeffs[0]

    # 计算置信度
    predicted = coeffs[0] * indices + coeffs[1]
    ss_res = np.sum((values - predicted) ** 2)
    ss_tot = np.sum((values - np.mean(values)) ** 2)
    r_squared = 1 - (ss_res / ss_tot) if ss_tot > 0 else 0.0
    confidence = min(r_squared * (len(values) / 200.0), 1.0)

    # 计算距离下次超限的天数
    maintenance_window_days = None
    predicted_drift_time = None

    if abs(slope) > 1e-10 and target_std > 0:
        target_upper = config.target_mean + target_std * 2
        target_lower = config.target_mean - target_std * 2

        if slope > 0:
            distance = target_upper - values[-1]
            if distance > 0:
                maintenance_window_days = distance / slope
            else:
                maintenance_window_days = 0
        else:
            distance = values[-1] - target_lower
            if distance > 0:
                maintenance_window_days = distance / abs(slope)
            else:
                maintenance_window_days = 0

        if maintenance_window_days and timestamps and len(timestamps) >= 2:
            # 根据实际时间间隔推算
            time_span = (timestamps[-1] - timestamps[0]).total_seconds()
            avg_interval = time_span / (len(timestamps) - 1)
            predicted_drift_time = timestamps[-1] + timedelta(
                seconds=avg_interval * maintenance_window_days
            )
        elif maintenance_window_days is not None:
            # 假设每天1个数据点
            predicted_drift_time = datetime.now() + timedelta(days=maintenance_window_days)

    result = PredictionResult(
        instrument_id=instrument_id,
        test_item=test_item,
        predicted_drift_time=predicted_drift_time,
        maintenance_window_days=maintenance_window_days,
        drift_velocity=velocity,
        confidence=confidence,
        method=config.method,
    )
    return result


def generate_prediction_report(
    instrument_id: str,
    test_item: str,
    prediction: PredictionResult,
) -> str:
    """
    生成预测报告文本

    Args:
        instrument_id: 仪器编号
        test_item: 检验项目
        prediction: 预测结果

    Returns:
        格式化的预测报告字符串
    """
    lines = []
    lines.append(f"=== 仪器 {instrument_id} / {test_item} 漂移预测报告 ===")
    lines.append(f"漂移速度: {prediction.drift_velocity:.4f} 结果值/数据点")

    if prediction.maintenance_window_days is not None:
        lines.append(
            f"维护窗口: 约 {prediction.maintenance_window_days:.1f} 个数据点后需关注"
        )
    else:
        lines.append("维护窗口: 数据趋势平稳，无需预测")

    if prediction.predicted_drift_time:
        lines.append(
            f"预测超限时间: {prediction.predicted_drift_time.strftime('%Y-%m-%d %H:%M')}"
        )
    else:
        lines.append("预测超限时间: 无法预测")

    lines.append(f"预测置信度: {prediction.confidence:.2%}")
    lines.append(f"预测方法: {prediction.method.value}")

    return "\n".join(lines)


def analyze_drift_trend(
    values: List[float],
    config: ControlChartConfig,
    timestamps: Optional[List[datetime]] = None,
) -> Dict:
    """
    综合分析漂移趋势

    Args:
        values: 观测值序列
        config: 控制图配置
        timestamps: 时间戳序列（可选）

    Returns:
        包含趋势分析结果的字典
    """
    if len(values) < 10:
        return {
            "trend": "insufficient_data",
            "slope": 0.0,
            "velocity": 0.0,
            "confidence": 0.0,
        }

    indices = np.arange(len(values))
    coeffs = np.polyfit(indices, values, 1)
    slope = coeffs[0]

    predicted = coeffs[0] * indices + coeffs[1]
    ss_res = np.sum((values - predicted) ** 2)
    ss_tot = np.sum((values - np.mean(values)) ** 2)
    r_squared = 1 - (ss_res / ss_tot) if ss_tot > 0 else 0.0

    velocity = estimate_drift_velocity(values)

    # 判断趋势方向
    if abs(slope) < 1e-10:
        trend = "stable"
    elif slope > 0:
        trend = "upward"
    else:
        trend = "downward"

    return {
        "trend": trend,
        "slope": float(slope),
        "velocity": float(velocity),
        "confidence": float(min(r_squared, 1.0)),
        "intercept": float(coeffs[1]),
    }