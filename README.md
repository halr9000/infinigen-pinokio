# Infinigen Studio for Pinokio · Alpha

**Testers welcome.** This unofficial Windows alpha lets you generate a room, inspect it in 3D and keep the editable Blender scene. Choose Princeton Nature for the original Desert and Forest pipelines or Studio terrain for six quick landscapes.

In Pinokio, download `https://github.com/halr9000/infinigen-pinokio.git`, then choose **Install** and **Start**. Allow several GB for dependencies. Try a Draft render, reopen it from History and check the GLB. [Report a problem](https://github.com/halr9000/infinigen-pinokio/issues/new) with your OS, GPU, generator, seed, quality, expected result and a redacted log excerpt. Remove usernames, paths and secrets first.

Stop Studio before maintenance. **Update** pulls the current branch and reruns setup. **Reset dependencies** removes the Python environments, viewer dependencies and wildlife cache. Choose **Install** again to rebuild. Back up valuable work in `app/outputs` before maintenance.

## Where this is going

The native Windows port now generates a complete Princeton desert. Next we plan to test more seeds and biomes, then tackle ecology controls, indoor layout solving, cameras, datasets and simulation exports. See the [scope audit](INFINIGEN-SCOPE.md), [inventory](INFINIGEN-INVENTORY.csv), [milestones](https://github.com/halr9000/infinigen-pinokio/milestones) and [engineering conventions](docs/agents/README.md).

[Native Nature engineering notes](docs/native-nature.md) cover builds and the upstream command-line recipe.

## What runs locally

Generate editable landscapes, rooms, objects and materials with [Princeton Infinigen](https://github.com/princeton-vl/infinigen). Pinokio installs Python 3.11, Infinigen 1.27.0 and Blender 4.2 through its Python module. You can use the studio without opening desktop Blender or WSL. The launcher runs natively on Windows. Linux and macOS builds remain untested.

## Start and explore

1. Choose **Install** for a new installation or **Update** for an existing one. Choose **Start**, then **Open Web UI**.
2. Click the preset name at the bottom. Choose a category and generator, adjust the seed or roll the dice for a new one. The sliders apply to the next generation.
3. Open the aperture menu to select a render quality and device. Draft uses 512 px and 8 samples, Standard uses 1024 px and 32 samples, and Fine uses 2048 px and 96 samples. Turn off Cycles to go straight to 3D.
4. Click **Generate**. The time estimate uses stage budgets, up to five comparable local runs and Cycles progress. The first wildlife run builds reusable meshes. Each job runs separately and the studio accepts one job at a time.
5. The finished render replaces the progress display. Select **3D** to inspect the model. Use History to reopen a creation and restore its settings. Older jobs may need a one-time GLB export and may lack saved controls.
6. Use Downloads to save the Blender scene, GLB, render, terrain data or logs. Jobs stay under app/outputs. Reset removes app/env and app/node_modules including cached wildlife and keeps your creations.

## Viewer

In Render settings, Auto uses 16:9 by default and 9:16 on portrait screens up to 720 CSS pixels wide. Rotate a phone before generating to change orientation, or select Wide, Portrait or Square explicitly. Quality sets the long edge. Standard gives 1024 × 576, 576 × 1024 or 1024 × 1024. The setting applies to new PNGs. Previous renders retain their original size. POST /jobs accepts aspect as "16:9" (default), "9:16" or "1:1".

Left drag to orbit, right drag or Shift + drag to pan, scroll or pinch to zoom. Double-click a surface to focus. Click the compass to return to the scene camera or drag it to orbit. The binoculars cycle between wildlife groups when present. Press A to fit, O for orthographic and F for fullscreen. Press Escape or double-click the canvas to leave fullscreen.

The browser loads Three.js and Lucide locally. The GLB is a static view of the evaluated geometry. Studio terrain carries vertex colors. Princeton Nature uses a simplified clay model for browser navigation. Indoor scenes, objects and materials use a neutral clay preview because their procedural shaders do not translate reliably to glTF. Use Render for the finished appearance. Moving the viewer camera leaves the saved scene and its render unchanged.

## Princeton Nature on Windows

Open the preset menu, choose **Princeton Nature**, then **Desert** or **Forest**. Try seed 0 with Draft quality and Light population first. Studio builds the native tools on the first Nature job after install or reset. This requires internet access and can add several minutes. The build uses the local Studio environment and leaves the installed Princeton package untouched.

- **Light** uses the original terrain with a smaller selection of trees or cacti. Density and camera placement vary with the seed.
- **Full recipe** runs the biome with Princeton’s simple.gin settings. Falling leaves are optional. Some generators are disabled by that upstream preset, including creatures.
- **Terrain only** runs the upstream no_assets.gin variant for landforms and materials.

Allow several GB of free disk space. Full runs can take tens of minutes. The progress display estimates each stage from previous comparable jobs when available. Use the PNG for the camera view and scene.blend for detailed geometry. The GLB uses a coarser landscape and simplified plants to keep navigation responsive. Light Forest raises the preview camera above nearby foliage. The Blender file retains the original camera. Terrain generation uses the CPU. The device setting controls Cycles rendering.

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
- POST /jobs takes generator, seed (0–2147483647), render (boolean, default false), quality (draft, standard or fine) and backend (CPU or available CUDA). It returns HTTP 202 and an id or 409 when busy.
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
