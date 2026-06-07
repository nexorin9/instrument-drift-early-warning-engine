#!/usr/bin/env python3
"""
仪器漂移预警引擎 - CLI 主入口
读取 LIS 仪器定期质控数据和患者结果数据，用 CUSUM/EWMA 统计过程控制方法
建立仪器基线，预测仪器漂移趋势，在校准周期前自动预警
"""
import os
import sys
import logging
from typing import Optional

import click
from rich.console import Console

# 添加 src 目录到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from src.data_loader import load_lis_csv, merge_multiple_files, get_baseline_stats
from src.spc_factory import build_control_chart, run_full_analysis, SPCEngine
from src.drift_predictor import predict_maintenance_window, analyze_drift_trend
from src.data_models import SPCMethod, AlertLevel, ControlChartConfig
from src.json_exporter import (
    export_alerts_json,
    export_predictions_json,
    export_full_report_json,
    export_analysis_result_json,
    export_batch_result_json,
)
from src.csv_exporter import (
    export_alerts_csv,
    export_predictions_csv,
    export_spc_results_csv,
    export_combined_report_csv,
)
from src.chart_generator import (
    plot_cusum_chart,
    plot_ewma_chart,
    plot_combined_chart,
    ensure_charts_dir,
)
from src.web_visualizer import (
    generate_html_dashboard,
    generate_batch_html_dashboards,
    ensure_html_dir,
)
from src.logging_config import setup_logging

__version__ = "1.0.0"
__author__ = "Instrument Drift Warning Engine"

console = Console()


@click.group()
@click.version_option(version=__version__)
@click.option("-v", "--verbose", is_flag=True, help="输出详细调试信息")
@click.option("-q", "--quiet", is_flag=True, help="只输出错误信息")
@click.pass_context
def main(ctx, verbose, quiet):
    """仪器漂移预警引擎 - 用统计过程控制方法检测仪器漂移趋势"""
    ctx.ensure_object(dict)
    setup_logging(verbose, quiet)
    ctx.obj["verbose"] = verbose
    ctx.obj["quiet"] = quiet


