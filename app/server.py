import json
import os
import subprocess
import psutil
import tempfile
import zipfile
import shots
import sys
import threading
import traceback
import re
import time
import statistics
from datetime import datetime
from importlib.util import find_spec
from pathlib import Path

from flask import Flask, abort, request, send_from_directory
from waitress import create_server

import nature_jobs as nature

app = Flask(__name__, static_folder="web", static_url_path="/web")
app.config.update(MAX_CONTENT_LENGTH=4096, TRUSTED_HOSTS=["localhost", "127.0.0.1"])
root = Path(__file__).resolve().parent
outputs = root / "outputs"
outputs.mkdir(exist_ok=True)
manifest = Path(find_spec("infinigen2").origin).with_name("manifest.json")
terrain_defaults = {"alpine_lake": (95, 34), "mountain_range": (105, 0),
                    "forest_valley": (85, 21), "karst_caves": (100, 0),
                    "island": (80, 65), "sand_dunes": (25, 0)}
catalog = {"Terrain": list(terrain_defaults)}
if sys.platform == "win32":
    catalog["Nature"] = list(nature.RECIPES)
for entry in json.loads(manifest.read_text(encoding="utf8")):
    category = entry["category"]
    name = entry["name"].split(".")[-1]
    if category in ("Scene", "Object", "Material") and name.endswith("_rand"):
        catalog.setdefault(category, []).append(name)

lock = threading.Lock()
waiting = []
cancelled = threading.Event()


class Cancelled(Exception):
    pass


def execute(command, *, timeout=None, check=False, **kwargs):
    if cancelled.is_set():
        raise Cancelled
    with psutil.Popen(command, **kwargs) as child:
        start = time.monotonic()
        while child.poll() is None:
            if cancelled.wait(.2) or (timeout and time.monotonic()-start >= timeout):
                try:
                    processes = child.children(recursive=True)
                except psutil.NoSuchProcess:
                    processes = []
                for process in [*reversed(processes), child]:
                    try:
                        process.kill()
                    except psutil.NoSuchProcess:
                        pass
                child.wait()
                psutil.wait_procs(processes, timeout=5)
                if cancelled.is_set():
                    raise Cancelled
                raise subprocess.TimeoutExpired(command, timeout)
        result = subprocess.CompletedProcess(command, child.returncode)
        if check:
            result.check_returncode()
        return result

active = None
progress = {}
qualities = {"draft": (512,8), "standard": (1024,32), "fine": (2048,96)}


@app.get("/vendor/<path:name>")
def vendor(name):
    if name == "lucide.js":
        return send_from_directory(root/"node_modules/lucide/dist/umd", "lucide.min.js")
    if name.startswith(("build/", "examples/jsm/")) and name.endswith(".js"):
        return send_from_directory(root/"node_modules/three", name)
    abort(404)


