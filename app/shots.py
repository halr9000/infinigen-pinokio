"""Studio camera jobs. Camera coordinates arrive in glTF Y-up space."""
import math

PRESETS = {"proof": (640, 8), "hd": (1920, 96), "ultra": (3840, 256)}


def settings(data):
    if not isinstance(data, dict):
        raise ValueError
    mode = data.get("motion")
    quality = data.get("quality")
    duration = data.get("seconds", 4)
    if mode not in ("still", "orbit", "push") or quality not in tuple(PRESETS):
        raise ValueError
    if type(duration) != int or duration not in (2, 4, 8):
        raise ValueError

    def number(v, low, high):
        if type(v) not in (float, int) or not low <= v <= high:
            raise ValueError
        return float(v)

    def vector(key):
        v = data.get(key)
        if not isinstance(v, list) or len(v) != 3:
            raise ValueError
        return [number(n, -1e7, 1e7) for n in v]

    position, target = vector("position"), vector("target")
    if math.dist(position, target) < 1e-6:
        raise ValueError
    ratio = number(data.get("ratio"), .1, 10)
    height = number(data.get("orthoHeight", 0), 0, 1e7)
    size, samples = PRESETS[quality]
    width = size if ratio >= 1 else 2*round(size*ratio/2)
    pixels = size if ratio <= 1 else 2*round(size/ratio/2)
    up = vector("up")
    axis = [a-b for a,b in zip(position,target)]
    if not .99 < math.hypot(*up) < 1.01 or abs(sum(a*b for a,b in zip(axis,up))) > .001*math.hypot(*axis):
        raise ValueError
    return dict(position=position, target=target, up=up, orthoHeight=height, ratio=ratio, seconds=duration,
                fov=number(data.get("fov"), 1, 150), width=width, height=pixels,
                samples=samples, frames=1 if mode=="still" else duration*24,
                motion=mode, quality=quality)


def render(scene, shot, output):
    import bpy
    from mathutils import Vector, Quaternion, Matrix

    def blender(v):
        return Vector((v[0], -v[2], v[1]))

    eye, target = blender(shot["position"]), blender(shot["target"])
    back = (eye-target).normalized()
    right = blender(shot["up"]).cross(back).normalized()
    rotation = Matrix((right, back.cross(right), back)).transposed().to_quaternion()
    lens = bpy.data.cameras.new("Studio view")
    camera = bpy.data.objects.new("Studio view", lens)
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.rotation_mode = "QUATERNION"
    lens.sensor_fit = "VERTICAL"
    lens.lens = lens.sensor_height / (2*math.tan(math.radians(shot["fov"])/2))
    lens.clip_start = max(.0001, (eye-target).length*.00001)
    lens.clip_end = max(10000, (eye-target).length*100)
    if shot["orthoHeight"]:
        lens.type = "ORTHO"
    scene.render.resolution_x = shot["width"]
    scene.render.resolution_y = shot["height"]
    scene.render.use_border = False
    scene.render.use_compositing = False
    scene.render.use_sequencer = False
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.cycles.samples = shot["samples"]
    scene.cycles.adaptive_min_samples = min(4, shot["samples"])
    scene.cycles.adaptive_threshold = .003 if shot["quality"]=="ultra" else .01
    if not any(o.type=="LIGHT" and not o.hide_render for o in scene.objects):
        light = bpy.data.lights.new("Studio key", "SUN")
        light.energy = 3
        key = bpy.data.objects.new("Studio key", light)
        scene.collection.objects.link(key)
        key.rotation_euler = rotation.to_euler()
    frames = shot["frames"]
    scene.render.use_persistent_data = frames > 1
    for i in range(frames):
        t = i/max(1, frames-1)
        turn = Quaternion((0,0,1), math.radians(45)*t if shot["motion"]=="orbit" else 0)
        scale = 1-.3*t if shot["motion"]=="push" else 1
        camera.location = target + (turn @ (eye-target))*scale
        camera.rotation_quaternion = turn @ rotation
        if shot["orthoHeight"]:
            lens.ortho_scale = shot["orthoHeight"]*scale
        print(f"Studio frame {i+1}/{frames}", flush=True)
        scene.render.filepath = str(output / f"{i:04}.png")
        bpy.ops.render.render(write_still=True)
        (output.parent/"frames.txt").write_text(str(i+1))