@main.command()
@click.option(
    "-i", "--input",
    type=str,
    default=None,
    help="输入 CSV 文件路径（支持单个文件或通配符，如 data/*.csv）"
)
@click.option(
    "-d", "--data-dir",
    type=str,
    default="data",
    help="数据目录路径（默认: data）"
)
@click.option(
    "--instrument",
    type=str,
    default=None,
    help="指定仪器编号（如 BIOCHEM-01）"
)
@click.option(
    "--test-item",
    type=str,
    default=None,
    help="指定检验项目代码（如 GLU）"
)
@click.option(
    "-m", "--method",
    type=click.Choice(["cusum", "ewma", "auto"], case_sensitive=False),
    default="auto",
    help="SPC 分析方法（默认: auto）"
)
@click.option(
    "-o", "--output",
    type=str,
    default=None,
    help="输出 JSON 文件路径（可选）"
)
@click.option(
    "-f", "--format",
    "output_format",
    type=click.Choice(["cli", "json", "table"], case_sensitive=False),
    default="cli",
    help="输出格式（默认: cli）"
)
@click.option(
    "--chart-output",
    type=str,
    default=None,
    help="控制图 PNG 输出路径（可选）"
)
@click.option(
    "--html-output",
    type=str,
    default=None,
    help="HTML 报告输出路径（可选）"
)
@click.option(
    "--csv-output",
    type=str,
    default=None,
    help="CSV 报告输出目录（可选，导出 alerts 和 predictions 为 CSV）"
)
@click.option(
    "--no-prediction",
    is_flag=True,
    help="禁用漂移预测"
)
@click.pass_context
def analyze(ctx, input, data_dir, instrument, test_item, method, output, output_format, chart_output, html_output, csv_output, no_prediction):
    """分析 LIS 数据，检测仪器漂移"""
    logger = logging.getLogger(__name__)

    try:
        # 确定输入数据源
        df = None
        data_source = ""

        if input:
            # 优先使用指定的输入文件
            if os.path.isfile(input):
                logger.info(f"加载指定文件: {input}")
                df = load_lis_csv(input)
                data_source = input
            elif os.path.isfile(os.path.join(os.path.dirname(__file__), input)):
                full_path = os.path.join(os.path.dirname(__file__), input)
                logger.info(f"加载指定文件: {full_path}")
                df = load_lis_csv(full_path)
                data_source = full_path
            else:
                # 尝试作为通配符模式处理
                import glob
                files = glob.glob(input)
                if files:
                    logger.info(f"加载 {len(files)} 个文件")
                    df = merge_multiple_files(files)
                    data_source = input
                else:
                    console.print(f"[red]错误: 文件不存在: {input}[/red]")
                    sys.exit(1)
        else:
            # 使用默认 data 目录
            data_path = os.path.join(os.path.dirname(__file__), data_dir)
            if os.path.isdir(data_path):
                csv_files = [f for f in os.listdir(data_path) if f.endswith(".csv")]
                if csv_files:
                    filepaths = [os.path.join(data_path, f) for f in csv_files]
                    logger.info(f"从目录加载 {len(filepaths)} 个 CSV 文件: {data_path}")
                    df = merge_multiple_files(filepaths)
                    data_source = data_dir
                else:
                    console.print(f"[yellow]警告: 数据目录为空: {data_path}[/yellow]")
                    sys.exit(0)
            else:
                console.print(f"[red]错误: 数据目录不存在: {data_path}[/red]")
                sys.exit(1)

        if df is None or df.empty:
            console.print("[red]错误: 未能加载数据[/red]")
            sys.exit(1)

        console.print(f"[green]数据加载成功: {len(df)} 条记录[/green]")

        # 确定分析方法
        spc_method = SPCMethod.AUTO
        if method.lower() == "cusum":
            spc_method = SPCMethod.CUSUM
        elif method.lower() == "ewma":
            spc_method = SPCMethod.EWMA

        # 确定要分析的仪器×项目组合
        if instrument and test_item:
            # 单项分析
            combinations = [(instrument, test_item)]
        elif instrument:
            # 指定仪器的所有项目
            instrument_df = df[df["instrument_id"] == instrument]
            if instrument_df.empty:
                console.print(f"[red]错误: 未找到仪器 {instrument}[/red]")
                sys.exit(1)
            combinations = instrument_df.groupby("test_item").apply(
                lambda x: (instrument, x.name)
            ).tolist()
        elif test_item:
            # 指定项目的所有仪器
            test_item_df = df[df["test_item"] == test_item]
            if test_item_df.empty:
                console.print(f"[red]错误: 未找到检验项目 {test_item}[/red]")
                sys.exit(1)
            combinations = test_item_df.groupby("instrument_id").apply(
                lambda x: (x.name, test_item)
            ).tolist()
        else:
            # 全量分析 - 获取所有唯一组合
            grouped = df.groupby(["instrument_id", "test_item"]).size().reset_index(name="count")
            combinations = [(row["instrument_id"], row["test_item"]) for _, row in grouped.iterrows()]

        console.print(f"[cyan]开始分析 {len(combinations)} 个仪器×项目组合[/cyan]")

        # 执行分析
        all_results = []
        for inst_id, test in combinations:
            try:
                # 获取基线统计
                filtered_df = df[(df["instrument_id"] == inst_id) & (df["test_item"] == test)]
                if len(filtered_df) < 10:
                    logger.debug(f"跳过 {inst_id}×{test}: 数据点不足（{len(filtered_df)} < 10）")
                    continue

                mean, std = get_baseline_stats(filtered_df)
                config = ControlChartConfig(
                    target_mean=mean,
                    target_std=std,
                    method=spc_method,
                )

                # 执行 SPC 分析
                result = build_control_chart(df, inst_id, test, method=spc_method, config=config)

                # 执行漂移预测
                if not no_prediction and result.alerts:
                    values = result.values
                    prediction = predict_maintenance_window(values, config)
                    result.predictions.append(prediction)

                all_results.append(result)

                # 输出单项结果
                if output_format == "cli":
                    _print_single_result_cli(result, console)
                elif output_format == "table":
                    _print_single_result_table(result, console)

            except Exception as e:
                logger.error(f"分析失败 {inst_id}×{test}: {e}")
                continue

        # 汇总输出
        if output_format == "cli":
            _print_summary_cli(all_results, console)
        elif output_format == "table":
            _print_summary_table(all_results, console)

        # 输出 JSON
        if output:
            # 收集所有 alerts 和 predictions
            all_alerts = []
            all_predictions = []
            for r in all_results:
                all_alerts.extend(r.alerts)
                all_predictions.extend(r.predictions)

            # 使用 json_exporter 模块导出完整报告
            export_full_report_json(
                alerts=all_alerts,
                predictions=all_predictions,
                output_path=output,
                spc_results=all_results,
                include_metadata=True
            )
            console.print(f"[green]结果已保存到: {output}[/green]")

        # 输出 CSV
        if csv_output:
            all_alerts = []
            all_predictions = []
            for r in all_results:
                all_alerts.extend(r.alerts)
                all_predictions.extend(r.predictions)

            csv_files = export_combined_report_csv(
                alerts=all_alerts,
                predictions=all_predictions,
                results=all_results,
                output_dir=csv_output,
                include_metadata=True
            )
            for name, path in csv_files.items():
                console.print(f"[green]{name} 已保存到: {path}[/green]")

        # 输出控制图
        if chart_output:
            charts_generated = 0
            for result in all_results:
                if not result.values:
                    continue

                try:
                    # 确定输出路径
                    if chart_output == "auto":
                        # 自动生成路径：charts/{instrument_id}_{test_item}_{method}.png
                        charts_dir = ensure_charts_dir(os.path.dirname(os.path.abspath(__file__)))
                        safe_inst = result.instrument_id.replace("/", "_").replace("\\", "_")
                        safe_test = result.test_item.replace("/", "_").replace("\\", "_")
                        chart_path = os.path.join(charts_dir, f"{safe_inst}_{safe_test}_{result.method.value}.png")
                    else:
                        chart_path = chart_output

                    # 根据分析方法生成对应图表
                    if result.method == SPCMethod.CUSUM and result.cusum_values:
                        plot_cusum_chart(
                            values=result.values,
                            cusum_values=result.cusum_values,
                            config=result.config,
                            alert_indices=[a.detected_at_idx for a in result.alerts],
                            output_path=chart_path,
                            instrument_id=result.instrument_id,
                            test_item=result.test_item,
                        )
                        charts_generated += 1
                    elif result.method == SPCMethod.EWMA and result.ewma_values:
                        plot_ewma_chart(
                            values=result.values,
                            ewma_values=result.ewma_values,
                            config=result.config,
                            alert_indices=[a.detected_at_idx for a in result.alerts],
                            output_path=chart_path,
                            instrument_id=result.instrument_id,
                            test_item=result.test_item,
                        )
                        charts_generated += 1
                    elif result.cusum_values and result.ewma_values:
                        # auto 模式下生成综合图表
                        plot_combined_chart(
                            values=result.values,
                            cusum_values=result.cusum_values,
                            ewma_values=result.ewma_values,
                            config=result.config,
                            alert_indices=[a.detected_at_idx for a in result.alerts],
                            output_path=chart_path,
                            instrument_id=result.instrument_id,
                            test_item=result.test_item,
                        )
                        charts_generated += 1
                    else:
                        # 仅有原始数据，生成综合图表
                        plot_combined_chart(
                            values=result.values,
                            cusum_values=result.cusum_values or [0] * len(result.values),
                            ewma_values=result.ewma_values or [0] * len(result.values),
                            config=result.config,
                            alert_indices=[a.detected_at_idx for a in result.alerts],
                            output_path=chart_path,
                            instrument_id=result.instrument_id,
                            test_item=result.test_item,
                        )
                        charts_generated += 1

                    console.print(f"[green]控制图已保存到: {chart_path}[/green]")

                except Exception as e:
                    logger.error(f"生成控制图失败 {result.instrument_id}×{result.test_item}: {e}")

            if charts_generated > 0:
                console.print(f"[cyan]共生成 {charts_generated} 个控制图[/cyan]")
            else:
                console.print("[yellow]警告: 未能生成任何控制图[/yellow]")

        # 输出 HTML 报告
        if html_output:
            html_generated = 0
            for result in all_results:
                if not result.values:
                    continue

                try:
                    # 确定输出目录
                    if html_output == "auto":
                        html_dir = ensure_html_dir(os.path.dirname(os.path.abspath(__file__)))
                    else:
                        html_dir = html_output
                        if not os.path.exists(html_dir):
                            os.makedirs(html_dir)

                    safe_inst = result.instrument_id.replace("/", "_").replace("\\", "_")
                    safe_test = result.test_item.replace("/", "_").replace("\\", "_")
                    html_path = os.path.join(html_dir, f"{safe_inst}_{safe_test}_dashboard.html")

                    path = generate_html_dashboard(result, result.config, html_path)
                    html_generated += 1
                    console.print(f"[green]HTML 报告已保存到: {path}[/green]")

                except Exception as e:
                    logger.error(f"生成 HTML 报告失败 {result.instrument_id}×{result.test_item}: {e}")

            if html_generated > 0:
                console.print(f"[cyan]共生成 {html_generated} 个 HTML 报告[/cyan]")
            else:
                console.print("[yellow]警告: 未能生成任何 HTML 报告[/yellow]")

        console.print("[bold green]分析完成[/bold green]")

    except Exception as e:
        logger.error(f"分析过程出错: {e}", exc_info=ctx.obj.get("verbose"))
        console.print(f"[red]错误: {e}[/red]")
        sys.exit(1)


