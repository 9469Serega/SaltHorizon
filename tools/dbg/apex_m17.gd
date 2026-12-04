extends SceneTree
## M17 apex predators: renders the crocodile (basking, crawling, lunge, afloat, death roll), the grouper, the
## octopus (relaxed, gripping, jetting + ink) with the real creature.gd animation code, and the trophy board
## (on a wall with each trophy, on a post).
##   xvfb-run -a -s "-screen 0 1600x900x24" godot --path . -s tools/dbg/apex_m17.gd -- OUT_DIR [name_filter]
var out := "/tmp/apex_m17"
var filt := ""
var stage: Node3D
var cam: Camera3D
var shots: Array = []   # [name, setup callable, frames to run, per-frame callable or null]
var idx := 0
var frame := 0
var cur: Node3D = null
var t := 0.0

func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() > 0: out = args[0]
	if args.size() > 1: filt = args[1]
	DirAccess.make_dir_recursive_absolute(out)
	var w := Node3D.new(); w.name = "World"; get_root().add_child(w)
	var env := WorldEnvironment.new(); var e := Environment.new()
	var sky := Sky.new(); var sm := ProceduralSkyMaterial.new()
	sm.sky_top_color = Color(0.3, 0.52, 0.8); sm.sky_horizon_color = Color(0.7, 0.8, 0.88)
	sm.ground_horizon_color = Color(0.7, 0.8, 0.88); sm.ground_bottom_color = Color(0.2, 0.35, 0.45)
	sky.sky_material = sm
	e.background_mode = Environment.BG_SKY; e.sky = sky
	e.ambient_light_source = Environment.AMBIENT_SOURCE_SKY; e.ambient_light_energy = 0.8
	e.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	env.environment = e; w.add_child(env)
	var sun := DirectionalLight3D.new(); sun.rotation = Vector3(-0.9, 0.7, 0); sun.light_energy = 1.2
	sun.shadow_enabled = true; sun.directional_shadow_max_distance = 60.0; w.add_child(sun)
	var fm := MeshInstance3D.new(); var pm := PlaneMesh.new(); pm.size = Vector2(400, 400)
	var mat := StandardMaterial3D.new(); mat.albedo_color = Color(0.62, 0.55, 0.42); pm.material = mat
	fm.mesh = pm; w.add_child(fm)
	stage = Node3D.new(); stage.name = "Stage"; w.add_child(stage)
	cam = Camera3D.new(); cam.fov = 55; cam.near = 0.02; cam.far = 1000; w.add_child(cam); cam.current = true
	shots = [
		["croc_bask", _croc.bind("lurk", 0.0, 0.0), 90, null, Vector3(2.6, 1.4, -2.2), Vector3(0, 0.3, -0.4)],
		["croc_crawl", _croc.bind("return", 0.9, 0.0), 75, _walk.bind(0.9), Vector3(3.2, 1.6, 0.6), Vector3(0, 0.25, -0.2)],
		["croc_crawl_top", _croc.bind("return", 0.9, 0.0), 82, _walk.bind(0.9), Vector3(0.01, 5.0, 0.0), Vector3(0, 0.0, -0.1)],
		["croc_lunge", _croc.bind("lunge", 0.0, 0.0), 40, null, Vector3(1.4, 0.9, -3.0), Vector3(0, 0.35, -1.1)],
		["croc_swim", _croc.bind("hunt", 2.0, 1.0), 70, _walk.bind(2.0), Vector3(0.01, 5.0, 0.0), Vector3(0, 0.0, -0.1)],
		["croc_roll_mid", _croc.bind("dead", 0.0, 0.0), 22, null, Vector3(0.6, 1.0, -4.5), Vector3(0, 0.3, 0.0)],
		["croc_dead", _croc.bind("dead", 0.0, 0.0), 130, null, Vector3(2.8, 1.6, -2.0), Vector3(0, 0.3, 0.0)],
		["grouper_side", _fish.bind("grouper", "hover"), 60, null, Vector3(3.2, 1.3, 0.4), Vector3(0, 1.2, 0)],
		["grouper_front", _fish.bind("grouper", "attack"), 60, null, Vector3(1.2, 1.5, -2.6), Vector3(0, 1.2, 0)],
		["octo_lurk", _fish.bind("octopus", "lurk"), 60, null, Vector3(2.8, 2.6, -2.8), Vector3(0, 0.2, 0)],
		["octo_side", _fish.bind("octopus", "lurk"), 60, null, Vector3(4.0, 0.7, 0.0), Vector3(0, 0.3, 0)],
		["octo_grip", _fish.bind("octopus", "grab"), 90, null, Vector3(2.4, 1.8, -2.4), Vector3(0, 0.6, 0)],
		["octo_grip_pov", _fish.bind("octopus", "grab"), 90, null, Vector3(0.0, 1.9, -0.5), Vector3(0, 0.0, -2.0)],
		["octo_jet", _fish.bind("octopus", "flee"), 70, _walk.bind(3.0), Vector3(3.5, 2.2, 2.5), Vector3(0, 0.3, 0)],
		["trophy_wall", _boards.bind(true), 8, null, Vector3(0.0, 1.5, 3.2), Vector3(0, 1.3, -1.0)],
		["trophy_close", _boards.bind(true), 8, null, Vector3(0.0, 1.45, 0.4), Vector3(0, 1.4, -1.0)],
		["trophy_post", _boards.bind(false), 8, null, Vector3(1.5, 1.6, 3.5), Vector3(0, 0.8, -0.2)],
	]
	if filt != "":
		var keep := []
		for s in shots:
			if filt in s[0]: keep.append(s)
		shots = keep
	print("apex_m17: %d shots -> %s" % [shots.size(), out])

