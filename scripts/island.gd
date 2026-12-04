class_name Island
extends Node3D
## Procedural island: analytical height function, terrain mesh, collision and resource nodes.

var idx := 0
var biome := "beach"
var radius := 40.0
var peak := 8.0
var seed_ := 0
var noise := FastNoiseLite.new()
var shape_noise := FastNoiseLite.new()
var resources := {}       # res_id -> {"kind", "pos", "node", "alive"}
var spawn_points := []    # land points for animals
var beach_points := []
var terrain_mat: ShaderMaterial

const STEP := 1.5
const RES_KINDS := {
	"palm": {"models": ["palm0", "palm1", "palm2"], "hits": 3},
	"rock": {"models": ["rock0", "rock1", "rock2"], "hits": 3},
	"ore": {"models": ["ore_rock"], "hits": 4},
	"bush": {"models": ["bush"], "hits": 1},
	"sapling": {"models": ["sapling"], "hits": 1},
	"berry": {"models": ["bush_berry"], "hits": 1},
	"oyster": {"models": ["oyster_bed"], "hits": 1},
	"seacuke": {"models": ["sea_cucumber"], "hits": 1},
	"obsidian": {"models": ["obsidian_rock"], "hits": 4},
	"clay": {"models": ["clay_deposit"], "hits": 1},
	"mangrove": {"models": ["mangrove0", "mangrove1"], "hits": 3},
	"urchin": {"models": ["urchin"], "hits": 1},   # --- M19 hazards: sea urchins (world.gd places them, knife / spear harvest)
}

## Wind sway per plant kind (model units, normal wind):
## [bend_amp, bend_pow, bend_freq, flutter_amp, flutter_freq, flutter_len, flutter_pivot_y (fraction of height, -1 = palm crown), aabb_margin]
const FOLIAGE := {
	"palm": [0.17, 2.2, 0.7, 0.11, 1.8, 3.2, -1.0, 2.0],
	"mangrove": [0.1, 2.0, 0.8, 0.06, 2.1, 2.8, 0.62, 1.4],
	"bush": [0.05, 1.3, 1.5, 0.035, 2.4, 0.8, 0.2, 0.6],
	"berry": [0.05, 1.3, 1.5, 0.035, 2.4, 0.8, 0.2, 0.6],
	"sapling": [0.08, 1.5, 1.4, 0.04, 2.6, 1.0, 0.25, 0.8],
	"grass": [0.075, 1.4, 2.0, 0.025, 4.0, 0.6, 0.0, 0.7],
	"fern": [0.05, 1.2, 1.6, 0.04, 2.6, 0.9, 0.1, 0.6],
}
const GUST_TILE := 70.0   # metres per gust-noise tile
## The foliage clock wind_time wraps every WIND_WRAP s. The shader's sines run at bend_freq x {1, 2.3, 0.77}
## and flutter_freq x {1, 1.37, 0.83}; with both base frequencies on a 0.1 rad/s grid (FOL_FREQ_STEP) each
## of them completes a whole number of cycles in 2000*PI s, so the wrap is seamless (no snap of every plant).
const WIND_WRAP := TAU * 1000.0
const FOL_FREQ_STEP := 0.1

func _ready() -> void:
	set_process(false)   # island 0 drives the foliage wind (see build)

func setup(i: int, center: Vector2, r: float, pk: float, s: int) -> void:
	idx = i; radius = r; peak = pk; seed_ = s
	name = "Island%d" % i
	position = Vector3(center.x, 0, center.y)
	noise.seed = s; noise.frequency = 0.035; noise.fractal_octaves = 4
	shape_noise.seed = s + 11; shape_noise.frequency = 0.9

func height_local(x: float, z: float) -> float:
	var ang := atan2(z, x)
	var rr := radius * (1.0 + 0.28 * shape_noise.get_noise_2d(cos(ang) * 1.3, sin(ang) * 1.3))
	var d := sqrt(x * x + z * z) / rr
	var s := 1.0 - d
	var h: float
	if s > -0.05:
		h = lerpf(-2.5, peak, smoothstep(-0.05, 0.7, s))
		h += noise.get_noise_2d(x, z) * (1.0 if biome in ["mangrove", "sandbar"] else 4.0) * smoothstep(0.1, 0.6, s)
		h += -0.5 * (1.0 - smoothstep(0.0, 0.25, absf(s - 0.12)))
		if biome == "volcanic":
			h -= peak * 0.55 * smoothstep(0.78, 0.95, s)   # crater
	elif s > -0.5:
		h = -2.5 - 4.0 * smoothstep(-0.05, -0.5, s)
		h += noise.get_noise_2d(x * 2.0, z * 2.0) * 1.6 * smoothstep(-0.05, -0.2, s)
	else:
		h = lerpf(-6.5, Game.SEA_FLOOR, smoothstep(-0.5, -0.75, s))
	return h

func height_world(wx: float, wz: float) -> float:
	return height_local(wx - position.x, wz - position.z)

func extent() -> float:
	return radius * 2.3

