# Infinigen Studio — scope and native Windows port assessment

31 December 2026 · Windows x64 · CPython 3.11.17

## Decision

Prioritize **one real Princeton Nature scene from coarse layout through final render**. Use the documented desert example, then a forest with native tree population. Keep Studio's fast landscapes as a separate mode. A locally sculpted forest cannot establish that the Princeton forest generator works.

The original request was a cross-platform port without WSL. Studio currently runs a selected V2 workflow and a custom terrain workflow. The most consequential gap is the V1 execution path. Upstream explicitly describes [V2 as a preview](https://github.com/princeton-vl/infinigen/blob/3a33ea7191a9cece395eb572ee6136643b3c2a80/docs/source/Infinigen2.md). Major outdoor, articulated and constraint-based workflows still live in V1. Updating the package alone will not expose them.

## What the counts mean

I compared the running /catalog route and job outputs with the installed [1.27.0 wheel](https://pypi.org/project/infinigen/1.27.0/) and [Princeton source at 3a33ea7](https://github.com/princeton-vl/infinigen/tree/3a33ea7191a9cece395eb572ee6136643b3c2a80). GitHub also lists [2.0.0a5](https://github.com/princeton-vl/infinigen/releases/tag/2.0.0a5). The installed and source V2 manifests have identical category and name pairs. This establishes a catalog match only.

[INFINIGEN-INVENTORY.csv](INFINIGEN-INVENTORY.csv) has 810 evidence rows. Filter by Surface, Studio access or Evidence. Rows overlap. They are not 810 independent features.

| Surface | Inventory | Current access |
|---|---:|---|
| V2 scenes | 46 | 34 selectable. The rest include presentation templates used to display materials and objects. |
| V2 objects | 94 | 93 selectable. The postprocessing helper is omitted. |
| V2 materials | 66 | All 66 selectable on the same sphere template. |
| V2 cameras, environment | 6 + 5 | No selector or generator chaining. |
| V2 masks, displacement, overlays | 18 + 4 + 4 | No composition controls. |
| V2 exporters | 15 | No exporter picker. Studio separately renders frame zero and creates a GLB. |
| Studio landscapes | 6 | Local presets built from selected Nature components. |
| V1 asset test lists | 338 rows | 83 nature meshes, 89 indoor meshes, 22 scatters, 53 materials, 55 legacy materials, 7 displacement and 29 material-ball references. These lists overlap and omit commented slow or disabled cases. |
| V1 configs | 79 | Nature, indoor and dataset .gin files. No config picker. |
| V1 Nature stage calls | 65 | Static call sites, including dynamic names, optional stages and repeated population steps. |
| V1 simulation | 22 | Asset source modules, not guaranteed working exports. |
| V2 output vocabulary | 42 | Declared output types, including containers and derived products. Support depends on the exporter. |

Studio selects 193 of 258 V2 entries directly and calls two more as fixed templates. It offers 199 total menu choices including the six local landscapes. These counts say nothing about end-to-end parity. At audit time 16 completed jobs with scene.blend covered **five distinct V2 selections and five local presets**. The rest lack saved local evidence by that criterion. Historical successes are not a fresh regression run.

## Feature map

| Area | Princeton surface | Studio today and work required |
|---|---|---|
| Nature worlds | Arctic, canyon, cave, cliff, coast, coral reef, desert, forest, kelp forest, mountain, plain, river, snowy mountain and underwater. Separate simulated and tilted river configs. | None run through Princeton's Nature scene composer in Studio. Alpine Lake, Forest Valley, Mountain Range, Island, Sand Dunes and Karst Caves use local scene rules. Treat each upstream config as a distinct test fixture. |
| Terrain | Native terrain elements, water bodies, atmosphere, rocks, land tiles, caves, erosion, snowfall, material-specific surface kernels, visibility and camera-dependent mesh refinement. CPU and optional CUDA paths. | Ground, Mountains and Caves kernels sampled by a custom bridge. Local thermal erosion, chamber template, fixed 512 m region, heightmap, marching cubes and planar water. Missing the native composition and fine terrain pipeline. Cycles GPU rendering does not establish CUDA terrain support. |
| Ecology | Seasonal tree species, bushes, ground cover, ferns, flower clusters, mushrooms, cacti, debris, rocks, kelp, coral, seaweed, urchins, shells and more. Camera-aware placeholder replacement. | Local fir geometry and habitat placement. No native vegetation population, species variation system, submerged ecosystems or seasonal pipeline. |
| Creatures | Procedural land, airborne and marine species, flocks, schooling and swarms, rigging and movement where supported. | Two cached simplified factory shapes with local placement. Different scene seeds cannot produce new animal anatomy. Expose factory seeds separately from placement and animation seeds. |
| Weather and fluids | Clouds, caustics, wind, turbulence, leaves, rain, snow, dust, marine particles, cached or simulated fire, river simulation. | Sky lighting and a viewer skybox only. Add weather to the native scene path. Fluid builds and caches need a separate installation and validation track. |
| V1 Indoors | Constraint solving, single and multistory spaces, supplied floor plans, static asset semantics, support surfaces, layout and camera constraints. | V2 rooms and houses are independent of this solver. No V1 floor-plan input, static-asset registration or solver controls. |
| V2 composition | Chain samplers, scene templates, environments, cameras, masks and exporters. Inspect parameters, seed decisions, trace graphs, tune displacement and validate renders. | One top-level choice and fixed wrappers. Build typed recipes with validated inputs, dependencies and saved overrides. Most combinations need compatibility rules. |
| Asset workshop | Individual objects, materials, surface scatters, parameter sweeps, grids, turntables, transparent renders, scale references, lighting, texture baking and mesh export. | Basic V2 object/material demos. Add a qualified V1 registry, preview and variation controls, reusable asset files and export tests. |
| Cameras and video | Intrinsics and extrinsics, stereo, multiview, trajectories, RRT paths, random walks, orbit, pan, house tours, frame ranges, FPS and temporal consistency. | Three.js navigation changes the viewer only. Cycles renders frame zero from a saved camera. Add camera persistence, view-to-render framing, keyframes, path previews, frame sequences and encoding. |
| Ground truth | RGB/HDR, depth, normals, semantic/instance/material labels, object metadata, bounding boxes, camera poses, IMU, flow, occlusion, 3D point tracks, lighting passes and visualization. | Studio exports aligned Cycles depth, world normals, Blender object IDs and static-scene camera flow. Tested stereo calibration on Windows CPU and CUDA. Semantic labels, independently moving objects and advanced V1 OpenGL passes remain outside this export. |
| Interchange | Native Blender scenes, USD, OBJ, FBX, baked materials and instances, subject to pipeline limits. | Studio exports .blend, PNG, GLB, logs, settings and terrain heightmaps. GLB is a static browser view. V2 previews use clay. Upstream V1 documents full-scene export only for USDC. USD failed a local V2 probe. |
| Simulation | V1 articulated objects with joint metadata, MJCF, URDF, USD and validation. V2 rigid-body USD with collisions, mass, friction, Newton/MuJoCo examples and optional RTX rendering. | No simulator integration. Keep these independent. V2's current sim-ready example has rigid doors and drawers. Verify joints in the target simulator before claiming articulation. |
| Dataset operations | Local or Slurm jobs, compute profiles, retry and cleanup, scene batches, task dependencies, frame blocks, validation, compression, downloads and dataset loaders. | One active job, history, timing estimates and CPU render fallback. Missing batch scheduling, durable stage resume, cancellation, storage budgets and dataset manifests. Keep remote upload opt-in. |
| Developer tools | Blender interactive authoring, Python API, gin configs, procfunc, profiling, selective optimized implementations, asset authoring and project examples. | Headless embedded Blender. No authoring environment or optimization controls. Retain source-level access for advanced users. Provide example recipes and performance comparisons separately. |

## Windows evidence from this audit

All probes used the existing app environment. Test artifacts and logs are under cache/. No dependency install or code change was made to the running Studio.

| Probe | Result | Implication |
|---|---|---|
| V1 Nature, Indoors and asset entry points | All displayed help. | Parsing options is a weak check. The jobs below exercise the actual work. |
| Nature desert, seed 0, coarse, desert.gin + simple.gin | Failed at terrain/core.py loading cpu/elements/waterbody.so. The ctypes loader passes a WindowsPath that fails its string check. The wheel has no terrain/lib directory. | Both a loader fix and native build are needed. Further blockers may appear. See scope-desert.log. |
| V1 DiningRoom, seed 0, fast_solve + singleroom, terrain disabled | Solver and viewpoint search ran. SingleCabinetFactory failed at core/tagging.py:135 with int32 instead of int64. | The wildlife-only compatibility handling is too narrow. Test a shared tag conversion with semantic masks and scene reload. See scope-dining.log. |
| V1 standalone asset, no render | Short name ChunkyRock failed resolving missing tests/infinigen/assets/list_scatters.txt. Qualified infinigen.assets.objects.rocks.BlenderRockFactory saved a 17,053,112-byte scene. Reopened with two nonempty mesh objects. | Use a packaged registry with full import paths. This is evidence for one rock factory only. See scope-asset.log and scope-asset-long.log. |
| V2 sofa, CPU ground truth, 128 px, one sample | Relative output wrote to the drive root and failed collection. Absolute output passed. Loaded finite float32 arrays of 128×128 and 128×128×3. Depth includes a 1e10 background value. | Use absolute paths inside the Python worker. Validate background masking and units before dataset claims. See scope-gt-abs.log and scope-gt-abs/metadata.json. |
| V2 sofa, export_usd | Importing pxr._tf failed with a DLL procedure error. Standalone pxr.Usd loaded version 0.26.11. | Isolate the library-loading conflict. Do not claim a specific dependency cause yet. See scope-usd.log. |
| Wheel-only uv dry runs for 1.27.0 extras | infinigen1, terrain and sim failed on scikit-image below 0.20 with Python 3.11. physics resolved. | Studio uses 0.25.2. A supported compatibility set needs tests. Resolution is not simulator readiness. Source builds were not tested. |

## Recommended delivery order

1. **Native foundation and first desert.** Pin a source revision, required submodules and dependency constraints. Keep the working Studio environment intact. Package a separate V1 worker. Inventory symbols against scripts/install/compile_terrain.sh, including eight elements, twelve surface libraries, meshers, utilities, noise, distance and soil code. Build the CPU path first. Validate ctypes paths, ABI, numeric widths, config discovery and Windows subprocess handling. Run coarse, populate, fine_terrain and render with the same seed and persisted artifacts. Reopen the blend, inspect the RGB and confirm the job used Princeton's stage implementations. This is the first release gate.
2. **Native forest and the full scene matrix.** Validate the tree and creature factories, placement, camera culling, scattering and weather in a forest. Test every standard biome with three fixed seeds at draft quality, then one high-detail run per biome. Include a marine case, snowy terrain and a cave. Record failures by stage. Track both fluid variants independently. Add resume, cancel, disk checks and a job manifest before expensive multi-scene runs.
3. **Indoor solver and asset access.** Finish the dining-room fixture. Validate a supplied floor plan, a multistory house and an external asset with support constraints. Generate a catalog from qualified references, classify unsupported inputs and test each selectable factory. Preserve each item's original parameters and seed.
4. **Composition, camera and dataset outputs.** Make a recipe the unit of work. Expose valid V2 chains, camera overrides, image passes and exporter choices. Start with the tested depth/normal path. Verify a calibrated stereo pair, a short moving-camera sequence, labels and flow, and rerun a failed stage without regenerating the scene.
5. **Optional native and simulation packages.** Independently gate CUDA meshing, OpenGL annotations, fire and FLIP fluids, V1 articulated exports, V2 physics USD and simulator playback. Confirm import and round-trip behavior in downstream tools. Keep cluster, dataset download and interactive authoring functions separate from the local starter installation.

**Estimate policy.** Time-box the first feasibility effort to five engineering days. This is a proposed investigation budget, not a delivery promise. At that checkpoint report the native library build matrix, first failed scene stage, peak memory, disk footprint and actual run times. Estimate the remaining work from those results. The current evidence does not justify a fixed completion date for full parity.

**Cross-platform definition of done.** Run clean Pinokio install, start, update and reset with output preservation on Windows x64, Linux x64 and each supported macOS architecture. Publish per-platform capability flags based on successful job fixtures. Princeton lists Windows V1 CPU terrain, CUDA terrain, custom OpenGL annotations and fluid simulation as unsupported. Its table lists Linux x64 for CUDA terrain. Never silently replace a requested native scene with a Studio preset. No WSL dependency.

## Primary sources

- [V1 documentation index](https://github.com/princeton-vl/infinigen/blob/main/docs/source/index.md), [platform matrix](https://github.com/princeton-vl/infinigen/blob/main/docs/source/Installation.md), [Nature lifecycle](https://github.com/princeton-vl/infinigen/blob/main/docs/source/HelloWorld.md), [configuration and datasets](https://github.com/princeton-vl/infinigen/blob/main/docs/source/ConfiguringInfinigen.md)
- [Native build](https://github.com/princeton-vl/infinigen/blob/main/scripts/install/compile_terrain.sh), [optimized implementations](https://github.com/princeton-vl/infinigen/blob/main/docs/source/OptimizedImplementations.md), [fluid simulation](https://github.com/princeton-vl/infinigen/blob/main/docs/source/GeneratingFluidSimulations.md)
- [Indoor generation](https://github.com/princeton-vl/infinigen/blob/main/docs/source/HelloRoom.md), [static assets](https://github.com/princeton-vl/infinigen/blob/main/docs/source/StaticAssets.md), [asset generation](https://github.com/princeton-vl/infinigen/blob/main/docs/source/GeneratingIndividualAssets.md)
- [Cameras](https://github.com/princeton-vl/infinigen/blob/main/docs/source/ConfiguringCameras.md), [annotations](https://github.com/princeton-vl/infinigen/blob/main/docs/source/GroundTruthAnnotations.md), [export limits](https://github.com/princeton-vl/infinigen/blob/main/docs/source/ExportingToExternalFileFormats.md)
- [Articulated simulation](https://github.com/princeton-vl/infinigen/blob/main/docs/source/ExportingToSimulators.md), [V2 sim-ready scenes](https://github.com/princeton-vl/infinigen/blob/main/docs/source/SimReady.md), [V2 generator manifest](https://github.com/princeton-vl/infinigen/blob/main/src/infinigen2/manifest.json)
