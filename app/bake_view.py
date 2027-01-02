"""Bake procedural surfaces on the export copy only."""
import json
import bpy


def bake(scene, folder, notes=None):
    if notes is None:
        notes = []
    preview = folder.name == "coarse"
    level = "draft" if preview else json.loads((folder/"settings.json").read_text())["quality"]
    size = {"draft":512, "standard":1024, "fine":2048}[level]
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 1
    bpy.ops.object.select_all(action="DESELECT")
    objects = [o for o in bpy.context.view_layer.objects if o.type == "MESH"
               and not o.hide_render and o.visible_get() and o.data.materials]
    if not objects:
        raise ValueError("No materials to bake")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.convert(target="MESH")
    objects = list(bpy.context.selected_objects)
    # Avoid UV packing on large landscapes and populated scenes.
    vertex = preview or sum(len(o.data.polygons) for o in objects) > 80000
    materials = {m for obj in objects for m in obj.data.materials if m}
    if vertex:
        notes.append("Dense scene uses vertex colors without texture, cutout, bump or roughness maps. "
                     "Affected materials: " + ", ".join(sorted(m.name for m in materials)))
        for obj in objects:
            mesh = obj.data
            colors = mesh.color_attributes.new(name="Baked", type="BYTE_COLOR", domain="CORNER")
            mesh.color_attributes.active_color = colors
    else:
        image = bpy.data.images.new("Base color", size, size)
        targets = {}
        for mat in materials:
            mat.use_nodes = True
            tree = mat.node_tree
            node = tree.nodes.new("ShaderNodeTexImage")
            node.image = image
            tree.nodes.active = node
            targets[mat] = node
        for obj in objects:
            obj.data.uv_layers.new(name="Atlas", do_init=False)
            obj.data.uv_layers.active_index = len(obj.data.uv_layers)-1
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(island_margin=.002)
        bpy.ops.object.mode_set(mode="OBJECT")
    result = bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, margin=2,
                                 target="VERTEX_COLORS" if vertex else "IMAGE_TEXTURES")
    if "FINISHED" not in result:
        raise RuntimeError("Color bake failed")
    if vertex:
        for obj in objects:
            mesh = obj.data
            # The original shader used these UVs. Baked colors no longer need them.
            for layer in list(mesh.uv_layers):
                mesh.uv_layers.remove(layer)
            if obj.name.startswith("Landscape"):
                mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
        return "NONE"
    import numpy as np
    pixels = np.empty(size*size*4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    bpy.ops.object.bake(type="EMIT", margin=2, target="IMAGE_TEXTURES")
    emission = np.empty_like(pixels)
    image.pixels.foreach_get(emission)
    np.maximum(pixels, emission, out=pixels)
    image.pixels.foreach_set(pixels)
    image.update()
    maps = bake_maps(targets, size, notes)
    material = bpy.data.materials.new("Baked surface")
    material.use_nodes = True
    tree = material.node_tree
    texture = tree.nodes.new("ShaderNodeTexImage")
    texture.image = image
    shader = tree.nodes.get("Principled BSDF")
    tree.links.new(texture.outputs[0], shader.inputs["Base Color"])
    for channel, atlas in maps.items():
        node = tree.nodes.new("ShaderNodeTexImage")
        node.image = atlas
        color = node.outputs["Color"]
        if channel == "Normal":
            normal = tree.nodes.new("ShaderNodeNormalMap")
            tree.links.new(color, normal.inputs["Color"])
            color = normal.outputs["Normal"]
        elif channel == "Alpha":
            # Blender 4.2 exports a threshold node as glTF MASK. BLEND causes
            # overlapping leaf cards to sort incorrectly in the viewer.
            mask = tree.nodes.new("ShaderNodeMath")
            mask.operation = "GREATER_THAN"
            mask.inputs[1].default_value = 0.5
            tree.links.new(color, mask.inputs[0])
            color = mask.outputs[0]
        tree.links.new(color, shader.inputs[channel])
    for obj in objects:
        mesh = obj.data
        mesh.materials.clear()
        mesh.materials.append(material)
        for layer in list(mesh.uv_layers)[:-1]:
            mesh.uv_layers.remove(layer)
    return "EXPORT"


def bake_maps(targets, size, notes):
    """Capture data maps before replacing the export copy's source shaders."""
    maps = {}
    outputs = {}
    needs_alpha = False
    needs_normal = False
    for mat in targets:
        output = mat.node_tree.get_output_node("CYCLES")
        links = output.inputs["Surface"].links if output else []
        shader = links[0].from_node if links else None
        alpha = None
        if shader and shader.type == "BSDF_PRINCIPLED":
            needs_normal |= shader.inputs["Normal"].is_linked
            alpha = shader.inputs["Alpha"]
            if alpha.is_linked or alpha.default_value < 1:
                needs_alpha = True
                notes.append(f"{mat.name}: opacity approximated with a 50% cutout.")
        else:
            needs_normal = True
            notes.append(f"{mat.name}: complex shader approximated. Opacity assumed solid.")
        if output:
            outputs[mat] = (output, alpha)

    def capture(channel, kind):
        image = bpy.data.images.new(channel, size, size, alpha=False)
        image.colorspace_settings.name = "Non-Color"
        for mat, node in targets.items():
            node.image = image
            mat.node_tree.nodes.active = node
        try:
            result = bpy.ops.object.bake(type=kind, margin=3, target="IMAGE_TEXTURES")
            if "FINISHED" not in result:
                raise RuntimeError("bake cancelled")
        except RuntimeError as exc:
            notes.append(f"{channel} map unavailable for {', '.join(sorted(m.name for m in targets))}: {exc}")
            return
        maps[channel] = image

    capture("Roughness", "ROUGHNESS")
    if needs_normal:
        capture("Normal", "NORMAL")
    if needs_alpha:
        # Bake opacity last. This rewires only the isolated export worker's copy.
        for mat, (output, alpha) in outputs.items():
            tree = mat.node_tree
            emit = tree.nodes.new("ShaderNodeEmission")
            if alpha and alpha.is_linked:
                tree.links.new(alpha.links[0].from_socket, emit.inputs["Color"])
            else:
                value = alpha.default_value if alpha else 1.0
                emit.inputs["Color"].default_value = (value, value, value, 1)
            tree.links.new(emit.outputs[0], output.inputs["Surface"])
        capture("Alpha", "EMIT")
    return maps
