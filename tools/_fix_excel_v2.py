"""二次修复：
1. 修复表 A 的泊松公式（POISSON.DIST → 底层公式 EXP/POWER/FACT）
2. 修复表 2 序号 31-50 的「所属 2 分钟区间」列（根据抵达时刻反推）
"""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

from datetime import datetime, timedelta, time
from pathlib import Path
from openpyxl import load_workbook

EXCEL_FILE = Path(__file__).parent / "排队观测数据表_20260522_113854.xlsx"
BUCKET_START_DATE = datetime(2026, 5, 22, 11, 39, 0)  # 与表 1 对齐起点

wb = load_workbook(EXCEL_FILE)

# ============================================================
# 修复 1: 表 A 泊松公式
# ============================================================
print("=" * 60)
print("【修复 1】表 A 泊松公式 → 底层公式")
print("=" * 60)

ws_dist = wb["分布检验辅助"]
# k = 0..15 对应 row 6..21
for k in range(16):
    row = 6 + k
    # 新公式：使用 EXP / POWER / FACT 替代 POISSON.DIST
    new_formula = (
        f'=IF(\'自动汇总\'!B7<>"",'
        f'EXP(-\'自动汇总\'!B7)*POWER(\'自动汇总\'!B7,A{row})/FACT(A{row})*60,'
        f'"")'
    )
    ws_dist.cell(row=row, column=3, value=new_formula)
    if k < 3:
        print(f"  Row {row} (k={k}): {new_formula}")
print(f"  ✓ 已修复 16 行（k=0 ~ 15）")

# ============================================================
# 修复 2: 表 2 序号 31-50 的「2分钟区间」列
# ============================================================
print()
print("=" * 60)
print("【修复 2】表 2 序号 31-50 区间标签（按抵达时刻反推）")
print("=" * 60)

ws2 = wb["表2_服务耗时"]

def time_to_datetime(t):
    """把 '12:14:47' 字符串或 datetime.time 对象转成 datetime（统一日期）"""
    if isinstance(t, str):
        h, m, s = t.split(":")
        return datetime(2026, 5, 22, int(h), int(m), int(s))
    elif isinstance(t, time):
        return datetime(2026, 5, 22, t.hour, t.minute, t.second)
    elif isinstance(t, datetime):
        return t
    return None

def get_2min_bin_label(arrive_dt):
    """根据抵达时刻，返回所属 2 分钟区间标签（以 11:39 为起点）"""
    offset_sec = (arrive_dt - BUCKET_START_DATE).total_seconds()
    if offset_sec < 0:
        offset_sec = 0
    bin_idx = int(offset_sec // 120)  # 2 分钟 = 120 秒
    t1 = BUCKET_START_DATE + timedelta(minutes=bin_idx * 2)
    t2 = BUCKET_START_DATE + timedelta(minutes=bin_idx * 2 + 2)
    return f"{t1.strftime('%H:%M')}-{t2.strftime('%H:%M')}"

# 序号 31-50 对应 row 35-54
filled = 0
for r in range(35, 55):
    seq = ws2.cell(r, 1).value
    arrive_val = ws2.cell(r, 3).value
    if arrive_val is None:
        continue
    arrive_dt = time_to_datetime(arrive_val)
    if arrive_dt is None:
        continue
    label = get_2min_bin_label(arrive_dt)
    ws2.cell(r, 2, value=label)
    filled += 1
    if filled <= 3 or filled >= 18:
        print(f"  序号 {seq:>3d}: 抵达 {arrive_val} → 区间 {label}")

print(f"  ✓ 共填充 {filled} 行")

wb.save(EXCEL_FILE)
print()
print(f"✅ 已保存: {EXCEL_FILE}")
