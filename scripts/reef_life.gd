extends Node3D
## --- M19 reef: client-side reef life (never on the dedicated server, made by World.generate).
##  * builds each island's reef decoration when the camera comes near and frees it far away (Island.m19_build_reef)
##  * drives the reef shader clock / swell (global uniforms m19_reef_time, m19_reef_surge)
##  * reef fish near the camera: damselfish clouds hovering over branching corals, butterflyfish pairs swimming
##    low round a coral head, parrotfish grazing (now and then pecking at the coral); all of them flee smoothly
##    from a swimmer that comes close (the camera and the other players) and regroup once the swimmer has gone
##  * at night, faint bioluminescent sparks in the water round the swimmer and in the raft's wake
## Everything here is cosmetic and local: no state is sent over the network or saved.

const BUILD_DIST := 260.0       # reef built when the camera is this close to an island's terrain square
const FREE_DIST := 650.0        # ... and freed again beyond this
const SCHOOL_RANGE := 40.0      # schools live at coral clusters this close to the camera
const SCHOOL_DROP := 52.0       # ... and are removed beyond this
const MAX_SCHOOLS := 9
## kind: [count min, count max, cruise speed, flee speed, flee radius, calm radius, size scale min, max]
const SPECIES := {
	"damselfish": [14, 26, 0.55, 1.6, 3.2, 5.5, 0.9, 1.3],
	"butterflyfish": [2, 2, 0.4, 1.7, 4.0, 7.0, 0.9, 1.15],
	"parrotfish": [1, 3, 0.45, 2.2, 5.0, 9.0, 0.85, 1.25],
}

var world: Node
var schools := {}               # "isl:cluster:kind" -> school Dictionary
var _tick := 0.0
var _threats: Array = []        # positions fish flee from (refreshed every frame)
var _spark: GPUParticles3D
var _fish_meshes := {}
var keep_key := ""              # tests: this school stays while the swimmer goes away

func setup(w: Node) -> void:
	world = w
	name = "ReefLife"
	Game.settings_changed.connect(_on_settings)
	_make_sparks()
	make_bathy()
	_make_upwell()

func _on_settings() -> void:
	for isl in world.islands:
		if isl.m19_built: isl.m19_apply_quality()
	_range_f = -1.0   # --- M19 verify: World.apply_graphics resets the visibility ranges: apply the factor again

func _process(dt: float) -> void:
	if world == null: return
	if Island._m19_state > 0:
		RenderingServer.global_shader_parameter_set("m19_reef_time", Game.now())
		RenderingServer.global_shader_parameter_set("m19_reef_surge", 1.0 + clampf(float(world.storm), 0.0, 1.0) * 1.1)
	var cam := get_viewport().get_camera_3d()
	if cam == null: return
	var cp := cam.global_position
	_tick -= dt
	if _tick <= 0.0:
		_tick = 0.3
		_stream_reefs(cp)
		_update_schools(cp)
		_update_bathy(cp)
	_update_upwell(cp)
	_update_reef_range(cp, dt)   # --- M19 verify
	_threats = [cp]
	if world.players_node:
		for pl in world.players_node.get_children():
			if pl is Node3D and pl != world.local_player: _threats.append((pl as Node3D).global_position + Vector3(0, 1.0, 0))
	for key in schools:
		_step_school(schools[key], minf(dt, 0.1))
	_update_sparks(cp, dt)

# ------------------------------------------------------------------ reef streaming
func _stream_reefs(cp: Vector3) -> void:
	# a reef being generated on a worker thread: build its nodes once it is done
	if not _job.is_empty():
		if not WorkerThreadPool.is_task_completed(_job["id"]): return
		WorkerThreadPool.wait_for_task_completion(_job["id"])
		var jisl: Island = _job["isl"]
		var out: Dictionary = _job["out"]
		_job = {}
		if is_instance_valid(jisl) and not jisl.m19_built and out.has("data"): jisl.m19_build_reef(out["data"])
		_range_f = -1.0   # --- M19 verify: the new nodes get the current range factor
		return
	var best: Island = null
	var bd := 1e9
	for isl in world.islands:
		var d: float = Vector2(cp.x - isl.position.x, cp.z - isl.position.z).length() - isl.extent()
		if isl.m19_built:
			if d > FREE_DIST: isl.m19_free_reef()
		elif d < BUILD_DIST and d < bd:
			bd = d; best = isl
	if best == null or not Island.m19_setup(): return
	# one island at a time, generated off the main thread (no hitch when a reef comes into range)
	best.m19_exclude = _features_near(best)
	var ctx := best.m19_context()
	var res := {}
	var job_isl := best
	var id := WorkerThreadPool.add_task(func() -> void: res["data"] = job_isl.m19_generate(ctx), false, "m19 reef")
	_job = {"isl": best, "id": id, "out": res}