def _print_single_result_cli(result, console: Console):
    """输出单项结果到 CLI"""
    console.print(f"\n[bold cyan]仪器: {result.instrument_id} / 项目: {result.test_item}[/bold cyan]")
    console.print(f"  方法: {result.method.value.upper()}")
    console.print(f"  基线: 均值={result.baseline_mean:.2f}, 标准差={result.baseline_std:.2f}")

    if result.alerts:
        critical_count = sum(1 for a in result.alerts if a.alert_level == AlertLevel.CRITICAL)
        warning_count = sum(1 for a in result.alerts if a.alert_level == AlertLevel.WARNING)

        console.print(f"  [yellow]预警: {len(result.alerts)} 个[/yellow] "
                     f"(严重: {critical_count}, 警告: {warning_count})")

        for alert in result.alerts[:5]:  # 最多显示5条
            level_str = f"[red]{alert.alert_level.value.upper()}[/red]" if alert.alert_level == AlertLevel.CRITICAL else f"[yellow]{alert.alert_level.value.upper()}[/yellow]"
            console.print(f"    {level_str}: {alert.message}")

        if len(result.alerts) > 5:
            console.print(f"    ... 还有 {len(result.alerts) - 5} 条预警")
    else:
        console.print(f"  [green]无预警[/green]")

    if result.predictions:
        pred = result.predictions[0]
        if pred.maintenance_window_days is not None:
            console.print(f"  维护窗口: 约 {pred.maintenance_window_days:.1f} 天后")


