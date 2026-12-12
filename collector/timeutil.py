"""KST 시각과 5분 구간(slot) 계산. 시간대 DB 없이 고정 오프셋 사용."""
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))


def now_kst() -> datetime:
    return datetime.now(KST)


def floor_slot(dt: datetime) -> datetime:
    """5분 단위로 내림하고 초·마이크로초를 0으로 만든다."""
    return dt.replace(minute=dt.minute - dt.minute % 5, second=0, microsecond=0)


def fmt(dt: datetime) -> str:
    """저장 형식 YYYY-MM-DDTHH:MM+09:00 (초 이하는 버린다)."""
    return dt.isoformat(timespec="minutes")


def parse_melon_time(day: str, hour: str) -> datetime:
    """멜론 표기 ("2026.12.10", "22:05")를 KST datetime으로 바꾼다."""
    return datetime.strptime(f"{day} {hour}", "%Y.%m.%d %H:%M").replace(tzinfo=KST)


NOON_WINDOW = ((12, 0), (13, 30))  # 일간 차트 5분 확인 구간 (양 끝 포함)


def in_noon_window(slot: datetime) -> bool:
    return NOON_WINDOW[0] <= (slot.hour, slot.minute) <= NOON_WINDOW[1]


def due_jobs(slot: datetime) -> set[str]:
    """구간 시작 시각에 실행할 작업 이름 집합.

    five: 매 5분. reports: 10분 단위(분 % 10 == 0).
    hourly: :00~:15 구간(정각 차트 확인). 이미 받았으면 호출 측이 건너뛴다.
    daily_check: 매시 :10 구간, 그리고 12:00~13:30에는 5분마다(멜론·지니·벅스 일간이 바뀌는 시간대).
        새 기준일이 아니면 호출 측이 저장하지 않는다.
    overseas: 매시 :20 구간(해외차트: 나라별 애플뮤직·아이튠즈).
    """
    jobs = {"five"}
    if slot.minute % 10 == 0:
        jobs.add("reports")
    if slot.minute < 20:
        jobs.add("hourly")
    if slot.minute == 10 or in_noon_window(slot):
        jobs.add("daily_check")
    if slot.minute == 20:
        jobs.add("overseas")
    return jobs
