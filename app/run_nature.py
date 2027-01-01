"""Windows worker for Princeton Nature. Run in its own process."""
import ctypes
from concurrent.futures import ThreadPoolExecutor, wait
import os
from pathlib import Path
import re
import shutil
import sys
from importlib import import_module
from importlib.util import module_from_spec, spec_from_file_location
from types import SimpleNamespace

from probe_nature import ROOT, GROUPS


def link_asset(source, destination):
    """Use a real copy when Windows does not grant symlink privileges."""
    directory = Path(source).is_dir()
    try:
        os.symlink(source, destination, target_is_directory=directory)
    except OSError as exc:
        if getattr(exc, "winerror", None) != 1314:
            raise
        if directory:
            shutil.copytree(source, destination)
        else:
            shutil.copy2(source, destination)


class TilePath(type(Path())):
    """Keep filesystem methods while using the separator expected by landtiles."""

    def __str__(self):
        return super().__str__().replace("\\", "/")


# The Windows Zig build ignores OpenMP. Only split verified pointwise loops.
# Strides are float counts per sample in the pinned CPU headers. Zero means
# shared read-only parameters. Never split stateful meshing or erosion calls.
_STRIDES = {
    "elements": {"ground": (3, 1, 1), "landtiles": (3, 1, 3),
                 "mountains": (3, 1), "voronoi_rocks": (3, 1, 2),
                 "warped_rocks": (3, 1, 1)},
    "surfaces": {"sand": (3, 3, 0, 0, 0, 0, 3),
                 "sandstone": (3, 3, 0, 0, 0, 0, 3)},
}
_WORKERS = min(6, os.cpu_count() or 1)
_POOL = ThreadPoolExecutor(max_workers=_WORKERS)


class PointKernel:
    """Keep ctypes registration on the native function and join before returning."""

    def __init__(self, native, strides):
        self.native = native
        self.strides = strides

    argtypes = property(lambda self: self.native.argtypes,
                        lambda self, value: setattr(self.native, "argtypes", value))
    restype = property(lambda self: self.native.restype,
                       lambda self, value: setattr(self.native, "restype", value))

    def __call__(self, count, *args):
        if count < 32768 or _WORKERS == 1 or len(args) != len(self.strides):
            return self.native(count, *args)
        block = (count + _WORKERS - 1) // _WORKERS

        def run(start):
            chunk = [
                ctypes.cast(ctypes.addressof(ptr.contents) + start * stride * ctypes.sizeof(ctypes.c_float),
                            type(ptr)) if stride and ptr else ptr
                for ptr, stride in zip(args, self.strides)
            ]
            self.native(min(block, count - start), *chunk)

        tasks = []
        try:
            for offset in range(0, count, block):
                tasks.append(_POOL.submit(run, offset))
        finally:
            # The caller owns the buffers, even when a worker raises.
            wait(tasks)
        for task in tasks:
            task.result()


def load_cpu(path, mode=0):
    path = Path(path)
    group, name = path.parent.name, path.stem
    if path.parent.parent.name != "cpu" or group not in GROUPS:
        raise ValueError(f"Expected a CPU terrain library, got {path}")
    # Each element instance keeps native pointers to its own parameter arrays.
    # Windows caches modules by path, so a second instance needs a distinct file.
    base = re.sub(r"_\d+$", "", name) if group == "elements" else name
    if base not in GROUPS[group].split():
        raise ValueError(f"Unknown {group} library {name}")
    dll = ROOT / group / (name + ".dll")
    if name != base:
        shutil.copyfile(dll.with_name(base + ".dll"), dll)
    lib = ctypes.CDLL(str(dll), mode=mode)
    strides = _STRIDES.get(group, {}).get(base)
    if strides and os.environ.get("NATURE_SERIAL") != "1":
        lib.call = PointKernel(lib.call, strides)
    return lib


def main():
    os.environ["OPENCV_IO_ENABLE_OPENEXR"] = "1"
    sys.path.append(str(ROOT.parent / "site"))
    import numpy as np
    name = "infinigen.terrain.marching_cubes"
    spec = spec_from_file_location(name, ROOT.parent / "marching_cubes.pyd")
    module = module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    from infinigen_examples import generate_nature
    from infinigen.terrain.utils import ctype_util
    from infinigen.core import tagging
    from infinigen.terrain.elements import landtiles

    # Only adapt links made by this pipeline. Leave Python's os module alone.
    tasks = import_module("infinigen.core.execute_tasks")
    tasks.os = SimpleNamespace(**{**vars(os), "symlink": link_asset})

    # The upstream preset lookup splits str(folder) on forward slashes.
    assets_to_data = landtiles.assets_to_data

    def tile_data(folder, *args, **kwargs):
        return assets_to_data(TilePath(folder), *args, **kwargs)

    landtiles.assets_to_data = tile_data
    ctype_util.CDLL = load_cpu
    read = tagging.surface.read_attr_data

    def read_tags(obj, name, *args, **kwargs):
        data = read(obj, name, *args, **kwargs)
        return data.astype(np.int64, copy=False) if name == tagging.COMBINED_ATTR_NAME else data

    tagging.surface.read_attr_data = read_tags
    if os.environ.get("NATURE_CPU_RENDER") == "1":
        configure_devices = generate_nature.init.configure_cycles_devices

        def cpu_devices(use_gpu=True):
            configure_devices(False)
            generate_nature.bpy.context.scene.cycles.denoiser = "OPENIMAGEDENOISE"

        generate_nature.init.configure_cycles_devices = cpu_devices

    args = generate_nature.init.parse_args_blender(generate_nature.get_parser())
    generate_nature.main(args)


if __name__ == "__main__":
    main()
