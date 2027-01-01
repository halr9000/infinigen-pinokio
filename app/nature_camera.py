"""Studio framing for light forest previews. Keep the saved camera unchanged."""
import json
from mathutils import Vector


def frame_forest(folder, scene):
    settings = folder / "settings.json"
    if not settings.is_file():
        return
    config = json.loads(settings.read_text())
    if config.get("generator") != "nature_forest" or config.get("detail") != "light":
        return
    camera = scene.camera
    pose = camera.matrix_world.copy()
    forward = pose.to_quaternion() @ Vector((0, 0, -1))
    # Look over nearby crowns, keeping the original direction of travel.
    target = pose.translation + forward * 21
    pose.translation += Vector((0, 0, 6)) - forward * 4
    camera.matrix_world = (target - pose.translation).to_track_quat("-Z", "Y").to_matrix().to_4x4()
    camera.matrix_world.translation = pose.translation
    camera.data.lens = 32
