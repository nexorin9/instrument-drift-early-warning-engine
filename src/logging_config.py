"""
日志配置模块 - 统一日志配置，支持 --verbose 和 --quiet 参数控制日志级别
"""
import logging
import sys
from typing import Optional


# 日志格式模板
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# 日志颜色（用于控制台输出）
LOG_COLORS = {
    "DEBUG": "\033[36m",     # 青色
    "INFO": "\033[32m",      # 绿色
    "WARNING": "\033[33m",   # 黄色
    "ERROR": "\033[31m",     # 红色
    "CRITICAL": "\033[35m",  # 紫色
    "RESET": "\033[0m",      # 重置
}


class ColoredFormatter(logging.Formatter):
    """带颜色的日志格式化器"""

    def format(self, record):
        if record.levelname in LOG_COLORS:
            record.levelname = f"{LOG_COLORS[record.levelname]}{record.levelname}{LOG_COLORS['RESET']}"
        return super().format(record)


def setup_logging(verbose: bool = False, quiet: bool = False, log_file: Optional[str] = None) -> None:
    """
    配置日志级别和格式

    Args:
        verbose: 如果为 True，设置日志级别为 DEBUG
        quiet: 如果为 True，设置日志级别为 ERROR（只显示错误）
        log_file: 可选的日志文件路径，如果指定则同时写入文件
    """
    # 确定日志级别
    if quiet:
        level = logging.ERROR
    elif verbose:
        level = logging.DEBUG
    else:
        level = logging.INFO

    # 创建根日志记录器
    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    # 清除已有的处理器
    root_logger.handlers.clear()

    # 控制台处理器
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_formatter = ColoredFormatter(LOG_FORMAT, datefmt=LOG_DATE_FORMAT)
    console_handler.setFormatter(console_formatter)
    root_logger.addHandler(console_handler)

    # 文件处理器（可选）
    if log_file:
        file_handler = logging.FileHandler(log_file, mode="a", encoding="utf-8")
        file_handler.setLevel(level)
        file_formatter = logging.Formatter(LOG_FORMAT, datefmt=LOG_DATE_FORMAT)
        file_handler.setFormatter(file_formatter)
        root_logger.addHandler(file_handler)


def get_logger(name: str) -> logging.Logger:
    """
    获取指定名称的日志记录器

    Args:
        name: 日志记录器名称（通常使用 __name__）

    Returns:
        logging.Logger 实例
    """
    return logging.getLogger(name)


def log_operation(logger: logging.Logger, operation: str, details: str, level: str = "INFO") -> None:
    """
    记录操作日志的便捷方法

    Args:
        logger: 日志记录器
        operation: 操作名称
        details: 操作详情
        level: 日志级别（DEBUG/INFO/WARNING/ERROR）
    """
    msg = f"[{operation}] {details}"
    if level == "DEBUG":
        logger.debug(msg)
    elif level == "WARNING":
        logger.warning(msg)
    elif level == "ERROR":
        logger.error(msg)
    elif level == "CRITICAL":
        logger.critical(msg)
    else:
        logger.info(msg)