import json,unittest
from ollama_adapter import decode_candidate
class AdapterTests(unittest.TestCase):
    def test_sql_and_refusal(self):
        def payload(v): return json.dumps({'message':{'content':json.dumps(v)}}).encode()
        self.assertEqual(decode_candidate(payload({'sql':'SELECT 1','reason':''})).sql,'SELECT 1')
        self.assertIsNone(decode_candidate(payload({'sql':None,'reason':'unclear'})).sql)
    def test_malformed(self):
        for v in [{'sql':42,'reason':''},{'sql':'','reason':''},{'sql':'SELECT 1','reason':4},{'sql':None,'reason':'x','extra':True}]:
            with self.assertRaises(ValueError):
                decode_candidate(json.dumps({'message':{'content':json.dumps(v)}}).encode())
    def test_bad_json(self):
        with self.assertRaises(ValueError):decode_candidate(b'not json')
if __name__=='__main__': unittest.main()
