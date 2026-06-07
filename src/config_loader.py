"""
配置文件加载器 - 支持 YAML 配置文件定义每种检验项目的控制限参数
"""
import os
import logging
from typing import Optional, Dict, Any

import yaml

from .data_models import ControlChartConfig, SPCMethod

logger = logging.getLogger(__name__)

# 默认配置路径
DEFAULT_CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.dirname(__file__)),
    "config.yaml"
)


def load_config(config_path: Optional[str] = None) -> Dict[str, Any]:
    """
    加载 YAML 配置文件

    Args:
        config_path: 配置文件路径，默认为 config.yaml

    Returns:
        配置字典

    Raises:
        FileNotFoundError: 配置文件不存在
        yaml.YAMLError: YAML 格式错误
    """
    if config_path is None:
        config_path = DEFAULT_CONFIG_PATH

    if not os.path.exists(config_path):
        raise FileNotFoundError(f"配置文件不存在: {config_path}")

    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    logger.info(f"成功加载配置文件: {config_path}")
    return config


def get_default_config_for_test_item(
    test_item: str,
    config_dict: Optional[Dict[str, Any]] = None
) -> ControlChartConfig:
    """
    根据检验项目代码返回默认控制限参数

    Args:
        test_item: 检验项目代码（如 GLU、TSH、WBC 等）
        config_dict: 配置字典（可选，不提供则自动加载默认配置）

    Returns:
        ControlChartConfig 控制图配置

    Note:
        如果配置文件中未定义该检验项目，返回默认配置（基于标准正态分布）
    """
    if config_dict is None:
        try:
            config_dict = load_config()
        except Exception as e:
            logger.warning(f"加载配置文件失败，使用默认配置: {e}")
            return _get_fallback_config()

    # 获取默认配置
    default_cfg = config_dict.get("default", {})
    test_items_cfg = config_dict.get("test_items", {})

    # 尝试匹配检验项目（不区分大小写）
    test_item_upper = test_item.upper()
    matched_key = None

    for key in test_items_cfg.keys():
        if key.upper() == test_item_upper:
            matched_key = key
            break

    if matched_key:
        item_cfg = test_items_cfg[matched_key]
        return ControlChartConfig(
            target_mean=item_cfg.get("target_mean", default_cfg.get("target_mean", 0.0)),
            target_std=item_cfg.get("target_std", default_cfg.get("target_std", 1.0)),
            k=item_cfg.get("k", default_cfg.get("k", 0.5)),
            h=item_cfg.get("h", default_cfg.get("h", 5.0)),
            lambda_=item_cfg.get("lambda", default_cfg.get("lambda", 0.2)),
            L=item_cfg.get("L", default_cfg.get("L", 3.0)),
            method=_parse_method(item_cfg.get("method", default_cfg.get("method", "auto"))),
        )

    # 未找到匹配，使用默认配置
    logger.debug(f"未找到检验项目 {test_item} 的配置，使用默认配置")
    return ControlChartConfig(
        target_mean=default_cfg.get("target_mean", 0.0),
        target_std=default_cfg.get("target_std", 1.0),
        k=default_cfg.get("k", 0.5),
        h=default_cfg.get("h", 5.0),
        lambda_=default_cfg.get("lambda", 0.2),
        L=default_cfg.get("L", 3.0),
        method=_parse_method(default_cfg.get("method", "auto")),
    )


def get_instrument_config(
    instrument_id: str,
    config_dict: Optional[Dict[str, Any]] = None
) -> Optional[Dict[str, Any]]:
    """
    获取仪器特定配置

    Args:
        instrument_id: 仪器编号
        config_dict: 配置字典（可选）

    Returns:
        仪器配置字典，如果未找到返回 None
    """
    if config_dict is None:
        try:
            config_dict = load_config()
        except Exception:
            return None

    instruments_cfg = config_dict.get("instruments", {})

    # 尝试匹配仪器编号（不区分大小写）
    instrument_upper = instrument_id.upper()
    matched_key = None

    for key in instruments_cfg.keys():
        if key.upper() == instrument_upper:
            matched_key = key
            break

    if matched_key:
        return instruments_cfg[matched_key]

    return None


