"""食堂排队观测助手 - CLI 实时数据采集工具

适用场景：单窗口 M/M/1，工作日午餐高峰 60 分钟现场观测

三事件模型：
  - arrive       人到达队尾
  - start_service 人走到窗口开始点餐
  - leave        人取餐离开

特性：
  - 每个事件实时落盘（JSONL），防止程序崩溃丢数据
  - 撤销机制（最多撤销 10 步）
  - 异常事件标记
  - 结束时自动导出到 排队观测数据表.xlsx

用法：
  python queue_observer.py            # 全新会话
  python queue_observer.py --resume   # 恢复未完成会话
  python queue_observer.py --replay <events.jsonl>  # 从已有事件流重放（调试用）
"""

import os
import sys
import json
import io
import shutil
from datetime import datetime, timedelta
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional

# ---------- 平台兼容 ----------
def _setup_console():
    """在 Windows 上启用 UTF-8 输出和 ANSI 颜色。仅在 main 调用，避免模块导入时影响外层 stdout。"""
    if sys.platform == "win32":
        try:
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
            sys.stdin = io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8")
        except Exception:
            pass
        os.system("")  # 启用 Win10+ ANSI


# ---------- ANSI 颜色 ----------
class C:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    WHITE = "\033[37m"
    BG_BLUE = "\033[44m"
    BG_GREEN = "\033[42m"
    BG_RED = "\033[41m"


# ---------- 配置 ----------
SESSION_DIR = Path(__file__).parent / "observation_data"
SESSION_DIR.mkdir(exist_ok=True)
EXCEL_TEMPLATE = Path(__file__).parent / "排队观测数据表.xlsx"

SESSION_DURATION = timedelta(minutes=60)
UNDO_STACK_SIZE = 10
RECENT_EVENT_DISPLAY_N = 5


# ---------- 数据模型 ----------
@dataclass
class Person:
    """一个被观测的顾客"""
    id: int
    arrive_at: datetime
    start_service_at: Optional[datetime] = None
    leave_at: Optional[datetime] = None

    @property
    def wait_seconds(self) -> Optional[float]:
        if self.start_service_at:
            return (self.start_service_at - self.arrive_at).total_seconds()
        return None

    @property
    def service_seconds(self) -> Optional[float]:
        if self.leave_at and self.start_service_at:
            return (self.leave_at - self.start_service_at).total_seconds()
        return None

    @property
    def total_seconds(self) -> Optional[float]:
        if self.leave_at:
            return (self.leave_at - self.arrive_at).total_seconds()
        return None

    @property
    def status(self) -> str:
        if self.leave_at:
            return "left"
        if self.start_service_at:
            return "serving"
        return "waiting"


@dataclass
class Event:
    """单个事件，用于持久化与重放"""
    timestamp: str  # ISO 格式
    event_type: str  # arrive / start_service / leave / anomaly / session_start / session_end
    person_id: Optional[int] = None
    note: Optional[str] = None
    undone: bool = False  # 标记是否被后续撤销

    def to_dict(self) -> dict:
        return asdict(self)


