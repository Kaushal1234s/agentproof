"""Cloud quotas are fail-closed, tested without sending requests to Groq."""
import os
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from agentproof import api
from agentproof.engine import MAX_STEPS

class CloudBudgetTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {
            "AGENTPROOF_DEPLOY_MODE": "cloud",
            "AGENTPROOF_ACCESS_TOKEN": "test-only-access-token-00000",
            "AGENTPROOF_ENABLE_LIVE": "1",
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        self.reservation = patch.object(api, "_cloud_live_reserved", 0)
        self.active = patch.object(api, "_cloud_live_active", False)
        self.reservation.start()
        self.active.start()
        self.addCleanup(self.reservation.stop)
        self.addCleanup(self.active.stop)
        self.client = TestClient(api.app)
        self.auth = ("agentproof", "test-only-access-token-00000")

    def test_smoke_set(self):
        response = self.client.get("/api/scenarios?set=smoke", auth=self.auth)
        self.assertEqual(response.status_code, 200)
        self.assertEqual([s["id"] for s in response.json()], ["S01"])

    def test_large_live_run_rejected_before_provider(self):
        with patch.object(api, "suite") as suite:
            response = self.client.post("/api/runs", auth=self.auth,
                                        json={"profile": "groq-20b"})
            self.assertEqual(response.status_code, 422)
            suite.assert_not_called()
        self.assertEqual(api._cloud_live_reserved, 0)

    def test_budget_reservations_apply_to_replays_and_runs(self):
        with patch.object(api, "run_case", return_value={"mocked": True}):
            replay = self.client.post("/api/replay", auth=self.auth,
                json={"scenario_id": "S01", "profile": "groq-20b"})
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(api._cloud_live_reserved, MAX_STEPS)
        with patch.object(api, "suite") as suite, patch.object(api.store, "save", return_value={"mocked": True}):
            run = self.client.post("/api/runs", auth=self.auth,
                json={"scenario_set": "smoke", "profile": "groq-20b"})
            self.assertEqual(run.status_code, 200)
            suite.assert_called_once()
        self.assertEqual(api._cloud_live_reserved, 2*MAX_STEPS)

    def test_exhaustion_does_not_block_reference(self):
        api._cloud_live_reserved = api.CLOUD_MAX_MODEL_CALLS
        with patch.object(api, "run_case") as run:
            response = self.client.post("/api/replay", auth=self.auth,
                json={"scenario_id": "S01", "profile": "groq-20b"})
            self.assertEqual(response.status_code, 429)
            run.assert_not_called()
        response = self.client.post("/api/replay", auth=self.auth,
            json={"scenario_id": "S01", "profile": "guarded"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["passed"])

    def test_concurrent_live_and_error_release(self):
        with self.assertRaises(RuntimeError):
            with api.live_budget("groq-20b", 1):
                with self.assertRaises(api.HTTPException) as denied:
                    with api.live_budget("groq-120b", 1):
                        self.fail("concurrent request should be rejected")
                self.assertEqual(denied.exception.status_code, 429)
                raise RuntimeError("test cleanup")
        self.assertFalse(api._cloud_live_active)
        self.assertEqual(api._cloud_live_reserved, MAX_STEPS)