func build() -> void:
	var half := int(ceil(extent() / STEP))
	var n := half * 2 + 1
	var heights := PackedFloat32Array()
	heights.resize(n * n)
	for j in n:
		for i in n:
			heights[j * n + i] = height_local((i - half) * STEP, (j - half) * STEP)
	_m19_h = heights; _m19_n = n; _m19_half = half   # --- M19 reef: the drawn terrain (reef placement, sea depth map)
	# ---- mesh
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	st.set_custom_format(0, SurfaceTool.CUSTOM_RGBA_FLOAT)
	var sand := Color(0.93, 0.87, 0.7)
	var wet := Color(0.62, 0.55, 0.4)
	var grass := Color(0.33, 0.55, 0.2)
	var grass2 := Color(0.42, 0.6, 0.24)
	if biome == "jungle":
		grass = Color(0.2, 0.45, 0.14); grass2 = Color(0.28, 0.52, 0.16)
	elif biome == "rocky":
		grass = Color(0.45, 0.5, 0.3); grass2 = Color(0.52, 0.5, 0.42)
	var rock := Color(0.5, 0.48, 0.44)
	if biome == "volcanic":
		sand = Color(0.3, 0.28, 0.27); wet = Color(0.2, 0.19, 0.19)
		grass = Color(0.29, 0.33, 0.2); grass2 = Color(0.26, 0.25, 0.23); rock = Color(0.17, 0.16, 0.16)
	elif biome == "mangrove":
		sand = Color(0.5, 0.42, 0.3); wet = Color(0.36, 0.3, 0.22)
		grass = Color(0.22, 0.36, 0.14); grass2 = Color(0.3, 0.4, 0.18)
	elif biome == "sandbar":
		sand = Color(0.95, 0.89, 0.72); grass = sand; grass2 = sand
	var verts := PackedVector3Array(); verts.resize(n * n)
	var cols := PackedColorArray(); cols.resize(n * n)
	var wts := PackedColorArray(); wts.resize(n * n)   # material weights: sand, grass, rock, mud
	for j in n:
		for i in n:
			var h := heights[j * n + i]
			var x := (i - half) * STEP
			var z := (j - half) * STEP
			verts[j * n + i] = Vector3(x, h, z)
			var hx := heights[j * n + mini(i + 1, n - 1)] - heights[j * n + maxi(i - 1, 0)]
			var hz := heights[mini(j + 1, n - 1) * n + i] - heights[maxi(j - 1, 0) * n + i]
			var slope := Vector2(hx, hz).length() / (2.0 * STEP)
			var c: Color
			var wsand := 1.0; var wgrass := 0.0; var wrock := 0.0; var wmud := 0.0
			if h < -0.4: wsand = 1.0
			elif h >= 1.4:
				wgrass = clampf((h - 1.4) / 0.8, 0, 1) if biome != "sandbar" else 0.0
				wsand = 1.0 - wgrass
			if biome == "mangrove" and h > -0.6 and h < 1.8: wmud = clampf(1.0 - absf(h - 0.4) / 1.4, 0, 1)
			if slope > 0.75 and h > 0.5: wrock = clampf((slope - 0.75) * 3.0, 0, 1)
			if biome == "volcanic" and h > peak * 0.35: wrock = maxf(wrock, clampf((h - peak * 0.35) / (peak * 0.2), 0, 1))
			if biome == "rocky" and h > 2.0: wrock = maxf(wrock, clampf(noise.get_noise_2d(x * 1.5, z * 1.5) * 1.5 + 0.2, 0, 0.8))
			wts[j * n + i] = Color(wsand, wgrass, wrock, wmud)
			if h < -0.4: c = wet.lerp(Color(0.5, 0.47, 0.36) if biome != "volcanic" else Color(0.28, 0.27, 0.26), clampf(-h / 8.0, 0, 1))
			elif h < 1.4: c = sand
			else:
				var g := grass.lerp(grass2, noise.get_noise_2d(x * 3.0, z * 3.0) * 0.5 + 0.5)
				c = sand.lerp(g, clampf((h - 1.4) / 0.8, 0, 1))
			if slope > 0.75 and h > 0.5: c = c.lerp(rock, clampf((slope - 0.75) * 3.0, 0, 1))
			if biome == "volcanic" and h > peak * 0.35: c = c.lerp(rock, clampf((h - peak * 0.35) / (peak * 0.2), 0, 1))
			cols[j * n + i] = c
	for j in n - 1:
		for i in n - 1:
			var a := j * n + i
			var idxs := [a, a + 1, a + n, a + 1, a + n + 1, a + n]
			for k in idxs:
				st.set_color(cols[k])
				st.set_custom(0, wts[k])
				st.add_vertex(verts[k])
	st.generate_normals()
	var mesh := st.commit()
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	var mat := ShaderMaterial.new()
	mat.shader = preload("res://shaders/terrain.gdshader")
	mat.set_shader_parameter("noise_tex", Island.detail_noise())
	for tn in ["sand", "grass", "rock", "mud", "rocktop"]:   # --- M18 terrain: + rocktop (rock seen from above)
		mat.set_shader_parameter(tn + "_alb", load("res://assets/textures/%s_albedo.png" % tn))
		mat.set_shader_parameter(tn + "_nrm", load("res://assets/textures/%s_normal.png" % tn))
	mi.material_override = mat
	terrain_mat = mat
	add_child(mi)
	# ---- collision
	var body := StaticBody3D.new()
	body.collision_layer = 1
	body.set_meta("terrain", true)
	var cs := CollisionShape3D.new()
	var hm := HeightMapShape3D.new()
	hm.map_width = n; hm.map_depth = n
	var hs := PackedFloat32Array(); hs.resize(heights.size())
	for i in heights.size(): hs[i] = heights[i] / STEP
	hm.map_data = hs
	cs.shape = hm
	cs.scale = Vector3.ONE * STEP
	body.add_child(cs)
	add_child(body)
	_place_resources()
	if idx == 0 and _fol_state > 0:
		_wind_src = get_parent()
		set_process(true)
	if biome == "volcanic":
		_add_smoke()
		var lava := MeshInstance3D.new()
		var cm := CylinderMesh.new(); cm.top_radius = radius * 0.14; cm.bottom_radius = radius * 0.14; cm.height = 0.4
		var lm := StandardMaterial3D.new()
		lm.albedo_color = Color(1.0, 0.35, 0.05); lm.emission_enabled = true; lm.emission = Color(1.0, 0.4, 0.08); lm.emission_energy_multiplier = 3.0
		cm.material = lm
		lava.mesh = cm
		var ch := height_local(0, 0)
		lava.position = Vector3(0, ch + 0.25, 0)
		add_child(lava)
		var ll := OmniLight3D.new()
		ll.light_color = Color(1.0, 0.45, 0.15); ll.light_energy = 4.0; ll.omni_range = radius * 0.5
		ll.position = Vector3(0, ch + 3.0, 0)
		add_child(ll)

func _add_smoke() -> void:
	var sm := GPUParticles3D.new()
	sm.amount = 60; sm.lifetime = 14.0; sm.preprocess = 14.0
	sm.position = Vector3(0, height_local(0, 0) + 1.0, 0)
	sm.visibility_aabb = AABB(Vector3(-40, -5, -40), Vector3(80, 90, 80))
	var pm := ParticleProcessMaterial.new()
	pm.direction = Vector3(0.2, 1, 0); pm.spread = 12.0
	pm.initial_velocity_min = 2.0; pm.initial_velocity_max = 3.5
	pm.gravity = Vector3(0.6, 0.3, 0.2)
	pm.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_SPHERE; pm.emission_sphere_radius = 3.0
	pm.scale_min = 3.0; pm.scale_max = 6.0
	var cr := Curve.new(); cr.add_point(Vector2(0, 0.4)); cr.add_point(Vector2(1, 1.6))
	var ct := CurveTexture.new(); ct.curve = cr; pm.scale_curve = ct
	var gr := Gradient.new(); gr.set_color(0, Color(0.25, 0.23, 0.22, 0.85)); gr.set_color(1, Color(0.55, 0.55, 0.55, 0.0))
	var gt := GradientTexture1D.new(); gt.gradient = gr; pm.color_ramp = gt
	sm.process_material = pm
	var q := QuadMesh.new(); q.size = Vector2(2, 2)
	var m := StandardMaterial3D.new()
	m.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.vertex_color_use_as_albedo = true
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	var img := Image.create(32, 32, false, Image.FORMAT_RGBA8)
	for y in 32:
		for x in 32:
			var d := Vector2(x - 15.5, y - 15.5).length() / 15.5
			img.set_pixel(x, y, Color(1, 1, 1, clampf(1.0 - d, 0.0, 1.0) ** 1.5))
	m.albedo_texture = ImageTexture.create_from_image(img)
	q.material = m
	sm.draw_pass_1 = q
	add_child(sm)

static var _noise_tex: NoiseTexture2D
static func detail_noise() -> NoiseTexture2D:
	if _noise_tex == null:
		_noise_tex = NoiseTexture2D.new()
		_noise_tex.seamless = true; _noise_tex.width = 256; _noise_tex.height = 256; _noise_tex.generate_mipmaps = true
		var fn := FastNoiseLite.new(); fn.frequency = 0.03; fn.fractal_octaves = 4
		_noise_tex.noise = fn
	return _noise_tex

func _scatter_reef(rng: RandomNumberGenerator) -> void:
	var kinds := {"coral_branch0": 0.03, "coral_branch1": 0.025, "coral_branch2": 0.025, "coral_brain": 0.015, "coral_fan": 0.015,
		"kelp": 0.02, "starfish": 0.01, "shell": 0.012, "rock0": 0.004}
	var ext := extent()
	var area := PI * ext * ext
	for kind in kinds:
		var xf := []
		var n := int(area * kinds[kind])
		for i in n:
			var a := rng.randf() * TAU
			var r := sqrt(rng.randf()) * ext
			var x := cos(a) * r; var z := sin(a) * r
			var h := height_local(x, z)
			var lo := -12.0 if kind == "kelp" else -8.0
			var hi := -1.2 if kind != "starfish" and kind != "shell" else -0.3
			if h < lo or h > hi: continue
			var sc := rng.randf_range(1.2, 2.6) if kind.begins_with("coral") else rng.randf_range(0.8, 1.5)
			if kind == "rock0": sc = rng.randf_range(0.5, 1.6)
			if kind == "kelp": sc = clampf((-h - 1.0) / 5.5, 0.15, 1.2)
			xf.append(Transform3D(Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3.ONE * sc), Vector3(x, h - 0.05, z)))
		# --- M19 reef: the v18 scatter only runs to draw the same numbers from the island RNG (every resource id stays
		# where it was); the reef itself is built by m19_build_reef (own RNG, clients only, near the camera)
		m19_old_count += xf.size()
		if M19_REEF: continue
		# --- end M19 reef
		if xf.is_empty(): continue
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.mesh = Game.model_mesh(kind)
		mm.instance_count = xf.size()
		for i in xf.size(): mm.set_instance_transform(i, xf[i])
		var mmi := MultiMeshInstance3D.new()
		mmi.multimesh = mm
		mmi.visibility_range_end = 120.0
		mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(mmi)

