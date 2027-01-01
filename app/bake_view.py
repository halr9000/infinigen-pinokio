"""Bake procedural base color on the export copy only."""
import json
import bpy


def bake(scene, folder):
    level = json.loads((folder/"settings.json").read_text())["quality"]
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
    vertex = sum(len(o.data.polygons) for o in objects) > 80000
    if vertex:
        for obj in objects:
            mesh = obj.data
            colors = mesh.color_attributes.new(name="Baked", type="BYTE_COLOR", domain="CORNER")
            mesh.color_attributes.active_color = colors
    else:
        image = bpy.data.images.new("Base color", size, size)
        for obj in objects:
            obj.data.uv_layers.new(name="Atlas", do_init=False)
            obj.data.uv_layers.active_index = len(obj.data.uv_layers)-1
            for mat in obj.data.materials:
                if mat:
                    mat.use_nodes = True
                    tree = mat.node_tree
                    node = tree.nodes.new("ShaderNodeTexImage")
                    node.image = image
                    tree.nodes.active = node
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
    material = bpy.data.materials.new("Baked surface")
    material.use_nodes = True
    tree = material.node_tree
    texture = tree.nodes.new("ShaderNodeTexImage")
    texture.image = image
    tree.links.new(texture.outputs[0], tree.nodes.get("Principled BSDF").inputs["Base Color"])
    for obj in objects:
        mesh = obj.data
        mesh.materials.clear()
        mesh.materials.append(material)
        for layer in list(mesh.uv_layers)[:-1]:
            mesh.uv_layers.remove(layer)
    return "EXPORT"
