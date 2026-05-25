"""生成论文所需的全部图表。

每个 plot_* 函数生成一张独立的图，保存到 figures/ 目录。
所有图统一风格、字体、配色。
"""
import sys, io, math
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

from pathlib import Path
from datetime import datetime, timedelta
import numpy as np
import matplotlib.pyplot as plt
import matplotlib as mpl
from scipy import stats as scipy_stats

from data_loader import load_session
from queueing_models import mm1, mmc
from statistics_tests import per_minute_arrivals, concurrent_service_at, queue_length_at

# ---------- 中文字体与样式设置 ----------
mpl.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Arial Unicode MS"]
mpl.rcParams["axes.unicode_minus"] = False
mpl.rcParams["font.size"] = 10
mpl.rcParams["figure.dpi"] = 100
mpl.rcParams["savefig.dpi"] = 200
mpl.rcParams["savefig.bbox"] = "tight"
mpl.rcParams["axes.spines.top"] = False
mpl.rcParams["axes.spines.right"] = False

# ---------- 配色方案 ----------
C_PRIMARY = "#4472C4"
C_SECONDARY = "#ED7D31"
C_SUCCESS = "#70AD47"
C_DANGER = "#C00000"
C_GREY = "#888888"
C_LIGHT = "#D9D9D9"

# ---------- 路径 ----------
ROOT = Path(__file__).parent.parent
FIG_DIR = ROOT / "figures"
FIG_DIR.mkdir(exist_ok=True)
DATA = ROOT / "data" / "20260522_113854_events.jsonl"

# ---------- 加载会话 ----------
session = load_session(DATA)
T0 = session.start_time
duration_min = session.duration_minutes


# ============================================================
# 图 1：累积到达 / 累积离开 / 队列长度
# ============================================================
def plot_1_cumulative_curves():
    arrive_times = sorted([(c.arrive_at - T0).total_seconds() for c in session.customers])
    leave_times = sorted([(c.leave_at - T0).total_seconds() for c in session.complete_customers])

    fig, ax = plt.subplots(figsize=(10, 5))
    ax.step(arrive_times, range(1, len(arrive_times) + 1), where="post",
            color=C_PRIMARY, linewidth=1.6, label="累积到达 N(t)")
    ax.step(leave_times, range(1, len(leave_times) + 1), where="post",
            color=C_SECONDARY, linewidth=1.6, label="累积离开 D(t)")
    # 队列长度阴影
    ax.fill_between(
        arrive_times,
        range(1, len(arrive_times) + 1),
        [np.searchsorted(leave_times, t, side="right") for t in arrive_times],
        alpha=0.2, color=C_PRIMARY, step="post", label="队列长度 L(t)",
    )
    ax.set_xlabel("时间 t (秒)")
    ax.set_ylabel("人数")
    ax.set_title("累积到达-离开曲线（队列长度演化）")
    # X 轴显示 hh:mm
    xticks = np.arange(0, duration_min * 60 + 1, 600)
    ax.set_xticks(xticks)
    ax.set_xticklabels([(T0 + timedelta(seconds=t)).strftime("%H:%M") for t in xticks])
    ax.legend(loc="upper left", framealpha=0.95)
    ax.grid(True, alpha=0.3)
    plt.savefig(FIG_DIR / "fig01_cumulative.png")
    plt.close()
    print("✓ 图 1: 累积曲线")


# ============================================================
# 图 2：每分钟到达人数时间序列
# ============================================================
def plot_2_per_minute_arrivals():
    counts, bucket_start = per_minute_arrivals(session, 60)
    fig, ax = plt.subplots(figsize=(11, 4))
    x = np.arange(60)
    ax.bar(x, counts, color=C_PRIMARY, edgecolor="white", linewidth=0.5)
    mean_val = np.mean(counts)
    ax.axhline(mean_val, color=C_DANGER, linestyle="--", linewidth=1.2,
               label=f"均值 λ̂ = {mean_val:.2f} 人/分")
    ax.set_xlabel("时间 (分钟)")
    ax.set_ylabel("到达人数")
    ax.set_title("每分钟到达人数时间序列")
    xtick_idx = np.arange(0, 61, 5)
    ax.set_xticks(xtick_idx)
    ax.set_xticklabels([(bucket_start + timedelta(minutes=int(i))).strftime("%H:%M")
                        for i in xtick_idx])
    ax.legend(loc="upper right")
    ax.grid(True, alpha=0.3, axis="y")
    plt.savefig(FIG_DIR / "fig02_minute_arrivals.png")
    plt.close()
    print("✓ 图 2: 每分钟到达人数时间序列")