func _place_resources() -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_ * 31 + 7
	_scatter_reef(rng)
	var counts := {"palm": int(radius * 0.45), "rock": int(radius * 0.18), "bush": int(radius * 0.2), "berry": int(radius * 0.14), "ore": 1, "sapling": int(radius * 0.25), "clay": 2}
	match biome:
		"volcanic": counts = {"palm": int(radius * 0.12), "rock": int(radius * 0.15), "bush": int(radius * 0.08), "berry": int(radius * 0.04), "ore": int(radius * 0.05), "sapling": int(radius * 0.08), "obsidian": int(radius * 0.15) + 3}
		"mangrove": counts = {"mangrove": int(radius * 0.9), "palm": int(radius * 0.1), "bush": int(radius * 0.35), "berry": int(radius * 0.15), "sapling": int(radius * 0.3), "rock": 2, "clay": int(radius * 0.15) + 2}
		"sandbar": counts = {"palm": 2, "rock": 1, "bush": 1}
		"jungle": counts = {"palm": int(radius * 0.7), "rock": int(radius * 0.1), "bush": int(radius * 0.4), "berry": int(radius * 0.3), "ore": 0, "sapling": int(radius * 0.4), "clay": int(radius * 0.06) + 1}
		"rocky": counts = {"palm": int(radius * 0.15), "rock": int(radius * 0.35), "bush": int(radius * 0.1), "berry": int(radius * 0.05), "ore": int(radius * 0.12) + 2, "sapling": int(radius * 0.1)}
	var k := 0
	for kind in counts:
		var placed := 0
		var tries := 0
		while placed < counts[kind] and tries < 400:
			tries += 1
			var a := rng.randf() * TAU
			var r := sqrt(rng.randf()) * radius * 0.95
			var p := Vector2(cos(a) * r, sin(a) * r)
			var h := height_local(p.x, p.y)
			if kind == "mangrove":
				r = sqrt(rng.randf()) * radius * 1.15
				p = Vector2(cos(a) * r, sin(a) * r)
				h = height_local(p.x, p.y)
				if h < -1.2 or h > 2.2: continue
			elif h < 0.6 or (kind == "palm" and h > 9.0): continue
			var ok := true
			for other in resources.values():
				if Vector2(other["pos"].x, other["pos"].z).distance_to(p) < 3.0:
					ok = false; break
			if not ok: continue
			var id := "%d_%d" % [idx, k]
			k += 1
			placed += 1
			var model: String = RES_KINDS[kind]["models"][rng.randi() % RES_KINDS[kind]["models"].size()]
			resources[id] = {"kind": kind, "pos": Vector3(p.x, h, p.y), "model": model, "yaw": rng.randf() * TAU,
				"scale": rng.randf_range(0.85, 1.2), "alive": true, "node": null}
			_spawn_res_node(id)
	# seabed pickups (diving)
	var under_counts := {"oyster": int(radius * 0.25) + 3, "seacuke": int(radius * 0.2) + 2}
	for kind in under_counts:
		var placed := 0
		var tries := 0
		var ext := extent()
		while placed < under_counts[kind] and tries < 400:
			tries += 1
			var a := rng.randf() * TAU
			var r := sqrt(rng.randf()) * ext
			var p := Vector2(cos(a) * r, sin(a) * r)
			var h := height_local(p.x, p.y)
			if h > -1.8 or h < -11.0: continue
			var id := "%d_%d" % [idx, k]
			k += 1
			placed += 1
			resources[id] = {"kind": kind, "pos": Vector3(p.x, h, p.y), "model": RES_KINDS[kind]["models"][0], "yaw": rng.randf() * TAU,
				"scale": rng.randf_range(0.9, 1.3), "alive": true, "node": null}
			_spawn_res_node(id)
	# animal spawn points
	for i in 20:
		var a := rng.randf() * TAU
		var r := sqrt(rng.randf()) * radius * 0.7
		var h := height_local(cos(a) * r, sin(a) * r)
		if h > 1.0:
			spawn_points.append(Vector3(cos(a) * r, h, sin(a) * r))
	beach_points = []
	for i in 30:
		var a := rng.randf() * TAU
		for rr in [1.05, 1.0, 0.95, 0.9, 0.85, 0.8, 0.75, 0.7, 0.65, 0.6]:
			var ang := atan2(sin(a), cos(a))
			var rad: float = radius * (1.0 + 0.28 * shape_noise.get_noise_2d(cos(ang) * 1.3, sin(ang) * 1.3)) * rr
			var h := height_local(cos(a) * rad, sin(a) * rad)
			if h > 0.2 and h < 1.6:
				beach_points.append(Vector3(cos(a) * rad, h, sin(a) * rad)); break
	# grass clutter (visual only)
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.mesh = Island.foliage_mesh("grass", "grass")
	var xf := []
	for i in int(radius * radius * 0.11):
		var a := rng.randf() * TAU
		var r := sqrt(rng.randf()) * radius
		var x := cos(a) * r; var z := sin(a) * r
		var h := height_local(x, z)
		if h > 1.8:
			xf.append(Transform3D(Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3.ONE * rng.randf_range(0.7, 1.4)), Vector3(x, h - 0.05, z)))
	mm.instance_count = xf.size()
	for i in xf.size(): mm.set_instance_transform(i, xf[i])
	var mmi := MultiMeshInstance3D.new()
	mmi.multimesh = mm
	mmi.visibility_range_end = 140.0
	mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(mmi)
	# ferns and low jungle plants (visual only)
	if biome != "sandbar":
		var fm := MultiMesh.new()
		fm.transform_format = MultiMesh.TRANSFORM_3D
		fm.mesh = Island.foliage_mesh("fern", "fern")
		var fx := []
		var dens: float = {"jungle": 0.03, "mangrove": 0.02, "volcanic": 0.004, "rocky": 0.006}.get(biome, 0.014)
		for i in int(radius * radius * dens):
			var a := rng.randf() * TAU
			var r := sqrt(rng.randf()) * radius
			var x := cos(a) * r; var z := sin(a) * r
			var h := height_local(x, z)
			if h > 1.7:
				fx.append(Transform3D(Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3.ONE * rng.randf_range(0.8, 1.6)), Vector3(x, h - 0.05, z)))
		fm.instance_count = fx.size()
		for i in fx.size(): fm.set_instance_transform(i, fx[i])
		var fmi := MultiMeshInstance3D.new()
		fmi.multimesh = fm
		fmi.visibility_range_end = 160.0
		add_child(fmi)

func _spawn_res_node(id: String) -> void:
	var r: Dictionary = resources[id]
	var body := StaticBody3D.new()
	body.collision_layer = 1
	body.position = r["pos"]
	body.rotation.y = r["yaw"]
	body.set_meta("res_id", id)
	body.set_meta("res_kind", r["kind"])
	var mi := MeshInstance3D.new()
	mi.mesh = Island.foliage_mesh(r["model"], r["kind"]) if FOLIAGE.has(r["kind"]) else Game.model_mesh(r["model"])
	mi.scale = Vector3.ONE * r["scale"]
	mi.visibility_range_end = 420.0
	body.add_child(mi)
	var cs := CollisionShape3D.new()
	match r["kind"]:
		"palm":
			var c := CylinderShape3D.new(); c.radius = 0.3; c.height = 4.0
			cs.shape = c; cs.position = Vector3(0, 2.0, 0)
		"mangrove":
			var c := CylinderShape3D.new(); c.radius = 0.35; c.height = 5.0
			cs.shape = c; cs.position = Vector3(0, 2.0, 0)
		"rock", "ore", "obsidian":
			var s := SphereShape3D.new(); s.radius = 1.0 * r["scale"]
			cs.shape = s; cs.position = Vector3(0, 0.2, 0)
		"oyster", "seacuke":
			var s := SphereShape3D.new(); s.radius = 0.45
			cs.shape = s; cs.position = Vector3(0, 0.15, 0)
		"urchin":   # --- M19 hazards: a small ball of spines on the rock (the sting is a distance check, see world.gd)
			var s := SphereShape3D.new(); s.radius = 0.17 * float(r["scale"])
			cs.shape = s; cs.position = Vector3(0, 0.08 * float(r["scale"]), 0)
		_:
			var s := SphereShape3D.new(); s.radius = 0.6
			cs.shape = s; cs.position = Vector3(0, 0.5, 0)
	body.add_child(cs)
	add_child(body)
	r["node"] = body

