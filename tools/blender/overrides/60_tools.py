import sys, runpy, math, random
L = runpy.run_path("tools/blender/make_models.py", run_name="lib")
globals().update({k: v for k, v in L.items() if not k.startswith("__")})

def BASALT(): return mat("basalt", "stone", (0.30, 0.30, 0.29), 0.75, seed=91)
def FLINT(): return mat("flint2", "stone", (0.24, 0.23, 0.22), 0.45, seed=92)

def _axe_head(length, width_butt, width_edge, thick, m, seed):
    """Polished/ground stone celt: thick rounded butt, wedge taper to a curved cutting edge along +Z."""
    o = sphere(1.0, (0, 0, 0), (1, 1, 1), m, ico=4, smooth=True)
    rnd = random.Random(seed)
    for v in o.data.vertices:
        x, y, z = v.co
        t = (z + 1) * 0.5                      # 0 = butt, 1 = cutting edge
        w = width_butt + (width_edge - width_butt) * t ** 0.8
        th = thick * (1.0 - 0.93 * t ** 1.6)  # wedge: thick butt, thin edge
        v.co = (x * th * 0.5, y * w * 0.5, (z * 0.5) * length)
        # flatten the cutting edge into a gentle arc
        if t > 0.85:
            v.co.z = min(v.co.z, length * 0.5 - (v.co.y / (width_edge * 0.5)) ** 2 * 0.018)
    _displace(o, 0.0025, 30.0, seed=seed, along_normal=True)
    return o

def m_axe():
    reset()
    wood = WOOD(3); stone = BASALT(); cord = FLAT("cord", (0.55, 0.45, 0.28), 0.9)
    _handle(-0.1, 0.55, 0.022, wood, 11)
    hd = _axe_head(0.17, 0.05, 0.085, 0.05, stone, 12)
    hd.location = (0, 0.47, 0.06); hd.rotation_euler = (0.12, 0, 0)
    _lashing(0.47, 0.03, 7, cord, pitch=0.009)
    for k in range(3): torus(0.032, 0.006, (0, 0.455 + k * 0.012, 0.025), (0.9, 0, 0), cord, maj=10, mn=4)
    everything_joined("axe"); export("axe")

def m_hammer():
    reset()
    _handle(-0.08, 0.42, 0.02, WOOD(3), 21)
    cord = FLAT("cord", (0.55, 0.45, 0.28), 0.9)
    hd = sphere(1.0, (0, 0, 0), (0.036, 0.042, 0.062), BASALT(), ico=4, smooth=True)
    _displace(hd, 0.004, 8.0, seed=22, along_normal=True)
    hd.location = (0, 0.37, 0.045)
    _lashing(0.37, 0.026, 7, cord, pitch=0.009)
    for k in range(3): torus(0.04, 0.006, (0, 0.355 + k * 0.014, 0.03), (0.0, 0, 0), cord, maj=12, mn=4)
    everything_joined("hammer"); export("hammer")

BUILDERS = [m_axe, m_hammer]
