"""Export a static, evaluated view of the Blender scene for browser navigation."""
import os
import sys
from pathlib import Path

import bpy

folder = Path(sys.argv[1])
bpy.ops.wm.open_mainfile(filepath=str(folder / "scene.blend"), use_scripts=False)
scene = bpy.context.scene
native = "OpaqueTerrain" in scene.objects
scene.frame_set(scene.frame_start if native else 0)
if native:
    from nature_view import make_study
    make_study(scene, folder)
terrain = (folder / "terrain.json").exists()
materials = "EXPORT" if terrain else "NONE"
if not terrain and folder.name != "coarse" and "--plain" not in sys.argv:
    from bake_view import bake
    materials = bake(bpy.context.scene, folder)
result = bpy.ops.export_scene.gltf(
    filepath=str(folder / "view.tmp.glb"), export_format="GLB",
    use_active_scene=native, use_renderable=True, export_apply=True, export_animations=False,
    export_materials=materials,
    export_cameras=True, export_lights=False, export_vertex_color="ACTIVE",
    export_active_vertex_color_when_no_material=True, export_gpu_instances=True,
)
if "FINISHED" not in result:
    raise RuntimeError("3D export did not finish")
tmp = folder / "view.tmp.glb"
with tmp.open("rb") as stream:
    header = stream.read(12)
if header[:4] != b"glTF" or int.from_bytes(header[8:], "little") != tmp.stat().st_size:
    raise ValueError("Incomplete GLB export")
tmp.replace(folder / "view.glb")
# bpy 4.2 can fault during Python shutdown after the exporter has finished.
# This isolated worker has closed its file and published it atomically.
sys.stdout.flush()
sys.stderr.flush()
os._exit(0)
