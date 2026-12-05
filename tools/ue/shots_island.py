"""Gallery shots of L_IslandSlice. Prefix from file C:/SaltHorizon/Saved/shot_prefix.txt (default 'shot')."""
import sys, os
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import importlib, sh_common as C
importlib.reload(C)
pf = r"C:\SaltHorizon\Saved\shot_prefix.txt"
P = open(pf).read().strip() if os.path.exists(pf) else "shot"
K = 0.55
t = C.terrain_actor()
def gz(x, y, h):
    g = C.trace_z(x, y, [t])
    return max(g if g is not None else 0.0, 0.0) + h
shots = [
    ("_warmup.png", C.V(0, 0, 30000), C.R(-89, 0)),
    (f"{P}_top.png", C.V(0, 0, 30000), C.R(-89, 0)),
    (f"{P}_beach.png", C.V(8200 * K + 300, 400 * K, gz(8200 * K + 300, 400 * K, 180)), C.R(-7, 126)),
    (f"{P}_aerial.png", C.V(13500 * K, 9500 * K, 3600), C.R(-26, -145)),
    (f"{P}_underwater.png", C.V(11600 * K, 10000 * K, -200), C.R(4, -135)),
    (f"{P}_horizon.png", C.V(9000 * K, 2000 * K, 250), C.R(-1, 20)),
    (f"{P}_inland.png", C.V(0, -3000, gz(0, -3000, 170)), C.R(-4, 60)),
]
C.ShotRunner([(60, lambda: None)] + C.shot_steps(shots, r"C:\SaltHorizon\shots\t59", settle=90))
