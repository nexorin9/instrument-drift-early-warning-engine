"""
多仪器批量分析模块 - 对 data/ 目录下所有 CSV 进行批量 SPC 分析
支持按预警级别排序、生成汇总报告、导出批量分析结果
"""
import os
import logging
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
from dataclasses import asdict

import pandas as pd

from .data_models import (
    DriftAlert,
    AlertLevel,
    SPCMethod,
    SPCAnalysisResult,
    BatchAnalysisResult,
    ControlChartConfig,
)
from .spc_factory import run_full_analysis, build_control_chart
from .data_loader import merge_multiple_files, get_baseline_stats
from .config_loader import load_config, get_default_config_for_test_item

logger = logging.getLogger(__name__)


def analyze_all_instruments(
    data_dir: str,
    method: SPCMethod = SPCMethod.AUTO,
    min_data_points: int = 20,
    use_config_file: bool = True,
    config_dict: Optional[Dict[str, Any]] = None,
) -> BatchAnalysisResult:
    """
    批量分析 data_dir 下所有 CSV 文件中的所有仪器×项目组合

    Args:
        data_dir: 数据目录路径
        method: 分析方法（AUTO/CUSUM/EWMA）
        min_data_points: 最小数据点要求（默认 20）
        use_config_file: 是否优先从配置文件读取参数（默认 True）
        config_dict: 配置字典（可选，不提供则自动加载）

    Returns:
        BatchAnalysisResult 批量分析结果
    """
    if not os.path.isdir(data_dir):
        raise ValueError(f"数据目录不存在: {data_dir}")

    # 加载配置文件
    if config_dict is None and use_config_file:
        try:
            config_dict = load_config()
        except Exception as e:
            logger.warning(f"加载配置文件失败，使用自动计算: {e}")
            config_dict = None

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

    # 按仪器分组显示进度
    instruments = merged_df["instrument_id"].unique()
    logger.info(f"开始分析 {len(instruments)} 台仪器...")

    for _, row in combinations.iterrows():
        inst_id = str(row["instrument_id"])
        test_item = str(row["test_item"])
        count = row["count"]

        if count < min_data_points:
            logger.debug(f"跳过 {inst_id}×{test_item}：数据点不足（{count} < {min_data_points}）")
            continue

        try:
            # 构建配置
            config = None
            if use_config_file and config_dict is not None:
                try:
                    config = get_default_config_for_test_item(test_item, config_dict)
                    config.method = method
                except Exception as e:
                    logger.warning(f"从配置文件加载 {test_item} 参数失败: {e}")
                    config = None

            # 执行分析
            result = build_control_chart(
                merged_df,
                inst_id,
                test_item,
                method=method,
                config=config,
                use_config_file=use_config_file,
            )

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