func set_res_alive(id: String, alive: bool) -> void:
	if not resources.has(id): return
	var r: Dictionary = resources[id]
	if r["alive"] == alive: return
	r["alive"] = alive
	if alive:
		_spawn_res_node(id)
	elif r["node"]:
		r["node"].queue_free()
		r["node"] = null

# ================================================================== foliage wind (M15)
static var _fol_state := 0          # 0 not set up, 1 active, -1 off (dedicated server / --nofoliage)
static var _fol_meshes := {}        # model -> ArrayMesh copy with foliage materials
static var _fol_shaders := {}       # variant key -> Shader
static var _fol_gust: NoiseTexture2D
static var _wind_time := 0.0
static var _wind_scroll := Vector2.ZERO
var _wind_src: Node = null

static func _fol_setup() -> bool:
	if _fol_state != 0: return _fol_state > 0
	_fol_state = -1
	if Game.dedicated or OS.get_cmdline_user_args().has("--nofoliage"): return false
	# global uniforms must exist before the shader is parsed
	var globals := [["wind_strength", RenderingServer.GLOBAL_VAR_TYPE_FLOAT, 1.0], ["wind_dir", RenderingServer.GLOBAL_VAR_TYPE_VEC2, Vector2(1, 0)],
		["wind_time", RenderingServer.GLOBAL_VAR_TYPE_FLOAT, 0.0], ["wind_scroll", RenderingServer.GLOBAL_VAR_TYPE_VEC2, Vector2.ZERO]]
	for gp in globals:
		if not ProjectSettings.has_setting("shader_globals/" + str(gp[0])):
			RenderingServer.global_shader_parameter_add(gp[0], gp[1], gp[2])
	var base: Shader = load("res://shaders/foliage.gdshader")
	_fol_shaders["0"] = base
	_fol_gust = NoiseTexture2D.new()
	_fol_gust.seamless = true; _fol_gust.width = 128; _fol_gust.height = 128
	var fn := FastNoiseLite.new(); fn.seed = 913; fn.frequency = 0.022; fn.fractal_octaves = 2
	_fol_gust.noise = fn
	_fol_state = 1
	return true

static func _fol_shader(dbl: bool, scissor: bool) -> Shader:
	var key := ("d" if dbl else "") + ("s" if scissor else "")
	if key == "": key = "0"
	if not _fol_shaders.has(key):
		var defs := ""
		if dbl: defs += "\n#define FOL_DOUBLE"
		if scissor: defs += "\n#define FOL_SCISSOR"
		var sh := Shader.new()
		sh.code = (_fol_shaders["0"] as Shader).code.replace("shader_type spatial;", "shader_type spatial;" + defs)
		_fol_shaders[key] = sh
	return _fol_shaders[key]

## Copy of a vegetation model whose surfaces sway in the wind (cached per model, shared by all instances).
static func foliage_mesh(model: String, kind: String) -> Mesh:
	var raw := Game.model_mesh(model)
	if not (raw is ArrayMesh) or not FOLIAGE.has(kind) or not _fol_setup(): return raw
	if _fol_meshes.has(model): return _fol_meshes[model]
	var src := raw as ArrayMesh
	var prof: Array = FOLIAGE[kind]
	var mesh: ArrayMesh = src.duplicate()
	var ab := src.get_aabb()
	var hgt := maxf(ab.end.y, 0.2)
	var pivot := Vector3(0, hgt * float(prof[6]), 0)
	if float(prof[6]) < 0.0:
		pivot = _crown_centre(src, hgt)
	for i in mesh.get_surface_count():
		var b := src.surface_get_material(i) as BaseMaterial3D
		if b == null: continue
		var nm := b.resource_name.to_lower()
		if nm == "": nm = src.surface_get_name(i).to_lower()
		var leaf := nm.contains("leaf") or nm.contains("blade") or nm.contains("berr") or (nm == "" and b.cull_mode == BaseMaterial3D.CULL_DISABLED)
		var scissor := b.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED
		var m := ShaderMaterial.new()
		m.shader = _fol_shader(b.cull_mode == BaseMaterial3D.CULL_DISABLED, scissor)
		m.set_shader_parameter("albedo", b.albedo_color)
		m.set_shader_parameter("texture_albedo", b.albedo_texture)
		if b.normal_enabled and b.normal_texture:
			m.set_shader_parameter("texture_normal", b.normal_texture)
			m.set_shader_parameter("normal_scale", b.normal_scale)
		else:
			m.set_shader_parameter("normal_scale", 0.0)
		m.set_shader_parameter("roughness", b.roughness)
		m.set_shader_parameter("metallic", b.metallic)
		m.set_shader_parameter("specular", b.metallic_specular)
		m.set_shader_parameter("uv1_scale", Vector2(b.uv1_scale.x, b.uv1_scale.y))
		m.set_shader_parameter("uv1_offset", Vector2(b.uv1_offset.x, b.uv1_offset.y))
		m.set_shader_parameter("alpha_scissor", b.alpha_scissor_threshold)
		m.set_shader_parameter("gust_noise", _fol_gust)
		m.set_shader_parameter("gust_scale", 1.0 / GUST_TILE)
		m.set_shader_parameter("model_height", hgt)
		m.set_shader_parameter("bend_amp", prof[0])
		m.set_shader_parameter("bend_pow", prof[1])
		m.set_shader_parameter("bend_freq", snappedf(float(prof[2]), FOL_FREQ_STEP))
		m.set_shader_parameter("flutter_amp", prof[3] if leaf else 0.0)
		m.set_shader_parameter("flutter_freq", snappedf(float(prof[4]), FOL_FREQ_STEP))
		m.set_shader_parameter("flutter_len", prof[5])
		m.set_shader_parameter("flutter_pivot", pivot)
		mesh.surface_set_material(i, m)
	# swaying crowns leave the static bounds: grow them so culling and shadows stay right
	mesh.custom_aabb = ab.grow(float(prof[7]))
	_fol_meshes[model] = mesh
	return mesh

## Centre of a palm crown (where the fronds attach), from the crown or the top of the trunk.
static func _crown_centre(mesh: ArrayMesh, hgt: float) -> Vector3:
	var best := -1
	for i in mesh.get_surface_count():
		var sn := mesh.surface_get_name(i).to_lower()
		if sn.contains("crown"): best = i; break
		if sn.contains("trunk"): best = i
	if best < 0: return Vector3(0, hgt * 0.85, 0)
	var verts: PackedVector3Array = mesh.surface_get_arrays(best)[Mesh.ARRAY_VERTEX]
	if verts.is_empty(): return Vector3(0, hgt * 0.85, 0)
	var top := -1e9
	for v in verts: top = maxf(top, v.y)
	var sum := Vector3.ZERO
	var n := 0
	for v in verts:
		if v.y > top - 0.6:
			sum += v; n += 1
	return sum / float(n)

