"""Exercise Blender mesh reduction in an isolated process, without saved assets."""
import io
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

import bpy
import numpy as np
from glb_instances import attach_instances, EXTENSION
from nature_view import simplify_plant


class PlantTests(unittest.TestCase):
    def setUp(self):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16)
        self.obj = bpy.context.object
        self.mesh = self.obj.data
        for label in ("Bark", "Unused", "Leaf"):
            self.mesh.materials.append(bpy.data.materials.new(label))

    def tearDown(self):
        materials = list(self.mesh.materials)
        bpy.data.objects.remove(self.obj, do_unlink=True)
        bpy.data.meshes.remove(self.mesh)
        for mat in materials:
            bpy.data.materials.remove(mat)

    def test_small_leaf_patch_preserves_sparse_slots(self):
        self.mesh.polygons[0].material_index = 2
        original = [p.material_index for p in self.mesh.polygons]
        result = simplify_plant(self.obj, 100)
        self.addCleanup(bpy.data.meshes.remove, result)
        self.assertEqual(set(p.material_index for p in result.polygons), {0, 2})
        self.assertEqual(list(result.materials), list(self.mesh.materials))
        self.assertLessEqual(len(result.polygons), 100)
        self.assertEqual(original, [p.material_index for p in self.mesh.polygons])

    def test_two_dense_regions_keep_distinct_materials(self):
        for p in self.mesh.polygons:
            p.material_index = 2 if p.center.z > 0 else 0
        result = simplify_plant(self.obj, 128)
        self.addCleanup(bpy.data.meshes.remove, result)
        self.assertEqual(set(p.material_index for p in result.polygons), {0, 2})
        for p in result.polygons:
            self.assertEqual(p.material_index, 2 if p.center.z > 0 else 0)


class InstanceTests(unittest.TestCase):
    def test_preserves_geometry_and_appends_transform_streams(self):
        doc = dict(buffers=[dict(byteLength=4)], accessors=[], bufferViews=[],
                   nodes=[dict(name="Canopy", mesh=0)])
        meta = json.dumps(doc).encode()
        meta += b" " * (-len(meta) % 4)
        header = struct.pack("<4sIII4s", b"glTF", 2, len(meta)+32, len(meta), b"JSON")
        rows = np.array([[1, 2, 3, 0, 0, 0, 1, 1, 1, 1],
                         [4, 5, 6, 0, 1, 0, 0, 2, 3, 4]], dtype="<f4")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"scene.glb"
            path.write_bytes(header + meta + struct.pack("<I4s", 4, b"BIN\0") + b"mesh")
            attach_instances(path, {"Canopy": rows})
            raw = path.read_bytes()
        total, length = struct.unpack_from("<II", raw, 8)
        self.assertEqual(total, len(raw))
        doc = json.loads(raw[20:20+length])
        data = raw[28+length:]
        self.assertEqual(data[:4], b"mesh")
        self.assertEqual(doc["buffers"][0]["byteLength"], len(data))
        self.assertIn(EXTENSION, doc["extensionsRequired"])
        attrs = doc["nodes"][0]["extensions"][EXTENSION]["attributes"]
        for name, expected in (("TRANSLATION", rows[:, :3]), ("ROTATION", rows[:, 3:7]),
                               ("SCALE", rows[:, 7:])):
            acc = doc["accessors"][attrs[name]]
            view = doc["bufferViews"][acc["bufferView"]]
            self.assertEqual(acc["count"], 2)
            start = view["byteOffset"]
            self.assertEqual(data[start:start+view["byteLength"]], expected.tobytes())


class SurfaceExportTests(unittest.TestCase):
    def test_leaf_cutout_and_surface_maps_survive_glb(self):
        # Create a separate scene without replacing the user's current file.
        scene = bpy.data.scenes.new("Surface test")
        mesh = bpy.data.meshes.new("Leaf")
        mat = bpy.data.materials.new("Leaf material")
        obj = bpy.data.objects.new("Leaf", mesh)
        self.addCleanup(bpy.data.materials.remove, mat)
        self.addCleanup(bpy.data.meshes.remove, mesh)
        self.addCleanup(bpy.data.objects.remove, obj, do_unlink=True)
        self.addCleanup(bpy.data.scenes.remove, scene)
        scene.collection.objects.link(obj)
        mesh.from_pydata([(-1,-1,0), (1,-1,0), (1,1,0), (-1,1,0)], [], [(0,1,2,3)])
        mesh.materials.append(mat)
        mat.use_nodes = True
        tree = mat.node_tree
        shader = tree.nodes.get("Principled BSDF")
        checker = tree.nodes.new("ShaderNodeTexChecker").outputs["Fac"]
        bump = tree.nodes.new("ShaderNodeBump")
        tree.links.new(checker, shader.inputs["Alpha"])
        tree.links.new(checker, shader.inputs["Roughness"])
        tree.links.new(checker, bump.inputs["Height"])
        tree.links.new(bump.outputs["Normal"], shader.inputs["Normal"])
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            bpy.data.libraries.write(str(folder/"scene.blend"), {scene})
            (folder/"settings.json").write_text('{"quality":"draft"}')
            worker = Path(__file__).with_name("export_view.py")
            run = subprocess.run([sys.executable, str(worker), tmp], capture_output=True, timeout=90)
            self.assertEqual(run.returncode, 0, (run.stdout + run.stderr)[-1500:])
            raw = (folder/"view.glb").read_bytes()
        size = struct.unpack_from("<I", raw, 12)[0]
        gltf = json.loads(raw[20:20+size])

        def channels(texture):
            image = gltf["images"][gltf["textures"][texture["index"]]["source"]]
            view = gltf["bufferViews"][image["bufferView"]]
            start = 28 + size + view.get("byteOffset", 0)
            with Image.open(io.BytesIO(raw[start:start+view["byteLength"]])) as png:
                return png.getextrema()

        surface = gltf["materials"][0]
        self.assertEqual(surface["alphaMode"], "MASK")
        pbr = surface["pbrMetallicRoughness"]
        self.assertEqual(channels(pbr["baseColorTexture"])[3], (0, 255))
        self.assertEqual(channels(pbr["metallicRoughnessTexture"])[1], (0, 255))
        low, high = channels(surface["normalTexture"])[0]
        self.assertLess(low, high)


if __name__ == "__main__":
    unittest.main()
