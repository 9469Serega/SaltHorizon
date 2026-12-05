"""Load the map named in Saved/run_map.txt, then exec the script named in Saved/run_script.txt on the next ticks."""
import sys
sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import unreal
m = open(r"C:\SaltHorizon\Saved\run_map.txt").read().strip()
s = open(r"C:\SaltHorizon\Saved\run_script.txt").read().strip()
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level(m)
st = {"n": 0}
def tick(dt):
    st["n"] += 1
    if st["n"] == 30:
        unreal.unregister_slate_post_tick_callback(h)
        exec(open(s, encoding="utf-8").read(), {"__name__": "__main__"})
h = unreal.register_slate_post_tick_callback(tick)
