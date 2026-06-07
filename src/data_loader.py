"""
CSV 数据加载器 -读取 LIS 仪器检验数据
"""
import pandas as pd
from datetime import datetime
from typing import Optional, List, Tuple
import logging

from .data_models import InstrumentResult

logger = logging.getLogger(__name__)


# CSV 列名映射（支持多种常见命名）
INSTRUMENT_ID_COLUMNS = ["instrument_id", "instrument", "instrument_no", "设备编号", "仪器编号"]
TEST_ITEM_COLUMNS = ["test_item", "test_code", "item", "检验项目", "项目代码", "检验项目代码"]
RESULT_VALUE_COLUMNS = ["result_value", "result", "value", "reading", "结果值", "检验结果"]
TIMESTAMP_COLUMNS = ["timestamp", "time", "datetime", "date", "检测时间", "检测日期", "test_time"]
UNIT_COLUMNS = ["unit", "units", "单位"]


def _find_column(df_columns: List[str], candidates: List[str]) -> Optional[str]:
    """在 DataFrame 列中查找匹配的列名（不区分大小写）"""
    df_lower = {c.lower() for c in df_columns}
    for cand in candidates:
        if cand.lower() in df_lower:
            for col in df_columns:
                if col.lower() == cand.lower():
                    return col
    return None


def _parse_timestamp(value) -> datetime:
    """解析时间戳，支持多种格式"""
    if pd.isna(value):
        return datetime.now()
    if isinstance(value, datetime):
        return value
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()

    # 尝试多种日期格式
    formats = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d %H:%M",
        "%Y/%m/%d",
        "%Y%m%d %H:%M:%S",
        "%Y%m%d",
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%d/%m/%Y",
    ]
    for fmt in formats:
        try:
            return datetime.strptime(str(value), fmt)
        except ValueError:
            continue
    # 最后尝试 pandas 自动解析
    try:
        return pd.to_datetime(value).to_pydatetime()
    except Exception:
        logger.warning(f"无法解析时间戳 {value}，使用当前时间")
        return datetime.now()


def load_lis_csv(filepath: str, encoding: str = "utf-8") -> pd.DataFrame:
    """
    读取 LIS CSV 文件并返回标准化的 DataFrame

    Args:
        filepath: CSV 文件路径
        encoding: 文件编码，默认 utf-8

    Returns:
        标准化后的 DataFrame，包含以下列：
        - instrument_id: 仪器编号
        - test_item: 检验项目代码
        - result_value: 结果值
        - timestamp: 检测时间戳
        - unit: 单位（如有）
    """
    logger.info(f"开始加载 LIS CSV 文件: {filepath}")

    try:
        df = pd.read_csv(filepath, encoding=encoding)
    except UnicodeDecodeError:
        logger.warning(f"UTF-8 编码失败，尝试 gbk编码: {filepath}")
        df = pd.read_csv(filepath, encoding="gbk")
    except Exception as e:
        logger.error(f"读取 CSV 文件失败: {e}")
        raise ValueError(f"无法读取 CSV 文件: {e}")

    if df.empty:
        raise ValueError(f"CSV 文件为空: {filepath}")

    original_columns = list(df.columns)

    # 查找并重命名关键列
    instrument_col = _find_column(df.columns, INSTRUMENT_ID_COLUMNS)
    test_item_col = _find_column(df.columns, TEST_ITEM_COLUMNS)
    result_col = _find_column(df.columns, RESULT_VALUE_COLUMNS)
    timestamp_col = _find_column(df.columns, TIMESTAMP_COLUMNS)
    unit_col = _find_column(df.columns, UNIT_COLUMNS)

    # 检查必需列
    missing_cols = []
    if not instrument_col:
        missing_cols.append("仪器编号")
    if not test_item_col:
        missing_cols.append("检验项目")
    if not result_col:
        missing_cols.append("结果值")
    if not timestamp_col:
        missing_cols.append("时间戳")

    if missing_cols:
        raise ValueError(f"CSV 缺少必需列: {', '.join(missing_cols)}。当前列: {original_columns}")

    # 重命名列
    rename_map = {}
    if instrument_col:
        rename_map[instrument_col] = "instrument_id"
    if test_item_col:
        rename_map[test_item_col] = "test_item"
    if result_col:
        rename_map[result_col] = "result_value"
    if timestamp_col:
        rename_map[timestamp_col] = "timestamp"
    if unit_col:
        rename_map[unit_col] = "unit"

    df = df.rename(columns=rename_map)

    # 数据验证和清洗
    # 检查 instrument_id 缺失
    if df["instrument_id"].isna().any():
        na_count = df["instrument_id"].isna().sum()
        logger.warning(f"仪器编号存在 {na_count} 个缺失值，将被删除")
        df = df.dropna(subset=["instrument_id"])

    # 检查 test_item 缺失
    if df["test_item"].isna().any():
        na_count = df["test_item"].isna().sum()
        logger.warning(f"检验项目存在 {na_count} 个缺失值，将被删除")
        df = df.dropna(subset=["test_item"])

    # 检查 result_value 缺失
    if df["result_value"].isna().any():
        na_count = df["result_value"].isna().sum()
        logger.warning(f"结果值存在 {na_count} 个缺失值，将被删除")
        df = df.dropna(subset=["result_value"])

    # 转换结果值为数值类型
    df["result_value"] = pd.to_numeric(df["result_value"], errors="coerce")
    df = df.dropna(subset=["result_value"])

    # 解析时间戳
    df["timestamp"] = df["timestamp"].apply(_parse_timestamp)

    # 确保必需列存在且类型正确
    df["instrument_id"] = df["instrument_id"].astype(str).str.strip()
    df["test_item"] = df["test_item"].astype(str).str.strip()
    df["result_value"] = df["result_value"].astype(float)

    # 按时间排序
    df = df.sort_values("timestamp").reset_index(drop=True)

    logger.info(f"成功加载 {len(df)} 条记录，仪器编号: {df['instrument_id'].nunique()} 个，检验项目: {df['test_item'].nunique()} 个")

    return df