# ============================================================
# 图 3：到达人数直方图 + 泊松拟合
# ============================================================
def plot_3_arrivals_histogram():
    counts, _ = per_minute_arrivals(session, 60)
    lam = np.mean(counts)
    k_max = max(counts)
    ks = np.arange(0, k_max + 2)
    obs_freq = np.array([sum(1 for c in counts if c == k) for k in ks])
    poisson_freq = scipy_stats.poisson.pmf(ks, lam) * 60

    fig, ax = plt.subplots(figsize=(8, 5))
    width = 0.4
    ax.bar(ks - width/2, obs_freq, width, color=C_PRIMARY, label="观测频数", edgecolor="white")
    ax.bar(ks + width/2, poisson_freq, width, color=C_SECONDARY, label=f"Poisson({lam:.2f}) 理论",
           edgecolor="white", alpha=0.85)
    ax.set_xlabel("每分钟到达人数 k")
    ax.set_ylabel("频数（分钟数）")
    ax.set_title("到达人数频数 vs Poisson 分布拟合")
    ax.set_xticks(ks)
    ax.legend()
    ax.grid(True, alpha=0.3, axis="y")
    # 添加文字说明 χ² 结果
    from statistics_tests import poisson_chi2_test
    test = poisson_chi2_test(counts)
    ax.text(0.97, 0.65, f"χ² 卡方检验:\nχ²={test.statistic:.2f}\n临界值={test.critical_value:.2f}\np={test.p_value:.3f}\n" +
            ("✓ 不拒绝 H0" if not test.reject_h0 else "✗ 拒绝 H0"),
            transform=ax.transAxes, ha="right", va="top",
            bbox=dict(boxstyle="round,pad=0.5", facecolor="#FFFACD", alpha=0.9))
    plt.savefig(FIG_DIR / "fig03_poisson_fit.png")
    plt.close()
    print("✓ 图 3: 到达人数 Poisson 拟合")


# ============================================================
# 图 4：服务时间直方图 + 三种分布拟合
# ============================================================
def plot_4_service_time_fit():
    service_times = np.array([c.service_seconds for c in session.complete_customers
                               if c.service_seconds])
    fig, ax = plt.subplots(figsize=(10, 5))
    n_bins = 24
    counts, bin_edges, _ = ax.hist(service_times, bins=n_bins, density=True,
                                    color=C_LIGHT, edgecolor="white",
                                    label="观测频率密度", alpha=0.8)

    x = np.linspace(0, service_times.max() * 1.05, 300)
    # Exponential
    mean_s = service_times.mean()
    pdf_exp = scipy_stats.expon.pdf(x, scale=mean_s)
    ax.plot(x, pdf_exp, color=C_DANGER, linewidth=2, label=f"Exponential 拟合 (CV=1)")
    # Lognormal
    log_s = np.log(service_times)
    mu_log = log_s.mean()
    sigma_log = log_s.std(ddof=1)
    pdf_log = scipy_stats.lognorm.pdf(x, sigma_log, scale=math.exp(mu_log))
    ax.plot(x, pdf_log, color=C_SECONDARY, linewidth=2, label="Lognormal 拟合")
    # Gamma
    shape, loc, scale = scipy_stats.gamma.fit(service_times, floc=0)
    pdf_gamma = scipy_stats.gamma.pdf(x, shape, loc, scale)
    ax.plot(x, pdf_gamma, color=C_SUCCESS, linewidth=2.5,
            label=f"Gamma 拟合 (shape={shape:.2f}) ★")

    ax.set_xlabel("服务时间 S (秒)")
    ax.set_ylabel("概率密度")
    ax.set_title("服务时间分布拟合（指数 vs 对数正态 vs Gamma）")
    ax.legend(loc="upper right")
    ax.grid(True, alpha=0.3)
    cv = service_times.std(ddof=1) / service_times.mean()
    ax.text(0.97, 0.50, f"样本统计:\nn = {len(service_times)}\n"
                          f"E[S] = {mean_s:.1f} 秒\nσ = {service_times.std(ddof=1):.1f} 秒\n"
                          f"CV = {cv:.3f}",
            transform=ax.transAxes, ha="right", va="top",
            bbox=dict(boxstyle="round,pad=0.5", facecolor="#FFFACD", alpha=0.9))
    plt.savefig(FIG_DIR / "fig04_service_time_fit.png")
    plt.close()
    print("✓ 图 4: 服务时间分布拟合")


