import os
import tempfile
from datetime import date, datetime, timedelta, timezone

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["SMTP_HOST"] = ""
os.environ["LLM_BASE_URL"] = ""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import security
from app.cli import init
from app.collectors import parse_boc, parse_bls, parse_ecb, parse_mof, parse_treasury, save_observation, save_series
from app.collectors.csv_import import import_csv
from app.db import Base, SessionLocal, engine
from app.engine import scanner, scoring
from app.main import app
from app.models import Observation, Setup, Source, User
from app.services import data, pipeline

UTC = timezone.utc


@pytest.fixture(autouse=True)
def database():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    security._hits.clear()
    with SessionLocal() as db:
        init(db)
    yield


def signup(client, email, password="a-long-password"):
    assert client.post("/api/v1/auth/signup", json={"email": email, "password": password}).status_code == 200
    assert client.post("/api/v1/auth/login", json={"email": email, "password": password}).status_code == 200


def test_status_exposes_data_freshness_and_currency_coverage():
    with TestClient(app) as client:
        response = client.get("/api/v1/status")
        assert response.status_code == 200
        payload = response.json()
        assert payload["data_health"]["currencies_total"] == 8
        assert payload["data_health"]["currencies_scored"] == 0
        assert payload["data_health"]["status"] == "waiting"
        assert all("approved" in source and "last_success" in source and "stale" in source
                   for source in payload["sources"])


def test_coverage_endpoint_explains_missing_inputs_without_fabricating_scores():
    with TestClient(app) as client:
        response = client.get("/api/v1/coverage")
        assert response.status_code == 200
        payload = response.json()
        assert payload["currency_count"] == 8
        assert payload["scoreable_currencies"] == 0
        assert payload["weights_unchanged"] == {"macro": 0.4, "monetary": 0.4, "sentiment": 0.2}
        eur = next(row for row in payload["currencies"] if row["currency"] == "EUR")
        assert eur["score"] is None
        assert len(eur["macro_indicators"]) == 4
        assert all(row["history_count"] == 0 and not row["eligible"] for row in eur["macro_indicators"])


# --- engine -------------------------------------------------------------------
def test_missing_data_is_never_neutral():
    assert scoring.combine({"macro": (80, 1), "monetary": (None, 0), "sentiment": (None, 0)}) == (None, 0.4)
    total, coverage = scoring.combine({"macro": (80, 1), "monetary": (60, 1), "sentiment": (None, 0)})
    assert total == 70 and coverage == 0.8


def test_pair_direction_and_penalties():
    now = datetime(2026, 3, 3, 10, tzinfo=UTC)
    scores = {"EUR": {"total": 41, "macro": 40, "monetary": 40}, "USD": {"total": 82, "macro": 80, "monetary": 85}}
    a = scanner.analyse_pair("EURUSD", scores, [], now)
    assert a["direction"] == "Bearish" and a["adjusted"] == 91 and scanner.qualifies(a)
    event = {"currency": "USD", "category": "cpi", "title": "CPI", "at": now + timedelta(hours=5)}
    assert scanner.analyse_pair("EURUSD", scores, [event], now)["adjusted"] == 76
    assert scanner.analyse_pair("EURUSD", {}, [], now)["direction"] == "Insufficient data"


def test_expiry_is_at_most_5_days_and_on_a_weekday():
    for d in range(1, 15):
        created = datetime(2026, 3, d, 12, tzinfo=UTC)
        end = scanner.expiry(created).astimezone(scanner.NEW_YORK)
        assert end.weekday() < 5 and end.hour == 17 and 3 <= (end.date() - created.date()).days <= 5


def test_sessions():
    assert scanner.current_session(datetime(2026, 3, 3, 9, tzinfo=UTC)) == "London"
    assert scanner.current_session(datetime(2026, 3, 3, 14, tzinfo=UTC)) == "London / New York"
    assert scanner.current_session(datetime(2026, 3, 7, 14, tzinfo=UTC)) is None  # Saturday


