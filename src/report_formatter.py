"""
CLI 彩色报告生成器 - 使用 rich 库输出美观的预警表格和趋势描述
"""
import logging
from typing import List, Optional, Dict
from datetime import datetime

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich.box import Box

from .data_models import (
    DriftAlert,
    AlertLevel,
    PredictionResult,
    SPCMethod,
)

logger = logging.getLogger(__name__)

# 使用简化的表格样式
SIMPLE_BOX = Box(
    horizontal="─",
    vertical="│",
    top_left="┌",
    top_right="┌",
    bottom_left="└",
    bottom_right="└",
)


def format_drift_alert_table(alerts: List[DriftAlert]) -> Table:
    """
    使用 rich.Table 输出预警表格

    Args:
        alerts: DriftAlert 列表

    Returns:
        rich.Table 对象
    """
    table = Table(
        title="[bold]仪器漂移预警列表[/bold]",
        box=SIMPLE_BOX,
        show_header=True,
        header_style="bold cyan",
    )

    table.add_column("仪器编号", style="yellow", no_wrap=False)
    table.add_column("检验项目", style="cyan", no_wrap=False)
    table.add_column("预警级别", no_wrap=True)
    table.add_column("漂移量", justify="right", no_wrap=True)
    table.add_column("数据点索引", justify="right", no_wrap=False)
    table.add_column("检测时间", no_wrap=False)
    table.add_column("预警描述", no_wrap=False)

    for alert in alerts:
        # 根据预警级别选择颜色
        if alert.alert_level == AlertLevel.CRITICAL:
            level_str = "[red]⚠ 严重[/red]"
        elif alert.alert_level == AlertLevel.WARNING:
            level_str = "[orange3]⚡ 警告[/orange3]"
        else:
            level_str = "[green]✓ 正常[/green]"

        # 格式化漂移量
        drift_str = f"{alert.drift_magnitude:+.4f}"

        # 格式化时间
        time_str = ""
        if alert.detected_at_time:
            time_str = alert.detected_at_time.strftime("%Y-%m-%d %H:%M")

        table.add_row(
            alert.instrument_id,
            alert.test_item,
            level_str,
            drift_str,
            str(alert.detected_at_idx),
            time_str,
            alert.message,
        )

    return table


def format_trend_description(
    values: List[float],
    cusum_values: Optional[List[float]] = None,
    ewma_values: Optional[List[float]] = None,
    alert_indices: Optional[List[int]] = None,
) -> str:
    """
    输出文字趋势描述

    Args:
        values: 原始数据序列
        cusum_values: CUSUM 值序列（可选）
        ewma_values: EWMA 值序列（可选）
        alert_indices: 预警点索引列表（可选）

    Returns:
        格式化的趋势描述字符串
    """
    if not values:
        return "无数据"

    import numpy as np

    values_arr = np.array(values)
    n = len(values_arr)
    mean_val = np.mean(values_arr)
    std_val = np.std(values_arr)
    cv = std_val / abs(mean_val) if mean_val != 0 else 0

    lines = []
    lines.append(f"数据点总数: {n}")
    lines.append(f"均值: {mean_val:.4f}")
    lines.append(f"标准差: {std_val:.4f}")
    lines.append(f"变异系数: {cv:.4f}")

    # 趋势分析
    if n >= 10:
        indices = np.arange(n)
        coeffs = np.polyfit(indices, values, 1)
        slope = coeffs[0]

        if abs(slope) < 1e-10:
            lines.append("趋势: [green]数据相对平稳[/green]")
        elif slope > 0:
            lines.append(f"趋势: [yellow]呈上升趋势[/yellow] (斜率: {slope:.6f})")
        else:
            lines.append(f"趋势: [yellow]呈下降趋势[/yellow] (斜率: {slope:.6f})")

    # 预警点统计
    if alert_indices:
        lines.append(f"预警点数量: {len(alert_indices)}")
        if alert_indices:
            first_alert = min(alert_indices)
            last_alert = max(alert_indices)
            lines.append(f"预警区间: 第 {first_alert} 点 ~ 第 {last_alert} 点")
    else:
        lines.append("预警点数量: 0")

    # CUSUM/EWMA 统计
    if cusum_values:
        cusum_arr = np.array(cusum_values)
        lines.append(f"CUSUM 最终值: {cusum_arr[-1]:.4f}")
        lines.append(f"CUSUM 最大绝对值: {np.max(np.abs(cusum_arr)):.4f}")

    if ewma_values:
        ewma_arr = np.array(ewma_values)
        lines.append(f"EWMA 最终值: {ewma_arr[-1]:.4f}")

    return "\n".join(lines)