# ============================================================
# 图 5：服务时间 Q-Q 图（三联）
# ============================================================
def plot_5_qq_plots():
    service_times = np.array([c.service_seconds for c in session.complete_customers
                               if c.service_seconds])
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5))

    # Exponential
    ax = axes[0]
    scipy_stats.probplot(service_times, dist="expon",
                         sparams=(0, service_times.mean()), plot=ax)
    ax.set_title("(a) Exponential Q-Q 图")
    ax.get_lines()[0].set_color(C_PRIMARY)
    ax.get_lines()[0].set_markersize(5)
    ax.get_lines()[1].set_color(C_DANGER)
    ax.set_xlabel("理论分位数")
    ax.set_ylabel("样本分位数")
    ax.grid(True, alpha=0.3)

    # Lognormal
    ax = axes[1]
    log_s = np.log(service_times)
    mu_log = log_s.mean()
    sigma_log = log_s.std(ddof=1)
    scipy_stats.probplot(service_times, dist="lognorm",
                         sparams=(sigma_log, 0, math.exp(mu_log)), plot=ax)
    ax.set_title("(b) Lognormal Q-Q 图")
    ax.get_lines()[0].set_color(C_PRIMARY)
    ax.get_lines()[0].set_markersize(5)
    ax.get_lines()[1].set_color(C_DANGER)
    ax.set_xlabel("理论分位数")
    ax.set_ylabel("样本分位数")
    ax.grid(True, alpha=0.3)

    # Gamma
    ax = axes[2]
    shape, loc, scale = scipy_stats.gamma.fit(service_times, floc=0)
    scipy_stats.probplot(service_times, dist="gamma",
                         sparams=(shape, loc, scale), plot=ax)
    ax.set_title("(c) Gamma Q-Q 图 ★ 最优")
    ax.get_lines()[0].set_color(C_PRIMARY)
    ax.get_lines()[0].set_markersize(5)
    ax.get_lines()[1].set_color(C_DANGER)
    ax.set_xlabel("理论分位数")
    ax.set_ylabel("样本分位数")
    ax.grid(True, alpha=0.3)

    fig.suptitle("服务时间 Q-Q 图对比")
    plt.savefig(FIG_DIR / "fig05_qq_plots.png")
    plt.close()
    print("✓ 图 5: 服务时间 Q-Q 图")


# ============================================================
# 图 6：队列长度 & 同时被服务人数 随时间变化
# ============================================================
def plot_6_queue_concurrent():
    sample_step = 10  # 秒
    n = int(session.duration_seconds / sample_step) + 1
    times = []
    queue_lens = []
    concurrent = []
    waiting = []  # 排队中（不含服务）
    for i in range(n):
        t = T0 + timedelta(seconds=i * sample_step)
        if t > session.end_time:
            break
        times.append(i * sample_step / 60)  # 分钟
        ql = queue_length_at(session, t)
        cc = concurrent_service_at(session, t)
        queue_lens.append(ql)
        concurrent.append(cc)
        waiting.append(max(0, ql - cc))

    fig, axes = plt.subplots(2, 1, figsize=(11, 7), sharex=True)
    ax = axes[0]
    ax.fill_between(times, queue_lens, color=C_PRIMARY, alpha=0.3, label="总队列长度 L(t)")
    ax.plot(times, queue_lens, color=C_PRIMARY, linewidth=1.5)
    ax.plot(times, waiting, color=C_DANGER, linewidth=1.2, label="排队等待人数")
    ax.set_ylabel("人数")
    ax.set_title("队列长度与同时被服务人数随时间变化")
    ax.legend(loc="upper right")
    ax.grid(True, alpha=0.3)
    ax.axhline(np.mean(queue_lens), color=C_GREY, linestyle=":",
               linewidth=1, label=f"均值={np.mean(queue_lens):.1f}")

    ax = axes[1]
    ax.fill_between(times, concurrent, color=C_SUCCESS, alpha=0.4, step="post")
    ax.plot(times, concurrent, color=C_SUCCESS, linewidth=1.4,
            label=f"同时被服务人数 c_eff(t)\n均值={np.mean(concurrent):.2f}, 最大={max(concurrent)}")
    ax.axhline(np.mean(concurrent), color=C_DANGER, linestyle="--", linewidth=1.2)
    ax.set_xlabel("时间 (分钟)")
    ax.set_ylabel("同时被服务人数")
    ax.legend(loc="upper right")
    ax.grid(True, alpha=0.3)

    plt.savefig(FIG_DIR / "fig06_queue_concurrent.png")
    plt.close()
    print("✓ 图 6: 队列长度与并发服务")


