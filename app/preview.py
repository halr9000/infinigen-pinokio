"""Render a saved scene without importing Infinigen or PyTorch into Cycles."""
import sys
from pathlib import Path

import bpy

folder = Path(sys.argv[1])
backend = sys.argv[2]
bpy.ops.wm.open_mainfile(filepath=str(folder / "scene.blend"), use_scripts=False)
scene = bpy.context.scene
scene.camera = scene.camera or next(o for o in scene.objects if o.type == "CAMERA")
native = "OpaqueTerrain_fine" in scene.objects
scene.frame_set(scene.frame_start if native else 0)
if native:
    from nature_camera import frame_forest
    frame_forest(folder, scene)
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
if backend != "CPU":
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = backend
    prefs.refresh_devices()
    selected = []
    for device in prefs.devices:
        device.use = device.type == backend
        if device.use:
            selected.append(device.name)
    if not selected:
        raise RuntimeError(f"No Cycles {backend} devices available")
    scene.cycles.device = "GPU"
    print("GPU devices:", selected)
print("Rendering with Blender", bpy.app.version_string, backend, flush=True)
size, samples = map(int, sys.argv[3:5]) if len(sys.argv) >= 5 else (512, 8)
scene.cycles.samples = samples
if native:
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.adaptive_min_samples = min(4, samples)
scene.cycles.use_denoising = True
aspect = sys.argv[5] if len(sys.argv)>5 else "16:9"
short = size*9//16
scene.render.resolution_x = short if aspect == "9:16" else size
scene.render.resolution_y = short if aspect == "16:9" else size
scene.render.pixel_aspect_x = scene.render.pixel_aspect_y = 1
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = str(folder / "Camera" / "0000.png")
bpy.ops.render.render(write_still=True)
