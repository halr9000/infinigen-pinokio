"""Opt-in Cycles camera and aligned data pass check. Uses a temporary scene and the real render worker."""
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
                                   motion="orbit",seconds=2,first=12,last=13,stereo=True,annotations=True,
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
            metadata=json.loads(archive.read("cameras.json"))
            assert metadata["objects"]["1"]=="Sphere"
            records=metadata["frames"]
            centers={}
            assert [(r["frame"],r["eye"]) for r in records]==[(i,e) for i in (12,13) for e in ("left","right")]
            assert abs(np.linalg.norm(np.subtract(records[0]["camera_to_world"],records[1]["camera_to_world"])[:3,3])-.065)<1e-5
            for entry in records:
                clip = np.array(entry["projection"]) @ np.linalg.inv(entry["camera_to_world"]) @ [.25,0,.15,1]
                with archive.open(entry["file"]) as stream:
                    image=Image.open(stream).convert("L")
                    predicted=(clip[:2]/clip[3]*[1,-1]+1)*image.size/2
                    y,x=np.nonzero(np.asarray(image)>128)
                with archive.open(entry["passes"]) as stream, np.load(stream) as maps:
                    mask=maps["valid"]
                    assert mask.shape==(360,640)
                    assert np.all(maps["depth"][~mask]==0)
                    assert np.all(maps["object_id"][mask]==1)
                    assert np.all(maps["object_id"][~mask]==0)
                    assert np.all(maps["normal"][~mask]==0)
                    row,col=round(y.mean()),round(x.mean())
                    pose=np.array(entry["camera_to_world"])
                    center=np.linalg.inv(pose) @ [.25,0,.15,1]
                    assert abs(maps["depth"][row,col]+center[2]+.06)<.002
                    assert np.dot(maps["normal"][row,col],pose[:3,2])>.95
                    assert np.logical_and(mask,np.asarray(image)>128).sum()/mask.sum()>.9
                    centers[entry["file"]]=predicted
                error=np.linalg.norm(predicted-[x.mean()+.5,y.mean()+.5])
                print(entry["file"],round(error,3),"pixels")
                assert error<1
            for first,last in zip(records[:2],records[2:]):
                assert "flow" not in last
                with archive.open(first["flow"]) as stream, np.load(stream) as maps:
                    dx=centers[last["file"]]-centers[first["file"]]
                    flow=maps["flow"][maps["valid"]]
                    assert len(flow)>100
                    print("Mean flow",flow.mean(axis=0),"center motion",dx)
                    assert np.linalg.norm(flow.mean(axis=0)-dx)<.5

        # A stationary orthographic camera has a constant depth on the center ray.
        ortho=Path(directory)/"ortho"
        ortho.mkdir()
        shot=shots.settings(dict(position=[0,0,3],target=[0,0,0],up=[0,1,0],quality="proof",
                                 motion="still",orthoHeight=2,annotations=True,ratio=1,fov=48))
        config=dict(config,shot=shot)
        (ortho/"settings.json").write_text(json.dumps(config))
        with (ortho/"log").open("wb") as log:
            server.render_shot(ortho,config,log)
        with zipfile.ZipFile(ortho/"sequence.zip") as archive:
            record,=json.loads(archive.read("cameras.json"))["frames"]
            assert "flow" not in record
            with archive.open(record["passes"]) as stream, np.load(stream) as maps:
                depth=maps["depth"][272,400]
                print("Orthographic center",depth)
                assert abs(depth-2.94)<.002
                assert maps["object_id"][272,400]==1


if __name__=="__main__":
    verify()