var _job := {}

func _exit_tree() -> void:
	if not _job.is_empty():
		WorkerThreadPool.wait_for_task_completion(_job["id"])
		_job = {}

## Build an island's reef now (tests; streaming builds them on a worker thread).
func build_island(isl: Island) -> void:
	if isl.m19_built: return
	isl.m19_exclude = _features_near(isl)
	isl.m19_build_reef()
	_range_f = -1.0   # --- M19 verify

## Cave shells, wrecks and apex lairs near an island are kept free of decoration.
func _features_near(isl: Island) -> Array:
	var out := []
	var lim: float = isl.extent() + 25.0
	for cv in world.caves:
		var n: Node3D = cv.get("node")
		if n and Vector2(n.global_position.x - isl.position.x, n.global_position.z - isl.position.z).length() < lim:
			out.append(Vector4(n.global_position.x, n.global_position.y, n.global_position.z, 12.0))
	for wr in world.wrecks:
		var n: Node3D = wr.get("node")
		if n and Vector2(n.global_position.x - isl.position.x, n.global_position.z - isl.position.z).length() < lim:
			out.append(Vector4(n.global_position.x, n.global_position.y, n.global_position.z, 10.0))
	var lairs = world.get("apex_lairs")
	if not (lairs is Array): lairs = []
	for lr in lairs:
		var p: Vector3 = (lr as Dictionary).get("pos", Vector3.ZERO)
		if Vector2(p.x - isl.position.x, p.z - isl.position.z).length() < lim:
			out.append(Vector4(p.x, p.y, p.z, 3.5))
	return out

# --- M19 verify: reef ranges above the water. From the surface the reef shows only faintly through the water
# (Fresnel, absorption) beyond a few tens of metres, yet drawing all of it cost about a third of the frame next to an
# island (software renderer: 1.46 s v18 -> 1.95 s v19 per frame; 1.49 s with the reef hidden). Above the water the
# visibility ranges shrink to half at sea level and grow back to full from about 17 m up (a cliff); under water they
# are full at once, and back above water they shrink only after 2 s (a swimmer bobbing at the surface keeps them).
var _range_f := -1.0
var _above_t := 0.0

func range_factor() -> float:
	return _range_f

func _update_reef_range(cp: Vector3, dt: float) -> void:
	var under := cp.y < Waves.height(cp.x, cp.z, Game.now()) - 0.05
	_above_t = 0.0 if under else _above_t + dt
	var f := 1.0
	if _above_t > 2.0: f = snappedf(clampf(0.5 + (cp.y - 2.0) / 30.0, 0.5, 1.0), 0.1)
	if is_equal_approx(f, _range_f): return
	_range_f = f
	var vd := Game.view_dist * f
	for isl in world.islands:
		if not isl.m19_built: continue
		for mmi in isl._m19_nodes:
			if is_instance_valid(mmi): (mmi as GeometryInstance3D).visibility_range_end = float(mmi.get_meta("vis_base", 60.0)) * vd
# --- end M19 verify

# ------------------------------------------------------------------ fish schools
func _fish_mesh(kind: String) -> Mesh:
	if _fish_meshes.has(kind): return _fish_meshes[kind]
	var src := Game.model_mesh(kind)
	var mats := Game.swim_materials(kind)
	var out: Mesh = src
	if src is ArrayMesh and mats.size() == src.get_surface_count() and mats.size() > 0:
		var m: ArrayMesh = (src as ArrayMesh).duplicate()
		for i in mats.size(): m.surface_set_material(i, mats[i])
		out = m
	_fish_meshes[kind] = out
	return out

