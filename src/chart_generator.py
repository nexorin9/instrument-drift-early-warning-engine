"""
matplotlib 趋势图生成器 - 生成 CUSUM/EWMA 控制图 PNG 图片
包含数据点、控制限、预警区域标注
"""
import os
import logging
from typing import List, Optional, Tuple

import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib import rcParams

from .data_models import ControlChartConfig, AlertLevel
from .cusum_engine import get_cusum_control_limits
from .ewma_engine import get_ewma_control_limits, compute_ewma_steady_state_limit

logger = logging.getLogger(__name__)

# 设置中文字体支持
rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans']
rcParams['axes.unicode_minus'] = False

# 颜色配置
COLOR_NORMAL = "#2196F3"  # 蓝色 - 正常数据点
COLOR_ALERT_WARNING = "#FF9800"  # 橙色 - 警告
COLOR_ALERT_CRITICAL = "#F44336"  # 红色 - 严重
COLOR_CUSUM_POS = "#4CAF50"  # 绿色 - 正向 CUSUM
COLOR_CUSUM_NEG = "#9C27B0"  # 紫色 - 负向 CUSUM
COLOR_EWMA = "#00BCD4"  # 青色 - EWMA
COLOR_CONTROL_LINE = "#FF5722"  # 橙红 - 控制限
COLOR_TARGET = "#795548"  # 棕色 - 目标线
COLOR_GRID = "#E0E0E0"  # 浅灰 - 网格


