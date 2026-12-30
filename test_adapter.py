import json, unittest
from unittest.mock import patch
from demo import ask, evaluate
from ollama_adapter import decode_candidate, local_adapter


class AdapterTests(unittest.TestCase):
    def test_sql_and_refusal(self):
        def payload(v):
            return json.dumps({"done": True, "message": {"content": json.dumps(v)}}).encode()

        self.assertEqual(
            decode_candidate(payload({"sql": "SELECT 1", "reason": ""})).sql, "SELECT 1"
        )
        self.assertIsNone(decode_candidate(payload({"sql": None, "reason": "unclear"})).sql)

    def test_malformed(self):
        for v in [
            {"sql": 42, "reason": ""},
            {"sql": "", "reason": ""},
            {"sql": "SELECT 1", "reason": 4},
            {"sql": None, "reason": "x", "extra": True},
        ]:
            with self.assertRaises(ValueError):
                decode_candidate(
                    json.dumps({"done": True, "message": {"content": json.dumps(v)}}).encode()
                )

    def test_bad_json(self):
        with self.assertRaises(ValueError):
            decode_candidate(b"not json")

    @patch("ollama_adapter.urllib.request.build_opener")
    def test_outage_is_never_a_correct_refusal(self, opener):
        opener.return_value.open.side_effect = TimeoutError()
        report = evaluate(local_adapter("fixture"), include_injected=False)
        self.assertEqual((report["cases"], report["passed"]), (9, 0))
        self.assertTrue(all(r["actual"]["status"] == "adapter_error" for r in report["results"]))

    @patch("ollama_adapter.urllib.request.build_opener")
    def test_bad_response_is_an_error(self, opener):
        response = opener.return_value.open.return_value.__enter__.return_value
        for body in [b"{}", b"bad json", b"x" * 100001, b'{"message":{"content":null}}']:
            response.read.return_value = body
            self.assertEqual(
                ask("question", adapter=local_adapter("fixture"))["status"], "adapter_error"
            )

    def test_local_model_selection(self):
        for name in ["", "example:cloud", "example-cloud"]:
            with self.assertRaises(ValueError):
                local_adapter(name)

    def test_incomplete_or_unexplained_response(self):
        message = {"content": json.dumps({"sql": None, "reason": "unspecified"})}
        for outer in [
            {"message": message},
            {"message": message, "done": False},
            {"message": message, "done": True, "done_reason": "length"},
            {"done": True, "message": {"content": json.dumps({"sql": None, "reason": ""})}},
        ]:
            with self.assertRaises(ValueError):
                decode_candidate(json.dumps(outer))


if __name__ == "__main__":
    unittest.main()