def test_result_rules():
    assert scanner.evaluate("Bullish", 1.0, 1.01) == "Successful"
    assert scanner.evaluate("Bearish", 1.0, 1.01) == "Failed"
    assert scanner.evaluate("Bullish", 1.0, 1.001) == "Flat"


# --- collection ---------------------------------------------------------------
def test_parsers():
    xml = '<e><Cube><Cube time="2026-03-02"><Cube currency="USD" rate="1.2"/><Cube currency="JPY" rate="180"/></Cube></Cube></e>'
    rows = {r[1]: r[3] for r in parse_ecb(xml)}
    assert rows == {"EURUSD": 1.2, "EURJPY": 180, "USDJPY": 150}
    assert parse_boc({"observations": [{"d": "2026-03-02", "BD.CDN.2YR.DQ.YLD": {"v": "3.1"}}]})[0][3] == 3.1
    assert len(parse_treasury('Date,"2 Yr","10 Yr"\n03/02/2026,3.5,4.1\n')) == 2
    assert len(parse_mof("Interest Rate,,\nDate,2Y,10Y\n2026/3/2,0.9,-\n")) == 1
    bls = {"Results": {"series": [{"seriesID": "LNS14000000", "data": [{"year": "2026", "period": "M02", "value": "4.1"}]}]}}
    assert parse_bls(bls)["unemployment"][date(2026, 2, 1)] == 4.1


def test_revisions_are_kept_and_imports_are_idempotent():
    with SessionLocal() as db:
        args = (db, "USD", "cpi_yoy", date(2026, 1, 1))
        assert save_observation(*args, date(2026, 2, 10), 3.0, "demo")
        assert not save_observation(*args, date(2026, 2, 10), 3.0, "demo")
        assert save_observation(*args, date(2026, 3, 10), 3.1, "demo")
        db.commit()
        assert len(list(db.scalars(select(Observation)))) == 2
        assert data.observations(db)[0].value == 3.1
        assert data.observations(db, as_of=date(2026, 2, 28))[0].value == 3.0


def test_csv_is_all_or_nothing_and_unapproved_sources_stay_hidden():
    header = "kind,key,day,value\n"
    with SessionLocal() as db:
        with pytest.raises(ValueError):
            import_csv(db, "series", header + "yield_2y,USD,2026-03-02,4\nyield_2y,XXX,2026-03-02,4\n")
        import_csv(db, "series", header + "yield_2y,USD,2026-03-02,4\n")
        assert data.series(db, "yield_2y") == {}  # "manual" not approved yet
        db.get(Source, "manual").redistribution_allowed = True
        db.commit()
        assert data.series(db, "yield_2y")["USD"][0][1] == 4


# --- setups ---------------------------------------------------------------------
def analyses(direction="Bullish", adjusted=80):
    base = {"differential": 30, "direction": "Neutral", "fundamental": 80, "adjusted": 50}
    out = {p: dict(base) for p in pipeline.PAIRS}
    out["EURUSD"] = {**base, "direction": direction, "adjusted": adjusted}
    return out


def test_setup_lifecycle_and_no_automatic_reentry():
    start = datetime(2026, 3, 3, 10, tzinfo=UTC)
    with SessionLocal() as db:
        pipeline.manage_setups(db, analyses(), start)
        pipeline.manage_setups(db, analyses(), start)
        assert len(list(db.scalars(select(Setup)))) == 1
        pipeline.manage_setups(db, analyses("Bearish"), start + timedelta(hours=1))
        setup = db.scalar(select(Setup))
        assert setup.status == "Invalidated"
        pipeline.manage_setups(db, analyses(), start + timedelta(hours=2))
        assert len(list(db.scalars(select(Setup)))) == 1
        setup.reentry_allowed = True
        pipeline.manage_setups(db, analyses(), start + timedelta(hours=3))
        assert len(list(db.scalars(select(Setup)))) == 2


