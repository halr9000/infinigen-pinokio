"""Terrain processes and habitat placement in metres, Z up."""
import ctypes as ct
import sys
from pathlib import Path

import bpy
import numpy as np
from scipy.ndimage import gaussian_filter


def erode(z, strength):
    # Thermal mass transport. Move excess grade downhill across each shared edge.
    for _ in range(strength):
        delta = np.zeros_like(z)
        for axis in (0, 1):
            a, b = z.swapaxes(0, axis), delta.swapaxes(0, axis)
            d = a[:-1] - a[1:]
            flux = .19 * np.sign(d) * np.maximum(abs(d) - .48, 0)
            b[:-1] -= flux
            b[1:] += flux
        z += delta
    return z


def cave_mesh(z, seed):
    from skimage.measure import marching_cubes
    from scipy.ndimage import label
    # A sinuous chamber template for Princeton's Voronoi cave lattice.
    n = 33
    x, y, h = np.mgrid[-24:24:33j, -14:14:33j, -12:12:33j]
    field = np.sqrt((x*.36)**2 + (y-2*np.sin(x*.22))**2 + (h*1.18)**2) - 7.5
    params = np.array([.65, .014, -50, 1.42, 4, .06, 3, 0, 1.2,
                       -24,-14,-12,24,14,12, *field.ravel()], dtype='f')
    alt = np.arange(-32, z.max()+5, 2, dtype='f')
    volume = np.ascontiguousarray(alt[:,None,None] - z[None,::2,::2], dtype='f')
    dll = Path(sys.prefix) / ("fields.dll" if sys.platform == "win32" else "fields.so")
    carve = ct.CDLL(str(dll)).carve
    array = np.ctypeslib.ndpointer(np.float32, flags="C_CONTIGUOUS")
    carve.argtypes = [ct.c_int]*4 + [array, array]
    carve.restype = None
    carve(volume.shape[1], len(alt), seed, n, params, volume)
    # Discard isolated stone islands left hanging in the air after carving.
    regions, _ = label(volume < 0)
    base = np.bincount(regions[0].ravel())[1:].argmax()+1
    volume[(regions != 0) & (regions != base)] = 1
    del regions
    # Seal the cutaway edges and lower face so orbiting reveals rock, not
    # detached ceilings. Keep the terrain footprint exactly 512 m wide.
    volume[0] = -1
    volume = np.pad(volume, ((1,0),(1,1),(1,1)), constant_values=1)
    v, f, _, _ = marching_cubes(volume, 0, spacing=(2,2,2), allow_degenerate=False)
    xyz = v[:,::-1] - [258,258,34]
    xyz[:,:2] = np.clip(xyz[:,:2],-256,256)
    mesh = bpy.data.meshes.new("Karst")
    mesh.from_pydata(xyz.tolist(), [], f.tolist())
    mesh.update()
    # skimage emits z,y,x. A horizontal upper face must point skyward.
    normals = np.empty((len(mesh.polygons),3), 'f')
    mesh.polygons.foreach_get("normal", normals.ravel())
    if normals[xyz[f[:,0],2] > -2,2].mean() < 0:
        mesh.flip_normals()
    return mesh, xyz


