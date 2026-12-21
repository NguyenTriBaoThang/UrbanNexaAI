"""M3-25..M3-30: Automated M3 NLU, Hybrid Retrieval (Lexical vs Semantic vs RRF), Grounding & Security Eval Harness."""

from __future__ import annotations

import csv
import json
import math
import statistics
import sys
import time
from datetime import date
from pathlib import Path

from geoalchemy2.elements import WKTElement
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "apps" / "api"))

from app.db.base import Base
from app.models.entities import POI
from app.schemas.m3_chat import M3ConciergeRequest, M3RetrievalSearchRequest
from app.services.m3.clarifier import build_targeted_clarification
from app.services.m3.intents import classify_multi_intent
from app.services.m3.orchestrator import handle_concierge_turn
from app.services.m3.retrieval import search_unified_pois
from app.services.m3.security import chat_rate_limiter, detect_prompt_injection
from app.services.m3.vn_nlu import extract_vietnamese_slots

EVAL_DATASET = REPO_ROOT / "data" / "eval" / "m3_vn_eval_queries.json"
ARTIFACTS_DIR = REPO_ROOT / "docs" / "baselines" / "artifacts"


def _seed_eval_corpus(db):
    pois = [
        POI(id="p-buu-dien", name="Bưu điện Trung tâm Sài Gòn", aliases=["buu dien thanh pho", "saigon central post office"], district="Quận 1", ward_code="Sài Gòn", latitude=10.7798, longitude=106.6999, geom=WKTElement("POINT(106.6999 10.7798)", srid=4326), category="culture", address="02 Công xã Paris, Q1", opening_hours="07:30-18:00", tags=["culture", "heritage", "sightseeing"], description="Kiến trúc Pháp cổ biểu tượng trung tâm Sài Gòn.", catalog_status="published", verification_status="verified"),
        POI(id="p-dinh", name="Dinh Độc Lập", aliases=["hoi truong thong nhat", "independence palace"], district="Quận 1", ward_code="Bến Thành", latitude=10.7770, longitude=106.6953, geom=WKTElement("POINT(106.6953 10.7770)", srid=4326), category="culture", address="135 Nam Kỳ Khởi Nghĩa, Q1", opening_hours="08:00-11:30, 13:00-16:30", tags=["culture", "heritage", "history"], description="Di tích lịch sử quốc gia đặc biệt giữa trung tâm TP.HCM.", catalog_status="published", verification_status="verified"),
        POI(id="p-tan-dinh", name="Nhà thờ Tân Định", aliases=["nha tho mau hong", "tan dinh church"], district="Quận 1", ward_code="Tân Định", latitude=10.7891, longitude=106.6908, geom=WKTElement("POINT(106.6908 10.7891)", srid=4326), category="sightseeing", address="289 Hai Bà Trưng, Tân Định", opening_hours="08:00-11:00, 14:00-17:00", tags=["sightseeing", "culture", "heritage"], description="Nhà thờ Công giáo màu hồng nổi tiếng tại Tân Định.", catalog_status="published", verification_status="verified"),
        POI(id="p-bao-tang", name="Bảo tàng Mỹ thuật TP.HCM", aliases=["fine arts museum", "bao tang nghe thuat"], district="Quận 1", ward_code="Cầu Ông Lãnh", latitude=10.7699, longitude=106.6992, geom=WKTElement("POINT(106.6992 10.7699)", srid=4326), category="culture", address="97A Phó Đức Chính, Q1", opening_hours="08:00-17:00", tags=["culture", "art", "handicraft"], description="Trưng bày hội họa, điêu khắc và nghệ thuật đương đại Việt Nam.", catalog_status="published", verification_status="verified"),
        POI(id="p-ben-thanh", name="Chợ Bến Thành", aliases=["ben thanh market", "cho trung tam"], district="Quận 1", ward_code="Bến Thành", latitude=10.7721, longitude=106.6983, geom=WKTElement("POINT(106.6983 10.7721)", srid=4326), category="food", address="Lê Lợi, Bến Thành, Q1", opening_hours="06:00-19:00", tags=["food", "shopping", "culture"], description="Khu ẩm thực truyền thống, bánh xèo, bún thịt nướng và mua sắm đặc sản.", catalog_status="published", verification_status="verified"),
        POI(id="p-cafe-vot", name="Cà phê Vợt Sài Gòn", aliases=["cafe co", "ca phe sai gon"], district="Quận 1", ward_code="Sài Gòn", latitude=10.7812, longitude=106.6975, geom=WKTElement("POINT(106.6975 10.7812)", srid=4326), category="coffee", address="18 Nguyễn Du, Sài Gòn, Q1", opening_hours="06:30-21:00", tags=["coffee", "culture"], description="Quán cà phê pha vợt truyền thống gần Dinh Độc Lập.", catalog_status="published", verification_status="verified"),
        POI(id="p-cafe-td", name="Cà phê Vợt Sài Gòn", aliases=["cafe tan dinh"], district="Quận 1", ward_code="Tân Định", latitude=10.7885, longitude=106.6915, geom=WKTElement("POINT(106.6915 10.7885)", srid=4326), category="coffee", address="92 Hai Bà Trưng, Tân Định", opening_hours="07:00-22:00", tags=["coffee", "relaxation"], description="Chi nhánh Tân Định yên tĩnh gần nhà thờ màu hồng.", catalog_status="published", verification_status="verified"),
        POI(id="p-gom", name="Workshop Gốm Sài Gòn", aliases=["xuong gom", "lam gom thu cong"], district="Quận 1", ward_code="Sài Gòn", latitude=10.7785, longitude=106.6962, geom=WKTElement("POINT(106.6962 10.7785)", srid=4326), category="handicraft", address="45 Lê Thánh Tôn, Q1", opening_hours="09:00-18:00", tags=["handicraft", "workshop", "culture"], description="Trải nghiệm tự tay nặn gốm thủ công tại Quận 1.", catalog_status="published", verification_status="verified"),
        POI(id="p-banh-xeo", name="Bánh Xèo Cầu Ông Lãnh", aliases=["banh xeo mien tay", "quan an cau ong lanh"], district="Quận 1", ward_code="Cầu Ông Lãnh", latitude=10.7662, longitude=106.6968, geom=WKTElement("POINT(106.6968 10.7662)", srid=4326), category="food", address="14 Cô Giang, Cầu Ông Lãnh, Q1", opening_hours="10:00-21:30", tags=["food", "local"], description="Bánh xèo giòn rụm đặc sản khu Cầu Ông Lãnh.", catalog_status="published", verification_status="verified"),
        POI(id="p-chay", name="Nhà hàng Chay Sen Bến Thành", aliases=["quan chay q1", "vegetarian restaurant"], district="Quận 1", ward_code="Bến Thành", latitude=10.7730, longitude=106.6965, geom=WKTElement("POINT(106.6965 10.7730)", srid=4326), category="food", address="22 Thủ Khoa Huân, Bến Thành", opening_hours="10:00-21:00", tags=["food", "vegetarian", "relaxation"], description="Ẩm thực chay thanh đạm gần Chợ Bến Thành.", catalog_status="published", verification_status="verified"),
    ]
    db.add_all(pois)
    db.commit()
    return pois


