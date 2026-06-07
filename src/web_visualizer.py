"""
Web 可视化模块 - 生成交互式 HTML 报告
"""
import os
import json
from datetime import datetime
from typing import List, Optional
from pathlib import Path

from .data_models import (
    SPCAnalysisResult,
    DriftAlert,
    PredictionResult,
    SPCMethod,
    AlertLevel,
)


def ensure_html_dir(base_dir: str) -> str:
    """确保 html/ 目录存在，返回路径"""
    html_dir = os.path.join(base_dir, "html")
    if not os.path.exists(html_dir):
        os.makedirs(html_dir)
    return html_dir


def serialize_datetime(dt: datetime) -> str:
    """序列化 datetime 为字符串"""
    if isinstance(dt, datetime):
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    return str(dt)


def generate_html_dashboard(
    result: SPCAnalysisResult,
    config,
    output_path: Optional[str] = None,
    template_path: Optional[str] = None,
) -> str:
    """
    生成交互式 HTML 仪表板

    Args:
        result: SPC 分析结果
        config: 控制图配置
        output_path: 输出 HTML 文件路径（可选）
        template_path: HTML 模板路径（可选）

    Returns:
       生成的 HTML 文件路径
    """
    # 确定路径
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    if template_path is None:
        template_path = os.path.join(base_dir, "templates", "chart_template.html")

    if output_path is None:
        html_dir = ensure_html_dir(base_dir)
        safe_inst = result.instrument_id.replace("/", "_").replace("\\", "_")
        safe_test = result.test_item.replace("/", "_").replace("\\", "_")
        output_path = os.path.join(html_dir, f"{safe_inst}_{safe_test}_dashboard.html")

    # 读取模板
    with open(template_path, "r", encoding="utf-8") as f:
        html_template = f.read()

    # 构建嵌入数据
    timestamps = [serialize_datetime(t) for t in result.timestamps]

    # 准备控制限
    if result.method == SPCMethod.CUSUM:
        upper_limit = config.k + config.h * config.target_std
        lower_limit = -config.h * config.target_std
        control_values = result.cusum_values if result.cusum_values else []
    else:
        # EWMA 动态控制限，取固定值近似
        upper_limit = config.target_mean + config.L * config.target_std
        lower_limit = config.target_mean - config.L * config.target_std
        control_values = result.ewma_values if result.ewma_values else []

    # 序列化 alerts
    alerts_data = []
    for alert in result.alerts:
        alerts_data.append({
            "alert_level": alert.alert_level.value if isinstance(alert.alert_level, AlertLevel) else alert.alert_level,
            "drift_magnitude": alert.drift_magnitude,
            "detected_at_idx": alert.detected_at_idx,
            "detected_at_time": serialize_datetime(alert.detected_at_time) if isinstance(alert.detected_at_time, datetime) else str(alert.detected_at_time),
            "message": alert.message,
        })

    # 序列化 predictions
    predictions_data = []
    for pred in result.predictions:
        predictions_data.append({
            "predicted_drift_time": serialize_datetime(pred.predicted_drift_time) if pred.predicted_drift_time else None,
            "maintenance_window_days": pred.maintenance_window_days,
            "drift_velocity": pred.drift_velocity,
            "confidence": pred.confidence,
        })

    # 构建 JSON 数据
    embedded_data = {
        "instrument_id": result.instrument_id,
        "test_item": result.test_item,
        "method": result.method.value if isinstance(result.method, SPCMethod) else result.method,
        "values": result.values,
        "timestamps": timestamps,
        "cusum_values": result.cusum_values if result.cusum_values else [],
        "ewma_values": result.ewma_values if result.ewma_values else [],
        "config": {
            "target_mean": config.target_mean,
            "target_std": config.target_std,
            "upper_limit": upper_limit,
            "lower_limit": lower_limit,
        },
        "baseline_mean": result.baseline_mean,
        "baseline_std": result.baseline_std,
        "alerts": alerts_data,
        "predictions": predictions_data,
    }

    # 替换模板变量
    replacements = {
        "[[INSTRUMENT_ID]]": result.instrument_id,
        "[[TEST_ITEM]]": result.test_item,
        "[[GENERATED_AT]]": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "[[METHOD]]": result.method.value.upper() if isinstance(result.method, SPCMethod) else result.method.upper(),
        "[[METHOD_NAME]]": "CUSUM" if result.method == SPCMethod.CUSUM else "EWMA",
        "[[BASELINE_MEAN]]": f"{result.baseline_mean:.4f}",
        "[[BASELINE_STD]]": f"{result.baseline_std:.4f}",
        "[[TOTAL_POINTS]]": str(len(result.values)),
        "[[ALERT_COUNT]]": str(len(result.alerts)),
        "[[ALERT_CLASS]]": "critical" if any(a.alert_level == AlertLevel.CRITICAL for a in result.alerts) else ("warning" if result.alerts else "normal"),
        "[[JSON_DATA]]": json.dumps(embedded_data, ensure_ascii=False),
    }

    html_content = html_template
    for placeholder, value in replacements.items():
        html_content = html_content.replace(placeholder, str(value))

    # 处理 DRIFT_VELOCITY 等预测相关占位符
    if predictions_data:
        pred = predictions_data[0]
        html_content = html_content.replace(
            "[[DRIFT_VELOCITY]]",
            f"{pred['drift_velocity']:.4f}" if pred['drift_velocity'] else "N/A"
        )
        html_content = html_content.replace(
            "[[PREDICTED_TIME]]",
            pred['predicted_drift_time'] or "N/A"
        )
        html_content = html_content.replace(
            "[[MAINTENANCE_WINDOW]]",
            f"{pred['maintenance_window_days']:.1f}" if pred['maintenance_window_days'] else "N/A"
        )
        html_content = html_content.replace(
            "[[CONFIDENCE]]",
            f"{pred['confidence']:.2f}" if pred['confidence'] else "N/A"
        )
    else:
        html_content = html_content.replace("[[DRIFT_VELOCITY]]", "N/A")
        html_content = html_content.replace("[[PREDICTED_TIME]]", "N/A")
        html_content = html_content.replace("[[MAINTENANCE_WINDOW]]", "N/A")
        html_content = html_content.replace("[[CONFIDENCE]]", "N/A")

    # 写入文件
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_content)

    return output_path


