"""T58 check in PIE: spawns a test raft with every raft piece (edges along the sides, objects on the deck, an upper
floor and roof on the walls) and the free pieces on the beach, then takes shots. Output: shots/t58/.
Run: sh tools/ue/run_map.sh /Game/SaltHorizon/Maps/L_IslandSlice pie_t58_build.py t58pie
"""
import os, sys, glob, shutil, time, math
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
OUT = r"C:\SaltHorizon\shots\t58"; os.makedirs(OUT, exist_ok=True)
SHOTDIR = r"C:\SaltHorizon\Saved\Screenshots"
RAFT = unreal.Vector(float(os.environ.get("SH_RAFT_X", "9000")), float(os.environ.get("SH_RAFT_Y", "2500")), 0)
BEACH = unreal.Vector(4290, 330, 0)

def P(name, x, y, z=0, side=0, off=(0, 0), yaw=0.0):
    p = unreal.SHRaftPiece()
    p.set_editor_property("piece", name)
    p.set_editor_property("cell", unreal.IntVector(x, y, z))
    p.set_editor_property("side", side)
    p.set_editor_property("offset", unreal.Vector(off[0], off[1], 0))
    p.set_editor_property("yaw", yaw)
    return p

pieces = []
for x in range(5):
    for y in range(4):
        pieces.append(P("foundation", x, y))
pieces += [P("hull_stern", -1, 1), P("plank_hull", 5, 1), P("plank_hull", 5, 2), P("hull_bow", 6, 1)]
# edges: -Y side of row 0 (walls), +Y side of row 3 (nets, railings), +X/-X ends
pieces += [P("wall", 0, 0, 0, 3), P("wall_door", 1, 0, 0, 3), P("wall_window", 2, 0, 0, 3), P("stone_wall", 3, 0, 0, 3),
           P("stone_wall_door", 4, 0, 0, 3), P("stone_wall_window", 0, 0, 0, 2),
           P("railing", 0, 3, 0, 1), P("net", 1, 3, 0, 1), P("shark_net", 2, 3, 0, 1), P("outrigger", 3, 3, 0, 1),
           P("fish_trap", 4, 3, 0, 1), P("door", 4, 0, 0, 0)]
# upper level over the walls
pieces += [P("floor", 0, 0, 1), P("roof", 1, 0, 1), P("stone_floor", 2, 0, 1)]
objs = ["anchor", "bed", "big_sail", "boat_dock", "campfire", "canopy", "chest", "clay_pot", "crop_plot", "desalinator",
        "drying_rack", "helm", "lantern", "motor", "rain_catcher", "research_table", "sail", "smelter", "storage_shelf",
        "torch", "trophy_mount", "wall_lamp", "wood_chair", "wood_table"]
cells = [(x, y) for y in (1, 2, 3, 0) for x in range(5)]
for i, o in enumerate(objs):
    x, y = cells[i % len(cells)]
    off = (0, 0) if i < len(cells) else (60, 60)
    pieces.append(P(o, x, y, 0, 0, off))
FREE = ["crab_trap", "smoker", "spit_roast", "fish_trap", "campfire", "canoe"]

st = {"n": 0, "pending": None, "i": 0}
c = RAFT + unreal.Vector(400, 300, 0)
VIEWS = [("overview_a", c + unreal.Vector(-1300, -1300, 1000), None), ("overview_b", c + unreal.Vector(1300, 1400, 900), None),
         ("walls_side", c + unreal.Vector(0, -1300, 250), None), ("nets_side", c + unreal.Vector(0, 1500, 300), None),
         ("deck_low", c + unreal.Vector(-1100, 0, 260), None), ("bow_end", c + unreal.Vector(1900, -300, 300), None),
         ("beach_free", BEACH + unreal.Vector(-600, -500, 350), BEACH + unreal.Vector(150, 0, 50))]

def pie():
    ws = unreal.EditorLevelLibrary.get_pie_worlds(False)
    w = ws[0] if ws else None
    pc = unreal.GameplayStatics.get_player_controller(w, 0) if w else None
    return w, pc, (pc.get_controlled_pawn() if pc else None)

def newest():
    fs = glob.glob(os.path.join(SHOTDIR, "**", "*.png"), recursive=True)
    return max(fs, key=os.path.getmtime) if fs else None

def ground(w, loc):
    hit = unreal.SystemLibrary.line_trace_single(w, loc + unreal.Vector(0, 0, 3000), loc - unreal.Vector(0, 0, 3000),
                                                 unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, False, [], unreal.DrawDebugTrace.NONE, True)
    return hit.to_tuple()[4] if hit else loc

def tick(dt):
    st["n"] += 1; n = st["n"]
    w, pc, p = pie() if n > 12 else (None, None, None)
    if st["pending"]:
        name, t0 = st["pending"]; f = newest()
        if f and os.path.getmtime(f) >= t0 - 0.5:
            shutil.copyfile(f, os.path.join(OUT, name)); st["pending"] = None; st["wait"] = n + 30
        return
    if n == 10:
        C.lvl_sub.editor_request_begin_play()
    elif n == 120 and p:
        bc = p.get_component_by_class(unreal.SHBuildComponent)
        raft = bc.debug_spawn_raft(RAFT, 0.0, pieces)
        C.log("T58", "raft", raft, "kept", len(raft.get_pieces()) if raft else 0, "of", len(pieces))
        if raft:
            kept = {(str(q.piece), q.cell.x, q.cell.y, q.cell.z) for q in raft.get_pieces()}
            C.log("T58", "dropped", [str(q.piece) for q in pieces if (str(q.piece), q.cell.x, q.cell.y, q.cell.z) not in kept])
        for i, name in enumerate(FREE):
            loc = BEACH + unreal.Vector(-150 + (i % 3) * 260, -250 + (i // 3) * 300, 0)
            g = ground(w, loc)
            b = bc.debug_spawn_free(name, g, 20.0 * i)
            C.log("T58", "free", name, b, g)
        p.character_movement.set_movement_mode(unreal.MovementMode.MOVE_FLYING)
        p.character_movement.gravity_scale = 0.0
        st["wait"] = n + 120
    elif n > 120 and p and n >= st.get("wait", 1e9) and st["i"] < len(VIEWS):
        name, eye, look = VIEWS[st["i"]]
        look = look or c
        if st.get("aimed") != st["i"]:
            p.set_actor_location(eye - unreal.Vector(0, 0, 60), False, True)
            pc.set_control_rotation(unreal.MathLibrary.find_look_at_rotation(eye, look)); st["aimed"] = st["i"]; st["wait"] = n + 60; return
        p.set_actor_location(eye - unreal.Vector(0, 0, 60), False, True)
        st["pending"] = (name + ".png", time.time()); st["i"] += 1
        unreal.SystemLibrary.execute_console_command(w, "HighResShot 1")
    elif st["i"] >= len(VIEWS) and n >= st.get("wait", 1e9):
        C.lvl_sub.editor_request_end_play(); st["i"] = 99; st["quit"] = n + 40
    elif st.get("quit") and n >= st["quit"]:
        unreal.unregister_slate_post_tick_callback(st["cb"]); unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
st["cb"] = unreal.register_slate_post_tick_callback(tick)