def pine(rng, mats, index):
    vertices, faces, slots = [], [], []
    def cone(z, height, radius, sides, slot):
        base = len(vertices)
        vertices.append((0,0,z+height))
        for k in range(sides):
            a = 2*np.pi*k/sides + z
            r = radius * (rng.uniform(.72,1.18) if slot else 1)
            vertices.append((r*np.cos(a),r*np.sin(a),z + (rng.uniform(-.06,.06) if slot else 0)))
            faces.append((base,base+k+1,base+(k+1)%sides+1))
        faces.append(tuple(range(base+sides,base,-1)))
        slots.extend([slot]*(sides+1))
    cone(-.08,1,.022,7,0)
    for i in range(7):
        cone(.11+i*.115,.33-i*.018,.22-.023*i,13,1+(index+i//3)%3)
    mesh = bpy.data.meshes.new("Fir")
    mesh.from_pydata(vertices, [], faces)
    for mat in mats:
        mesh.materials.append(mat)
    mesh.polygons.foreach_set("material_index", np.asarray(slots, np.int32))
    return mesh


def populate(z, sea, slope, density, count, rng, material, terrain, caves):
    scene = bpy.context.scene
    def group(name):
        col = bpy.data.collections.new(name)
        scene.collection.children.link(col)
        return col

    if density:
        print("Placing woodland by slope, altitude and moisture", flush=True)
        col = group("Woodland")
        palette = [material("Bark", (.14,.064,.026)), material("Fir", (.014,.069,.038)),
                   material("Spruce", (.026,.11,.059)), material("New growth", (.095,.17,.048))]
        trees = [pine(rng, palette, i) for i in range(6)]
        patches = gaussian_filter(rng.normal(size=z.shape), 12)
        moisture = patches / (patches.std()+1e-9)
        habitat = (z > sea+.8) & (z < .78*z.max()) & (slope < .72)
        chance = np.clip(.55 + moisture*.32,0,1) * habitat
        # One candidate per 5 m cell keeps trunks apart.
        y,x = np.mgrid[3:510:5,3:510:5]
        x += rng.integers(-2,3,x.shape)
        y += rng.integers(-2,3,y.shape)
        good = rng.random(x.shape) < chance[y,x] * density/100
        for i,j in zip(y[good],x[good]):
            h = z[i,j]
            if caves:
                pos, normal, _, _ = terrain.ray_cast((j-256,i-256,300),(0,0,-1))
                if pos is None or normal.z < .66 or pos.z < sea+.8:
                    continue
                h = pos.z
            obj = bpy.data.objects.new("Fir", trees[rng.integers(6)])
            col.objects.link(obj)
            obj.location = (j-256,i-256,h)
            obj.rotation_euler.z = rng.random()*6.28
            obj.scale = (rng.uniform(4,12) * np.clip(1-.45*h/z.max(),.55,1),)*3
        print("Trees placed", len(col.objects), flush=True)
    if count:
        print("Placing flight group", flush=True)
        col = group("Flying birds")
        parts = []
        with np.load(Path(sys.prefix)/"bird.npz") as asset:
            size = np.ptp(asset["wingv"], axis=0).max()
            for key, color in [('wing',(.032,.043,.048)),('body',(.45,.41,.32))]:
                mesh = bpy.data.meshes.new(key)
                mesh.from_pydata((asset[key+"v"]*2.2/size).tolist(), [], asset[key+"f"].tolist())
                mesh.validate()
                mesh.update()
                mesh.materials.append(material(key, color))
                parts.append(mesh)
        for i in range(count):
            x = 27 + i*3.3
            y = -145 + abs(i-count/2)*3
            height = max(z[int(y+256),int(x+256)] + 16, z.max()+24) + rng.uniform(-2,2)
            bank = rng.uniform(-.4,.4)
            for mesh in parts:
                obj = bpy.data.objects.new("Bird " + mesh.name, mesh)
                col.objects.link(obj)
                obj.location = (x,y,height)
                obj.rotation_euler = (bank,0,.4)


def graze(terrain, z, sea, slope, count, rng, material):
    """Choose a dry clearing, then raycast each animal onto the final surface."""
    print("Placing herd", flush=True)
    habitat = (z > sea + .5) & (slope < .24) & (z < z.max()*.8)
    trees = bpy.data.collections.get("Woodland")
    if trees:
        for tree in trees.objects:
            i,j = int(tree.location.y+256),int(tree.location.x+256)
            habitat[i-2:i+3,j-2:j+3] = False
    ys,xs = np.where(habitat)
    if not len(xs):
        print("No dry grazing ground")
        return
    col = bpy.data.collections.new("Grazing herd")
    bpy.context.scene.collection.children.link(col)
    pieces = []
    with np.load(Path(sys.prefix)/"herbivore.npz") as asset:
        for key, color in [('body',(.30,.122,.055)),('details',(.035,.022,.015))]:
            mesh = bpy.data.meshes.new(key)
            mesh.from_pydata(asset[key+"v"].tolist(), [], asset[key+"f"].tolist())
            mesh.validate()
            mesh.update()
            mesh.materials.append(material("Herbivore "+key,color))
            pieces.append(mesh)
    score = ((xs-290)**2+(ys-160)**2) + rng.uniform(0,1200,len(xs))
    placed = []
    for k in np.argsort(score):
        x,y = int(xs[k])-256,int(ys[k])-256
        if any((x-a)**2+(y-b)**2<16 for a,b in placed):
            continue
        pos, normal, _, _ = terrain.ray_cast((x,y,300),(0,0,-1))
        if pos is None or normal.z < .97 or pos.z < sea+.5:
            continue
        orientation = normal.to_track_quat('Z','Y').to_euler()
        orientation.rotate_axis('Z',rng.uniform(-1.2,1.2))
        size = rng.uniform(.74,1.1)
        for mesh in pieces:
            obj = bpy.data.objects.new("Grazer "+mesh.name,mesh)
            col.objects.link(obj)
            obj.location = pos
            obj.rotation_euler = orientation
            obj.scale = (size,)*3
        placed.append((x,y))
        if len(placed)==count:
            break
    print("Grazers placed",len(placed),flush=True)
