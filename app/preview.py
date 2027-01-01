"""Render a saved scene without importing Infinigen or PyTorch into Cycles."""
import sys
from pathlib import Path

import bpy

folder = Path(sys.argv[1])
backend = sys.argv[2]
bpy.ops.wm.open_mainfile(filepath=str(folder / "scene.blend"), use_scripts=False)
scene = bpy.context.scene
scene.camera = scene.camera or next((o for o in scene.objects if o.type == "CAMERA"), None)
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
shot = len(sys.argv) > 6
if not shot and scene.camera is None:
    from mathutils import Vector
    corners = [inst.matrix_world @ Vector(v)
               for inst in bpy.context.evaluated_depsgraph_get().object_instances
               if inst.object.type == "MESH" and not inst.object.hide_render
               for v in inst.object.bound_box]
    if not corners:
        raise ValueError("No visible mesh to frame")
    center = Vector([(min(axis)+max(axis))/2 for axis in zip(*corners)])
    radius = max(0.01, max((p-center).length for p in corners))
    camera = bpy.data.cameras.new("Preview")
    obj = bpy.data.objects.new("Preview", camera)
    scene.collection.objects.link(obj)
    scene.camera = obj
    direction = Vector((0.35,-1,0.32)).normalized()
    frame = camera.view_frame(scene=scene)
    distance = 1.1*radius/min(min(abs(v.x),abs(v.y))/v.length for v in frame)
    obj.location = center + direction*distance
    obj.rotation_euler = (-direction).to_track_quat("-Z","Y").to_euler()
    camera.clip_end = distance + 2*radius
    camera.clip_start = radius/1000
    if not any(o.type == "LIGHT" for o in scene.objects):
        bpy.ops.object.light_add(type="SUN", rotation=obj.rotation_euler)
        bpy.context.object.data.energy = 3
scene.render.image_settings.file_format = "PNG"
if shot:
    import json
    from shots import render
    output = Path(sys.argv[6])
    render(scene, json.loads((output.parent/"settings.json").read_text())["shot"], output)
else:
    scene.render.filepath = str(folder / "Camera" / "0000.png")
    bpy.ops.render.render(write_still=True)
