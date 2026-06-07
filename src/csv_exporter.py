"""
CSV 导出模块 - 将预警结果和统计数据导出为 CSV 格式
便于导入 Excel 做二次分析
"""
import csv
import logging
from datetime import datetime
from typing import List, Optional, Union, Dict, Any
from pathlib import Path

from .data_models import (
    DriftAlert,
    PredictionResult,
    SPCAnalysisResult,
    BatchAnalysisResult,
    AlertLevel,
    SPCMethod,
    InstrumentResult,
)

logger = logging.getLogger(__name__)


def _serialize_datetime(dt: Optional[datetime]) -> Optional[str]:
    """序列化 datetime 为 CSV 友好格式"""
    if dt is None:
        return ""
    if isinstance(dt, datetime):
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    return str(dt)


def export_alerts_csv(
    alerts: List[DriftAlert],
    output_path: Union[str, Path],
    include_metadata: bool = True
) -> str:
    """
    导出预警清单为 CSV 文件

    Args:
        alerts: DriftAlert 列表
        output_path: 输出文件路径
        include_metadata: 是否在文件头写入元数据行

    Returns:
        输出文件路径
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)

        # 写入元数据
        if include_metadata:
            writer.writerow(["# 仪器漂移预警清单"])
            writer.writerow([f"# 导出时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"])
            writer.writerow([f"# 预警总数: {len(alerts)}"])
            writer.writerow([f"# 关键预警: {sum(1 for a in alerts if a.alert_level == AlertLevel.CRITICAL)}"])
            writer.writerow([f"# 警告预警: {sum(1 for a in alerts if a.alert_level == AlertLevel.WARNING)}"])
            writer.writerow([])  # 空行分隔

        # 写入表头
        headers = [
            "仪器编号",
            "检验项目",
            "预警级别",
            "漂移量",
            "数据点索引",
            "检测时间",
            "CUSUM值",
            "EWMA值",
            "预警信息",
        ]
        writer.writerow(headers)

        # 写入数据行
        for alert in alerts:
            writer.writerow([
                alert.instrument_id,
                alert.test_item,
                alert.alert_level.value if isinstance(alert.alert_level, AlertLevel) else alert.alert_level,
                f"{alert.drift_magnitude:.4f}",
                alert.detected_at_idx,
                _serialize_datetime(alert.detected_at_time),
                f"{alert.cusum_value:.4f}" if alert.cusum_value is not None else "",
                f"{alert.ewma_value:.4f}" if alert.ewma_value is not None else "",
                alert.message,
            ])

    logger.info(f"已导出 {len(alerts)} 条预警到 CSV: {output_path}")
    return str(output_path)


def export_predictions_csv(
    predictions: List[PredictionResult],
    output_path: Union[str, Path],
    include_metadata: bool = True
) -> str:
    """
    导出预测结果为 CSV 文件

    Args:
        predictions: PredictionResult 列表
        output_path: 输出文件路径
        include_metadata: 是否在文件头写入元数据行

    Returns:
        输出文件路径
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)

        # 写入元数据
        if include_metadata:
            writer.writerow(["# 仪器漂移预测结果"])
            writer.writerow([f"# 导出时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"])
            writer.writerow([f"# 预测总数: {len(predictions)}"])
            writer.writerow([])

        # 写入表头
        headers = [
            "仪器编号",
            "检验项目",
            "预测超限时间",
            "距超限天数",
            "漂移速度",
            "置信度",
            "预测方法",
        ]
        writer.writerow(headers)

        # 写入数据行
        for pred in predictions:
            writer.writerow([
                pred.instrument_id,
                pred.test_item,
                _serialize_datetime(pred.predicted_drift_time),
                f"{pred.maintenance_window_days:.2f}" if pred.maintenance_window_days is not None else "",
                f"{pred.drift_velocity:.6f}",
                f"{pred.confidence:.2f}",
                pred.method.value if isinstance(pred.method, SPCMethod) else pred.method,
            ])

    logger.info(f"已导出 {len(predictions)} 条预测到 CSV: {output_path}")
    return str(output_path)


