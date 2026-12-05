"""T75 check: editor viewport shots of the beach crest and palm grove. Output Docs/shots/Coastal/*.png"""
import sys; sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
OUT = r"C:\SaltHorizon\Docs\shots\Coastal"
C.ShotRunner(C.shot_steps([("coastal_beach.png", C.V(4700, 900, 260), C.R(-10, -120)),
                           ("coastal_grove.png", C.V(4284, 420, 190), C.R(2, -90))], OUT, settle=400))
