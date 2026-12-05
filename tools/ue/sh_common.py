"""Shared helpers for Claude's editor scripts (run in UnrealEditor -RenderOffScreen -ExecutePythonScript)."""
import os
import unreal

lvl_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
ue_sub = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)


def world():
    return ue_sub.get_editor_world()


def log(tag, *a):
    unreal.log_warning(f"{tag}: " + " ".join(str(x) for x in a))


def terrain_actor():
    for a in actor_sub.get_all_level_actors():
        if a.get_actor_label() == "IslandSlice_Terrain":
            return a
    return None


def trace_z(x, y, only=None, top=3000.0, bottom=-4000.0):
    """Ground Z under (x,y) hitting only actors in `only` (list) if given."""
    ignore = []
    if only is not None:
        keep = set(only)
        ignore = [a for a in actor_sub.get_all_level_actors() if a not in keep]
    h = unreal.SystemLibrary.line_trace_single(world(), unreal.Vector(x, y, top), unreal.Vector(x, y, bottom),
                                                unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, True, ignore,
                                                unreal.DrawDebugTrace.NONE, True)
    if h:
        t = h.to_tuple()
        if t[0]:
            return float(t[4].z)
    return None


class ShotRunner:
    """Runs steps on slate ticks: list of (delay_ticks, callable). A callable may return a predicate;
    the runner then waits (max 900 ticks) until predicate() is True. Quits editor at end."""

    def __init__(self, steps, quit_at_end=True):
        self.steps = list(steps)
        self.i = 0
        self.wait = self.steps[0][0] if self.steps else 0
        self.until = None
        self.until_ticks = 0
        self.quit = quit_at_end
        self.h = unreal.register_slate_post_tick_callback(self.tick)

    def tick(self, dt):
        if self.until is not None:
            self.until_ticks += 1
            if not self.until() and self.until_ticks < 900:
                return
            self.until = None
            self.wait = 20
        if self.wait > 0:
            self.wait -= 1
            return
        if self.i >= len(self.steps):
            unreal.unregister_slate_post_tick_callback(self.h)
            if self.quit:
                unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
            return
        r = None
        try:
            r = self.steps[self.i][1]()
        except Exception as e:
            log("SHOT_ERR", repr(e))
        self.i += 1
        if callable(r):
            self.until, self.until_ticks = r, 0
        elif self.i < len(self.steps):
            self.wait = self.steps[self.i][0]


def _shoot(path):
    """Request a 1920x1080 shot; re-request every 120 ticks until the file appears (requests get dropped sometimes)."""
    if os.path.exists(path):
        os.remove(path)
    st = {"n": 0}

    def req():
        unreal.AutomationLibrary.take_high_res_screenshot(1920, 1080, path)
    req()

    def done():
        st["n"] += 1
        if os.path.exists(path) and os.path.getsize(path) > 0:
            return True
        if st["n"] % 120 == 0:
            log("SHOT", "retry", path)
            req()
        return False
    return done


def shot_steps(shots, out_dir, settle=300):
    """shots: [(name, Vector, Rotator)] -> steps for ShotRunner."""
    os.makedirs(out_dir, exist_ok=True)
    steps = []
    for name, loc, rot in shots:
        steps.append((40, lambda l=loc, r=rot: ue_sub.set_level_viewport_camera_info(l, r)))
        steps.append((settle, lambda n=name: _shoot(os.path.join(out_dir, n))))
    steps.append((30, lambda: None))
    return steps


V = unreal.Vector
def R(pitch, yaw):
    return unreal.Rotator(roll=0.0, pitch=pitch, yaw=yaw)


def quit_soon(ticks=20):
    """Quit the editor after a few ticks (for build scripts without shots)."""
    ShotRunner([(ticks, lambda: None)])