## The species living at a coral cluster (deterministic per cluster).
static func cluster_species(cl: Vector4, seed_: int) -> Array:
	var h := hash([seed_, int(cl.x * 10.0), int(cl.z * 10.0)])
	var r := RandomNumberGenerator.new(); r.seed = h
	var out := []
	if cl.w > 0.0 and r.randf() < 0.85: out.append("damselfish")
	if r.randf() < 0.55: out.append("butterflyfish")
	if r.randf() < (0.45 if out.is_empty() else 0.3): out.append("parrotfish")
	if out.is_empty(): out.append("damselfish" if cl.w > 0.0 else "butterflyfish")
	return out

func _update_schools(cp: Vector3) -> void:
	# wanted: the nearest clusters' schools within range
	var cand := []
	for isl in world.islands:
		if not isl.m19_built: continue
		if Vector2(cp.x - isl.position.x, cp.z - isl.position.z).length() > isl.extent() + SCHOOL_RANGE: continue
		for ci in isl.m19_clusters.size():
			var cl: Vector4 = isl.m19_clusters[ci]
			var d := Vector3(cl.x, cl.y, cl.z).distance_to(cp)
			if d < SCHOOL_RANGE:
				for kind in cluster_species(cl, isl.seed_):
					cand.append([d, "%d:%d:%s" % [isl.idx, ci, kind], cl, kind, isl])
	cand.sort_custom(func(a, b): return a[0] < b[0])
	var want := {}
	for k in mini(cand.size(), MAX_SCHOOLS):
		want[cand[k][1]] = cand[k]
	var missing := 0
	for key in want:
		if not schools.has(key): missing += 1
	for key in schools.keys():
		if want.has(key) or key == keep_key: continue
		var s: Dictionary = schools[key]
		var free_slot := schools.size() + missing <= MAX_SCHOOLS
		if (s["home"] as Vector3).distance_to(cp) > SCHOOL_DROP or not free_slot:
			(s["node"] as Node).queue_free()
			schools.erase(key)
	for key in want:
		if not schools.has(key) and schools.size() < MAX_SCHOOLS:
			var c: Array = want[key]
			schools[key] = _make_school(c[3], c[2], c[4])

func _make_school(kind: String, cl: Vector4, isl: Island) -> Dictionary:
	var sp: Array = SPECIES[kind]
	var rng := RandomNumberGenerator.new(); rng.seed = hash([isl.seed_, int(cl.x * 10.0), int(cl.z * 10.0), kind])
	var n := rng.randi_range(sp[0], sp[1])
	var cr := absf(cl.w)
	var home := Vector3(cl.x, cl.y + (0.7 if kind == "damselfish" else 0.35), cl.z)
	home.y = minf(home.y, -0.9)
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.mesh = _fish_mesh(kind)
	mm.instance_count = n
	var mmi := MultiMeshInstance3D.new()
	mmi.name = "M19School_" + kind
	mmi.multimesh = mm
	mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mmi.top_level = true
	mm.custom_aabb = AABB(home - Vector3(14, 8, 14), Vector3(28, 16, 28))
	add_child(mmi)
	mmi.global_transform = Transform3D.IDENTITY
	var fish := []
	for i in n:
		var p := home + Vector3(rng.randf_range(-1, 1) * cr * 0.5, rng.randf_range(-0.3, 0.5), rng.randf_range(-1, 1) * cr * 0.5)
		if kind == "butterflyfish" and i == 1: p = fish[0]["p"] + Vector3(0.3, 0.05, 0.2)
		fish.append({"p": p, "v": Vector3.ZERO, "t": p, "tt": rng.randf() * 1.5, "sz": rng.randf_range(sp[6], sp[7]),
			"dir": Vector3(rng.randf_range(-1, 1), 0, rng.randf_range(-1, 1)).normalized(), "peck": 0.0, "pa": 0.0})
	return {"kind": kind, "node": mmi, "home": home, "r": cr, "ground": cl.y, "isl": isl, "fish": fish, "rng": rng,
		"flee": 0.0, "fleeing": false, "away": Vector3.ZERO, "ang": rng.randf() * TAU}

## Nearest threat (swimmer) to p: [distance, position].
func _threat(p: Vector3) -> Array:
	var bd := 1e9
	var bp := Vector3.ZERO
	for tp in _threats:
		var d := (tp as Vector3).distance_to(p)
		if d < bd: bd = d; bp = tp
	return [bd, bp]

