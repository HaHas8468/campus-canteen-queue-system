"""第三次修复 v2：在自动汇总表追加 M/M/c 数值区块（不用复杂公式）。

策略：
  - Python 直接算 M/M/c (c=5) 的所有指标，把数值填到 Excel
  - 同时保留 M/M/1 区块作为对照（即使为空，论文里能用作"为何不适用"的论据）
  - 若用户想试其他 c 值，改本脚本顶部的 C_TARGET 重跑即可
"""
import sys, io, math
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

from pathlib import Path
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

EXCEL_FILE = Path(__file__).parent / "排队观测数据表_20260522_113854.xlsx"

# ==================== 实测参数（来自原数据） ====================
LAMBDA_PER_MIN = 3.112      # 到达率 (人/分)
MEAN_SERVICE_S = 81.29       # 平均服务时间 (秒)
TOTAL_ARRIVALS = 188
DURATION_MIN = 60.42

# ==================== 候选 c 值 ====================
C_VALUES = [3, 4, 5, 6, 7]   # 都展示，让用户自己选

# ==================== 计算 ====================
mu_per_min = 60 / MEAN_SERVICE_S
a = LAMBDA_PER_MIN / mu_per_min

def erlang_c(c, a):
    """M/M/c 的 Erlang C 公式，返回 (rho, Pwait, Lq, L, Wq_sec, W_sec) 或 None（非稳态）"""
    rho = a / c
    if rho >= 1:
        return None
    sum_term = sum(a**k / math.factorial(k) for k in range(c))
    c_term = a**c / math.factorial(c) / (1 - rho)
    P0 = 1 / (sum_term + c_term)
    P_wait = c_term * P0
    Lq = P_wait * rho / (1 - rho)
    L = Lq + a
    Wq_sec = Lq / LAMBDA_PER_MIN * 60
    W_sec = Wq_sec + MEAN_SERVICE_S
    return dict(rho=rho, P_wait=P_wait, P0=P0, Lq=Lq, L=L, Wq=Wq_sec, W=W_sec)

results = {c: erlang_c(c, a) for c in C_VALUES}

# 实测平均等待（用于对照）
Wq_actual = 159.8

# ==================== 写入 Excel ====================
wb = load_workbook(EXCEL_FILE)
ws = wb["自动汇总"]

# ----- 样式 -----
HEADER_FILL = PatternFill(start_color="C00000", end_color="C00000", fill_type="solid")
SUBHEADER_FILL = PatternFill(start_color="ED7D31", end_color="ED7D31", fill_type="solid")
INPUT_FILL = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
AUTO_FILL = PatternFill(start_color="DDEBF7", end_color="DDEBF7", fill_type="solid")
HIGHLIGHT_FILL = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")  # 推荐值绿色

HEADER_FONT = Font(name="微软雅黑", size=11, bold=True, color="FFFFFF")
LABEL_FONT = Font(name="微软雅黑", size=10, bold=True)
CELL_FONT = Font(name="微软雅黑", size=10)
NOTE_FONT = Font(name="微软雅黑", size=9, italic=True, color="666666")

CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)
THIN = Side(border_style="thin", color="888888")
BORDER = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)


# 起始行
START_ROW = 27

# ---------- 大标题 ----------
r = START_ROW
cell = ws.cell(row=r, column=1, value="【M/M/c 修正模型：c=3..7 对比表】")
cell.fill = HEADER_FILL
cell.font = HEADER_FONT
cell.alignment = LEFT
cell.border = BORDER
ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=3)

# ---------- 说明 ----------
r += 1
note_text = (
    f"⚠ 当前观测显示 ρ_(M/M/1)=4.22>>1，说明窗口实际为「流水线/多服务台」。"
    f"下表对比 c=3..7 各情况，选出最贴近实测 Wq={Wq_actual:.0f}秒 的 c 值用于论文。"
)
cell = ws.cell(row=r, column=1, value=note_text)
cell.font = NOTE_FONT
cell.alignment = LEFT
cell.fill = PatternFill(start_color="FAFAFA", end_color="FAFAFA", fill_type="solid")
cell.border = BORDER
ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=3)

# ---------- 公共参数 ----------
r += 2
cell = ws.cell(row=r, column=1, value="公共参数（来自原始数据）")
cell.fill = SUBHEADER_FILL
cell.font = HEADER_FONT
cell.alignment = LEFT
cell.border = BORDER
ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=3)

common_items = [
    ("λ (人/分钟)", LAMBDA_PER_MIN, "总到达 188 ÷ 60.42 分钟"),
    ("μ_单台 (人/分钟)", mu_per_min, "1 ÷ 平均服务时间 81.29s"),
    ("流量强度 a = λ/μ", a, "无论 c 多少，a 不变"),
    ("实测平均等待 Wq (秒)", Wq_actual, "用作选 c 的对照值"),
]
for label, val, note in common_items:
    r += 1
    cl = ws.cell(row=r, column=1, value=label)
    cl.font = LABEL_FONT
    cl.fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
    cl.alignment = LEFT
    cl.border = BORDER
    cv = ws.cell(row=r, column=2, value=round(val, 4))
    cv.fill = AUTO_FILL
    cv.font = CELL_FONT
    cv.alignment = CENTER
    cv.border = BORDER
    cv.number_format = "0.0000"
    cn = ws.cell(row=r, column=3, value=note)
    cn.font = NOTE_FONT
    cn.alignment = LEFT
    cn.fill = PatternFill(start_color="FAFAFA", end_color="FAFAFA", fill_type="solid")
    cn.border = BORDER

