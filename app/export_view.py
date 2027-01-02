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
    placements = make_study(scene, folder, canopy="--plain" not in sys.argv)
terrain = (folder / "terrain.json").exists()
materials = "EXPORT" if terrain else "NONE"
notes = []
if "--plain" in sys.argv:
    notes.append("Surface export failed. Geometry only. Repeated foliage is omitted.")
if not terrain and "--plain" not in sys.argv:
    from bake_view import bake
    if "--cuda" in sys.argv:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "CUDA"
        prefs.refresh_devices()
        for device in prefs.devices:
            device.use = device.type == "CUDA"
        if not any(device.use for device in prefs.devices):
            raise RuntimeError("CUDA unavailable for baking")
        bpy.context.scene.cycles.device = "GPU"
        print("Baking surfaces on CUDA", flush=True)
    else:
        bpy.context.scene.cycles.device = "CPU"
    materials = bake(bpy.context.scene, folder, notes)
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
if native and placements:
    from glb_instances import attach_instances
    attach_instances(tmp, placements)
    count = sum(len(rows) for rows in placements.values())
    notes.append(f"{count:,} branch, leaf and fruit placements use simplified geometry. "
                 "Scattered ground cover and animated particles may be absent.")
tmp.replace(folder / "view.glb")
report = folder / "surface-notes.txt"
if notes:
    report.write_text("\n".join(notes), encoding="utf-8")
else:
    report.unlink(missing_ok=True)
# bpy 4.2 can fault during Python shutdown after the exporter has finished.
# This isolated worker has closed its file and published it atomically.
sys.stdout.flush()
sys.stderr.flush()
if os.name == "nt" and "--cuda" in sys.argv:
    # The Windows CRT still runs CUDA DLL teardown on os._exit, which can
    # fault in bpy 4.5 after a successful bake. End only this isolated worker.
    import _winapi
    _winapi.TerminateProcess(_winapi.GetCurrentProcess(), 0)
os._exit(0)