# ============================================================
# 图 7：等待时间累积分布 (CDF)
# ============================================================
def plot_7_wait_cdf():
    waits = sorted([c.wait_seconds for c in session.complete_customers])
    n = len(waits)
    cdf_y = np.arange(1, n + 1) / n
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.step(waits, cdf_y, color=C_PRIMARY, linewidth=2, where="post",
            label="实测 Wq 累积分布")
    # 5 分钟阈值
    threshold = 300
    pct_under = sum(1 for w in waits if w <= threshold) / n
    ax.axvline(threshold, color=C_DANGER, linestyle="--", linewidth=1.5,
               label=f"5 分钟阈值 (满意度={pct_under*100:.1f}%)")
    ax.axhline(pct_under, color=C_DANGER, linestyle=":", linewidth=1, alpha=0.5)
    ax.scatter([threshold], [pct_under], color=C_DANGER, s=80, zorder=5)
    ax.annotate(f"({threshold}, {pct_under*100:.1f}%)",
                xy=(threshold, pct_under), xytext=(threshold + 30, pct_under - 0.1),
                fontsize=10, color=C_DANGER,
                arrowprops=dict(arrowstyle="->", color=C_DANGER))

    # 中位数
    median = np.median(waits)
    ax.axvline(median, color=C_GREY, linestyle=":", linewidth=1,
               label=f"中位数 = {median:.0f} 秒")

    ax.set_xlabel("等待时间 Wq (秒)")
    ax.set_ylabel("累积概率 P(Wq ≤ t)")
    ax.set_title("等待时间累积分布与满意度阈值")
    ax.set_ylim(0, 1.05)
    ax.legend(loc="lower right")
    ax.grid(True, alpha=0.3)
    plt.savefig(FIG_DIR / "fig07_wait_cdf.png")
    plt.close()
    print("✓ 图 7: 等待时间 CDF")


