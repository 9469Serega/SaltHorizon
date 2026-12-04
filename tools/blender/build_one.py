"""Build the BUILDERS of one override module. usage: build_one.py overrides/x.py [out_dir] [name_filter...]"""
import sys, runpy, os
mod = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else "assets/models"
sys.argv = ["make_models.py", out]
g = runpy.run_path(os.path.join("tools/blender", mod) if not mod.startswith("tools/") else mod, run_name="lib")
for b in g["BUILDERS"]:
    b()
# move embedded textures into the shared, deduplicated <out>/tex/ folder
import subprocess
subprocess.run([sys.executable, "tools/blender/share_textures.py", out])
