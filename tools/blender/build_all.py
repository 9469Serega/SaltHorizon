"""Build every model in chunks (separate processes keep Blender memory bounded).
usage: python3 tools/blender/build_all.py [out_dir] [chunk]"""
import subprocess, sys, runpy
out = sys.argv[1] if len(sys.argv) > 1 else "assets/models"
chunk = int(sys.argv[2]) if len(sys.argv) > 2 else 8
if len(sys.argv) > 3:   # worker mode: build_all.py out chunk start
    start = int(sys.argv[3])
    sys.argv = ["make_models.py", out]
    g = runpy.run_path("tools/blender/make_models.py", run_name="lib")
    for b in g["BUILDERS"][start:start + chunk]:
        b()
    sys.exit(0)
sys.argv = ["make_models.py", out]
n = len(runpy.run_path("tools/blender/make_models.py", run_name="lib")["BUILDERS"])
for s in range(0, n, chunk):
    r = subprocess.run([sys.executable, __file__, out, str(chunk), str(s)], capture_output=True, text=True)
    bad = [l for l in (r.stdout + r.stderr).splitlines() if "Traceback" in l or "Error:" in l and "Draco" not in l and "MeshOptimizer" not in l]
    print("chunk", s, "rc", r.returncode, bad[:3], flush=True)
import glob, os
for mod in sorted(glob.glob("tools/blender/overrides/*.py")):
    r = subprocess.run([sys.executable, "tools/blender/build_one.py", mod, out], capture_output=True, text=True)
    bad = [l for l in (r.stdout + r.stderr).splitlines() if "Traceback" in l or "Error" in l and "Draco" not in l and "MeshOptimizer" not in l]
    print("override", os.path.basename(mod), "rc", r.returncode, bad[:3], flush=True)
# move embedded textures into the shared, deduplicated assets/models/tex/ folder
subprocess.run([sys.executable, "tools/blender/share_textures.py", out])
