Override modules: each `*.py` here re-defines model builders with higher detail.
A module loads the base helpers with:

    import sys, runpy
    L = runpy.run_path("tools/blender/make_models.py", run_name="lib")
    globals().update({k: v for k, v in L.items() if not k.startswith("__")})

and must define `BUILDERS = [...]` (callables that each export one or more .glb
with the same names as the base builders). build_all.py runs base BUILDERS first,
then every override module's BUILDERS (sorted by filename), so overrides win.
Run one module alone: python3 tools/blender/build_one.py overrides/<file>.py [out_dir]
