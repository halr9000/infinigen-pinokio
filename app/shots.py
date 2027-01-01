"""Studio camera jobs. Camera coordinates arrive in glTF Y-up space."""
import math
import json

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
    count = 1 if mode=="still" else duration*24
    first, last = data.get("first",1), data.get("last",count)
    if type(first)!=int or type(last)!=int or not 1 <= first <= last <= count:
        raise ValueError
    stereo = data.get("stereo",False)
    sequence = data.get("sequence",False)
    annotations = data.get("annotations",False)
    if type(annotations)!=bool:
        raise ValueError
    if type(stereo)!=bool or type(sequence)!=bool or (stereo and height):
        raise ValueError
    baseline = number(data.get("baseline",.065), .001, 1)
    size, samples = PRESETS[quality]
    width = size if ratio >= 1 else 2*round(size*ratio/2)
    pixels = size if ratio <= 1 else 2*round(size/ratio/2)
    up = vector("up")
    axis = [a-b for a,b in zip(position,target)]
    if not .99 < math.hypot(*up) < 1.01 or abs(sum(a*b for a,b in zip(axis,up))) > .001*math.hypot(*axis):
        raise ValueError
    return dict(position=position, target=target, up=up, orthoHeight=height, ratio=ratio, seconds=duration,
                fov=number(data.get("fov"), 1, 150), width=width, height=pixels,
                samples=samples, frames=last-first+1, first=first, last=last,
                stereo=stereo, baseline=baseline, sequence=sequence or stereo or annotations, annotations=annotations,
                images=(last-first+1)*(2 if stereo else 1),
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
    if shot.get("annotations"):
        from annotations import configure, collect
        labels = configure(scene, output)
    records = []
    eyes = [("left",-.5),("right",.5)] if shot["stereo"] else [("mono",0)]
    for i in range(shot["first"],shot["last"]+1):
        t = (i-1)/(shot["seconds"]*24-1)
        turn = Quaternion((0,0,1), math.radians(45)*t if shot["motion"]=="orbit" else 0)
        scale = 1-.3*t if shot["motion"]=="push" else 1
        center = target + (turn @ (eye-target))*scale
        camera.rotation_quaternion = turn @ rotation
        if shot["orthoHeight"]:
            lens.ortho_scale = shot["orthoHeight"]*scale
        for name,offset in eyes:
            camera.location = center + camera.rotation_quaternion @ Vector((offset*shot["baseline"],0,0))
            bpy.context.view_layer.update()
            projection = camera.calc_matrix_camera(bpy.context.evaluated_depsgraph_get(),
                                                   x=shot["width"], y=shot["height"])
            filename = f"{name}-{i:04}.png"
            records.append(dict(frame=i, eye=name, file=filename,
                                camera_to_world=[list(row) for row in camera.matrix_world],
                                projection=[list(row) for row in projection]))
            print(f"Studio frame {i} {name}", flush=True)
            scene.render.filepath = str(output / filename)
            bpy.ops.render.render(write_still=True)
            if shot.get("annotations"):
                previous = records[-1-len(eyes)] if len(records)>len(eyes) else None
                collect(output, records[-1], shot, labels, lens.clip_end, previous)
            (output.parent/"frames.txt").write_text(str(len(records)))
    metadata = dict(shot=shot, fps=24, frames=records,
                    coordinates="Blender Z-up, camera looks down -Z with +Y up. Row-major matrices, column vectors. Projection maps camera to OpenGL clip space.")
    if shot.get("annotations"):
        metadata["objects"] = labels
        metadata["passes"] = dict(depth="Cycles Z in scene units, zero for background",
                                  normal="World-space XYZ", object_id="Blender object index, zero if unlabeled",
                                  valid="Depth mask, arrays start at top left",
                                  flow="Static-scene pixel displacement to next same-eye image, right/down positive, depth-tested validity mask")
    (output/"cameras.json").write_text(json.dumps(metadata,indent=2))
