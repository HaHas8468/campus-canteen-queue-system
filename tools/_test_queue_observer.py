"""端到端测试 queue_observer.py 的核心逻辑（不涉及 input/CLI 渲染）。

模拟一个 60 分钟的观测会话：
  - 共 18 个顾客到达
  - 不同等待时间和服务时长
  - 包含 1 次撤销、1 次异常事件
  - 最后导出 Excel 并验证内容
"""
import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import os
import time
import json
from datetime import datetime, timedelta
from pathlib import Path

# 导入模块
sys.path.insert(0, str(Path(__file__).parent))
import queue_observer as qo

# 清理上一次测试遗留
SESSION_DIR = qo.SESSION_DIR
for f in SESSION_DIR.glob("test_*"):
    f.unlink()


# ============================================================
# 测试 1：基本流程
# ============================================================
print("=" * 60)
print("【测试 1】基本流程（到达 → 开始服务 → 离开）")
print("=" * 60)

s = qo.Session("test_basic")
s.start_time = datetime.now() - timedelta(seconds=5)
s._append_event(qo.Event(
    timestamp=s.start_time.isoformat(),
    event_type="session_start",
))

# 模拟 3 个人
ok, msg = s.cmd_arrive()
print(f"  to_arrive #1: ok={ok}, {msg}")
assert ok and len(s.people) == 1

ok, msg = s.cmd_arrive()
print(f"  to_arrive #2: ok={ok}, {msg}")
assert ok and len(s.people) == 2

# #1 开始服务
time.sleep(0.05)  # 让时间稍微推进
ok, msg = s.cmd_start_service(1)
print(f"  start_service #1: ok={ok}, {msg}")
assert ok and s.people[1].start_service_at is not None

# #1 离开
time.sleep(0.05)
ok, msg = s.cmd_leave(1)
print(f"  leave #1: ok={ok}, {msg}")
assert ok and s.people[1].leave_at is not None

# #2 离开（未显式开始服务 → 自动推断）
time.sleep(0.05)
ok, msg = s.cmd_leave(2)
print(f"  leave #2 (自动推断 start): ok={ok}, {msg}")
assert ok and s.people[2].start_service_at is not None
assert s.people[2].service_seconds is not None

print(f"  ✅ 基本流程通过")


# ============================================================
# 测试 2：错误处理
# ============================================================
print()
print("=" * 60)
print("【测试 2】错误处理（无效编号、重复操作等）")
print("=" * 60)

s2 = qo.Session("test_errors")
s2.start_time = datetime.now()
s2._append_event(qo.Event(
    timestamp=s2.start_time.isoformat(),
    event_type="session_start",
))

# 给不存在的编号开始服务
ok, msg = s2.cmd_start_service(99)
print(f"  start_service 不存在的 #99: ok={ok}, {msg}")
assert not ok

# 给不存在的编号离开
ok, msg = s2.cmd_leave(99)
print(f"  leave 不存在的 #99: ok={ok}, {msg}")
assert not ok

# 添加一个人后重复"开始服务"
s2.cmd_arrive()
s2.cmd_start_service(1)
ok, msg = s2.cmd_start_service(1)
print(f"  重复 start_service #1: ok={ok}, {msg}")
assert not ok

# 离开后再次"离开"
s2.cmd_leave(1)
ok, msg = s2.cmd_leave(1)
print(f"  重复 leave #1: ok={ok}, {msg}")
assert not ok

print(f"  ✅ 错误处理通过")


# ============================================================
# 测试 3：撤销机制
# ============================================================
print()
print("=" * 60)
print("【测试 3】撤销机制")
print("=" * 60)

s3 = qo.Session("test_undo")
s3.start_time = datetime.now()
s3._append_event(qo.Event(
    timestamp=s3.start_time.isoformat(),
    event_type="session_start",
))

s3.cmd_arrive()
s3.cmd_arrive()
assert s3.next_id == 3
assert len(s3.people) == 2

# 撤销最后一次到达
ok, msg = s3.cmd_undo()
print(f"  撤销最后到达: ok={ok}, {msg}")
assert ok and s3.next_id == 2 and len(s3.people) == 1

# 再撤销
ok, msg = s3.cmd_undo()
print(f"  再次撤销: ok={ok}, {msg}")
assert ok and s3.next_id == 1 and len(s3.people) == 0

# 没什么可撤销了
ok, msg = s3.cmd_undo()
print(f"  无可撤销: ok={ok}, {msg}")
assert not ok

# 复杂撤销：到达 → 开始服务 → 撤销 → 该人应该回到"等待"
s3.cmd_arrive()
s3.cmd_start_service(s3.next_id - 1)
pid = s3.next_id - 1
assert s3.people[pid].start_service_at is not None
s3.cmd_undo()
assert s3.people[pid].start_service_at is None
print(f"  撤销开始服务后状态回退 ✓")

print(f"  ✅ 撤销机制通过")


# ============================================================
# 测试 4：异常事件
# ============================================================
print()
print("=" * 60)
print("【测试 4】异常事件记录")
print("=" * 60)

s4 = qo.Session("test_anomaly")
s4.start_time = datetime.now()
s4._append_event(qo.Event(
    timestamp=s4.start_time.isoformat(),
    event_type="session_start",
))

ok, msg = s4.cmd_anomaly("窗口暂停补菜约 45 秒")
print(f"  添加异常: ok={ok}, {msg}")
assert ok

anomaly_events = [e for e in s4.events if e.event_type == "anomaly"]
assert len(anomaly_events) == 1
assert anomaly_events[0].note == "窗口暂停补菜约 45 秒"

print(f"  ✅ 异常事件通过")


# ============================================================
# 测试 5：模拟完整 60 分钟会话 + Excel 导出
# ============================================================
print()
print("=" * 60)
print("【测试 5】完整会话模拟 + Excel 导出")
print("=" * 60)

