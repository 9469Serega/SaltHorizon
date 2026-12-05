"""T64: PIE in a floating 1920x1080 window, fill the hotbar, and capture the game viewport WITH the HUD
(Shot showui). Copies the newest Saved/Screenshots png to shots/ui/<prefix>_hud.png."""
import os, sys, glob, shutil, time
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
OUT = r"C:\SaltHorizon\shots\ui"; os.makedirs(OUT, exist_ok=True)
SHOTDIR = r"C:\SaltHorizon\Saved\Screenshots"
PREFIX = os.environ.get("SH_UI_PREFIX", "t64")
ITEMS = [("knife", 1), ("coconut", 3), ("raw_fish", 2), ("spear", 1), ("wood", 14), ("stone", 9), ("rope", 4), ("leaves", 20), ("stick", 12), ("vine", 8), ("scrap", 5), ("plastic", 6), ("kelp_leaf", 4)]
if os.environ.get("SH_UI_ITEMS"):  # "id:count,id:count"
    ITEMS = [(a, int(b)) for a, b in (x.split(":") for x in os.environ["SH_UI_ITEMS"].split(","))]
st = {"n": 0, "pending": None}
def pie():
    ws = unreal.EditorLevelLibrary.get_pie_worlds(False)
    w = ws[0] if ws else None
    pc = unreal.GameplayStatics.get_player_controller(w, 0) if w else None
    return w, pc, (pc.get_controlled_pawn() if pc else None)
def newest():
    fs = glob.glob(os.path.join(SHOTDIR, "**", "*.png"), recursive=True)
    return max(fs, key=os.path.getmtime) if fs else None
def request(w, name):
    st["pending"] = (name, time.time()); unreal.SystemLibrary.execute_console_command(w, "Shot showui"); C.log("UI", "requested", name)
def collect():
    name, t0 = st["pending"]; f = newest()
    if f and os.path.getmtime(f) >= t0 - 0.5:
        dst = os.path.join(OUT, f"{PREFIX}_{name}.png"); shutil.copyfile(f, dst); C.log("UI", "saved", dst, f); st["pending"] = None; return True
    return False
def tick(dt):
    st["n"] += 1; n = st["n"]
    w, pc, p = pie() if n > 12 else (None, None, None)
    if st["pending"]:
        if not collect():
            if n % 120 == 0: request(w, st["pending"][0])
            return
    if n == 10:
        C.lvl_sub.editor_request_begin_play()
    elif n == 90 and p:
        p.set_actor_location(unreal.Vector(1500, -1500, 400), False, True)
        pc.set_control_rotation(unreal.Rotator(roll=0, pitch=-6, yaw=40))
        inv = p.get_component_by_class(unreal.SHInventoryComponent)
        for it, c in ITEMS: inv.add_item(it, c)
        C.log("UI", "items", [str(inv.get_slot(i).get_editor_property("item")) for i in range(9)])
    elif n == 240 and w:
        request(w, "hud")
    elif n == 270 and pc:
        pc.toggle_inventory()
    elif n == 330 and w:
        request(w, "inventory")
    elif n == 360 and pc:
        pc.close_menus(); pc.open_pause_menu()
    elif n == 420 and w:
        request(w, "pause")
    elif n == 450 and pc:
        pc.open_settings()
    elif n == 510 and w:
        request(w, "settings")
    elif n == 540 and pc:
        pc.close_menus()
    elif n == 560:
        C.lvl_sub.editor_request_end_play()
    elif n >= 600:
        unreal.unregister_slate_post_tick_callback(st["cb"]); unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
st["cb"] = unreal.register_slate_post_tick_callback(tick)
