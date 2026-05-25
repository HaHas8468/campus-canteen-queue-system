"""排队论模型：M/M/1, M/M/c, M/G/1 公式与计算工具。"""
import math
from dataclasses import dataclass
from typing import Optional


@dataclass
class MM1Result:
    """M/M/1 模型结果"""
    lam: float       # 到达率
    mu: float        # 服务率
    rho: float       # 利用率
    is_stable: bool
    P0: Optional[float] = None     # 系统空闲概率
    L: Optional[float] = None      # 平均队长
    Lq: Optional[float] = None     # 平均排队长
    W: Optional[float] = None      # 平均逗留时间
    Wq: Optional[float] = None     # 平均等待时间


def mm1(lam: float, mu: float) -> MM1Result:
    """M/M/1 模型计算

    Args:
        lam: 到达率（人/单位时间）
        mu:  服务率（人/单位时间，需与 lam 同单位）
    """
    rho = lam / mu
    if rho >= 1:
        return MM1Result(lam=lam, mu=mu, rho=rho, is_stable=False)
    P0 = 1 - rho
    L = rho / (1 - rho)
    Lq = rho ** 2 / (1 - rho)
    W = L / lam
    Wq = Lq / lam
    return MM1Result(lam=lam, mu=mu, rho=rho, is_stable=True,
                     P0=P0, L=L, Lq=Lq, W=W, Wq=Wq)


@dataclass
class MMcResult:
    """M/M/c 模型结果"""
    lam: float
    mu: float
    c: int
    a: float           # λ/μ
    rho: float         # a/c
    is_stable: bool
    P0: Optional[float] = None
    P_wait: Optional[float] = None  # 等待概率（Erlang C）
    L: Optional[float] = None
    Lq: Optional[float] = None
    W: Optional[float] = None
    Wq: Optional[float] = None


def mmc(lam: float, mu: float, c: int) -> MMcResult:
    """M/M/c 模型计算（Erlang C 公式）

    Args:
        lam: 到达率
        mu:  单个服务台的服务率
        c:   服务台数量
    """
    a = lam / mu
    rho = a / c
    if rho >= 1:
        return MMcResult(lam=lam, mu=mu, c=c, a=a, rho=rho, is_stable=False)

    sum_term = sum(a ** k / math.factorial(k) for k in range(c))
    c_term = a ** c / math.factorial(c) / (1 - rho)
    P0 = 1 / (sum_term + c_term)
    P_wait = c_term * P0
    Lq = P_wait * rho / (1 - rho)
    L = Lq + a
    Wq = Lq / lam
    W = Wq + 1 / mu
    return MMcResult(
        lam=lam, mu=mu, c=c, a=a, rho=rho, is_stable=True,
        P0=P0, P_wait=P_wait, L=L, Lq=Lq, W=W, Wq=Wq,
    )


@dataclass
class MG1Result:
    """M/G/1 模型结果（Pollaczek-Khinchine 公式）"""
    lam: float
    mu: float
    E_S: float       # 平均服务时间
    Var_S: float     # 服务时间方差
    CV: float        # 变异系数 σ/E[S]
    rho: float
    is_stable: bool
    Lq: Optional[float] = None
    L: Optional[float] = None
    Wq: Optional[float] = None
    W: Optional[float] = None


def mg1(lam: float, mean_service: float, var_service: float) -> MG1Result:
    """M/G/1 模型（一般服务时间分布）

    Pollaczek-Khinchine 公式:
        Lq = λ²(σ² + 1/μ²) / [2(1-ρ)]
           = ρ²(1+CV²) / [2(1-ρ)]

    Args:
        lam:           到达率（人/时间单位）
        mean_service:  平均服务时间 E[S]（与 lam 时间单位匹配，例：lam=人/分时, E[S]单位也应是分）
        var_service:   服务时间方差
    """
    mu = 1 / mean_service
    rho = lam * mean_service
    cv = math.sqrt(var_service) / mean_service
    if rho >= 1:
        return MG1Result(lam=lam, mu=mu, E_S=mean_service, Var_S=var_service,
                        CV=cv, rho=rho, is_stable=False)
    Lq = (rho ** 2) * (1 + cv ** 2) / (2 * (1 - rho))
    L = Lq + rho
    Wq = Lq / lam
    W = Wq + mean_service
    return MG1Result(
        lam=lam, mu=mu, E_S=mean_service, Var_S=var_service, CV=cv, rho=rho,
        is_stable=True, Lq=Lq, L=L, Wq=Wq, W=W,
    )


def find_minimum_c(lam: float, mu: float, target_wq_seconds: float,
                   time_unit_per_second: float = 1.0,
                   max_c: int = 30) -> Optional[int]:
    """寻找满足 Wq <= target 的最小 c 值。

    Args:
        time_unit_per_second: lam/mu 单位换算到秒的系数。
                              若 lam/mu 单位是"人/分"则传 1/60；"人/秒"则传 1。
    """
    for c in range(1, max_c + 1):
        result = mmc(lam, mu, c)
        if result.is_stable:
            wq_sec = result.Wq / time_unit_per_second
            if wq_sec <= target_wq_seconds:
                return c
    return None


if __name__ == "__main__":
    import sys, io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    # 测试用例
    print("=== M/M/1 测试 (λ=2/分, μ=3/分) ===")
    r = mm1(2, 3)
    print(f"  ρ={r.rho:.3f}, L={r.L:.3f}, Wq={r.Wq*60:.1f}秒")

    print("\n=== M/M/c 测试 (λ=3.112/分, μ=0.738/分, c=5) ===")
    r = mmc(3.112, 0.738, 5)
    print(f"  ρ={r.rho:.3f}, Lq={r.Lq:.3f}, Wq={r.Wq*60:.1f}秒")

    print("\n=== M/G/1 测试 (λ=2/分, E[S]=20s, σ=5s) ===")
    lam_per_min = 2
    E_S_min = 20 / 60
    Var_S_min = (5 / 60) ** 2
    r = mg1(lam_per_min, E_S_min, Var_S_min)
    print(f"  ρ={r.rho:.3f}, CV={r.CV:.3f}, Lq={r.Lq:.3f}, Wq={r.Wq*60:.1f}秒")