def test_completed_setup_gets_a_result_once():
    start = datetime(2026, 3, 3, 10, tzinfo=UTC)
    with SessionLocal() as db:
        pipeline.manage_setups(db, analyses(), start)
        save_series(db, [("fx", "EURUSD", date(2026, 3, 4), 1.10), ("fx", "EURUSD", date(2026, 3, 6), 1.12), ("fx", "EURUSD", date(2026, 3, 9), 1.12)], "demo")
        pipeline.manage_setups(db, analyses("Neutral", 40), start + timedelta(days=9))
        setup = db.scalar(select(Setup))
        assert (setup.status, setup.result, setup.entry_price, setup.exit_price) == ("Completed", "Successful", 1.10, 1.12)


# --- API --------------------------------------------------------------------------
def test_access_control_and_user_isolation():
    visitor = TestClient(app)
    assert visitor.get("/api/v1/dashboard").json()["limited"] is True
    for path in ("/api/v1/me/watchlist", "/api/v1/performance", "/api/v1/me/alerts"):
        assert visitor.get(path).status_code == 401
    alice, bob = TestClient(app), TestClient(app)
    signup(alice, "alice@example.com")
    signup(bob, "bob@example.com")
    alice.post("/api/v1/me/saved/EURUSD")
    assert alice.put("/api/v1/me/watchlist/EURUSD").status_code == 200
    with SessionLocal() as db:
        pipeline.run(db)
    assert [i["pair"] for i in alice.get("/api/v1/me/watchlist").json()["mine"]] == ["EURUSD"]
    assert bob.get("/api/v1/me/watchlist").json()["mine"] == []
    assert bob.post("/api/v1/admin/recalculate").status_code == 403


def test_login_security():
    client = TestClient(app)
    signup(client, "a@example.com")
    bad = client.post("/api/v1/auth/login", json={"email": "a@example.com", "password": "nope"})
    assert bad.status_code == 401
    evil = client.post("/api/v1/auth/logout", headers={"origin": "https://evil.example"})
    assert evil.status_code == 403
    with SessionLocal() as db:
        assert db.scalar(select(User)).password_hash.startswith("$argon2")


def test_demo_end_to_end():
    from app.demo import load
    with SessionLocal() as db:
        load(db)
    client = TestClient(app)
    signup(client, "u@example.com")
    ranking = client.get("/api/v1/dashboard").json()["ranking"]
    assert len(ranking) == 8 and all(r["total"] is not None for r in ranking)
    assert len(client.get("/api/v1/pairs").json()) == 28
    for path in ("currencies", "indicators", "central-banks", "yields", "sentiment", "events", "heatmaps",
                 "pairs/EURUSD", "pairs/EURUSD/summary", "setups", "performance", "me/watchlist", "me/settings",
                 "me/alerts", "status"):
        assert client.get(f"/api/v1/{path}").status_code == 200, path
    assert client.get("/api/v1/status").json()["demo"] is True


def test_rotation():
    from app.engine.rotation import rotation
    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(70)]
    fx = {c + "USD": [(d, 1.0) for d in days] for c in ("EUR", "GBP", "AUD", "NZD")}
    fx |= {"USD" + c: [(d, 1.0) for d in days] for c in ("CAD", "CHF", "JPY")}
    fx["EURUSD"] = [(d, 1.001 ** (i * i / 70)) for i, d in enumerate(days)]
    out = {s["currency"]: s["points"] for s in rotation(fx)["series"]}
    assert len(out) == 8 and len(out["EUR"]) == 8
    assert out["EUR"][-1]["ratio"] > 100 > out["USD"][-1]["ratio"]
    assert rotation({})["series"] == []
    assert TestClient(app).get("/api/v1/rotation").status_code == 401