def _print_single_result_table(result, console: Console):
    """输出单项结果到表格"""
    from rich.table import Table

    table = Table(title=f"{result.instrument_id} / {result.test_item}")
    table.add_column("指标", style="cyan")
    table.add_column("值", style="white")

    table.add_row("方法", result.method.value.upper())
    table.add_row("基线均值", f"{result.baseline_mean:.4f}")
    table.add_row("基线标准差", f"{result.baseline_std:.4f}")
    table.add_row("预警数量", str(len(result.alerts)))
    table.add_row("严重预警", str(sum(1 for a in result.alerts if a.alert_level == AlertLevel.CRITICAL)))
    table.add_row("警告预警", str(sum(1 for a in result.alerts if a.alert_level == AlertLevel.WARNING)))

    if result.predictions:
        pred = result.predictions[0]
        table.add_row("漂移速度", f"{pred.drift_velocity:.4f}")
        if pred.maintenance_window_days is not None:
            table.add_row("维护窗口(天)", f"{pred.maintenance_window_days:.1f}")

    console.print(table)


def _print_summary_cli(results, console: Console):
    """输出汇总结果到 CLI"""
    total_alerts = sum(len(r.alerts) for r in results)
    critical_count = sum(1 for r in results for a in r.alerts if a.alert_level == AlertLevel.CRITICAL)
    warning_count = sum(1 for r in results for a in r.alerts if a.alert_level == AlertLevel.WARNING)

    console.print("\n[bold]=== 分析汇总 ===[/bold]")
    console.print(f"分析的组合数: {len(results)}")
    console.print(f"有预警的组合数: {sum(1 for r in results if r.alerts)}")
    console.print(f"总预警数: {total_alerts} (严重: {critical_count}, 警告: {warning_count})")


def _print_summary_table(results, console: Console):
    """输出汇总结果到表格"""
    from rich.table import Table

    table = Table(title="分析汇总")
    table.add_column("仪器", style="cyan")
    table.add_column("项目", style="cyan")
    table.add_column("预警数", justify="right")
    table.add_column("严重", justify="right", style="red")
    table.add_column("警告", justify="right", style="yellow")
    table.add_column("维护窗口(天)", justify="right")

    for r in results:
        critical = sum(1 for a in r.alerts if a.alert_level == AlertLevel.CRITICAL)
        warning = sum(1 for a in r.alerts if a.alert_level == AlertLevel.WARNING)

        maintenance_window = ""
        if r.predictions and r.predictions[0].maintenance_window_days is not None:
            maintenance_window = f"{r.predictions[0].maintenance_window_days:.1f}"

        table.add_row(
            r.instrument_id,
            r.test_item,
            str(len(r.alerts)),
            str(critical),
            str(warning),
            maintenance_window
        )

    console.print(table)


