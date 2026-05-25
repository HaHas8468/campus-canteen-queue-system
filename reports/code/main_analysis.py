"""完整分析主脚本：输出所有论文需要的数字。

运行: python main_analysis.py > ../analysis_results.txt
"""
import sys, io, math, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

from pathlib import Path
from datetime import timedelta
import numpy as np

from data_loader import load_session
from queueing_models import mm1, mmc, mg1, find_minimum_c
from statistics_tests import (
    descriptive_stats, poisson_chi2_test, exponential_ks_test,
    lognormal_ks_test, gamma_ks_test, per_minute_arrivals,
    queue_length_at, concurrent_service_at,
)


# ============================================================
# 数据加载
# ============================================================
ROOT = Path(__file__).parent.parent
DATA = ROOT / "data" / "20260522_113854_events.jsonl"
session = load_session(DATA)

print("=" * 70)
print("校园食堂排队系统建模与仿真优化 —— 完整数据分析")
print("=" * 70)

# ============================================================
# 第 1 部分：会话与样本基本信息
# ============================================================
print("\n## 1. 会话基本信息")
print(f"   会话开始: {session.start_time}")
print(f"   会话结束: {session.end_time}")
print(f"   总时长:   {session.duration_minutes:.4f} 分钟 = {session.duration_seconds:.2f} 秒")
print(f"   累计到达: {len(session.customers)} 人")
print(f"   完整记录: {len(session.complete_customers)} 人")
print(f"   异常事件: {len(session.anomalies)} 个")

# ============================================================
# 第 2 部分：到达率 λ 与每分钟到达人数检验
# ============================================================
print("\n## 2. 到达过程分析")
counts, bucket_start = per_minute_arrivals(session, 60)
print(f"   分桶起点: {bucket_start} (向上取整到整分钟)")
print(f"   60 个分钟桶内累计到达: {sum(counts)}")
total_arrivals = len(session.customers)
duration_min = session.duration_minutes
lam_per_min = total_arrivals / duration_min
lam_per_sec = lam_per_min / 60
print(f"   到达率 λ = {lam_per_min:.4f} 人/分钟 = {lam_per_sec:.6f} 人/秒")

# 描述统计
stats_arr = descriptive_stats(counts)
print(f"   每分钟到达人数: 均值={stats_arr['mean']:.3f}, "
      f"方差={stats_arr['var']:.3f}, 标准差={stats_arr['std']:.3f}")
print(f"   方差/均值比 = {stats_arr['var']/stats_arr['mean']:.3f}（理论 Poisson = 1.0）")

# Poisson 卡方检验
poisson_test = poisson_chi2_test(counts)
print(f"\n   {poisson_test.test_name}")
print(f"     χ² = {poisson_test.statistic:.4f}")
print(f"     临界值 (α=0.05) = {poisson_test.critical_value:.4f}")
print(f"     p 值 = {poisson_test.p_value:.4f}")
print(f"     {poisson_test.note}")
print(f"     结论: {'拒绝 H0（不服从 Poisson）' if poisson_test.reject_h0 else '不拒绝 H0（服从 Poisson）'}")

# 每分钟到达分布
from collections import Counter
arrival_freq = Counter(counts)
print(f"\n   每分钟到达人数频数表:")
print(f"   {'k':>4s} | {'观测频数':>8s} | {'理论频数':>8s}")
from scipy import stats as scipy_stats
for k in range(max(counts) + 1):
    obs = arrival_freq.get(k, 0)
    exp = scipy_stats.poisson.pmf(k, lam_per_min) * 60
    print(f"   {k:>4d} | {obs:>8d} | {exp:>8.3f}")

# ============================================================
# 第 3 部分：服务时间分析
# ============================================================
print("\n## 3. 服务时间分析")
service_times = [c.service_seconds for c in session.complete_customers if c.service_seconds]
stats_serv = descriptive_stats(service_times)
print(f"   样本数 n = {stats_serv['n']}")
print(f"   E[S]    = {stats_serv['mean']:.3f} 秒")
print(f"   σ_S     = {stats_serv['std']:.3f} 秒")
print(f"   CV      = {stats_serv['cv']:.4f}（指数分布 CV=1.0）")
print(f"   最小    = {stats_serv['min']:.1f} 秒")
print(f"   最大    = {stats_serv['max']:.1f} 秒")
print(f"   中位数  = {stats_serv['median']:.1f} 秒")

# 三种分布的 K-S 检验
print(f"\n   分布拟合优度检验（K-S 检验）:")
for test_func, name in [
    (exponential_ks_test, "Exponential"),
    (lognormal_ks_test, "Lognormal"),
    (gamma_ks_test, "Gamma"),
]:
    r = test_func(service_times)
    verdict = "拒绝" if r.reject_h0 else "不拒绝"
    print(f"     {name:>13s}: D={r.statistic:.4f}, 临界={r.critical_value:.4f}, "
          f"p={r.p_value:.4g}, {verdict} H0  [{r.note}]")

