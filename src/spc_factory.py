"""
SPC 控制图工厂 - 根据数据类型自动选择 CUSUM 或 EWMA 方法
封装 CUSUM 和 EWMA 引擎，输出统一的预警结构
"""
import logging
import os
from typing import List, Optional, Tuple, Dict
from datetime import datetime

import numpy as np
import pandas as pd

from .data_models import (
    InstrumentResult,
    ControlChartConfig,
    DriftAlert,
    AlertLevel,
    SPCMethod,
    SPCAnalysisResult,
    BatchAnalysisResult,
)
from .cusum_engine import (
    CUSUMConfig,
    compute_cusum,
    detect_cusum_shift,
    get_cusum_control_limits,
    analyze_cusum,
)
from .ewma_engine import (
    EWMAConfig,
    compute_ewma,
    detect_ewma_shift,
    get_ewma_control_limits,
    analyze_ewma,
)
from .data_loader import (
    load_lis_csv,
    filter_by_instrument_and_item,
    get_baseline_stats,
    merge_multiple_files,
)
from .config_loader import (
    load_config,
    get_default_config_for_test_item,
    get_instrument_config,
)

logger = logging.getLogger(__name__)


class SPCEngine:
    """SPC 引擎封装类，封装 CUSUM 和 EWMA 引擎"""

    def __init__(self, config: Optional[ControlChartConfig] = None):
        """
        初始化 SPC 引擎

        Args:
            config: 控制图配置，默认使用自动配置
        """
        self.config = config or ControlChartConfig(
            target_mean=0.0,
            target_std=1.0,
            method=SPCMethod.AUTO,
        )
        self.cusum_engine = CUSUMConfig(
            target_mean=self.config.target_mean,
            target_std=self.config.target_std,
            k=self.config.k,
            h=self.config.h,
        )
        self.ewma_engine = EWMAConfig(
            target_mean=self.config.target_mean,
            target_std=self.config.target_std,
            lambda_=self.config.lambda_,
            L=self.config.L,
        )

    def set_baseline(self, mean: float, std: float):
        """设置基线参数"""
        self.config.target_mean = mean
        self.config.target_std = std
        self.cusum_engine.target_mean = mean
        self.cusum_engine.target_std = std
        self.ewma_engine.target_mean = mean
        self.ewma_engine.target_std = std

    def analyze(
        self,
        values: List[float],
        timestamps: Optional[List[datetime]] = None,
        method: SPCMethod = SPCMethod.AUTO,
    ) -> SPCAnalysisResult:
        """
        执行 SPC 分析

        Args:
            values: 观测值序列
            timestamps: 时间戳序列
            method: 分析方法（AUTO/CUSUM/EWMA）

        Returns:
            SPCAnalysisResult 分析结果
        """
        if len(values) < 10:
            logger.warning(f"数据点不足（{len(values)} < 10），无法进行 SPC 分析")
            return SPCAnalysisResult(
                instrument_id="",
                test_item="",
                method=method,
                values=values,
                timestamps=timestamps or [],
            )

        # 自动选择方法
        if method == SPCMethod.AUTO:
            method = self._auto_select_method(values)

        result = SPCAnalysisResult(
            instrument_id="",
            test_item="",
            method=method,
            values=values,
            timestamps=timestamps or [],
        )

        if method == SPCMethod.CUSUM:
            cusum_result = analyze_cusum(values, self.cusum_engine)
            result.cusum_values = cusum_result["cusum_combined"]
            result.config = self.config
            result.baseline_mean = self.config.target_mean
            result.baseline_std = self.config.target_std

            # 转换为 DriftAlert
            for idx in cusum_result["drift_indices"]:
                alert = self._create_alert(
                    idx=idx,
                    values=values,
                    timestamps=timestamps,
                    cusum_value=cusum_result["cusum_combined"][idx] if cusum_result["cusum_combined"] else None,
                    ewma_value=None,
                    method=SPCMethod.CUSUM,
                )
                result.alerts.append(alert)

        elif method == SPCMethod.EWMA:
            ewma_result = analyze_ewma(values, self.ewma_engine)
            result.ewma_values = ewma_result["ewma_values"]
            result.config = self.config
            result.baseline_mean = self.config.target_mean
            result.baseline_std = self.config.target_std

            # 转换为 DriftAlert
            for idx in ewma_result["drift_indices"]:
                alert = self._create_alert(
                    idx=idx,
                    values=values,
                    timestamps=timestamps,
                    cusum_value=None,
                    ewma_value=ewma_result["ewma_values"][idx] if ewma_result["ewma_values"] else None,
                    method=SPCMethod.EWMA,
                )
                result.alerts.append(alert)

        return result

    def _auto_select_method(self, values: List[float]) -> SPCMethod:
        """
        根据数据特征自动选择 CUSUM 或 EWMA

        CUSUM:适合检测较大的突然漂移
        EWMA: 适合检测较小但持续的偏移

        Args:
            values: 观测值序列

        Returns:
            推荐的分析方法
        """
        # 计算数据变化特征
        values_arr = np.array(values)
        n = len(values_arr)

        # 计算前一半和后一半的均值差异
        mid = n // 2
        first_half_mean = np.mean(values_arr[:mid])
        second_half_mean = np.mean(values_arr[mid:])
        mean_shift = abs(second_half_mean - first_half_mean) / self.config.target_std

        # 计算趋势稳定性（用变异系数）
        cv = np.std(values_arr) / abs(np.mean(values_arr)) if np.mean(values_arr) != 0 else 0

        # 如果均值变化明显，选择 CUSUM
        if mean_shift > 1.0:
            logger.info(f"检测到明显均值漂移（{mean_shift:.2f} σ），选择 CUSUM 方法")
            return SPCMethod.CUSUM

        # 如果数据相对稳定，选择 EWMA（对小漂移更敏感）
        logger.info(f"数据相对稳定，选择 EWMA 方法（EWMA 对持续性漂移更敏感）")
        return SPCMethod.EWMA

    def _create_alert(
        self,
        idx: int,
        values: List[float],
        timestamps: Optional[List[datetime]],
        cusum_value: Optional[float],
        ewma_value: Optional[float],
        method: SPCMethod,
    ) -> DriftAlert:
        """创建 DriftAlert 对象"""
        value = values[idx] if idx < len(values) else 0
        drift_magnitude = value - self.config.target_mean

        # 根据漂移量确定预警级别
        drift_sigma = abs(drift_magnitude) / self.config.target_std if self.config.target_std > 0 else 0

        if drift_sigma > 2.0:
            alert_level = AlertLevel.CRITICAL
        elif drift_sigma > 1.0:
            alert_level = AlertLevel.WARNING
        else:
            alert_level = AlertLevel.NORMAL

        # 生成预警信息
        direction = "向上" if drift_magnitude > 0 else "向下"
        message = f"检测到{direction}漂移 {drift_sigma:.2f}σ，位置 {idx}"

        detected_at = timestamps[idx] if timestamps and idx < len(timestamps) else datetime.now()

        return DriftAlert(
            instrument_id="",
            test_item="",
            alert_level=alert_level,
            drift_magnitude=drift_magnitude,
            detected_at_idx=idx,
            detected_at_time=detected_at,
            cusum_value=cusum_value,
            ewma_value=ewma_value,
            message=message,
        )