# ---------- 会话状态 ----------
class Session:
    def __init__(self, session_id: str):
        self.session_id = session_id
        self.start_time: Optional[datetime] = None
        self.people: dict[int, Person] = {}
        self.next_id: int = 1
        self.events: list[Event] = []
        self.event_log_path = SESSION_DIR / f"{session_id}_events.jsonl"
        self.text_log_path = SESSION_DIR / f"{session_id}_log.txt"

    # ---- 事件追加（同时持久化） ----
    def _append_event(self, ev: Event):
        self.events.append(ev)
        with open(self.event_log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(ev.to_dict(), ensure_ascii=False) + "\n")
        with open(self.text_log_path, "a", encoding="utf-8") as f:
            t = datetime.fromisoformat(ev.timestamp).strftime("%H:%M:%S")
            if ev.event_type == "arrive":
                f.write(f"{t}  #{ev.person_id:>3} 到达\n")
            elif ev.event_type == "start_service":
                f.write(f"{t}  #{ev.person_id:>3} 开始服务\n")
            elif ev.event_type == "leave":
                p = self.people.get(ev.person_id)
                if p and p.total_seconds:
                    f.write(f"{t}  #{ev.person_id:>3} 离开 (等{int(p.wait_seconds or 0)}s, 服务{int(p.service_seconds or 0)}s)\n")
                else:
                    f.write(f"{t}  #{ev.person_id:>3} 离开\n")
            elif ev.event_type == "anomaly":
                f.write(f"{t}  ⚠ 异常: {ev.note}\n")
            elif ev.event_type == "session_start":
                f.write(f"{t}  ▶ 会话开始\n")
            elif ev.event_type == "session_end":
                f.write(f"{t}  ■ 会话结束\n")

    # ---- 核心命令 ----
    def cmd_arrive(self) -> tuple[bool, str]:
        now = datetime.now()
        pid = self.next_id
        self.next_id += 1
        self.people[pid] = Person(id=pid, arrive_at=now)
        self._append_event(Event(timestamp=now.isoformat(), event_type="arrive", person_id=pid))
        return True, f"✓ #{pid} 到达"

    def cmd_start_service(self, pid: int) -> tuple[bool, str]:
        if pid not in self.people:
            return False, f"✗ 编号 #{pid} 不存在"
        p = self.people[pid]
        if p.start_service_at:
            return False, f"✗ #{pid} 已经开始服务"
        if p.leave_at:
            return False, f"✗ #{pid} 已离开"
        now = datetime.now()
        p.start_service_at = now
        self._append_event(Event(timestamp=now.isoformat(), event_type="start_service", person_id=pid))
        return True, f"✓ #{pid} 开始服务（等待了 {int(p.wait_seconds)}s）"

    def cmd_leave(self, pid: int) -> tuple[bool, str]:
        if pid not in self.people:
            return False, f"✗ 编号 #{pid} 不存在"
        p = self.people[pid]
        if p.leave_at:
            return False, f"✗ #{pid} 已离开"
        now = datetime.now()
        # 若未记录开始服务，自动推断（用 max(到达时刻, 前一个人离开时刻)）
        if not p.start_service_at:
            # FIFO 推断：前面所有未离开的人
            prev_left_times = [
                self.people[other_id].leave_at
                for other_id in self.people
                if other_id < pid and self.people[other_id].leave_at
            ]
            inferred_start = p.arrive_at
            if prev_left_times:
                latest = max(prev_left_times)
                inferred_start = max(p.arrive_at, latest)
            p.start_service_at = inferred_start
            self._append_event(Event(
                timestamp=inferred_start.isoformat(),
                event_type="start_service",
                person_id=pid,
                note="auto-inferred",
            ))
        p.leave_at = now
        self._append_event(Event(timestamp=now.isoformat(), event_type="leave", person_id=pid))
        wait = int(p.wait_seconds or 0)
        serve = int(p.service_seconds or 0)
        return True, f"✓ #{pid} 离开（等 {wait}s, 服务 {serve}s）"

    def cmd_anomaly(self, note: str) -> tuple[bool, str]:
        now = datetime.now()
        self._append_event(Event(timestamp=now.isoformat(), event_type="anomaly", note=note))
        return True, f"✓ 已记录异常: {note}"

    def cmd_undo(self) -> tuple[bool, str]:
        # 找最后一个未被撤销且非 session/undo 类型的事件
        for i in range(len(self.events) - 1, -1, -1):
            ev = self.events[i]
            if ev.undone:
                continue
            if ev.event_type in ("session_start", "session_end", "undo"):
                continue
            # 回退状态
            if ev.event_type == "arrive":
                pid = ev.person_id
                if pid in self.people:
                    del self.people[pid]
                if pid == self.next_id - 1:
                    self.next_id -= 1
            elif ev.event_type == "start_service":
                pid = ev.person_id
                if pid in self.people:
                    self.people[pid].start_service_at = None
            elif ev.event_type == "leave":
                pid = ev.person_id
                if pid in self.people:
                    self.people[pid].leave_at = None
            elif ev.event_type == "anomaly":
                pass  # 异常只是日志
            ev.undone = True
            # 持久化撤销标记
            now = datetime.now()
            self._append_event(Event(
                timestamp=now.isoformat(),
                event_type="undo",
                person_id=ev.person_id,
                note=f"undo:{ev.event_type}@{ev.timestamp}",
            ))
            return True, f"↶ 已撤销: {ev.event_type} #{ev.person_id or ''}"
        return False, "✗ 没有可撤销的事件"

    # ---- 派生数据 ----
    def queue_in_order(self) -> list[Person]:
        """当前队列中的人（包括正在服务的），按 id 升序（即 FIFO 顺序）"""
        return sorted(
            (p for p in self.people.values() if not p.leave_at),
            key=lambda p: p.id,
        )

    def currently_serving(self) -> Optional[Person]:
        for p in self.queue_in_order():
            if p.status == "serving":
                return p
        return None

    def left_count(self) -> int:
        return sum(1 for p in self.people.values() if p.leave_at)

    def left_with_service(self) -> list[Person]:
        return [p for p in self.people.values() if p.service_seconds is not None]

    def current_lambda_per_min(self) -> Optional[float]:
        if not self.start_time:
            return None
        elapsed_min = (datetime.now() - self.start_time).total_seconds() / 60
        if elapsed_min < 0.5:
            return None
        return len(self.people) / elapsed_min

    def current_mean_service(self) -> Optional[float]:
        served = self.left_with_service()
        if not served:
            return None
        return sum(p.service_seconds for p in served) / len(served)

    def current_rho(self) -> Optional[float]:
        lam = self.current_lambda_per_min()
        mean_serv = self.current_mean_service()
        if not lam or not mean_serv:
            return None
        mu_per_min = 60 / mean_serv
        return lam / mu_per_min if mu_per_min > 0 else None

    def remaining_time(self) -> timedelta:
        if not self.start_time:
            return SESSION_DURATION
        elapsed = datetime.now() - self.start_time
        rem = SESSION_DURATION - elapsed
        return rem if rem.total_seconds() > 0 else timedelta(0)

    def recent_events(self, n: int) -> list[Event]:
        return [ev for ev in self.events if not ev.undone and ev.event_type not in ("session_start", "session_end", "undo")][-n:]