def merge_multiple_files(filepaths: List[str], encoding: str = "utf-8") -> pd.DataFrame:
    """
    合并多个 CSV 文件

    Args:
        filepaths: CSV 文件路径列表
        encoding: 文件编码

    Returns:
        合并后的 DataFrame
    """
    if not filepaths:
        raise ValueError("文件路径列表为空")

    dfs = []
    for filepath in filepaths:
        try:
            df = load_lis_csv(filepath, encoding=encoding)
            dfs.append(df)
            logger.info(f"成功加载文件: {filepath}，共 {len(df)} 条记录")
        except Exception as e:
            logger.error(f"加载文件失败 {filepath}: {e}")
            continue

    if not dfs:
        raise ValueError("没有成功加载任何文件")

    merged_df = pd.concat(dfs, ignore_index=True)
    # 去重（基于仪器编号、检验项目、时间戳）
    merged_df = merged_df.drop_duplicates(
        subset=["instrument_id", "test_item", "timestamp"]
    ).sort_values("timestamp").reset_index(drop=True)

    logger.info(f"合并完成，总计 {len(merged_df)} 条记录")
    return merged_df


def filter_by_instrument(df: pd.DataFrame, instrument_id: str) -> pd.DataFrame:
    """
    按仪器编号筛选数据

    Args:
        df: 原始 DataFrame
        instrument_id: 仪器编号

    Returns:
        筛选后的 DataFrame
    """
    if "instrument_id" not in df.columns:
        raise ValueError("DataFrame 中没有 instrument_id 列")

    instrument_id = str(instrument_id).strip()
    filtered = df[df["instrument_id"] == instrument_id].copy()

    logger.info(f"仪器 {instrument_id} 筛选结果: {len(filtered)} 条记录")
    return filtered


def filter_by_test_item(df: pd.DataFrame, test_item: str) -> pd.DataFrame:
    """
    按检验项目筛选数据

    Args:
        df: 原始 DataFrame
        test_item: 检验项目代码

    Returns:
        筛选后的 DataFrame
    """
    if "test_item" not in df.columns:
        raise ValueError("DataFrame 中没有 test_item 列")

    test_item = str(test_item).strip()
    filtered = df[df["test_item"] == test_item].copy()

    logger.info(f"检验项目 {test_item} 筛选结果: {len(filtered)} 条记录")
    return filtered


def filter_by_instrument_and_item(
    df: pd.DataFrame,
    instrument_id: str,
    test_item: str
) -> pd.DataFrame:
    """
    按仪器编号和检验项目组合筛选数据

    Args:
        df: 原始 DataFrame
        instrument_id: 仪器编号
        test_item: 检验项目代码

    Returns:
        筛选后的 DataFrame
    """
    instrument_id = str(instrument_id).strip()
    test_item = str(test_item).strip()

    filtered = df[
        (df["instrument_id"] == instrument_id) &
        (df["test_item"] == test_item)
    ].copy()

    logger.info(f"仪器 {instrument_id} × 项目 {test_item} 筛选结果: {len(filtered)} 条记录")
    return filtered


def get_baseline_stats(df: pd.DataFrame) -> Tuple[float, float]:
    """
    计算基线均值和标准差（用于确定控制图参数）

    Args:
        df: 筛选后的 DataFrame（单仪器 × 单项目）

    Returns:
        (mean, std) 元组
    """
    if "result_value" not in df.columns:
        raise ValueError("DataFrame 中没有 result_value 列")

    values = df["result_value"].values
    mean = float(values.mean())
    std = float(values.std())

    if std == 0:
        logger.warning("标准差为 0，数据可能无变化")
        std = 1e-10  # 避免除零

    return mean, std


def to_instrument_results(df: pd.DataFrame) -> List[InstrumentResult]:
    """
    将 DataFrame 转换为 InstrumentResult 对象列表

    Args:
        df: 标准化后的 DataFrame

    Returns:
        InstrumentResult 对象列表
    """
    results = []
    for _, row in df.iterrows():
        result = InstrumentResult(
            instrument_id=str(row["instrument_id"]),
            test_item=str(row["test_item"]),
            result_value=float(row["result_value"]),
            timestamp=row["timestamp"],
            unit=str(row.get("unit", "")) if pd.notna(row.get("unit")) else None,
        )
        results.append(result)
    return results