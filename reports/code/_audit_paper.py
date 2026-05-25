"""全量数据审计 - 论文每个数字 vs 实际计算"""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
from pathlib import Path
from datetime import timedelta, datetime
from collections import Counter
import numpy as np
from data_loader import load_session
from queueing_models import mm1, mmc
from statistics_tests import (
    descriptive_stats, poisson_chi2_test,
    exponential_ks_test, lognormal_ks_test, gamma_ks_test,
    per_minute_arrivals, queue_length_at, concurrent_service_at
)

DATA = Path(__file__).parent.parent / 'data' / '20260522_113854_events.jsonl'
s = load_session(DATA)

print('=' * 70)
print('全量数据审计 - 论文每个数字 vs 实际计算')
print('=' * 70)

# 基本信息
print('\n## 基本信息')
print(f'  论文写: 11:38:54-12:39:19, 60分25秒, 188人')
dur_s = (s.end_time - s.start_time).total_seconds()
print(f'  实际:   {s.start_time.strftime("%H:%M:%S")}-{s.end_time.strftime("%H:%M:%S")}, '
      f'{int(dur_s//60)}分{int(dur_s%60)}秒, {len(s.customers)}人')

# §5.3 描述统计
print('\n## §5.3 描述统计')
service = [c.service_seconds for c in s.complete_customers]
wait = [c.wait_seconds for c in s.complete_customers]
sojourn = [c.sojourn_seconds for c in s.complete_customers]
for name, vals, paper in [
    ('服务时间', service, dict(均值=81.3, 中位数=78.1, 标准差=35.9, 最小=2.8, 最大=180.6, CV=0.44)),
    ('等待时间', wait,    dict(均值=159.8, 中位数=147.9, 标准差=109.1, 最小=2.0, 最大=406.0, CV=0.68)),
    ('逗留时间', sojourn, dict(均值=241.1, 中位数=241.0, 标准差=122.2, 最小=8.0, 最大=521.8, CV=0.51)),
]:
    st = descriptive_stats(vals)
    actual = dict(均值=round(st['mean'],1), 中位数=round(st['median'],1),
                  标准差=round(st['std'],1), 最小=round(st['min'],1),
                  最大=round(st['max'],1), CV=round(st['cv'],2))
    print(f'  {name}:')
    for k in paper:
        ok = '✓' if abs(actual[k] - paper[k]) < 0.15 else f'✗ 实际 {actual[k]}'
        print(f'    {k}: 论文 {paper[k]:.2f}  实际 {actual[k]:.2f}  {ok}')

# 最大队长
print('\n  最大队长（论文说 31 人，12:11-12:12）：')
T0 = s.start_time
peak_q, peak_t = 0, None
t = T0
while t < s.end_time:
    q = queue_length_at(s, t)
    if q > peak_q: peak_q, peak_t = q, t
    t += timedelta(seconds=10)
print(f'    实际: 最大队长 {peak_q} 人，时刻 {peak_t.strftime("%H:%M:%S")}')

# §5.3 队列演化叙述
print('\n## §5.3 队列叙述核验')
print('  论文叙述: "11:38-12:00 维持 5-10 人; 12:00-12:18 快速增长; 12:18 后消化; 12:38 基本清空"')
checkpoints = ['11:50:00', '12:00:00', '12:10:00', '12:18:00', '12:30:00', '12:38:00']
for ts in checkpoints:
    t = datetime.strptime(f'2026-05-22 {ts}', '%Y-%m-%d %H:%M:%S')
    q = queue_length_at(s, t)
    print(f'    {ts}: 队列长度 = {q}')

# 验证 "12:38 基本清空"
print()
qend = queue_length_at(s, s.end_time - timedelta(seconds=1))
print(f'    会话结束前 1 秒: 队列长度 = {qend}')

# §6.1 Poisson
print('\n## §6.1 Poisson 检验')
counts, _ = per_minute_arrivals(s, 60)
test = poisson_chi2_test(counts)
print(f'  论文: λ=3.11, χ²=2.87, 临界=9.49, p=0.581, df=4, 最大到达 12, 合并 6 桶')
print(f'  实际: λ={np.mean(counts):.3f}, χ²={test.statistic:.3f}, '
      f'临界={test.critical_value:.2f}, p={test.p_value:.3f}, 最大到达={max(counts)}')

# §6.2 K-S
print('\n## §6.2 服务时间 K-S 检验')
n = len(service)
print(f'  K-S 临界值: 1.36/sqrt({n}) = {1.36/np.sqrt(n):.4f} (论文 0.099)')

for name, fn, paper_D, paper_p in [
    ('Exponential', exponential_ks_test, 0.279, 1.9e-13),
    ('Lognormal', lognormal_ks_test, 0.137, 0.0016),
    ('Gamma',     gamma_ks_test,     0.098, 0.050),
]:
    r = fn(service)
    ok_D = '✓' if abs(r.statistic - paper_D) < 0.005 else f'✗ 实际 {r.statistic:.4f}'
    print(f'  {name}: D={paper_D} {ok_D},  p={paper_p}  实际 p={r.p_value:.4g}')

