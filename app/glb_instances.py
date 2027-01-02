"""Append Blender placement arrays to an exported single-buffer binary glTF."""
import json
import shutil
import struct

EXTENSION = "EXT_mesh_gpu_instancing"


def attach_instances(path, placements):
    # Keep the potentially large geometry buffer out of Python memory.
    tail = bytearray()
    with path.open("rb") as src:
        src.seek(12)
        length, kind = struct.unpack("<I4s", src.read(8))
        if kind != b"JSON":
            raise ValueError("Expected GLB JSON")
        doc = json.loads(src.read(length))
        size, kind = struct.unpack("<I4s", src.read(8))
        if kind != b"BIN\0" or len(doc["buffers"]) != 1:
            raise ValueError("Expected one GLB buffer")
        nodes = {n.get("name"): n for n in doc["nodes"] if "mesh" in n}
        for name, rows in placements.items():
            attrs = {}
            for semantic, data in (("TRANSLATION", rows[:, :3]), ("ROTATION", rows[:, 3:7]),
                                   ("SCALE", rows[:, 7:])):
                view = len(doc["bufferViews"])
                doc["bufferViews"].append(dict(buffer=0, byteOffset=size+len(tail), byteLength=data.nbytes))
                tail.extend(data.tobytes())
                attrs[semantic] = len(doc["accessors"])
                doc["accessors"].append(dict(bufferView=view, componentType=5126, count=len(data),
                                             type="VEC4" if semantic == "ROTATION" else "VEC3"))
            nodes[name].setdefault("extensions", {})[EXTENSION] = {"attributes": attrs}
        for key in ("extensionsUsed", "extensionsRequired"):
            if EXTENSION not in doc.setdefault(key, []):
                doc[key].append(EXTENSION)
        doc["buffers"][0]["byteLength"] = size + len(tail)
        meta = json.dumps(doc, separators=(",", ":")).encode()
        meta += b" " * (-len(meta) % 4)
        output = path.with_suffix(".instanced.glb")
        with output.open("wb") as dst:
            total = 28 + len(meta) + size + len(tail)
            dst.write(struct.pack("<4sIII4s", b"glTF", 2, total, len(meta), b"JSON"))
            dst.write(meta)
            dst.write(struct.pack("<I4s", size + len(tail), b"BIN\0"))
            shutil.copyfileobj(src, dst)
            dst.write(tail)
            if dst.tell() != total:
                raise ValueError("Invalid GLB buffer length")
    output.replace(path)