## Push the wind state to the foliage shaders (once per frame, from island 0).
static func foliage_wind(strength: float, dir: Vector2, dt: float) -> void:
	if _fol_state <= 0: return
	dt = minf(dt, 0.1)
	var gale := clampf((strength - 1.0) / 0.7, 0.0, 1.5)
	_wind_time = fmod(_wind_time + dt * (1.0 + gale * 0.8), WIND_WRAP)
	if dir.length_squared() < 0.0001: dir = Vector2(1, 0)
	dir = dir.normalized()
	_wind_scroll = (_wind_scroll + dir * dt * (4.0 + gale * 8.0) / GUST_TILE).posmod(1.0)
	RenderingServer.global_shader_parameter_set("wind_strength", strength)
	RenderingServer.global_shader_parameter_set("wind_dir", dir)
	RenderingServer.global_shader_parameter_set("wind_time", _wind_time)
	RenderingServer.global_shader_parameter_set("wind_scroll", _wind_scroll)

func _process(dt: float) -> void:
	var ws := 1.0
	var wd := Vector2(1, 0)
	if _wind_src and _wind_src.has_method("wind_strength"):
		ws = _wind_src.wind_strength()
		wd = _wind_src.wind_dir()
	Island.foliage_wind(ws, wd, dt)

# ================================================================== reef (M19)
# --- M19 reef ------------------------------------------------------------------------------------------------
## Lush reefs: clustered coral gardens on the shelf (rock outcrops as anchors, sand channels between the clusters,
## the species changing with depth), seagrass meadows on the sandy shallows, kelp on the drop-off, sponges and fans
## deeper down, shells, starfish and urchins on the sand. Pure decoration: built on clients only (never on the
## dedicated server), when the camera comes near (scripts/reef_life.gd), from an RNG of its own, so the island RNG
## and every resource id stay as they were. Drawn as MultiMeshes per model and chunk with visibility ranges.
const M19_REEF := true
const M19_CH_BIG := 32.0          # chunk size (m) for corals, sponges, rocks, kelp
const M19_CH_SMALL := 16.0        # ... for seagrass, shells, starfish, urchins, anemones, clams
const M19_SMALL := ["seagrass", "urchin", "starfish", "shell", "anemone", "clam_giant"]
const M19_TROUGH := -0.8          # every top stays below the deepest wave trough (the waves sum to 0.7 m)
## garden species: model, min depth, max depth, weight, scale min, scale max, tilt (share of the slope)
const M19_GARDEN := [
	["coral_table", 3.0, 10.0, 1.0, 0.8, 1.7, 0.3],
	["coral_staghorn", 2.2, 10.0, 1.5, 0.9, 2.0, 0.5],
	["coral_brain", 1.8, 12.0, 1.0, 0.6, 1.5, 0.8],
	["coral_soft", 2.5, 14.0, 1.3, 1.0, 2.3, 0.5],
	["coral_branch0", 2.0, 10.0, 0.35, 1.0, 2.0, 0.5],
	["coral_branch1", 2.0, 10.0, 0.35, 1.0, 2.0, 0.5],
	["coral_branch2", 3.0, 11.0, 0.3, 1.0, 1.9, 0.5],   # the old branch corals are dense meshes: fewer of them
	["sponge_tube", 5.0, 22.0, 0.8, 0.8, 1.8, 0.2],
	["sponge_barrel", 6.5, 24.0, 0.55, 0.8, 1.8, 0.3],
	["coral_fan", 5.0, 22.0, 0.7, 0.9, 2.0, 0.2],
	["anemone", 1.5, 12.0, 0.5, 0.9, 1.8, 0.6],
	["clam_giant", 2.0, 10.0, 0.12, 0.8, 1.3, 0.8],
	["urchin", 1.2, 16.0, 0.25, 0.8, 1.4, 1.0],
]
## sway profiles (scripts: shaders/reef_sway.gdshader): amplitude (share of the model height), height power,
## frequency (rad/s), twist (rad at the top), backlight
const M19_SWAY := {
	"seagrass": [0.24, 1.3, 1.2, 0.0, 0.35],
	"kelp": [0.08, 1.2, 0.55, 0.9, 0.3],
	"anemone": [0.14, 1.8, 1.5, 0.0, 0.25],
	"coral_soft": [0.05, 1.8, 0.9, 0.0, 0.15],
	"coral_fan": [0.03, 2.0, 0.7, 0.0, 0.2],
}
## visibility range (m) at view distance 1 (chunk centre to camera; half a chunk diagonal is added)
## (the under-water fog closes at 70 m; small, dense models go first)
const M19_VIS := {"seagrass": 38.0, "urchin": 30.0, "starfish": 22.0, "shell": 22.0, "anemone": 40.0, "clam_giant": 44.0,
	"coral_soft": 48.0, "coral_branch0": 50.0, "coral_branch1": 50.0, "coral_branch2": 50.0,
	"rock_reef": 110.0, "kelp": 110.0, "rock0": 100.0}
const M19_VIS_DEFAULT := 72.0
const M19_SHADOW := ["rock_reef", "coral_table", "coral_brain", "sponge_barrel"]
const M19_QUALITY := [0.35, 0.6, 0.85, 1.0]   # share of the instances drawn per Game.quality
var _m19_h := PackedFloat32Array()
var _m19_n := 0
var _m19_half := 0
var m19_old_count := 0            # what the v18 scatter put on this island (tests)
var m19_built := false
var m19_counts := {}              # model -> instances placed
var m19_clusters: Array = []      # world Vector4(x, top y, z, radius): coral heads (reef fish gather there)
var m19_meadows: Array = []       # world Vector4(x, ground y, z, radius): seagrass patches
var m19_exclude: Array = []       # world Vector4(x, y, z, radius) kept clear (caves, wrecks, lairs), set by World
var _m19_nodes: Array = []        # MultiMeshInstance3D
static var _m19_state := 0
static var _m19_shaders := {}
static var _m19_parts := {}       # model -> [[reef mesh, part transform, aabb in model space], ...]

static func m19_setup() -> bool:
	if _m19_state != 0: return _m19_state > 0
	_m19_state = -1
	if Game.dedicated: return false
	for gp in [["m19_reef_time", 0.0], ["m19_reef_surge", 1.0]]:
		if not ProjectSettings.has_setting("shader_globals/" + str(gp[0])):
			RenderingServer.global_shader_parameter_add(gp[0], RenderingServer.GLOBAL_VAR_TYPE_FLOAT, gp[1])
	_m19_shaders["0"] = load("res://shaders/reef_sway.gdshader")
	_m19_state = 1
	return true

static func _m19_shader(dbl: bool, scissor: bool) -> Shader:
	var key := ("d" if dbl else "") + ("s" if scissor else "")
	if key == "": key = "0"
	if not _m19_shaders.has(key):
		var defs := ""
		if dbl: defs += "\n#define REEF_DOUBLE"
		if scissor: defs += "\n#define REEF_SCISSOR"
		var sh := Shader.new()
		sh.code = (_m19_shaders["0"] as Shader).code.replace("shader_type spatial;", "shader_type spatial;" + defs)
		_m19_shaders[key] = sh
	return _m19_shaders[key]

## The parts of a reef model with reef materials: [[mesh, transform in the model, aabb in the model], ...] (cached).
static func m19_parts(model: String) -> Array:
	if _m19_parts.has(model): return _m19_parts[model]
	var out := []
	var ps: PackedScene = Game.model_scene(model) if ResourceLoader.exists("res://assets/models/%s.glb" % model) else null
	if ps != null:
		var inst := ps.instantiate()
		_m19_collect(inst, Transform3D.IDENTITY, out, model)
		inst.free()
	_m19_parts[model] = out
	return out

static func _m19_collect(n: Node, xf: Transform3D, out: Array, model: String) -> void:
	var here := xf
	if n is Node3D: here = xf * (n as Node3D).transform
	if n is MeshInstance3D and (n as MeshInstance3D).mesh != null:
		var src: Mesh = (n as MeshInstance3D).mesh
		out.append([_m19_mesh(src, model), here, here * src.get_aabb()])
	for c in n.get_children(): _m19_collect(c, here, out, model)