def test_brief():
    import json
    from app.api.brief_api import DATA
    from app.engine.brief import build
    raw = json.loads(DATA.read_text(encoding="utf-8"))
    out = build(raw, date(2026, 12, 26))
    assert len(out["banks"]) == 8 and all(-5 <= b["score"] <= 5 for b in out["banks"])
    assert [p["gap"] for p in out["top_pairs"]] == sorted((p["gap"] for p in out["top_pairs"]), reverse=True)
    assert all(len(b["quote"].split()) < 15 for b in out["banks"])
    assert not out["stale"] and build(raw, date(2027, 2, 1))["stale"]
    raw["mood"]["regime"] = "Risk-Off"
    assert "matter much less" in build(raw, date(2026, 12, 26))["mood"]["message"]
    assert TestClient(app).get("/api/v1/brief").status_code == 401


def test_paste_import():
    from app.collectors.paste_import import parse
    text = '[Currency](https://tradingeconomics.com/united-states/x)\t106\t106\t165\t70.7\t\tDec/26\n[Stock Market](https://tradingeconomics.com/united-states/x)\t7431\t7378\t7845\t4.4\tpoints\tDec/26\n[GDP Growth Rate](https://tradingeconomics.com/united-states/x)\t4.3\t2.2\t34.9\t-28\tpercent\tSep/26\n[GDP Annual Growth Rate](https://tradingeconomics.com/united-states/x)\t2.3\t2.2\t13.4\t-7.4\tpercent\tSep/26\n[Unemployment Rate](https://tradingeconomics.com/united-states/x)\t4\t4.1\t14.8\t2.5\tpercent\tNov/26\n[Non Farm Payrolls](https://tradingeconomics.com/united-states/x)\t-6\t144\t4631\t-20469\tThousand\tNov/26\n[Inflation Rate](https://tradingeconomics.com/united-states/x)\t3.7\t3.7\t23.7\t-15.8\tpercent\tNov/26\n[Inflation Rate MoM](https://tradingeconomics.com/united-states/x)\t-0.1\t0.4\t2\t-1.8\tpercent\tNov/26\n[Interest Rate](https://tradingeconomics.com/united-states/x)\t4.25\t4\t20\t0.25\tpercent\tDec/26'
    for variant in (text, __import__("re").sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text).replace("\t", " ")):
        rows = {r["code"]: r for r in parse("USD", variant)}
        assert sorted(rows) == ["cpi_mom", "cpi_yoy", "equity", "gdp_qoq", "gdp_yoy", "jobs_change", "policy_rate", "unemployment"]
        assert rows["jobs_change"]["value"] == -6 and rows["policy_rate"]["value"] == 4.25
        assert rows["gdp_yoy"]["previous_period"] == date(2026, 6, 1)
    for bad in (("EUR", text), ("USD", "nothing here")):
        try:
            parse(*bad)
            raise AssertionError("accepted")
        except ValueError:
            pass
    assert TestClient(app).post("/api/v1/admin/paste", json={"currency": "USD", "text": text}).status_code == 401


def test_paste_import_quarterly_country():
    from app.collectors.paste_import import parse
    rows = parse("NZD", "Inflation Rate\t3.7\t4.1\t19\t-0.5\tpercent\tSep/26")
    assert rows[0]["previous_period"] == date(2026, 6, 1)


