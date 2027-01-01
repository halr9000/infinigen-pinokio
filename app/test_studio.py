"""Run with the app environment from the app directory. Never writes to outputs."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import json

import server


class StudioTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.client = server.app.test_client()
        for key, val in (("outputs",self.folder), ("active",None), ("progress",{})):
            p = patch.object(server,key,val)
            p.start()
            self.addCleanup(p.stop)

    def test_invalid_settings(self):
        for k,v in (("aspect","auto"), ("quality","max"), ("herd",19), ("trees",-1), ("birds",True),
                    ("caves","true"), ("water",96), ("erosion",61)):
            r = self.client.post("/jobs",json={"generator":"forest_valley",k:v})
            self.assertEqual(r.status_code,400,k)
        self.assertFalse(list(self.folder.iterdir()))

    def test_progress_and_backpressure(self):
        with patch.object(server.threading.Thread,"start"):
            r = self.client.post("/jobs",json={"generator":"karst_caves","render":True,"quality":"fine"})
            self.assertEqual(r.status_code,202)
            job = r.json["id"]
            status = self.client.get("/jobs/"+job).json
            self.assertTrue(status["settings"]["caves"])
            self.assertEqual(status["settings"]["aspect"],"16:9")
            self.assertGreater(status["progress"]["remaining"],0)
            self.assertEqual(self.client.post("/jobs",json={"generator":"island"}).status_code,409)
            server.progress.update(stage="Rendering",since=server.time.monotonic())
            (self.folder/job/"run.log").write_text("Sample 10/96 Remaining:01:08.50")
            p = self.client.get("/jobs/"+job).json["progress"]
            self.assertIn("10 / 96",p["stage"])
            self.assertIn(p["remaining"],[70,71])

    def test_estimate_uses_similar_runs(self):
        settings=dict(generator="alpine_lake",quality="draft",backend="CPU",render=True,
                      birds=0,herd=0,trees=5,caves=False)
        for i,seconds in enumerate([6,7,99]):
            folder=self.folder/str(i)
            folder.mkdir()
            (folder/"settings.json").write_text(json.dumps(settings))
            (folder/"timing.json").write_text(json.dumps({"Rendering":seconds}))
        self.assertEqual(server.plan(settings)["Rendering"],7)
        self.assertNotEqual(server.plan(dict(settings,quality="fine"))["Rendering"],7)


if __name__ == "__main__":
    unittest.main()