static func _m19_mesh(src: Mesh, model: String) -> Mesh:
	if not (src is ArrayMesh) or not m19_setup(): return src
	var mesh: ArrayMesh = src.duplicate()
	var prof: Array = M19_SWAY.get(model, [])
	var hgt := maxf(src.get_aabb().end.y, 0.05)
	for i in mesh.get_surface_count():
		var b := src.surface_get_material(i) as BaseMaterial3D
		if b == null: continue
		var m := ShaderMaterial.new()
		m.shader = _m19_shader(b.cull_mode == BaseMaterial3D.CULL_DISABLED, b.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED)
		m.set_shader_parameter("albedo", b.albedo_color)
		m.set_shader_parameter("texture_albedo", b.albedo_texture if b.albedo_texture else Island._m19_white())
		if b.normal_enabled and b.normal_texture:
			m.set_shader_parameter("texture_normal", b.normal_texture)
			m.set_shader_parameter("normal_scale", b.normal_scale)
		m.set_shader_parameter("roughness", b.roughness)
		if b.roughness_texture:
			m.set_shader_parameter("texture_roughness", b.roughness_texture)
			var chans := [Vector4(1, 0, 0, 0), Vector4(0, 1, 0, 0), Vector4(0, 0, 1, 0), Vector4(0, 0, 0, 1), Vector4(0.333, 0.333, 0.333, 0)]
			m.set_shader_parameter("roughness_channel", chans[clampi(b.roughness_texture_channel, 0, 4)])
		m.set_shader_parameter("specular", b.metallic_specular)
		m.set_shader_parameter("uv1_scale", Vector2(b.uv1_scale.x, b.uv1_scale.y))
		m.set_shader_parameter("uv1_offset", Vector2(b.uv1_offset.x, b.uv1_offset.y))
		m.set_shader_parameter("alpha_scissor", b.alpha_scissor_threshold)
		m.set_shader_parameter("model_height", hgt)
		if prof.size() >= 5:
			m.set_shader_parameter("sway_amp", float(prof[0]) * hgt)
			m.set_shader_parameter("sway_pow", prof[1])
			m.set_shader_parameter("sway_freq", prof[2])
			m.set_shader_parameter("twist", prof[3])
			m.set_shader_parameter("backlight", prof[4])
		mesh.surface_set_material(i, m)
	if prof.size() >= 5: mesh.custom_aabb = src.get_aabb().grow(float(prof[0]) * hgt + 0.05)
	return mesh

static var _m19_white_tex: ImageTexture
static func _m19_white() -> ImageTexture:
	if _m19_white_tex == null:
		var img := Image.create(2, 2, false, Image.FORMAT_RGBA8); img.fill(Color.WHITE)
		_m19_white_tex = ImageTexture.create_from_image(img)
	return _m19_white_tex

## Height of the drawn terrain mesh (its triangles) at island-local x, z, with its gradient: Vector3(h, dh/dx, dh/dz).
func m19_ground(x: float, z: float) -> Vector3:
	if _m19_n < 2: return Vector3(height_local(x, z), 0, 0)
	var fx := x / STEP + _m19_half
	var fz := z / STEP + _m19_half
	var i := clampi(floori(fx), 0, _m19_n - 2)
	var j := clampi(floori(fz), 0, _m19_n - 2)
	var u := clampf(fx - i, 0.0, 1.0)
	var v := clampf(fz - j, 0.0, 1.0)
	var a := j * _m19_n + i
	var h00 := _m19_h[a]; var h10 := _m19_h[a + 1]
	var h01 := _m19_h[a + _m19_n]; var h11 := _m19_h[a + _m19_n + 1]
	# the mesh splits each quad along u + v = 1: (a, a+1, a+n) and (a+1, a+n+1, a+n)
	if u + v <= 1.0:
		return Vector3(h00 + (h10 - h00) * u + (h01 - h00) * v, (h10 - h00) / STEP, (h01 - h00) / STEP)
	return Vector3(h11 + (h01 - h11) * (1.0 - u) + (h10 - h11) * (1.0 - v), (h11 - h01) / STEP, (h11 - h10) / STEP)

func _m19_biome() -> Dictionary:
	match biome:
		"rocky": return {"coral": 0.75, "grass": 0.5, "kelp": 1.8, "rock": 0.95, "deep": 1.5, "urchin": 1.6}
		"volcanic": return {"coral": 0.45, "grass": 0.3, "kelp": 0.7, "rock": 0.95, "deep": 1.0, "urchin": 2.5}
		"mangrove": return {"coral": 0.35, "grass": 2.0, "kelp": 0.15, "rock": 0.3, "deep": 0.5, "urchin": 0.5}
		"sandbar": return {"coral": 1.3, "grass": 1.3, "kelp": 0.3, "rock": 0.5, "deep": 0.8, "urchin": 0.8}
		"jungle": return {"coral": 1.1, "grass": 1.0, "kelp": 0.5, "rock": 0.6, "deep": 1.0, "urchin": 1.0}
	return {"coral": 1.0, "grass": 1.0, "kelp": 0.5, "rock": 0.6, "deep": 1.0, "urchin": 1.0}

func _m19_rr(a: float) -> float:
	return radius * (1.0 + 0.28 * shape_noise.get_noise_2d(cos(a) * 1.3, sin(a) * 1.3))

## Model-space bounds of a reef model (all parts).
static func m19_aabb(model: String) -> AABB:
	var parts := m19_parts(model)
	if parts.is_empty(): return AABB(Vector3(-0.3, 0, -0.3), Vector3(0.6, 0.6, 0.6))   # model missing: never drawn
	var ab: AABB = parts[0][2]
	for k in range(1, parts.size()): ab = ab.merge(parts[k][2])
	return ab

## Placement on the drawn terrain: yaw, a tilt with the slope, sunk so the base reaches the lowest ground under its
## footprint; scaled down to stay under the wave troughs. Returns an empty Array when it does not fit.
func _m19_place(model: String, x: float, z: float, s: float, s_min: float, tilt: float, rng: RandomNumberGenerator, yaw := -1.0) -> Array:
	var ab := Island.m19_aabb(model)
	var foot := maxf(maxf(-ab.position.x, ab.end.x), maxf(-ab.position.z, ab.end.z))
	var hgt := maxf(ab.end.y, 0.05)
	var g := m19_ground(x, z)
	var sink := 0.0
	for attempt in 2:
		var r := foot * s * 0.85
		var lo := g.x
		for d in [Vector2(r, 0), Vector2(-r, 0), Vector2(0, r), Vector2(0, -r)]:
			lo = minf(lo, m19_ground(x + d.x, z + d.y).x)
		sink = g.x - lo + 0.03
		if sink > hgt * s * 0.6 + 0.03: return []   # would be buried more than half on this slope
		if g.x - sink + hgt * s <= M19_TROUGH: break
		if attempt == 1: return []
		s = (M19_TROUGH - lo + 0.03) / hgt * 0.97
		if s < s_min: return []
	for e in m19_exclude:
		var ev: Vector4 = e
		if Vector2(x + _m19_pos.x - ev.x, z + _m19_pos.z - ev.z).length() < ev.w: return []
	var b := Basis(Vector3.UP, yaw if yaw >= 0.0 else rng.randf() * TAU)
	var nrm := Vector3(-g.y, 1.0, -g.z).normalized()
	var ax := Vector3.UP.cross(nrm)
	if ax.length() > 0.001 and tilt > 0.0:
		b = Basis(ax.normalized(), minf(acos(clampf(nrm.y, -1.0, 1.0)) * tilt, 0.45)) * b
	return [Transform3D(b.scaled(Vector3.ONE * s), Vector3(x, g.x - sink, z)), s]

func _m19_pick(rng: RandomNumberGenerator, d: float) -> int:
	var tot := 0.0
	var ws := PackedFloat32Array(); ws.resize(M19_GARDEN.size())
	for k in M19_GARDEN.size():
		var sp: Array = M19_GARDEN[k]
		var lo: float = sp[1]; var hi: float = sp[2]
		var w: float = float(sp[3]) * smoothstep(lo, lo + 1.0, d) * (1.0 - smoothstep(hi - 1.5, hi, d))
		ws[k] = w; tot += w
	if tot <= 0.0: return -1
	var r := rng.randf() * tot
	for k in ws.size():
		r -= ws[k]
		if r <= 0.0: return k
	return ws.size() - 1

