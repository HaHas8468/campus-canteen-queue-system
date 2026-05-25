"""统计分析与分布检验。"""
import math
from dataclasses import dataclass
from typing import Optional
import numpy as np
from scipy import stats


@dataclass
class GoodnessOfFitResult:
    """拟合优度检验结果"""
    test_name: str
    statistic: float
    p_value: float
    critical_value: Optional[float] = None
    reject_h0: bool = False
    note: str = ""


def descriptive_stats(values: list[float]) -> dict:
    """描述统计量"""
    arr = np.array(values)
    return {
        "n": len(arr),
        "min": float(arr.min()),
        "max": float(arr.max()),
        "mean": float(arr.mean()),
        "median": float(np.median(arr)),
        "std": float(arr.std(ddof=1)),
        "var": float(arr.var(ddof=1)),
        "cv": float(arr.std(ddof=1) / arr.mean()) if arr.mean() > 0 else float("nan"),
        "q25": float(np.quantile(arr, 0.25)),
        "q75": float(np.quantile(arr, 0.75)),
    }


def poisson_chi2_test(counts: list[int], alpha: float = 0.05) -> GoodnessOfFitResult:
    """对每分钟到达人数做卡方拟合优度检验（H0: 服从 Poisson 分布）。

    Args:
        counts: 每个时间单位的到达人数列表（例：60 个分钟桶各自的到达数）
        alpha:  显著性水平
    """
    counts_arr = np.array(counts)
    n = len(counts_arr)
    lam_hat = counts_arr.mean()

    # 观测频数：每个 k 出现的次数
    k_max = int(counts_arr.max())
    observed = np.zeros(k_max + 1)
    for c in counts_arr:
        observed[int(c)] += 1

    # 理论频数（合并 expected<5 的尾部到一个桶）
    expected = np.array([
        stats.poisson.pmf(k, lam_hat) * n for k in range(k_max + 1)
    ])
    # 尾部 P(X > k_max)
    tail_prob = 1 - stats.poisson.cdf(k_max, lam_hat)
    if tail_prob > 0:
        expected = np.append(expected, tail_prob * n)
        observed = np.append(observed, 0)

    # 合并小桶
    merged_obs = []
    merged_exp = []
    bucket_obs = 0.0
    bucket_exp = 0.0
    for o, e in zip(observed, expected):
        bucket_obs += o
        bucket_exp += e
        if bucket_exp >= 5:
            merged_obs.append(bucket_obs)
            merged_exp.append(bucket_exp)
            bucket_obs = 0.0
            bucket_exp = 0.0
    if bucket_obs > 0 or bucket_exp > 0:
        if merged_obs:
            merged_obs[-1] += bucket_obs
            merged_exp[-1] += bucket_exp
        else:
            merged_obs.append(bucket_obs)
            merged_exp.append(bucket_exp)

    merged_obs = np.array(merged_obs)
    merged_exp = np.array(merged_exp)

    chi2 = np.sum((merged_obs - merged_exp) ** 2 / merged_exp)
    df = len(merged_obs) - 1 - 1  # 减去 1 个总和约束 + 1 个 λ 估计参数
    if df <= 0:
        df = 1
    p_value = 1 - stats.chi2.cdf(chi2, df)
    crit = stats.chi2.ppf(1 - alpha, df)
    return GoodnessOfFitResult(
        test_name="Poisson 卡方拟合优度检验",
        statistic=float(chi2),
        p_value=float(p_value),
        critical_value=float(crit),
        reject_h0=chi2 > crit,
        note=f"df={df}, λ̂={lam_hat:.3f}, n={n}",
    )


def exponential_ks_test(values: list[float], alpha: float = 0.05) -> GoodnessOfFitResult:
    """对服务时间做 K-S 检验（H0: 服从 Exponential 分布）。"""
    arr = np.array(values)
    mean = arr.mean()
    # 用 mean 估计 lambda = 1/mean
    stat, p_value = stats.kstest(arr, "expon", args=(0, mean))
    n = len(arr)
    crit = 1.36 / math.sqrt(n)  # K-S 临界值 α=0.05
    return GoodnessOfFitResult(
        test_name="服务时间 Exponential K-S 检验",
        statistic=float(stat),
        p_value=float(p_value),
        critical_value=float(crit),
        reject_h0=stat > crit,
        note=f"n={n}, E[S]={mean:.2f}",
    )


def lognormal_ks_test(values: list[float], alpha: float = 0.05) -> GoodnessOfFitResult:
    """对服务时间做 K-S 检验（H0: 服从 Lognormal 分布）。"""
    arr = np.array(values)
    log_arr = np.log(arr[arr > 0])
    mu_log = log_arr.mean()
    sigma_log = log_arr.std(ddof=1)
    stat, p_value = stats.kstest(arr, "lognorm",
                                  args=(sigma_log, 0, math.exp(mu_log)))
    n = len(arr)
    crit = 1.36 / math.sqrt(n)
    return GoodnessOfFitResult(
        test_name="服务时间 Lognormal K-S 检验",
        statistic=float(stat),
        p_value=float(p_value),
        critical_value=float(crit),
        reject_h0=stat > crit,
        note=f"n={n}, μ_log={mu_log:.3f}, σ_log={sigma_log:.3f}",
    )


def gamma_ks_test(values: list[float], alpha: float = 0.05) -> GoodnessOfFitResult:
    """Gamma 分布 K-S 检验"""
    arr = np.array(values)
    shape, loc, scale = stats.gamma.fit(arr, floc=0)
    stat, p_value = stats.kstest(arr, "gamma", args=(shape, loc, scale))
    n = len(arr)
    crit = 1.36 / math.sqrt(n)
    return GoodnessOfFitResult(
        test_name="服务时间 Gamma K-S 检验",
        statistic=float(stat),
        p_value=float(p_value),
        critical_value=float(crit),
        reject_h0=stat > crit,
        note=f"n={n}, shape={shape:.3f}, scale={scale:.3f}",
    )


def per_minute_arrivals(session, n_minutes: int = 60) -> tuple[list[int], "datetime"]:
    """计算每分钟到达人数。

    Returns:
        (counts, bucket_start_time)
        bucket_start_time: 第一桶的起点（向上取整到下一整分钟）
    """
    from datetime import timedelta
    start = session.start_time
    # 向上取整到下一个整分钟
    if start.second > 0 or start.microsecond > 0:
        bucket_start = start.replace(second=0, microsecond=0) + timedelta(minutes=1)
    else:
        bucket_start = start
    counts = [0] * n_minutes
    for c in session.customers:
        offset = (c.arrive_at - bucket_start).total_seconds()
        if offset < 0:
            # 边界事件并入桶 0
            counts[0] += 1
        else:
            m = int(offset // 60)
            if 0 <= m < n_minutes:
                counts[m] += 1
    return counts, bucket_start


def queue_length_at(session, t) -> int:
    """t 时刻的队列长度（包括正在服务者）"""
    cnt = 0
    for c in session.customers:
        if c.arrive_at <= t and (c.leave_at is None or c.leave_at > t):
            cnt += 1
    return cnt


def concurrent_service_at(session, t) -> int:
    """t 时刻同时被服务的人数"""
    cnt = 0
    for c in session.customers:
        if c.start_service_at and c.leave_at:
            if c.start_service_at <= t < c.leave_at:
                cnt += 1
    return cnt
