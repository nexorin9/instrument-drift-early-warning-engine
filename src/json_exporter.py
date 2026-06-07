"""
JSON 导出模块 - 将预警结果和预测数据导出为 JSON 格式
便于第三方系统集成和二次分析
"""
import json
import logging
from datetime import datetime
from typing import List, Optional, Union
from pathlib import Path

from .data_models import (
    DriftAlert,
    PredictionResult,
    SPCAnalysisResult,
    BatchAnalysisResult,
    AlertLevel,
    SPCMethod,
    ControlChartConfig,
    InstrumentResult,
)

logger = logging.getLogger(__name__)


def _serialize_datetime(dt: Optional[datetime]) -> Optional[str]:
    """序列化 datetime 为 ISO 格式字符串"""
    if dt is None:
        return None
    if isinstance(dt, datetime):
        return dt.isoformat()
    return str(dt)


def _alert_to_dict(alert: DriftAlert) -> dict:
    """将 DriftAlert 转换为字典"""
    return {
        "instrument_id": alert.instrument_id,
        "test_item": alert.test_item,
        "alert_level": alert.alert_level.value if isinstance(alert.alert_level, AlertLevel) else alert.alert_level,
        "drift_magnitude": alert.drift_magnitude,
        "detected_at_idx": alert.detected_at_idx,
        "detected_at_time": _serialize_datetime(alert.detected_at_time),
        "cusum_value": alert.cusum_value,
        "ewma_value": alert.ewma_value,
        "message": alert.message,
    }


def _prediction_to_dict(prediction: PredictionResult) -> dict:
    """将 PredictionResult 转换为字典"""
    return {
        "instrument_id": prediction.instrument_id,
        "test_item": prediction.test_item,
        "predicted_drift_time": _serialize_datetime(prediction.predicted_drift_time),
        "maintenance_window_days": prediction.maintenance_window_days,
        "drift_velocity": prediction.drift_velocity,
        "confidence": prediction.confidence,
        "method": prediction.method.value if isinstance(prediction.method, SPCMethod) else prediction.method,
    }


def _control_chart_config_to_dict(config: ControlChartConfig) -> dict:
    """将 ControlChartConfig 转换为字典"""
    return {
        "target_mean": config.target_mean,
        "target_std": config.target_std,
        "k": config.k,
        "h": config.h,
        "lambda": config.lambda_,
        "L": config.L,
        "method": config.method.value if isinstance(config.method, SPCMethod) else config.method,
    }


def _spc_analysis_result_to_dict(result: SPCAnalysisResult) -> dict:
    """将 SPCAnalysisResult 转换为字典"""
    return {
        "instrument_id": result.instrument_id,
        "test_item": result.test_item,
        "method": result.method.value if isinstance(result.method, SPCMethod) else result.method,
        "baseline_mean": result.baseline_mean,
        "baseline_std": result.baseline_std,
        "values_count": len(result.values),
        "cusum_values": result.cusum_values,
        "ewma_values": result.ewma_values,
        "config": _control_chart_config_to_dict(result.config) if result.config else None,
        "alerts": [_alert_to_dict(a) for a in result.alerts],
        "predictions": [_prediction_to_dict(p) for p in result.predictions],
        "analyzed_at": _serialize_datetime(result.analyzed_at),
    }


def _batch_result_to_dict(result: BatchAnalysisResult) -> dict:
    """将 BatchAnalysisResult 转换为字典"""
    return {
        "total_instruments": result.total_instruments,
        "total_test_items": result.total_test_items,
        "instruments_with_alerts": result.instruments_with_alerts,
        "critical_alerts": result.critical_alerts,
        "warning_alerts": result.warning_alerts,
        "analysis_results": [_spc_analysis_result_to_dict(r) for r in result.analysis_results],
        "generated_at": _serialize_datetime(result.generated_at),
    }


def export_alerts_json(
    alerts: List[DriftAlert],
    output_path: Union[str, Path],
    include_metadata: bool = True
) -> str:
    """
    导出预警结果为 JSON 文件

    Args:
        alerts: DriftAlert 列表
        output_path: 输出文件路径
        include_metadata: 是否包含元数据（生成时间、版本等）

    Returns:
        输出文件路径
    """
    output_data = {
        "type": "drift_alerts",
        "count": len(alerts),
    }

    if include_metadata:
        output_data["metadata"] = {
            "generated_at": datetime.now().isoformat(),
            "export_version": "1.0.0",
        }

    output_data["alerts"] = [_alert_to_dict(a) for a in alerts]

    # 确保目录存在
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)

    logger.info(f"已导出 {len(alerts)} 条预警到 {output_path}")
    return str(output_path)


def export_predictions_json(
    predictions: List[PredictionResult],
    output_path: Union[str, Path],
    include_metadata: bool = True
) -> str:
    """
    导出预测结果为 JSON 文件

    Args:
        predictions: PredictionResult 列表
        output_path: 输出文件路径
        include_metadata: 是否包含元数据

    Returns:
        输出文件路径
    """
    output_data = {
        "type": "drift_predictions",
        "count": len(predictions),
    }

    if include_metadata:
        output_data["metadata"] = {
            "generated_at": datetime.now().isoformat(),
            "export_version": "1.0.0",
        }

    output_data["predictions"] = [_prediction_to_dict(p) for p in predictions]

    # 确保目录存在
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)

    logger.info(f"已导出 {len(predictions)} 条预测到 {output_path}")
    return str(output_path)