def build_control_chart(
    df: pd.DataFrame,
    instrument_id: str,
    test_item: str,
    method: SPCMethod = SPCMethod.AUTO,
    config: Optional[ControlChartConfig] = None,
    use_config_file: bool = True,
) -> SPCAnalysisResult:
    """
    根据 DataFrame 构建控制图分析

    Args:
        df: LIS 数据 DataFrame
        instrument_id: 仪器编号
        test_item: 检验项目代码
        method: 分析方法
        config: 控制图配置（可选，不提供则自动计算基线或从配置文件读取）
        use_config_file: 是否优先从配置文件读取参数（默认 True）

    Returns:
        SPCAnalysisResult 分析结果
    """
    # 筛选数据
    filtered_df = filter_by_instrument_and_item(df, instrument_id, test_item)

    if len(filtered_df) == 0:
        raise ValueError(f"未找到数据: 仪器 {instrument_id}, 项目 {test_item}")

    # 提取数据
    values = filtered_df["result_value"].tolist()
    timestamps = filtered_df["timestamp"].tolist()

    # 自动计算基线（如果未提供配置）
    if config is None:
        if use_config_file:
            # 优先从配置文件读取参数
            try:
                config = get_default_config_for_test_item(test_item)
                config.method = method
                logger.info(f"从配置文件加载 {test_item} 的控制限参数: mean={config.target_mean}, std={config.target_std}")
            except Exception as e:
                logger.warning(f"从配置文件加载参数失败，使用自动计算: {e}")
                mean, std = get_baseline_stats(filtered_df)
                config = ControlChartConfig(
                    target_mean=mean,
                    target_std=std,
                    method=method,
                )
        else:
            mean, std = get_baseline_stats(filtered_df)
            config = ControlChartConfig(
                target_mean=mean,
                target_std=std,
                method=method,
            )

    # 创建引擎并分析
    engine = SPCEngine(config)
    result = engine.analyze(values, timestamps, method)

    # 设置仪器和项目信息
    result.instrument_id = instrument_id
    result.test_item = test_item

    # 更新 alerts 中的仪器和项目信息
    for alert in result.alerts:
        alert.instrument_id = instrument_id
        alert.test_item = test_item

    return result


