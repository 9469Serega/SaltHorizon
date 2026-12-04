extends SceneTree
## M16 in-engine look at the remodeled world props and item models (Godot materials, alpha foliage, glass),
## lit like fp_anim.gd (procedural sky + shadowed sun) on a sand floor.
##   xvfb-run -a -s "-screen 0 1600x900x24" godot --path . -s tools/dbg/props_m16.gd -- OUT_DIR [name_filter]
var out := "/tmp/props_m16"
var filt := ""
var stage: Node3D
var cam: Camera3D
var shots: Array = []   # [name, callable that fills the stage and places the camera]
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
	e.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	e.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	env.environment = e; w.add_child(env)
	var sun := DirectionalLight3D.new(); sun.rotation = Vector3(-0.9, 0.7, 0); sun.light_energy = 1.2
	sun.shadow_enabled = true; sun.directional_shadow_max_distance = 60.0; w.add_child(sun)
	var fm := MeshInstance3D.new(); var pm := PlaneMesh.new(); pm.size = Vector2(400, 400)
	var mat := StandardMaterial3D.new(); mat.albedo_color = Color(0.78, 0.7, 0.55); pm.material = mat
	fm.mesh = pm; w.add_child(fm)
	stage = Node3D.new(); w.add_child(stage)
	cam = Camera3D.new(); cam.fov = 60; cam.near = 0.02; cam.far = 1000; w.add_child(cam); cam.current = true
	for m in ["lighthouse", "wreck", "sea_cave", "camp_tent", "clay_deposit"]:
		shots.append([m + "_a", _one.bind(m, 35.0, -18.0, 2.0)])
		shots.append([m + "_b", _one.bind(m, 215.0, -12.0, 2.0)])
	shots.append(["bush_berry_a", _bush.bind(35.0, -15.0, 2.6)])
	shots.append(["bush_berry_close", _bush.bind(120.0, -25.0, 1.5)])
	shots.append(["bush_berry_raw", _one.bind("bush_berry", 35.0, -15.0, 2.6)])
	shots.append(["raft_grid_high", _raft.bind(30.0, -40.0, 7.5)])
	shots.append(["raft_grid_low", _raft.bind(80.0, -8.0, 5.0)])
	shots.append(["raft_grid_deck", _raft.bind(200.0, -55.0, 3.0)])
	var debris := ["plank", "leaves", "bottle", "scrap", "stick", "rope_coil", "vine", "cloth_fold", "nails", "hide",
		"turtle_shell", "stone_item", "clay_item", "ore", "obsidian", "ingot", "coconut"]
	var food := ["meat_raw", "meat_cooked", "fish_cooked", "shark_raw", "shark_cooked", "jerky", "soup_bowl", "berries", "herbs", "seeds"]
	var hand := ["bow", "arrow", "rod", "map", "note_scroll", "bandage", "flippers", "air_tank", "dive_lamp", "cup", "cup_fresh", "cup_salt"]
	shots.append(["line_debris1", _line.bind(debris.slice(0, 9))])
	shots.append(["line_debris2", _line.bind(debris.slice(9))])
	shots.append(["line_food", _line.bind(food)])
	shots.append(["line_hand1", _line.bind(hand.slice(0, 6))])
	shots.append(["line_hand2", _line.bind(hand.slice(6))])
	if filt != "":
		var keep := []
		for s in shots:
			if filt in s[0]: keep.append(s)
		shots = keep
	print("props_m16: %d shots -> %s" % [shots.size(), out])

func _game() -> Node: return get_root().get_node("Game")

func _clear() -> void:
	for c in stage.get_children(): c.free()

func _add(mesh: Mesh, pos: Vector3, rot_y := 0.0) -> MeshInstance3D:
	var mi := MeshInstance3D.new(); mi.mesh = mesh; mi.position = pos; mi.rotation.y = rot_y
	stage.add_child(mi)
	return mi

func _frame_cam(ab: AABB, yaw: float, pitch: float, dist_k: float) -> void:
	var c := ab.get_center()
	var r := ab.size.length() * 0.5
	var d := Vector3(sin(deg_to_rad(yaw)) * cos(deg_to_rad(pitch)), -sin(deg_to_rad(pitch)), cos(deg_to_rad(yaw)) * cos(deg_to_rad(pitch)))
	cam.global_position = c + d * r * dist_k
	if cam.global_position.y < 0.3: cam.global_position.y = 0.3
	cam.look_at(c)

func _one(m: String, yaw: float, pitch: float, k: float) -> void:
	var mesh: Mesh = _game().model_mesh(m)
	_add(mesh, Vector3.ZERO)
	_frame_cam(mesh.get_aabb(), yaw, pitch, k)

func _bush(yaw: float, pitch: float, k: float) -> void:
	# island.gd is loaded at run time (autoloads exist by then); its class_name is not usable from a -s script
	var isl: GDScript = ResourceLoader.load("res://scripts/island.gd", "", ResourceLoader.CACHE_MODE_REPLACE)
	var mesh: Mesh = isl.foliage_mesh("bush_berry", "berry")
	_add(mesh, Vector3.ZERO)
	_add(_game().model_mesh("bush"), Vector3(2.2, 0, -0.6))
	_frame_cam(_game().model_mesh("bush_berry").get_aabb(), yaw, pitch, k)

func _raft(yaw: float, pitch: float, k: float) -> void:
	# 3 x 3 foundation tiles on the 2 m cell grid, as structure.gd places them (deck top at y = 0)
	var mesh: Mesh = _game().model_mesh("foundation")
	for i in 3:
		for j in 3:
			_add(mesh, Vector3((i - 1) * 2.0, 0.5, (j - 1) * 2.0))
	_frame_cam(AABB(Vector3(-3, 0, -3), Vector3(6, 0.5, 6)), yaw, pitch, k * 0.25)

func _line(models: Array) -> void:
	var n := models.size()
	var x0 := -float(n - 1) * 0.5 * 0.55
	for i in n:
		var mesh: Mesh = _game().model_mesh(models[i])
		var ab := mesh.get_aabb()
		var s := 1.0
		var big := maxf(ab.size.x, maxf(ab.size.y, ab.size.z))
		if big > 0.5: s = 0.5 / big
		var mi := _add(mesh, Vector3(x0 + i * 0.55, -ab.position.y * s, 0.0), 0.5)
		mi.scale = Vector3.ONE * s
	cam.global_position = Vector3(0, 1.05, 2.0)
	cam.look_at(Vector3(0, 0.08, 0))

func _process(_d: float) -> bool:
	if idx >= shots.size():
		return true
	if frame == 0:
		_clear()
		(shots[idx][1] as Callable).call()
	frame += 1
	if frame == 6:
		get_root().get_texture().get_image().save_png("%s/%s.png" % [out, shots[idx][0]])
		print("shot ", shots[idx][0])
		frame = 0
		idx += 1
	return false