def format_prediction_summary(predictions: List[PredictionResult]) -> Table:
    """
    输出预测摘要表格

    Args:
        predictions: PredictionResult 列表

    Returns:
        rich.Table 对象
    """
    table = Table(
        title="[bold]漂移预测摘要[/bold]",
        box=SIMPLE_BOX,
        show_header=True,
        header_style="bold magenta",
    )

    table.add_column("仪器编号", style="yellow", no_wrap=False)
    table.add_column("检验项目", style="cyan", no_wrap=False)
    table.add_column("维护窗口(天)", justify="right", no_wrap=True)
    table.add_column("漂移速度", justify="right", no_wrap=True)
    table.add_column("置信度", justify="right", no_wrap=True)
    table.add_column("预测超限时间", no_wrap=False)
    table.add_column("方法", no_wrap=True)

    for pred in predictions:
        # 格式化维护窗口
        window_str = "N/A"
        if pred.maintenance_window_days is not None:
            window_str = f"{pred.maintenance_window_days:.1f}"

        # 格式化置信度
        conf_str = f"{pred.confidence:.2%}"

        # 格式化预测时间
        time_str = "N/A"
        if pred.predicted_drift_time:
            time_str = pred.predicted_drift_time.strftime("%Y-%m-%d %H:%M")

        # 方法
        method_str = pred.method.value.upper()

        # 置信度颜色
        if pred.confidence >= 0.8:
            conf_str = f"[green]{conf_str}[/green]"
        elif pred.confidence >= 0.5:
            conf_str = f"[yellow]{conf_str}[/yellow]"
        else:
            conf_str = f"[red]{conf_str}[/red]"

        table.add_row(
            pred.instrument_id,
            pred.test_item,
            window_str,
            f"{pred.drift_velocity:.6f}",
            conf_str,
            time_str,
            method_str,
        )

    return table


def print_full_report(
    alerts: List[DriftAlert],
    predictions: List[PredictionResult],
    values: Optional[List[float]] = None,
    cusum_values: Optional[List[float]] = None,
    ewma_values: Optional[List[float]] = None,
    alert_indices: Optional[List[int]] = None,
    console: Optional[Console] = None,
) -> None:
    """
    整合所有模块输出完整 CLI 报告

    Args:
        alerts: DriftAlert 列表
        predictions: PredictionResult 列表
        values: 原始数据序列（可选）
        cusum_values: CUSUM 值序列（可选）
        ewma_values: EWMA 值序列（可选）
        alert_indices: 预警点索引列表（可选）
        console: rich Console 对象（可选，默认创建新实例）
    """
    if console is None:
        console = Console()

    # 打印标题
    console.print(Panel.fit(
        "[bold cyan]仪器漂移预警引擎 - 分析报告[/bold cyan]",
        border_style="cyan",
    ))

    # 统计信息
    total = len(alerts)
    critical = sum(1 for a in alerts if a.alert_level == AlertLevel.CRITICAL)
    warning = sum(1 for a in alerts if a.alert_level == AlertLevel.WARNING)
    normal = sum(1 for a in alerts if a.alert_level == AlertLevel.NORMAL)

    stats_text = (
        f"[bold]预警统计:[/bold] "
        f"总计 {total} | "
        f"[red]严重 {critical}[/red] | "
        f"[orange3]警告 {warning}[/orange3] | "
        f"[green]正常 {normal}[/green]"
    )
    console.print(stats_text)
    console.print()

    # 预警表格
    if alerts:
        console.print(format_drift_alert_table(alerts))
        console.print()

    # 趋势描述
    if values:
        console.print(Panel(
            format_trend_description(values, cusum_values, ewma_values, alert_indices),
            title="[bold]趋势分析[/bold]",
            border_style="green",
        ))
        console.print()

    # 预测摘要
    if predictions:
        console.print(format_prediction_summary(predictions))
        console.print()

    # 打印时间戳
    console.print(
        f"[dim]报告生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}[/dim]"
    )