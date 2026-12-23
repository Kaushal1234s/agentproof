"""Regression coverage for Groq-only live-provider configuration."""
import json
import os
import unittest
from unittest.mock import patch, MagicMock
from agentproof.engine import run_case
from agentproof.groq import GroqAgent, ENDPOINT, MODELS
from agentproof.scenarios import BY_ID

class TestGroqOnlyConfiguration(unittest.TestCase):
    def test_obsolete_credentials_cannot_enable_live_mode(self):
        with patch.dict(os.environ,{"GROQ_API_KEY":"","AGENTPROOF_API_KEY":"old-key","AGENTPROOF_MODEL":"old-model","AGENTPROOF_MODEL_URL":"https://example.invalid"}):
            with self.assertRaisesRegex(ValueError,"GROQ_API_KEY"):
                run_case(BY_ID["S01"],"model")

    def test_legacy_alias_uses_native_routed_groq(self):
        with patch("agentproof.engine.GroqAgent") as build:
            build.return_value.next.side_effect=[
                {"tool":"lookup","args":{}},
                {"tool":"refund","args":{"customer":"cust_001","idempotency_key":"key"}},
                {"tool":"finish","args":{"decision":"refund"}}
            ]
            result=run_case(BY_ID["S01"],"model")
        build.assert_called_once_with("groq-routed")
        self.assertTrue(result["passed"])

    def test_endpoint_and_authorization_ignore_obsolete_overrides(self):
        with patch.dict(os.environ,{"GROQ_API_KEY":"test-groq-only","AGENTPROOF_API_KEY":"old-key","AGENTPROOF_MODEL":"old-model","AGENTPROOF_MODEL_URL":"https://example.invalid"}):
            with patch("agentproof.groq.urlopen") as mock:
                response=MagicMock()
                response.__enter__.return_value.status=200
                response.__enter__.return_value.read.return_value=json.dumps({"choices":[{"message":{"tool_calls":[{"id":"call_1","type":"function","function":{"name":"lookup","arguments":"{}"}}]}}]}).encode()
                mock.return_value=response
                agent=GroqAgent("groq-20b")
                self.assertEqual(agent.next(BY_ID["S01"],[]),{"tool":"lookup","args":{}})
                request=mock.call_args.args[0]
                self.assertEqual(request.full_url,ENDPOINT)
                self.assertEqual(request.headers["Authorization"],"Bearer test-groq-only")
                self.assertEqual(json.loads(request.data)["model"],MODELS["groq-20b"])

    def test_reference_mode_still_works_without_any_credential(self):
        with patch.dict(os.environ,{"GROQ_API_KEY":""}):
            self.assertTrue(run_case(BY_ID["S01"],"guarded")["passed"])
