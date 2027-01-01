"""Read Cycles data passes without adding OpenEXR bindings to the GPU environment."""
from pathlib import Path

import numpy as np


def configure(scene, output):
    import bpy

    layer = bpy.context.view_layer
    layer.use_pass_z = layer.use_pass_normal = layer.use_pass_object_index = True
    labels = {}
    for obj in sorted(scene.objects, key=lambda x: x.name):
        if obj.type in {"MESH", "CURVE", "SURFACE", "META", "FONT", "CURVES", "POINTCLOUD"} and not obj.hide_render:
            index = len(labels)+1
            if index > 32767:
                raise ValueError("Cycles object labels support at most 32767 objects")
            obj.pass_index = index
            labels[index] = obj.name
    scene.use_nodes = True
    scene.render.use_compositing = True
    tree = scene.node_tree
    tree.nodes.clear()
    source = tree.nodes.new("CompositorNodeRLayers")
    source.layer = layer.name
    combined = tree.nodes.new("CompositorNodeComposite")
    tree.links.new(source.outputs["Image"], combined.inputs["Image"])
    for name in ("Depth","Normal","IndexOB"):
        node = tree.nodes.new("CompositorNodeOutputFile")
        node.base_path = str(output.resolve())
        node.format.file_format = "OPEN_EXR"
        node.format.color_depth = "32"
        node.format.color_mode = "RGB"
        node.file_slots[0].path = name
        tree.links.new(source.outputs[name],node.inputs[0])
    return labels


def read_pass(output, name, shape):
    import bpy

    path, = output.glob(name+"*.exr")
    image = bpy.data.images.load(str(path.resolve()),check_existing=False)
    try:
        image.colorspace_settings.name = "Non-Color"
        if tuple(image.size) != shape[::-1]:
            raise ValueError(f"Pass size mismatch: {name}")
        pixels = np.empty(len(image.pixels),dtype=np.float32)
        image.pixels.foreach_get(pixels)
        pixels = pixels.reshape(*shape,-1)[::-1]
        data = pixels[:,:,:3] if name=="Normal" else pixels[:,:,0]
        return data.copy()
    finally:
        bpy.data.images.remove(image)
        path.unlink()


def camera_flow(previous, current, depth, next_depth, ids, next_ids):
    """Static scene reprojection. Bound working memory to a strip of scanlines."""
    h,w = depth.shape
    p = np.array(previous["projection"])
    q = np.array(current["projection"])
    transform = np.linalg.inv(current["camera_to_world"]) @ previous["camera_to_world"]
    flow = np.zeros((h,w,2),dtype=np.float32)
    valid = np.zeros((h,w),dtype=bool)
    for start in range(0,h,128):
        y,x = np.nonzero(depth[start:start+128])
        y += start
        z = depth[y,x]
        scale = z if p[3,2] else 1
        a = ((x+.5)*2/w-1)*scale/p[0,0]
        b = (1-(y+.5)*2/h)*scale/p[1,1]
        xyz = transform[:3,:3] @ np.stack((a,b,-z)) + transform[:3,3:4]
        distance = -xyz[2]
        divisor = np.maximum(distance,1e-8) if q[3,2] else 1
        u = (1+xyz[0]*q[0,0]/divisor)*w/2
        v = (1-xyz[1]*q[1,1]/divisor)*h/2
        inside = (distance>0)&(u>=0)&(u<w)&(v>=0)&(v<h)
        i,j = v[inside].astype(int),u[inside].astype(int)
        visible = (next_depth[i,j]>0)&(next_ids[i,j]==ids[y[inside],x[inside]])
        visible &= np.isclose(distance[inside],next_depth[i,j],rtol=.005,atol=.001)
        inside[inside] = visible
        valid[y,x] = inside
        flow[y[inside],x[inside],0] = (u-x-.5)[inside]
        flow[y[inside],x[inside],1] = (v-y-.5)[inside]
    return flow,valid


def collect(output, record, shot, labels, far, previous):
    shape = shot["height"], shot["width"]
    depth = read_pass(output,"Depth",shape)
    normal = read_pass(output,"Normal",shape)
    ids = read_pass(output,"IndexOB",shape)
    valid = np.isfinite(depth) & (depth>0) & (depth<min(far,1e10))
    depth[~valid] = 0
    normal[~valid] = 0
    ids[~valid] = 0
    if not np.isfinite(normal).all() or not np.isin(np.unique(ids),[0,*labels]).all():
        raise ValueError("Invalid normal or unknown object label")
    record["passes"] = Path(record["file"]).stem+".npz"
    np.savez_compressed(output/record["passes"], depth=depth, normal=normal,
                        object_id=ids.astype(np.uint16), valid=valid)
    if previous:
        with np.load(output/previous["passes"]) as prior:
            flow,mask = camera_flow(previous, record, prior["depth"], depth, prior["object_id"], ids)
        previous["flow"] = Path(previous["file"]).stem+"-flow.npz"
        np.savez_compressed(output/previous["flow"], flow=flow, valid=mask)
