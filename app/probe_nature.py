"""Build isolated Windows CPU terrain libraries for the Nature integration tests."""
import argparse
import ctypes as c
from importlib.util import find_spec
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

GROUPS = {
    "utils": "FastNoiseLite",
    "meshing": "utils uniform_mesher cube_spherical_mesher frontview_spherical_mesher",
    "sdf_from_mesh": "sdf_from_mesh",
    "surfaces": "sand sandstone chunkyrock cobble_stone cracked_ground dirt ice mountain mud snow soil stone",
    "elements": "waterbody atmosphere ground landtiles mountains upsidedown_mountains voronoi_rocks warped_rocks",
    "soil_machine": "SoilMachine",
}
ROOT = Path(sys.prefix) / "nature-probe/cpu"


def prepare(src, name):
    code = (src / (name + ".cpp")).read_text()
    if src.name == "elements":
        header = (src / "header.h").read_text().replace('#include "core.cpp"', (src / "core.cpp").read_text())
        code = code.replace('#include "header.h"', header)
    # Zig builds serially. The mesher uses OpenMP pragmas but no runtime calls.
    if src.name == "meshing":
        code = code.replace('#include "visibility_test.cpp"', (src / "visibility_test.cpp").read_text())
        code = code.replace('#include "utils.cpp"', (src / "utils.cpp").read_text())
        code = code.replace("#include <omp.h>", "")
    exports = []
    def export(match):
        exports.append(match[1])
        return "__declspec(dllexport) " + match[0]
    parts = code.split('extern "C" {')
    for i in range(1, len(parts)):
        body, end, rest = parts[i].partition("\n}")
        body = re.sub(r"(?m)^[ \t]*(?:void|int) (\w+)\(", export, body)
        parts[i] = body + end + rest
    if not exports:
        raise ValueError(f"No C exports for {name}")
    return 'extern "C" {'.join(parts), exports


def build_marching_cubes(zig, source, work):
    import numpy
    import sysconfig

    pyx = source / "marching_cubes/_marching_cubes_lewiner_cy.pyx"
    unit = Path(work) / "mc.c"
    dll = Path(work) / "marching_cubes.dll"
    py_lib = Path(sys.base_prefix) / "libs" / f"python{sys.version_info.major}{sys.version_info.minor}.lib"
    subprocess.run([sys.executable, "-m", "cython", "-3", "--module-name",
                    "infinigen.terrain.marching_cubes", str(pyx), "-o", str(unit)], check=True)
    subprocess.run([str(zig), "cc", "-DMS_WIN64", "-O2", "-shared",
                    "-I", sysconfig.get_path("include"), "-I", numpy.get_include(),
                    str(unit), str(py_lib), "-o", str(dll)], cwd=work, check=True)
    target = ROOT.parent / "marching_cubes.pyd"
    shutil.copyfile(dll, target)
    subprocess.run([sys.executable, "-c", "import marching_cubes as mc; print(mc.LutProvider)"],
                   cwd=target.parent, check=True)


def build(groups, glm):
    if sys.platform != "win32":
        raise SystemExit("This probe targets Windows")
    base = Path(find_spec("infinigen").origin).parent / "terrain/source/cpu"
    zig = Path(find_spec("ziglang").origin).parent / "zig.exe"
    with TemporaryDirectory() as work:
        ROOT.mkdir(parents=True, exist_ok=True)
        if "meshing" in groups:
            build_marching_cubes(zig, base.parent.parent, work)
        for group in groups:
            src = base / group
            out = ROOT / group
            out.mkdir(parents=True, exist_ok=True)
            flags = []
            if group == "soil_machine":
                if not glm or not (glm / "glm/glm.hpp").exists():
                    raise SystemExit("Pass --glm PATH to the pinned GLM checkout")
                flags = ["-I", str(glm.resolve())]
            for name in GROUPS[group].split():
                code, exports = prepare(src, name)
                unit = Path(work) / (name + ".cpp")
                unit.write_text(code)
                dll = out / (name + ".dll")
                subprocess.run([str(zig), "c++", "-std=c++17", "-D_USE_MATH_DEFINES", "-O2", "-fwrapv", "-shared",
                                "-I", str(src), *flags, str(unit), "-o", str(dll)], cwd=work, check=True)
                lib = c.CDLL(str(dll))
                for symbol in exports:
                    getattr(lib, symbol)
                if group == "elements" and lib.get_version() != 1:
                    raise ValueError(f"Unexpected version for {name}")
                if name == "waterbody":
                    check_water(lib)
                print(group, name, "OK", len(exports), flush=True)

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
    parser = argparse.ArgumentParser()
    parser.add_argument("--glm", type=Path)
    parser.add_argument("--groups", nargs="+", choices=GROUPS)
    args = parser.parse_args()
    build(args.groups or [g for g in GROUPS if g != "soil_machine" or args.glm], args.glm)