def export_statistics_csv(
    stats: Dict[str, Any],
    output_path: Union[str, Path],
    include_metadata: bool = True
) -> str:
    """
    导出统计摘要为 CSV 文件

    Args:
        stats: 统计字典，包含仪器/项目维度的统计数据
        output_path: 输出文件路径
        include_metadata: 是否在文件头写入元数据行

    Returns:
        输出文件路径
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)

        # 写入元数据
        if include_metadata:
            writer.writerow(["# 仪器漂移统计摘要"])
            writer.writerow([f"# 导出时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"])
            writer.writerow([])

        # 写入表头
        headers = [
            "仪器编号",
            "检验项目",
            "数据点数",
            "基线均值",
            "基线标准差",
            "预警数",
            "关键预警数",
            "警告预警数",
            "平均漂移量",
            "最大漂移量",
        ]
        writer.writerow(headers)

        # 写入数据行
        for instrument_id, item_stats in stats.items():
            for test_item, data in item_stats.items():
                writer.writerow([
                    instrument_id,
                    test_item,
                    data.get("count", 0),
                    f"{data.get('mean', 0):.4f}",
                    f"{data.get('std', 0):.4f}",
                    data.get("alert_count", 0),
                    data.get("critical_count", 0),
                    data.get("warning_count", 0),
                    f"{data.get('avg_drift', 0):.4f}",
                    f"{data.get('max_drift', 0):.4f}",
                ])

    logger.info(f"已导出统计摘要到 CSV: {output_path}")
    return str(output_path)


def export_spc_results_csv(
    results: List[SPCAnalysisResult],
    output_path: Union[str, Path],
    include_metadata: bool = True
) -> str:
    """
    导出 SPC 分析结果为 CSV 文件

    Args:
        results: SPCAnalysisResult 列表
        output_path: 输出文件路径
        include_metadata: 是否在文件头写入元数据行

    Returns:
        输出文件路径
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)

        # 写入元数据
        if include_metadata:
            writer.writerow(["# SPC 分析结果汇总"])
            writer.writerow([f"# 导出时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"])
            writer.writerow([f"# 分析仪器数: {len(results)}"])
            writer.writerow([])

        # 写入表头
        headers = [
            "仪器编号",
            "检验项目",
            "分析方法",
            "数据点数",
            "基线均值",
            "基线标准差",
            "预警数",
            "关键预警数",
            "警告预警数",
            "预测数",
            "分析时间",
        ]
        writer.writerow(headers)

        # 写入数据行
        for result in results:
            critical_count = sum(1 for a in result.alerts if a.alert_level == AlertLevel.CRITICAL)
            warning_count = sum(1 for a in result.alerts if a.alert_level == AlertLevel.WARNING)

            writer.writerow([
                result.instrument_id,
                result.test_item,
                result.method.value if isinstance(result.method, SPCMethod) else result.method,
                len(result.values),
                f"{result.baseline_mean:.4f}",
                f"{result.baseline_std:.4f}",
                len(result.alerts),
                critical_count,
                warning_count,
                len(result.predictions),
                _serialize_datetime(result.analyzed_at),
            ])

    logger.info(f"已导出 {len(results)} 条 SPC 结果到 CSV: {output_path}")
    return str(output_path)


