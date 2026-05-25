"""生成《数学模型》期末论文配套的排队观测数据采集 Excel 模板。

5 个工作表：
  1. 表1_到达数据         60 分钟逐分钟到达数据
  2. 表2_服务耗时         50 条服务时间记录
  3. 表3_观测元数据       时间地点、窗口情况、异常清单
  4. 自动汇总             λ, μ, ρ, 均值/标准差等自动计算
  5. 分布检验辅助         直方图频数表（自动）

设计原则：
  - 黄色背景 = 待手工填写
  - 蓝色背景 = 自动公式计算（不要手动改）
  - 服务耗时使用 Excel 时间序列差值秒数公式
"""
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.formatting.rule import CellIsRule

# ---------- 样式定义 ----------
INPUT_FILL = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")  # 浅黄=填
AUTO_FILL = PatternFill(start_color="DDEBF7", end_color="DDEBF7", fill_type="solid")   # 浅蓝=自动
HEADER_FILL = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")  # 深蓝=表头
NOTE_FILL = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")   # 浅橙=说明

HEADER_FONT = Font(name="微软雅黑", size=11, bold=True, color="FFFFFF")
CELL_FONT = Font(name="微软雅黑", size=10)
NOTE_FONT = Font(name="微软雅黑", size=9, italic=True, color="666666")

CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)

THIN = Side(border_style="thin", color="888888")
BORDER = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)


def style_header(cell):
    cell.fill = HEADER_FILL
    cell.font = HEADER_FONT
    cell.alignment = CENTER
    cell.border = BORDER


def style_input(cell):
    cell.fill = INPUT_FILL
    cell.font = CELL_FONT
    cell.alignment = CENTER
    cell.border = BORDER


def style_auto(cell):
    cell.fill = AUTO_FILL
    cell.font = CELL_FONT
    cell.alignment = CENTER
    cell.border = BORDER


def style_note(cell):
    cell.fill = NOTE_FILL
    cell.font = NOTE_FONT
    cell.alignment = LEFT
    cell.border = BORDER


# ---------- 创建工作簿 ----------
wb = Workbook()

# ======================================================================
# 工作表 1：到达数据
# ======================================================================
ws1 = wb.active
ws1.title = "表1_到达数据"

ws1["A1"] = "表 1  每分钟到达人数与队长记录"
ws1["A1"].font = Font(name="微软雅黑", size=14, bold=True)
ws1.merge_cells("A1:D1")

ws1["A2"] = "📝 操作说明：通过视频回放精确填写。黄色列手工填，蓝色列勿动。"
ws1["A2"].font = NOTE_FONT
ws1.merge_cells("A2:D2")

headers1 = ["时间区间", "该分钟到达人数 a_t", "该分钟末队长 L_t", "备注（异常）"]
for col, h in enumerate(headers1, start=1):
    cell = ws1.cell(row=4, column=col, value=h)
    style_header(cell)

# 11:30 ~ 12:30 共 60 个分钟区间
start_hour, start_min = 11, 30
for i in range(60):
    cur_min = start_min + i
    h1 = start_hour + cur_min // 60
    m1 = cur_min % 60
    cur_min2 = cur_min + 1
    h2 = start_hour + cur_min2 // 60
    m2 = cur_min2 % 60
    interval = f"{h1:02d}:{m1:02d}-{h2:02d}:{m2:02d}"

    row = 5 + i
    # A: 时间区间（半填，仅文字）
    c = ws1.cell(row=row, column=1, value=interval)
    c.fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
    c.font = CELL_FONT
    c.alignment = CENTER
    c.border = BORDER
    # B, C: 待填
    for col in (2, 3):
        style_input(ws1.cell(row=row, column=col))
    # D: 备注
    style_input(ws1.cell(row=row, column=4))

# 汇总行
sum_row = 5 + 60
ws1.cell(row=sum_row, column=1, value="合计 / 平均").font = Font(name="微软雅黑", size=10, bold=True)
ws1.cell(row=sum_row, column=1).fill = AUTO_FILL
ws1.cell(row=sum_row, column=1).border = BORDER
ws1.cell(row=sum_row, column=1).alignment = CENTER

ws1.cell(row=sum_row, column=2, value=f"=SUM(B5:B{sum_row-1})")
style_auto(ws1.cell(row=sum_row, column=2))

ws1.cell(row=sum_row, column=3, value=f"=AVERAGE(C5:C{sum_row-1})")
style_auto(ws1.cell(row=sum_row, column=3))

# 列宽
ws1.column_dimensions["A"].width = 16
ws1.column_dimensions["B"].width = 20
ws1.column_dimensions["C"].width = 22
ws1.column_dimensions["D"].width = 30

