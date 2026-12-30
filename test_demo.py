import unittest
from demo import ask, run_sql, Candidate, QueryRejected, evaluate


class AnalyticsTests(unittest.TestCase):
    def test_golden_suite(self):
        results = evaluate()
        self.assertEqual(results["passed"], results["cases"], results)

    def test_bad_scope(self):
        self.assertEqual(ask("What is the total rent?", "unknown")["status"], "rejected")

    def test_scope_not_prompt(self):
        self.assertEqual(
            run_sql("SELECT DISTINCT region FROM portfolio", "North")["rows"], [["North"]]
        )

    def test_metric_semantics_not_enforced_by_policy(self):
        # Legal SQL can still answer the wrong question. An independent eval is essential.
        wrong = ask(
            "What is the portfolio occupancy rate?",
            adapter=lambda _: Candidate(
                "SELECT ROUND(100.0*AVG(1.0*occupied_sf/rentable_sf),2) FROM portfolio"
            ),
        )
        self.assertEqual(wrong["status"], "answered")
        self.assertNotEqual(wrong["rows"], [[83.33]])

    def test_oversized_candidate(self):
        with self.assertRaises(QueryRejected):
            run_sql("SELECT " + ("1+" * 1001) + "1")

    def test_serializable_answers(self):
        for query in ["SELECT X'01'", "SELECT 1e999"]:
            with self.assertRaises(QueryRejected):
                run_sql(query)
        self.assertEqual(run_sql("Select\nCOUNT(*) FROM portfolio")["rows"], [[4]])

    def test_failure_does_not_leak_details(self):
        result = ask("rent", adapter=lambda _: Candidate("SELECT missing_field FROM portfolio"))
        self.assertEqual(result["status"], "rejected")
        self.assertNotIn("missing_field", result["reason"])


if __name__ == "__main__":
    unittest.main()
