"""Build a reusable distance mesh from a Princeton Nature creature factory."""
import sys
from pathlib import Path
import bpy
import numpy as np
import fast_simplification
from infinigen.assets.objects.creatures.bird import FlyingBirdFactory
from infinigen.assets.objects.creatures.herbivore import HerbivoreFactory
from infinigen.core import tagging

# On Windows, NumPy 1.x returns int32 for native ints. Nature requires int64 tag IDs.
original = tagging.surface.read_attr_data


def read(obj, name, *args, **kwargs):
    result = original(obj, name, *args, **kwargs)
    return result.astype(np.int64) if name == tagging.COMBINED_ATTR_NAME else result


tagging.surface.read_attr_data = read
bpy.ops.wm.read_factory_settings(use_empty=True)
species = sys.argv[1]
if species == "bird":
    FlyingBirdFactory(0).spawn_asset(0, hair=False)
elif species == "herbivore":
    HerbivoreFactory(0, hair=False).spawn_asset(0)
else:
    raise ValueError(species)
bpy.context.view_layer.update()
parts = {}
groups = {}
for obj in bpy.context.scene.objects:
    if obj.type != "MESH":
        continue
    mesh = obj.data
    if not len(mesh.polygons):
        continue
    mesh.calc_loop_triangles()
    verts = np.empty(len(mesh.vertices)*3, np.float32)
    faces = np.empty(len(mesh.loop_triangles)*3, np.int32)
    mesh.vertices.foreach_get("co", verts)
    mesh.loop_triangles.foreach_get("vertices", faces)
    matrix = np.array(obj.matrix_world)
    points = verts.reshape(-1,3) @ matrix[:3,:3].T + matrix[:3,3]
    key = "wing" if "Feathers" in obj.name else "body"
    if species == "herbivore":
        key = "body" if "NurbsBody" in obj.name else "details"
    groups.setdefault(key,[]).append((points,faces.reshape(-1,3)))
for key, meshes in groups.items():
    verts, tris, offset = [], [], 0
    for v,f in meshes:
        verts.append(v)
        tris.append(f+offset)
        offset += len(v)
    print("Simplifying", key, offset, flush=True)
    if key == "wing":
        # Thin feather sheets collapse into wires under aggressive edge reduction.
        # Fuse the sampled plume into a continuous silhouette at viewing distance.
        from skimage.measure import marching_cubes
        from scipy.ndimage import gaussian_filter
        points = np.vstack(verts)
        pitch = np.ptp(points,axis=0).max()/200
        origin = points.min(axis=0)-4*pitch
        indices = np.rint((points-origin)/pitch).astype(int)
        voxels = np.zeros(indices.max(axis=0)+5,dtype=np.float32)
        voxels[tuple(indices.T)] = 1
        v, f, _, _ = marching_cubes(gaussian_filter(voxels,1.25), .08)
        v, f = fast_simplification.simplify(v*pitch+origin, f[:,::-1].copy(), target_count=14000)
    else:
        v, f = fast_simplification.simplify(np.vstack(verts), np.vstack(tris), target_count=6000)
    parts[key+"v"], parts[key+"f"] = v, f
assert len(parts) == 4
out = Path(sys.prefix) / (species+".npz")
np.savez(out.with_suffix(".tmp.npz"), **parts)
out.with_suffix(".tmp.npz").replace(out)
