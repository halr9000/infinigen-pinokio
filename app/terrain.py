"""Blender landscape adapter for the Infinigen Nature ground and mountain kernels."""
import ctypes as ct
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from PIL import Image
from ecosystem import erode, cave_mesh, populate, graze


def fields(seed, dunes, n):
    dll = Path(sys.prefix) / ("fields.dll" if sys.platform == "win32" else "fields.so")
    kernel = ct.CDLL(str(dll)).sample_grid
    kernel.argtypes = [ct.c_int, ct.c_int, ct.c_int, np.ctypeslib.ndpointer(np.float32, 2, flags="C_CONTIGUOUS")]
    kernel.restype = None
    heights = np.empty((n, n), dtype=np.float32)
    kernel(n, seed, dunes, heights)
    if not np.isfinite(heights).all() or np.ptp(heights) == 0:
        raise ValueError("Invalid terrain field")
    return heights


def material(name, rgb, roughness=.8):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.diffuse_color = (*rgb, 1)
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*rgb, 1)
    bsdf.inputs["Roughness"].default_value = roughness
    return mat


def landscape(mode, seed, folder, relief, water):
    settings = folder / "settings.json"
    opts = json.loads(settings.read_text()) if settings.exists() else {}
    caves = opts.get("caves", False)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    n = 513
    dunes = mode == "sand_dunes"
    print("Sampling Infinigen Nature fields", mode, seed, flush=True)
    z = fields(seed, dunes, n)
    y, x = np.mgrid[-256:257, -256:257]
    if mode == "island":
        z -= 52 * ((x / 212)**2 + (y / 214)**2)
    if mode == "alpine_lake":
        z -= 38 * np.exp(-((x / 95)**2 + ((y+45) / 69)**2))
    if mode == "forest_valley":
        z = .32*z + 24*(x/165)**2 - 16*np.exp(-((x-32*np.sin(y/50))/20)**2)
    print("Thermal erosion", flush=True)
    erode(z, opts.get("erosion", 0))
    lo, hi = np.percentile(z, [0, 100])
    norm = (z - lo) / (hi - lo)
    Image.fromarray(np.round(norm[::-1]*65535).astype(np.uint16)).save(folder / "heightmap.png")
    z = norm * relief
    sea = relief * water / 100
    (folder / "terrain.json").write_text(json.dumps(dict(preset=mode, seed=seed, width_m=512,
        relief_m=relief, water_m=sea, samples=n, source="Infinigen Nature 1.27.0"), indent=2))

    print("Building landscape mesh", flush=True)
    if caves:
        print("Carving caves", flush=True)
        mesh, verts = cave_mesh(z, seed)
        obj = bpy.data.objects.new("Terrain", mesh)
        scene.collection.objects.link(obj)
    else:
        bpy.ops.mesh.primitive_grid_add(x_subdivisions=n-1, y_subdivisions=n-1, size=512)
        obj = bpy.context.object
        obj.name = "Terrain"
        mesh = obj.data
        mesh.vertices.foreach_set("co", np.stack((x,y,z),axis=-1).astype('f').ravel())
    mesh.polygons.foreach_set("use_smooth", np.ones(len(mesh.polygons), dtype=bool))
    mesh.update()
    slope = np.hypot(*np.gradient(z))
    rng = np.random.default_rng(seed)
    noise = rng.normal(0,.035,z.shape)
    if dunes:
        colors = np.array([.72,.38,.15]) * (0.75 + .32*norm + noise)[...,None]
    else:
        grass = np.array([.085,.145,.039]) * (1.1 - .65*norm + noise)[...,None]
        rock = np.array([.26,.225,.193])
        blend = np.clip((slope + noise - .32)*2.6,0,1)[...,None]
        colors = grass*(1-blend) + rock*blend
        if water:
            colors[z < sea+1.6] = [.55,.39,.21]
        if mode != "island":
            snow = np.clip((norm + noise - .64 - slope*.045)*12,0,1)[...,None]
            colors = colors*(1-snow) + snow*np.array([.85,.9,1])
    attr = mesh.color_attributes.new(name="Biome", type="FLOAT_COLOR", domain="POINT")
    rgba = np.ones((n,n,4), dtype='f')
    rgba[:,:,:3] = colors
    if caves:
        ix, iy = np.clip(np.rint(verts[:,:2]+256).astype(int),0,512).T
        rgba = rgba[iy,ix]
        rgba[verts[:,2] < z[iy,ix]-1,:3] = [.16,.12,.09]
    attr.data.foreach_set("color", rgba.ravel())
    mat = material("Terrain cover", (.24,.19,.1))
    tree = mat.node_tree
    tint = tree.nodes.new("ShaderNodeVertexColor")
    tint.layer_name = "Biome"
    tree.links.new(tint.outputs[0], tree.nodes["Principled BSDF"].inputs["Base Color"])
    mesh.materials.append(mat)
    bpy.context.view_layer.update()
    surface = BVHTree.FromObject(obj,bpy.context.evaluated_depsgraph_get()) if caves or opts.get("herd") else None
    populate(z, sea, slope, opts.get("trees",0), opts.get("birds",0), rng, material, surface, caves)
    if opts.get("herd"):
        graze(surface, z, sea, slope, opts["herd"], rng, material)
    if water:
        bpy.ops.mesh.primitive_plane_add(size=512, location=(0,0,sea))
        bpy.context.object.name = "Water"
        bpy.context.object.data.materials.append(material("Lake", (.018,.13,.17), .19))

    scene.world = bpy.data.worlds.new("Daylight")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (.47,.65,.88,1)
    bg.inputs[1].default_value = .55
    sky = scene.world.node_tree.nodes.new("ShaderNodeTexSky")
    sky.sky_type = 'NISHITA'
    sky.sun_elevation = .35
    sky.sun_rotation = 2.3
    sky.sun_disc = False
    # The physical sky has a black nadir below the horizon. Keep it for
    # illumination, with a daylight background for rays missing the tile.
    nodes = scene.world.node_tree.nodes
    links = scene.world.node_tree.links
    path = nodes.new("ShaderNodeLightPath")
    mix = nodes.new("ShaderNodeMixRGB")
    mix.inputs[2].default_value = (1.7, 2.9, 4.5, 1)
    links.new(path.outputs["Is Camera Ray"], mix.inputs[0])
    links.new(sky.outputs[0], mix.inputs[1])
    links.new(mix.outputs[0], bg.inputs[0])
    bg.inputs[1].default_value = .27
    bpy.ops.object.light_add(type="SUN", rotation=(.82,-.74,-.45))
    bpy.context.object.data.energy = 4
    bpy.context.object.data.angle = .08
    bpy.context.object.data.color = (1,.85,.65)
    bpy.ops.object.camera_add(location=(70,-215,relief+86))
    camera = scene.camera = bpy.context.object
    camera.rotation_euler = (Vector((0,5,max(sea,relief*.34)))-camera.location).to_track_quat("-Z","Y").to_euler()
    camera.data.lens = 43
    camera.data.clip_end = 3000
    scene.render.resolution_x = scene.render.resolution_y = 512
    bpy.ops.wm.save_as_mainfile(filepath=str(folder / "scene.blend"))


if __name__ == "__main__":
    mode, seed, path, relief, water = sys.argv[1:]
    landscape(mode, int(seed), Path(path), int(relief), int(water))