# ---------- 显示渲染 ----------
def clear_screen():
    os.system("cls" if sys.platform == "win32" else "clear")


def fmt_td(td: timedelta) -> str:
    s = int(td.total_seconds())
    return f"{s // 60:02d}:{s % 60:02d}"


def render_screen(session: Session, last_message: str = ""):
    clear_screen()
    width = 70

    # 顶栏
    rem = session.remaining_time()
    elapsed = SESSION_DURATION - rem
    rem_str = fmt_td(rem)
    elapsed_str = fmt_td(elapsed)
    over = rem.total_seconds() <= 0
    rec_label = f"{C.RED}● 超时" if over else f"{C.GREEN}● 录制中"
    print(f"{C.BG_BLUE}{C.BOLD}{C.WHITE}{'═' * width}{C.RESET}")
    title = f"  🍱 食堂排队观测助手  │ 已用 {elapsed_str} │ 剩余 {rem_str} │ {rec_label}{C.RESET}"
    print(f"{C.BG_BLUE}{C.BOLD}{C.WHITE}{title:<{width + 30}}{C.RESET}")
    print(f"{C.BG_BLUE}{C.BOLD}{C.WHITE}{'═' * width}{C.RESET}")

    # 实时统计
    print()
    print(f"  {C.BOLD}📊 实时统计{C.RESET}")
    arrived = len(session.people)
    serving = session.currently_serving()
    queue_len = len(session.queue_in_order())
    left = session.left_count()
    lam = session.current_lambda_per_min()
    mean_serv = session.current_mean_service()
    rho = session.current_rho()

    print(f"    累计到达: {C.CYAN}{arrived:>3d}{C.RESET} 人        当前队长: {C.CYAN}{queue_len:>3d}{C.RESET} 人")
    serving_str = f"#{serving.id}" if serving else "—"
    print(f"    正在服务: {C.YELLOW}{serving_str:>4s}{C.RESET}        已离开:    {C.GREEN}{left:>3d}{C.RESET} 人")
    lam_s = f"{lam:.2f}" if lam else "—"
    serv_s = f"{int(mean_serv)}s" if mean_serv else "—"
    rho_s = f"{rho:.2f}" if rho else "—"
    rho_color = C.GREEN if (rho is None or rho < 1) else C.RED
    print(f"    λ̂ = {lam_s:>5s} 人/分    Ê[S] = {serv_s:>5s}    ρ̂ = {rho_color}{rho_s:>5s}{C.RESET}")

    # 队列
    print()
    print(f"  {C.BOLD}⏳ 队列中（FIFO 顺序）{C.RESET}")
    queue = session.queue_in_order()
    if not queue:
        print(f"    {C.DIM}（空）{C.RESET}")
    else:
        now = datetime.now()
        for p in queue:
            if p.status == "serving":
                elapsed_s = int((now - p.start_service_at).total_seconds())
                print(f"    {C.YELLOW}#{p.id:<3d}{C.RESET} 服务中 ({elapsed_s}s)")
            else:
                wait_s = int((now - p.arrive_at).total_seconds())
                print(f"    {C.CYAN}#{p.id:<3d}{C.RESET} 等待中 ({wait_s}s)")

    # 最近事件
    print()
    print(f"  {C.BOLD}📝 最近 {RECENT_EVENT_DISPLAY_N} 个事件{C.RESET}")
    recent = session.recent_events(RECENT_EVENT_DISPLAY_N)
    if not recent:
        print(f"    {C.DIM}（暂无）{C.RESET}")
    else:
        for ev in reversed(recent):
            t = datetime.fromisoformat(ev.timestamp).strftime("%H:%M:%S")
            if ev.event_type == "arrive":
                print(f"    {C.DIM}{t}{C.RESET}  #{ev.person_id} 到达")
            elif ev.event_type == "start_service":
                print(f"    {C.DIM}{t}{C.RESET}  #{ev.person_id} 开始服务")
            elif ev.event_type == "leave":
                p = session.people.get(ev.person_id)
                if p and p.total_seconds:
                    print(f"    {C.DIM}{t}{C.RESET}  #{ev.person_id} 离开 (等{int(p.wait_seconds or 0)}s, 服务{int(p.service_seconds or 0)}s)")
                else:
                    print(f"    {C.DIM}{t}{C.RESET}  #{ev.person_id} 离开")
            elif ev.event_type == "anomaly":
                print(f"    {C.DIM}{t}{C.RESET}  {C.RED}⚠ {ev.note}{C.RESET}")

    # 上一条消息
    print()
    print(f"  {'─' * (width - 4)}")
    if last_message:
        msg_color = C.GREEN if last_message.startswith("✓") else (C.RED if last_message.startswith("✗") else C.YELLOW)
        print(f"  {msg_color}{last_message}{C.RESET}")
    else:
        print()

    # 命令提示
    print(f"  {C.DIM}[Enter] 新到达 │ [s N] N号开始 │ [N] N号离开{C.RESET}")
    print(f"  {C.DIM}[e 文字] 异常 │ [u] 撤销 │ [q] 详情 │ [x] 结束{C.RESET}")
    print(f"  > ", end="", flush=True)