def generate_batch_html_dashboards(
    results: List[SPCAnalysisResult],
    configs: dict,
    output_dir: Optional[str] = None,
) -> List[str]:
    """
    批量生成 HTML 仪表板

    Args:
        results: SPC 分析结果列表
        configs: 配置字典 {(instrument_id, test_item): config}
        output_dir: 输出目录（可选）

    Returns:
        生成的 HTML 文件路径列表
    """
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    if output_dir is None:
        output_dir = ensure_html_dir(base_dir)
    elif not os.path.exists(output_dir):
        os.makedirs(output_dir)

    generated_files = []

    for result in results:
        config_key = (result.instrument_id, result.test_item)
        config = configs.get(config_key, result.config)

        if config is None:
            # 使用默认配置
            from .data_models import ControlChartConfig
            config = ControlChartConfig(
                target_mean=result.baseline_mean,
                target_std=result.baseline_std,
            )

        safe_inst = result.instrument_id.replace("/", "_").replace("\\", "_")
        safe_test = result.test_item.replace("/", "_").replace("\\", "_")
        output_path = os.path.join(output_dir, f"{safe_inst}_{safe_test}_dashboard.html")

        try:
            path = generate_html_dashboard(result, config, output_path)
            generated_files.append(path)
        except Exception as e:
            # 记录错误但不中断
            import logging
            logging.getLogger(__name__).error(f"生成 HTML 失败 {result.instrument_id}×{result.test_item}: {e}")

    return generated_files