func _step_school(s: Dictionary, dt: float) -> void:
	var kind: String = s["kind"]
	var sp: Array = SPECIES[kind]
	var home: Vector3 = s["home"]
	var rng: RandomNumberGenerator = s["rng"]
	var fish: Array = s["fish"]
	var isl: Island = s["isl"]
	if not is_instance_valid(isl) or not isl.m19_built: return
	var th := _threat(_centroid(fish))
	var near: float = minf(float(th[0]), (th[1] as Vector3).distance_to(home))
	# flee with hysteresis: starts inside the flee radius, ends once the swimmer is beyond the calm radius
	if near < float(sp[4]): s["fleeing"] = true
	elif near > float(sp[5]): s["fleeing"] = false
	if s["fleeing"]:
		var aw: Vector3 = _centroid(fish) - (th[1] as Vector3)
		aw.y = 0.0
		if aw.length() < 0.01: aw = Vector3(1, 0, 0)
		s["away"] = aw.normalized()
	s["flee"] = move_toward(float(s["flee"]), 1.0 if s["fleeing"] else 0.0, dt * (2.5 if s["fleeing"] else 0.4))
	var fl: float = s["flee"]
	var mmi: MultiMeshInstance3D = s["node"]
	mmi.set_instance_shader_parameter("swim", 1.0 + fl * 1.3)
	var away: Vector3 = s["away"]
	var cr: float = s["r"]
	s["ang"] = float(s["ang"]) + dt * float(sp[2]) / maxf(cr * 0.9, 1.0)
	var speed: float = lerpf(float(sp[2]), float(sp[3]), fl)
	var mm := mmi.multimesh
	for i in fish.size():
		var f: Dictionary = fish[i]
		f["tt"] = float(f["tt"]) - dt
		var tgt: Vector3 = f["t"]
		match kind:
			"damselfish":
				# a cloud hovering over the coral head, each fish darting between spots in it
				if float(f["tt"]) <= 0.0:
					f["tt"] = rng.randf_range(0.4, 1.8)
					f["t"] = home + Vector3(rng.randf_range(-1, 1) * minf(cr, 1.8), rng.randf_range(-0.35, 0.55), rng.randf_range(-1, 1) * minf(cr, 1.8))
				tgt = f["t"]
				# fleeing: the cloud pulls back over the far side of its coral and down into it
				tgt = tgt.lerp(home + away * (1.4 + minf(cr, 2.0)) + Vector3(0, -0.55, 0) + (tgt - home) * 0.4, fl)
			"butterflyfish":
				# a pair swimming low round the coral head, the second one following the first
				var a: float = s["ang"]
				if i % 2 == 0:
					tgt = home + Vector3(cos(a) * cr * 0.9, 0.15 + sin(a * 2.3) * 0.25, sin(a) * cr * 0.9)
					tgt = tgt.lerp(home + away * (cr + 6.0) + Vector3(0, 0.6, 0), fl)
				else:
					var lead: Dictionary = fish[i - 1]
					tgt = (lead["p"] as Vector3) - (lead["v"] as Vector3).normalized() * 0.3 + Vector3(0.12, 0.04, 0.0)
			"parrotfish":
				# grazing: wander between spots on the coral, stop and peck now and then
				if float(f["tt"]) <= 0.0:
					if float(f["peck"]) <= 0.0 and rng.randf() < 0.35:
						f["peck"] = rng.randf_range(1.6, 3.2)
						f["tt"] = float(f["peck"])
					else:
						f["peck"] = 0.0
						f["tt"] = rng.randf_range(2.5, 5.5)
						var a2 := rng.randf() * TAU
						var r2 := rng.randf_range(0.2, 1.0) * cr
						f["t"] = Vector3(home.x + cos(a2) * r2, home.y + rng.randf_range(-0.2, 0.35), home.z + sin(a2) * r2)
				tgt = f["t"]
				tgt = tgt.lerp(home + away * (cr + 8.0) + Vector3(0, 0.8, 0), fl)
		tgt.y = maxf(tgt.y, isl.m19_ground(tgt.x - isl.position.x, tgt.z - isl.position.z).x + 0.35)   # never into the sea bed
		tgt.y = minf(tgt.y, -0.55)
		var p: Vector3 = f["p"]
		var v: Vector3 = f["v"]
		var to := tgt - p
		var dist := to.length()
		var want := Vector3.ZERO
		var pecking := kind == "parrotfish" and float(f["peck"]) > 0.0 and fl < 0.1
		if dist > 0.03:
			want = to / dist * speed * clampf(dist / 0.8, 0.15, 1.0)
		if pecking: want *= 0.25
		var acc := (3.5 if kind == "damselfish" else 1.6) * (1.0 + fl * 2.0)
		v = v.move_toward(want, acc * dt)
		p += v * dt
		p.y = minf(p.y, -0.5)
		f["p"] = p; f["v"] = v
		# facing: along the motion (turning smoothly); a pecking parrotfish noses down at the coral and jabs
		var hv := Vector3(v.x, v.y * 0.6, v.z)
		var dir: Vector3 = f["dir"]
		if hv.length() > 0.04: dir = dir.slerp(hv.normalized(), clampf(dt * 5.0, 0.0, 1.0)).normalized()
		dir.y = clampf(dir.y, -0.6, 0.6)
		f["dir"] = dir
		var pa: float = f["pa"]
		pa = move_toward(pa, 0.55 if pecking else 0.0, dt * 1.5)
		f["pa"] = pa
		var flat := Vector3(dir.x, 0.0, dir.z)
		if flat.length() < 0.01: flat = Vector3(0, 0, -1)
		var b := Basis.looking_at(flat.normalized().rotated(Vector3.UP, 0.0) + Vector3(0, dir.y - pa, 0), Vector3.UP)
		var jab := Vector3.ZERO
		if pecking: jab = -b.z * maxf(sin(Game.now() * 7.0 + i), 0.0) * 0.05
		mm.set_instance_transform(i, Transform3D(b.scaled(Vector3.ONE * float(f["sz"])), p + jab))