def render_details(session: Session):
    """按 q 查看详细队列状态"""
    clear_screen()
    print(f"{C.BOLD}═══ 详细队列状态 ═══{C.RESET}\n")

    print(f"{C.BOLD}所有顾客（按编号）：{C.RESET}")
    print(f"{'ID':>4} | {'到达':>8} | {'开始服务':>8} | {'离开':>8} | {'等待s':>6} | {'服务s':>6} | {'状态':>6}")
    print("-" * 70)
    for pid in sorted(session.people.keys()):
        p = session.people[pid]
        a = p.arrive_at.strftime("%H:%M:%S") if p.arrive_at else "—"
        s = p.start_service_at.strftime("%H:%M:%S") if p.start_service_at else "—"
        l = p.leave_at.strftime("%H:%M:%S") if p.leave_at else "—"
        w = f"{int(p.wait_seconds)}" if p.wait_seconds is not None else "—"
        ss = f"{int(p.service_seconds)}" if p.service_seconds is not None else "—"
        st = {"waiting": "等待", "serving": "服务中", "left": "已离开"}[p.status]
        print(f"{pid:>4} | {a:>8} | {s:>8} | {l:>8} | {w:>6} | {ss:>6} | {st:>6}")

    input(f"\n{C.DIM}按 Enter 返回...{C.RESET}")