# 冻结
ws1.freeze_panes = "A5"


# ======================================================================
# 工作表 2：服务耗时
# ======================================================================
ws2 = wb.active = wb.create_sheet("表2_服务耗时")

ws2["A1"] = "表 2  服务过程耗时记录（50 条分散抽样）"
ws2["A1"].font = Font(name="微软雅黑", size=14, bold=True)
ws2.merge_cells("A1:F1")

ws2["A2"] = "📝 时间格式：hh:mm:ss（如 11:32:45）。服务耗时列自动计算秒数，不要手动填。"
ws2["A2"].font = NOTE_FONT
ws2.merge_cells("A2:F2")

headers2 = ["序号", "所属 2 分钟区间", "抵达窗口时刻", "离开窗口时刻", "服务耗时 (秒)", "异常备注"]
for col, h in enumerate(headers2, start=1):
    cell = ws2.cell(row=4, column=col, value=h)
    style_header(cell)

# 30 个 2 分钟区间各抽 1 个 = 30 条，加 20 条补充 = 50 条
for i in range(50):
    row = 5 + i
    # A: 序号
    c = ws2.cell(row=row, column=1, value=i + 1)
    c.fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
    c.font = CELL_FONT
    c.alignment = CENTER
    c.border = BORDER
    # B: 所属 2 分钟区间（前 30 个预填，后 20 个空着）
    if i < 30:
        bin_start_min = 30 + i * 2
        bh1 = 11 + bin_start_min // 60
        bm1 = bin_start_min % 60
        bin_end_min = bin_start_min + 2
        bh2 = 11 + bin_end_min // 60
        bm2 = bin_end_min % 60
        c = ws2.cell(row=row, column=2, value=f"{bh1:02d}:{bm1:02d}-{bh2:02d}:{bm2:02d}")
        c.fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
        c.font = CELL_FONT
        c.alignment = CENTER
        c.border = BORDER
    else:
        style_input(ws2.cell(row=row, column=2))
    # C, D: 时间戳待填
    for col in (3, 4):
        cell = ws2.cell(row=row, column=col)
        style_input(cell)
        cell.number_format = "hh:mm:ss"
    # E: 服务耗时（自动计算秒数）
    cell = ws2.cell(row=row, column=5, value=f'=IF(AND(C{row}<>"",D{row}<>""),(D{row}-C{row})*86400,"")')
    style_auto(cell)
    cell.number_format = "0"
    # F: 备注
    style_input(ws2.cell(row=row, column=6))

# 汇总区
sum_row2 = 5 + 50 + 1
ws2.cell(row=sum_row2, column=1, value="📊 统计摘要").font = Font(name="微软雅黑", size=11, bold=True)
ws2.merge_cells(start_row=sum_row2, start_column=1, end_row=sum_row2, end_column=6)
ws2.cell(row=sum_row2, column=1).fill = AUTO_FILL
ws2.cell(row=sum_row2, column=1).alignment = LEFT

stats = [
    ("有效样本数 n", f'=COUNT(E5:E{sum_row2-2})'),
    ("最小服务耗时 (秒)", f'=IF(COUNT(E5:E{sum_row2-2})>0,MIN(E5:E{sum_row2-2}),"")'),
    ("最大服务耗时 (秒)", f'=IF(COUNT(E5:E{sum_row2-2})>0,MAX(E5:E{sum_row2-2}),"")'),
    ("平均服务耗时 (秒)", f'=IF(COUNT(E5:E{sum_row2-2})>0,AVERAGE(E5:E{sum_row2-2}),"")'),
    ("服务耗时标准差", f'=IF(COUNT(E5:E{sum_row2-2})>1,STDEV(E5:E{sum_row2-2}),"")'),
]
for i, (label, formula) in enumerate(stats):
    r = sum_row2 + 1 + i
    cl = ws2.cell(row=r, column=1, value=label)
    cl.font = Font(name="微软雅黑", size=10, bold=True)
    cl.fill = AUTO_FILL
    cl.alignment = LEFT
    cl.border = BORDER
    ws2.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
    cv = ws2.cell(row=r, column=5, value=formula)
    style_auto(cv)
    cv.number_format = "0.00"

ws2.column_dimensions["A"].width = 8
ws2.column_dimensions["B"].width = 18
ws2.column_dimensions["C"].width = 18
ws2.column_dimensions["D"].width = 18
ws2.column_dimensions["E"].width = 16
ws2.column_dimensions["F"].width = 30
ws2.freeze_panes = "A5"