def test_paste_import_euro_area():
    from app.collectors.paste_import import parse
    rows = {r["code"]: r["value"] for r in parse("EUR", 'https://tradingeconomics.com/united-states/indicators,\n\tLast\tPrevious\tHighest\tLowest\t\t\n[Currency](https://tradingeconomics.com/euro-area/currency)\t1.07\t1.07\t1.87\t0.64\t\tDec/26\n[GDP Growth Rate](https://tradingeconomics.com/euro-area/gdp-growth)\t0.4\t0.7\t11.5\t-11.2\tpercent\tSep/26\n[GDP Annual Growth Rate](https://tradingeconomics.com/euro-area/gdp-growth-annual)\t1.3\t1.2\t15.2\t-13.8\tpercent\tSep/26\n[Unemployment Rate](https://tradingeconomics.com/euro-area/unemployment-rate)\t6.6\t6.5\t12.3\t6.2\tpercent\tOct/26\n[Inflation Rate](https://tradingeconomics.com/euro-area/inflation-cpi)\t3.7\t4\t10.6\t-0.6\tpercent\tNov/26\n[Interest Rate](https://tradingeconomics.com/euro-area/interest-rate)\t2.9\t2.65\t4.75\t0\tpercent\tDec/26\n[Personal Income Tax Rate](https://tradingeconomics.com/euro-area/personal-income-tax-rate)')}
    assert rows == {"gdp_qoq": 0.4, "gdp_yoy": 1.3, "unemployment": 6.6, "cpi_yoy": 3.7, "policy_rate": 2.9}



def test_paste_import_markdown_table_and_snapshot_availability():
    from app.collectors.paste_import import parse, save
    from app.models import Observation, Series
    text = """| **Currency** | 1.07 | 1.07 | 1.87 | 0.64 | | Dec/26 |
| **GDP Growth Rate** | 0.4 | 0.7 | 11.5 | -11.2 | percent | Sep/26 |
| **GDP Annual Growth Rate** | 1.3 | 1.2 | 15.2 | -13.8 | percent | Sep/26 |
| **Unemployment Rate** | 6.6 | 6.5 | 12.3 | 6.2 | percent | Oct/26 |
| **Inflation Rate** | 3.7 | 4 | 10.6 | -0.6 | percent | Nov/26 |
| **Interest Rate** | 2.9 | 2.65 | 4.75 | 0 | percent | Dec/26 |
| **Inflation Rate MoM** | -0.6 | 0.5 | 2.4 | -1.5 | percent | Nov/26 |
| **Business Confidence** | -0.01 | 0.08 | 1.92 | -3.34 | points | Nov/26 |
| **Manufacturing PMI** | 52.1 | 53 | 63.4 | 33.4 | points | Dec/26 |
| **Services PMI** | 50.9 | 51.4 | 59.8 | 12 | points | Dec/26 |
| **Consumer Confidence** | -16.1 | -16.9 | -0.4 | -27.5 | points | Dec/26 |
| **Retail Sales MoM** | 0.4 | -0.7 | 19.1 | -11.6 | percent | Oct/26 |
| **Balance of Trade** | -18280 | -10944 | 32599 | -55932 | EUR Million | Oct/26 |
| **Current Account** | 8.46 | 27.48 | 55.88 | -31.08 | EUR Billion | Oct/26 |
| **Current Account to GDP** | 1.6 | 2.7 | 3.3 | -1.8 | percent of GDP | Dec/25 |
| **Government Debt to GDP** | 87.7 | 86.6 | 96.3 | 65.9 | percent of GDP | Dec/25 |
| **Government Budget** | -3 | -3 | -0.5 | -7.3 | percent of GDP | Dec/25 |"""
    rows = parse("EUR", text)
    mapped = {r["code"]: r["value"] for r in rows}
    assert mapped == {
        "gdp_qoq": 0.4, "gdp_yoy": 1.3, "unemployment": 6.6, "cpi_yoy": 3.7,
        "cpi_mom": -0.6, "business_confidence": -0.01, "manufacturing_pmi": 52.1,
        "services_pmi": 50.9, "consumer_confidence": -16.1, "retail_sales_mom": 0.4,
        "trade_balance": -18280, "current_account": 8.46, "current_account_gdp": 1.6,
        "government_debt_gdp": 87.7, "government_budget": -3.0, "policy_rate": 2.9,
    }
    captured = date(2026, 12, 27)
    with SessionLocal() as db:
        save(db, "EUR", rows, captured)
        observations = list(db.scalars(select(Observation).where(Observation.source == "te_private")))
        assert len(observations) == 30  # fifteen indicators x current and previous reference periods
        assert all(o.published == captured for o in observations)
        policy = db.scalar(select(Series).where(Series.source == "te_private", Series.kind == "policy_rate"))
        assert policy.day == captured and policy.value == 2.9


