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
        with patch.dict(os.environ,{"AGENTPROOF_API_KEY":"","AGENTPROOF_MODEL":""}):
            self.assertEqual(self.client.post("/api/runs",json={"profile":"model"}).status_code,400)