import random
random.seed(42)

# 创建一个会话，但人为操纵时间戳来模拟 60 分钟的事件
s5 = qo.Session("test_full_60min")
T0 = datetime.now() - timedelta(minutes=60)  # 假装观测在 1 小时前开始
s5.start_time = T0
s5._append_event(qo.Event(
    timestamp=T0.isoformat(),
    event_type="session_start",
))

# 直接构造 Person，不通过 cmd_* (因为时间戳要手工指定)
def add_person(pid: int, arrive_offset: float, service_start_offset: float, service_duration: float):
    """所有 offset 为相对 T0 的秒数"""
    arrive = T0 + timedelta(seconds=arrive_offset)
    start = T0 + timedelta(seconds=service_start_offset)
    leave = T0 + timedelta(seconds=service_start_offset + service_duration)
    p = qo.Person(id=pid, arrive_at=arrive, start_service_at=start, leave_at=leave)
    s5.people[pid] = p
    s5.events.append(qo.Event(timestamp=arrive.isoformat(), event_type="arrive", person_id=pid))
    s5.events.append(qo.Event(timestamp=start.isoformat(), event_type="start_service", person_id=pid))
    s5.events.append(qo.Event(timestamp=leave.isoformat(), event_type="leave", person_id=pid))

# 模拟参数：λ ≈ 1.5 人/分钟（90 人/小时），平均服务时间 ≈ 35 秒（μ ≈ 1.7 人/分）
# ρ ≈ 0.88 （稳态但繁忙）
n_people = 90
arrival_times = sorted([random.uniform(0, 3600) for _ in range(n_people)])
# FIFO 服务：服务开始 = max(到达时刻, 上一人离开时刻)
last_leave = 0.0
for i, a in enumerate(arrival_times):
    pid = i + 1
    service_duration = random.expovariate(1 / 35)  # 指数分布，均值 35s
    service_start = max(a, last_leave)
    add_person(pid, a, service_start, service_duration)  # 传 duration 而非绝对时刻
    last_leave = service_start + service_duration

s5.next_id = n_people + 1

# 增加 2 个异常
s5.events.append(qo.Event(
    timestamp=(T0 + timedelta(seconds=900)).isoformat(),
    event_type="anomaly",
    note="窗口暂停补菜约 45 秒"
))
s5.events.append(qo.Event(
    timestamp=(T0 + timedelta(seconds=2400)).isoformat(),
    event_type="anomaly",
    note="某顾客微信支付重试 3 次"
))

print(f"  模拟数据: {n_people} 人，时长 60 分钟")
print(f"  λ̂ = {s5.current_lambda_per_min():.3f} 人/分钟")
print(f"  Ê[S] = {s5.current_mean_service():.2f} 秒")
print(f"  ρ̂ = {s5.current_rho():.3f}")
print(f"  有效服务样本: {len(s5.left_with_service())}")

# 测试 Excel 导出
print()
print("  导出 Excel...")
output_path = qo.export_to_excel(s5)
print(f"  ✓ 导出到: {output_path}")

# 验证 Excel 内容
from openpyxl import load_workbook
wb_check = load_workbook(output_path)
ws1 = wb_check["表1_到达数据"]
ws2 = wb_check["表2_服务耗时"]

# 表 1：到达数据应该被填上
filled_minutes = sum(1 for r in range(5, 65) if ws1.cell(row=r, column=2).value is not None)
print(f"  表1 已填行数: {filled_minutes} / 60")
assert filled_minutes == 60, "表1 应该填满 60 行"

# 表 1：累计到达应该等于 n_people
total_arrived = sum(ws1.cell(row=r, column=2).value or 0 for r in range(5, 65))
print(f"  表1 累计到达: {total_arrived}（应 = {n_people}）")
assert total_arrived == n_people, f"累计到达不匹配: {total_arrived} != {n_people}"

# 表 2：服务样本应该填了 50 条（抽样后）
filled_samples = sum(1 for r in range(5, 55) if ws2.cell(row=r, column=3).value is not None)
print(f"  表2 已填服务样本: {filled_samples}")
assert filled_samples == 50, f"应抽样 50 条，实际 {filled_samples}"

# 检查一条样本数据
sample = ws2.cell(row=5, column=3).value, ws2.cell(row=5, column=4).value
print(f"  表2 第1条样本: 抵达 {sample[0]}, 离开 {sample[1]}")
assert sample[0] is not None and sample[1] is not None

print(f"  ✅ Excel 导出通过")


# ============================================================
# 测试 6：JSONL 持久化与重放恢复
# ============================================================
print()
print("=" * 60)
print("【测试 6】崩溃恢复（重放 JSONL）")
print("=" * 60)

# 复用 test_basic 的事件流来重放
events_file = SESSION_DIR / "test_basic_events.jsonl"
assert events_file.exists()

restored = qo.replay_session(events_file)
print(f"  原会话事件数: 多个")
print(f"  恢复后 people: {len(restored.people)}")
print(f"  恢复后 next_id: {restored.next_id}")
assert len(restored.people) == 2
assert restored.next_id == 3
assert restored.people[1].leave_at is not None
assert restored.people[2].leave_at is not None
print(f"  ✅ 崩溃恢复通过")


# ============================================================
# 总结
# ============================================================
print()
print("=" * 60)
print(f"🎉 全部 6 项测试通过")
print("=" * 60)
print()
print(f"测试产物文件：")
for f in SESSION_DIR.glob("test_*"):
    print(f"  {f.name}")
print()
print(f"生成的 Excel 文件：")
for f in (Path(__file__).parent).glob("排队观测数据表_test_*.xlsx"):
    print(f"  {f.name}")