@main.command()
@click.option(
    "-d", "--data-dir",
    type=str,
    default="data",
    help="数据目录路径（默认: data）"
)
@click.option(
    "-m", "--method",
    type=click.Choice(["cusum", "ewma", "auto"], case_sensitive=False),
    default="auto",
    help="SPC 分析方法（默认: auto）"
)
@click.option(
    "-o", "--output",
    type=str,
    default=None,
    help="输出汇总报告文件路径（可选）"
)
@click.option(
    "--csv-output",
    type=str,
    default=None,
    help="CSV 报告输出目录（可选）"
)
@click.pass_context
def batch(ctx, data_dir, method, output, csv_output):
    """批量分析数据目录下所有 CSV 文件"""
    logger = logging.getLogger(__name__)

    try:
        data_path = os.path.join(os.path.dirname(__file__), data_dir)
        if not os.path.isdir(data_path):
            console.print(f"[red]错误: 数据目录不存在: {data_path}[/red]")
            sys.exit(1)

        csv_files = [f for f in os.listdir(data_path) if f.endswith(".csv")]
        if not csv_files:
            console.print(f"[yellow]警告: 数据目录为空: {data_path}[/yellow]")
            sys.exit(0)

        console.print(f"[cyan]批量分析 {len(csv_files)} 个 CSV 文件[/cyan]")

        spc_method = SPCMethod.AUTO
        if method.lower() == "cusum":
            spc_method = SPCMethod.CUSUM
        elif method.lower() == "ewma":
            spc_method = SPCMethod.EWMA

        batch_result = run_full_analysis(data_path, method=spc_method)

        # 输出汇总
        console.print("\n[bold]=== 批量分析结果 ===[/bold]")
        console.print(f"总仪器数: {batch_result.total_instruments}")
        console.print(f"总检验项目数: {batch_result.total_test_items}")
        console.print(f"有预警的仪器数: {batch_result.instruments_with_alerts}")
        console.print(f"严重预警: [red]{batch_result.critical_alerts}[/red]")
        console.print(f"警告预警: [yellow]{batch_result.warning_alerts}[/yellow]")

        if batch_result.analysis_results:
            console.print(f"\n分析的组合数: {len(batch_result.analysis_results)}")

        # 输出到文件
        if output:
            # 使用 json_exporter 模块导出批量分析结果
            export_batch_result_json(batch_result, output, include_metadata=True)
            console.print(f"[green]汇总已保存到: {output}[/green]")

        # 输出 CSV
        if csv_output:
            # 收集所有 alerts 和 predictions
            all_alerts = []
            all_predictions = []
            for r in batch_result.analysis_results:
                all_alerts.extend(r.alerts)
                all_predictions.extend(r.predictions)

            csv_files = export_combined_report_csv(
                alerts=all_alerts,
                predictions=all_predictions,
                results=batch_result.analysis_results,
                output_dir=csv_output,
                include_metadata=True
            )
            for name, path in csv_files.items():
                console.print(f"[green]{name} 已保存到: {path}[/green]")

        console.print("[bold green]批量分析完成[/bold green]")

    except Exception as e:
        logger.error(f"批量分析出错: {e}", exc_info=ctx.obj.get("verbose"))
        console.print(f"[red]错误: {e}[/red]")
        sys.exit(1)


@main.command()
@click.argument("data_file")
@click.pass_context
def validate(ctx, data_file):
    """验证 CSV 数据文件格式"""
    logger = logging.getLogger(__name__)

    try:
        file_path = data_file
        if not os.path.isfile(file_path):
            file_path = os.path.join(os.path.dirname(__file__), data_file)
        if not os.path.isfile(file_path):
            console.print(f"[red]错误: 文件不存在: {data_file}[/red]")
            sys.exit(1)

        console.print(f"[cyan]验证文件: {file_path}[/cyan]")

        df = load_lis_csv(file_path)

        console.print(f"[green]文件格式正确[/green]")
        console.print(f"  总记录数: {len(df)}")
        console.print(f"  仪器编号数: {df['instrument_id'].nunique()}")
        console.print(f"  检验项目数: {df['test_item'].nunique()}")
        console.print(f"  时间范围: {df['timestamp'].min()} ~ {df['timestamp'].max()}")

        # 显示仪器×项目组合
        grouped = df.groupby(["instrument_id", "test_item"]).size().reset_index(name="count")
        console.print(f"\n仪器×项目组合 ({len(grouped)} 个):")
        for _, row in grouped.head(10).iterrows():
            console.print(f"  {row['instrument_id']} × {row['test_item']}: {row['count']} 条")

        if len(grouped) > 10:
            console.print(f"  ... 还有 {len(grouped) - 10} 个组合")

    except Exception as e:
        logger.error(f"验证失败: {e}")
        console.print(f"[red]错误: {e}[/red]")
        sys.exit(1)


if __name__ == "__main__":
    main(obj={})