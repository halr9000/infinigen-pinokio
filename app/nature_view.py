"""Make a bounded study of the native landscape for browser navigation."""
import bpy
import fast_simplification
import numpy as np


def compact_fragments(vertices, faces, target):
    """Bound disconnected fruit and leaf meshes when edge collapse stalls."""
    if len(faces) <= target * 2:
        return vertices, faces
    extent = np.ptp(vertices, axis=0)
    relative = (vertices - vertices.min(axis=0)) / np.maximum(extent, 1e-8)
    cells = max(2, int(np.sqrt(target / 2)))
    while cells >= 2:
        grid = np.rint(relative * cells).astype(np.int32)
        keys = (grid[:, 0] * (cells+1) + grid[:, 1]) * (cells+1) + grid[:, 2]
        _, ids, inverse = np.unique(keys, return_index=True, return_inverse=True)
        tris = inverse[faces]
        sorted_ids = np.sort(tris, axis=1)
        keep = np.all(np.diff(sorted_ids, axis=1) != 0, axis=1)
        _, distinct = np.unique(sorted_ids[keep], axis=0, return_index=True)
        if len(distinct) and len(distinct) <= target * 2:
            return vertices[ids], tris[keep][distinct]
        cells = int(cells * .7)
    chosen = faces[np.linspace(0, len(faces)-1, target, dtype=int)]
    ids, inverse = np.unique(chosen, return_inverse=True)
    return vertices[ids], inverse.reshape(-1, 3)


def simplify_plant(obj, limit):
    """Reduce each material separately so small accents survive a dense trunk."""
    source = obj.data
    source.calc_loop_triangles()
    vertices = np.empty((len(source.vertices), 3), dtype=np.float32)
    faces = np.empty((len(source.loop_triangles), 3), dtype=np.int32)
    source.vertices.foreach_get("co", vertices.ravel())
    source.loop_triangles.foreach_get("vertices", faces.ravel())
    materials = [slot.material for slot in obj.material_slots]
    if len(materials) <= 1:
        # Keep the large, single-material forest path free of grouping costs.
        v, f = fast_simplification.simplify(vertices, faces, target_count=limit)
        if not len(f):
            return None
        v, f = compact_fragments(v, f, limit)
        indices = None
    else:
        slots = np.empty(len(faces), dtype=np.int32)
        source.loop_triangles.foreach_get("material_index", slots)
        used, counts = np.unique(slots, return_counts=True)
        # Reserve a few triangles per occupied slot, then apportion the rest.
        minimum = np.minimum(counts, max(1, min(8, limit // len(used))))
        remaining = counts - minimum
        extra = max(0, limit - minimum.sum())
        boundaries = remaining.cumsum() * extra // max(1, remaining.sum())
        targets = minimum + np.diff(boundaries, prepend=0)
        points, triangles, assignments = [], [], []
        offset = 0
        for slot, target in zip(used, targets):
            ids, inverse = np.unique(faces[slots == slot], return_inverse=True)
            part = vertices[ids]
            local = inverse.reshape(-1, 3).astype(np.int32)
            if len(local) > target:
                reduced, tris = fast_simplification.simplify(part, local, target_count=int(target))
                if len(tris):
                    part, local = compact_fragments(reduced, tris, int(target))
                else:
                    # Collapsing disconnected leaf cards can erase an entire slot.
                    sample = np.linspace(0, len(local) - 1, int(target), dtype=int)
                    ids, inverse = np.unique(local[sample], return_inverse=True)
                    part, local = part[ids], inverse.reshape(-1, 3)
            points.append(part)
            triangles.append(local + offset)
            assignments.append(np.full(len(local), slot, dtype=np.int32))
            offset += len(part)
        v, f = np.concatenate(points), np.concatenate(triangles)
        indices = np.concatenate(assignments)

    mesh = bpy.data.meshes.new("StudyMesh")
    for material in materials:
        mesh.materials.append(material)
    mesh.from_pydata(v.tolist(), [], f.tolist())
    if indices is not None:
        mesh.polygons.foreach_set("material_index", indices)
    mesh.validate()
    mesh.update()
    return mesh


def make_study(scene, folder, *, canopy=True):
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
    placements = add_canopy(collection, study) if canopy and collection and folder.name != "coarse" else {}
    limit = max(100, 350000 // max(1, len(assets)))
    for obj in [terrain, *assets]:
        mesh = obj.data
        if obj != terrain and len(mesh.polygons) > limit:
            mesh = simplify_plant(obj, limit)
            if mesh is None:
                continue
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

    return placements


def add_canopy(collection, study):
    """Tree children live on empty Geometry Nodes emitters, outside the base mesh."""
    owners = {o for o in collection.all_objects if not o.hide_render and o.type == "MESH"
              and not o.data.polygons and any(m.type == "NODES" and m.show_render for m in o.modifiers)}
    if not owners:
        return {}
    groups = {}
    graph = bpy.context.evaluated_depsgraph_get()
    for item in graph.object_instances:
        if not item.is_instance or not item.parent or item.parent.original not in owners:
            continue
        source = item.object.original
        if source.type != "MESH" or not item.object.data.polygons:
            continue
        # Blender Z-up -> glTF Y-up, including the rotation basis.
        pos, rot, scale = item.matrix_world.decompose()
        groups.setdefault(source, []).append((pos.x, pos.z, -pos.y, rot.x, rot.z, -rot.y,
                                              rot.w, scale.x, scale.z, scale.y))

    placements = {}
    for source, transforms in groups.items():
        # Reduce repeated leaf clusters more aggressively than major branches.
        target = max(48, min(1200, 1200000 // len(transforms)))
        if source.modifiers:
            # Make evaluated Geometry Nodes data and material references persistent
            # before switching scenes invalidates Blender's dependency graph.
            actual = bpy.data.meshes.new_from_object(source.evaluated_get(graph))
            source = bpy.data.objects.new("Branch source", actual)
        mesh = (simplify_plant(source, target) if len(source.data.polygons) > target
                else source.data.copy())
        if mesh is None:
            continue
        proxy = bpy.data.objects.new("Canopy", mesh)
        study.collection.objects.link(proxy)
        placements[proxy.name] = np.asarray(transforms, dtype="<f4")
        print("Canopy", proxy.name, len(mesh.polygons), "faces x", len(transforms), flush=True)
    return placements