def export_batch_summary_csv(
    batch_result: BatchAnalysisResult,
    output_path: Union[str, Path],
    include_metadata: bool = True
) -> str:
    """
    导出批量分析汇总为 CSV 文件

    Args:
        batch_result: BatchAnalysisResult 批量分析结果
        output_path: 输出文件路径
        include_metadata: 是否在文件头写入元数据行

    Returns:
        输出文件路径
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)

        # 写入元数据
        if include_metadata:
            writer.writerow(["# 批量分析汇总报告"])
            writer.writerow([f"# 生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"])
            writer.writerow([])

        # 写入汇总信息
        writer.writerow(["汇总信息"])
        writer.writerow(["总仪器数", batch_result.total_instruments])
        writer.writerow(["总检验项目数", batch_result.total_test_items])
        writer.writerow(["有预警仪器数", batch_result.instruments_with_alerts])
        writer.writerow(["关键预警总数", batch_result.critical_alerts])
        writer.writerow(["警告预警总数", batch_result.warning_alerts])
        writer.writerow([])

        # 写入详细结果
        writer.writerow(["详细结果"])
        headers = [
            "仪器编号",
            "检验项目",
            "分析方法",
            "数据点数",
            "预警数",
            "关键预警数",
            "警告预警数",
        ]
        writer.writerow(headers)

        for result in batch_result.analysis_results:
            critical_count = sum(1 for a in result.alerts if a.alert_level == AlertLevel.CRITICAL)
            warning_count = sum(1 for a in result.alerts if a.alert_level == AlertLevel.WARNING)

            writer.writerow([
                result.instrument_id,
                result.test_item,
                result.method.value if isinstance(result.method, SPCMethod) else result.method,
                len(result.values),
                len(result.alerts),
                critical_count,
                warning_count,
            ])

    logger.info(f"已导出批量分析汇总到 CSV: {output_path}")
    return str(output_path)


def compute_statistics_from_results(results: List[SPCAnalysisResult]) -> Dict[str, Any]:
    """
    从 SPC 分析结果计算统计摘要

    Args:
        results: SPCAnalysisResult 列表

    Returns:
        统计字典，按仪器和项目组织
    """
    stats = {}

    for result in results:
        key = result.instrument_id
        if key not in stats:
            stats[key] = {}

        # 计算该仪器该项目的统计
        alert_count = len(result.alerts)
        critical_count = sum(1 for a in result.alerts if a.alert_level == AlertLevel.CRITICAL)
        warning_count = sum(1 for a in result.alerts if a.alert_level == AlertLevel.WARNING)

        drift_magnitudes = [abs(a.drift_magnitude) for a in result.alerts]
        avg_drift = sum(drift_magnitudes) / len(drift_magnitudes) if drift_magnitudes else 0
        max_drift = max(drift_magnitudes) if drift_magnitudes else 0

        stats[key][result.test_item] = {
            "count": len(result.values),
            "mean": result.baseline_mean,
            "std": result.baseline_std,
            "alert_count": alert_count,
            "critical_count": critical_count,
            "warning_count": warning_count,
            "avg_drift": avg_drift,
            "max_drift": max_drift,
        }

    return stats


def export_combined_report_csv(
    alerts: List[DriftAlert],
    predictions: List[PredictionResult],
    results: Optional[List[SPCAnalysisResult]] = None,
    output_dir: Union[str, Path] = Path("data"),
    include_metadata: bool = True
) -> Dict[str, str]:
    """
    导出组合报告（预警 + 预测 + 统计）为多个 CSV 文件

    Args:
        alerts: DriftAlert 列表
        predictions: PredictionResult 列表
        results: SPCAnalysisResult 列表（可选，用于计算统计）
        output_dir: 输出目录
        include_metadata: 是否在文件头写入元数据行

    Returns:
        字典，包含各输出文件路径
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    output_files = {}

    # 导出预警
    alerts_path = output_dir / "alerts_export.csv"
    output_files["alerts"] = export_alerts_csv(alerts, alerts_path, include_metadata)

    # 导出预测
    if predictions:
        predictions_path = output_dir / "predictions_export.csv"
        output_files["predictions"] = export_predictions_csv(predictions, predictions_path, include_metadata)

    # 导出统计
    if results:
        stats = compute_statistics_from_results(results)
        stats_path = output_dir / "statistics_export.csv"
        output_files["statistics"] = export_statistics_csv(stats, stats_path, include_metadata)

        # 导出 SPC 结果
        spc_path = output_dir / "spc_results_export.csv"
        output_files["spc_results"] = export_spc_results_csv(results, spc_path, include_metadata)

    logger.info(f"组合报告已导出到 {output_dir}")
    return output_files