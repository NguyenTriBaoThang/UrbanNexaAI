"""Acceptance check of the taste planner: twelve sample trips on the catalog. Reads the database only.

Run: python -m scripts.check_taste_planner [--real-routes]

Exit code 1 when a rule is broken. Without the flag no routing service is asked. `--real-routes` plans the couple's trip
alone and asks the configured routing service, which may cost money: 30 requests at most, retries included.
"""

import argparse
import sys
import time
from datetime import date, datetime, time as day_time, timedelta
from unittest.mock import patch

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.entities import POI, Experience
from app.repositories.experience_repository import ExperienceRepository
from app.schemas.m5_planner import GeoPoint, M5Top5Response, StructuredTripRequest, TripTaste
from app.services.evidence_service import utc_now
from app.services.m3.orchestrator import DEFAULT_CENTER
from app.services.m5 import verifier
from app.services.m5.candidates import LOCAL_TZ
from app.services.m5.optimizer import optimize_top5_from_db

ENOUGH_SAMPLES = 10  # of the twelve, with two plans or more
MAX_SECONDS = 5.0
MAX_REQUESTS = 30  # that leave for the routing service


def _sample(start: str, end: str, people: int, per_person_vnd: int, taste: dict, **more) -> dict:
    return {
        "hours": (start, end), "group_size": people, "budget_vnd": people * per_person_vnd,
        "taste": TripTaste(**taste), **more,
    }


# The couple and the group share hours, interests and budget per person: only who goes and the mood differ.
SAMPLES = {
    "một mình": _sample("08:00", "12:00", 1, 300_000, {"companions": "mot_minh", "likes": ["ca_phe", "lich_su"]}),
    "cặp đôi": _sample("17:00", "22:00", 2, 500_000, {"companions": "cap_doi", "likes": ["an_uong", "ca_phe"], "vibe": ["yen_tinh"]}),
    "nhóm bạn": _sample("17:00", "22:00", 4, 500_000, {"companions": "ban_be", "likes": ["an_uong", "ca_phe"], "vibe": ["dong_vui"]}),
    "gia đình có bé": _sample("08:30", "16:00", 4, 300_000, {"companions": "gia_dinh", "likes": ["vui_choi", "thien_nhien"]}),
    "cùng ba mẹ": _sample(
        "08:00", "14:00", 4, 300_000, {"companions": "nguoi_lon", "likes": ["an_uong", "tam_linh"], "pace": "thong_tha"}
    ),
    "người ở lâu": _sample("15:00", "21:00", 2, 300_000, {"identity": "o_lau", "likes": ["an_uong", "ca_phe"]}),
    "lần đầu tới": _sample("08:00", "17:00", 2, 500_000, {"identity": "lan_dau", "likes": ["lich_su", "an_uong"]}),
    "ăn chay": _sample("10:00", "19:00", 2, 300_000, {"vegetarian": True, "likes": ["an_uong", "ca_phe"]}),
    "trời mưa": _sample("13:00", "19:00", 2, 300_000, {"likes": ["ca_phe", "nghe_thuat"]}, indoor_only_if_rain=True),
    "ăn khuya": _sample("20:30", "23:45", 2, 300_000, {"likes": ["an_uong", "nhau"]}),
    "ngân sách thấp": _sample("10:00", "16:00", 1, 100_000, {"likes": ["an_uong", "ca_phe"]}),
    "không chọn gu": _sample("09:00", "17:00", 2, 500_000, {}),  # what the planner page sends when nothing is picked
}


def next_saturday(today: date) -> date:
    return today + timedelta(days=(5 - today.weekday()) % 7 or 7)


def build_request(name: str, day: date, *, real_routes: bool = False) -> StructuredTripRequest:
    sample = dict(SAMPLES[name])
    start, end = (datetime.combine(day, day_time.fromisoformat(hour), LOCAL_TZ) for hour in sample.pop("hours"))
    center = GeoPoint(latitude=DEFAULT_CENTER[0], longitude=DEFAULT_CENTER[1], label="Trung tâm Quận 1")
    return StructuredTripRequest(
        origin=center, destination=center, start_at=start, end_at=end, buffer_min=5,  # as the planner page and the chat ask
        verify_final_routes=real_routes, **sample,
    )


def run(db: Session, day: date) -> dict[str, M5Top5Response]:
    return {name: optimize_top5_from_db(db, build_request(name, day)) for name in SAMPLES}


def failures(db: Session, results: dict[str, M5Top5Response]) -> list[str]:
    """Every rule the results break, in words."""
    found = []
    enough = sum(len(result.plans) >= 2 for result in results.values())
    if enough < ENOUGH_SAMPLES:
        found.append(f"chỉ {enough}/{len(results)} yêu cầu có từ 2 phương án, cần {ENOUGH_SAMPLES}")
    found += [
        f"{name}: không có phương án mà thiếu lý do" for name, result in results.items()
        if not result.plans and not (result.fewer_than_five_reason or result.infeasibility_reasons)
    ]
    pair = ("cặp đôi", "nhóm bạn")
    missing = [name for name in pair if not results[name].plans]
    if missing:
        found.append(f"không so được cặp đôi với nhóm bạn: {', '.join(missing)} không có phương án")
    else:
        couple, group = ([stop.poi_id for stop in results[name].plans[0].stops] for name in pair)
        if couple == group:
            found.append("cặp đôi và nhóm bạn có phương án đầu giống nhau")
    repository = ExperienceRepository(db)
    for name, result in results.items():
        for stop in (stop for plan in result.plans for stop in plan.stops):
            if stop.cost_basis == "unknown" and stop.cost_vnd is not None:
                found.append(f"{name}: {stop.poi_name} chưa rõ giá mà vẫn có số tiền {stop.cost_vnd}")
            if stop.trust == "verified" and "verified" != (
                repository.experience_trust(db.get(Experience, stop.experience_id)) if stop.experience_id
                else repository.trust(db.get(POI, stop.poi_id))
            ):
                found.append(f"{name}: {stop.poi_name} ghi đã xác minh mà không có nguồn còn hạn")
    return list(dict.fromkeys(found))


