"""Seabed check shots: underwater along the gentle slope with the new patch reefs, and from above (Docs/shots/Seabed)."""
import os, sys
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
OUT = r"C:\SaltHorizon\Docs\shots\Seabed"
shots = [("seabed_under_slope.png", unreal.Vector(5900, 1400, -110), C.R(-10, 5)),
         ("seabed_under_reef.png", unreal.Vector(7600, -2600, -350), C.R(-18, -30)),
         ("seabed_under_shore.png", unreal.Vector(8200, 900, -220), C.R(-6, 180)),
         ("seabed_above.png", unreal.Vector(9000, -4500, 1800), C.R(-30, 140))]
_i = os.environ.get("SH_SHOT")
if _i is not None: shots = [shots[int(_i)]]
C.ShotRunner(C.shot_steps(shots, OUT, settle=240))