def plot_cusum_chart(
    values: List[float],
    cusum_values: List[float],
    config: ControlChartConfig,
    alert_indices: List[int],
    output_path: str,
    instrument_id: str = "",
    test_item: str = "",
    title: Optional[str] = None,
) -> str:
    """
    绘制 CUSUM 控制图

    Args:
        values: 原始观测值序列
        cusum_values: CUSUM 综合统计量序列
        config: 控制图配置
        alert_indices: 漂移点索引列表
        output_path: 输出图片路径
        instrument_id: 仪器编号（用于标题）
        test_item: 检验项目代码（用于标题）
        title: 自定义标题（可选）

    Returns:
        输出图片路径
    """
    if len(values) == 0 or len(cusum_values) == 0:
        raise ValueError("数据序列为空")

    # 确保输出目录存在
    os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else ".", exist_ok=True)

    # 创建图表 - 双Y轴设计
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 10), height_ratios=[1, 1.5])
    fig.suptitle(title or f"CUSUM 控制图 - {instrument_id} / {test_item}", fontsize=14, fontweight="bold")

    n = len(values)
    x_indices = list(range(n))

    # ========== 上半图：原始数据序列 ==========
    ax1.set_title("原始数据序列", fontsize=11)
    ax1.set_xlabel("数据点索引")
    ax1.set_ylabel("观测值")

    # 绘制目标线和控制限
    upper_ctrl = config.target_mean + 3 * config.target_std
    lower_ctrl = config.target_mean - 3 * config.target_std

    ax1.axhline(y=config.target_mean, color=COLOR_TARGET, linestyle="-", linewidth=1.5, label=f"目标均值: {config.target_mean:.2f}")
    ax1.axhline(y=upper_ctrl, color=COLOR_CONTROL_LINE, linestyle="--", linewidth=1, label=f"±3σ 控制限")
    ax1.axhline(y=lower_ctrl, color=COLOR_CONTROL_LINE, linestyle="--", linewidth=1)

    # 填充控制区域
    ax1.axhspan(config.target_mean - config.target_std, config.target_mean + config.target_std, alpha=0.1, color=COLOR_NORMAL, label="±1σ 区域")
    ax1.axhspan(config.target_mean - 2 * config.target_std, config.target_mean + 2 * config.target_std, alpha=0.1, color=COLOR_ALERT_WARNING)

    # 绘制数据点（根据是否预警着色）
    alert_set = set(alert_indices)
    for i in range(n):
        if i in alert_set:
            # 找到对应的预警级别
            ax1.scatter(i, values[i], c=COLOR_ALERT_CRITICAL, s=50, zorder=5)
        else:
            ax1.scatter(i, values[i], c=COLOR_NORMAL, s=20, alpha=0.7, zorder=3)

    # 用线连接数据点
    ax1.plot(x_indices, values, "b-", alpha=0.3, linewidth=0.8)
    ax1.grid(True, alpha=0.3, color=COLOR_GRID)
    ax1.legend(loc="upper right", fontsize=8)

    # ========== 下半图：CUSUM 控制图 ==========
    ax2.set_title("CUSUM 累积和控制图", fontsize=11)
    ax2.set_xlabel("数据点索引")
    ax2.set_ylabel("CUSUM 统计量")

    # 获取 CUSUM 控制限
    upper_limit, lower_limit = get_cusum_control_limits(config)

    # 绘制控制限
    ax2.axhline(y=upper_limit, color=COLOR_CONTROL_LINE, linestyle="--", linewidth=1.5, label=f"上控制限 (UCL): {upper_limit:.2f}")
    ax2.axhline(y=lower_limit, color=COLOR_CONTROL_LINE, linestyle="--", linewidth=1.5, label=f"下控制限 (LCL): {lower_limit:.2f}")
    ax2.axhline(y=0, color=COLOR_TARGET, linestyle="-", linewidth=1, label="零线")

    # 填充警戒区域
    ax2.axhspan(upper_limit, upper_limit * 1.5, alpha=0.2, color=COLOR_ALERT_CRITICAL)
    ax2.axhspan(lower_limit * 1.5, lower_limit, alpha=0.2, color=COLOR_ALERT_CRITICAL)

    # 绘制 CUSUM 曲线
    ax2.plot(x_indices, cusum_values, "g-", linewidth=1.5, label="CUSUM 统计量")

    # 标记预警点
    for idx in alert_indices:
        if idx < len(cusum_values):
            value = cusum_values[idx]
            color = COLOR_ALERT_CRITICAL if abs(value) > upper_limit else COLOR_ALERT_WARNING
            ax2.scatter(idx, value, c=color, s=80, zorder=5, edgecolors="black", linewidths=0.5)

    ax2.grid(True, alpha=0.3, color=COLOR_GRID)
    ax2.legend(loc="upper right", fontsize=8)

    # 添加注释框
    textstr = f"参数: k={config.k}, h={config.h}\n预警点数: {len(alert_indices)}"
    props = dict(boxstyle="round", facecolor="wheat", alpha=0.5)
    ax2.text(0.02, 0.98, textstr, transform=ax2.transAxes, fontsize=9, verticalalignment="top", bbox=props)

    plt.tight_layout()
    plt.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close()

    logger.info(f"CUSUM 控制图已保存到: {output_path}")
    return output_path