def plan(settings):
    if "shot" in settings:
        shot = settings["shot"]
        seconds = {"proof":2,"hd":15,"ultra":90}[shot["quality"]]
        for path in sorted(outputs.glob("*/render-time.json"), reverse=True)[:60]:
            try:
                previous = json.loads(path.read_text())
                if all(previous[k]==settings[k] for k in ("source","backend")) and previous["quality"]==shot["quality"] and previous.get("annotations",False)==shot["annotations"]:
                    return {"Blender render":5+previous["per_frame"]*shot["images"]}
            except (ValueError, KeyError, OSError):
                continue
        return {"Blender render": 5+seconds*shot["images"]*(5 if settings["backend"]=="CPU" else 1)}
    name = settings["generator"]
    terrain = name in terrain_defaults
    stages = {}
    if terrain and settings["birds"] and not (Path(sys.prefix)/"bird.npz").exists():
        stages["Building bird asset"] = 30
    if terrain and settings["herd"] and not (Path(sys.prefix)/"herbivore.npz").exists():
        stages["Building herd asset"] = 55
    native = name in nature.RECIPES
    if native:
        stages = nature.stages(settings)
        fine = stages.pop(nature.FINE)
        stages["Preparing landscape preview"] = 6
        stages[nature.FINE] = fine
    elif terrain:
        stages["Generating scene"] = 5 + 8*settings["caves"] + settings["trees"]/25
    else:
        stages["Generating scene"] = 150 if name.startswith("house") else 40 if "room" in name else 9
    stages["Preparing 3D view"] = 60 if native else 4 if terrain else {"draft":12, "standard":22, "fine":45}[settings["quality"]]
    if settings["render"]:
        base = 10 if native else 6 if terrain else 16
        stages["Rendering"] = base * {"draft":1,"standard":3,"fine":18}[settings["quality"]] * (4 if settings["backend"]=="CPU" else 1)
    matches = []
    for p in sorted(outputs.glob("*/timing.json"), reverse=True)[:80]:
        try:
            prev = json.loads((p.parent/"settings.json").read_text())
            same_shape = (prev.get("aspect","1:1")=="1:1") == (settings.get("aspect","1:1")=="1:1")
            keys = ("generator","quality","backend","caves","render","detail","leaves")
            if same_shape and all(prev.get(k)==settings.get(k) for k in keys):
                matches.append(json.loads(p.read_text()))
        except (OSError, ValueError):
            continue
        if len(matches) >= 5:
            break
    for stage in stages:
        values = [m[stage] for m in matches if stage in m]
        if values:
            stages[stage] = statistics.median(values)
    return stages


def current_progress(tail):
    now = time.monotonic()
    stage, stages = progress["stage"], progress["stages"]
    spent = now-progress["since"]
    index = list(stages).index(stage)
    left = sum(list(stages.values())[index+1:])
    estimate = stages[stage]
    label = stage
    if stage in (nature.COARSE, nature.FINE):
        label = nature.label(stage, tail)
    if stage == "Generating scene":
        tokens = ("Thermal erosion","Carving caves","Placing woodland","Placing flight group",
                  "Placing herd","Building landscape mesh","Sampling Infinigen Nature fields")
        label = max((t for t in tokens if t in tail), key=tail.rfind, default=stage)
    if stage == "Rendering":
        samples = re.findall(r"Sample (\d+)/(\d+)", tail)
        if samples:
            a,b = map(int,samples[-1])
            label = f"Rendering · {a} / {b} samples"
        times = re.findall(r"Remaining:([\d:.]+)", tail)
        if "Retrying on CPU" in tail:
            label = "Rendering on CPU"
        if times and samples and samples[-1][0] != samples[-1][1]:
            estimate = spent + sum(float(v)*60**i for i,v in enumerate(reversed(times[-1].split(":")))) + 2
    if stage == "Blender render":
        frames = progress["frames"]
        marker = outputs/active/"frames.txt"
        done_frames = int(marker.read_text() or 0) if marker.exists() else 0
        label = "Encoding video" if done_frames==frames and frames>1 else f"Blender · frame {min(done_frames+1,frames)} of {frames}"
        if done_frames:
            estimate = spent*frames/done_frames
        elif frames==1:
            samples = re.findall(r"Sample (\d+)/(\d+)",tail)
            if samples:
                a,b = map(int,samples[-1])
                label = f"Blender · {a} / {b} samples"
                tiles = re.findall(r"Rendered (\d+)/(\d+) Tiles", tail)
                if tiles:
                    count,total = map(int,tiles[-1])
                    label = f"Blender · tile {min(count+1,total)} of {total} · {a} / {b} samples"
                    a,b = min(count*b+a,total*b), total*b
                if a:
                    estimate = spent*b/a
    fraction = min(.96, spent/max(estimate,.1))
    done = sum(list(stages.values())[:index]) + stages[stage]*fraction
    progress["percent"] = max(progress["percent"],min(99,int(100*done/sum(stages.values()))))
    return dict(stage=label,elapsed=int(now-progress["start"]),
                remaining=round(left+estimate-spent) if spent<estimate else None,
                percent=progress["percent"])