def generate_summary_report(
    batch_result: BatchAnalysisResult,
    include_details: bool = True,
) -> str:
    """
    生成批量分析汇总报告（文本格式）

    Args:
        batch_result: 批量分析结果
        include_details: 是否包含详细预警信息

    Returns:
        格式化的汇总报告字符串
    """
    lines = []
    lines.append("=" * 60)
    lines.append("仪器漂移预警批量分析汇总报告")
    lines.append("=" * 60)
    lines.append(f"生成时间: {batch_result.generated_at.strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")
    lines.append("【总体统计】")
    lines.append(f"  分析的仪器数: {batch_result.total_instruments}")
    lines.append(f"  分析的检验项目数: {batch_result.total_test_items}")
    lines.append(f"  有预警的仪器数: {batch_result.instruments_with_alerts}")
    lines.append(f"  严重预警数: {batch_result.critical_alerts}")
    lines.append(f"  警告预警数: {batch_result.warning_alerts}")
    lines.append(f"  正常组合数: {len(batch_result.analysis_results) - batch_result.instruments_with_alerts}")
    lines.append(f"  总计分析组合: {len(batch_result.analysis_results)}")
    lines.append("")

    # 按仪器分组统计
    if batch_result.analysis_results:
        lines.append("【按仪器统计】")
        instrument_stats: Dict[str, Dict[str, Any]] = {}
        for result in batch_result.analysis_results:
            inst_id = result.instrument_id
            if inst_id not in instrument_stats:
                instrument_stats[inst_id] = {
                    "test_items": 0,
                    "critical": 0,
                    "warning": 0,
                    "normal": 0,
                    "combinations": [],
                }
            instrument_stats[inst_id]["test_items"] += 1
            critical = sum(1 for a in result.alerts if a.alert_level == AlertLevel.CRITICAL)
            warning = sum(1 for a in result.alerts if a.alert_level == AlertLevel.WARNING)
            if critical > 0:
                instrument_stats[inst_id]["critical"] += 1
            if warning > 0:
                instrument_stats[inst_id]["warning"] += 1
            if critical == 0 and warning == 0:
                instrument_stats[inst_id]["normal"] += 1
            instrument_stats[inst_id]["combinations"].append(
                {"test_item": result.test_item, "critical": critical, "warning": warning}
            )

        # 按预警数排序
        sorted_instruments = sorted(
            instrument_stats.items(),
            key=lambda x: (x[1]["critical"] * 100 + x[1]["warning"] * 10),
            reverse=True,
        )

        for inst_id, stats in sorted_instruments:
            status = "⚠️" if stats["critical"] > 0 or stats["warning"] > 0 else "✓"
            lines.append(
                f"  {status} {inst_id}: "
                f"项目数={stats['test_items']}, "
                f"严重={stats['critical']}, "
                f"警告={stats['warning']}, "
                f"正常={stats['normal']}"
            )
        lines.append("")

    # 详细预警信息
    if include_details and batch_result.analysis_results:
        # 收集所有预警并排序
        all_alerts: List[DriftAlert] = []
        for result in batch_result.analysis_results:
            all_alerts.extend(result.alerts)

        if all_alerts:
            prioritized = prioritize_alerts(all_alerts)
            lines.append("【预警详情】（按优先级排序）")
            for i, alert in enumerate(prioritized[:20], 1):  # 最多显示20条
                level_str = "🔴严重" if alert.alert_level == AlertLevel.CRITICAL else "🟡警告"
                lines.append(
                    f"  {i}. {level_str} {alert.instrument_id}×{alert.test_item} "
                    f"位置={alert.detected_at_idx} 漂移={alert.drift_magnitude:+.4f}"
                )
                lines.append(f"     消息: {alert.message}")

            if len(prioritized) > 20:
                lines.append(f"  ... 还有 {len(prioritized) - 20} 条预警")

    lines.append("")
    lines.append("=" * 60)
    lines.append("报告结束")
    lines.append("=" * 60)

    return "\n".join(lines)


def generate_summary_dict(batch_result: BatchAnalysisResult) -> Dict[str, Any]:
    """
    生成批量分析汇总（字典格式，便于 JSON 导出）

    Args:
        batch_result: 批量分析结果

    Returns:
        汇总字典
    """
    # 按仪器分组统计
    instrument_stats: Dict[str, Dict[str, Any]] = {}
    for result in batch_result.analysis_results:
        inst_id = result.instrument_id
        if inst_id not in instrument_stats:
            instrument_stats[inst_id] = {
                "instrument_id": inst_id,
                "test_items": 0,
                "critical_count": 0,
                "warning_count": 0,
                "normal_count": 0,
                "combinations": [],
            }
        instrument_stats[inst_id]["test_items"] += 1
        critical = sum(1 for a in result.alerts if a.alert_level == AlertLevel.CRITICAL)
        warning = sum(1 for a in result.alerts if a.alert_level == AlertLevel.WARNING)
        if critical > 0:
            instrument_stats[inst_id]["critical_count"] += 1
        if warning > 0:
            instrument_stats[inst_id]["warning_count"] += 1
        if critical == 0 and warning == 0:
            instrument_stats[inst_id]["normal_count"] += 1
        instrument_stats[inst_id]["combinations"].append(
            {
                "test_item": result.test_item,
                "method": result.method.value,
                "critical": critical,
                "warning": warning,
                "baseline_mean": result.baseline_mean,
                "baseline_std": result.baseline_std,
            }
        )

    return {
        "generated_at": batch_result.generated_at.isoformat(),
        "total_instruments": batch_result.total_instruments,
        "total_test_items": batch_result.total_test_items,
        "instruments_with_alerts": batch_result.instruments_with_alerts,
        "critical_alerts": batch_result.critical_alerts,
        "warning_alerts": batch_result.warning_alerts,
        "total_combinations": len(batch_result.analysis_results),
        "instrument_stats": list(instrument_stats.values()),
    }