def test_display_only_macro_context_never_enters_the_macro_score():
    day = date(2026, 12, 27)
    points = [(date(2026, month, 1), float(month)) for month in range(1, 13)]
    score, coverage, factors = scoring.macro_component("EUR", {"manufacturing_pmi": points}, day)
    assert score is None and coverage == 0 and factors == []


def test_trading_economics_private_source_is_admin_only():
    public = TestClient(app)
    admin = TestClient(app)
    signup(admin, "te-admin@example.com")
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == "te-admin@example.com"))
        user.role = "admin"
        save_observation(db, "EUR", "cpi_yoy", date(2026, 11, 1), date(2026, 12, 27), 3.7, "te_private")
        save_series(db, [("policy_rate", "EUR", date(2026, 12, 27), 2.9)], "te_private")
        db.commit()
    public_rows = public.get("/api/v1/indicators?currency=EUR&indicator=cpi_yoy").json()["rows"]
    admin_rows = admin.get("/api/v1/indicators?currency=EUR&indicator=cpi_yoy").json()["rows"]
    assert public_rows == []
    assert len(admin_rows) == 1 and admin_rows[0]["actual"] == 3.7
    public_eur = next(row for row in public.get("/api/v1/central-banks").json() if row["currency"] == "EUR")
    admin_eur = next(row for row in admin.get("/api/v1/central-banks").json() if row["currency"] == "EUR")
    assert public_eur["rate"] is None
    assert admin_eur["rate"] == 2.9

def test_csv_refused_on_demo_database():
    header = "kind,key,day,value\n"
    with SessionLocal() as db:
        save_series(db, [("fx", "EURUSD", date(2026, 3, 4), 1.10)], "demo")
        db.commit()
        with pytest.raises(ValueError, match="demo"):
            import_csv(db, "series", header + "yield_2y,USD,2026-03-02,4\n")


def _cot_payload(day: str, long: str = "500"):
    from app.collectors import cftc_cot
    return [{"cftc_contract_market_code": code, "market_and_exchange_names": names.split("|")[0] + " - EXCHANGE",
             "report_date_as_yyyy_mm_dd": day + "T00:00:00.000", "noncomm_positions_long_all": long,
             "noncomm_positions_short_all": "200", "open_interest_all": "1000"}
            for code, names in cftc_cot.CONTRACTS.values()]


def test_cftc_cot_parsing_revisions_and_no_lookahead():
    from app.collectors import cftc_cot
    from app.models import CotReport
    assert len(cftc_cot.parse(_cot_payload("2026-03-03"))) == 8
    with pytest.raises(ValueError, match="missing"):
        cftc_cot.parse(_cot_payload("2026-03-03")[1:])
    wrong = _cot_payload("2026-03-03")
    wrong[0]["market_and_exchange_names"] = "WHEAT - CBOT"
    with pytest.raises(ValueError, match="not the"):
        cftc_cot.parse(wrong)
    with pytest.raises(ValueError, match="duplicate"):
        cftc_cot.parse(_cot_payload("2026-03-03") * 2)

    with SessionLocal() as db:
        old = cftc_cot.parse(_cot_payload("2026-01-06"))
        new = cftc_cot.parse(_cot_payload("2026-03-03", "600"))
        today = date(2026, 3, 7)
        assert cftc_cot.save(db, old + new, today) == 16
        assert cftc_cot.save(db, old + new, today) == 0  # no duplicates
        rows = {r["currency"]: r for r in cftc_cot.summary(db, today)}
        assert rows["EUR"]["net"] == 400 and rows["EUR"]["available_date"] == today
        assert rows["EUR"]["weekly_change"] is None  # weeks are missing in between
        # before the day it became available, the new report does not exist
        before = {r["currency"]: r for r in cftc_cot.summary(db, date(2026, 3, 6))}
        assert before["EUR"]["net"] == 300 and before["EUR"]["date_estimated"]
        assert cftc_cot.save(db, cftc_cot.parse(_cot_payload("2026-03-03", "650")), date(2026, 3, 9)) == 8
        assert db.query(CotReport).filter_by(currency="EUR").count() == 3  # history kept
        # A correction only becomes visible from its collection/availability date.
        before_correction = {r["currency"]: r for r in cftc_cot.summary(db, date(2026, 3, 8))}
        after_correction = {r["currency"]: r for r in cftc_cot.summary(db, date(2026, 3, 9))}
        assert before_correction["EUR"]["net"] == 400
        assert after_correction["EUR"]["net"] == 450
        assert after_correction["USD"]["is_proxy"] is True


