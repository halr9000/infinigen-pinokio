"""Make a bounded study of the native landscape for browser navigation."""
import bpy
import fast_simplification
import numpy as np


def make_study(scene, folder):
    from nature_camera import frame_forest

    # Princeton hides these collections in the viewport. Blender otherwise
    # leaves every tree with an unevaluated identity transform.
    for col in bpy.data.collections:
        if col.name.startswith("unique_assets"):
            col.hide_viewport = False
    bpy.context.view_layer.update()
    frame_forest(folder, scene)
    terrain = scene.objects.get("OpaqueTerrain_fine") or scene.objects["OpaqueTerrain"]
    collection = bpy.data.collections.get("unique_assets")
    assets = [o for o in collection.all_objects if o.type == "MESH" and o.data.polygons
              and not o.hide_render] if collection else []
    study = bpy.data.scenes.new("Study")
    limit = max(100, 350000 // max(1, len(assets)))
    for obj in [terrain, *assets]:
        mesh = obj.data
        if obj != terrain and len(mesh.polygons) > limit:
            mesh.calc_loop_triangles()
            v = np.empty(len(mesh.vertices)*3, dtype=np.float32)
            f = np.empty(len(mesh.loop_triangles)*3, dtype=np.int32)
            mesh.vertices.foreach_get("co", v)
            mesh.loop_triangles.foreach_get("vertices", f)
            v, f = fast_simplification.simplify(v.reshape(-1, 3), f.reshape(-1, 3), target_count=limit)
            if not len(f):
                continue
            original = mesh
            mesh = bpy.data.meshes.new("StudyMesh")
            if original.materials:
                mesh.materials.append(original.materials[0])
            mesh.from_pydata(v.tolist(), [], f.tolist())
            mesh.validate()
            mesh.update()
        proxy = bpy.data.objects.new("Landscape" if obj == terrain else "Plant", mesh)
        study.collection.objects.link(proxy)
        proxy.matrix_world = obj.matrix_world.copy()
    if scene.camera:
        camera = bpy.data.objects.new("View", scene.camera.data)
        study.collection.objects.link(camera)
        camera.matrix_world = scene.camera.matrix_world.copy()
        study.camera = camera
    bpy.context.window.scene = study
    print("Nature study", len(study.objects), "objects", flush=True)
