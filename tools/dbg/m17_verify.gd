extends SceneTree
## M17 verification: the raw milestone 17 models (stations, traps, trophy board, apex creatures, new items) in the
## engine, lit like props_m16.gd (procedural sky + shadowed sun) on a sand floor, each framed from two sides,
## plus a size line-up next to a 1.8 m reference post and the new hand items in a row.
##   xvfb-run -a -s "-screen 0 1600x900x24" godot --path . -s tools/dbg/m17_verify.gd -- OUT_DIR [name_filter]
var out := "/tmp/m17_verify"
var filt := ""
var stage: Node3D
var cam: Camera3D
var shots: Array = []   # [name, callable that fills the stage and places the camera]
var idx := 0
var frame := 0

const STATIONS := ["spit_roast", "smoker", "fish_trap", "crab_trap", "trophy_mount"]
const CREATURES := ["crocodile", "grouper", "octopus"]
const ITEMS := ["splint", "croc_tooth", "grouper_scale", "octopus_ink"]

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
	for m in STATIONS + CREATURES:
		shots.append([m + "_a", _one.bind(m, 35.0, -18.0, 2.0)])
		shots.append([m + "_b", _one.bind(m, 215.0, -12.0, 2.0)])
	shots.append(["lineup_stations", _lineup.bind(STATIONS)])
	shots.append(["lineup_creatures", _lineup.bind(CREATURES)])
	shots.append(["line_items", _line.bind(ITEMS)])
	if filt != "":
		var keep := []
		for s in shots:
			if filt in s[0]: keep.append(s)
		shots = keep
	print("m17_verify: %d shots -> %s" % [shots.size(), out])

func _game() -> Node: return get_root().get_node("Game")

func _clear() -> void:
	for c in stage.get_children(): c.free()

## The whole glb scene (creatures may be several meshes / skinned), so nothing is lost.
func _add_scene(m: String, pos: Vector3, rot_y := 0.0) -> Node3D:
	var inst: Node3D = _game().model_scene(m).instantiate()
	inst.position = pos; inst.rotation.y = rot_y
	stage.add_child(inst)
	return inst

func _scene_aabb(n: Node) -> AABB:
	var ab := AABB()
	var first := true
	for c in _all(n):
		if c is MeshInstance3D and (c as MeshInstance3D).mesh:
			var a: AABB = (c as MeshInstance3D).global_transform * (c as MeshInstance3D).mesh.get_aabb()
			if first: ab = a; first = false
			else: ab = ab.merge(a)
	return ab

func _all(n: Node) -> Array:
	var out_a := [n]
	for c in n.get_children(): out_a += _all(c)
	return out_a

func _frame_cam(ab: AABB, yaw: float, pitch: float, dist_k: float) -> void:
	var c := ab.get_center()
	var r := maxf(ab.size.length() * 0.5, 0.15)
	var d := Vector3(sin(deg_to_rad(yaw)) * cos(deg_to_rad(pitch)), -sin(deg_to_rad(pitch)), cos(deg_to_rad(yaw)) * cos(deg_to_rad(pitch)))
	cam.global_position = c + d * r * dist_k
	if cam.global_position.y < 0.1: cam.global_position.y = 0.1
	cam.look_at(c)

func _one(m: String, yaw: float, pitch: float, k: float) -> void:
	var n := _add_scene(m, Vector3.ZERO)
	var ab := _scene_aabb(n)
	print("model %s aabb pos %s size %s" % [m, ab.position, ab.size])
	_frame_cam(ab, yaw, pitch, k)

## Side by side at their true size, with a 1.8 m post (a standing player) for scale.
func _lineup(models: Array) -> void:
	var post := MeshInstance3D.new(); var bm := BoxMesh.new(); bm.size = Vector3(0.12, 1.8, 0.12)
	var pmat := StandardMaterial3D.new(); pmat.albedo_color = Color(0.85, 0.15, 0.1); bm.material = pmat
	post.mesh = bm; post.position = Vector3(-1.2, 0.9, 0); stage.add_child(post)
	var x := 0.0
	var total := AABB(Vector3(-1.3, 0, -0.1), Vector3(0.2, 1.8, 0.2))
	for m in models:
		var n := _add_scene(m, Vector3.ZERO)
		var ab := _scene_aabb(n)
		n.position = Vector3(x - ab.position.x, 0.0, 0.0)
		x += ab.size.x + 0.5
		total = total.merge(_scene_aabb(n))
	_frame_cam(total, 0.0, -10.0, 1.6)

func _line(models: Array) -> void:
	var n := models.size()
	var x0 := -float(n - 1) * 0.5 * 0.55
	for i in n:
		var mesh: Mesh = _game().model_mesh(models[i])
		var ab := mesh.get_aabb()
		var big := maxf(ab.size.x, maxf(ab.size.y, ab.size.z))
		var s := 0.42 / maxf(big, 0.001)   # small hand items blown up to a common size
		var mi := MeshInstance3D.new(); mi.mesh = mesh; mi.position = Vector3(x0 + i * 0.55, -ab.position.y * s, 0.0)
		mi.rotation.y = 0.5; mi.scale = Vector3.ONE * s
		stage.add_child(mi)
		print("item %s aabb size %s" % [models[i], ab.size])
	cam.global_position = Vector3(0, 0.6, 1.05)
	cam.look_at(Vector3(0, 0.1, 0))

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