def prioritize_alerts(alerts: List[DriftAlert]) -> List[DriftAlert]:
    """
    按预警级别和漂移量排序预警列表

    排序优先级：
    1. 预警级别（严重 > 警告 > 正常）
    2. 漂移量的绝对值（越大越优先）
    3. 检测时间（越近越优先，即索引越大越优先）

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
            -a.detected_at_idx,  # 索引越大表示越近
        ),
    )


def get_instruments_by_alert_level(
    batch_result: BatchAnalysisResult,
    alert_level: AlertLevel,
) -> List[str]:
    """
    获取指定预警级别有问题的仪器列表

    Args:
        batch_result: 批量分析结果
        alert_level: 预警级别

    Returns:
        仪器编号列表
    """
    instruments = set()
    for result in batch_result.analysis_results:
        has_level = any(a.alert_level == alert_level for a in result.alerts)
        if has_level:
            instruments.add(result.instrument_id)
    return sorted(list(instruments))


def get_top_drift_instruments(
    batch_result: BatchAnalysisResult,
    top_n: int = 5,
) -> List[Tuple[str, int, int]]:
    """
    获取漂移最严重的仪器列表（按总预警数排序）

    Args:
        batch_result: 批量分析结果
        top_n: 返回数量

    Returns:
    [(仪器编号, 严重预警数, 警告预警数), ...]
    """
    instrument_alerts: Dict[str, Tuple[int, int]] = {}

    for result in batch_result.analysis_results:
        inst_id = result.instrument_id
        critical = sum(1 for a in result.alerts if a.alert_level == AlertLevel.CRITICAL)
        warning = sum(1 for a in result.alerts if a.alert_level == AlertLevel.WARNING)

        if inst_id in instrument_alerts:
            c, w = instrument_alerts[inst_id]
            instrument_alerts[inst_id] = (c + critical, w + warning)
        else:
            instrument_alerts[inst_id] = (critical, warning)

    # 按严重预警数 > 警告预警数排序
    sorted_instruments = sorted(
        instrument_alerts.items(),
        key=lambda x: (x[1][0] * 100 + x[1][1] * 10),
        reverse=True,
    )

    return [(inst_id, c, w) for inst_id, (c, w) in sorted_instruments[:top_n]]


def filter_alerts_by_instrument(
    alerts: List[DriftAlert],
    instrument_id: str,
) -> List[DriftAlert]:
    """
    按仪器编号筛选预警

    Args:
        alerts: DriftAlert 列表
        instrument_id: 仪器编号

    Returns:
        筛选后的预警列表
    """
    return [a for a in alerts if a.instrument_id == instrument_id]


def filter_alerts_by_level(
    alerts: List[DriftAlert],
    alert_level: AlertLevel,
) -> List[DriftAlert]:
    """
    按预警级别筛选预警

    Args:
        alerts: DriftAlert 列表
        alert_level: 预警级别

    Returns:
        筛选后的预警列表
    """
    return [a for a in alerts if a.alert_level == alert_level]