func _game() -> Node: return get_root().get_node("Game")

func _clear() -> void:
	for c in stage.get_children(): c.free()
	cur = null

func _creature(kind: String, mode: String) -> Node3D:
	var cs: GDScript = ResourceLoader.load("res://scripts/creature.gd")
	var c: Node3D = cs.new()
	c.setup(1 + randi() % 50, kind, Vector3.ZERO)
	c.mode = mode
	stage.add_child(c)
	cur = c
	return c

func _croc(mode: String, _spd: float, water: float) -> void:
	var c := _creature("crocodile", mode)
	c.set("_water_probe", 1e9)
	c.set("_water_to", water); c.set("_water_amt", water)
	c.set("_side", 1.0)
	if mode == "dead": c.set("_last_mode", "lurk")

func _fish(kind: String, mode: String) -> void:
	var c := _creature(kind, mode)
	if kind == "grouper": c.position.y = 1.2

var last_dt := 1.0 / 60.0

func _walk(_f: int, spd: float) -> void:
	if cur: cur.position += -cur.global_transform.basis.z * spd * last_dt

func _boards(wall: bool) -> void:
	var ss: GDScript = ResourceLoader.load("res://scripts/structure.gd")
	var s: Node3D = ss.new()
	s.set("is_land", true)
	stage.add_child(s)
	var trophies := ["croc_tooth", "grouper_scale", "octopus_ink"]
	for i in 3:
		var x := (i - 1) * 2
		s.set_piece("%d,0,0,f" % x, "floor", 0, 80.0, {})
		if wall: s.set_piece("%d,0,-1,w" % x, "wall", 0, 80.0, {})
		s.set_piece("%d,0,0,o" % x, "trophy_mount", 0, 40.0, {"trophy": trophies[i]})

func _process(_d: float) -> bool:
	last_dt = _d
	if idx >= shots.size():
		return true
	var sh: Array = shots[idx]
	if frame == 0:
		_clear()
		(sh[1] as Callable).call()
		cam.global_position = sh[4]
		cam.look_at(sh[5])
	if sh[3] != null: (sh[3] as Callable).call(frame)
	if cur and frame > 0:   # follow a moving animal
		cam.global_position = sh[4] + Vector3(cur.position.x, 0, cur.position.z)
		cam.look_at(sh[5] + Vector3(cur.position.x, 0, cur.position.z))
	frame += 1
	if frame == int(sh[2]):
		get_root().get_texture().get_image().save_png("%s/%s.png" % [out, sh[0]])
		print("shot ", sh[0])
		frame = 0
		idx += 1
	return false
