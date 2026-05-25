"""修复 Excel 表格：
1. 表1：重新按整分钟 11:39-12:39 分桶 + 重写时间标签
2. 表2：重写「2分钟区间」列标签为 11:39-12:39
3. 表3：自动填可推断字段

注：观测实际从 11:38:54 起，向上取整到 11:39:00 作为分桶起点。
    11:38:54-11:39:00 这 6 秒内的事件（#1, #2 到达）并入第一个桶（11:39-11:40）。
"""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import json
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from openpyxl import load_workbook

ROOT = Path(__file__).parent
EVENTS_FILE = ROOT / "observation_data" / "20260522_113854_events.jsonl"
EXCEL_FILE = ROOT / "排队观测数据表_20260522_113854.xlsx"

# ---------- 重新分桶起点 ----------
# 观测开始 11:38:54，向上取整到 11:39:00
BUCKET_START = datetime(2026, 5, 22, 11, 39, 0)

# ---------- 读取事件 ----------
events = []
with open(EVENTS_FILE, encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        events.append(json.loads(line))

# 标记被撤销的事件
undone = set()
for ev in events:
    if ev["event_type"] == "undo" and ev.get("note"):
        undone.add(ev["note"][len("undo:"):])

# 重建 people（用 dict 存储每个人的三个时刻）
people = {}
for ev in events:
    et = ev["event_type"]
    if et in ("undo", "session_start", "session_end", "anomaly"):
        continue
    key = f"{et}@{ev['timestamp']}"
    if key in undone:
        continue
    pid = ev["person_id"]
    if pid not in people:
        people[pid] = {}
    people[pid][et] = datetime.fromisoformat(ev["timestamp"])

print(f"事件总数: {len(events)}")
print(f"撤销标记: {len(undone)}")
print(f"重建 People: {len(people)}")

# ---------- 打开 Excel ----------
wb = load_workbook(EXCEL_FILE)

# ============================================================
# 修复表 1：重新分桶 + 重写时间标签
# ============================================================
print()
print("=" * 60)
print("【修复表 1】重新分桶并写入时间标签")
print("=" * 60)

ws1 = wb["表1_到达数据"]

# 重新分桶：每分钟到达人数
minute_arrivals = [0] * 60
for pid, ev_map in people.items():
    if "arrive" not in ev_map:
        continue
    t = ev_map["arrive"]
    offset_sec = (t - BUCKET_START).total_seconds()
    if offset_sec < 0:
        # 11:38:54 ~ 11:39:00 的事件并入桶 0
        offset_sec = 0
    minute_idx = int(offset_sec // 60)
    if 0 <= minute_idx < 60:
        minute_arrivals[minute_idx] += 1

# 每分钟末队长（在 bucket_end 时刻还在排队/正在服务的人数）
minute_end_queue_lens = [0] * 60
for m in range(60):
    bucket_end = BUCKET_START + timedelta(minutes=m + 1)
    cnt = 0
    for pid, ev_map in people.items():
        if "arrive" not in ev_map:
            continue
        if ev_map["arrive"] <= bucket_end:
            leave_t = ev_map.get("leave")
            if not leave_t or leave_t > bucket_end:
                cnt += 1
    minute_end_queue_lens[m] = cnt

# 重写时间标签 + 数据
for i in range(60):
    t1 = BUCKET_START + timedelta(minutes=i)
    t2 = BUCKET_START + timedelta(minutes=i + 1)
    label = f"{t1.strftime('%H:%M')}-{t2.strftime('%H:%M')}"
    ws1.cell(row=5 + i, column=1, value=label)
    ws1.cell(row=5 + i, column=2, value=minute_arrivals[i])
    ws1.cell(row=5 + i, column=3, value=minute_end_queue_lens[i])

print(f"  时间区间: {BUCKET_START.strftime('%H:%M')} - {(BUCKET_START + timedelta(minutes=60)).strftime('%H:%M')}")
print(f"  总到达人数: {sum(minute_arrivals)}")
print(f"  最大单分钟到达: {max(minute_arrivals)}")
print(f"  最大单分钟末队长: {max(minute_end_queue_lens)}")

# ============================================================
# 修复表 2：重写「2 分钟区间」列标签
# ============================================================
print()
print("=" * 60)
print("【修复表 2】重写「2分钟区间」列标签")
print("=" * 60)

ws2 = wb["表2_服务耗时"]
for i in range(30):
    t1 = BUCKET_START + timedelta(minutes=i * 2)
    t2 = BUCKET_START + timedelta(minutes=i * 2 + 2)
    label = f"{t1.strftime('%H:%M')}-{t2.strftime('%H:%M')}"
    ws2.cell(row=5 + i, column=2, value=label)

print(f"  已重写前 30 行的「2分钟区间」标签（第 31-50 行为补抽，保持空白）")

# ============================================================
# 修复表 3：自动填可推断字段
# ============================================================
print()
print("=" * 60)
print("【修复表 3】自动填可推断字段")
print("=" * 60)

ws3 = wb["表3_观测元数据"]
WEEKDAY_CN = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]

session_date = BUCKET_START.date()
weekday = WEEKDAY_CN[BUCKET_START.weekday()]

# 一、基本信息
# Row 4: 观测日期（已填）
ws3.cell(row=4, column=2, value=session_date.strftime("%Y-%m-%d"))
# Row 5: 星期几
ws3.cell(row=5, column=2, value=weekday)

# 三、窗口配置
# Row 18: 服务台数量
ws3.cell(row=18, column=2, value="1（单窗口 M/M/1 系统）")

print(f"  观测日期: {session_date}（{weekday}）")
print(f"  服务台数量: 1（已确认为单窗口）")

# ---------- 保存 ----------
wb.save(EXCEL_FILE)
print()
print(f"✅ 已保存: {EXCEL_FILE}")
