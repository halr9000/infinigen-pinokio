# Native Nature on Windows

The Windows Studio worker runs the original Princeton V1 generator in a separate process. The six Studio presets still use their existing pipeline. The worker uses the installed 1.27.0 wheel and its C++ and Cython sources. Compiled files, GLM and additional Landlab dependencies stay under `app/env/nature-probe`. Reset removes them. The CPU terrain code runs serially. Cycles device selection is separate.

The first Studio Nature job runs setup automatically. For a manual rebuild, open a Pinokio terminal at the repository root. Install requires Git, uv, the Zig package in the Studio environment and network access. Run one build at a time with all Nature workers stopped.

```powershell
app/env/Scripts/python.exe app/install_nature.py
app/env/Scripts/python.exe app/test_nature.py
```

The build checks the 27 CPU libraries and the custom marching-cubes extension. The tests check loader paths, independent native element handles, water distances and face indices. Library loading alone does not validate every simulation.

## Seed 0 desert

Use a fresh output folder for each experiment. Princeton can clear the assets directory of an existing output folder. The first stage builds mountain heightmaps, runs erosion and snowfall, generates meshes and places assets. It can take several minutes. Check each stage before starting the next one.

```powershell
$job = Join-Path $PWD ("cache/desert-" + (Get-Date -Format yyyyMMdd-HHmmss))
$python = "app/env/Scripts/python.exe"
& $python app/run_nature.py --seed 0 --task coarse -g desert.gin simple.gin --output_folder "$job/coarse"
& $python app/run_nature.py --seed 0 --task populate fine_terrain -g desert.gin simple.gin --input_folder "$job/coarse" --output_folder "$job/fine"
$env:NATURE_CPU_RENDER = "1"
& $python app/run_nature.py --seed 0 --task render -g desert.gin simple.gin --input_folder "$job/fine" --output_folder "$job/frames" -p configure_render_cycles.num_samples=64 configure_render_cycles.min_samples=8 configure_render_cycles.denoise=True
```

Only use locally generated assets with this worker. It enables OpenEXR decoding in the worker process for the terrain heightmaps. The optional setup uses Princeton’s [GLM revision](https://github.com/g-truc/glm/tree/cc98465e3508535ba8c7f6208df934c156a018dc). See [the original recipe](https://github.com/princeton-vl/infinigen/blob/main/docs/source/HelloWorld.md) and [the milestone](https://github.com/halr9000/infinigen-pinokio/milestone/1) for progress.

## First Windows run

With the seed above, the coarse stage saved a 249 MB scene in 9m32s using the previously simulated mountain assets from the same seed (`-p execute_tasks.reset_assets=False`). Generation of those assets was timed separately during troubleshooting. Populate and fine terrain saved an 836 MB scene in 7m36s. The worker reopened it and rendered a 960 × 540 PNG and EXR in 3m12s using CPU Cycles and OpenImageDenoise. The default recipe also produced foreground leaf particles. Set `compose_nature.leaf_particles_chance=0.0` during coarse generation to disable them.

Treat these timings as observations. Other work ran concurrently. The coarse bush stage took 219s and the two fine opaque mesh passes took 130s combined. Compare upstream tree and placement optimizations on an idle machine before choosing any kernel to rewrite. Preserve the same scene seed, camera, output quality and asset counts for comparisons.

## Studio verification

The Light Forest seed 0 fixture at Draft quality produced 382 tree placeholders. Visibility checks selected 21 trees for detailed geometry. Its GLB holds a landscape mesh, 21 positioned plant meshes and a camera. The Light Forest preview and GLB cameras move up and back to clear the nearest canopy. The Blender file retains Princeton’s original camera. The desktop and phone layouts expose population and optional falling leaves in Scene settings.

Blender may report unavailable Draco compression or unfreed memory blocks when its export process exits. The viewer loads uncompressed GLBs. Verify the GLB header, mesh transforms and browser view independently of the exporter log.