def plot_ewma_chart(
    values: List[float],
    ewma_values: List[float],
    config: ControlChartConfig,
    alert_indices: List[int],
    output_path: str,
    instrument_id: str = "",
    test_item: str = "",
    title: Optional[str] = None,
) -> str:
    """
    绘制 EWMA 控制图

    Args:
        values: 原始观测值序列
        ewma_values: EWMA 统计量序列
        config: 控制图配置
        alert_indices: 漂移点索引列表
        output_path: 输出图片路径
        instrument_id: 仪器编号（用于标题）
        test_item: 检验项目代码（用于标题）
        title: 自定义标题（可选）

    Returns:
        输出图片路径
    """
    if len(values) == 0 or len(ewma_values) == 0:
        raise ValueError("数据序列为空")

    # 确保输出目录存在
    os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else ".", exist_ok=True)

    # 创建图表 - 双Y轴设计
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 10), height_ratios=[1, 1.5])
    fig.suptitle(title or f"EWMA 控制图 - {instrument_id} / {test_item}", fontsize=14, fontweight="bold")

    n = len(values)
    x_indices = list(range(n))

    # ========== 上半图：原始数据序列 ==========
    ax1.set_title("原始数据序列", fontsize=11)
    ax1.set_xlabel("数据点索引")
    ax1.set_ylabel("观测值")

    # 绘制目标线和控制限
    upper_ctrl = config.target_mean + 3 * config.target_std
    lower_ctrl = config.target_mean - 3 * config.target_std

    ax1.axhline(y=config.target_mean, color=COLOR_TARGET, linestyle="-", linewidth=1.5, label=f"目标均值: {config.target_mean:.2f}")
    ax1.axhline(y=upper_ctrl, color=COLOR_CONTROL_LINE, linestyle="--", linewidth=1, label=f"±3σ 控制限")
    ax1.axhline(y=lower_ctrl, color=COLOR_CONTROL_LINE, linestyle="--", linewidth=1)

    # 填充控制区域
    ax1.axhspan(config.target_mean - config.target_std, config.target_mean + config.target_std, alpha=0.1, color=COLOR_NORMAL, label="±1σ 区域")
    ax1.axhspan(config.target_mean - 2 * config.target_std, config.target_mean + 2 * config.target_std, alpha=0.1, color=COLOR_ALERT_WARNING)

    # 绘制数据点（根据是否预警着色）
    alert_set = set(alert_indices)
    for i in range(n):
        if i in alert_set:
            ax1.scatter(i, values[i], c=COLOR_ALERT_CRITICAL, s=50, zorder=5)
        else:
            ax1.scatter(i, values[i], c=COLOR_NORMAL, s=20, alpha=0.7, zorder=3)

    ax1.plot(x_indices, values, "b-", alpha=0.3, linewidth=0.8)
    ax1.grid(True, alpha=0.3, color=COLOR_GRID)
    ax1.legend(loc="upper right", fontsize=8)

    # ========== 下半图：EWMA 控制图 ==========
    ax2.set_title("EWMA 指数加权移动平均控制图", fontsize=11)
    ax2.set_xlabel("数据点索引")
    ax2.set_ylabel("EWMA 统计量")

    # 获取 EWMA 动态控制限
    ucl_list, lcl_list = get_ewma_control_limits(config, n)
    steady_ucl, steady_lcl = compute_ewma_steady_state_limit(config)

    # 绘制稳定态控制限
    ax2.axhline(y=steady_ucl, color=COLOR_CONTROL_LINE, linestyle="--", linewidth=1.5, label=f"稳定态上控制限: {steady_ucl:.2f}")
    ax2.axhline(y=steady_lcl, color=COLOR_CONTROL_LINE, linestyle="--", linewidth=1.5, label=f"稳定态下控制限: {steady_lcl:.2f}")
    ax2.axhline(y=config.target_mean, color=COLOR_TARGET, linestyle="-", linewidth=1, label=f"目标均值: {config.target_mean:.2f}")

    # 绘制动态控制限带
    ax2.fill_between(x_indices, lcl_list, ucl_list, alpha=0.2, color=COLOR_EWMA, label="动态控制限区间")
    ax2.plot(x_indices, ucl_list, "r--", linewidth=0.8, alpha=0.7)
    ax2.plot(x_indices, lcl_list, "r--", linewidth=0.8, alpha=0.7)

    # 绘制 EWMA 曲线
    ax2.plot(x_indices, ewma_values, color=COLOR_EWMA, linewidth=1.5, label="EWMA 统计量")

    # 标记预警点
    for idx in alert_indices:
        if idx < len(ewma_values):
            value = ewma_values[idx]
            color = COLOR_ALERT_CRITICAL if value > steady_ucl or value < steady_lcl else COLOR_ALERT_WARNING
            ax2.scatter(idx, value, c=color, s=80, zorder=5, edgecolors="black", linewidths=0.5)

    ax2.grid(True, alpha=0.3, color=COLOR_GRID)
    ax2.legend(loc="upper right", fontsize=8)

    # 添加注释框
    textstr = f"参数: λ={config.lambda_}, L={config.L}\n预警点数: {len(alert_indices)}"
    props = dict(boxstyle="round", facecolor="wheat", alpha=0.5)
    ax2.text(0.02, 0.98, textstr, transform=ax2.transAxes, fontsize=9, verticalalignment="top", bbox=props)

    plt.tight_layout()
    plt.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close()

    logger.info(f"EWMA 控制图已保存到: {output_path}")
    return output_path


