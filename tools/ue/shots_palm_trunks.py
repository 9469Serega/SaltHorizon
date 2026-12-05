"""T73 check: editor viewport shots of the palm grove behind the start beach. Output Docs/shots/Palms/*.png"""
import sys; sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
OUT = r"C:\SaltHorizon\Docs\shots\Palms"
C.ShotRunner(C.shot_steps([("trunks_grove.png", C.V(4284, 420, 190), C.R(4, -90)),
                           ("trunks_close.png", C.V(4284, 120, 160), C.R(8, -95))], OUT))
