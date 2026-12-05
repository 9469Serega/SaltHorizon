"""T60: shrink the home island (XY x ISLAND_K around origin) and the 5 distant atolls (x ATOLL_K),
move every prop with it and re-ground everything onto the new terrain (also fixes floating props, T59).
Run: tools/ue/run_editor.sh build_t60_smaller_islands.py t60 [/Game/SaltHorizon/Maps/L_MainMenu]"""
import sys, math
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import importlib, sh_common as C
importlib.reload(C)
import unreal

ISLAND_K = 0.55
ATOLL_K = 0.25
RADIUS = 26000.0  # cm: everything of the home island lives inside
SKIP_CLASSES = {"WaterZone", "WaterBodyOcean", "SHOceanLevel", "SHDebrisSpawner", "DirectionalLight", "SkyLight",
                "SkyAtmosphere", "VolumetricCloud", "ExponentialHeightFog", "PostProcessVolume", "LevelSequenceActor",
                "WorldSettings", "Brush", "DefaultPhysicsVolume"}
SKIP_LABELS = ("OceanSeabed_Far", "NightSkyStars", "T55_Atoll", "Archipelago_Atoll", "MoonLight", "Sun")
GROUP_WRECK = "T41_Wreck_"

terr = C.terrain_actor()
assert terr, "no IslandSlice_Terrain"
mapname = C.world().get_name()
actors = C.actor_sub.get_all_level_actors()


def ground(x, y):
    return C.trace_z(x, y, [terr])


def min_ground(o, e, k=0.45):
    pts = [(o.x, o.y)] + [(o.x + sx * e.x * k, o.y + sy * e.y * k) for sx in (-1, 1) for sy in (-1, 1)]
    zs = [ground(x, y) for x, y in pts]
    zs = [z for z in zs if z is not None]
    return min(zs) if zs else None


def sink_for(lbl, height):
    if "Rock" in lbl or "RockCoastal" in lbl:
        return min(30.0, 0.18 * height)
    if "Driftwood" in lbl:
        return 6.0
    if any(k in lbl for k in ("Coral", "Sponge", "Urchin")):
        return 6.0
    if any(k in lbl for k in ("Shell", "Starfish", "Pebbles", "Pickup")):
        return 1.5
    return 4.0  # plants: pivot/bottom slightly into the ground


# 1) record old ground for every movable actor (before scaling the terrain)
movable = []
wreck = []
for a in actors:
    cn = a.get_class().get_name()
    lbl = a.get_actor_label()
    if a == terr or cn in SKIP_CLASSES or lbl.startswith(SKIP_LABELS):
        continue
    loc = a.get_actor_location()
    if math.hypot(loc.x, loc.y) > RADIUS:
        continue
    if lbl.startswith(GROUP_WRECK):
        wreck.append(a)
        continue
    movable.append((a, loc, ground(loc.x, loc.y)))
wc = None
if wreck:
    wx = sum(a.get_actor_location().x for a in wreck) / len(wreck)
    wy = sum(a.get_actor_location().y for a in wreck) / len(wreck)
    wc = (wx, wy, ground(wx, wy))
C.log("T60", mapname, "movable", len(movable), "wreck parts", len(wreck))

# 2) scale the terrain
s = terr.get_actor_scale3d()
terr.set_actor_scale3d(unreal.Vector(s.x * ISLAND_K, s.y * ISLAND_K, s.z))

# 3) move & re-ground
moved = 0
for a, loc, g0 in movable:
    cn = a.get_class().get_name()
    lbl = a.get_actor_label()
    nx, ny = loc.x * ISLAND_K, loc.y * ISLAND_K
    a.set_actor_location(unreal.Vector(nx, ny, loc.z), False, False)
    g1 = ground(nx, ny)
    if g1 is None:
        continue
    if cn == "StaticMeshActor" or cn.startswith("BP_Pickup"):
        o, e = a.get_actor_bounds(False)
        gmin = min_ground(o, e) if cn == "StaticMeshActor" else g1
        bottom = o.z - e.z
        nz = loc.z + (gmin - sink_for(lbl, 2 * e.z)) - bottom
    elif cn.startswith("BP_Fish") or cn.startswith("BP_Barracuda") or "Spawner" in cn:
        rel = loc.z - (g0 if g0 is not None else g1)
        nz = min(-40.0, g1 + max(rel, 60.0))  # stay underwater and above the bottom
    else:  # PlayerStart, sounds, etc: keep height over ground
        rel = loc.z - (g0 if g0 is not None else g1)
        nz = g1 + rel
    a.set_actor_location(unreal.Vector(nx, ny, nz), False, False)
    moved += 1

if wc:
    nx, ny = wc[0] * ISLAND_K, wc[1] * ISLAND_K
    g1 = ground(nx, ny)
    dz = (g1 - wc[2]) if (g1 is not None and wc[2] is not None) else 0.0
    for a in wreck:
        l = a.get_actor_location()
        a.set_actor_location(unreal.Vector(nx + (l.x - wc[0]), ny + (l.y - wc[1]), l.z + dz), False, False)
    C.log("T60", "wreck moved, dz", dz)
C.log("T60", "moved+regrounded", moved)

# 4) distant atolls + their palms
atolls = {a.get_actor_label(): a for a in actors if a.get_actor_label().startswith("T55_Atoll_") and "_Palm" not in a.get_actor_label()}
for name, at in atolls.items():
    c = at.get_actor_location()
    sc = at.get_actor_scale3d()
    at.set_actor_scale3d(unreal.Vector(sc.x * ATOLL_K, sc.y * ATOLL_K, sc.z))
    for p in actors:
        if p.get_actor_label().startswith(name + "_Palm"):
            l = p.get_actor_location()
            p.set_actor_location(unreal.Vector(c.x + (l.x - c.x) * ATOLL_K, c.y + (l.y - c.y) * ATOLL_K, l.z), False, False)
C.log("T60", "atolls scaled", len(atolls))

# 5) verify: count floating
fl = 0
for a in C.actor_sub.get_all_level_actors():
    if a.get_class().get_name() != "StaticMeshActor" or a == terr:
        continue
    l = a.get_actor_location()
    if math.hypot(l.x, l.y) > RADIUS * ISLAND_K or a.get_actor_label().startswith(GROUP_WRECK):
        continue
    o, e = a.get_actor_bounds(False)
    g = min_ground(o, e)
    if g is not None and (o.z - e.z) - g > 5:
        fl += 1
C.log("T60", "floating after", fl)

C.lvl_sub.save_current_level()
C.log("T60", "saved", mapname)
C.quit_soon()
