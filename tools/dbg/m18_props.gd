extends SceneTree
## M18 copy of props_m16.gd: in-engine look at the canoe, paddle and the M18 model fixes (Godot materials, alpha foliage, glass),
## lit like fp_anim.gd (procedural sky + shadowed sun) on a sand floor.
##   xvfb-run -a -s "-screen 0 1600x900x24" godot --path . -s tools/dbg/props_m16.gd -- OUT_DIR [name_filter]
var out := "/tmp/m18_props"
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
	shots.append(["canoe_a", _one.bind("canoe", 35.0, -18.0, 1.6)])
	shots.append(["canoe_b", _one.bind("canoe", 215.0, -12.0, 1.6)])
	shots.append(["canoe_seat_view", _canoe_seat])
	shots.append(["canoe_bow_close", _cam_at.bind("canoe", Vector3(0.55, 0.9, -1.25), Vector3(0.0, 0.42, -2.0))])
	shots.append(["canoe_stern_close", _cam_at.bind("canoe", Vector3(0.9, 0.85, 1.0), Vector3(0.25, 0.35, 1.6))])
	shots.append(["paddle_line", _paddle_line])
	shots.append(["tent_seatlog", _cam_at.bind("camp_tent", Vector3(3.0, 0.7, 0.2), Vector3(1.96, 0.12, -0.48))])
	shots.append(["grouper_side", _one.bind("grouper", 90.0, -5.0, 1.3)])
	shots.append(["line_food", _line.bind(["meat_raw", "meat_cooked", "fish_cooked", "shark_raw", "shark_cooked", "vine", "pearl"])])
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

func _cam_at(m: String, from: Vector3, to: Vector3) -> void:
	_add(_game().model_mesh(m), Vector3.ZERO)
	cam.global_position = from
	cam.look_at(to)

func _canoe_seat() -> void:
	# eye of a player sitting on the stern thwart (Blender y = -1.0 -> Godot z = +1.0, seat top 0.28), looking at the bow
	_add(_game().model_mesh("canoe"), Vector3.ZERO)
	cam.global_position = Vector3(0.0, 1.05, 1.05)
	cam.look_at(Vector3(0.0, 0.25, -1.2))

func _paddle_line() -> void:
	var mi := _add(_game().model_mesh("paddle"), Vector3(0, 0.05, 0))
	mi.rotation = Vector3(-PI / 2, 0.0, 0.0)   # lying flat: shaft along -Z
	mi.rotation = Vector3(0.0, 0.35, PI / 2)
	_add(_game().model_mesh("canoe"), Vector3(1.0, 0, 0.0))
	cam.global_position = Vector3(-0.6, 1.0, 1.1)
	cam.look_at(Vector3(0.1, 0.05, -0.1))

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