static func _centroid(fish: Array) -> Vector3:
	var c := Vector3.ZERO
	for f in fish: c += f["p"]
	return c / maxf(fish.size(), 1)

## Tests: the live schools [{kind, home, fish positions, fleeing}].
func school_info() -> Array:
	var out := []
	for key in schools:
		var s: Dictionary = schools[key]
		var ps := []
		for f in s["fish"]: ps.append(f["p"])
		out.append({"key": key, "kind": s["kind"], "home": s["home"], "fish": ps, "fleeing": s["fleeing"], "flee": s["flee"]})
	return out

# ------------------------------------------------------------------ sea-depth map (the turquoise halo fix)
## Seen from the sea surface at a grazing angle, the sea bed the depth buffer finds behind a water pixel lies far
## away on an island's slope (a few metres deep) instead of under the pixel, so the sea in front of every island
## used to look shallow out to the edge of the island's terrain square: a bright turquoise rectangle round distant
## islands. The sea shader now takes the depth under the pixel from this map (the drawn terrain of the nearest
## islands, one Texture2DArray layer per island over its square) wherever the depth buffer's sea bed lies far behind.
const BATHY_RES := 128
const BATHY_N := 8                    # islands the sea shader looks at (nearest to the camera); see ocean.gdshader
var bathy: Texture2DArray = null
var bathy_rects: Array = []           # per island Vector4(centre x, centre z, half size, layer)
var _bathy_key := ""

func make_bathy() -> void:
	var imgs: Array[Image] = []
	bathy_rects = []
	for isl in world.islands:
		var n: int = isl._m19_n
		var img: Image
		if n >= 2:
			img = Image.create_from_data(n, n, false, Image.FORMAT_RF, (isl._m19_h as PackedFloat32Array).to_byte_array())
			img.resize(BATHY_RES, BATHY_RES, Image.INTERPOLATE_BILINEAR)   # maps pixel centres onto pixel centres
		else:
			img = Image.create(BATHY_RES, BATHY_RES, false, Image.FORMAT_RF)
			img.fill(Color(Game.SEA_FLOOR, 0, 0))
		img.convert(Image.FORMAT_RH)   # half floats filter linearly everywhere
		imgs.append(img)
		# grid point i sits at the centre of pixel i of n: the n pixels span n * STEP metres round the island centre
		bathy_rects.append(Vector4(isl.position.x, isl.position.z, maxi(n, 2) * Island.STEP * 0.5, imgs.size() - 1))
	if imgs.is_empty(): return
	bathy = Texture2DArray.new()
	bathy.create_from_images(imgs)
	world.ocean_mat.set_shader_parameter("bathy_tex", bathy)