# ============================================================
# 第 4 部分：等待时间与逗留时间
# ============================================================
print("\n## 4. 实测等待时间 / 逗留时间")
wait_times = [c.wait_seconds for c in session.complete_customers]
sojourn_times = [c.sojourn_seconds for c in session.complete_customers]
stats_w = descriptive_stats(wait_times)
stats_s = descriptive_stats(sojourn_times)
print(f"   等待时间 Wq_obs: 均值={stats_w['mean']:.2f}s, 中位数={stats_w['median']:.2f}s, "
      f"std={stats_w['std']:.2f}, max={stats_w['max']:.1f}s")
print(f"   逗留时间 W_obs:  均值={stats_s['mean']:.2f}s, 中位数={stats_s['median']:.2f}s, "
      f"std={stats_s['std']:.2f}, max={stats_s['max']:.1f}s")

# 5 分钟满意度阈值
under_5min = sum(1 for w in wait_times if w <= 300)
satisfaction_rate = under_5min / len(wait_times)
print(f"\n   满意度阈值（Wq ≤ 5 分钟）: {under_5min}/{len(wait_times)} = {satisfaction_rate*100:.2f}%")

# ============================================================
# 第 5 部分：M/M/1 直接建模
# ============================================================
print("\n## 5. M/M/1 模型（直接套用）")
mu_per_min = 60 / stats_serv["mean"]
result_mm1 = mm1(lam_per_min, mu_per_min)
print(f"   μ = 60/E[S] = {mu_per_min:.4f} 人/分钟")
print(f"   ρ = λ/μ    = {result_mm1.rho:.4f}")
print(f"   稳态判断:  {'稳态' if result_mm1.is_stable else '✗ 非稳态（ρ ≥ 1）'}")
if not result_mm1.is_stable:
    print(f"   ⚠ M/M/1 模型不适用，理论指标无法计算")
    print(f"   注：吞吐量 {total_arrivals/duration_min:.2f} 人/分远超 μ={mu_per_min:.2f} 人/分,")
    print(f"      暗示系统并非单服务台。")

# ============================================================
# 第 6 部分：并发服务台数量推断
# ============================================================
print("\n## 6. 实际并发服务台数量推断")
# 计算每秒同时被服务的人数（10 秒采样）
sample_step = 10  # 秒
T0 = session.start_time
T1 = session.end_time
n_samples = int((T1 - T0).total_seconds() / sample_step)
concurrent_counts = []
from datetime import datetime
t = T0
while t < T1:
    cnt = concurrent_service_at(session, t)
    concurrent_counts.append(cnt)
    t += timedelta(seconds=sample_step)

stats_conc = descriptive_stats(concurrent_counts)
print(f"   同时被服务人数（每 {sample_step} 秒采样）:")
print(f"     最大值 = {stats_conc['max']:.0f}")
print(f"     平均值 = {stats_conc['mean']:.3f}")
print(f"     中位数 = {stats_conc['median']:.1f}")
print(f"     标准差 = {stats_conc['std']:.3f}")
print(f"   → 推断流水线工位数 c ≈ {round(stats_conc['mean'])}~{int(stats_conc['max'])}")

# ============================================================
# 第 7 部分：M/M/c 修正模型
# ============================================================
print("\n## 7. M/M/c 修正模型")
print(f"   {'c':>3s} | {'ρ':>7s} | {'状态':^8s} | {'P_wait':>8s} | {'Lq':>7s} | {'Wq(秒)':>8s} | {'W(秒)':>8s} | {'与实测偏差':>12s}")
print("   " + "-" * 80)
mmc_results = {}
Wq_actual = stats_w["mean"]
for c in range(3, 10):
    r = mmc(lam_per_min, mu_per_min, c)
    mmc_results[c] = r
    if r.is_stable:
        wq_sec = r.Wq * 60
        diff = (wq_sec - Wq_actual) / Wq_actual * 100
        print(f"   {c:>3d} | {r.rho:>7.4f} | {'稳态':^8s} | "
              f"{r.P_wait:>8.4f} | {r.Lq:>7.3f} | {wq_sec:>8.2f} | "
              f"{r.W*60:>8.2f} | {diff:>+11.1f}%")
    else:
        print(f"   {c:>3d} | {r.rho:>7.4f} | {'非稳态':^8s} | "
              f"{'—':>8s} | {'∞':>7s} | {'∞':>8s} | {'∞':>8s} | {'—':>12s}")

# 最佳 c
best_c = min((c for c, r in mmc_results.items() if r.is_stable),
             key=lambda c: abs(mmc_results[c].Wq * 60 - Wq_actual))
