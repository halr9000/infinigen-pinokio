"""Developer probe for issue #1. Build only the CPU elements, outside site-packages."""
import ctypes as c
from importlib.util import find_spec
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def build():
    if sys.platform != "win32":
        raise SystemExit("This probe targets Windows")
    src = Path(find_spec("infinigen").origin).parent / "terrain/source/cpu/elements"
    zig = Path(find_spec("ziglang").origin).parent / "zig.exe"
    out = Path(sys.prefix) / "nature-probe/cpu/elements"
    out.mkdir(parents=True, exist_ok=True)
    header = (src / "header.h").read_text().replace('#include "core.cpp"', (src / "core.cpp").read_text())
    with TemporaryDirectory() as work:
        for name in ("waterbody", "atmosphere", "ground", "landtiles", "mountains",
                     "upsidedown_mountains", "voronoi_rocks", "warped_rocks"):
            code = (src / (name + ".cpp")).read_text().replace('#include "header.h"', header)
            for signature in ("void init(", "void call(", "void cleanup(", "int get_version("):
                if code.count(signature) != 1:
                    raise ValueError(f"Unexpected upstream ABI for {name} at {signature}")
                code = code.replace(signature, "__declspec(dllexport) " + signature)
            unit = Path(work) / (name + ".cpp")
            unit.write_text(code)
            dll = out / (name + ".dll")
            subprocess.run([str(zig), "c++", "-std=c++17", "-O2", "-fwrapv", "-shared",
                            "-I", str(src), str(unit), "-o", str(dll)], cwd=work, check=True)
            lib = c.CDLL(str(dll))
            for symbol in ("init", "call", "cleanup", "get_version"):
                getattr(lib, symbol)
            if lib.get_version() != 1:
                raise ValueError(f"Unexpected version for {name}")
            if name == "waterbody":
                check_water(lib)
            print(name, "OK", flush=True)


def check_water(lib):
    # A flat surface at z=2 should return signed distances above and below it.
    fp = c.POINTER(c.c_float)
    lib.init.argtypes = [c.c_int, c.c_int] + [c.c_size_t, c.POINTER(c.c_int), c.c_size_t, fp] * 3
    lib.call.argtypes = [c.c_size_t, fp, fp, fp]
    lib.init.restype = lib.call.restype = lib.cleanup.restype = None
    params = (c.c_float * 2)(2, -1)
    points = (c.c_float * 9)(0, 0, -1, 0, 0, 2, 0, 0, 6)
    result, aux = (c.c_float * 3)(), (c.c_float * 3)()
    lib.init(0, 0, 0, None, 2, params, *([0, None] * 4))
    try:
        lib.call(3, points, result, aux)
        if list(result) != [-3, 0, 4]:
            raise ValueError(list(result))
    finally:
        lib.cleanup()


if __name__ == "__main__":
    build()
