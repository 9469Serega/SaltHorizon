"""T71: place the resource creatures on L_IslandSlice: crabs on the beach and in the shallows around the player
start, octopuses on the sea floor (2.5-7 m deep), turtles in open water. Their own BeginPlay snaps crabs and
octopuses to the ground. Run on the open map (run_map.sh); saves the level."""
import unreal
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()

def ground(x, y):
    hit = unreal.SystemLibrary.line_trace_single(world, unreal.Vector(x, y, 3000), unreal.Vector(x, y, -6000),
                                                 unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, False, [], unreal.DrawDebugTrace.NONE, True)
    t = hit.to_tuple() if hit else None
    return t[4].z if t and t[0] else None

def find_spot(x, y, dx, dy, lo, hi):
    for _ in range(80):
        g = ground(x, y)
        if g is not None and lo <= -g <= hi:
            return unreal.Vector(x, y, g)
        x += dx; y += dy
    return None

for a in eas.get_all_level_actors():
    if isinstance(a, (unreal.SHCrabActor, unreal.SHTurtleActor, unreal.SHOctopusActor)):
        eas.destroy_actor(a)

placed = []
# Crabs: along the waterline near the start (ground between 60 cm above and 90 cm below the sea).
for i, (x, y) in enumerate([(4540, 410), (4300, 900), (4700, -300), (3900, -700), (4450, 1500)]):
    s = find_spot(x - 600, y, 60, 0, -60, 90)
    if s:
        a = eas.spawn_actor_from_class(unreal.SHCrabActor, s + unreal.Vector(0, 0, 10), unreal.Rotator(0, 0, 40 * i))
        a.set_actor_label("Crab_%02d" % (i + 1)); placed.append(a)
# Octopuses on the floor 2.5-7 m down.
for i, (x, y, dx, dy) in enumerate([(5200, 400, 150, 40), (5000, -900, 150, -60), (5200, 1800, 150, 80)]):
    s = find_spot(x, y, dx, dy, 250, 700)
    if s:
        a = eas.spawn_actor_from_class(unreal.SHOctopusActor, s + unreal.Vector(0, 0, 40), unreal.Rotator(0, 0, 70 * i))
        a.set_actor_label("Octopus_%02d" % (i + 1)); placed.append(a)
# Turtles in open water over 5 m deep, mid-water.
for i, (x, y, dx, dy) in enumerate([(6200, 1500, 200, 60), (6200, -1500, 200, -60)]):
    s = find_spot(x, y, dx, dy, 500, 2000)
    if s:
        a = eas.spawn_actor_from_class(unreal.SHTurtleActor, unreal.Vector(s.x, s.y, max(s.z + 200, -250)), unreal.Rotator(0, 0, 120 * i))
        a.set_actor_label("Turtle_%02d" % (i + 1)); placed.append(a)

unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
unreal.log_warning("T71PLACE %d %s" % (len(placed), [(a.get_actor_label(), str(a.get_actor_location())) for a in placed]))
unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