# ============================================================
# 图 8：分时段到达率
# ============================================================
def plot_8_time_buckets():
    bucket_size = 5  # 分钟
    n_buckets = int(duration_min / bucket_size) + 1
    bucket_arrivals = [0] * n_buckets
    for c in session.customers:
        offset = (c.arrive_at - T0).total_seconds() / 60
        b = int(offset // bucket_size)
        if 0 <= b < n_buckets:
            bucket_arrivals[b] += 1

    lams = [cnt / bucket_size for cnt in bucket_arrivals]
    labels = [(T0 + timedelta(minutes=i * bucket_size)).strftime("%H:%M")
              for i in range(n_buckets)]

    fig, ax = plt.subplots(figsize=(11, 5))
    bars = ax.bar(range(n_buckets), lams, color=C_PRIMARY,
                  edgecolor="white", linewidth=0.7)
    # 标出最高/最低
    max_idx = lams.index(max(lams))
    bars[max_idx].set_color(C_DANGER)
    for i, lam in enumerate(lams):
        if lam > 0:
            ax.text(i, lam + 0.1, f"{lam:.1f}", ha="center", fontsize=8)

    mean_lam = sum(bucket_arrivals) / (n_buckets * bucket_size)
    ax.axhline(mean_lam, color=C_SECONDARY, linestyle="--", linewidth=1.2,
               label=f"整体均值 λ̂ = {mean_lam:.2f} 人/分")
    ax.set_xticks(range(n_buckets))
    ax.set_xticklabels(labels, rotation=30, ha="right")
    ax.set_ylabel("λ̂ (人/分)")
    ax.set_xlabel("时段（5 分钟窗口起点）")
    ax.set_title("分时段到达率（5 分钟窗口）")
    ax.legend()
    ax.grid(True, alpha=0.3, axis="y")
    plt.savefig(FIG_DIR / "fig08_time_buckets.png")
    plt.close()
    print("✓ 图 8: 分时段到达率")


# ============================================================
# 图 9：M/M/c 在不同 c 下的指标对比
# ============================================================
def plot_9_mmc_comparison():
    # 假设 lam, mu 已知
    service_times = [c.service_seconds for c in session.complete_customers if c.service_seconds]
    lam_per_min = len(session.customers) / duration_min
    mu_per_min = 60 / np.mean(service_times)
    Wq_actual = np.mean([c.wait_seconds for c in session.complete_customers])

    cs = list(range(3, 11))
    wqs = []
    lqs = []
    rhos = []
    for c in cs:
        r = mmc(lam_per_min, mu_per_min, c)
        if r.is_stable:
            wqs.append(r.Wq * 60)
            lqs.append(r.Lq)
            rhos.append(r.rho)
        else:
            wqs.append(None)
            lqs.append(None)
            rhos.append(r.rho)

    fig, axes = plt.subplots(1, 2, figsize=(13, 5))

    # 左图：Wq vs c
    ax = axes[0]
    valid_x = [c for c, w in zip(cs, wqs) if w is not None]
    valid_y = [w for w in wqs if w is not None]
    ax.bar(valid_x, valid_y, color=C_PRIMARY, edgecolor="white",
           label=f"M/M/c 理论 Wq")
    # 非稳态
    invalid_x = [c for c, w in zip(cs, wqs) if w is None]
    for x in invalid_x:
        ax.text(x, max(valid_y) * 0.05, "非\n稳态", ha="center", color=C_DANGER,
                fontsize=11, fontweight="bold")
    ax.axhline(Wq_actual, color=C_DANGER, linestyle="--", linewidth=1.5,
               label=f"实测 Wq = {Wq_actual:.1f} 秒")
    ax.set_xlabel("服务台数 c")
    ax.set_ylabel("Wq (秒)")
    ax.set_title("(a) 平均等待时间 vs c")
    ax.set_xticks(cs)
    ax.legend()
    ax.grid(True, alpha=0.3, axis="y")
    for x, y in zip(valid_x, valid_y):
        ax.text(x, y + max(valid_y) * 0.01, f"{y:.1f}",
                ha="center", fontsize=8)

    # 右图：ρ vs c
    ax = axes[1]
    ax.bar(cs, rhos, color=[C_DANGER if r >= 1 else C_SUCCESS for r in rhos],
           edgecolor="white")
    ax.axhline(1.0, color="black", linestyle="--", linewidth=1.2,
               label="稳态边界 ρ = 1")
    for x, y in zip(cs, rhos):
        ax.text(x, y + 0.03, f"{y:.2f}", ha="center", fontsize=8)
    ax.set_xlabel("服务台数 c")
    ax.set_ylabel("利用率 ρ = λ/(cμ)")
    ax.set_title("(b) 系统利用率 vs c")
    ax.set_xticks(cs)
    ax.legend()
    ax.grid(True, alpha=0.3, axis="y")

    fig.suptitle("M/M/c 模型在不同 c 下的核心指标")
    plt.savefig(FIG_DIR / "fig09_mmc_comparison.png")
    plt.close()
    print("✓ 图 9: M/M/c 不同 c 对比")


# ============================================================
# 图 10：优化方案对比
# ============================================================
def plot_10_optimization():
    service_times = [c.service_seconds for c in session.complete_customers if c.service_seconds]
    lam = len(session.customers) / duration_min
    mu = 60 / np.mean(service_times)
    Wq_actual = np.mean([c.wait_seconds for c in session.complete_customers])

    best_c = 5
    scenarios = [
        ("方案 0\n维持现状\n(c=5)", mmc(lam, mu, 5)),
        ("方案 A\n增加 1 工位\n(c=6)", mmc(lam, mu, 6)),
        ("方案 B\n服务速率 +50%\n(μ → 1.5μ)", mmc(lam, mu * 1.5, 5)),
        ("方案 C\n分流减半\n(λ → 0.5λ)", mmc(lam * 0.5, mu, 5)),
        ("方案 D\n组合\n(c=6, μ +30%)", mmc(lam, mu * 1.3, 6)),
    ]
    labels = [s[0] for s in scenarios]
    wqs = [s[1].Wq * 60 if s[1].is_stable else 0 for s in scenarios]
    rhos = [s[1].rho for s in scenarios]

    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))

    # 左图：Wq
    ax = axes[0]
    colors_wq = [C_GREY, C_PRIMARY, C_SECONDARY, C_SUCCESS, C_DANGER]
    bars = ax.bar(labels, wqs, color=colors_wq, edgecolor="white")
    ax.axhline(Wq_actual, color="black", linestyle="--", linewidth=1.2,
               label=f"现状实测 Wq = {Wq_actual:.0f} 秒")
    ax.axhline(60, color=C_DANGER, linestyle=":", linewidth=1.2,
               label="可接受阈值 60 秒")
    for bar, wq in zip(bars, wqs):
        if wq > 0:
            ax.text(bar.get_x() + bar.get_width()/2, wq + 2,
                    f"{wq:.1f}s", ha="center", fontsize=10, fontweight="bold")
    ax.set_ylabel("平均等待时间 Wq (秒)")
    ax.set_title("(a) 各方案的平均等待时间")
    ax.legend(loc="upper right")
    ax.grid(True, alpha=0.3, axis="y")

    # 右图：ρ
    ax = axes[1]
    bars = ax.bar(labels, rhos, color=colors_wq, edgecolor="white")
    ax.axhline(1.0, color="black", linestyle="--", linewidth=1.2,
               label="稳态边界 ρ=1")
    for bar, r in zip(bars, rhos):
        ax.text(bar.get_x() + bar.get_width()/2, r + 0.02,
                f"{r:.2f}", ha="center", fontsize=10, fontweight="bold")
    ax.set_ylabel("利用率 ρ")
    ax.set_title("(b) 各方案的系统利用率")
    ax.legend(loc="upper right")
    ax.grid(True, alpha=0.3, axis="y")

    fig.suptitle("四种优化方案对比")
    plt.savefig(FIG_DIR / "fig10_optimization.png")
    plt.close()
    print("✓ 图 10: 优化方案对比")