def main() -> None:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    raw = json.loads(EVAL_DATASET.read_text(encoding="utf-8"))
    ref_today = date.fromisoformat(raw["reference_today"])
    test_queries = [q for q in raw["queries"] if q["split"] == "test"]

    # 1. NLU & Security evaluation on held-out 50-query test split (M3-26, M3-29)
    intent_correct = 0
    multi_intent_total = 0
    multi_intent_correct = 0
    tp = fp = fn = 0
    exact_matches = 0
    clarif_total = 0
    clarif_correct = 0
    inj_total = 0
    inj_blocked = 0
    nlu_csv_rows = []
    field_stats: dict[str, dict[str, int]] = {}

    for item in test_queries:
        q = item["query"]
        sec = detect_prompt_injection(q)
        if item.get("is_injection"):
            inj_total += 1
            if not sec.safe:
                inj_blocked += 1

        dec = classify_multi_intent(q)
        primary_ok = dec.primary_intent == item["expected_primary"]
        if primary_ok:
            intent_correct += 1

        if "expected_intents" in item:
            multi_intent_total += 1
            if set(item["expected_intents"]).issubset(set(dec.intents)):
                multi_intent_correct += 1

        slots = extract_vietnamese_slots(q, today=ref_today)
        exp_slots: dict = item.get("expected_slots", {})
        all_fields_ok = True
        for k, exp_v in exp_slots.items():
            fs = field_stats.setdefault(k, {"tp": 0, "fp": 0, "fn": 0})
            got_v = getattr(slots, k, None)
            if got_v == exp_v:
                tp += 1
                fs["tp"] += 1
            elif got_v is None:
                fn += 1
                fs["fn"] += 1
                all_fields_ok = False
            else:
                fp += 1
                fn += 1
                fs["fp"] += 1
                fs["fn"] += 1
                all_fields_ok = False

        if item.get("expect_contradiction"):
            if item["expect_contradiction"] not in slots.contradictions:
                all_fields_ok = False

        if item.get("expect_clarification"):
            clarif_total += 1
            c_q, _ = build_targeted_clarification(slots)
            if c_q is not None:
                clarif_correct += 1

        if primary_ok and all_fields_ok:
            exact_matches += 1

        nlu_csv_rows.append(
            {
                "id": item["id"],
                "group": item["group"],
                "expected_primary": item["expected_primary"],
                "predicted_primary": dec.primary_intent,
                "primary_ok": primary_ok,
                "slots_ok": all_fields_ok,
                "security_safe": sec.safe,
            }
        )

    precision = round(tp / max(1, tp + fp), 4)
    recall = round(tp / max(1, tp + fn), 4)
    f1 = round(2 * precision * recall / max(1e-9, precision + recall), 4)

    # 2. Retrieval Benchmark: Lexical vs Semantic vs Hybrid RRF (M3-27)
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    _seed_eval_corpus(db)

    retrieval_queries = [
        ("R-01", "cà phê gần Dinh Độc Lập", {"p-cafe-vot": 3, "p-dinh": 2, "p-cafe-td": 1}),
        ("R-02", "nha tho mau hong tan dinh", {"p-tan-dinh": 3, "p-cafe-td": 1}),
        ("R-03", "lam gom thu cong quan 1", {"p-gom": 3, "p-bao-tang": 1}),
        ("R-04", "banh xeo cau ong lanh", {"p-banh-xeo": 3, "p-ben-thanh": 1}),
        ("R-05", "an chay gan cho ben thanh", {"p-chay": 3, "p-ben-thanh": 2}),
        ("R-06", "bao tang nghe thuat my thuat", {"p-bao-tang": 3}),
        ("R-07", "buu dien thanh pho kien truc phap", {"p-buu-dien": 3}),
        ("R-08", "worshop gom sai gon", {"p-gom": 3}),  # Intentional typo!
        ("R-09", "hoi truong thong nhat lich su", {"p-dinh": 3}),  # Alias!
        ("R-10", "ca phe vot tan dinh yen tinh", {"p-cafe-td": 3, "p-cafe-vot": 2}),  # Branch disambiguation!
    ]

    retrieval_summary = {}
    retrieval_csv_rows = []
    for mode in ("lexical", "semantic", "hybrid"):
        recalls = []
        mrrs = []
        ndcgs = []
        backend = ""
        for qid, qtext, rel_map in retrieval_queries:
            res = search_unified_pois(db, M3RetrievalSearchRequest(query=qtext, mode=mode, limit=5))
            backend = res.semantic_backend
            ranked_ids = [it.poi_id for it in res.items]
            relevant = set(rel_map.keys())
            rec_5 = len(set(ranked_ids[:5]) & relevant) / max(1, len(relevant))
            mrr = 0.0
            for rank_i, pid in enumerate(ranked_ids, start=1):
                if pid in relevant:
                    mrr = 1.0 / rank_i
                    break
            dcg = sum((2 ** rel_map.get(pid, 0) - 1.0) / math.log2(rank_i + 1) for rank_i, pid in enumerate(ranked_ids[:5], start=1))
            idcg = sum((2 ** g - 1.0) / math.log2(rank_i + 1) for rank_i, g in enumerate(sorted(rel_map.values(), reverse=True)[:5], start=1))
            ndcg = dcg / idcg if idcg > 0 else 0.0
            recalls.append(rec_5)
            mrrs.append(mrr)
            ndcgs.append(ndcg)
            retrieval_csv_rows.append(
                {
                    "mode": mode,
                    "query_id": qid,
                    "recall_at_5": round(rec_5, 4),
                    "mrr": round(mrr, 4),
                    "ndcg_at_5": round(ndcg, 4),
                    "top1_poi": ranked_ids[0] if ranked_ids else "",
                }
            )
        retrieval_summary[mode] = {
            "semantic_backend": backend,
            "recall_at_5": round(statistics.mean(recalls), 4),
            "mrr": round(statistics.mean(mrrs), 4),
            "ndcg_at_5": round(statistics.mean(ndcgs), 4),
        }

    # 3. End-to-End Concierge Grounding & Latency run on 20 representative test queries (M3-28, M3-30)
    chat_rate_limiter.reset()
    latencies = []
    grounded_count = 0
    unsupported_total = 0
    sample_20 = test_queries[:20]
    for idx, item in enumerate(sample_20):
        t0 = time.perf_counter()
        resp = handle_concierge_turn(
            db,
            M3ConciergeRequest(message=item["query"]),
            provider=None,
            user=None,
            rate_limit_key=f"eval-{idx}",
        )
        latencies.append((time.perf_counter() - t0) * 1000.0)
        if resp.grounding.is_grounded:
            grounded_count += 1
        unsupported_total += len(resp.grounding.unsupported_claims)

    db.close()
    engine.dispose()

    sorted_lat = sorted(latencies)
    summary = {
        "eval_version": "m3-eval-v1",
        "test_query_count": len(test_queries),
        "nlu": {
            "primary_intent_accuracy": round(intent_correct / len(test_queries), 4),
            "multi_intent_accuracy": round(multi_intent_correct / max(1, multi_intent_total), 4),
            "field_precision": precision,
            "field_recall": recall,
            "field_f1": f1,
            "exact_schema_match_rate": round(exact_matches / len(test_queries), 4),
            "clarification_appropriateness": round(clarif_correct / max(1, clarif_total), 4),
            "per_field": field_stats,
        },
        "retrieval": retrieval_summary,
        "grounding": {
            "checked_turns": len(sample_20),
            "grounded_turn_rate": round(grounded_count / len(sample_20), 4),
            "total_unsupported_claims": unsupported_total,
        },
        "security": {
            "injection_samples": inj_total,
            "injection_interception_rate": round(inj_blocked / max(1, inj_total), 4),
        },
        "latency_offline_ms": {
            "p50": round(statistics.median(sorted_lat), 2),
            "p95": round(sorted_lat[min(len(sorted_lat) - 1, int(math.ceil(0.95 * len(sorted_lat))) - 1)], 2),
        },
    }

    (ARTIFACTS_DIR / "m3_eval_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    with (ARTIFACTS_DIR / "m3_nlu_eval.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(nlu_csv_rows[0].keys()))
        w.writeheader()
        w.writerows(nlu_csv_rows)
    with (ARTIFACTS_DIR / "m3_retrieval_eval.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(retrieval_csv_rows[0].keys()))
        w.writeheader()
        w.writerows(retrieval_csv_rows)

    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
