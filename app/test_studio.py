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
        for key, val in (("outputs",self.folder), ("active",None), ("progress",{}), ("waiting",[])):
            p = patch.object(server,key,val)
            p.start()
            self.addCleanup(p.stop)

    def test_render_camera_snapshot(self):
        source = self.folder/"demo-1"
        source.mkdir()
        (source/"scene.blend").touch()
        data = dict(motion="orbit", seconds=2, quality="ultra", position=[1,0,5],
                    target=[0,0,0], up=[0,1,0], ratio=9/16, fov=48, orthoHeight=5)
        with patch.object(server.threading.Thread,"start"):
            estimate = self.client.post("/jobs/demo-1/render/estimate",json=data)
            self.assertGreater(estimate.json["seconds"],0)
            self.assertFalse(self.client.get("/jobs").json["jobs"])
            r = self.client.post("/jobs/demo-1/render", json=data)
            self.assertEqual(r.status_code,202)
            job = self.client.get("/jobs/"+r.json["id"]).json
            shot = job["settings"]["shot"]
            self.assertEqual((shot["width"],shot["height"],shot["frames"]),(2160,3840,48))
            self.assertEqual(shot["orthoHeight"],5)
            self.assertIn("frame 1 of 48",job["progress"]["stage"])
            self.assertEqual(list(source.iterdir()),[source/"scene.blend"])
            for bad in ({"motion":"other"},{"seconds":1000},{"ratio":0},{"up":[0,0,0]},
                        {"position":[0,0,0]},{"quality":"other"},{"fov":None}):
                self.assertEqual(self.client.post("/jobs/demo-1/render",json={**data,**bad}).status_code,400)
            self.assertEqual(self.client.post("/jobs/missing/render",json=data).status_code,404)

    def test_saved_cameras_and_frame_range(self):
        source = self.folder/"source"
        source.mkdir()
        (source/"scene.blend").touch()
        url = "/jobs/source/cameras"
        data = dict(name="Wide", motion="orbit", seconds=2, quality="proof",
                    position=[0,0,3], target=[0,0,0], up=[0,1,0], ratio=1.5, fov=48,
                    first=12, last=13, stereo=True)
        saved = self.client.post(url,json=data).json["Wide"]
        self.assertEqual(saved["frames"],2)
        self.assertEqual(saved["images"],4)
        self.assertTrue(saved["sequence"])
        self.assertEqual(self.client.get(url).json["Wide"],saved)
        for bad in ({"first":0},{"last":49},{"last":11},{"stereo":"yes"},{"baseline":0},
                    {"orthoHeight":3},{"sequence":1},{"name":"   "}):
            self.assertEqual(self.client.post(url,json={**data,**bad}).status_code,400)
        self.assertEqual(self.client.delete(url,json={"name":"Wide"}).json,{})
        self.assertEqual(self.client.get("/jobs/missing/cameras").status_code,404)

    def test_single_frame_from_path(self):
        shot = server.shots.settings(dict(motion="push",quality="hd",position=[0,0,3],
                                     target=[0,0,0],up=[0,1,0],ratio=1,fov=48,first=25,last=25))
        self.assertEqual((shot["frames"],shot["images"],shot["first"]),(1,1,25))

    def test_annotations_require_archive(self):
        camera=dict(motion="still",quality="hd",position=[0,0,3],target=[0,0,0],
                    up=[0,1,0],ratio=1,fov=48)
        self.assertFalse(server.shots.settings(camera)["sequence"])
        self.assertTrue(server.shots.settings(dict(camera,annotations=True))["sequence"])
        with self.assertRaises(ValueError):
            server.shots.settings(dict(camera,annotations=1))

    def test_camera_flow_motion_and_occlusion(self):
        from annotations import camera_flow
        import numpy as np
        for perspective in (False,True):
            with self.subTest(perspective=perspective):
                projection=np.eye(4)
                if perspective:
                    projection[3]=[0,0,-1,0]
                pose=np.eye(4)
                first=dict(projection=projection, camera_to_world=pose.copy())
                pose[0,3]=.5 if perspective else .25
                pose[1,3]=pose[0,3]
                second=dict(projection=projection, camera_to_world=pose)
                depth=np.full((8,8),2,dtype=np.float32)
                ids=np.ones_like(depth,dtype=np.uint16)
                next_ids=ids.copy()
                next_ids[2,2]=2
                next_depth=depth.copy()
                next_depth[3,3]=1
                flow,mask=camera_flow(first,second,depth,next_depth,ids,next_ids)
                self.assertEqual(mask.sum(),47)
                self.assertFalse(mask[1,3])
                self.assertFalse(mask[2,4])
                self.assertTrue(np.all(flow[mask]==[-1,1]))
                self.assertTrue(np.all(flow[~mask]==0))

    def test_invalid_settings(self):
        for k,v in (("aspect","auto"), ("quality","max"), ("herd",19), ("trees",-1), ("birds",True),
                    ("caves","true"), ("water",96), ("erosion",61)):
            r = self.client.post("/jobs",json={"generator":"forest_valley",k:v})
            self.assertEqual(r.status_code,400,k)
        self.assertFalse(list(self.folder.iterdir()))

    def test_optional_preview_failure_keeps_model(self):
        with patch.object(server.threading.Thread,"start"):
            job = self.client.post("/jobs",json={"generator":"tv_setup_rand","seed":913467,"render":True}).json["id"]
        folder = self.folder/job
        settings = json.loads((folder/"settings.json").read_text())
        (folder/"view.glb").write_bytes(b"glTF")
        with patch.object(server,"execute"), patch.object(server,"preview",side_effect=RuntimeError("preview failure")):
            server.run(folder, [], settings)
        result = self.client.get("/jobs/"+job).json
        self.assertEqual(result["state"],"Complete")
        self.assertIn("Optional preview failed",result["log"])

    def test_running_cancel_then_next_job(self):
        with patch.object(server.threading.Thread,"start"):
            one, two = [self.client.post("/jobs",json={"generator":"island","seed":i}).json["id"] for i in (1,2)]
            self.assertEqual(self.client.post("/jobs/"+one+"/cancel").status_code,202)
            server.run(self.folder/one, [], {"generator":"island"})
            self.assertEqual(self.client.get("/jobs/"+one).json["state"],"Cancelled")
            self.assertEqual(server.active,two)
            self.assertFalse(server.cancelled.is_set())
            self.assertEqual(self.client.get("/jobs/"+two).json["settings"]["seed"],2)

    def test_progress_and_queue(self):
        with patch.object(server.threading.Thread,"start"):
            r = self.client.post("/jobs",json={"generator":"karst_caves","render":True,"quality":"fine"})
            self.assertEqual(r.status_code,202)
            job = r.json["id"]
            status = self.client.get("/jobs/"+job).json
            self.assertTrue(status["settings"]["caves"])
            self.assertEqual(status["settings"]["aspect"],"16:9")
            self.assertGreater(status["progress"]["remaining"],0)
            config = {"generator":"island"}
            self.assertGreater(self.client.post("/estimate",json=config).json["seconds"],0)
            pending = [self.client.post("/jobs",json=config).json["id"] for _ in range(2)]
            info = self.client.get("/jobs").json
            self.assertEqual(info["queued"],pending)
            self.assertTrue(all(info["estimates"][key]>0 for key in [job,*pending]))
            self.assertEqual(self.client.get("/jobs/"+pending[0]).json["state"],"Queued")
            self.client.post("/jobs/"+pending[0]+"/cancel")
            self.assertEqual(self.client.post("/queue/clear").json["cleared"],1)
            self.assertEqual(self.client.get("/jobs").json["active"],job)
            for item in pending:
                self.assertEqual(self.client.get("/jobs/"+item).json["state"],"Cancelled")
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

    def test_nature_input_validation(self):
        with patch.dict(server.catalog, Nature=list(server.nature.RECIPES)):
            for data in ({"detail":"../bad"}, {"detail":[]}, {"leaves":1}, {"leaves":True}):
                response = self.client.post("/jobs", json={"generator":"nature_desert", **data})
                self.assertEqual(response.status_code, 400)
        self.assertFalse(list(self.folder.iterdir()))

    def test_nature_job_and_downloads(self):
        with patch.dict(server.catalog, Nature=list(server.nature.RECIPES)), \
             patch.object(server.nature, "ready", return_value=False), \
             patch.object(server.threading.Thread, "start"):
            payload = dict(generator="nature_forest", seed=8, aspect="9:16", detail="light")
            response = self.client.post("/jobs", json=payload)
            self.assertEqual(response.status_code, 202)
            job = response.json["id"]
            folder = self.folder/job
            self.assertEqual(server.progress["stage"], server.nature.SETUP)
            commands = json.loads((folder/"args.json").read_text())
            for stage in [server.nature.COARSE, server.nature.FINE]:
                self.assertIn("forest.gin", commands[stage])
                self.assertIn("compose_nature.trees_chance=1.0", commands[stage])
                self.assertIn("execute_tasks.generate_resolution=(288,512)", commands[stage])
            (folder/"coarse").mkdir()
            (folder/"coarse/scene.blend").touch()
            (folder/"scene.blend").write_bytes(b"test")
            (folder/"run.log").write_text("Searching for camera viewpoints: 42/100 [00:08]")
            server.progress.update(stage=server.nature.COARSE)
            result = self.client.get("/jobs/"+job).json
            self.assertEqual(result["settings"]["detail"], "light")
            self.assertIn("42/100", result["progress"]["stage"])
            self.assertIn("scene.blend", result["files"])
            self.assertNotIn("coarse/scene.blend", result["files"])
            with self.client.get(f"/files/{job}/scene.blend") as download:
                self.assertEqual(download.data, b"test")

    def test_full_and_terrain_are_separate(self):
        for detail in ("full", "terrain"):
            settings = dict(generator="nature_desert", seed=42, aspect="16:9",
                            detail=detail, leaves=detail=="full")
            commands = server.nature.recipe(self.folder, settings, 1024)
            coarse = commands[server.nature.COARSE]
            self.assertIn("desert.gin", coarse)
            self.assertEqual("no_assets.gin" in coarse, detail=="terrain")
            self.assertEqual("compose_nature.leaf_particles_chance=0.0" in coarse, detail=="terrain")


if __name__ == "__main__":
    unittest.main()