g = gamma_ks_test(service)
print(f'  论文 Gamma(3.83, 21.25) vs 实际 {g.note}')

# §6.5 M/M/c 表
print('\n## §6.5 M/M/c 表')
lam = len(s.customers) / (dur_s/60)
mu = 60 / np.mean(service)
print(f'  λ = {lam:.4f}, μ = {mu:.4f}')

paper_data = {
    3: dict(rho=1.405),
    4: dict(rho=1.054),
    5: dict(rho=0.843, Pw=0.640, Lq=3.44, Wq=66.4),
    6: dict(rho=0.703, Pw=0.340, Lq=0.80, Wq=15.5),
    7: dict(rho=0.602, Pw=0.168, Lq=0.25, Wq=4.9),
}
for c in [3, 4, 5, 6, 7]:
    r = mmc(lam, mu, c)
    p = paper_data[c]
    print(f'  c={c}:')
    print(f'    ρ:  论文 {p["rho"]:.4f}  实际 {r.rho:.4f}')
    if 'Pw' in p:
        print(f'    Pw: 论文 {p["Pw"]:.3f}  实际 {r.P_wait:.4f}')
        print(f'    Lq: 论文 {p["Lq"]:.2f}    实际 {r.Lq:.4f}')
        print(f'    Wq: 论文 {p["Wq"]:.1f}s   实际 {r.Wq*60:.2f}s')

# §7.1 实测 L/Lq/ρ
print('\n## §7.1 实测 L / Lq / ρ')
print(f'  论文: L=12.50, Lq=8.29, ρ=0.955')
step = 5
qlens, cservs = [], []
t = T0
while t < s.end_time:
    qlens.append(queue_length_at(s, t))
    cservs.append(concurrent_service_at(s, t))
    t += timedelta(seconds=step)
L_obs = np.mean(qlens)
Lq_obs = np.mean([q - c for q, c in zip(qlens, cservs)])
rho_obs = sum(1 for c in cservs if c >= 1) / len(cservs)
print(f'  实际(5s采样): L={L_obs:.3f}, Lq={Lq_obs:.3f}, ρ={rho_obs:.4f}')

# §6.4 同时被服务统计
print('\n## §6.4 同时被服务人数')
print(f'  论文: 平均 4.22, 最大 9, 80% 时间 3-7 人')
print(f'  实际: 平均 {np.mean(cservs):.3f}, 最大 {max(cservs)}')
freq = Counter(cservs)
total = sum(freq.values())
between_3_7 = sum(freq[k] for k in range(3, 8))
print(f'  3-7 人占比: {between_3_7/total*100:.2f}%')

# §7.1 满意度
print('\n## §7.1 满意度')
under_5 = sum(1 for w in wait if w <= 300)
under_30 = sum(1 for w in wait if w <= 30)
over_5 = sum(1 for w in wait if w > 300)
print(f'  5分钟内: 论文 89.9%  实际 {under_5/len(wait)*100:.2f}%')
print(f'  <30秒:  论文 14.9%  实际 {under_30/len(wait)*100:.2f}%')
print(f'  >5分钟: 论文 10.1%  实际 {over_5/len(wait)*100:.2f}%')
print(f'  最大等待: 论文 6分46秒  实际 {max(wait):.0f}秒={int(max(wait)//60)}分{int(max(wait)%60)}秒')

# §7.2 优化方案
print('\n## §7.2 4 方案 (论文 vs 实际)')
plans = [
    ('方案 0', 1.0, 1.0, 5, 0.84, 66.4, 3.44),
    ('方案 A', 1.0, 1.0, 6, 0.70, 15.5, 0.80),
    ('方案 B', 1.0, 1.5, 5, 0.56, 4.7,  0.25),
    ('方案 C', 0.5, 1.0, 5, 0.42, 2.0,  0.05),
    ('方案 D', 1.0, 1.3, 6, 0.54, 3.0,  0.16),
]
for label, lam_f, mu_f, c, p_rho, p_Wq, p_Lq in plans:
    r = mmc(lam*lam_f, mu*mu_f, c)
    print(f'  {label}: 论文 ρ={p_rho}, Wq={p_Wq}, Lq={p_Lq}')
    print(f'        实际 ρ={r.rho:.3f}, Wq={r.Wq*60:.2f}, Lq={r.Lq:.3f}')

# 附录 A 样本
print('\n## 附录 A 样本')
for i in [0, 1, 2, 3, 4, len(s.customers)-3, len(s.customers)-2, len(s.customers)-1]:
    c = s.customers[i]
    print(f'  #{c.pid}: 到{c.arrive_at.strftime("%H:%M:%S")} 开{c.start_service_at.strftime("%H:%M:%S")} 离{c.leave_at.strftime("%H:%M:%S")} 等{int(c.wait_seconds)}s 服{int(c.service_seconds)}s')
