"""Studio adapter for the original Princeton Nature recipes."""
import re

from probe_nature import GROUPS, ROOT

RECIPES = {"nature_desert": "desert", "nature_forest": "forest"}
DETAILS = ("light", "full", "terrain")
SETUP = "Installing Nature"
COARSE = "Building landscape"
FINE = "Populating and refining"

EVENTS = {
    "creating Mountain": "Generating mountains",
    "creating MultiMountains": "Generating mountains",
    "Running erosion": "Simulating erosion",
    "Running snowfall": "Simulating snowfall",
    "[meshing OpaqueTerrain]": "Meshing terrain",
    "[trees]": "Growing trees",
    "[bushes]": "Growing bushes",
    "[cactus]": "Growing cacti",
    "[pose_cameras]": "Finding a viewpoint",
    "Searching for camera viewpoints": "Finding a viewpoint",
    "Populating ": "Placing assets",
    "[Create terrain]": "Building terrain",
    "frontview_mesher": "Refining foreground",
    "background_mesher": "Refining background",
    "[Writing output blendfile]": "Saving Blender scene",
}


def label(stage, tail):
    # A long progress bar can push the start of a stage out of the log tail.
    recent = tail.rsplit("--- ", 1)[-1]
    token = max(EVENTS, key=recent.rfind)
    if token not in recent:
        return stage
    text = EVENTS[token]
    counts = re.findall(r"(\d+)/(\d+) \[", recent[recent.rfind(token):])
    if counts and counts[-1][0] != counts[-1][1]:
        text += " · " + "/".join(counts[-1])
    return text


def ready():
    return ((ROOT.parent / "marching_cubes.pyd").is_file()
            and (ROOT.parent / "site/landlab/__init__.py").is_file()
            and all((ROOT / group / (name + ".dll")).is_file()
                    for group, names in GROUPS.items() for name in names.split()))


def stages(settings):
    budgets = {} if ready() else {SETUP: 240}
    # Starting estimates only. Studio replaces them with comparable local timings.
    forest = settings["generator"] == "nature_forest"
    coarse, population = {
        "terrain": (115, 0),
        "light": (185, 160) if forest else (115, 20),
        "full": (840, 540) if forest else (620, 260),
    }[settings["detail"]]
    budgets[COARSE] = coarse
    budgets[FINE] = population + {"draft": 30, "standard": 150, "fine": 520}[settings["quality"]]
    return budgets


def recipe(folder, settings, size):
    biome = RECIPES[settings["generator"]]
    detail = settings["detail"]
    aspect = settings["aspect"]
    width = size * 9 // 16 if aspect == "9:16" else size
    height = size * 9 // 16 if aspect == "16:9" else size
    args = ["run_nature.py", "--seed", str(settings["seed"]), "-g", biome + ".gin", "simple.gin"]
    overrides = [f"execute_tasks.generate_resolution=({width},{height})"]
    if detail != "full":
        args.append("no_assets.gin")
        if detail == "light":
            if biome == "forest":
                overrides.extend(["compose_nature.trees_chance=1.0", "compose_nature.tree_density=0.075",
                                  'camera.camera_pose_proposal.altitude=("uniform",2,5)', "compose_nature.max_tree_species=1"])
            else:
                overrides.extend(["compose_nature.cactus_chance=1.0", "compose_nature.cactus_density=0.003",
                                  "compose_nature.max_cactus_species=3"])
    if not settings["leaves"]:
        overrides.append("compose_nature.leaf_particles_chance=0.0")
    coarse = str(folder / "coarse")
    return {
        SETUP: ["install_nature.py"],
        COARSE: [*args, "--task", "coarse", "--output_folder", coarse, "-p", *overrides],
        FINE: [*args, "--task", "populate", "fine_terrain", "--input_folder", coarse,
               "--output_folder", str(folder), "-p", *overrides],
    }