# ============================================================
# 图 11：方差均值比 / 同时被服务人数分布
# ============================================================
def plot_11_concurrent_distribution():
    sample_step = 10
    concurrent = []
    t = T0
    while t < session.end_time:
        cnt = concurrent_service_at(session, t)
        concurrent.append(cnt)
        t += timedelta(seconds=sample_step)

    from collections import Counter
    freq = Counter(concurrent)
    ks = sorted(freq.keys())
    counts = [freq[k] for k in ks]
    total = sum(counts)
    pct = [c/total*100 for c in counts]

    fig, ax = plt.subplots(figsize=(9, 5))
    bars = ax.bar(ks, pct, color=C_SUCCESS, edgecolor="white")
    mean_v = np.mean(concurrent)
    ax.axvline(mean_v, color=C_DANGER, linestyle="--", linewidth=1.5,
               label=f"均值 = {mean_v:.2f}")
    for k, p in zip(ks, pct):
        ax.text(k, p + 0.5, f"{p:.1f}%", ha="center", fontsize=9)
    ax.set_xlabel("同时被服务人数")
    ax.set_ylabel("时间占比 (%)")
    ax.set_title("任意时刻同时被服务人数分布（揭示流水线特性）")
    ax.set_xticks(ks)
    ax.legend()
    ax.grid(True, alpha=0.3, axis="y")
    # 注释说明
    ax.text(0.97, 0.95,
            f"如果是真正的 M/M/1，\n该值应当只有 0 或 1。\n实际平均 {mean_v:.2f}，\n证实是多服务台/流水线。",
            transform=ax.transAxes, ha="right", va="top",
            bbox=dict(boxstyle="round,pad=0.5", facecolor="#FFFACD", alpha=0.9),
            fontsize=9)
    plt.savefig(FIG_DIR / "fig11_concurrent_dist.png")
    plt.close()
    print("✓ 图 11: 同时被服务人数分布")


# ============================================================
# 主流程
# ============================================================
if __name__ == "__main__":
    print(f"\n生成图表到: {FIG_DIR}\n")
    plot_1_cumulative_curves()
    plot_2_per_minute_arrivals()
    plot_3_arrivals_histogram()
    plot_4_service_time_fit()
    plot_5_qq_plots()
    plot_6_queue_concurrent()
    plot_7_wait_cdf()
    plot_8_time_buckets()
    plot_9_mmc_comparison()
    plot_10_optimization()
    plot_11_concurrent_distribution()
    print(f"\n✅ 全部 11 张图生成完毕，存放在: {FIG_DIR}")