print(f"\n   最贴近实测的 c = {best_c}")

# ============================================================
# 第 8 部分：M/G/1 修正（Pollaczek-Khinchine）
# ============================================================
print("\n## 8. M/G/1 修正模型（Pollaczek-Khinchine 公式）")
# 转单位到分钟
E_S_min = stats_serv["mean"] / 60
Var_S_min = stats_serv["var"] / 3600  # (秒²) -> (分²)
result_mg1 = mg1(lam_per_min, E_S_min, Var_S_min)
print(f"   E[S] = {E_S_min:.4f} 分 = {stats_serv['mean']:.2f} 秒")
print(f"   σ_S² = {Var_S_min:.4f} 分²")
print(f"   CV   = {result_mg1.CV:.4f}")
print(f"   ρ    = {result_mg1.rho:.4f}")
if result_mg1.is_stable:
    print(f"   Lq   = {result_mg1.Lq:.3f}")
    print(f"   Wq   = {result_mg1.Wq*60:.2f} 秒")
else:
    print(f"   ✗ 非稳态")

# ============================================================
# 第 9 部分：优化方案对比
# ============================================================
print("\n## 9. 优化方案对比（基于 M/M/c 修正模型）")
print(f"\n   方案 0: 维持现状 (c={best_c})")
r0 = mmc_results[best_c]
print(f"     ρ={r0.rho:.3f}, Wq={r0.Wq*60:.2f}秒, Lq={r0.Lq:.2f}")

print(f"\n   方案 A: 增加 1 个服务工位 (c={best_c+1})")
rA = mmc(lam_per_min, mu_per_min, best_c + 1)
print(f"     ρ={rA.rho:.3f}, Wq={rA.Wq*60:.2f}秒, Lq={rA.Lq:.2f}")
print(f"     等待时间改善: {(r0.Wq-rA.Wq)/r0.Wq*100:.1f}%")

print(f"\n   方案 B: 服务速率提高 50% (μ -> 1.5μ，相当于点餐数字化 / 预制好菜)")
rB = mmc(lam_per_min, mu_per_min * 1.5, best_c)
if rB.is_stable:
    print(f"     ρ={rB.rho:.3f}, Wq={rB.Wq*60:.2f}秒, Lq={rB.Lq:.2f}")
    print(f"     等待时间改善: {(r0.Wq-rB.Wq)/r0.Wq*100:.1f}%")
else:
    print(f"     非稳态")

print(f"\n   方案 C: 分流，到达率减半 (λ -> 0.5λ，相当于增设第二窗口)")
rC = mmc(lam_per_min * 0.5, mu_per_min, best_c)
if rC.is_stable:
    print(f"     ρ={rC.rho:.3f}, Wq={rC.Wq*60:.2f}秒, Lq={rC.Lq:.2f}")
    print(f"     等待时间改善: {(r0.Wq-rC.Wq)/r0.Wq*100:.1f}%")
else:
    print(f"     非稳态")

print(f"\n   方案 D: 组合：增加 1 工位 + 服务速率 +30%")
rD = mmc(lam_per_min, mu_per_min * 1.3, best_c + 1)
if rD.is_stable:
    print(f"     ρ={rD.rho:.3f}, Wq={rD.Wq*60:.2f}秒, Lq={rD.Lq:.2f}")
    print(f"     等待时间改善: {(r0.Wq-rD.Wq)/r0.Wq*100:.1f}%")

# 找出满足 Wq <= 60 秒的最小 c
target_wq = 60
min_c = find_minimum_c(lam_per_min, mu_per_min, target_wq,
                        time_unit_per_second=1/60, max_c=20)
print(f"\n   达成 Wq ≤ {target_wq} 秒所需最小 c: {min_c}")

