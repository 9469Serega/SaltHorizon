extends SceneTree
## M17 cooking: a look at the spit roast (raw / cooked / charred food on a lit spit), the smoker (smoke from the
## chimney, food on the racks), the fish and crab traps with a catch inside, and a fish trap hanging from a raft
## edge — built through Structure.set_piece exactly like the game does, on a sand floor.
##   xvfb-run -a -s "-screen 0 1600x900x24" godot --path . -s tools/dbg/cook_m17.gd -- OUT_DIR [name_filter]
var out := "/tmp/cook_m17"
var filt := ""
var stage: Node3D
var cam: Camera3D
var shots: Array = []   # [name, camera position, look-at]
var idx := 0
var frame := 0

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
	var mat := StandardMaterial3D.new(); mat.albedo_color = Color(0.78, 0.7, 0.55); pm.material = mat
	fm.mesh = pm; w.add_child(fm)
	stage = Node3D.new(); w.add_child(stage)
	cam = Camera3D.new(); cam.fov = 60; cam.near = 0.02; cam.far = 1000; w.add_child(cam); cam.current = true
	shots = [
		["warmup", Vector3(0, 1.6, 3.0), Vector3(0, 0.6, 0)],
		["spit_front", Vector3(0.3, 1.3, 1.9), Vector3(0, 0.65, 0)],
		["spit_side", Vector3(1.9, 1.1, 0.9), Vector3(0, 0.6, 0)],
		["spit_fp", Vector3(-0.6, 1.62, 1.5), Vector3(0, 0.55, 0)],
		["smoker", Vector3(4.3, 1.7, -2.2), Vector3(4.0, 1.0, 0)],
		["smoker_door", Vector3(4.3, 1.4, -1.4), Vector3(4.0, 0.8, 0)],
		["traps", Vector3(-3.0, 1.5, 3.4), Vector3(-3.0, 0.2, 1.0)],
		["raft_trap", Vector3(1.6, 2.2, -8.6), Vector3(1.6, 0.4, -5.6)],
		["overview", Vector3(1.0, 4.0, 6.5), Vector3(0.5, 0.5, 0)],
	]
	if filt != "":
		var keep := [shots[0]]
		for s in shots:
			if filt in s[0]: keep.append(s)
		shots = keep
	print("cook_m17: %d shots -> %s" % [shots.size(), out])

func _game() -> Node: return get_root().get_node("Game")

# structure.gd is loaded at run time (autoloads exist by then); its class_name is not usable from a -s script
var S: GDScript

func _build() -> void:
	S = ResourceLoader.load("res://scripts/structure.gd", "", ResourceLoader.CACHE_MODE_REPLACE)
	var t: float = _game().now()
	var sp = _structure(Vector3.ZERO)
	sp.set_piece(S.key_of(0, 0, 0, "o"), "spit_roast", 0, 50.0, {"fuel_end": t + 300.0, "ts": t,
		"slots": [{"id": "raw_meat", "c": 5.0}, {"id": "raw_fish", "c": 35.0}, {"id": "raw_shark", "c": 200.0}]})
	var sm = _structure(Vector3(4.0, 0, 0))
	sm.set_piece(S.key_of(0, 0, 0, "o"), "smoker", 0, 140.0, {"fuel_end": t + 300.0, "ts": t,
		"slots": [{"id": "raw_meat", "c": 50.0}, {"id": "raw_fish", "c": 10.0}, {"id": "raw_shark", "c": 0.0}, {}]})
	var ft = _structure(Vector3(-3.4, 0, 0.8))
	ft.set_piece(S.key_of(0, 0, 0, "w"), "fish_trap", 0, 40.0, {"n": 3, "bait": 2, "next": t + 100.0})
	var ct = _structure(Vector3(-2.3, 0, 1.6))
	ct.set_piece(S.key_of(0, 0, 0, "o"), "crab_trap", 0, 40.0, {"n": 2, "bait": 1, "next": t + 100.0})
	# a raft (hulls at y 1.0 so the hanging trap shows above the sand)
	var rf = _structure(Vector3(0, 1.0, -5.0))
	rf.is_land = false
	for k in [S.key_of(0, 0, 0, "f"), S.key_of(2, 0, 0, "f")]: rf.set_piece(k, "foundation", 0, 100.0, {})
	rf.set_piece(S.key_of(2, 0, -1, "w"), "fish_trap", 0, 40.0, {"n": 2})
	rf.is_land = true   # no raft motion here: it has no world to report to

func _structure(at: Vector3):
	var s = S.new()
	s.is_land = true
	stage.add_child(s)
	s.setup_motion(Vector2(at.x, at.z), at.y, 0.0)
	return s

func _process(_d: float) -> bool:
	if idx >= shots.size():
		return true
	if idx == 0 and frame == 0: _build()
	if frame == 0:
		cam.global_position = shots[idx][1]
		cam.look_at(shots[idx][2])
	frame += 1
	if frame == (40 if idx == 0 else 8):
		if shots[idx][0] != "warmup":
			get_root().get_texture().get_image().save_png("%s/%s.png" % [out, shots[idx][0]])
			print("shot ", shots[idx][0])
		frame = 0
		idx += 1
	return false
