extends Node3D
## --- M20 UI: Live 3D tropical ocean diorama behind the main menu (skipped in headless / dedicated mode).

var cam: Camera3D
var raft: Node3D
var ocean_mat: ShaderMaterial
var sky_mat: ShaderMaterial
var gulls: Array = []
var _t := 0.0

func _ready() -> void:
	if DisplayServer.get_name() == "headless" or Game.dedicated:
		return
	var env := WorldEnvironment.new()
	var e := Environment.new()
	var sky := Sky.new()
	sky_mat = ShaderMaterial.new()
	sky_mat.shader = load("res://shaders/sky.gdshader")
	var sdir := Vector3(0.45, 0.34, -0.82).normalized()
	sky_mat.set_shader_parameter("sun_dir", sdir)
	sky_mat.set_shader_parameter("top_color", Color(0.16, 0.44, 0.82))
	sky_mat.set_shader_parameter("horizon_color", Color(0.64, 0.84, 0.96))
	sky_mat.set_shader_parameter("ground_color", Color(0.04, 0.18, 0.30))
	sky_mat.set_shader_parameter("day", 1.0)
	sky_mat.set_shader_parameter("cover", 0.30)
	sky_mat.set_shader_parameter("sun_energy", 1.5)
	sky_mat.set_shader_parameter("glow", 0.22)
	sky.sky_material = sky_mat
	e.background_mode = Environment.BG_SKY
	e.sky = sky
	e.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	e.ambient_light_energy = 0.90
	e.tonemap_mode = Environment.TONE_MAPPER_ACES
	e.tonemap_exposure = 1.08
	e.fog_enabled = true
	e.fog_light_color = Color(0.68, 0.85, 0.95)
	e.fog_density = 0.0007
	env.environment = e
	add_child(env)

	var sun := DirectionalLight3D.new()
	sun.light_color = Color(1.0, 0.95, 0.85)
	sun.light_energy = 1.55
	sun.shadow_enabled = true
	sun.look_at_from_position(Vector3(45, 34, -82), Vector3.ZERO)
	add_child(sun)

	# Seabed plane for shallow turquoise water color
	var bed := MeshInstance3D.new()
	var bm := PlaneMesh.new(); bm.size = Vector2(360, 360)
	var bmat := StandardMaterial3D.new()
	bmat.albedo_color = Color(0.84, 0.78, 0.62)
	bmat.roughness = 0.95
	bm.material = bmat
	bed.mesh = bm; bed.position = Vector3(0, -14.0, -40)
	add_child(bed)

	# Distant sandy tropical islet with turquoise shallows
	var isl := MeshInstance3D.new()
	var im := SphereMesh.new(); im.radius = 28.0; im.height = 14.0; im.radial_segments = 32; im.rings = 16
	var imat := StandardMaterial3D.new()
	imat.albedo_color = Color(0.89, 0.82, 0.64); imat.roughness = 0.92
	im.material = imat
	isl.mesh = im; isl.position = Vector3(18.0, -4.4, -52.0); isl.scale = Vector3(1.5, 0.75, 1.1)
	add_child(isl)
	# Palms on the islet (using real procedural models palm0..palm2)
	var palm_spots := [
		[Vector3(10.0, 0.4, -46.0), 0.2, 1.20, "palm0"],
		[Vector3(19.0, 0.7, -50.0), 1.7, 1.32, "palm1"],
		[Vector3(28.0, 0.2, -55.0), 3.1, 1.15, "palm2"],
		[Vector3(14.0, 0.6, -56.0), 4.6, 1.18, "palm1"],
		[Vector3(24.0, 0.3, -44.0), 2.3, 1.08, "palm0"],
	]
	for ps in palm_spots:
		var pm := Game.model_instance(ps[3])
		if pm:
			pm.position = ps[0]; pm.rotation.y = ps[1]; pm.scale = Vector3.ONE * float(ps[2])
			add_child(pm)

	# Live ocean using the real ocean shader + procedural wave normal noise
	var sea := MeshInstance3D.new()
	var sm := PlaneMesh.new(); sm.size = Vector2(460, 460); sm.subdivide_width = 96; sm.subdivide_depth = 96
	ocean_mat = ShaderMaterial.new()
	ocean_mat.shader = load("res://shaders/ocean.gdshader")
	var nt := NoiseTexture2D.new(); nt.width = 256; nt.height = 256; nt.seamless = true
	var fn := FastNoiseLite.new(); fn.frequency = 0.04; fn.fractal_octaves = 4
	nt.noise = fn
	ocean_mat.set_shader_parameter("noise_tex", nt)
	ocean_mat.set_shader_parameter("wtime", 0.0)
	sm.material = ocean_mat
	sea.mesh = sm; sea.position = Vector3(0, 0, -40)
	add_child(sea)

	# Floating raft in the foreground right (clear of the left menu column)
	raft = Node3D.new()
	raft.position = Vector3(4.2, 0.0, -9.5)
	raft.rotation.y = -0.45
	add_child(raft)
	for off in [Vector3(-1, 0, -1), Vector3(1, 0, -1), Vector3(-1, 0, 1), Vector3(1, 0, 1)]:
		var f := Game.model_instance("foundation")
		if f: f.position = off; raft.add_child(f)
	var sail := Game.model_instance("sail")
	if sail: sail.position = Vector3(0.0, 0.1, -0.8); raft.add_child(sail)
	var ch := Game.model_instance("chest")
	if ch: ch.position = Vector3(-0.9, 0.12, 0.8); ch.rotation.y = 0.35; raft.add_child(ch)
	var camp := Game.model_instance("campfire")
	if camp: camp.position = Vector3(0.95, 0.12, 0.85); raft.add_child(camp)

	# Circling gulls
	for i in 3:
		var g := Game.model_instance("seagull")
		if g:
			g.scale = Vector3.ONE * 1.15
			add_child(g)
			gulls.append({"node": g, "a": i * TAU / 3.0, "r": 16.0 + i * 5.0, "y": 8.5 + i * 2.2, "spd": 0.24 + i * 0.05})

	cam = Camera3D.new()
	cam.fov = 62.0; cam.near = 0.2; cam.far = 420.0
	cam.position = Vector3(-1.8, 3.4, 2.2)
	add_child(cam)
	cam.look_at(Vector3(5.5, 1.4, -18.0))
	cam.current = true

