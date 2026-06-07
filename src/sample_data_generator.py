"""
示例数据生成器 - 用于生成模拟 LIS 仪器质控数据

功能：
- generate_normal_baseline: 生成正态分布正常值（模拟仪器基线）
- inject_drift: 在指定位置注入均值漂移（模拟仪器漂移事件）
- generate_sample_dataset: 生成完整示例数据集
"""
import csv
import random
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Tuple

# 仪器配置
INSTRUMENTS = ['BIOCHEM-01', 'IMMUNITY-01', 'HEMATOLOGY-01']
TEST_ITEMS = {
    'BIOCHEM-01': [('GLU', '血糖', 5.5, 0.5), ('CREA', '肌酐', 85.0, 10.0), ('ALT', '谷丙转氨酶', 25.0, 5.0)],
    'IMMUNITY-01': [('TSH', '促甲状腺激素', 2.5, 0.8), ('FT4', '游离甲状腺素', 15.0, 2.0)],
    'HEMATOLOGY-01': [('WBC', '白细胞', 6.5, 1.0), ('RBC', '红细胞', 4.8, 0.3), ('PLT', '血小板', 200.0, 30.0)]
}


def generate_normal_baseline(
    instrument_id: str,
    test_item: str,
    target_mean: float,
    target_std: float,
    n: int = 200,
    start_time: Optional[datetime] = None,
    interval_hours: int = 4
) -> list[dict]:
    """
    生成正态分布的正常基线数据

    Args:
        instrument_id: 仪器编号
        test_item: 检验项目代码
        target_mean: 目标均值（基线）
        target_std: 目标标准差
        n: 数据点数量
        start_time: 起始时间（默认当前时间往前推）
        interval_hours: 采样间隔（小时）

    Returns:
        包含时间戳和结果值的字典列表
    """
    if start_time is None:
        # 默认从30天前开始
        start_time = datetime.now() - timedelta(days=30)

    random.seed(42)  # 固定随机种子确保可复现

    data = []
    current_time = start_time

    for i in range(n):
        # 生成带轻微自相关的正态分布值（模拟真实仪器波动）
        if i == 0:
            value = random.gauss(target_mean, target_std)
        else:
            # 添加少量 autocorrelation (AR(1) with small coefficient)
            prev = data[i-1]['result_value']
            value = prev * 0.1 + random.gauss(target_mean * 0.9, target_std * 0.9)

        # 确保值在合理范围内（正态分布均值 ± 4倍标准差）
        value = max(target_mean - 4 * target_std, min(target_mean + 4 * target_std, value))

        data.append({
            'instrument_id': instrument_id,
            'test_item': test_item,
            'result_value': round(value, 4),
            'timestamp': current_time.strftime('%Y-%m-%d %H:%M:%S'),
            'unit': get_unit_for_test_item(test_item)
        })

        current_time += timedelta(hours=interval_hours)

    return data


def get_unit_for_test_item(test_item: str) -> str:
    """获取检验项目的单位"""
    units = {
        'GLU': 'mmol/L', 'CREA': 'μmol/L', 'ALT': 'U/L',
        'TSH': 'mIU/L', 'FT4': 'pmol/L',
        'WBC': '×10⁹/L', 'RBC': '×10¹²/L', 'PLT': '×10⁹/L'
    }
    return units.get(test_item, '')


def inject_drift(
    data: list[dict],
    drift_start_idx: int,
    drift_magnitude: float,
    drift_duration: Optional[int] = None
) -> list[dict]:
    """
    在数据序列中注入漂移事件

    Args:
        data: 原始数据列表（字典）
        drift_start_idx: 漂移开始位置（索引）
        drift_magnitude: 漂移量（正数向上漂移，负数向下漂移）
        drift_duration: 漂移持续天数（默认None表示持续到数据末尾）

    Returns:
        注入漂移后的数据列表
    """
    if drift_start_idx >= len(data):
        raise ValueError(f"漂移起始位置 {drift_start_idx} 超出数据范围 {len(data)}")

    # 计算漂移斜率（每天的变化量）
    interval_hours = 4  # 假设采样间隔为4小时
    points_per_day = 24 // interval_hours
    daily_drift = drift_magnitude / points_per_day

    result = []
    for i, record in enumerate(data):
        new_record = record.copy()

        if i >= drift_start_idx:
            if drift_duration is None or i < drift_start_idx + drift_duration * points_per_day:
                # 渐进式漂移（每天增加一点）
                days_since_start = (i - drift_start_idx) / points_per_day
                injected_value = record['result_value'] + daily_drift * days_since_start
                new_record['result_value'] = round(injected_value, 4)

        result.append(new_record)

    return result


