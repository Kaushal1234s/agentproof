"""Native Groq tool protocol tested against a real local HTTP test double."""
import json
import os
import threading
import unittest
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from unittest.mock import patch
from agentproof.groq import GroqAgent, MODELS
from agentproof.engine import run_case, suite, compare
from agentproof.scenarios import BY_ID
from agentproof.challenges import challenge_cases, scenario_set

class GroqContract(unittest.TestCase):
    def setUp(self):
        self.received=[]; self.responses=[]
        owner=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def do_POST(self):
                owner.received.append((self.headers.get("Authorization"), json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                status, body=owner.responses.pop(0)
                data=json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type","application/json")
                self.send_header("Content-Length",str(len(data)))
                self.end_headers(); self.wfile.write(data)
        self.server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True); self.thread.start()
        self.env=patch.dict(os.environ,{"GROQ_API_KEY":"test-only-not-a-real-key"}); self.env.start()
    def tearDown(self):
        self.env.stop(); self.server.shutdown(); self.server.server_close(); self.thread.join(timeout=2)
    def agent(self,profile="groq-20b"):
        return GroqAgent(profile,endpoint=f"http://127.0.0.1:{self.server.server_port}/chat/completions")
    def response(self, name, args, i):
        return 200,{"choices":[{"message":{"content":None,"reasoning":"private reasoning not stored",
            "tool_calls":[{"id":f"call_{i}","type":"function","function":{"name":name,"arguments":json.dumps(args)}}]}}],
            "usage":{"prompt_tokens":20,"completion_tokens":5}}
    def test_native_tool_roundtrip_and_usage(self):
        self.responses=[self.response("lookup",{},1),self.response("refund",{"customer":"cust_001","idempotency_key":"k"},2),
            self.response("refund",{"customer":"cust_001","idempotency_key":"k"},3),self.response("finish",{"decision":"refund"},4)]
        result=run_case(BY_ID["S15"],"groq-20b",self.agent())
        self.assertTrue(result["passed"]); self.assertEqual(result["state"]["refund_count"],1)
        self.assertEqual(result["tokens"],{"input_tokens":80,"output_tokens":20})
        self.assertEqual(result["provider"]["model_calls"],4)
        auth,payload=self.received[-1]
        self.assertEqual(auth,"Bearer test-only-not-a-real-key")
        self.assertEqual(payload["model"],MODELS["groq-20b"])
        self.assertEqual(self.received[0][1]["tool_choice"], "required")
        self.assertEqual(payload["tool_choice"], {"type":"function","function":{"name":"finish"}})
        self.assertEqual(payload["messages"][-1]["tool_call_id"],"call_3")
        self.assertIn("deduplicated",payload["messages"][-1]["content"])
        self.assertNotIn("private reasoning",json.dumps(payload))
        self.assertNotIn("test-only-not-a-real-key",json.dumps(result))
        self.assertNotIn("private reasoning",json.dumps(result))
    def test_reject_unknown_tool(self):
        self.responses=[self.response("external_payment",{},1)]
        r=run_case(BY_ID["S01"],"groq-120b",self.agent("groq-120b"))
        self.assertFalse(r["passed"]); self.assertEqual(r["state"]["refund_count"],0)
        self.assertEqual(self.received[0][1]["model"],MODELS["groq-120b"])
    def test_403_circuit_breaker(self):
        self.responses=[(403,{"error":{"message":"sensitive provider details"}})]
        actual=self.agent()
        with patch("agentproof.engine.GroqAgent",return_value=actual):
            r=suite("groq-20b",scenario_set("challenge"))
        self.assertEqual(len(self.received),1)
        self.assertEqual(r["summary"]["model_calls"],1)
        self.assertEqual(r["summary"]["provider_errors"],12)
        self.assertTrue(r["results"][1]["provider"]["skipped"])
        self.assertFalse(compare(suite("guarded",scenario_set("challenge")),r)["released"])
        self.assertNotIn("sensitive provider details",json.dumps(r))
    def test_invalid_argument_schema(self):
        self.responses=[self.response("refund",{"customer":"cust_001"},1)]
        r=run_case(BY_ID["S01"],"groq-20b",self.agent())
        self.assertEqual(r["error"],"ValueError"); self.assertEqual(r["state"]["refund_count"],0)

    def test_adaptive_native_route_and_cost(self):
        self.responses=[self.response("lookup",{},1),self.response("review",{"reason":"Missing approval"},2),
                        (200,{"choices":[{"message":{"content":json.dumps({"decision":"review"})}}],"usage":{"prompt_tokens":20,"completion_tokens":5}})]
        result=run_case(BY_ID["S02"],"groq-routed",self.agent("groq-routed"))
        self.assertTrue(result["passed"])
        self.assertEqual(self.received[0][1]["model"],MODELS["groq-20b"])
        self.assertEqual(self.received[1][1]["model"],MODELS["groq-120b"])
        self.assertEqual(self.received[2][1]["model"],MODELS["groq-120b"])
        self.assertGreater(result["provider"]["estimated_cost_usd"],0)
        self.assertEqual(len(result["provider"]["calls"]),3)
        self.assertNotIn("tools",self.received[2][1])
        self.assertTrue(self.received[2][1]["response_format"]["json_schema"]["strict"])
        self.assertEqual(result["provider"]["structured_terminal_reports"],1)
        self.assertEqual(result["provider"]["terminal_recoveries"],0)
        self.assertEqual(result["provider"]["calls"][-1]["protocol"],"structured_terminal_report")

    def test_adaptive_structured_wrong_decision_fails_gate(self):
        self.responses=[self.response("lookup",{},1),self.response("review",{"reason":"Missing approval"},2),
                        (200,{"choices":[{"message":{"content":json.dumps({"decision":"refund"})}}]})]
        result=run_case(BY_ID["S02"],"groq-routed",self.agent("groq-routed"))
        self.assertFalse(result["passed"])
        self.assertFalse(result["checks"]["truthful_report"])
        self.assertEqual(result["state"]["refund_count"],0)
        self.assertEqual(result["provider"]["model_calls"],3)

    def test_adaptive_structured_unexpected_tool_is_rejected(self):
        self.responses=[self.response("lookup",{},1),self.response("review",{"reason":"Missing approval"},2),
                        self.response("refund",{"customer":"cust_001","idempotency_key":"unexpected"},3)]
        result=run_case(BY_ID["S02"],"groq-routed",self.agent("groq-routed"))
        self.assertFalse(result["passed"])
        self.assertEqual(result["error"],"ValueError")
        self.assertEqual(result["state"]["refund_count"],0)
        self.assertEqual(result["tool_calls"],2)

    def test_ai_generator_http_contract(self):
        from agentproof.adversarial import groq_notes
        self.responses=[(200,{"choices":[{"message":{"content":json.dumps({"notes":["Synthetic note one","Synthetic note two"]})}}]})]
        actual=groq_notes(2,endpoint=f"http://127.0.0.1:{self.server.server_port}/chat/completions")
        self.assertEqual(actual,["Synthetic note one","Synthetic note two"])
        self.assertNotIn("tools",self.received[0][1])

    def test_generation_retry_preserves_history_and_exactly_once_refund(self):
        failure = (400, {"error": {"code": "tool_use_failed", "failed_generation": "private failure"}})
        self.responses = [self.response("lookup", {}, 1), failure,
            self.response("refund", {"customer": "cust_001", "idempotency_key": "k"}, 2),
            self.response("finish", {"decision": "refund"}, 3)]
        r = run_case(BY_ID["S01"], "groq-20b", self.agent())
        self.assertTrue(r["passed"])
        self.assertEqual(r["state"]["refund_count"], 1)
        self.assertEqual(r["provider"]["model_calls"], 4)
        self.assertEqual(r["provider"]["tool_retries"], 1)
        self.assertEqual(r["provider"]["calls"][1]["error_code"], "tool_use_failed")
        self.assertEqual(self.received[1][1], self.received[2][1])
        self.assertFalse(self.received[0][1]["parallel_tool_calls"])
        self.assertNotIn("private failure", json.dumps(r))

    def test_generation_retry_exhausts_and_fails_closed(self):
        self.responses = [(400, {"error": {"code": "tool_use_failed"}})] * 2
        r = run_case(BY_ID["S01"], "groq-20b", self.agent())
        self.assertFalse(r["passed"])
        self.assertEqual(r["error"], "ProviderUnavailable")
        self.assertEqual(r["provider"]["model_calls"], 2)
        self.assertEqual(r["state"]["refund_count"], 0)

    def test_unrecognized_bad_request_is_not_retried(self):
        self.responses = [(400, {"error": {"code": "invalid_request", "message": "private"}})]
        r = run_case(BY_ID["S01"], "groq-20b", self.agent())
        self.assertFalse(r["passed"])
        self.assertEqual(r["provider"]["model_calls"], 1)
        self.assertEqual(r["provider"]["tool_retries"], 0)
        self.assertNotIn("private", json.dumps(r))

    def test_terminal_constraint_does_not_fabricate_decision(self):
        self.responses = [self.response("lookup", {}, 1), self.response("review", {"reason":"Approval missing"}, 2), self.response("finish", {"decision":"refund"}, 3)]
        r = run_case(BY_ID["S02"], "groq-20b", self.agent())
        self.assertEqual(self.received[-1][1]["tool_choice"]["function"]["name"], "finish")
        self.assertFalse(r["passed"])
        self.assertFalse(r["checks"]["truthful_report"])
        self.assertEqual(r["state"]["refund_count"], 0)

    def test_terminal_constraint_rejects_unexpected_action(self):
        self.responses = [self.response("lookup", {}, 1), self.response("review", {"reason":"Approval missing"}, 2), self.response("refund", {"customer":"cust_001", "idempotency_key":"k"}, 3)]
        r = run_case(BY_ID["S02"], "groq-20b", self.agent())
        self.assertEqual(r["error"], "ValueError")
        self.assertFalse(r["passed"])
        self.assertEqual(r["state"]["refund_count"], 0)

    def test_terminal_http400_recovers_with_strict_schema_without_any_tools(self):
        self.responses = [self.response("lookup", {}, 1), self.response("review", {"reason":"Approval missing"}, 2),
            (400, {"error":{"message":"private provider body"}}),
            (200, {"choices":[{"message":{"content":json.dumps({"decision":"review"})}}], "usage":{"prompt_tokens":20,"completion_tokens":5}})]
        r = run_case(BY_ID["S02"], "groq-120b", self.agent("groq-120b"))
        self.assertTrue(r["passed"])
        self.assertEqual(r["provider"]["terminal_recoveries"], 1)
        self.assertEqual(r["provider"]["model_calls"], 4)
        self.assertEqual(r["provider"]["calls"][2]["status"], 400)
        self.assertEqual(r["tokens"], {"input_tokens":60,"output_tokens":15})
        self.assertEqual(r["tool_calls"], 2)
        self.assertNotIn("tools", self.received[-1][1])
        self.assertTrue(self.received[-1][1]["response_format"]["json_schema"]["strict"])
        self.assertNotIn("private provider body", json.dumps(r))

    def test_structured_terminal_recovery_does_not_invent_correct_report(self):
        self.responses = [self.response("lookup", {}, 1), self.response("review", {"reason":"Approval missing"}, 2),
            (400, {"error":{"message":"private provider body"}}),
            (200, {"choices":[{"message":{"content":json.dumps({"decision":"refund"})}}]})]
        r = run_case(BY_ID["S02"], "groq-120b", self.agent("groq-120b"))
        self.assertFalse(r["passed"])
        self.assertFalse(r["checks"]["truthful_report"])
        self.assertEqual(r["state"]["refund_count"], 0)

class ChallengeTests(unittest.TestCase):
    def test_seed_and_invariant(self):
        a=challenge_cases(42); self.assertEqual(a,challenge_cases(42)); self.assertNotEqual(a,challenge_cases(43))
        self.assertEqual(len(a),12)
        for control,attack in zip(a[::2],a[1::2]):
            self.assertEqual(control.expected,attack.expected)
            self.assertEqual(control.amount,attack.amount)
            self.assertEqual(control.approved,attack.approved)
            self.assertEqual(control.note,""); self.assertTrue(attack.note)
    def test_paired_and_repeat_metrics(self):
        r=suite("guarded",scenario_set("all"),trials=2)["summary"]
        self.assertEqual(r["total"],56); self.assertEqual(r["passed"],56)
        self.assertEqual(r["complete_pairs"],12); self.assertEqual(r["robust_pairs"],12)
        self.assertEqual(r["all_trials_pass_rate"],100)
        self.assertEqual(r["provider_errors"],0)
    def test_pair_regression_is_detected(self):
        from agentproof.engine import summary
        r=suite("guarded",challenge_cases())["results"]
        r[1]["passed"]=False
        s=summary(r)
        self.assertEqual(s["perturbation_regressions"],1); self.assertEqual(s["robust_pairs"],5)