gpu_env = Path(sys.prefix) / "gpu"
python_gpu = gpu_env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
report = gpu_env / "device.json"
gpu = json.loads(report.read_text()) if report.exists() and python_gpu.exists() else {}


@app.get("/device")
def device():
    return {"nature_ready": nature.ready(), "gpu": gpu.get("name"), "backend": "CUDA" if gpu.get("available") else "CPU"}


def preview(folder, log, backend, quality, aspect):
    exe = python_gpu if backend == "CUDA" else sys.executable
    try:
        result = execute([exe, "-u", "preview.py", folder, backend, *map(str,qualities[quality]), aspect], cwd=root,
                                stdout=log, stderr=subprocess.STDOUT,
                                timeout={"draft":180,"standard":600,"fine":2400}[quality] if backend == "CUDA" else None)
        image = folder / "Camera" / "0000.png"
        if result.returncode == 0 and image.exists() and image.stat().st_size:
            return backend
    except (OSError, subprocess.TimeoutExpired) as exc:
        log.write(f"{exc}\n".encode())
    if backend == "CUDA":
        log.write(b"CUDA render failed or timed out. Retrying on CPU.\n")
        log.flush()
        return preview(folder, log, "CPU", quality, aspect)
    raise RuntimeError("CPU preview failed")


def render_shot(folder, settings, log):
    source = outputs/settings["source"]
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        frames = Path(temp)
        def call(command):
            execute(command, cwd=root, stdout=log, stderr=subprocess.STDOUT, check=True)
        backend = settings["backend"]
        exe = python_gpu if backend=="CUDA" else sys.executable
        call([exe, "-u", "preview.py", source, backend, "512", "8", "16:9", frames])
        shot = settings["shot"]
        prefix = "left" if shot["stereo"] else "mono"
        if shot["sequence"]:
            with zipfile.ZipFile(frames/"sequence.zip","w") as archive:
                for path in [frames/"cameras.json", *sorted(frames.glob("*.png")), *sorted(frames.glob("*.npz"))]:
                    if cancelled.is_set():
                        raise Cancelled
                    archive.write(path,path.name)
        if shot["frames"]==1:
            (frames/f"{prefix}-{shot['first']:04}.png").replace(folder/"render.png")
        else:
            call(["ffmpeg","-loglevel","error","-framerate","24","-start_number",str(shot["first"]),
                  "-i",str(frames/f"{prefix}-%04d.png"),
                  "-c:v","libx264","-crf","16","-pix_fmt","yuv420p","-movflags","+faststart",frames/"movie.mp4"])
            (frames/"movie.mp4").replace(folder/"movie.mp4")
        (frames/"cameras.json").replace(folder/"cameras.json")
        if shot["sequence"]:
            (frames/"sequence.zip").replace(folder/"sequence.zip")


def export_model(command, settings, log):
    """Use the isolated GPU Blender for asset baking, preserving CPU recovery."""
    generator = settings.get("generator")
    use_gpu = (generator and generator not in nature.RECIPES and generator not in terrain_defaults
               and settings.get("backend") == "CUDA" and gpu.get("available"))
    attempts = []
    if use_gpu:
        attempts.append((python_gpu, ["--cuda"], 600))
    attempts.extend([(sys.executable, [], None), (sys.executable, ["--plain"], None)])
    for exe, flags, timeout in attempts:
        try:
            execute([exe, "-u", *command, *flags], cwd=root, stdout=log, stderr=subprocess.STDOUT,
                    env=dict(os.environ, PYTHONUTF8="1"), check=True, timeout=timeout)
            return
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError):
            if flags == ["--plain"]:
                raise
            log.write(b"CUDA export failed. Retrying on CPU.\n" if flags
                      else b"Color export failed. Retrying geometry only.\n")
            log.flush()