def export_full_report_json(
    alerts: List[DriftAlert],
    predictions: List[PredictionResult],
    output_path: Union[str, Path],
    spc_results: Optional[List[SPCAnalysisResult]] = None,
    batch_result: Optional[BatchAnalysisResult] = None,
    include_metadata: bool = True
) -> str:
    """
    导出完整报告为 JSON 文件

    Args:
        alerts: DriftAlert 列表
        predictions: PredictionResult 列表
        output_path: 输出文件路径
        spc_results: SPC 分析结果列表（可选）
        batch_result: 批量分析结果（可选）
        include_metadata: 是否包含元数据

    Returns:
        输出文件路径
    """
    output_data = {
        "type": "full_report",
        "version": "1.0.0",
    }

    if include_metadata:
        output_data["metadata"] = {
            "generated_at": datetime.now().isoformat(),
            "export_version": "1.0.0",
            "generator": "instrument-drift-early-warning-engine",
        }

    # 预警汇总
    output_data["summary"] = {
        "total_alerts": len(alerts),
        "critical_count": sum(1 for a in alerts if a.alert_level == AlertLevel.CRITICAL),
        "warning_count": sum(1 for a in alerts if a.alert_level == AlertLevel.WARNING),
        "normal_count": sum(1 for a in alerts if a.alert_level == AlertLevel.NORMAL),
        "total_predictions": len(predictions),
    }

    # 按仪器分组
    alert_by_instrument = {}
    for alert in alerts:
        key = f"{alert.instrument_id}/{alert.test_item}"
        if key not in alert_by_instrument:
            alert_by_instrument[key] = []
        alert_by_instrument[key].append(_alert_to_dict(alert))

    output_data["alerts_by_instrument"] = alert_by_instrument
    output_data["all_alerts"] = [_alert_to_dict(a) for a in alerts]

    # 预测结果
    output_data["predictions"] = [_prediction_to_dict(p) for p in predictions]

    # SPC 详细结果
    if spc_results:
        output_data["spc_results"] = [_spc_analysis_result_to_dict(r) for r in spc_results]

    # 批量分析结果
    if batch_result:
        output_data["batch_summary"] = _batch_result_to_dict(batch_result)

    # 确保目录存在
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)

    logger.info(f"已导出完整报告到 {output_path}")
    return str(output_path)


def export_analysis_result_json(
    result: SPCAnalysisResult,
    output_path: Union[str, Path],
    include_metadata: bool = True
) -> str:
    """
    导出单个 SPC 分析结果为 JSON 文件

    Args:
        result: SPCAnalysisResult 分析结果
        output_path: 输出文件路径
        include_metadata: 是否包含元数据

    Returns:
        输出文件路径
    """
    output_data = _spc_analysis_result_to_dict(result)

    if include_metadata:
        output_data["metadata"] = {
            "generated_at": datetime.now().isoformat(),
            "export_version": "1.0.0",
        }

    # 确保目录存在
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)

    logger.info(f"已导出分析结果到 {output_path}")
    return str(output_path)


def export_batch_result_json(
    result: BatchAnalysisResult,
    output_path: Union[str, Path],
    include_metadata: bool = True
) -> str:
    """
    导出批量分析结果为 JSON 文件

    Args:
        result: BatchAnalysisResult 批量分析结果
        output_path: 输出文件路径
        include_metadata: 是否包含元数据

    Returns:
        输出文件路径
    """
    output_data = _batch_result_to_dict(result)

    if include_metadata:
        output_data["metadata"] = {
            "generated_at": datetime.now().isoformat(),
            "export_version": "1.0.0",
        }

    # 确保目录存在
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)

    logger.info(f"已导出批量分析结果到 {output_path}")
    return str(output_path)


def load_alerts_from_json(json_path: Union[str, Path]) -> List[DriftAlert]:
    """
    从 JSON 文件加载预警列表（用于结果回读）

    Args:
        json_path: JSON 文件路径

    Returns:
        DriftAlert 列表
    """
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    alerts = []
    for alert_dict in data.get("alerts", []):
        alert = DriftAlert(
            instrument_id=alert_dict["instrument_id"],
            test_item=alert_dict["test_item"],
            alert_level=AlertLevel(alert_dict["alert_level"]),
            drift_magnitude=alert_dict["drift_magnitude"],
            detected_at_idx=alert_dict["detected_at_idx"],
            detected_at_time=datetime.fromisoformat(alert_dict["detected_at_time"]) if alert_dict.get("detected_at_time") else datetime.now(),
            cusum_value=alert_dict.get("cusum_value"),
            ewma_value=alert_dict.get("ewma_value"),
            message=alert_dict.get("message", ""),
        )
        alerts.append(alert)

    return alerts