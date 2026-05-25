"""分析 20260522_113854 真实观测数据。"""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import json
from datetime import datetime, timedelta
from pathlib import Path
from collections import Counter
import statistics

DATA_DIR = Path(__file__).parent / "observation_data"
EVENTS_FILE = DATA_DIR / "20260522_113854_events.jsonl"

# ---------- 读取事件流 ----------
events = []
with open(EVENTS_FILE, encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        events.append(json.loads(line))

print(f"读取事件: {len(events)}")

# ---------- 重建状态 ----------
people = {}  # id -> dict
session_start = None
session_end = None
anomalies = []
undone_targets = set()

# 标记被撤销的事件
for ev in events:
    if ev["event_type"] == "undo" and ev.get("note"):
        # note 格式: undo:<type>@<timestamp>
        target = ev["note"][len("undo:"):]
        undone_targets.add(target)

for ev in events:
    t = datetime.fromisoformat(ev["timestamp"])
    et = ev["event_type"]
    if et == "session_start":
        session_start = t
    elif et == "session_end":
        session_end = t
    elif et == "anomaly":
        anomalies.append((t, ev.get("note", "")))
    elif et == "undo":
        pass
    else:
        target_key = f"{et}@{ev['timestamp']}"
        if target_key in undone_targets:
            continue
        pid = ev["person_id"]
        if pid not in people:
            people[pid] = {}
        people[pid][et] = t

# ---------- 基本汇总 ----------
print()
print("=" * 70)
print("【1】会话基本信息")
print("=" * 70)
print(f"  开始: {session_start}")
print(f"  结束: {session_end}")
duration = session_end - session_start
print(f"  时长: {int(duration.total_seconds() // 60)} 分 {int(duration.total_seconds() % 60)} 秒")
print(f"  总人数（出现过的编号）: {len(people)}")
print(f"  异常事件: {len(anomalies)} 个")

# ---------- 完整性 ----------
arrived_only = []
serving_only = []
all_done = []
incomplete = []

for pid, ev_map in people.items():
    has_arrive = "arrive" in ev_map
    has_start = "start_service" in ev_map
    has_leave = "leave" in ev_map
    if has_arrive and has_start and has_leave:
        all_done.append(pid)
    elif has_arrive and has_start and not has_leave:
        serving_only.append(pid)
    elif has_arrive and not has_start and not has_leave:
        arrived_only.append(pid)
    else:
        incomplete.append((pid, ev_map))

print()
print(f"  完整记录 (到达+服务+离开): {len(all_done)}")
print(f"  仅到达 (未开始服务): {len(arrived_only)} {arrived_only[:10] if arrived_only else ''}")
print(f"  服务中未离开: {len(serving_only)} {serving_only[:10] if serving_only else ''}")
print(f"  其他缺失模式: {len(incomplete)}")
for pid, m in incomplete[:5]:
    print(f"    #{pid}: {list(m.keys())}")

# ---------- 核心统计 ----------
print()
print("=" * 70)
print("【2】排队论核心参数")
print("=" * 70)

# λ: 总到达数 / 60 分钟
total_arrived = len(people)
duration_min = duration.total_seconds() / 60
lambda_per_min = total_arrived / duration_min
lambda_per_sec = lambda_per_min / 60
print(f"  总到达人数: {total_arrived}")
print(f"  观测时长: {duration_min:.2f} 分钟")
print(f"  λ̂ = {lambda_per_min:.3f} 人/分钟 = {lambda_per_sec:.5f} 人/秒")

# μ: 1 / 平均服务时间（仅用完整记录）
service_times = []
wait_times = []
total_times = []
for pid in all_done:
    p = people[pid]
    s = (p["start_service"] - p["arrive"]).total_seconds()
    sv = (p["leave"] - p["start_service"]).total_seconds()
    tot = (p["leave"] - p["arrive"]).total_seconds()
    wait_times.append(s)
    service_times.append(sv)
    total_times.append(tot)

n = len(service_times)
mean_serv = sum(service_times) / n
mu_per_sec = 1 / mean_serv
mu_per_min = mu_per_sec * 60
rho = lambda_per_sec / mu_per_sec

print(f"  服务样本数: {n}")
print(f"  平均服务时间 Ê[S] = {mean_serv:.2f} 秒")
print(f"  服务标准差: {statistics.stdev(service_times):.2f} 秒")
print(f"  μ̂ = {mu_per_sec:.5f} 人/秒 = {mu_per_min:.3f} 人/分钟")
print(f"  ρ̂ = λ/μ = {rho:.4f}")

if rho < 1:
    L = rho / (1 - rho)
    Lq = rho ** 2 / (1 - rho)
    W = L / lambda_per_sec
    Wq = Lq / lambda_per_sec
    print(f"  ✓ 稳态成立")
    print(f"  理论 L = {L:.3f}, Lq = {Lq:.3f}")
    print(f"  理论 W = {W:.2f}s = {W/60:.2f}min, Wq = {Wq:.2f}s = {Wq/60:.2f}min")
else:
    print(f"  ⚠ ρ ≥ 1: 系统非稳态，M/M/1 公式失效")
    print(f"    （但你的实际观测数据本身就反映了这种拥堵）")

# ---------- 实际等待时间 / 总时间 ----------
print()
print("=" * 70)
print("【3】实际观测的等待与逗留时间")
print("=" * 70)
print(f"  等待时间 (秒): 平均 {statistics.mean(wait_times):.1f}, 中位数 {statistics.median(wait_times):.1f}, "
      f"最小 {min(wait_times):.0f}, 最大 {max(wait_times):.0f}")
print(f"  服务时间 (秒): 平均 {statistics.mean(service_times):.1f}, 中位数 {statistics.median(service_times):.1f}, "
      f"最小 {min(service_times):.0f}, 最大 {max(service_times):.0f}")
print(f"  逗留时间 (秒): 平均 {statistics.mean(total_times):.1f}, 中位数 {statistics.median(total_times):.1f}, "
      f"最小 {min(total_times):.0f}, 最大 {max(total_times):.0f}")

# 等待时间分布
wait_buckets = Counter()
for w in wait_times:
    if w < 30: wait_buckets["00:00-00:30"] += 1
    elif w < 60: wait_buckets["00:30-01:00"] += 1
    elif w < 120: wait_buckets["01:00-02:00"] += 1
    elif w < 180: wait_buckets["02:00-03:00"] += 1
    elif w < 300: wait_buckets["03:00-05:00"] += 1
    else: wait_buckets["05:00+"] += 1
print(f"\n  等待时间分布:")
for k in ["00:00-00:30", "00:30-01:00", "01:00-02:00", "02:00-03:00", "03:00-05:00", "05:00+"]:
    cnt = wait_buckets[k]
    pct = cnt / n * 100
    bar = "█" * int(pct / 2)
    print(f"    {k}: {cnt:>3d}  ({pct:>4.1f}%) {bar}")

# 5 分钟满意度阈值
wait_under_5min = sum(1 for w in wait_times if w <= 300)
print(f"\n  📊 满意度阈值 (等待 ≤ 5 分钟): {wait_under_5min}/{n} = {wait_under_5min/n*100:.1f}%")

# ---------- 分时段分析 ----------
print()
print("=" * 70)
print("【4】分时段到达率（按 5 分钟分桶）")
print("=" * 70)

bucket_size_sec = 300
n_buckets = int(duration.total_seconds() // bucket_size_sec) + 1
bucket_counts = [0] * n_buckets

for pid in people:
    if "arrive" in people[pid]:
        offset = (people[pid]["arrive"] - session_start).total_seconds()
        b = int(offset // bucket_size_sec)
        if 0 <= b < n_buckets:
            bucket_counts[b] += 1

print(f"  时段                 人数  λ̂(人/分)  柱状")
for i, cnt in enumerate(bucket_counts):
    start_off = i * bucket_size_sec
    end_off = (i + 1) * bucket_size_sec
    t1 = (session_start + timedelta(seconds=start_off)).strftime("%H:%M")
    t2 = (session_start + timedelta(seconds=end_off)).strftime("%H:%M")
    lam = cnt / 5  # 5 分钟
    bar = "█" * cnt
    print(f"  {t1}-{t2}  {cnt:>3d}    {lam:>4.1f}     {bar}")

# ---------- 每分钟到达分布（验证泊松） ----------
print()
print("=" * 70)
print("【5】每分钟到达人数频数（验证 Poisson 假设）")
print("=" * 70)

minute_counts = [0] * 60
for pid in people:
    if "arrive" in people[pid]:
        m = int((people[pid]["arrive"] - session_start).total_seconds() // 60)
        if 0 <= m < 60:
            minute_counts[m] += 1

freq = Counter(minute_counts)
import math
print(f"  k (到达人数/分)  观测频数  理论频数(Poisson({lambda_per_min:.2f})×60)")
for k in range(max(minute_counts) + 1):
    obs = freq.get(k, 0)
    p_k = math.exp(-lambda_per_min) * lambda_per_min**k / math.factorial(k)
    exp = p_k * 60
    bar_obs = "█" * obs
    print(f"  k={k:>2d}         {obs:>3d}      {exp:>5.2f}       {bar_obs}")

# 简易卡方检验（K-S 需要 scipy）
chi2 = 0
df = 0
for k in range(max(minute_counts) + 1):
    obs = freq.get(k, 0)
    exp = math.exp(-lambda_per_min) * lambda_per_min**k / math.factorial(k) * 60
    if exp >= 1:
        chi2 += (obs - exp)**2 / exp
        df += 1
df -= 2  # 减去 1 个总人数约束 + 1 个 λ 估计参数
print(f"\n  简易卡方统计量: χ² = {chi2:.3f}, df = {df}")
print(f"  （临界值 α=0.05 时 χ²₀.₀₅(df) ≈ {1.96*math.sqrt(2*df) + df:.1f}，若 χ² 小于此则不拒绝 H0）")

# ---------- 服务时间分布（验证指数） ----------
print()
print("=" * 70)
print("【6】服务时间分桶（验证 Exponential 假设）")
print("=" * 70)

bins = [(0, 30), (30, 60), (60, 90), (90, 120), (120, 150), (150, 180), (180, 240), (240, 300)]
print(f"  区间 (秒)   观测频数  理论频数(Exp({mu_per_sec:.4f})×{n})  ")
for low, high in bins:
    obs = sum(1 for s in service_times if low <= s < high)
    exp = (math.exp(-mu_per_sec * low) - math.exp(-mu_per_sec * high)) * n
    bar = "█" * obs
    print(f"  [{low:>3d},{high:>3d})    {obs:>3d}       {exp:>6.2f}                    {bar}")

# ---------- 异常列表 ----------
print()
print("=" * 70)
print("【7】异常事件清单")
print("=" * 70)
if anomalies:
    for t, note in anomalies:
        print(f"  {t.strftime('%H:%M:%S')}  {note}")
else:
    print("  （无异常记录）")

# ---------- 撤销操作 ----------
n_undo = sum(1 for ev in events if ev["event_type"] == "undo")
print(f"\n  撤销操作次数: {n_undo}")