## Sea floor height from the map at world x, z (CPU copy of bathy_floor() in ocean.gdshader, tests).
func bathy_floor(x: float, z: float) -> float:
	var h := Game.SEA_FLOOR
	for i in bathy_rects.size():
		var r: Vector4 = bathy_rects[i]
		var u := (x - r.x) / (2.0 * r.z) + 0.5
		var v := (z - r.y) / (2.0 * r.z) + 0.5
		if u > 0.0 and u < 1.0 and v > 0.0 and v < 1.0:
			var isl: Island = world.islands[i]
			h = maxf(h, isl.m19_ground(x - isl.position.x, z - isl.position.z).x)
	return h

func _update_bathy(cp: Vector3) -> void:
	if bathy == null: return
	var order := []
	for i in bathy_rects.size():
		var r: Vector4 = bathy_rects[i]
		order.append([Vector2(cp.x - r.x, cp.z - r.y).length() - r.z, i])
	order.sort()
	var arr := PackedVector4Array()
	var key := ""
	for k in mini(BATHY_N, order.size()):
		arr.append(bathy_rects[order[k][1]])
		key += str(order[k][1]) + ","
	if key == _bathy_key: return
	_bathy_key = key
	while arr.size() < BATHY_N: arr.append(Vector4.ZERO)
	world.ocean_mat.set_shader_parameter("bathy_rect", arr)
	world.ocean_mat.set_shader_parameter("bathy_n", mini(BATHY_N, order.size()))

# ------------------------------------------------------------------ under-water upwelling light (the black raft fix)
## Under water the shaded side of anything (the raft's underside seen from below, fish bellies, overhangs) only got
## the sky's dark lower hemisphere and turned pitch black. In clear water over sand a good share of the light comes
## back up, scattered by the water and the bright sea bed: a soft blue-green light shining upwards, on while the
## camera is under water (not in a sea cave), following the daylight and the depth.
var upwell: DirectionalLight3D

func _make_upwell() -> void:
	upwell = DirectionalLight3D.new()
	upwell.name = "M19Upwell"
	upwell.shadow_enabled = false
	upwell.sky_mode = DirectionalLight3D.SKY_MODE_LIGHT_ONLY
	upwell.light_color = Color(0.5, 0.86, 0.9)
	upwell.light_specular = 0.1
	upwell.basis = Basis.looking_at(Vector3.UP, Vector3.BACK)   # shines upwards
	upwell.visible = false
	add_child(upwell)

var _upwell_bed := 0.0
var _amb_saved := false
var _amb_col := Color()

func _update_upwell(cp: Vector3) -> void:
	if upwell == null: return
	var bed := 1.0 - smoothstep(4.0, 22.0, cp.y - bathy_floor(cp.x, cp.z))
	_upwell_bed = move_toward(_upwell_bed, bed, 0.05)
	var under := cp.y < Waves.height(cp.x, cp.z, Game.now()) - 0.05
	var lit := 0.0
	if under and not world.m18_in_cave(cp):
		var day := clampf(world.sun.light_energy / 1.2, 0.0, 1.0) if world.sun else 1.0
		var moon := 0.0
		if world.m18_sky and world.m18_sky.get("moon") and world.m18_sky.moon.visible: moon = world.m18_sky.moon.light_energy
		# more over a bright sandy bottom close below, less over the open ocean
		lit = (day + 0.6 * moon) * (0.5 + 0.45 * _upwell_bed) * clampf(1.0 + cp.y / 40.0, 0.35, 1.0) * (1.0 - float(world.storm) * 0.5)
	upwell.light_energy = lit * 0.6
	upwell.visible = lit > 0.005
	# the ambient light under water: the light field is nearly the same from every side (scattered by the water),
	# not the sky's dark lower hemisphere: a blue-green ambient that follows the daylight (dim in a sea cave)
	var env: Environment = world.env
	if env == null: return
	if under:
		if not _amb_saved:
			_amb_saved = true
			_amb_col = env.ambient_light_color
		var day2 := clampf(world.sun.light_energy / 1.2, 0.0, 1.0) if world.sun else 1.0
		var moon2 := 0.0
		if world.m18_sky and world.m18_sky.get("moon") and world.m18_sky.moon.visible: moon2 = world.m18_sky.moon.light_energy
		var cave := 0.35 if world.m18_in_cave(cp) else 1.0
		env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
		env.ambient_light_color = Color(0.3, 0.62, 0.66)
		env.ambient_light_energy = maxf(0.12, (day2 * 1.1 + moon2 * 0.5) * clampf(1.0 + cp.y / 45.0, 0.4, 1.0) * (1.0 - float(world.storm) * 0.4)) * cave
	elif _amb_saved:
		_amb_saved = false
		env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
		env.ambient_light_color = _amb_col