func _process(dt: float) -> void:
	if cam == null: return
	_t += dt
	if ocean_mat: ocean_mat.set_shader_parameter("wtime", _t)
	if sky_mat: sky_mat.set_shader_parameter("cloud_offset", Vector2(_t * 0.008, _t * 0.004))
	if raft:
		var p := raft.position
		var h0 := Waves.height(p.x, p.z, _t)
		var hx := Waves.height(p.x + 1.5, p.z, _t)
		var hz := Waves.height(p.x, p.z + 1.5, _t)
		raft.position.y = h0 + 0.08
		raft.rotation.z = lerpf(raft.rotation.z, clampf((h0 - hx) * 0.28, -0.14, 0.14), dt * 3.0)
		raft.rotation.x = lerpf(raft.rotation.x, clampf((hz - h0) * 0.28, -0.14, 0.14), dt * 3.0)
	cam.position = Vector3(-1.8 + sin(_t * 0.18) * 0.6, 3.4 + sin(_t * 0.31) * 0.18, 2.2 + cos(_t * 0.15) * 0.4)
	cam.look_at(Vector3(5.5 + sin(_t * 0.12) * 0.4, 1.45, -18.0))
	for g in gulls:
		g["a"] = float(g["a"]) + dt * float(g["spd"])
		var a := float(g["a"]); var r := float(g["r"])
		var n: Node3D = g["node"]
		n.position = Vector3(12.0 + cos(a) * r, float(g["y"]) + sin(a * 2.0) * 0.6, -28.0 + sin(a) * r)
		n.rotation.y = -a