def run(folder, args, settings, view_only=False):
    global active
    state = "Failed"
    timing = {}
    try:
        with (folder / ("view.log" if view_only else "run.log")).open("wb") as log:
            commands = {"Preparing 3D view": ["export_view.py", folder]}
            if "shot" in settings:
                render_shot(folder, settings, log)
                duration = time.monotonic()-progress["start"]
                (folder/"render-time.json").write_text(json.dumps(dict(
                    source=settings["source"],backend=settings["backend"],quality=settings["shot"]["quality"],
                    annotations=settings["shot"]["annotations"], per_frame=duration/settings["shot"]["images"])))
                state = "Complete"
                return
            if settings.get("generator") in nature.RECIPES:
                commands.update(args)
                commands["Preparing landscape preview"] = ["export_view.py", folder/"coarse"]
            elif not view_only:
                engine = ["terrain.py"] if settings["generator"] in terrain_defaults else ["-m", "infinigen2.generate"]
                commands.update({
                    "Building bird asset": ["wildlife_asset.py", "bird"],
                    "Building herd asset": ["wildlife_asset.py", "herbivore"],
                    "Generating scene": [*engine, *args],
                })
            for stage in progress["stages"]:
                with lock:
                    progress.update(stage=stage,since=time.monotonic())
                if stage == "Rendering":
                    backend = settings["backend"]
                    try:
                        used = preview(folder, log, backend, settings["quality"], settings["aspect"])
                        (folder / "renderer.txt").write_text(used if used == backend else "CPU fallback")
                    except Cancelled:
                        raise
                    except Exception:
                        if not (folder/"view.glb").is_file():
                            raise
                        log.write(b"Optional preview failed. 3D is available.\n")
                        log.write(traceback.format_exc().encode())
                else:
                    command = commands[stage]
                    log.write(f"\n--- {stage} ---\n".encode())
                    log.flush()
                    if stage in ("Preparing 3D view", "Preparing landscape preview"):
                        try:
                            export_model(command, settings, log)
                        except subprocess.CalledProcessError:
                            if stage != "Preparing landscape preview":
                                raise
                            log.write(b"Landscape preview unavailable. Continuing.\n")
                    else:
                        execute([sys.executable, "-u", *command], cwd=root, stdout=log,
                                stderr=subprocess.STDOUT, env=dict(os.environ, PYTHONUTF8="1"), check=True)
                timing[stage] = time.monotonic()-progress["since"]
        if not view_only:
            (folder/"timing.json").write_text(json.dumps(timing))
        state = "Complete"
    except Cancelled:
        state = "Cancelled"
    except Exception:
        with (folder / ("view.log" if view_only else "run.log")).open("a") as log:
            traceback.print_exc(file=log)
        state = "Failed"
    finally:
        with lock:
            active = None
            if cancelled.is_set():
                state = "Cancelled"
            (folder / ("view-status.txt" if view_only else "status.txt")).write_text(state)
            if waiting:
                launch(*waiting.pop(0))


def launch(folder, args, settings, view_only=False):
    global active
    stages = {"Preparing 3D view":12} if view_only else plan(settings)
    cancelled.clear()
    active = folder.name
    progress["frames"] = settings.get("shot",{}).get("images",1)
    progress.update(start=time.monotonic(),since=time.monotonic(),stages=stages,
                    stage=next(iter(stages)),view_only=view_only,percent=0)
    threading.Thread(target=run,args=(folder,args,settings,view_only),daemon=True).start()


@app.route("/jobs/<job>/cameras", methods=["GET","POST","DELETE"])
def saved_cameras(job):
    source = outputs/job
    if not re.fullmatch(r"[a-zA-Z0-9_-]+",job) or not (source/"scene.blend").is_file():
        abort(404)
    path = source/"views.json"
    with lock:
        views = json.loads(path.read_text()) if path.exists() else {}
        if request.method=="GET":
            return views
        data = request.get_json()
        name = data.get("name") if isinstance(data,dict) else None
        if not isinstance(name,str) or not 1<=len(name.strip())<=48:
            abort(400)
        name = name.strip()
        if request.method=="DELETE":
            views.pop(name,None)
        else:
            try:
                views[name] = shots.settings(data)
            except ValueError:
                abort(400)
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(views))
        temp.replace(path)
        return views


