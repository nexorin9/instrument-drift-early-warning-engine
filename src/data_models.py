"""
数据模型定义 -仪器漂移预警引擎核心数据结构
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, List
from enum import Enum


class AlertLevel(Enum):
    """预警级别"""
    NORMAL = "normal"
    WARNING = "warning"
    CRITICAL = "critical"


class SPCMethod(Enum):
    """统计过程控制方法"""
    CUSUM = "cusum"
    EWMA = "ewma"
    AUTO = "auto"


@dataclass
class InstrumentResult:
    """仪器检验结果数据结构"""
    instrument_id: str           # 仪器编号
    test_item: str               # 检验项目代码
    result_value: float # 结果值
    timestamp: datetime # 检测时间戳
    unit: Optional[str] = None # 单位（可选）
    reference_range: Optional[tuple[float, float]] = None  # 参考范围（可选）


@dataclass
class ControlChartConfig:
    """控制图配置参数"""
    target_mean: float           # 目标均值（基线）
    target_std: float            # 目标标准差
    # CUSUM 参数
    k: float = 0.5              # 允许偏移量（通常为 0.5 倍标准差）
    h: float = 5.0              # 控制限（通常为 5 倍标准差）
    # EWMA 参数
    lambda_: float = 0.2        # 平滑系数（0.1~0.3 较常用）
    L: float = 3.0              # 控制限倍数
    method: SPCMethod = SPCMethod.AUTO  # 使用的方法


@dataclass
class DriftAlert:
    """漂移预警记录"""
    instrument_id: str           # 仪器编号
    test_item: str              # 检验项目
    alert_level: AlertLevel     # 预警级别
    drift_magnitude: float      # 漂移量（与目标均值的偏离）
    detected_at_idx: int        # 检测到的数据点索引
    detected_at_time: datetime  # 检测时间
    cusum_value: Optional[float] = None # 触发预警时的 CUSUM 值
    ewma_value: Optional[float] = None # 触发预警时的 EWMA 值
    message: str = ""           # 预警信息描述


@dataclass
class PredictionResult:
    """漂移预测结果"""
    instrument_id: str           # 仪器编号
    test_item: str               # 检验项目
    predicted_drift_time: Optional[datetime]  # 预测的超限时间
    maintenance_window_days: Optional[float]  # 距下次超限的天数
    drift_velocity: float       # 漂移速度（单位：结果值/天）
    confidence: float = 0.0     # 预测置信度（0~1）
    method: SPCMethod = SPCMethod.AUTO  # 使用的预测方法


@dataclass
class SPCAnalysisResult:
    """SPC 分析完整结果"""
    instrument_id: str
    test_item: str
    method: SPCMethod
    values: List[float]
    timestamps: List[datetime]
    cusum_values: Optional[List[float]] = None
    ewma_values: Optional[List[float]] = None
    config: Optional[ControlChartConfig] = None
    alerts: List[DriftAlert] = field(default_factory=list)
    predictions: List[PredictionResult] = field(default_factory=list)
    baseline_mean: float = 0.0
    baseline_std: float = 0.0
    analyzed_at: datetime = field(default_factory=datetime.now)


@dataclass
class BatchAnalysisResult:
    """批量分析结果汇总"""
    total_instruments: int = 0
    total_test_items: int = 0
    instruments_with_alerts: int = 0
    critical_alerts: int = 0
    warning_alerts: int = 0
    analysis_results: List[SPCAnalysisResult] = field(default_factory=list)
    generated_at: datetime = field(default_factory=datetime.now)