# ---------- 命令解析 ----------
def parse_and_execute(session: Session, raw: str) -> tuple[bool, str, bool]:
    """返回 (success, message, should_exit)"""
    cmd = raw.strip()
    if cmd == "":
        ok, msg = session.cmd_arrive()
        return ok, msg, False
    if cmd.lower() == "u":
        ok, msg = session.cmd_undo()
        return ok, msg, False
    if cmd.lower() == "q":
        return True, "__details__", False
    if cmd.lower() == "x":
        return True, "__exit__", True
    if cmd.lower().startswith("s "):
        rest = cmd[2:].strip()
        try:
            pid = int(rest)
        except ValueError:
            return False, f"✗ 's' 后面需要数字编号", False
        ok, msg = session.cmd_start_service(pid)
        return ok, msg, False
    if cmd.lower().startswith("e "):
        note = cmd[2:].strip()
        if not note:
            return False, "✗ 'e' 后面需要异常描述", False
        ok, msg = session.cmd_anomaly(note)
        return ok, msg, False
    # 纯数字 = 该编号离开
    try:
        pid = int(cmd)
        ok, msg = session.cmd_leave(pid)
        return ok, msg, False
    except ValueError:
        return False, f"✗ 无法识别的命令: {cmd!r}", False


# ---------- 会话恢复 ----------
def find_resumable_sessions() -> list[Path]:
    """查找未完成的会话（events.jsonl 最后一行不是 session_end）"""
    candidates = []
    for f in SESSION_DIR.glob("*_events.jsonl"):
        try:
            with open(f, encoding="utf-8") as fp:
                lines = fp.readlines()
            if not lines:
                continue
            last = json.loads(lines[-1])
            if last.get("event_type") != "session_end":
                candidates.append(f)
        except Exception:
            continue
    return sorted(candidates, key=lambda p: p.stat().st_mtime, reverse=True)