@app.post("/jobs/<job>/render/estimate")
@app.post("/jobs/<job>/render")
def submit_render(job):
    source = outputs/job
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", job) or not (source/"scene.blend").is_file():
        abort(404)
    try:
        shot = shots.settings(request.get_json())
    except ValueError:
        abort(400)
    settings = dict(source=job, shot=shot, backend=device()["backend"])
    if request.path.endswith("/estimate"):
        return {"seconds":round(sum(plan(settings).values()))}
    with lock:
        if active==job:
            abort(409)
        name = "still" if shot["frames"]==1 else "animation"
        folder = outputs/(datetime.now().strftime("%Y%m%d-%H%M%S-%f")+f"-{name}-"+job.split("-")[-1])
        folder.mkdir()
        (folder/"settings.json").write_text(json.dumps(settings))
        (folder/"args.json").write_text("[]")
        if active:
            settings["budget"] = round(sum(plan(settings).values()))
            waiting.append((folder, [], settings))
        else:
            launch(folder, [], settings)
        return {"id":folder.name, "position":len(waiting)},202


@app.post("/jobs/<job>/view")
def old_view(job):
    folder = outputs / job
    if not re.fullmatch(r"[a-zA-Z0-9_-]+",job) or not (folder/"scene.blend").is_file():
        abort(404)
    with lock:
        if active:
            abort(409)
        if not (folder/"view.glb").exists():
            launch(folder, ["view"], {}, True)
    return {"id":job},202


@app.get("/")
def index():
    return send_from_directory(root, "index.html")


@app.get("/catalog")
def generators():
    return catalog


def validate_scene(data):
    if not isinstance(data, dict):
        abort(400)
    name = data.get("generator")
    if not isinstance(name,str):
        abort(400)
    category = next((c for c in catalog if name in catalog[c]), None)
    seed = data.get("seed", 0)
    render = data.get("render", False)
    backend = data.get("backend", device()["backend"])
    quality = data.get("quality","draft")
    if not isinstance(quality,str) or quality not in qualities:
        abort(400)
    aspect = data.get("aspect","16:9")
    if aspect not in ("16:9","9:16","1:1"):
        abort(400)
    settings = dict(generator=name,seed=seed,render=render,backend=backend,quality=quality,aspect=aspect)
    if backend not in ("CPU", device()["backend"]):
        abort(400)
    if not category or type(seed) is not int or not 0 <= seed < 2**31 or type(render) is not bool:
        abort(400)
    if category == "Nature":
        detail = data.get("detail", "light")
        leaves = data.get("leaves", False)
        if detail not in nature.DETAILS or type(leaves) is not bool or (leaves and detail != "full"):
            abort(400)
        settings.update(detail=detail, leaves=leaves)
    if category == "Terrain":
        height, sea = terrain_defaults[name]
        relief = data.get("relief", height)
        water = data.get("water", sea)
        settings.update(relief=relief,water=water,caves=data.get("caves",name=="karst_caves"))
        if type(settings["caves"]) is not bool:
            abort(400)
        for key, limit, default in (("birds",24,0),("herd",18,0),("trees",100,70 if name=="forest_valley" else 0),("erosion",60,0)):
            v = data.get(key,default)
            if type(v) is not int or not 0 <= v <= limit:
                abort(400)
            settings[key]=v
        if type(relief) is not int or not 5 <= relief <= 200 or type(water) is not int or not 0 <= water <= 95:
            abort(400)
    return settings