def test_usd_dollar_index_cot_is_not_scored_as_direct_usd_positioning():
    from app.engine.scoring import sentiment_component
    day = date(2026, 3, 7)
    cot = sorted((day - timedelta(days=7 * i), float(i * 10)) for i in range(30))
    usd_score, usd_coverage, _ = sentiment_component("USD", None, 0, cot, day)
    eur_score, eur_coverage, _ = sentiment_component("EUR", None, 0, cot, day)
    assert usd_score is None and usd_coverage == 0
    assert eur_score is not None and eur_coverage == 0.5


@pytest.mark.parametrize("currency,slug,employment_label,unit,step", [
    ("USD", "united-states", "Non Farm Payrolls", "Thousand", 1),
    ("EUR", "euro-area", "Employment Change", "Thousand", 1),
    ("GBP", "united-kingdom", "Employment Change", "Thousand", 1),
    ("JPY", "japan", "Employment Change", "Thousand", 1),
    ("CHF", "switzerland", "Employment Change", "Thousand", 1),
    ("CAD", "canada", "Employment Change", "Thousand", 1),
    ("AUD", "australia", "Employment Change", "Thousand", 1),
    ("NZD", "new-zealand", "Employment Change", "Thousand", 3),
])
def test_trading_economics_paste_supports_all_eight_fx_currencies(
    currency, slug, employment_label, unit, step
):
    from app.collectors.paste_import import parse

    pasted = (
        f"[Inflation Rate](https://tradingeconomics.com/{slug}/inflation-cpi)\t"
        "3.1\t3.2\t10\t-1\tpercent\tNov/26\n"
        f"[Unemployment Rate](https://tradingeconomics.com/{slug}/unemployment-rate)\t"
        "4.2\t4.3\t15\t2\tpercent\tNov/26\n"
        f"[{employment_label}](https://tradingeconomics.com/{slug}/employment-change)\t"
        "25\t20\t500\t-100\t{unit}\tNov/26\n"
        f"[GDP Growth Rate](https://tradingeconomics.com/{slug}/gdp-growth)\t"
        "0.4\t0.3\t10\t-10\tpercent\tSep/26"
    )
    rows = {row["code"]: row for row in parse(currency, pasted)}
    assert {"cpi_yoy", "unemployment", "jobs_change", "gdp_qoq"} <= rows.keys()
    assert rows["jobs_change"]["value"] == 25
    assert rows["cpi_yoy"]["previous_period"] == (
        date(2026, 11 - step + 1, 1) if step == 1 else date(2026, 8, 1)
    )
    assert rows["gdp_qoq"]["previous_period"] == date(2026, 6, 1)


def test_trading_economics_paste_rejects_a_different_fx_country_page():
    from app.collectors.paste_import import parse

    wrong_page = (
        "[Inflation Rate](https://tradingeconomics.com/new-zealand/inflation-cpi)\t"
        "3.1\t3.2\t10\t-1\tpercent\tNov/26"
    )
    with pytest.raises(ValueError, match="not united-states"):
        parse("USD", wrong_page)