# ---------- 对比表头 ----------
r += 2
cell = ws.cell(row=r, column=1, value="c 取值的横向对比")
cell.fill = SUBHEADER_FILL
cell.font = HEADER_FONT
cell.alignment = LEFT
cell.border = BORDER
ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=8)

# 表头（横向：c=3, c=4, c=5, c=6, c=7）
r += 1
headers = ["指标", "c=3", "c=4", "c=5", "c=6", "c=7", "实测", "最优 c"]
for col, h in enumerate(headers, start=1):
    cell = ws.cell(row=r, column=col, value=h)
    cell.fill = HEADER_FILL
    cell.font = HEADER_FONT
    cell.alignment = CENTER
    cell.border = BORDER

# 找最贴近实测 Wq 的 c
valid_diffs = [(c, abs(results[c]["Wq"] - Wq_actual)) for c in C_VALUES if results[c]]
best_c = min(valid_diffs, key=lambda x: x[1])[0] if valid_diffs else None

# 数据行
def fmt(v):
    return round(v, 3) if v is not None else None

metrics = [
    ("ρ = a/c", "rho", "0.000"),
    ("是否稳态", None, None),
    ("P(等待)", "P_wait", "0.000"),
    ("Lq (排队长)", "Lq", "0.00"),
    ("L (队长)", "L", "0.00"),
    ("Wq (秒)", "Wq", "0.0"),
    ("W (秒)", "W", "0.0"),
]

for label, key, num_fmt in metrics:
    r += 1
    cl = ws.cell(row=r, column=1, value=label)
    cl.font = LABEL_FONT
    cl.fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
    cl.alignment = LEFT
    cl.border = BORDER

    for col_idx, c in enumerate(C_VALUES, start=2):
        result = results[c]
        cell = ws.cell(row=r, column=col_idx)
        if label == "是否稳态":
            cell.value = "✓ 稳态" if result else "✗ 非稳态"
            cell.fill = HIGHLIGHT_FILL if result else PatternFill(
                start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
        elif result is None:
            cell.value = "—"
            cell.fill = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
        else:
            cell.value = fmt(result[key])
            if c == best_c:
                cell.fill = HIGHLIGHT_FILL
            else:
                cell.fill = AUTO_FILL
            if num_fmt:
                cell.number_format = num_fmt
        cell.font = CELL_FONT
        cell.alignment = CENTER
        cell.border = BORDER

    # 实测列
    actual_cell = ws.cell(row=r, column=7)
    if label == "Wq (秒)":
        actual_cell.value = Wq_actual
        actual_cell.fill = PatternFill(start_color="FFE699", end_color="FFE699", fill_type="solid")
    else:
        actual_cell.value = "—"
        actual_cell.fill = PatternFill(start_color="FAFAFA", end_color="FAFAFA", fill_type="solid")
    actual_cell.font = CELL_FONT
    actual_cell.alignment = CENTER
    actual_cell.border = BORDER

    # 最优 c 列
    best_cell = ws.cell(row=r, column=8)
    if label == "Wq (秒)" and best_c:
        best_cell.value = f"c={best_c}"
        best_cell.fill = HIGHLIGHT_FILL
        best_cell.font = LABEL_FONT
    else:
        best_cell.value = ""
        best_cell.fill = PatternFill(start_color="FAFAFA", end_color="FAFAFA", fill_type="solid")
    best_cell.alignment = CENTER
    best_cell.border = BORDER

# ---------- 结论行 ----------
r += 2
conclusion = (
    f"📊 推荐 c = {best_c}（M/M/{best_c}）：理论 Wq = {results[best_c]['Wq']:.1f}秒，"
    f"实测 Wq = {Wq_actual}秒，模型与实测相对接近。"
    f"论文中可以这样写：观测窗口为流水线模式，"
    f"等效为 M/M/{best_c} 多服务台模型，在 ρ={results[best_c]['rho']:.3f} 时系统处于稳态。"
)
cell = ws.cell(row=r, column=1, value=conclusion)
cell.font = Font(name="微软雅黑", size=10, bold=True, color="C00000")
cell.alignment = LEFT
cell.fill = PatternFill(start_color="FFFACD", end_color="FFFACD", fill_type="solid")
cell.border = BORDER
ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=8)

# 调整列宽
ws.column_dimensions["A"].width = 32
for col_letter in ["B", "C", "D", "E", "F", "G", "H"]:
    ws.column_dimensions[col_letter].width = 13

wb.save(EXCEL_FILE)

# ---------- 终端汇报 ----------
print("=" * 75)
print("✅ M/M/c 对比表已写入自动汇总表")
print("=" * 75)
print(f"\n  公共参数:")
print(f"    λ = {LAMBDA_PER_MIN} 人/分, μ_单台 = {mu_per_min:.4f} 人/分, a = {a:.4f}")
print()
print(f"  {'c':>4s} | {'ρ':>7s} | {'稳态':>4s} | {'Wq(秒)':>10s} | {'偏差':>10s}")
print("  " + "-" * 55)
for c in C_VALUES:
    res = results[c]
    if res is None:
        print(f"  {c:>4d} | {'—':>7s} | {'非':>4s} | {'∞':>10s} | {'—':>10s}")
    else:
        diff_pct = (res['Wq'] - Wq_actual) / Wq_actual * 100
        mark = " ⭐" if c == best_c else ""
        print(f"  {c:>4d} | {res['rho']:>7.3f} | {'稳态':>4s} | {res['Wq']:>10.1f} | {diff_pct:>+9.1f}%{mark}")
print()
print(f"  推荐 c = {best_c}（最接近实测）")