def replay_session(events_file: Path) -> Session:
    """从事件流重建会话状态"""
    session_id = events_file.stem.replace("_events", "")
    s = Session(session_id)
    # 不要让 _append_event 重复写入，所以重定向写入路径到临时位置
    real_log = s.event_log_path
    real_text = s.text_log_path
    tmp = SESSION_DIR / f".replay_tmp_{session_id}"
    s.event_log_path = tmp.with_suffix(".jsonl")
    s.text_log_path = tmp.with_suffix(".txt")
    # 清空临时文件
    if s.event_log_path.exists():
        s.event_log_path.unlink()
    if s.text_log_path.exists():
        s.text_log_path.unlink()

    with open(events_file, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            d = json.loads(line)
            ev = Event(**d)
            # 重放：直接修改内存状态，不再触发持久化
            ts = datetime.fromisoformat(ev.timestamp)
            if ev.event_type == "session_start":
                s.start_time = ts
            elif ev.event_type == "arrive" and not ev.undone:
                s.people[ev.person_id] = Person(id=ev.person_id, arrive_at=ts)
                if ev.person_id >= s.next_id:
                    s.next_id = ev.person_id + 1
            elif ev.event_type == "start_service" and not ev.undone:
                if ev.person_id in s.people:
                    s.people[ev.person_id].start_service_at = ts
            elif ev.event_type == "leave" and not ev.undone:
                if ev.person_id in s.people:
                    s.people[ev.person_id].leave_at = ts
            elif ev.event_type == "undo":
                # 找对应被撤销的事件并标记
                pass  # 已经在 events 中标记了
            s.events.append(ev)

    # 标记被撤销的事件
    undo_targets = []
    for ev in s.events:
        if ev.event_type == "undo" and ev.note:
            target_type = ev.note.split(":")[1].split("@")[0]
            target_time = ev.note.split("@")[1]
            for other in s.events:
                if (other.event_type == target_type
                        and other.timestamp == target_time
                        and not other.undone):
                    other.undone = True
                    break

    # 恢复真实文件路径
    s.event_log_path = real_log
    s.text_log_path = real_text
    # 删除临时文件
    if (tmp.with_suffix(".jsonl")).exists():
        (tmp.with_suffix(".jsonl")).unlink()
    if (tmp.with_suffix(".txt")).exists():
        (tmp.with_suffix(".txt")).unlink()
    return s


# ---------- Excel 导出 ----------
def export_to_excel(session: Session) -> Path:
    """将会话数据填入 排队观测数据表.xlsx 副本"""
    try:
        from openpyxl import load_workbook
    except ImportError:
        print(f"{C.RED}✗ 缺少 openpyxl 库，请运行: pip install openpyxl{C.RESET}")
        return None

    if not EXCEL_TEMPLATE.exists():
        print(f"{C.RED}✗ 未找到模板: {EXCEL_TEMPLATE}{C.RESET}")
        return None

    output = EXCEL_TEMPLATE.parent / f"排队观测数据表_{session.session_id}.xlsx"
    shutil.copy(EXCEL_TEMPLATE, output)
    wb = load_workbook(output)

    # ===== 表1：每分钟到达人数 + 队长 =====
    ws1 = wb["表1_到达数据"]
    if not session.start_time:
        return output
    # 60 分钟，每分钟一格
    # 计算每分钟到达人数 + 该分钟末队长
    minute_arrivals = [0] * 60
    minute_end_queue_lens = [0] * 60
    for p in session.people.values():
        if p.undone if hasattr(p, "undone") else False:
            continue
        minute_idx = int((p.arrive_at - session.start_time).total_seconds() // 60)
        if 0 <= minute_idx < 60:
            minute_arrivals[minute_idx] += 1
    # 每分钟末队长
    for m in range(60):
        end_time = session.start_time + timedelta(minutes=m + 1) - timedelta(milliseconds=1)
        cnt = 0
        for p in session.people.values():
            if p.arrive_at <= end_time and (not p.leave_at or p.leave_at > end_time):
                cnt += 1
        minute_end_queue_lens[m] = cnt

    for i in range(60):
        ws1.cell(row=5 + i, column=2, value=minute_arrivals[i])
        ws1.cell(row=5 + i, column=3, value=minute_end_queue_lens[i])

    # ===== 表2：服务耗时（按 id 顺序填，最多 50 条） =====
    ws2 = wb["表2_服务耗时"]
    served = [p for p in session.people.values() if p.service_seconds is not None and p.start_service_at and p.leave_at]
    served.sort(key=lambda p: p.id)
    # 抽样：如果超过 50，按 id 等距抽样
    if len(served) > 50:
        step = len(served) / 50
        sampled = [served[int(i * step)] for i in range(50)]
    else:
        sampled = served[:50]

    for i, p in enumerate(sampled):
        row = 5 + i
        # C 列：抵达窗口时刻 (= start_service_at)
        # D 列：离开时刻
        # 我们填字符串 "hh:mm:ss"，Excel 会按时间格式识别
        ws2.cell(row=row, column=3, value=p.start_service_at.strftime("%H:%M:%S"))
        ws2.cell(row=row, column=4, value=p.leave_at.strftime("%H:%M:%S"))
        # E 列是自动公式，会算出秒数
        # F 列：异常备注（暂留空）

    # ===== 表3：观测元数据 - 异常事件 =====
    ws3 = wb["表3_观测元数据"]
    # 找到"六、异常事件清单"下方的空行
    anomaly_start_row = None
    for r in range(1, ws3.max_row + 1):
        cell_val = ws3.cell(row=r, column=1).value
        if cell_val and "时间" in str(cell_val) and ws3.cell(row=r, column=2).value == "事件描述":
            anomaly_start_row = r + 1
            break
    if anomaly_start_row:
        anomaly_events = [ev for ev in session.events if ev.event_type == "anomaly" and not ev.undone]
        for i, ev in enumerate(anomaly_events[:10]):
            t = datetime.fromisoformat(ev.timestamp).strftime("%H:%M:%S")
            ws3.cell(row=anomaly_start_row + i, column=1, value=t)
            ws3.cell(row=anomaly_start_row + i, column=2, value=ev.note)

    # 填日期
    if ws3.cell(row=4, column=1).value == "观测日期":
        ws3.cell(row=4, column=2, value=session.start_time.strftime("%Y-%m-%d"))

    wb.save(output)
    return output


# ---------- 主流程 ----------
def main():
    _setup_console()
    args = sys.argv[1:]
    resume_mode = "--resume" in args

    # 检查可恢复会话
    if resume_mode:
        candidates = find_resumable_sessions()
        if not candidates:
            print(f"{C.YELLOW}未找到可恢复会话{C.RESET}")
            sys.exit(0)
        print(f"{C.BOLD}找到 {len(candidates)} 个未完成会话：{C.RESET}")
        for i, f in enumerate(candidates):
            print(f"  [{i + 1}] {f.name}")
        choice = input("选择要恢复的会话编号（或回车放弃）: ").strip()
        if not choice.isdigit():
            sys.exit(0)
        idx = int(choice) - 1
        if not (0 <= idx < len(candidates)):
            print(f"{C.RED}无效选择{C.RESET}")
            sys.exit(1)
        session = replay_session(candidates[idx])
        print(f"{C.GREEN}已恢复会话: {session.session_id}{C.RESET}")
        print(f"  累计事件: {len(session.events)}, 人员: {len(session.people)}")
        input(f"{C.DIM}按 Enter 继续...{C.RESET}")
    else:
        # 检查是否有未完成的会话，提示
        candidates = find_resumable_sessions()
        if candidates:
            print(f"{C.YELLOW}⚠ 检测到 {len(candidates)} 个未完成会话，最近: {candidates[0].name}{C.RESET}")
            print(f"{C.YELLOW}  如需恢复，请退出后用: python queue_observer.py --resume{C.RESET}")
            input(f"{C.DIM}按 Enter 继续新会话...{C.RESET}")

        session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        session = Session(session_id)
        session.start_time = datetime.now()
        session._append_event(Event(
            timestamp=session.start_time.isoformat(),
            event_type="session_start",
        ))

    last_message = f"会话开始: {session.start_time.strftime('%Y-%m-%d %H:%M:%S')}"

    # 主循环
    while True:
        render_screen(session, last_message)
        try:
            raw = input()
        except (EOFError, KeyboardInterrupt):
            print(f"\n{C.YELLOW}捕获到中断{C.RESET}")
            confirm = input("是否结束会话并导出 Excel? [y/N]: ").strip().lower()
            if confirm == "y":
                break
            else:
                last_message = "继续会话"
                continue

        ok, msg, should_exit = parse_and_execute(session, raw)
        if msg == "__details__":
            render_details(session)
            last_message = ""
            continue
        if should_exit:
            break
        last_message = msg

    # 结束
    end_time = datetime.now()
    session._append_event(Event(
        timestamp=end_time.isoformat(),
        event_type="session_end",
    ))

    clear_screen()
    print(f"{C.BOLD}{C.GREEN}═══ 会话结束 ═══{C.RESET}\n")
    duration = end_time - session.start_time
    print(f"  会话 ID: {session.session_id}")
    print(f"  时长: {fmt_td(duration)}")
    print(f"  累计到达: {len(session.people)} 人")
    print(f"  已离开: {session.left_count()} 人")
    print(f"  有效服务样本: {len(session.left_with_service())}")
    print(f"  事件流日志: {session.event_log_path}")
    print(f"  文本日志:   {session.text_log_path}")

    print(f"\n{C.BOLD}正在导出 Excel...{C.RESET}")
    output = export_to_excel(session)
    if output:
        print(f"{C.GREEN}✓ 已导出: {output}{C.RESET}")
    else:
        print(f"{C.RED}✗ 导出失败{C.RESET}")


if __name__ == "__main__":
    main()
