"""Opt-in Cycles camera check. Uses a temporary scene and the real render worker."""
import json
import subprocess
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image
import server
import shots


def verify():
    with tempfile.TemporaryDirectory() as directory, patch.object(server, "outputs", Path(directory)):
        source = Path(directory)/"test-scene"
        dest = Path(directory)/"result"
        source.mkdir()
        dest.mkdir()
        backend = server.device()["backend"]
        python = server.python_gpu if backend=="CUDA" else server.sys.executable
        subprocess.run([python,"-c", """
import bpy,sys
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_uv_sphere_add(radius=.06, location=(.25,0,.15))
material=bpy.data.materials.new("Reference")
material.use_nodes=True
nodes=material.node_tree.nodes
light=nodes.new("ShaderNodeEmission")
material.node_tree.links.new(light.outputs[0],nodes.get("Material Output").inputs[0])
bpy.context.object.data.materials.append(material)
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[1])
""",source/"scene.blend"],check=True)
        shot = shots.settings(dict(position=[0,0,3],target=[0,0,0],up=[0,1,0],quality="proof",
                                   motion="orbit",seconds=2,first=12,last=13,stereo=True,
                                   ratio=16/9,fov=48))
        config = dict(backend=backend,source=source.name,shot=shot)
        (dest/"settings.json").write_text(json.dumps(config))
        with (dest/"log").open("wb") as log:
            try:
                server.render_shot(dest,config,log)
            except Exception:
                print((dest/"log").read_text(errors="replace")[-1500:])
                raise
        assert (dest/"movie.mp4").stat().st_size>0
        with zipfile.ZipFile(dest/"sequence.zip") as archive:
            records=json.loads(archive.read("cameras.json"))["frames"]
            assert [(r["frame"],r["eye"]) for r in records]==[(i,e) for i in (12,13) for e in ("left","right")]
            assert abs(np.linalg.norm(np.subtract(records[0]["camera_to_world"],records[1]["camera_to_world"])[:3,3])-.065)<1e-5
            for entry in records:
                clip = np.array(entry["projection"]) @ np.linalg.inv(entry["camera_to_world"]) @ [.25,0,.15,1]
                with archive.open(entry["file"]) as stream:
                    image=Image.open(stream).convert("L")
                    predicted=(clip[:2]/clip[3]*[1,-1]+1)*image.size/2
                    y,x=np.nonzero(np.asarray(image)>128)
                error=np.linalg.norm(predicted-[x.mean()+.5,y.mean()+.5])
                print(entry["file"],round(error,3),"pixels")
                assert error<1


if __name__=="__main__":
    verify()