## What m19_generate needs from the scene, read on the main thread (it may run on a worker thread): the island's
## position and the seabed pickups kept clear (they stay visible). Loads the reef models too.
const M19_URCHIN_CLEAR := 1.4   # --- M19 review: m around a real urchin kept clear of reef decoration
func m19_context() -> Dictionary:
	var keep := []
	for rid in resources:
		var rk: String = resources[rid]["kind"]
		if rk == "oyster" or rk == "seacuke":
			var rp: Vector3 = resources[rid]["pos"]
			keep.append(Vector4(rp.x, rp.y, rp.z, 1.1))
		elif rk == "urchin":   # --- M19 review: no seagrass or coral hides a stinging urchin (world.gd "M19 hazards")
			var up: Vector3 = resources[rid]["pos"]
			keep.append(Vector4(up.x, up.y, up.z, M19_URCHIN_CLEAR))
	for kv in get_meta("m19_keep", []): keep.append(kv)   # --- M19 hazards: no coral grows through a giant clam (world.gd)
	for m in M19_MODELS: Island.m19_parts(m)
	return {"pos": position, "keep": keep}

const M19_MODELS := ["coral_table", "coral_staghorn", "coral_brain", "coral_soft", "coral_branch0", "coral_branch1", "coral_branch2",
	"sponge_tube", "sponge_barrel", "coral_fan", "anemone", "clam_giant", "urchin", "rock_reef", "seagrass", "kelp", "starfish", "shell", "rock0"]
var _m19_pos := Vector3.ZERO

## All reef decoration of this island, island-local, deterministic for the island seed:
## {"xf": {model: [Transform3D]}, "clusters": [Vector4], "meadows": [Vector4]}. Thread safe with a context from
## m19_context() (touches no node, only the island's own height data, noise and seed).
func m19_generate(ctx: Dictionary = {}) -> Dictionary:
	if ctx.is_empty(): ctx = m19_context()
	_m19_pos = ctx["pos"]
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_ * 7919 + 1907
	var mask := FastNoiseLite.new(); mask.seed = seed_ + 1919; mask.frequency = 0.045; mask.fractal_octaves = 2
	var gmask := FastNoiseLite.new(); gmask.seed = seed_ + 1931; gmask.frequency = 0.06; gmask.fractal_octaves = 2
	var bio := _m19_biome()
	var xf := {}
	var clusters := []
	var meadows := []
	var keep: Array = ctx["keep"]   # island-local Vector3 + radius kept clear: the seabed pickups stay visible
	var add := func(model: String, t: Transform3D) -> void:
		# --- M19 verify: no look-alike giant clams or urchins in the decoration: the real ones (world.gd "M19 hazards")
		# sting, snap and can be harvested, decorative copies could not (the draws stay, so the rest is unchanged)
		if model == "clam_giant" or model == "urchin": return
		for kv in keep:
			if Vector2(t.origin.x - kv.x, t.origin.z - kv.z).length() < kv.w: return
		if not xf.has(model): xf[model] = []
		xf[model].append(t)
	# ---- coral clusters on the shelf, sand channels between them
	var want := int(radius * radius * 9.5 / 105.0 * float(bio["coral"])) + 4
	var tries := 0
	while clusters.size() < want and tries < want * 14:
		tries += 1
		var a := rng.randf() * TAU
		var dist := _m19_rr(a) * rng.randf_range(0.98, 1.72)
		var cx := cos(a) * dist; var cz := sin(a) * dist
		var cg := m19_ground(cx, cz)
		var d := -cg.x
		var m := mask.get_noise_2d(cx, cz)
		if d < 1.8 or d > 16.0 or m < -0.3: continue   # wide sand flats where the mask is low
		var cr := rng.randf_range(2.6, 5.8) * (0.85 + clampf(m, 0.0, 0.5) * 0.8)
		# a sand channel (>= 1.3 m) to every other cluster: shrink to fit the gap, or give up when it gets too small
		for c in clusters:
			var cv: Vector4 = c
			cr = minf(cr, Vector2(cv.x - cx, cv.z - cz).length() - absf(cv.w) - 1.3)
		if cr < 1.8: continue
		var top := cg.x
		# rock outcrops anchor the cluster
		if rng.randf() < float(bio["rock"]):
			for k in rng.randi_range(1, 3):
				var ra := rng.randf() * TAU
				var rd := rng.randf() * cr * 0.35
				var rs := rng.randf_range(0.9, 2.3)
				var pl := _m19_place("rock_reef", cx + cos(ra) * rd, cz + sin(ra) * rd, rs, 0.6, 0.6, rng)
				if not pl.is_empty():
					add.call("rock_reef", pl[0])
					top = maxf(top, (pl[0] as Transform3D).origin.y + 0.6 * float(pl[1]))
		var n := int(cr * cr * PI * 1.45 * clampf(0.7 + m, 0.6, 1.3))
		var branching := 0
		for k in n:
			var ia := rng.randf() * TAU
			var ir := cr * pow(rng.randf(), 0.75)
			var ix := cx + cos(ia) * ir; var iz := cz + sin(ia) * ir
			var gd := -m19_ground(ix, iz).x
			var pick := _m19_pick(rng, gd)
			if pick < 0: continue
			var sp: Array = M19_GARDEN[pick]
			var s := rng.randf_range(sp[4], sp[5]) * (1.2 - 0.4 * ir / cr)
			# fans grow across the surge
			var yaw: float = (0.9273 + rng.randf_range(-0.5, 0.5)) if str(sp[0]) == "coral_fan" else -1.0
			var pl := _m19_place(sp[0], ix, iz, s, float(sp[4]) * 0.55, sp[6], rng, yaw)
			if pl.is_empty(): continue
			add.call(sp[0], pl[0])
			if str(sp[0]) in ["coral_staghorn", "coral_branch0", "coral_branch1", "coral_table"]: branching += 1
			top = maxf(top, (pl[0] as Transform3D).origin.y + Island.m19_aabb(sp[0]).end.y * float(pl[1]))
		clusters.append(Vector4(cx, top, cz, cr if branching > 0 else -cr))   # negative radius: no branching coral (no damselfish cloud)
	# ---- strays: lone heads on the sand between the clusters
	for k in int(radius * radius * 0.045 * float(bio["coral"])):
		var a := rng.randf() * TAU
		var dist := _m19_rr(a) * rng.randf_range(0.98, 1.72)
		var ix := cos(a) * dist; var iz := sin(a) * dist
		var gd := -m19_ground(ix, iz).x
		var pick := _m19_pick(rng, gd)
		if pick < 0 or gd > 16.0: continue
		var inside := false
		for c in clusters:
			var cv: Vector4 = c
			if Vector2(cv.x - ix, cv.z - iz).length() < absf(cv.w) + 0.6: inside = true; break
		if inside: continue
		var sp: Array = M19_GARDEN[pick]
		var yaw: float = (0.9273 + rng.randf_range(-0.5, 0.5)) if str(sp[0]) == "coral_fan" else -1.0
		var pl := _m19_place(sp[0], ix, iz, rng.randf_range(sp[4], sp[5]) * 0.9, float(sp[4]) * 0.55, sp[6], rng, yaw)
		if not pl.is_empty(): add.call(sp[0], pl[0])
	# ---- seagrass meadows on the sandy shallows
	var wantm := int(radius * radius * 0.017 * float(bio["grass"])) + 2
	tries = 0
	while meadows.size() < wantm and tries < wantm * 8:
		tries += 1
		var a := rng.randf() * TAU
		var dist := _m19_rr(a) * rng.randf_range(0.92, 1.45)
		var mx := cos(a) * dist; var mz := sin(a) * dist
		var mg := m19_ground(mx, mz)
		var d := -mg.x
		if d < 1.0 or d > 4.6 or gmask.get_noise_2d(mx, mz) < -0.15: continue
		var pr := rng.randf_range(2.5, 7.0)
		var n := int(pr * pr * PI * 1.7)
		var placed := 0
		for k in n:
			var ia := rng.randf() * TAU
			var ir := pr * sqrt(rng.randf())
			var ix := mx + cos(ia) * ir; var iz := mz + sin(ia) * ir
			var gd := -m19_ground(ix, iz).x
			if gd < 0.9 or gd > 5.2: continue
			var pl := _m19_place("seagrass", ix, iz, rng.randf_range(0.8, 1.6) * (1.0 - 0.3 * ir / pr), 0.45, 0.4, rng)
			if pl.is_empty(): continue
			add.call("seagrass", pl[0]); placed += 1
		if placed > 0: meadows.append(Vector4(mx, mg.x, mz, pr))
	# ---- kelp on the drop-off
	var wantk := int(radius * 0.35 * float(bio["kelp"])) + 1
	for kk in wantk:
		var a := rng.randf() * TAU
		var dist := _m19_rr(a) * rng.randf_range(1.45, 1.75)
		var kx := cos(a) * dist; var kz := sin(a) * dist
		var n := rng.randi_range(4, 13)
		for k in n:
			var ix := kx + rng.randf_range(-3.5, 3.5); var iz := kz + rng.randf_range(-3.5, 3.5)
			var d := -m19_ground(ix, iz).x
			if d < 5.0 or d > 22.0: continue
			var s := clampf((d - 1.6) / 5.4 * rng.randf_range(0.5, 0.92), 0.3, 2.2)
			var pl := _m19_place("kelp", ix, iz, s, 0.3, 0.15, rng)
			if not pl.is_empty(): add.call("kelp", pl[0])
	# ---- deep slope: sponges, fans, outcrops
	for k in int(radius * 1.3 * float(bio["deep"])):
		var a := rng.randf() * TAU
		var dist := _m19_rr(a) * rng.randf_range(1.4, 1.8)
		var ix := cos(a) * dist; var iz := sin(a) * dist
		var d := -m19_ground(ix, iz).x
		if d < 7.0 or d > 24.0: continue
		var r := rng.randf()
		var model: String = "sponge_tube" if r < 0.35 else ("sponge_barrel" if r < 0.6 else ("coral_fan" if r < 0.85 else "rock_reef"))
		var yaw: float = (0.9273 + rng.randf_range(-0.5, 0.5)) if model == "coral_fan" else -1.0
		var pl := _m19_place(model, ix, iz, rng.randf_range(0.9, 2.0), 0.5, 0.3, rng, yaw)
		if not pl.is_empty(): add.call(model, pl[0])
	# ---- on the sand: starfish, shells, urchins (near the clusters), the odd boulder
	for k in int(radius * 1.1):
		var a := rng.randf() * TAU
		var dist := _m19_rr(a) * rng.randf_range(0.95, 1.6)
		var ix := cos(a) * dist; var iz := sin(a) * dist
		var d := -m19_ground(ix, iz).x
		var model: String = "starfish" if k % 2 == 0 else "shell"
		if d < 0.7 or d > 10.0: continue
		var pl := _m19_place(model, ix, iz, rng.randf_range(0.9, 1.6), 0.6, 1.0, rng)
		if not pl.is_empty(): add.call(model, pl[0])
	for c in clusters:
		var cv: Vector4 = c
		for k in int(rng.randf_range(0.0, 4.0) * float(bio["urchin"])):
			var ia := rng.randf() * TAU
			var ir := absf(cv.w) * rng.randf_range(0.8, 1.3)
			var pl := _m19_place("urchin", cv.x + cos(ia) * ir, cv.z + sin(ia) * ir, rng.randf_range(0.8, 1.4), 0.6, 1.0, rng)
			if not pl.is_empty(): add.call("urchin", pl[0])
	for k in int(radius * 0.12) + 1:
		var a := rng.randf() * TAU
		var dist := _m19_rr(a) * rng.randf_range(1.0, 1.7)
		var ix := cos(a) * dist; var iz := sin(a) * dist
		var d := -m19_ground(ix, iz).x
		if d < 2.5 or d > 20.0: continue
		var pl := _m19_place("rock0", ix, iz, rng.randf_range(0.5, 1.5), 0.4, 0.7, rng)
		if not pl.is_empty(): add.call("rock0", pl[0])
	# world-space cluster and meadow centres for the reef life
	var wc := []
	for c in clusters: wc.append(Vector4(c.x + _m19_pos.x, c.y, c.z + _m19_pos.z, c.w))
	var wm := []
	for c in meadows: wm.append(Vector4(c.x + _m19_pos.x, c.y, c.z + _m19_pos.z, c.w))
	return {"xf": xf, "clusters": wc, "meadows": wm}

