# Which progressive asset upgrades can Studio load without disturbing the camera?

[Decision ticket](https://github.com/halr9000/infinigen-pinokio/issues/36) · Source review of [Studio 4afa405](https://github.com/halr9000/infinigen-pinokio/tree/4afa405) with [Three.js r180](../../app/package.json). No throughput or device measurements.

**Start with a small, textured GLB and one optional, higher-detail GLB for the same scene.** The workstation can publish each independently. The browser can keep drawing the first while loading the second. Only upgrade if both fit together. Use texture-only upgrades where geometry and UVs stay identical. Reserve per-part geometry for scenes where measurements show whole-model overlap is too expensive.

## Why the existing load path would jump

[Studio](../../app/web/studio.js#L694-L715) loads one view per scene. [The viewer](../../app/web/viewer.js#L269-L334) skips a repeated URL, replaces the root on a new URL, switches to perspective and calls framing or Home. Even snapshot stops movement. [Three.js r180 GLTFLoader](https://github.com/mrdoob/three.js/blob/r180/examples/jsm/loaders/GLTFLoader.js#L285-L319) requests an array buffer before parsing. Its progress callbacks do not deliver drawable mesh stages.

Give each version a distinct URL under one scene ID. Use the current framing path once. For refinement prepare a detached replacement, validate it, then swap roots between frames without resetting controls. Preserve the live projection, zoom, target, orientation, motion, Home pose and camera bookmarks. Keep the same world origin, axes, scale and canonical bounds across versions. Rebuild picking and wildlife references after a swap. Reject a mismatched or empty replacement before releasing anything visible.

## Costs and compatibility

| Unit of refinement | Workstation contract | Browser cost and risks |
| --- | --- | --- |
| Complete GLB | Export two self-contained versions from the same saved scene. Publish a small version index only after validating each file, following [atomic GLB publication](../../app/export_view.py). Retain view.glb for existing clients. | Simplest identity contract. Repeats shared data and can hold two scenes plus decode buffers at peak. Old jobs with no index use their single view. Check [file discovery and serving](../../app/server.py#L666-L678). |
| Texture | Supply stable material-slot IDs, identical UV layouts, transforms, color space and alpha behavior. Preserve original shaders in Blender. [Studio baking](../../app/bake_view.py) can produce vertex colors instead of images, so some scenes have no replaceable texture. | Allocate a [new texture when dimensions change](https://threejs.org/docs/pages/Texture.html). A 2048² RGBA8 map with mipmaps takes about 21 MiB, a 4096² map about 85 MiB, independent of JPEG transfer size. [Memory estimate](https://github.com/mrdoob/three.js/blob/r180/manual/en/textures.html#L254-L265). |
| Mesh or spatial chunk | Provide stable part IDs, transforms, seam compatibility and instance mappings. | Less duplication per swap, more requests and bookkeeping. [Studio batches fir trees by shared geometry](../../app/web/viewer.js#L245-L259). Changing one mesh can affect multiple instances. Validate batching and material ownership before enabling this path. |

The phone still transfers, decodes and draws assets. Start with ordinary GLBs understood by the installed loader. [KTX2](https://threejs.org/docs/pages/KTX2Loader.html) needs a locally served transcoder and device support detection. [Meshopt and KTX2 registration](https://github.com/mrdoob/three.js/blob/r180/examples/jsm/loaders/GLTFLoader.js#L340-L370) is absent in Studio. Benchmark decode and upload on a real phone before requiring either.

## Cancellation, failure and verification

- Keep one refinement in flight. Cancel its fetch on scene change, then use [parseAsync](https://github.com/mrdoob/three.js/blob/r180/examples/jsm/loaders/GLTFLoader.js#L531-L558) for the self-contained buffer. [FileLoader](https://github.com/mrdoob/three.js/blob/r180/src/loaders/FileLoader.js#L90-L142) combines manager cancellation only with browser support. Retain Studio's generation counter through parse and swap. Discard late results even if decoding could not be interrupted.
- Keep the first view usable on failed, missing or over-budget upgrades. [Current disposal](../../app/web/viewer.js#L232-L244) deduplicates resources within a root. Track shared owners across roots and close bitmaps only after the final owner releases them, as [Three.js specifies](https://github.com/mrdoob/three.js/blob/r180/manual/en/how-to-dispose-of-objects.html#L46-L66).
- On [Desert, Forest and TV](../3d-plan.md), compare cold and warm first interaction, worst orbit frame times during refinement, bytes and peak memory. Replay identical camera input with upgrades on and off in perspective and orthographic views. Compare landmarks and exported shot parameters. Switch scenes mid-download and mid-parse, force a failed upgrade and repeat swaps to check resource growth. Set thresholds after measurement.