# ======================================================================
# 工作表 3：观测元数据
# ======================================================================
ws3 = wb.create_sheet("表3_观测元数据")

ws3["A1"] = "表 3  观测元数据"
ws3["A1"].font = Font(name="微软雅黑", size=14, bold=True)
ws3.merge_cells("A1:B1")

meta_items = [
    ("一、基本信息", None),
    ("观测日期", ""),
    ("星期几", ""),
    ("天气状况", ""),
    ("温度（℃）", ""),
    ("观测人员", ""),
    ("", None),
    ("二、场所信息", None),
    ("食堂名称", ""),
    ("观测窗口名称", ""),
    ("窗口售卖品类（如：拉面/麻辣烫/自选快餐）", ""),
    ("窗口在食堂内位置（如：东区1楼第3窗）", ""),
    ("窗口前空间是否充裕（可容纳排队人数上限）", ""),
    ("", None),
    ("三、窗口配置", None),
    ("服务台数量（应为 1，确认为单窗口）", ""),
    ("服务员人数", ""),
    ("服务员分工（点餐/打菜/收银是否同一人）", ""),
    ("是否支持移动支付", ""),
    ("是否有自助取餐环节", ""),
    ("", None),
    ("四、竞争环境", None),
    ("同食堂内类似品类窗口数量", ""),
    ("最近的竞争窗口距离（米）", ""),
    ("观测窗口是否为食堂内最热门窗口（主观判断）", ""),
    ("", None),
    ("五、观测设备", None),
    ("视频拍摄设备型号", ""),
    ("视频分辨率/帧率", ""),
    ("机位距离窗口距离（米）", ""),
    ("画面是否同时包含队尾与窗口", ""),
    ("", None),
    ("六、异常事件清单（按发生时间填）", None),
    ("时间", "事件描述"),
]

cur_row = 3
for label, _ in meta_items:
    if label.startswith(("一、", "二、", "三、", "四、", "五、", "六、")):
        c = ws3.cell(row=cur_row, column=1, value=label)
        c.font = Font(name="微软雅黑", size=11, bold=True, color="FFFFFF")
        c.fill = HEADER_FILL
        c.alignment = LEFT
        c.border = BORDER
        ws3.merge_cells(start_row=cur_row, start_column=1, end_row=cur_row, end_column=2)
    elif label == "":
        pass  # 空行
    elif label == "时间":
        # 异常事件表头
        c = ws3.cell(row=cur_row, column=1, value="时间")
        style_header(c)
        c = ws3.cell(row=cur_row, column=2, value="事件描述")
        style_header(c)
    else:
        cl = ws3.cell(row=cur_row, column=1, value=label)
        cl.font = Font(name="微软雅黑", size=10, bold=True)
        cl.fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
        cl.alignment = LEFT
        cl.border = BORDER
        style_input(ws3.cell(row=cur_row, column=2))
    cur_row += 1

# 异常事件预留 10 行
for _ in range(10):
    style_input(ws3.cell(row=cur_row, column=1))
    style_input(ws3.cell(row=cur_row, column=2))
    cur_row += 1

ws3.column_dimensions["A"].width = 40
ws3.column_dimensions["B"].width = 50


# ======================================================================
# 工作表 4：自动汇总
# ======================================================================
ws4 = wb.create_sheet("自动汇总")

ws4["A1"] = "自动汇总：排队论核心参数"
ws4["A1"].font = Font(name="微软雅黑", size=14, bold=True)
ws4.merge_cells("A1:C1")

ws4["A2"] = "🔵 蓝色单元格全部自动计算。填完表 1、表 2 后这里直接给出 λ、μ、ρ。"
ws4["A2"].font = NOTE_FONT
ws4.merge_cells("A2:C2")

# 表头
ws4["A4"] = "参数"
ws4["B4"] = "数值"
ws4["C4"] = "说明"
for col in ("A4", "B4", "C4"):
    style_header(ws4[col])