## Build the reef nodes (clients only) from m19_generate's result (made here when not given). Cheap to call
## again: does nothing once built.
func m19_build_reef(data: Dictionary = {}) -> void:
	if m19_built or not M19_REEF or not Island.m19_setup(): return
	m19_built = true
	if data.is_empty(): data = m19_generate()
	m19_clusters = data["clusters"]
	m19_meadows = data["meadows"]
	m19_counts = {}
	var xfs: Dictionary = data["xf"]
	for model in xfs:
		var lst: Array = xfs[model]
		m19_counts[model] = lst.size()
		var parts := Island.m19_parts(model)
		if parts.is_empty(): continue
		var ch: float = M19_CH_SMALL if model in M19_SMALL else M19_CH_BIG
		var chunks := {}
		for t in lst:
			var key := Vector2i(floori((t as Transform3D).origin.x / ch), floori((t as Transform3D).origin.z / ch))
			if not chunks.has(key): chunks[key] = []
			chunks[key].append(t)
		var vis: float = float(M19_VIS.get(model, M19_VIS_DEFAULT)) + ch * 0.71
		for key in chunks:
			var arr: Array = chunks[key]
			# shuffled (deterministically), so the lower quality levels draw an even subset
			var srng := RandomNumberGenerator.new(); srng.seed = hash([seed_, model, key])
			for k in range(arr.size() - 1, 0, -1):
				var j := srng.randi() % (k + 1)
				var tmp = arr[k]; arr[k] = arr[j]; arr[j] = tmp
			for part in parts:
				var mm := MultiMesh.new()
				mm.transform_format = MultiMesh.TRANSFORM_3D
				mm.mesh = part[0]
				mm.instance_count = arr.size()
				var pxf: Transform3D = part[1]
				for k in arr.size(): mm.set_instance_transform(k, (arr[k] as Transform3D) * pxf)
				var mmi := MultiMeshInstance3D.new()
				mmi.name = "M19Reef_%s_%d_%d" % [model, key.x, key.y]
				mmi.multimesh = mm
				mmi.set_meta("vis_base", vis)
				mmi.set_meta("m19_shadow", model in M19_SHADOW)
				mmi.visibility_range_end = vis * Game.view_dist
				add_child(mmi)
				_m19_nodes.append(mmi)
	m19_apply_quality()

## Instances drawn and shadows per graphics quality.
func m19_apply_quality() -> void:
	var q: float = M19_QUALITY[clampi(Game.quality, 0, 3)]
	for mmi in _m19_nodes:
		if not is_instance_valid(mmi): continue
		var mm: MultiMesh = mmi.multimesh
		mm.visible_instance_count = mini(mm.instance_count, int(ceil(mm.instance_count * q)))
		var sh: bool = mmi.get_meta("m19_shadow", false) and Game.quality >= 2
		mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if sh else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

func m19_free_reef() -> void:
	for mmi in _m19_nodes:
		if is_instance_valid(mmi): mmi.queue_free()
	_m19_nodes.clear()
	m19_clusters = []
	m19_meadows = []
	m19_built = false

func m19_node_count() -> int:
	var n := 0
	for mmi in _m19_nodes:
		if is_instance_valid(mmi): n += 1
	return n

func m19_total() -> int:
	var n := 0
	for k in m19_counts: n += int(m19_counts[k])
	return n
# --- end M19 reef