def plot_combined_chart(
    values: List[float],
    cusum_values: List[float],
    ewma_values: List[float],
    config: ControlChartConfig,
    alert_indices: List[int],
    output_path: str,
    instrument_id: str = "",
    test_item: str = "",
    title: Optional[str] = None,
) -> str:
    """
    绘制 CUSUM + EWMA 双图对比

    Args:
        values: 原始观测值序列
        cusum_values: CUSUM 综合统计量序列
        ewma_values: EWMA 统计量序列
        config: 控制图配置
        alert_indices: 漂移点索引列表
        output_path: 输出图片路径
        instrument_id: 仪器编号（用于标题）
        test_item: 检验项目代码（用于标题）
        title: 自定义标题（可选）

    Returns:
        输出图片路径
    """
    if len(values) == 0:
        raise ValueError("数据序列为空")

    # 确保输出目录存在
    os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else ".", exist_ok=True)

    # 创建图表 - 三行设计
    fig, axes = plt.subplots(3, 1, figsize=(14, 14), height_ratios=[1, 1, 1])
    fig.suptitle(title or f"SPC 控制图综合分析 - {instrument_id} / {test_item}", fontsize=14, fontweight="bold")

    n = len(values)
    x_indices = list(range(n))
    alert_set = set(alert_indices)

    # ========== 上半图：原始数据序列 ==========
    ax1 = axes[0]
    ax1.set_title("原始数据序列", fontsize=11)
    ax1.set_xlabel("数据点索引")
    ax1.set_ylabel("观测值")

    upper_ctrl = config.target_mean + 3 * config.target_std
    lower_ctrl = config.target_mean - 3 * config.target_std

    ax1.axhline(y=config.target_mean, color=COLOR_TARGET, linestyle="-", linewidth=1.5, label=f"目标均值: {config.target_mean:.2f}")
    ax1.axhline(y=upper_ctrl, color=COLOR_CONTROL_LINE, linestyle="--", linewidth=1, label=f"±3σ 控制限")
    ax1.axhline(y=lower_ctrl, color=COLOR_CONTROL_LINE, linestyle="--", linewidth=1)
    ax1.axhspan(config.target_mean - config.target_std, config.target_mean + config.target_std, alpha=0.1, color=COLOR_NORMAL)
    ax1.axhspan(config.target_mean - 2 * config.target_std, config.target_mean + 2 * config.target_std, alpha=0.1, color=COLOR_ALERT_WARNING)

    for i in range(n):
        if i in alert_set:
            ax1.scatter(i, values[i], c=COLOR_ALERT_CRITICAL, s=50, zorder=5)
        else:
            ax1.scatter(i, values[i], c=COLOR_NORMAL, s=20, alpha=0.7, zorder=3)

    ax1.plot(x_indices, values, "b-", alpha=0.3, linewidth=0.8)
    ax1.grid(True, alpha=0.3, color=COLOR_GRID)
    ax1.legend(loc="upper right", fontsize=8)

    # ========== 中图：CUSUM 控制图 ==========
    ax2 = axes[1]
    ax2.set_title("CUSUM 累积和控制图", fontsize=11)
    ax2.set_xlabel("数据点索引")
    ax2.set_ylabel("CUSUM 统计量")

    upper_limit, lower_limit = get_cusum_control_limits(config)

    ax2.axhline(y=upper_limit, color=COLOR_CONTROL_LINE, linestyle="--", linewidth=1.5, label=f"上控制限: {upper_limit:.2f}")
    ax2.axhline(y=lower_limit, color=COLOR_CONTROL_LINE, linestyle="--", linewidth=1.5, label=f"下控制限: {lower_limit:.2f}")
    ax2.axhline(y=0, color=COLOR_TARGET, linestyle="-", linewidth=1, label="零线")
    ax2.axhspan(upper_limit, upper_limit * 1.5, alpha=0.2, color=COLOR_ALERT_CRITICAL)
    ax2.axhspan(lower_limit * 1.5, lower_limit, alpha=0.2, color=COLOR_ALERT_CRITICAL)

    if cusum_values and len(cusum_values) == n:
        ax2.plot(x_indices, cusum_values, color=COLOR_CUSUM_POS, linewidth=1.5, label="CUSUM 统计量")
        for idx in alert_indices:
            if idx < len(cusum_values):
                ax2.scatter(idx, cusum_values[idx], c=COLOR_ALERT_CRITICAL, s=80, zorder=5, edgecolors="black", linewidths=0.5)

    ax2.grid(True, alpha=0.3, color=COLOR_GRID)
    ax2.legend(loc="upper right", fontsize=8)

    # ========== 下图：EWMA 控制图 ==========
    ax3 = axes[2]
    ax3.set_title("EWMA 指数加权移动平均控制图", fontsize=11)
    ax3.set_xlabel("数据点索引")
    ax3.set_ylabel("EWMA 统计量")

    if ewma_values and len(ewma_values) == n:
        ucl_list, lcl_list = get_ewma_control_limits(config, n)
        steady_ucl, steady_lcl = compute_ewma_steady_state_limit(config)

        ax3.axhline(y=steady_ucl, color=COLOR_CONTROL_LINE, linestyle="--", linewidth=1.5, label=f"稳定态上控制限: {steady_ucl:.2f}")
        ax3.axhline(y=steady_lcl, color=COLOR_CONTROL_LINE, linestyle="--", linewidth=1.5, label=f"稳定态下控制限: {steady_lcl:.2f}")
        ax3.axhline(y=config.target_mean, color=COLOR_TARGET, linestyle="-", linewidth=1, label=f"目标均值: {config.target_mean:.2f}")
        ax3.fill_between(x_indices, lcl_list, ucl_list, alpha=0.2, color=COLOR_EWMA, label="动态控制限区间")
        ax3.plot(x_indices, ucl_list, "r--", linewidth=0.8, alpha=0.7)
        ax3.plot(x_indices, lcl_list, "r--", linewidth=0.8, alpha=0.7)

        ax3.plot(x_indices, ewma_values, color=COLOR_EWMA, linewidth=1.5, label="EWMA 统计量")

        for idx in alert_indices:
            if idx < len(ewma_values):
                value = ewma_values[idx]
                color = COLOR_ALERT_CRITICAL if value > steady_ucl or value < steady_lcl else COLOR_ALERT_WARNING
                ax3.scatter(idx, value, c=color, s=80, zorder=5, edgecolors="black", linewidths=0.5)

    ax3.grid(True, alpha=0.3, color=COLOR_GRID)
    ax3.legend(loc="upper right", fontsize=8)

    # 添加汇总注释框
    textstr = f"CUSUM: k={config.k}, h={config.h} | EWMA: λ={config.lambda_}, L={config.L}\n预警点数: {len(alert_indices)}"
    props = dict(boxstyle="round", facecolor="wheat", alpha=0.5)
    ax3.text(0.02, 0.98, textstr, transform=ax3.transAxes, fontsize=9, verticalalignment="top", bbox=props)

    plt.tight_layout()
    plt.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close()

    logger.info(f"综合 SPC 控制图已保存到: {output_path}")
    return output_path


def ensure_charts_dir(base_dir: str = None) -> str:
    """
    确保 charts 目录存在

    Args:
        base_dir: 基础目录（默认使用项目根目录）

    Returns:
        charts 目录路径
    """
    if base_dir is None:
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    charts_dir = os.path.join(base_dir, "charts")
    os.makedirs(charts_dir, exist_ok=True)
    return charts_dir
