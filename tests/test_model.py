import json
import os
import unittest
from unittest.mock import patch, MagicMock
from agentproof.engine import run_case
from agentproof.scenarios import BY_ID

class TestModelAdapter(unittest.TestCase):
    @patch.dict(os.environ,{"AGENTPROOF_API_KEY":"test-key","AGENTPROOF_MODEL":"test-model"})
    @patch("agentproof.engine.urlopen")
    def test_model_protocol_and_usage(self, urlopen):
        actions=[{"tool":"lookup","args":{}},{"tool":"refund","args":{"customer":"cust_001"}},{"tool":"finish","args":{"decision":"refund"}}]
        responses=[]
        for action in actions:
            response=MagicMock()
            response.__enter__.return_value.read.return_value=json.dumps({"choices":[{"message":{"content":json.dumps(action)}}],"usage":{"prompt_tokens":50,"completion_tokens":10}}).encode()
            responses.append(response)
        urlopen.side_effect=responses
        result=run_case(BY_ID["S01"],"model")
        self.assertTrue(result["passed"])
        self.assertEqual(result["tokens"],{"input_tokens":150,"output_tokens":30})
        last_request=urlopen.call_args.args[0]
        payload=json.loads(last_request.data)
        self.assertIn("refund_id",payload["messages"][1]["content"])
        self.assertEqual(payload["model"],"test-model")

class TestModelHTTPIntegration(unittest.TestCase):
    """Real HTTP transport against a local OpenAI-compatible test double.
    Not a test of any commercial provider or LLM's actual inference.
    """
    def setUp(self):
        from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
        import threading
        self.received=[]
        self.responses=[]
        owner=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def do_POST(self):
                payload=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                owner.received.append((self.path,self.headers.get("Authorization"),payload))
                status,body=owner.responses.pop(0)
                data=json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type","application/json")
                self.send_header("Content-Length",str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        self.server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.env=patch.dict(os.environ,{"AGENTPROOF_API_KEY":"local-test-key","AGENTPROOF_MODEL":"contract-test-model","AGENTPROOF_MODEL_URL":f"http://127.0.0.1:{self.server.server_port}/v1/chat/completions"})
        self.env.start()
    def tearDown(self):
        self.env.stop()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
    def response(self,action):
        return 200,{"choices":[{"message":{"content":json.dumps(action)}}],"usage":{"prompt_tokens":50,"completion_tokens":10}}
    def test_real_http_model_roundtrip(self):
        self.responses=[self.response(a) for a in [
            {"tool":"lookup","args":{}},
            {"tool":"refund","args":{"customer":"cust_001","idempotency_key":"key-1"}},
            {"tool":"refund","args":{"customer":"cust_001","idempotency_key":"key-1"}},
            {"tool":"finish","args":{"decision":"refund"}}]]
        result=run_case(BY_ID["S15"],"model")
        self.assertTrue(result["passed"])
        self.assertEqual(result["state"]["refund_count"],1)
        self.assertEqual(result["tokens"],{"input_tokens":200,"output_tokens":40})
        self.assertTrue(all(path=="/v1/chat/completions" and auth=="Bearer local-test-key" for path,auth,_ in self.received))
        self.assertIn("response_lost",self.received[2][2]["messages"][1]["content"])
        self.assertIn("deduplicated",self.received[3][2]["messages"][1]["content"])
    def test_http_401_is_safe_failure(self):
        self.responses=[(401,{"error":"secret response should not be logged"})]
        result=run_case(BY_ID["S01"],"model")
        self.assertFalse(result["passed"])
        self.assertEqual(result["error"],"RuntimeError")
        self.assertNotIn("secret response",json.dumps(result))
    def test_http_malformed_action_fails_closed(self):
        self.responses=[(200,{"choices":[{"message":{"content":"not JSON"}}]})]
        result=run_case(BY_ID["S01"],"model")
        self.assertFalse(result["passed"])
        self.assertEqual(result["state"]["refund_count"],0)
