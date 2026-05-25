"""数据加载与解析：从 events.jsonl 重建顾客对象。"""
import json
from datetime import datetime
from dataclasses import dataclass, field
from typing import Optional
from pathlib import Path


@dataclass
class Customer:
    pid: int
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
    def sojourn_seconds(self) -> Optional[float]:
        if self.leave_at:
            return (self.leave_at - self.arrive_at).total_seconds()
        return None

    @property
    def is_complete(self) -> bool:
        return all([self.arrive_at, self.start_service_at, self.leave_at])


@dataclass
class ObservationSession:
    start_time: datetime
    end_time: datetime
    customers: list[Customer] = field(default_factory=list)
    anomalies: list[tuple] = field(default_factory=list)  # (timestamp, note)

    @property
    def duration_seconds(self) -> float:
        return (self.end_time - self.start_time).total_seconds()

    @property
    def duration_minutes(self) -> float:
        return self.duration_seconds / 60

    @property
    def complete_customers(self) -> list[Customer]:
        return [c for c in self.customers if c.is_complete]


def load_session(jsonl_path: Path) -> ObservationSession:
    """从 events.jsonl 重建观测会话"""
    events = []
    with open(jsonl_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                events.append(json.loads(line))

    # 撤销标记
    undone = set()
    for ev in events:
        if ev["event_type"] == "undo" and ev.get("note"):
            undone.add(ev["note"][len("undo:"):])

    session_start = None
    session_end = None
    anomalies = []
    customers_map = {}

    for ev in events:
        et = ev["event_type"]
        t = datetime.fromisoformat(ev["timestamp"])
        if et == "session_start":
            session_start = t
        elif et == "session_end":
            session_end = t
        elif et == "anomaly":
            anomalies.append((t, ev.get("note", "")))
        elif et in ("undo",):
            continue
        else:
            if f"{et}@{ev['timestamp']}" in undone:
                continue
            pid = ev["person_id"]
            if pid not in customers_map:
                customers_map[pid] = Customer(pid=pid, arrive_at=t)
            c = customers_map[pid]
            if et == "arrive":
                c.arrive_at = t
            elif et == "start_service":
                c.start_service_at = t
            elif et == "leave":
                c.leave_at = t

    customers = sorted(customers_map.values(), key=lambda x: x.pid)
    return ObservationSession(
        start_time=session_start,
        end_time=session_end,
        customers=customers,
        anomalies=anomalies,
    )


if __name__ == "__main__":
    import sys, io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    data_path = Path(__file__).parent.parent / "data" / "20260522_113854_events.jsonl"
    session = load_session(data_path)
    print(f"会话开始: {session.start_time}")
    print(f"会话结束: {session.end_time}")
    print(f"总时长: {session.duration_minutes:.2f} 分钟")
    print(f"总人数: {len(session.customers)}")
    print(f"完整记录: {len(session.complete_customers)}")
    print(f"异常事件: {len(session.anomalies)}")