def get_test_item_info(
    test_item: str,
    config_dict: Optional[Dict[str, Any]] = None
) -> Optional[Dict[str, Any]]:
    """
    获取检验项目的详细信息（名称、单位、参考范围等）

    Args:
        test_item: 检验项目代码
        config_dict: 配置字典（可选）

    Returns:
        检验项目信息字典，如果未找到返回 None
    """
    if config_dict is None:
        try:
            config_dict = load_config()
        except Exception:
            return None

    test_items_cfg = config_dict.get("test_items", {})

    # 尝试匹配检验项目（不区分大小写）
    test_item_upper = test_item.upper()
    matched_key = None

    for key in test_items_cfg.keys():
        if key.upper() == test_item_upper:
            matched_key = key
            break

    if matched_key:
        return test_items_cfg[matched_key]

    return None


def _parse_method(method_str: str) -> SPCMethod:
    """
    解析方法字符串为 SPCMethod 枚举

    Args:
        method_str: 方法字符串（cusum/ewma/auto）

    Returns:
        SPCMethod 枚举值
    """
    method_str = method_str.lower().strip()
    if method_str == "cusum":
        return SPCMethod.CUSUM
    elif method_str == "ewma":
        return SPCMethod.EWMA
    else:
        return SPCMethod.AUTO


def _get_fallback_config() -> ControlChartConfig:
    """
    获取备用配置（当配置文件加载失败时使用）

    Returns:
        基于标准正态分布的 ControlChartConfig
    """
    return ControlChartConfig(
        target_mean=0.0,
        target_std=1.0,
        k=0.5,
        h=5.0,
        lambda_=0.2,
        L=3.0,
        method=SPCMethod.AUTO,
    )


def validate_config(config_dict: Dict[str, Any]) -> bool:
    """
    验证配置文件格式是否正确

    Args:
        config_dict: 配置字典

    Returns:
        True 表示格式正确，False 表示格式错误
    """
    required_keys = ["default", "test_items"]
    for key in required_keys:
        if key not in config_dict:
            logger.error(f"配置文件缺少必需键: {key}")
            return False

    default_cfg = config_dict["default"]
    required_defaults = ["target_mean", "target_std", "k", "h", "lambda", "L"]
    for key in required_defaults:
        if key not in default_cfg:
            logger.error(f"默认配置缺少必需键: {key}")
            return False

    return True


def get_all_test_items(config_dict: Optional[Dict[str, Any]] = None) -> list:
    """
    获取所有已配置的检验项目代码列表

    Args:
        config_dict: 配置字典（可选）

    Returns:
        检验项目代码列表
    """
    if config_dict is None:
        try:
            config_dict = load_config()
        except Exception:
            return []

    test_items_cfg = config_dict.get("test_items", {})
    return list(test_items_cfg.keys())


def get_test_items_by_category(
    category: str,
    config_dict: Optional[Dict[str, Any]] = None
) -> list:
    """
    按类别获取检验项目代码列表

    Args:
        category: 类别名称（如 BIOCHEM、IMMUNITY、HEMATOLOGY 等）
        config_dict: 配置字典（可选）

    Returns:
        该类别下的检验项目代码列表
    """
    if config_dict is None:
        try:
            config_dict = load_config()
        except Exception:
            return []

    test_items_cfg = config_dict.get("test_items", {})
    category_upper = category.upper()

    result = []
    for key, cfg in test_items_cfg.items():
        if cfg.get("category", "").upper() == category_upper:
            result.append(key)

    return result


# 导出常用类别常量
TEST_ITEM_CATEGORIES = {
    "BIOCHEM": "生化检验",
    "IMMUNITY": "免疫检验",
    "HEMATOLOGY": "血液学检验",
    "COAGULATION": "凝血功能检验",
}