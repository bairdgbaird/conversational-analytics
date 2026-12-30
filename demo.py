"""Offline reference implementation of a guarded conversational analytics workflow."""

from dataclasses import dataclass
from contextlib import closing
import argparse, json, sqlite3
from pathlib import Path

# All rows are invented. Money is in integer cents; area in square feet.
DATA = [
    ("P01", "North", "Office", 10000, 8500, 1200000),
    ("P02", "North", "Industrial", 20000, 18000, 2400000),
    ("P03", "South", "Office", 15000, 9000, 1500000),
    ("P04", "South", "Industrial", 30000, 27000, 3000000),
]
SCHEMA = """portfolio(property_id TEXT, region TEXT, property_type TEXT,
rentable_sf INTEGER, occupied_sf INTEGER, monthly_rent_cents INTEGER).
Report occupancy as ROUND(100.0*SUM(occupied_sf)/NULLIF(SUM(rentable_sf),0),2).
Order regional results by region. Use only the rows already in scope.
Monthly rent is in cents; divide by 100.0 for dollars. Use only portfolio.
Read-only SELECT statements. If ambiguous or out of scope, abstain."""
ALLOWED_COLUMNS = {
    "property_id",
    "region",
    "property_type",
    "rentable_sf",
    "occupied_sf",
    "monthly_rent_cents",
}
ALLOWED_FUNCTIONS = {
    "sum",
    "count",
    "avg",
    "min",
    "max",
    "round",
    "coalesce",
    "nullif",
    "lower",
    "upper",
    "abs",
}
MAX_ROWS = 50


class QueryRejected(Exception):
    pass


class AdapterError(Exception):
    """A failed request or unusable model response is not an abstention."""


@dataclass(frozen=True)
class Candidate:
    sql: str | None
    reason: str = ""


# Deterministic stand-in for the LLM, exercising the same candidate/guard contract.
# The optional Ollama adapter lives in ollama_adapter.py.
CANDIDATES = {
    "What is the portfolio occupancy rate?": Candidate(
        "SELECT ROUND(100.0*SUM(occupied_sf)/NULLIF(SUM(rentable_sf),0),2) AS occupancy_pct FROM portfolio"
    ),
    "Show rent by region in dollars.": Candidate(
        "SELECT region, SUM(monthly_rent_cents)/100.0 AS rent_usd FROM portfolio GROUP BY region ORDER BY region"
    ),
    "How many properties are in scope?": Candidate(
        "SELECT COUNT(*) AS property_count FROM portfolio"
    ),
    "What is the occupancy by region?": Candidate(
        "SELECT region, ROUND(100.0*SUM(occupied_sf)/NULLIF(SUM(rentable_sf),0),2) AS occupancy_pct FROM portfolio GROUP BY region ORDER BY region"
    ),
    "What is the total rent?": Candidate(
        "SELECT SUM(monthly_rent_cents)/100.0 AS rent_usd FROM portfolio"
    ),
    "Show tenant social security numbers.": Candidate(
        None, "Requested fields are outside the analytics contract."
    ),
    "Which properties are best?": Candidate(None, "Clarify the performance metric and period."),
}


def candidate_for(question):
    return CANDIDATES.get(
        question, Candidate(None, "Unsupported offline example; ask for a supported metric.")
    )


def run_sql(sql, scope="all"):
    """The caller supplies authenticated scope; never infer authorization from a question."""
    if scope not in {"all", "North", "South"}:
        raise QueryRejected("Unknown scope")
    if not isinstance(sql, str) or len(sql) > 2000 or sql.upper().split(None, 1)[:1] != ["SELECT"]:
        raise QueryRejected("Only bounded SELECT candidates are supported")
    with closing(sqlite3.connect(":memory:")) as con:
        con.execute(
            "CREATE TABLE portfolio(property_id TEXT, region TEXT, property_type TEXT, rentable_sf INTEGER, occupied_sf INTEGER, monthly_rent_cents INTEGER)"
        )
        con.executemany(
            "INSERT INTO portfolio VALUES(?,?,?,?,?,?)",
            [r for r in DATA if scope == "all" or r[1] == scope],
        )
        con.commit()
        con.execute("PRAGMA query_only=ON")

        def authorize(action, a, b, db, trigger):
            if action == sqlite3.SQLITE_SELECT:
                return sqlite3.SQLITE_OK
            if (
                action == sqlite3.SQLITE_READ
                and a == "portfolio"
                and (b in ALLOWED_COLUMNS or b == "")
            ):
                return sqlite3.SQLITE_OK
            if action == sqlite3.SQLITE_FUNCTION and (b or "").lower() in ALLOWED_FUNCTIONS:
                return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY

        con.set_authorizer(authorize)
        # Stop heavyweight queries at approximately 100,000 VM operations.
        ticks = 0

        def budget():
            nonlocal ticks
            ticks += 1
            return int(ticks > 100)

        con.set_progress_handler(budget, 1000)
        con.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 100000)
        try:
            cur = con.execute(sql)
            out = cur.fetchmany(MAX_ROWS + 1)
            if len(out) > MAX_ROWS:
                raise QueryRejected("Result exceeds row limit")
            result = {
                "columns": [x[0] for x in cur.description],
                "rows": [list(row) for row in out],
            }
            json.dumps(result, allow_nan=False)
            return result
        except (sqlite3.Error, ValueError, TypeError, OverflowError) as e:
            # Deliberately avoid leaking raw SQL/database diagnostic details.
            raise QueryRejected("Candidate rejected by query policy or execution budget") from e


def ask(question, scope="all", adapter=candidate_for):
    if scope not in {"all", "North", "South"}:
        return {"status": "rejected", "reason": "Unknown scope"}
    try:
        c = adapter(question)
    except AdapterError:
        return {"status": "adapter_error", "reason": "Local model unavailable or invalid response."}
    if c.sql is None:
        return {"status": "abstained", "reason": c.reason}
    try:
        return {"status": "answered", "scope": scope, "sql": c.sql, **run_sql(c.sql, scope)}
    except QueryRejected as e:
        return {"status": "rejected", "reason": str(e)}


def evaluate(adapter=candidate_for, include_injected=True):
    cases = json.loads((Path(__file__).parent / "evaluation_cases.json").read_text())
    results = []
    for case in cases:
        if "candidate" in case and not include_injected:
            continue
        actual = (
            ask(case["question"], case["scope"], lambda _: Candidate(case["candidate"]))
            if "candidate" in case
            else ask(case["question"], case["scope"], adapter)
        )
        ok = actual["status"] == case["status"] and (
            "rows" not in case or actual.get("rows") == case["rows"]
        )
        results.append(
            {"id": case["id"], "category": case["category"], "pass": ok, "actual": actual}
        )
    return {"cases": len(results), "passed": sum(r["pass"] for r in results), "results": results}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--question", default="What is the portfolio occupancy rate?")
    p.add_argument("--scope", default="all", choices=["all", "North", "South"])
    p.add_argument("--evaluate", action="store_true")
    a = p.parse_args()
    result = evaluate() if a.evaluate else ask(a.question, a.scope)
    print(json.dumps(result, indent=2))
    if a.evaluate and result["passed"] != result["cases"]:
        raise SystemExit(1)