# ------------------------------------------------------------------ bioluminescent sparks (night)
func _make_sparks() -> void:
	_spark = GPUParticles3D.new()
	_spark.name = "M19Sparks"
	_spark.amount = 90
	_spark.lifetime = 2.2
	_spark.local_coords = false
	_spark.visibility_aabb = AABB(Vector3(-10, -6, -10), Vector3(20, 12, 20))
	var pm := ParticleProcessMaterial.new()
	pm.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_BOX
	pm.emission_box_extents = Vector3(5.0, 1.5, 5.0)
	pm.gravity = Vector3.ZERO
	pm.initial_velocity_min = 0.0; pm.initial_velocity_max = 0.08
	pm.spread = 180.0
	pm.scale_min = 0.6; pm.scale_max = 1.4
	var cr := Curve.new(); cr.add_point(Vector2(0, 0)); cr.add_point(Vector2(0.15, 1)); cr.add_point(Vector2(1, 0))
	var ct := CurveTexture.new(); ct.curve = cr
	pm.scale_curve = ct
	_spark.process_material = pm
	var q := QuadMesh.new(); q.size = Vector2(0.035, 0.035)
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	m.albedo_color = Color(0.35, 0.95, 1.0, 0.9)
	var g := GradientTexture2D.new()
	g.width = 16; g.height = 16
	g.fill = GradientTexture2D.FILL_RADIAL
	g.fill_from = Vector2(0.5, 0.5); g.fill_to = Vector2(1.0, 0.5)
	var gr := Gradient.new(); gr.set_color(0, Color(1, 1, 1, 1)); gr.set_color(1, Color(1, 1, 1, 0))
	g.gradient = gr
	m.albedo_texture = g
	m.distance_fade_mode = BaseMaterial3D.DISTANCE_FADE_PIXEL_ALPHA
	m.distance_fade_min_distance = 0.3
	m.distance_fade_max_distance = 0.8
	# drawn after the sea surface (which draws no depth): seen from the raft the sparks glow in the water
	m.render_priority = 1
	q.material = m
	_spark.draw_pass_1 = q
	_spark.emitting = false
	_spark.visible = false
	add_child(_spark)

var _spark_lvl := 0.0
var _last_cp := Vector3.ZERO

## Sparks when it is dark and the camera moves through the water (swimming) or rides near the surface on a moving
## raft: the plankton lights up where the water is disturbed.
func _update_sparks(cp: Vector3, dt: float) -> void:
	if _spark == null: return
	var night: float = 0.0
	if world.sun: night = 1.0 - clampf(world.sun.light_energy / 0.5, 0.0, 1.0)
	var spd := 0.0
	if dt > 0.0: spd = cp.distance_to(_last_cp) / dt
	_last_cp = cp
	var near_water := cp.y < 3.0
	var target := night * (0.35 + clampf(spd / 2.0, 0.0, 1.0) * 0.65) if near_water and spd < 30.0 else 0.0
	_spark_lvl = move_toward(_spark_lvl, target, dt * 0.8)
	var on := _spark_lvl > 0.05
	if _spark.emitting != on: _spark.emitting = on
	_spark.visible = on or _spark_lvl > 0.0
	if on:
		var under := cp.y < -0.3
		_spark.global_position = Vector3(cp.x, cp.y if under else -0.6, cp.z)
		var pm := _spark.process_material as ParticleProcessMaterial
		var ext := Vector3(5.0, 1.5, 5.0) if under else Vector3(6.0, 0.45, 6.0)
		if pm.emission_box_extents != ext: pm.emission_box_extents = ext
		_spark.amount_ratio = clampf(_spark_lvl, 0.0, 1.0)