def generate_sample_dataset(output_dir: str = 'data') -> Tuple[str, str]:
    """
    生成完整示例数据集

    Args:
        output_dir: 输出目录

    Returns:
        (normal_csv_path, drift_csv_path) - 正常数据和注入漂移数据的文件路径
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    # 1. 生成正常基线数据
    normal_csv_path = output_path / 'sample_lis_data.csv'
    all_normal_data = []

    for instrument_id in INSTRUMENTS:
        test_item_configs = TEST_ITEMS[instrument_id]
        for test_item_code, test_item_name, target_mean, target_std in test_item_configs:
            data = generate_normal_baseline(
                instrument_id=instrument_id,
                test_item=test_item_code,
                target_mean=target_mean,
                target_std=target_std,
                n=200,
                interval_hours=4
            )
            all_normal_data.extend(data)

    # 按时间排序
    all_normal_data.sort(key=lambda x: x['timestamp'])

    # 写入正常数据 CSV
    with open(normal_csv_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=['instrument_id', 'test_item', 'result_value', 'timestamp', 'unit'])
        writer.writeheader()
        writer.writerows(all_normal_data)

    # 2. 生成注入漂移的数据
    drift_csv_path = output_path / 'sample_injected_drift.csv'

    # 为每台仪器选择不同的检验项目注入漂移
    drift_configs = [
        # BIOCHEM-01 的 GLU 在第150个点开始向上漂移
        ('BIOCHEM-01', 'GLU', 150, 1.5),
        # IMMUNITY-01 的 TSH 在第120个点开始向下漂移
        ('IMMUNITY-01', 'TSH', 120, -1.0),
        # HEMATOLOGY-01 的 PLT 在第100个点开始向上漂移
        ('HEMATOLOGY-01', 'PLT', 100, 50.0),
    ]

    # 复制正常数据
    drift_data = [d.copy() for d in all_normal_data]

    for instrument_id, test_item, drift_start, drift_magnitude in drift_configs:
        # 找到该仪器+检验项目的所有记录
        indices = [
            i for i, d in enumerate(drift_data)
            if d['instrument_id'] == instrument_id and d['test_item'] == test_item
        ]

        if indices:
            # 在指定位置注入漂移
            for idx in indices:
                if idx >= drift_start:
                    days_since_start = (idx - drift_start) / 6  # 6个点/天
                    drift_data[idx]['result_value'] = round(
                        drift_data[idx]['result_value'] + (drift_magnitude / 6) * days_since_start,
                        4
                    )

    # 按时间排序
    drift_data.sort(key=lambda x: x['timestamp'])

    # 写入漂移数据 CSV
    with open(drift_csv_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=['instrument_id', 'test_item', 'result_value', 'timestamp', 'unit'])
        writer.writeheader()
        writer.writerows(drift_data)

    return str(normal_csv_path), str(drift_csv_path)


if __name__ == '__main__':
    # 直接运行时生成示例数据
    normal_path, drift_path = generate_sample_dataset()
    print(f"正常基线数据已生成: {normal_path}")
    print(f"注入漂移数据已生成: {drift_path}")
    print(f"\n数据概览:")
    print(f"- 3台仪器 × 多个检验项目")
    print(f"- 每项目 200 条记录，时间跨度约 30 天")
    print(f"\n漂移事件:")
    print(f"- BIOCHEM-01/GLU: 第150点开始向上漂移 +1.5")
    print(f"- IMMUNITY-01/TSH: 第120点开始向下漂移 -1.0")
    print(f"- HEMATOLOGY-01/PLT: 第100点开始向上漂移 +50")