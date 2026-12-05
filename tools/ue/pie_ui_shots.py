"""PIE: screenshots WITH the UI (HUD, then each menu widget added to the viewport).
Output goes to Saved/Screenshots/...; the script logs each request. Prefix from Saved/ui_prefix.txt."""
import os, sys, glob, shutil, time
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal
PREFIX = open(r"C:\SaltHorizon\Saved\ui_prefix.txt").read().strip() if os.path.exists(r"C:\SaltHorizon\Saved\ui_prefix.txt") else "ui"
OUT = r"C:\SaltHorizon\shots\ui"; os.makedirs(OUT, exist_ok=True)
SHOTDIR = r"C:\SaltHorizon\Saved\Screenshots"
WIDGETS = ["WBP_Inventory", "WBP_Journal", "WBP_Map", "WBP_Skills", "WBP_PauseMenu"]
st = {"n": 0, "w": None, "k": 0, "pending": None, "added": None}

def pie():
    ws = unreal.EditorLevelLibrary.get_pie_worlds(False)
    w = ws[0] if ws else None
    pc = unreal.GameplayStatics.get_player_controller(w, 0) if w else None
    return w, pc, (pc.get_controlled_pawn() if pc else None)

def newest():
    fs = glob.glob(os.path.join(SHOTDIR, "**", "*.png"), recursive=True)
    return max(fs, key=os.path.getmtime) if fs else None

def request(w, name):
    st["pending"] = (name, time.time())
    unreal.SystemLibrary.execute_console_command(w, "Shot showui")
    C.log("UI", "requested", name)

def collect():
    name, t0 = st["pending"]
    f = newest()
    if f and os.path.getmtime(f) >= t0 - 0.5:
        dst = os.path.join(OUT, f"{PREFIX}_{name}.png")
        shutil.copyfile(f, dst); C.log("UI", "saved", dst)
        st["pending"] = None
        return True
    return False

STEPS = []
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
    elif n == 200 and w:
        request(w, "hud")
    elif n >= 260 and (n - 260) % 90 == 0 and w:
        i = (n - 260) // 90
        if st["added"]:
            st["added"].remove_from_parent(); st["added"] = None
        if i < len(WIDGETS):
            cls = unreal.load_class(None, f"/Game/SaltHorizon/UI/{WIDGETS[i]}.{WIDGETS[i]}_C")
            if cls:
                wd = unreal.WidgetBlueprintLibrary.create(w, cls, pc)
                wd.add_to_viewport(50); st["added"] = wd
                st["want"] = WIDGETS[i]
        elif i == len(WIDGETS):
            C.lvl_sub.editor_request_end_play()
        else:
            unreal.unregister_slate_post_tick_callback(st["cb"])
            unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
    elif n >= 260 and (n - 260) % 90 == 45 and w and st.get("want"):
        request(w, st["want"]); st["want"] = None

st["cb"] = unreal.register_slate_post_tick_callback(tick)
