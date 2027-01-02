# Infinigen Studio for Pinokio · Alpha

**Testers welcome.** This unofficial Windows alpha lets you generate a room, inspect it in 3D and keep the editable Blender scene. Choose Princeton Nature for the original Desert and Forest pipelines or Studio terrain for six quick landscapes.

In Pinokio, download `https://github.com/halr9000/infinigen-pinokio.git`, then choose **Install** and **Start**. Allow several GB for dependencies. Try a Draft model, reopen it from History and check the GLB. [Report a problem](https://github.com/halr9000/infinigen-pinokio/issues/new) with your OS, GPU, generator, seed, quality, expected result and a redacted log excerpt. Remove usernames, paths and secrets first.

Stop Studio before maintenance. **Update** pulls the current branch and reruns setup. **Reset dependencies** removes the Python environments, viewer dependencies and wildlife cache. Choose **Install** again to rebuild. Back up valuable work in `app/outputs` before maintenance.

## Where this is going

The native Windows port now generates a complete Princeton desert. Next we plan to test more seeds and biomes, then tackle ecology controls, indoor layout solving, cameras, datasets and simulation exports. See the [scope audit](INFINIGEN-SCOPE.md), [inventory](INFINIGEN-INVENTORY.csv), [milestones](https://github.com/halr9000/infinigen-pinokio/milestones) and [engineering conventions](docs/agents/README.md).

[Native Nature engineering notes](docs/native-nature.md) cover builds and the upstream command-line recipe.

## What runs locally

Generate editable landscapes, rooms, objects and materials with [Princeton Infinigen](https://github.com/princeton-vl/infinigen). Pinokio installs Python 3.11, Infinigen 1.27.0 and Blender 4.2 through its Python module. You can use the studio without opening desktop Blender or WSL. The launcher runs natively on Windows. Linux and macOS builds remain untested.

## Start and explore

1. Choose **Install** for a new installation or **Update** for an existing one. Choose **Start**, then **Open Web UI**.
2. Click the preset name at the bottom. Choose a category and generator, adjust the seed or roll the dice for a new one. Hover over category, generator or population options to preview them in browsers with customizable pickers. The sliders apply to the next generation.
3. Choose **Create → 3D scene** to see the new scene name, seed and estimated time. For smaller assets, Draft, Standard and Fine request 512, 1024 and 2048 pixel color maps. For Princeton Nature the setting also controls refinement. Studio terrain uses a fixed grid.
4. Click **Generate 3D scene**. While Studio is busy, choose **Queue 3D scene** to add another. Creations lists active and waiting jobs first. Cancel individual jobs or clear all waiting jobs. A restart interrupts unfinished work.
5. Inspect the finished model in 3D. Hover over Home for six fixed views. Open Creations to restore a previous job's settings.
6. Downloads includes the GLB, Blender scene and any available preview. Logs, settings and terrain data stay in the job folder under app/outputs.

## Render the current view

Open a model, frame it and choose **Create → Image** or **Create → Video**. Check the scene name and estimated time. If you edited the preset, Create keeps that draft selected across all three tabs. Generate the draft first to frame it in 3D, or choose **Open** in the scene selector to render the model already in the viewer. After building a draft for Image or Video, frame the new scene and reopen **Create**. It remembers the output for that scene until you submit the render or reload Studio. Switching subjects leaves the draft intact. The first frame follows your perspective or orthographic view. Blender uses the saved scene with its own lighting and shaders. The viewer sky and controls stay out of the result.

- **Still image** saves a PNG. Ultra uses a 3840 px long edge and up to 256 Cycles samples. The window shape sets the aspect ratio.
- **Orbit** turns 45 degrees around the current focus point. **Push in** moves 30 percent closer, or zooms in for orthographic views. Both make a silent MP4 at 24 fps. Only the camera moves.
- Try **Quick proof** first. Use **3D** on a result to return to its saved camera. Choose **Preview** or **Video** to switch back. The scene stays at the angle you last used while switching between views. Check the framing again if you resized the window. A long Ultra clip can take hours. Use History to cancel or Downloads to save the result.

Studio opens the editable 3D view on startup. Select **Video** and press Play to watch a saved animation once.

The panel estimates render time and shows the wait separately. Queue a shot, then move the camera and submit another. The badge shows progress and estimated time left for the whole queue. Click it to open Creations, inspect progress or cancel a job. Jobs run in submission order while the server stays open.

Each render enters the existing queue as a separate creation. It reads the original Blender file without modifying it. Additional samples reduce noise. To increase terrain geometry, generate a finer scene first.

### Saved cameras and frame exports

In **Create → Image** or **Create → Video**, choose **Save**, name the camera and save it. Recall it from the camera menu for that scene. The pose, projection, move and export options return together. The current window sets the output aspect ratio. Deleting a camera leaves existing renders intact.

Expand **Frame range & camera data** to choose the first and last frame, inclusive and starting at 1. The duration defines the full path at 24 fps. For example, frames 12–13 of a two-second orbit sample the original 48-frame move. Set both fields to the same number for one PNG.

**Parallel stereo** requires perspective. It offsets each eye by half the spacing along the camera's horizontal axis, assuming one Blender unit per meter. The default spacing is 65 mm. The PNG or MP4 shows the left eye. The ZIP contains both eyes. A mono sequence ZIP is optional. Allow disk space for temporary PNGs and the archive.

Every new render includes camera JSON in Downloads. Each record maps an image to its original frame number, eye, camera-to-world transform and projection matrix. Matrices use row-major storage with column vectors. Blender world coordinates are Z-up. Multiply a world point by the inverse camera transform and then the projection, divide by clip W and flip Y for top-left pixel coordinates.

The API supports GET, POST and DELETE on `/jobs/<scene>/cameras`. POST takes a name and the same camera settings as `/jobs/<scene>/render`. DELETE takes a JSON name. The optional render fields are `first`, `last`, `sequence`, `stereo` and `baseline` in meters. Run `python verify_cameras.py` in the Studio app environment for an isolated Cycles calibration check.

### Ground truth data

Choose **Create → Video → Frame range & camera data → Depth, normals, IDs & flow**. This enables the ZIP automatically. For a quick check, select **Quick proof**, **Orbit** and frames 1–2. Open the finished job in Creations and download **Frames + cameras**. The API option is `annotations: true` on a camera render. It defaults to false.

Use each record in `cameras.json` to pair the PNG with its `passes` file. The NumPy arrays use the PNG dimensions, with the origin at the top left.

| Array | Interpretation |
| --- | --- |
| `depth` | Float32 Cycles Z in Blender scene units. Background is zero. |
| `valid` | Boolean depth mask. |
| `normal` | Float32 world-space XYZ surface normals. Background is zero. |
| `object_id` | Uint16 index into the JSON `objects` map. Zero means background or unlabeled geometry. IDs identify Blender objects. Instances can share an ID. |

For sequences, `flow` on a frame record points to a second NPZ. Its `flow` array gives the displacement to the next image of the same eye in pixels, positive right and down. Its `valid` mask excludes background, out-of-frame projections and object or depth mismatches. The last frame of each eye has no next frame. This estimates motion from the camera and static geometry. It does not track independently moving objects. The separate Infinigen OpenGL renderer is unavailable in this Windows build.

```python
import json
import zipfile
import numpy as np

with zipfile.ZipFile("sequence.zip") as archive:
    metadata = json.loads(archive.read("cameras.json"))
    frame = metadata["frames"][0]
    with archive.open(frame["passes"]) as stream, np.load(stream) as data:
        print(frame["file"], data["depth"].shape, data["valid"].sum())
```

### Seed batches

In Scene settings, set the starting seed and expand **Generate a seed range**. Choose 2–16 scenes and a positive step. Check the listed seeds before choosing **Queue batch**. For example, seed 101 with a step of 2 and three scenes generates 101, 103 and 105. Studio runs one worker at a time. Batch submissions that would exceed 64 waiting jobs are rejected.

Open **Creations → Seed batches** for progress, cancellation and the downloadable JSON manifest. **Cancel batch** stops only its running and queued jobs. **Resume unfinished** retries failed, cancelled or interrupted scenes and replaces missing results with new attempts. It skips completed scenes that still have their Blender and GLB files. A restart leaves unfinished jobs paused until you resume them.

Use the same generator settings as a single job in the API. Overrides are keyed by seed. The manifest records the resolved recipe and every attempt ID. It does not guarantee identical output across different versions of the generator.

```json
{
  "recipe": {"generator":"island","seed":101,"quality":"draft"},
  "count":3,
  "step":2,
  "overrides":{"103":{"water":42}}
}
```

Send the JSON to `POST /batches`. Use `GET /batches` to list IDs, `GET /batches/<id>` for a current manifest, and `POST /batches/<id>/cancel` or `POST /batches/<id>/resume` to manage the batch.

## Viewer

New UI jobs skip still rendering. The API supports optional PNGs with `render: true` and an aspect of `16:9`, `9:16` or `1:1`. The UI uses wide framing for desktop Nature generation and portrait framing on narrow portrait phones.

Left drag to orbit, right drag or Shift + drag to pan, scroll or pinch to zoom. Double-click a surface to focus. Click the compass to return to the scene camera or drag it to orbit. The binoculars cycle between wildlife groups when present. Press A to fit, O for orthographic and F for fullscreen. Press Escape or double-click the canvas to leave fullscreen.

The browser loads Three.js and Lucide locally. The GLB is a static view. Studio terrain keeps its biome colors. Princeton Nature previews bake colors onto the initial landscape. Reduced plants keep separate material groups for bark and foliage. Repeated tree parts share geometry using `EXT_mesh_gpu_instancing`. External viewers need support for this extension to display the canopy. Scattered ground cover and airborne particles may be absent. Dense scenes above 80,000 faces use vertex colors.

Smaller assets bake color, emission and roughness. Linked normals provide bump detail. Direct Principled BSDF opacity becomes a cutout at 50%. Studio uses its isolated CUDA worker for eligible asset exports on supported workstations, then retries on CPU if needed. If color baking fails on CPU, Studio tries plain geometry. Look in **Downloads → Surface limitations** for details when a material is approximated. Existing models keep their previous appearance until regenerated. The Blender file retains the original materials, lighting and procedural details.

See the [3D milestone plan](docs/3d-plan.md).

## Princeton Nature on Windows

Open the preset menu, choose **Princeton Nature**, then **Desert** or **Forest**. Try seed 0 with Draft quality and Light population first. Studio builds the native tools on the first Nature job after install or reset. This requires internet access and can add several minutes. The build uses the local Studio environment and leaves the installed Princeton package untouched.

- **Light** uses the original terrain with a smaller selection of trees or cacti. Density and camera placement vary with the seed.
- **Full recipe** runs the biome with Princeton’s simple.gin settings. Falling leaves are optional. Some generators are disabled by that upstream preset, including creatures.
- **Terrain only** runs the upstream no_assets.gin variant for landforms and materials.

Allow several GB of free disk space. Full runs can take tens of minutes. An initial landscape appears during refinement when the coarse scene exports successfully. The final model uses fine terrain when available and simplifies dense vegetation. Large models can consume hundreds of megabytes. Light Forest raises the viewer camera above nearby foliage. Terrain generation uses the workstation CPU. Studio splits large batches of independent terrain samples across up to six threads. To compare with serial execution, set `NATURE_SERIAL=1` in the server environment before starting Studio.

The API accepts `nature_desert` or `nature_forest` as the generator, `detail` of `light` (default), `full` or `terrain`, and an optional Boolean `leaves` for full population. Check `GET /catalog` for the Nature category and `GET /device` for `nature_ready`. The first Nature job builds missing components automatically.

## Studio terrain

Choose Alpine Lake, Forest Valley, Mountain Range, Island, Karst Caves or Sand Dunes. Relief sets the vertical range in metres. Water sets a percentage of that range. Zero removes water. Erosion moves surface material downhill across steep edges. Woodland uses slope, moisture and elevation to distribute firs. Herd size is a target and depends on dry, gently sloping habitat.

Install compiles Princeton's Ground, Mountains and Caves kernels using Zig. The launcher supplies the chamber template, marching-cubes mesh, thermal erosion, tree geometry, habitat rules and scene presets. Flying birds and grazing animals use simplified meshes from Princeton's FlyingBirdFactory and HerbivoreFactory. Each species shares a cached shape. This is a focused Nature integration. It does not implement Princeton's entire ecosystem pipeline, rigging or animation.

The 16-bit heightmap covers a 512 m square at 513 × 513 samples. Black is the lowest point and white the highest. It records the eroded surface before carving. Inspect caves and overhangs in the Blender scene or GLB.

## GPU previews

On NVIDIA Windows and Linux systems the installer calls torch.js for PyTorch 2.7 with CUDA 12.8 and Blender 4.5.18 in app/env/gpu. The CUDA check writes app/env/gpu/device.json. Rendering runs separately from generation. Failed CUDA renders retry on CPU. The CUDA timeouts are 3, 10 and 40 minutes for Draft, Standard and Fine. Check the completion label and run.log for the device used. Other hardware uses CPU rendering.

## Local HTTP API

Use the address printed by Start in place of the example port.

- GET /catalog lists available generator IDs. GET /device reports the default backend.
- POST /jobs takes generator, seed (0–2147483647), render (boolean, default false), quality (draft, standard or fine) and backend (CPU or available CUDA). It returns HTTP 202 with an id and position. Zero means the job started immediately.
- POST /estimate accepts the same settings and returns estimated seconds excluding queue time.
- POST /jobs/<id>/cancel stops a running or waiting job. POST /queue/clear cancels all waiting jobs. GET /jobs includes queued IDs in submission order.
- Terrain IDs include alpine_lake, forest_valley, island, karst_caves, mountain_range and sand_dunes. Optional integer inputs include relief (5–200), water (0–95), erosion (0–60), trees (0–100), birds (0–24) and herd (0–18). Set caves to true for volumetric carving.
- GET /jobs lists history. GET /jobs/<id> returns state, settings, renderer, log, files and progress. Elapsed and remaining times are seconds. Remaining can be null while recalculating.
- POST /jobs/<id>/view creates a missing GLB for an older saved scene. GET /files/<id>/<path> downloads a file from the result.

### JavaScript (browser console)

```js
const {id} = await (await fetch('/jobs', {
  method:'POST', headers:{'Content-Type':'application/json'},
  body:JSON.stringify({generator:'sofa_rand', seed:1, render:true})
})).json()
console.log(await (await fetch('/jobs/'+id)).json())
```

### Python

```python
import requests
base = "http://127.0.0.1:57096"
r = requests.post(base + "/jobs", json={"generator":"room_livingroom_rand","seed":0})
r.raise_for_status()
print(requests.get(base + "/jobs/" + r.json()["id"]).json())
```

### curl

```sh
curl http://127.0.0.1:57096/catalog
curl -H 'Content-Type: application/json' -d '{"generator":"bricks_rand","seed":2}' http://127.0.0.1:57096/jobs
curl http://127.0.0.1:57096/jobs
```