def summary(results: dict[str, M5Top5Response]) -> str:
    enough = sum(len(result.plans) >= 2 for result in results.values())
    slowest = max(result.elapsed_ms for result in results.values()) / 1000
    stops = (stop for result in results.values() for plan in result.plans for stop in plan.stops)
    verified = len({(stop.poi_id, stop.experience_id) for stop in stops if stop.trust == "verified"})
    return (
        f"{enough}/{len(results)} yêu cầu có từ 2 phương án, chậm nhất {slowest:.2f} giây\n"
        f"Đã đối chiếu nguồn của {verified} điểm ghi đã xác minh. REAL_DATA_ONLY {'bật' if settings.real_data_only else 'tắt'}"
    )


def show(name: str, result: M5Top5Response) -> None:
    print(f"\n{name}: {len(result.plans)} phương án, {result.elapsed_ms / 1000:.2f} giây")
    if len(result.plans) < 5:
        print(f"  Lý do: {result.fewer_than_five_reason or '-'} {' '.join(result.infeasibility_reasons)}".rstrip())
    for notice in result.notices:
        print(f"  Lưu ý: {notice.vi}")
    for plan in result.plans:
        known = plan.unknown_price_count < len(plan.stops)
        money = f"{plan.total_cost_vnd:,}đ{' ước tính' if plan.cost_estimated else ''}".replace(",", ".") if known else "chưa rõ giá"
        print(f"  {plan.rank}. {money}, {plan.unknown_price_count}/{len(plan.stops)} điểm chưa rõ giá")
        for stop in plan.stops:
            hours = "-".join(f"{moment.astimezone(LOCAL_TZ):%H:%M}" for moment in (stop.service_start_at, stop.departure_at))
            why = "; ".join(reason.vi for reason in stop.taste_reasons)
            print(f"     {hours} {stop.poi_name} [{stop.category}, {stop.cost_basis}, {stop.trust}] {why}".rstrip())


def check_real_routes(db: Session, day: date) -> list[str]:
    sent = refused = cached = 0
    send, resolve = httpx.HTTPTransport.handle_request, verifier.resolve_detailed_route

    def count_and_send(transport: httpx.HTTPTransport, request: httpx.Request) -> httpx.Response:
        """Every HTTP request of this process passes here just before it leaves, retries too."""
        nonlocal sent, refused
        if sent >= MAX_REQUESTS:
            refused += 1
            raise httpx.ConnectError("request limit of the acceptance check", request=request)
        sent += 1
        return send(transport, request)

    def resolve_and_note(*args):
        nonlocal cached
        result = resolve(*args)
        cached += result.cache_status == "hit"
        return result

    started = time.perf_counter()
    with (
        patch.object(httpx.HTTPTransport, "handle_request", count_and_send),
        patch.object(verifier, "resolve_detailed_route", resolve_and_note),
    ):
        result = optimize_top5_from_db(db, build_request("cặp đôi", day, real_routes=True))
    seconds = time.perf_counter() - started
    show("cặp đôi", result)
    legs = [leg.status for plan in result.plans for leg in plan.legs]
    print(
        f"\nChỉ đường thật: {seconds:.2f} giây, {sent} lượt gửi tới dịch vụ, {cached} lượt lấy từ bộ nhớ đệm, "
        f"{legs.count('ok')}/{len(legs)} chặng có đường thật"
    )
    found = []
    if seconds >= MAX_SECONDS:
        found.append(f"mất {seconds:.2f} giây, cần dưới {MAX_SECONDS:.0f}")
    if refused:
        found.append(f"cần hơn {MAX_REQUESTS} lượt gửi, đã chặn {refused} lượt")
    if not sent:
        found.append("không lượt nào tới dịch vụ, chưa đo được")
    if "ok" not in legs:
        found.append("không chặng nào có đường thật")
    if legs.count("ok") < len(legs):
        found.append(f"chỉ {legs.count('ok')}/{len(legs)} chặng có đường thật")
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--real-routes", action="store_true", help="plan the couple's trip once with the real routing service")
    args = parser.parse_args()
    day = next_saturday(utc_now().astimezone(LOCAL_TZ).date())
    with SessionLocal() as db:
        if db.get_bind().dialect.name == "postgresql":
            db.execute(text("SET TRANSACTION READ ONLY"))
        print(f"Ngày {day:%d/%m/%Y}")
        if args.real_routes:
            found = check_real_routes(db, day)
        else:
            results = run(db, day)
            for name, result in results.items():
                show(name, result)
            found = failures(db, results)
            print(f"\n{summary(results)}")
    for line in found:
        print(f"TRƯỢT: {line}")
    print("ĐẠT" if not found else f"{len(found)} mục trượt")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