def detect_anomalies(
    df: pd.DataFrame,
    instrument_id: str,
    test_item: str,
    config: Optional[ControlChartConfig] = None,
) -> List[DriftAlert]:
    """
    检测指定仪器和项目的异常漂移

    Args:
        df: LIS 数据 DataFrame
        instrument_id: 仪器编号
        test_item: 检验项目代码
        config: 控制图配置

    Returns:
        DriftAlert 列表
    """
    result = build_control_chart(df, instrument_id, test_item, config=config)
    return result.alerts


def run_full_analysis(
    data_dir: str,
    method: SPCMethod = SPCMethod.AUTO,
    min_data_points: int = 20,
) -> BatchAnalysisResult:
    """
    批量分析 data_dir 下所有 CSV 文件中的所有仪器×项目组合

    Args:
        data_dir: 数据目录路径
        method: 分析方法
        min_data_points: 最小数据点要求

    Returns:
        BatchAnalysisResult 批量分析结果
    """
    if not os.path.isdir(data_dir):
        raise ValueError(f"数据目录不存在: {data_dir}")

    # 查找所有 CSV 文件
    csv_files = [f for f in os.listdir(data_dir) if f.endswith(".csv")]
    if not csv_files:
        raise ValueError(f"数据目录中没有 CSV 文件: {data_dir}")

    logger.info(f"找到 {len(csv_files)} 个 CSV 文件")

    # 加载并合并所有数据
    filepaths = [os.path.join(data_dir, f) for f in csv_files]
    merged_df = merge_multiple_files(filepaths)

    # 获取所有仪器×项目组合
    combinations = merged_df.groupby(["instrument_id", "test_item"]).size().reset_index(name="count")

    batch_result = BatchAnalysisResult()
    batch_result.total_instruments = merged_df["instrument_id"].nunique()
    batch_result.total_test_items = merged_df["test_item"].nunique()

    logger.info(f"共有 {batch_result.total_instruments} 台仪器，{batch_result.total_test_items} 个检验项目")

    for _, row in combinations.iterrows():
        inst_id = str(row["instrument_id"])
        test_item = str(row["test_item"])
        count = row["count"]

        if count < min_data_points:
            logger.debug(f"跳过 {inst_id}×{test_item}：数据点不足（{count} < {min_data_points}）")
            continue

        try:
            result = build_control_chart(merged_df, inst_id, test_item, method=method)

            if result.alerts:
                batch_result.instruments_with_alerts += 1
                for alert in result.alerts:
                    if alert.alert_level == AlertLevel.CRITICAL:
                        batch_result.critical_alerts += 1
                    elif alert.alert_level == AlertLevel.WARNING:
                        batch_result.warning_alerts += 1

            batch_result.analysis_results.append(result)

        except Exception as e:
            logger.error(f"分析失败 {inst_id}×{test_item}: {e}")
            continue

    batch_result.generated_at = datetime.now()
    logger.info(
        f"批量分析完成: {len(batch_result.analysis_results)} 个组合，"
        f"{batch_result.critical_alerts} 个严重预警，{batch_result.warning_alerts} 个警告"
    )

    return batch_result


def prioritize_alerts(alerts: List[DriftAlert]) -> List[DriftAlert]:
    """
    按预警级别和漂移量排序预警列表

    Args:
        alerts: DriftAlert 列表

    Returns:
        排序后的列表
    """
    # 定义级别优先级
    level_priority = {
        AlertLevel.CRITICAL: 0,
        AlertLevel.WARNING: 1,
        AlertLevel.NORMAL: 2,
    }

    return sorted(
        alerts,
        key=lambda a: (
            level_priority.get(a.alert_level, 3),
            -abs(a.drift_magnitude),
            a.detected_at_idx,
        ),
    )