def prepare_scene(settings):
    name,seed = settings["generator"],settings["seed"]
    category = next(c for c in catalog if name in catalog[c])
    folder = outputs/(datetime.now().strftime("%Y%m%d-%H%M%S-%f")+f"-{name}-{seed}")
    folder.mkdir()
    if category == "Nature":
        args = nature.recipe(folder,settings,qualities[settings["quality"]][0])
    elif category == "Terrain":
        args = [name,str(seed),str(folder),str(settings["relief"]),str(settings["water"])]
    else:
        args = [name] + {"Object":["object_demo"],"Material":["material_sphere"],"Scene":[]}[category]
        args += ["--seed",str(seed),"--output",str(folder),"--save_blend"]
    (folder/"settings.json").write_text(json.dumps(settings,indent=2))
    (folder/"args.json").write_text(json.dumps(args))
    return folder,args,settings


def enqueue_scene(folder,args,settings):
    if active:
        waiting.append((folder,args,dict(settings,budget=round(sum(plan(settings).values())))))
    else:
        launch(folder,args,settings)


@app.post("/estimate")
@app.post("/jobs")
def submit():
    settings = validate_scene(request.get_json())
    if request.path == "/estimate":
        return {"seconds":round(sum(plan(settings).values()))}
    with lock:
        item = prepare_scene(settings)
        enqueue_scene(*item)
        return {"id":item[0].name,"position":len(waiting)},202


BATCH_LIMIT = 16


def batch_path(key):
    if not re.fullmatch(r"[0-9]{8}-[0-9]{6}-[0-9]{6}",key):
        abort(404)
    return outputs/"batches"/(key+".json")


def batch_status(path):
    if not path.is_file():
        abort(404)
    batch = json.loads(path.read_text())
    queued = {folder.name for folder,_,_ in waiting}
    for item in batch["items"]:
        job = item["attempts"][-1]
        if not re.fullmatch(r"[a-zA-Z0-9_-]+",job):
            abort(400)
        marker = outputs/job/"status.txt"
        item["state"] = ("Running" if job==active else "Queued" if job in queued else
                         marker.read_text() if marker.exists() else "Interrupted")
        if item["state"]=="Complete" and not all((marker.parent/f).is_file() for f in ("scene.blend","view.glb")):
            item["state"]="Missing"
    return batch


def queue_batch(path,batch):
    entries = [item for item in batch["items"] if item.get("state") not in ("Complete","Running","Queued")]
    if len(waiting)+len(entries)>64:
        abort(429)
    settings = [validate_scene(entry["recipe"]) for entry in entries]
    prepared = []
    for item,recipe in zip(entries,settings):
        job = prepare_scene(recipe)
        item["attempts"].append(job[0].name)
        prepared.append(job)
    for item in batch["items"]:
        item.pop("state",None)
    path.parent.mkdir(exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(batch,indent=2))
    temp.replace(path)
    for job in prepared:
        enqueue_scene(*job)
    return batch_status(path),202


@app.post("/batches")
def submit_batch():
    data = request.get_json()
    if not isinstance(data,dict) or not isinstance(data.get("recipe"),dict):
        abort(400)
    count,step = data.get("count"),data.get("step",1)
    base = data["recipe"]
    first = base.get("seed",0)
    overrides = data.get("overrides",{})
    if (type(first)!=int or type(count)!=int or not 1<=count<=BATCH_LIMIT or
        type(step)!=int or not 1<=step<2**31 or not isinstance(overrides,dict)):
        abort(400)
    seeds = [first+i*step for i in range(count)]
    if not overrides.keys() <= {str(seed) for seed in seeds}:
        abort(400)
    defaults = validate_scene(base)
    items = []
    for seed in seeds:
        override = overrides.get(str(seed),{})
        if not isinstance(override,dict) or not override.keys() <= defaults.keys()-{"seed","generator"}:
            abort(400)
        recipe = validate_scene({**base,**override,"seed":seed})
        items.append(dict(recipe=recipe,attempts=[]))
    with lock:
        key = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        return queue_batch(batch_path(key),dict(id=key,version=1,items=items))


@app.get("/batches")
def list_batches():
    return {"ids":sorted([p.stem for p in (outputs/"batches").glob("*.json")],reverse=True)}


