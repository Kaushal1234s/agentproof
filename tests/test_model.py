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
