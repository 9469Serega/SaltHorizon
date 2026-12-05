"""T63: action/UI sounds for Salt Horizon. Reuses the synth functions of tools/make_sounds.py
(loaded by AST, without running its top-level generation) with a numpy stand-in for scipy.signal.
Output: SourceArt/Audio/T63/SFX_*.wav (mono 16-bit 22.05 kHz)."""
import ast, os, sys, types
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import np_signal
scipy = types.ModuleType("scipy"); scipy.signal = np_signal
sys.modules["scipy"] = scipy; sys.modules["scipy.signal"] = np_signal

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(ROOT, "SourceArt", "Audio", "T63")
os.makedirs(OUT, exist_ok=True)

src = open(os.path.join(ROOT, "tools", "make_sounds.py"), encoding="utf-8").read()
tree = ast.parse(src)
keep = []
for node in tree.body:
    if isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef)):
        keep.append(node)
    elif isinstance(node, ast.Assign) and all(isinstance(t, ast.Name) and t.id in ("SR", "NYQ", "LIB", "rng") for t in node.targets):
        keep.append(node)
G = {"__name__": "make_sounds_lib", "OUT": OUT, "os": os}
exec(compile(ast.Module(body=keep, type_ignores=[]), "make_sounds.py", "exec"), G)
G["OUT"] = OUT  # save() writes to the module-level OUT
for k in ("R", "N", "T", "pk", "ev", "BP", "HP", "LP", "grains", "gran_am", "thump", "oneshot", "place", "kalimba",
          "verb", "room_ir", "bubble", "tvf", "strike", "SR"):
    globals()[k] = G[k]

def save(name, x):
    G["save"](name, x, gain=0.89)
    print("wrote", name)


# ---------------------------------------------------------------- new sounds
def item_pickup(seed):
    """Grab: hand rustle + small soft knock of the item against the palm."""
    rng = R(seed); n = N(0.32)
    rustle = BP(rng.standard_normal(n), 900, 7000) * ev(n, 0.0, 0.02, 0.05) * gran_am(n, rng, 900, 180, 0.25)
    knock = strike(n, [(0.06, 1.0)], [(310, 0.03, 1.0), (720, 0.02, 0.5), (1500, 0.01, 0.25)], 0.15, rng, 2500, 0.004)
    x = 0.7 * pk(rustle) + pk(knock) + 0.35 * thump(n, 0.06, 95, 0.03, rng)
    return oneshot(LP(x, 8000), hp=70, fo=0.05)

def ui_click(seed, f):
    rng = R(seed); n = N(0.16)
    x = kalimba(f, 0.16, rng)
    x = x + 0.25 * pk(HP(rng.standard_normal(n), 3000) * ev(n, 0.0, 0.0003, 0.004))
    return oneshot(x, hp=120, fo=0.05)

def ui_close():
    rng = R(1650); n = N(0.25); tm = np.arange(n) / SR
    fc = 3200 * (1100 / 3200) ** np.clip(tm / 0.08, 0, 1)
    swish = tvf(rng.standard_normal(n), 'bp', fc, 1.5) * ev(n, 0.0, 0.02, 0.05)
    t1 = np.maximum(tm - 0.02, 0)
    tok = np.sin(2 * np.pi * 220.0 * t1) * np.exp(-t1 / 0.07) * (tm > 0.02) * (1 - np.exp(-t1 / 0.002))
    return oneshot(0.35 * pk(swish) + pk(tok), hp=60, fo=0.05)

def craft_done():
    """Two quick knocks (tying/hammering) and a soft two-note chime."""
    rng = R(1660); n = N(1.0); x = np.zeros(n)
    place(x, G["hammer_build"](1661, False) * 0.8, 0, False)
    place(x, G["hammer_build"](1662, True) * 0.7, N(0.16), False)
    ch = np.zeros(N(0.9))
    place(ch, kalimba(523.25, 0.9, rng) * 0.6, 0, False)
    place(ch, kalimba(783.99, 0.75, rng) * 0.5, N(0.09), False)
    place(x, verb(ch, room_ir(0.7, rng, 4000, 0.01), 0.2)[:N(0.6)], N(0.34), False)
    return oneshot(x, hp=60, fo=0.2)

def build_place(seed):
    rng = R(seed); n = N(0.5); x = np.zeros(n)
    place(x, G["step_wood"](seed) * 1.0, 0, False)
    place(x, G["hammer_build"](seed + 1, False) * 0.6, N(0.12), False)
    return oneshot(x, hp=50, fo=0.08)


for i in range(1, 4):
    save("SFX_Step_Grass_%02d" % i, G["step_grass"](1200 + i))
    save("SFX_Step_Wood_%02d" % i, G["step_wood"](1400 + i))
    save("SFX_Step_Rock_%02d" % i, G["step_rock"](1300 + i))
    save("SFX_Item_Pickup_%02d" % i, item_pickup(1630 + i))
for i in range(1, 3):
    save("SFX_Chop_Wood_%02d" % i, G["chop_wood"](1700 + i))
    save("SFX_Hit_Stone_%02d" % i, G["hit_stone"](1710 + i))
    save("SFX_Build_Place_%02d" % i, build_place(1740 + 2 * i))
save("SFX_Eat_Crunch", G["eat_crunch"]())
save("SFX_Drink_Gulp", G["drink_gulp"]())
save("SFX_Harvest_Leaves", G["harvest_leaves"]())
save("SFX_Dive_Under", G["dive_splash"]())
save("SFX_Surface_Gasp", G["surface_gasp"]())
save("SFX_Craft_Done", craft_done())
save("SFX_UI_Open", G["menu_open"]())
save("SFX_UI_Close", ui_close())
save("SFX_UI_Notify", G["notify"]())
save("SFX_UI_Click_01", ui_click(1641, 880.0))
save("SFX_UI_Click_02", ui_click(1642, 1046.5))
print("T63 SFX done ->", OUT)