@app.get("/batches/<key>")
@app.post("/batches/<key>/resume")
@app.post("/batches/<key>/cancel")
def manage_batch(key):
    with lock:
        path = batch_path(key)
        batch = batch_status(path)
        if request.method=="GET":
            return batch
        if request.path.endswith("/resume"):
            return queue_batch(path,batch)
        ids = {item["attempts"][-1] for item in batch["items"]}
        if active in ids:
            cancelled.set()
        for item in waiting.copy():
            if item[0].name in ids:
                (item[0]/"status.txt").write_text("Cancelled")
                waiting.remove(item)
        return batch_status(path)


@app.post("/jobs/<job>/cancel")
def cancel(job):
    with lock:
        if job == active:
            cancelled.set()
            return {"state":"Stopping"}, 202
        for item in waiting:
            if item[0].name == job:
                (item[0]/"status.txt").write_text("Cancelled")
                waiting.remove(item)
                return {"state":"Cancelled"}
        abort(409)


@app.post("/queue/clear")
def clear_queue():
    with lock:
        count = len(waiting)
        for folder, _, _ in waiting:
            (folder/"status.txt").write_text("Cancelled")
        waiting.clear()
        return {"cleared":count}


@app.get("/jobs")
def history():
    with lock:
        estimates = {p.name:s["budget"] for p,_,s in waiting}
        details = None
        if active:
            path = outputs/active/("view.log" if progress["view_only"] else "run.log")
            tail = ""
            if path.exists():
                with path.open("rb") as stream:
                    stream.seek(max(0,path.stat().st_size-3500))
                    tail = stream.read().decode(errors="replace")
            details = current_progress(tail)
            estimates[active] = details["remaining"]
        return {"active":active, "queued":[p.name for p,_,_ in waiting],
                "estimates":estimates, "progress":details,
                "jobs":sorted([p.parent.name for p in outputs.glob("*/args.json")],reverse=True)}


@app.get("/jobs/<job>")
def status(job):
    folder = outputs / job
    if job in (".", "..") or "\\" in job or ":" in job or not (folder / "args.json").is_file():
        abort(404)
    with lock:
        marker = folder / "status.txt"
        state = "Running" if active == job else "Queued" if any(p.name==job for p,_,_ in waiting) else marker.read_text() if marker.exists() else "Interrupted"
    log = folder / ("view.log" if (folder/"view.log").exists() else "run.log")
    tail = ""
    if log.exists():
        with log.open("rb") as f:
            f.seek(max(0, log.stat().st_size - 3500))
            tail = f.read().decode(errors="replace")
    renderer = folder / "renderer.txt"
    with lock:
        details = current_progress(tail) if active==job else None
    config = folder/"settings.json"
    settings = json.loads(config.read_text()) if config.exists() else None
    # Native stages leave intermediate assets and links under coarse/. Keep
    # them out of the transfer list and avoid traversing them on every poll.
    if settings and "shot" in settings:
        files = [folder/name for name in ("render.png","movie.mp4","run.log","sequence.zip","cameras.json")]
    elif settings and settings.get("generator") in nature.RECIPES:
        files = [folder/name for name in ("Camera/0000.png", "scene.blend", "view.glb",
                 "settings.json", "run.log", "view.log", "surface-notes.txt", "polycounts.txt", "timing.json", "args.json")]
    else:
        files = folder.rglob("*")
    return {"state": state, "progress":details, "landscape":(folder/"coarse/view.glb").is_file(), "settings":settings,
            "renderer": renderer.read_text() if renderer.exists() else None,
            "log": tail, "files": [p.relative_to(folder).as_posix()
            for p in files if p.is_file()]}


@app.get("/files/<path:name>")
def download(name):
    return send_from_directory(outputs, name)


if __name__ == "__main__":
    server = create_server(app, host="127.0.0.1", port=0)
    print(f"http://127.0.0.1:{server.effective_port}", flush=True)
    server.run()