# ============================================================
# 第 10 部分：分时段分析
# ============================================================
print("\n## 10. 分时段（5 分钟窗口）到达率")
bucket_size_min = 5
n_buckets = int(duration_min / bucket_size_min) + 1
bucket_arrivals = [0] * n_buckets
for c in session.customers:
    offset = (c.arrive_at - session.start_time).total_seconds() / 60
    b = int(offset // bucket_size_min)
    if 0 <= b < n_buckets:
        bucket_arrivals[b] += 1

print(f"   {'时段':<14s} | {'人数':>4s} | {'λ̂(/分)':>8s}")
for i, cnt in enumerate(bucket_arrivals):
    t1 = session.start_time + timedelta(minutes=i * bucket_size_min)
    t2 = session.start_time + timedelta(minutes=(i + 1) * bucket_size_min)
    lam_bucket = cnt / bucket_size_min
    print(f"   {t1.strftime('%H:%M')}-{t2.strftime('%H:%M')}  | {cnt:>4d} | {lam_bucket:>8.2f}")

# ============================================================
# 写入 JSON（供论文引用）
# ============================================================
results_dict = {
    "session": {
        "start": session.start_time.isoformat(),
        "end": session.end_time.isoformat(),
        "duration_min": duration_min,
        "duration_sec": session.duration_seconds,
        "total_arrivals": total_arrivals,
        "complete_records": len(session.complete_customers),
        "anomalies": len(session.anomalies),
    },
    "arrival_process": {
        "lam_per_min": lam_per_min,
        "lam_per_sec": lam_per_sec,
        "minute_counts_mean": stats_arr["mean"],
        "minute_counts_var": stats_arr["var"],
        "var_over_mean": stats_arr["var"] / stats_arr["mean"],
        "poisson_test": {
            "chi2": poisson_test.statistic,
            "critical_value": poisson_test.critical_value,
            "p_value": poisson_test.p_value,
            "df": poisson_test.note,
            "reject_h0": poisson_test.reject_h0,
        },
    },
    "service_time": {
        "n": stats_serv["n"],
        "E_S_seconds": stats_serv["mean"],
        "std_seconds": stats_serv["std"],
        "var": stats_serv["var"],
        "CV": stats_serv["cv"],
        "min": stats_serv["min"],
        "max": stats_serv["max"],
        "median": stats_serv["median"],
        "exponential_ks": exponential_ks_test(service_times).__dict__,
        "lognormal_ks": lognormal_ks_test(service_times).__dict__,
        "gamma_ks": gamma_ks_test(service_times).__dict__,
    },
    "waiting": {
        "mean_seconds": stats_w["mean"],
        "median_seconds": stats_w["median"],
        "max_seconds": stats_w["max"],
        "satisfaction_5min_pct": satisfaction_rate * 100,
    },
    "sojourn": {
        "mean_seconds": stats_s["mean"],
        "median_seconds": stats_s["median"],
    },
    "concurrent_service": {
        "max": stats_conc["max"],
        "mean": stats_conc["mean"],
        "median": stats_conc["median"],
    },
    "mm1": {
        "lam_per_min": lam_per_min,
        "mu_per_min": mu_per_min,
        "rho": result_mm1.rho,
        "is_stable": result_mm1.is_stable,
    },
    "mmc": {
        str(c): {
            "rho": r.rho,
            "is_stable": r.is_stable,
            "P_wait": r.P_wait,
            "Lq": r.Lq,
            "L": r.L,
            "Wq_sec": r.Wq * 60 if r.Wq else None,
            "W_sec": r.W * 60 if r.W else None,
        } for c, r in mmc_results.items()
    },
    "best_c": best_c,
    "mg1": {
        "E_S_min": E_S_min,
        "CV": result_mg1.CV,
        "rho": result_mg1.rho,
        "is_stable": result_mg1.is_stable,
        "Lq": result_mg1.Lq,
        "Wq_sec": result_mg1.Wq * 60 if result_mg1.Wq else None,
    },
    "optimization": {
        "current": {"c": best_c, "Wq": r0.Wq * 60, "Lq": r0.Lq},
        "A_add_1_server": {"c": best_c+1, "Wq": rA.Wq * 60, "Lq": rA.Lq},
        "B_speed_up_50pct": {"c": best_c, "mu_factor": 1.5,
                              "Wq": rB.Wq * 60 if rB.is_stable else None,
                              "Lq": rB.Lq if rB.is_stable else None},
        "C_split_traffic_half": {"c": best_c, "lam_factor": 0.5,
                                  "Wq": rC.Wq * 60 if rC.is_stable else None,
                                  "Lq": rC.Lq if rC.is_stable else None},
        "D_combo": {"c": best_c+1, "mu_factor": 1.3,
                     "Wq": rD.Wq * 60 if rD.is_stable else None,
                     "Lq": rD.Lq if rD.is_stable else None},
        "target_60s_min_c": min_c,
    },
    "time_buckets": [
        {"start": (session.start_time + timedelta(minutes=i*5)).strftime("%H:%M"),
         "end": (session.start_time + timedelta(minutes=(i+1)*5)).strftime("%H:%M"),
         "count": cnt,
         "lambda_per_min": cnt / bucket_size_min}
        for i, cnt in enumerate(bucket_arrivals)
    ],
}

# 修复 dataclass.__dict__ 中的 GoodnessOfFitResult 不能直接序列化的问题
def fix(o):
    if hasattr(o, "__dict__"):
        d = dict(o.__dict__)
        for k, v in d.items():
            d[k] = fix(v)
        return d
    return o

results_dict = json.loads(json.dumps(results_dict, default=str))

output_json = ROOT / "analysis_results.json"
with open(output_json, "w", encoding="utf-8") as f:
    json.dump(results_dict, f, ensure_ascii=False, indent=2, default=str)
print(f"\n✅ 完整结果已写入: {output_json}")