# 公式行
# 注意行号映射（受空行/标题行影响）：
#   B5  观测总分钟数
#   B6  总到达人数
#   B7  λ (人/分钟)
#   B8  λ (人/秒)
#   B10 有效服务样本数 n
#   B11 平均服务时间 E[S]
#   B12 服务时间标准差
#   B13 μ (人/秒)
#   B14 μ (人/分钟)
#   B16 ρ
#   B17 是否稳态
#   B19 标题行【M/M/1 理论指标】
#   B20 P0
#   B21 L
#   B22 Lq
#   B23 W (秒)
#   B24 Wq (秒)
#   B25 Wq (分钟)
calc_items = [
    ("观测总分钟数", "=COUNT('表1_到达数据'!B5:B64)", "应为 60（如缺少则有未填的分钟）"),
    ("总到达人数", "=SUM('表1_到达数据'!B5:B64)", "全部 60 分钟内进入队尾的总人数"),
    ("到达率 λ (人/分钟)", "=B6/B5", "λ = 总到达人数 / 总观测分钟数"),
    ("到达率 λ (人/秒)", "=B7/60", "用于与服务率单位统一"),
    ("", "", ""),
    ("有效服务样本数 n", "=COUNT('表2_服务耗时'!E5:E54)", "应为 50（不足时分布检验把握度下降）"),
    ("平均服务时间 E[S] (秒)", "=IF(B10>0,AVERAGE('表2_服务耗时'!E5:E54),\"\")", "服务时间的样本均值"),
    ("服务时间标准差 (秒)", "=IF(B10>1,STDEV('表2_服务耗时'!E5:E54),\"\")", "若 ≈ 均值，则指数分布假设较强"),
    ("服务率 μ (人/秒)", "=IF(B11>0,1/B11,\"\")", "μ = 1 / E[S]"),
    ("服务率 μ (人/分钟)", "=IF(B11>0,60/B11,\"\")", "与 λ 同单位便于比较"),
    ("", "", ""),
    ("系统利用率 ρ = λ/μ", "=IF(AND(B7<>\"\",B14<>\"\",B14>0),B7/B14,\"\")", "必须 < 1 才能稳态"),
    ("是否稳态 (ρ<1)", '=IF(B16="","",IF(B16<1,"✓ 稳态","✗ 非稳态：队列将无限增长"))', "ρ ≥ 1 时 M/M/1 公式不适用"),
    ("", "", ""),
    ("【M/M/1 理论指标（仅在稳态时有效）】", "", ""),
    ("系统空闲概率 P0 = 1-ρ", '=IF(AND(B16<>"",B16<1),1-B16,"")', "窗口完全空闲的概率"),
    ("平均队长 L (含正在服务者)", '=IF(AND(B16<>"",B16<1),B16/(1-B16),"")', "L = ρ / (1-ρ)"),
    ("平均排队长 Lq (不含服务者)", '=IF(AND(B16<>"",B16<1),B16^2/(1-B16),"")', "Lq = ρ² / (1-ρ)"),
    ("平均逗留时间 W (秒)", '=IF(AND(B21<>"",B8<>"",B8>0),B21/B8,"")', "W = L / λ（λ 用人/秒，得秒）"),
    ("平均等待时间 Wq (秒)", '=IF(AND(B22<>"",B8<>"",B8>0),B22/B8,"")', "Wq = Lq / λ（λ 用人/秒，得秒）"),
    ("平均等待时间 Wq (分钟)", '=IF(B24<>"",B24/60,"")', "便于直觉理解"),
]

cur = 5
for label, formula, note in calc_items:
    if label == "":
        cur += 1
        continue
    if label.startswith("【"):
        c = ws4.cell(row=cur, column=1, value=label)
        c.font = Font(name="微软雅黑", size=11, bold=True, color="FFFFFF")
        c.fill = HEADER_FILL
        c.alignment = LEFT
        c.border = BORDER
        ws4.merge_cells(start_row=cur, start_column=1, end_row=cur, end_column=3)
        cur += 1
        continue
    cl = ws4.cell(row=cur, column=1, value=label)
    cl.font = Font(name="微软雅黑", size=10, bold=True)
    cl.fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
    cl.alignment = LEFT
    cl.border = BORDER
    cv = ws4.cell(row=cur, column=2, value=formula)
    style_auto(cv)
    cv.number_format = "0.0000"
    cn = ws4.cell(row=cur, column=3, value=note)
    cn.font = NOTE_FONT
    cn.alignment = LEFT
    cn.border = BORDER
    cn.fill = PatternFill(start_color="FAFAFA", end_color="FAFAFA", fill_type="solid")
    cur += 1

ws4.column_dimensions["A"].width = 32
ws4.column_dimensions["B"].width = 18
ws4.column_dimensions["C"].width = 50


# ======================================================================
# 工作表 5：分布检验辅助
# ======================================================================
ws5 = wb.create_sheet("分布检验辅助")

ws5["A1"] = "分布检验辅助：频数表与卡方检验准备"
ws5["A1"].font = Font(name="微软雅黑", size=14, bold=True)
ws5.merge_cells("A1:F1")

ws5["A2"] = "📊 自动生成频数表，可直接用于 Excel 直方图或 Python K-S 检验输入。"
ws5["A2"].font = NOTE_FONT
ws5.merge_cells("A2:F2")

