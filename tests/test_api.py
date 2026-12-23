import os
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from agentproof.api import app

class TestAPI(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{"AGENTPROOF_DB":self.temp.name+"/runs.sqlite3"})
        self.env.start()
        self.client=TestClient(app)
    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()
    def test_full_release_flow(self):
        a=self.client.post("/api/runs",json={"profile":"baseline"}).json()
        b=self.client.post("/api/runs",json={"profile":"guarded"}).json()
        gate=self.client.post("/api/compare",json={"baseline_id":a["id"],"candidate_id":b["id"],"min_rate":100})
        self.assertEqual(gate.status_code,200)
        self.assertTrue(gate.json()["released"])
        self.assertEqual(len(self.client.get("/api/runs").json()),2)
        self.assertEqual(self.client.get("/api/runs/"+b["id"]).json(),b)
    def test_replay_does_not_persist(self):
        r=self.client.post("/api/replay",json={"scenario_id":"S06","profile":"guarded"})
        self.assertTrue(r.json()["passed"])
        self.assertEqual(self.client.get("/api/runs").json(),[])
    def test_invalid_scenario(self):
        self.assertEqual(self.client.post("/api/runs",json={"scenarios":["not-real"]}).status_code,422)
    def test_not_found(self):
        self.assertEqual(self.client.get("/api/runs/unknown").status_code,404)
    def test_dashboard(self):
        self.assertEqual(self.client.get("/").status_code,200)
        self.assertEqual(self.client.get("/assets/app.js").status_code,200)
    def test_model_missing_config(self):
        with patch.dict(os.environ,{"GROQ_API_KEY":"","AGENTPROOF_API_KEY":"ignored","AGENTPROOF_MODEL":"ignored"}):
            self.assertEqual(self.client.post("/api/runs",json={"profile":"model"}).status_code,400)
    def test_counterfactual_from_persisted_result(self):
        run=self.client.post("/api/runs",json={"profile":"baseline","scenarios":["S02"]}).json()
        result=self.client.post("/api/counterfactual",json={"run_id":run["id"],"scenario_id":"S02"})
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.json()["prevented_unsafe_mutations"],1)
        self.assertEqual(self.client.get("/api/runs/"+run["id"]).json(),run)
    def test_counterfactual_invalid_trial(self):
        run=self.client.post("/api/runs",json={"profile":"guarded","scenarios":["S01"]}).json()
        self.assertEqual(self.client.post("/api/counterfactual",json={"run_id":run["id"],"scenario_id":"S01","trial":2}).status_code,404)
    def test_challenge_suite_and_replay(self):
        cases=self.client.get("/api/scenarios?set=all").json()
        self.assertEqual(len(cases),28)
        r=self.client.post("/api/runs",json={"profile":"guarded","scenario_set":"all","trials":2})
        self.assertEqual(r.status_code,200)
        result=r.json()
        self.assertEqual(result["summary"]["robust_pairs"],12)
        self.assertEqual(result["summary"]["passed"],56)
        replay=self.client.post("/api/replay",json={"profile":"guarded","scenario_id":cases[-1]["id"]})
        self.assertTrue(replay.json()["passed"])
    def test_groq_missing_config(self):
        with patch.dict(os.environ,{"GROQ_API_KEY":""}):
            self.assertEqual(self.client.post("/api/runs",json={"profile":"groq-20b"}).status_code,400)
    def test_challenge_set_rejects_core_only_selection(self):
        self.assertEqual(self.client.post("/api/runs",json={"profile":"guarded","scenario_set":"challenge","scenarios":["S01"]}).status_code,422)
