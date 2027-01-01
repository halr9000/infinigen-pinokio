"""Optional setup for the Windows Nature worker. Run with the Studio Python."""
from pathlib import Path
import subprocess
import sys

from probe_nature import GROUPS, ROOT, build

# Submodule revision from Princeton commit 3a33ea7191a9cece395eb572ee6136643b3c2a80.
GLM = "cc98465e3508535ba8c7f6208df934c156a018dc"


def setup():
    if sys.platform != "win32" or sys.prefix == sys.base_prefix or sys.version_info[:2] != (3, 11):
        raise SystemExit("Use the Studio Python 3.11 virtual environment on Windows")
    work = ROOT.parent
    work.mkdir(parents=True, exist_ok=True)
    glm = work / "glm"
    if not (glm / ".git").exists():
        subprocess.run(["git", "init", str(glm)], check=True)
    if subprocess.run(["git", "cat-file", "-e", GLM], cwd=glm, stderr=subprocess.DEVNULL).returncode:
        subprocess.run(["git", "fetch", "--depth", "1", "https://github.com/g-truc/glm.git", GLM],
                       cwd=glm, check=True)
    subprocess.run(["git", "checkout", "--detach", GLM], cwd=glm, check=True)
    subprocess.run(["uv", "pip", "install", "--python", sys.executable,
                    "--target", str(work / "site"), "--only-binary", ":all:",
                    "landlab==2.11.0", "numpy==1.26.4"], check=True)
    build(GROUPS, glm)


if __name__ == "__main__":
    setup()