# A. 到达人数频数表（验证泊松）
ws5["A4"] = "A. 每分钟到达人数频数表（验证 Poisson(λ) 假设）"
ws5["A4"].font = Font(name="微软雅黑", size=12, bold=True, color="FFFFFF")
ws5["A4"].fill = HEADER_FILL
ws5.merge_cells("A4:C4")

headers_a = ["每分钟到达人数 k", "观测频数（实际出现次数）", "理论频数（泊松预期 × 60）"]
for col, h in enumerate(headers_a, start=1):
    cell = ws5.cell(row=5, column=col, value=h)
    style_header(cell)

# k = 0..15
for k in range(16):
    row = 6 + k
    ws5.cell(row=row, column=1, value=k).fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
    ws5.cell(row=row, column=1).font = CELL_FONT
    ws5.cell(row=row, column=1).alignment = CENTER
    ws5.cell(row=row, column=1).border = BORDER
    # 观测频数 = COUNTIF
    cell = ws5.cell(row=row, column=2, value=f"=COUNTIF('表1_到达数据'!B5:B64,A{row})")
    style_auto(cell)
    # 理论频数 = POISSON.DIST(k, λ, FALSE) * 60
    cell = ws5.cell(row=row, column=3, value=f'=IF(\'自动汇总\'!B7<>"",POISSON.DIST(A{row},\'自动汇总\'!B7,FALSE)*60,"")')
    style_auto(cell)
    cell.number_format = "0.00"

# B. 服务耗时频数表（验证指数）
b_start = 6 + 16 + 2
ws5.cell(row=b_start - 1, column=1, value="B. 服务耗时分箱频数表（验证 Exp(μ) 假设）").font = Font(name="微软雅黑", size=12, bold=True, color="FFFFFF")
ws5.cell(row=b_start - 1, column=1).fill = HEADER_FILL
ws5.merge_cells(start_row=b_start - 1, start_column=1, end_row=b_start - 1, end_column=4)

headers_b = ["分箱下界 (秒)", "分箱上界 (秒)", "观测频数", "理论频数（指数 × 50）"]
for col, h in enumerate(headers_b, start=1):
    cell = ws5.cell(row=b_start, column=col, value=h)
    style_header(cell)

# 12 个分箱：0-30, 30-60, ..., 330-360
bin_width = 30
for i in range(12):
    row = b_start + 1 + i
    low = i * bin_width
    high = (i + 1) * bin_width
    ws5.cell(row=row, column=1, value=low)
    ws5.cell(row=row, column=2, value=high)
    for c_idx in (1, 2):
        cell = ws5.cell(row=row, column=c_idx)
        cell.fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
        cell.font = CELL_FONT
        cell.alignment = CENTER
        cell.border = BORDER
    # 观测频数
    cell = ws5.cell(row=row, column=3, value=f'=COUNTIFS(\'表2_服务耗时\'!E5:E54,">="&A{row},\'表2_服务耗时\'!E5:E54,"<"&B{row})')
    style_auto(cell)
    # 理论频数（指数分布 CDF 差值 × 样本量）
    cell = ws5.cell(row=row, column=4, value=f'=IF(\'自动汇总\'!B13<>"",(EXP(-\'自动汇总\'!B13*A{row})-EXP(-\'自动汇总\'!B13*B{row}))*50,"")')
    style_auto(cell)
    cell.number_format = "0.00"

# 提示行
hint_row = b_start + 1 + 12 + 2
hint = ws5.cell(row=hint_row, column=1, value="💡 提示：将 A、B 两表的「观测频数」与「理论频数」做对比，若两列趋势一致，则分布假设成立。论文中可：①画对比柱状图；②做 χ² 检验或 K-S 检验（推荐用 Python 的 scipy.stats.kstest）。")
hint.font = Font(name="微软雅黑", size=10, italic=True, color="C00000")
hint.alignment = LEFT
ws5.merge_cells(start_row=hint_row, start_column=1, end_row=hint_row, end_column=4)

ws5.column_dimensions["A"].width = 20
ws5.column_dimensions["B"].width = 20
ws5.column_dimensions["C"].width = 22
ws5.column_dimensions["D"].width = 26


# ---------- 把表 1 设为打开时默认显示的表 ----------
wb.active = 0

# ---------- 保存 ----------
output_path = r"c:\Users\s8468\Desktop\math\数据采集工具包\排队观测数据表.xlsx"
wb.save(output_path)
print(f"✅ Excel 模板已生成：{output_path}")
print(f"   工作表数量: {len(wb.sheetnames)}")
print(f"   工作表清单: {wb.sheetnames}")
