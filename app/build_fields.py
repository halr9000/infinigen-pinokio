from importlib.util import find_spec
from pathlib import Path
import subprocess
import sys

src = Path(find_spec("infinigen").origin).parent / "terrain/source/cpu/elements"
target = Path(sys.prefix) / ("fields.dll" if sys.platform == "win32" else "fields.so")
subprocess.run([str(Path(find_spec("ziglang").origin).parent / ("zig.exe" if sys.platform == "win32" else "zig")), "c++", "-std=c++17", "-O2", "-fwrapv",
                "-shared", "-fPIC", "-I", str(src), "fields.cpp", "-o", str(target)],
               cwd=Path(__file__).parent, check=True)

