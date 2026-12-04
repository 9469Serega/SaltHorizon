extends Node3D
## M18 sky: the paths of the sun and the moon, moon phases and moonlight, the star field, shooting stars, the
## rainbow after rain, morning mist and lightning bolts. The static functions are pure and deterministic from the
## world time (the weather is deterministic too), so every player sees the same sky; the node itself only exists
## on machines that render (never on the dedicated server). The sky is drawn by shaders/sky.gdshader, the mist by
## shaders/mist.gdshader, the bolts by shaders/bolt.gdshader. world.gd (M18 sky blocks) drives it every frame.

const DAY_LENGTH := 1200.0     # = world.gd DAY_LENGTH
const LAT := 0.21              # rad (~12 deg): the noon sun stands ~78 deg high, a little to the south
const EAST_YAW := 0.75         # rad: azimuth of the sunrise in world space (the sun sets on the opposite side)
const MOON_DAYS := 8.0         # days of one moon cycle (new -> full -> new)
const MOON_ENERGY := 0.3       # moonlight at full moon, high in a clear sky (the noon sun is 1.25)
const MOON_COLOR := Color(0.6, 0.71, 1.0)
const BOLT_LIFE := 0.5         # s a bolt stays (with its return strokes)
const SOUND_SPEED := 343.0     # m/s: thunder arrives later from far bolts

# ------------------------------------------------------------------ pure, deterministic sky
## Days since the world began, counted from midnight (the fraction is the time of day: 0.25 sunrise, 0.75 sunset).
static func day_f(t: float) -> float:
	return t / DAY_LENGTH + 0.3

static func day_phase(t: float) -> float:
	return fposmod(day_f(t), 1.0)

## Axis the sky turns around (towards the celestial north pole, LAT above the northern horizon).
static func pole() -> Vector3:
	return Vector3(0.0, sin(LAT), -cos(LAT)).rotated(Vector3.UP, EAST_YAW)

## Direction to a body on the celestial equator at hour angle h (0 rising in the east, PI/2 culminating, PI setting).
static func celestial(h: float) -> Vector3:
	return Vector3(cos(h), sin(h) * cos(LAT), sin(h) * sin(LAT)).rotated(Vector3.UP, EAST_YAW)

## Direction from the viewer to the sun (below the horizon at night).
static func sun_dir(t: float) -> Vector3:
	return celestial((day_phase(t) - 0.25) * TAU)

## Moon age in cycles: 0 new moon, 0.25 first quarter, 0.5 full moon, 0.75 last quarter. It advances 1/8 per day
## and the first nights of a new world have a bright waxing gibbous moon.
static func moon_age(t: float) -> float:
	return fposmod(day_f(t) / MOON_DAYS + 0.25, 1.0)

## Lit fraction of the moon's disc (0 new .. 1 full).
static func moon_lit(t: float) -> float:
	return 0.5 - 0.5 * cos(moon_age(t) * TAU)

## Direction to the moon: it trails the sun by its age (rises ~3 h later each day; the full moon rises at sunset).
static func moon_dir(t: float) -> Vector3:
	return celestial((day_phase(t) - 0.25 - moon_age(t)) * TAU)

## Rotation of the star field at time t (sky directions -> fixed star coordinates).
static func star_basis(t: float) -> Basis:
	return Basis(pole(), fposmod(day_f(t), 1.0) * TAU)

## Moonlight factor 0..1 (phase and altitude; the sky's own state, before clouds).
static func moon_factor(t: float) -> float:
	var md := moon_dir(t)
	return pow(moon_lit(t), 1.5) * smoothstep(-0.02, 0.2, md.y)

## Energy of the moon's DirectionalLight at time t in weather storm (0 by day: it fades in during dusk).
static func moon_energy(t: float, storm: float) -> float:
	var nightf := 1.0 - smoothstep(-0.12, 0.04, sun_dir(t).y)
	return MOON_ENERGY * moon_factor(t) * nightf * (1.0 - 0.8 * clampf(storm, 0.0, 1.0))

## Star visibility 0..1 (the sun 4..12 deg below the horizon fades them in).
static func night_level(t: float) -> float:
	return 1.0 - smoothstep(-0.2, -0.07, sun_dir(t).y)

## Morning mist 0..1: rises before dawn, thickest around sunrise, burnt off by ~09:00; some mornings are mistier.
static func mist_level(t: float, seed_: int) -> float:
	var ph := day_phase(t)
	var m := smoothstep(0.17, 0.235, ph) * (1.0 - smoothstep(0.29, 0.375, ph))
	if m <= 0.0: return 0.0
	var v := fposmod(sin(floorf(day_f(t)) * 91.17 + float(seed_) * 0.731) * 43758.5453, 1.0)
	return m * (0.65 + 0.35 * v)

static func _h(x: float) -> float:
	return fposmod(sin(x * 12.9898 + 78.233) * 43758.5453, 1.0)

## Lightning bolt of second sec: horizontal direction (x, z) and distance in m (always far out, 0.5 .. 1.9 km).
static func bolt_dir(sec: int, seed_: int) -> Vector3:
	var a := _h(float(sec) * 1.731 + float(seed_) * 0.017) * TAU
	return Vector3(cos(a), 0.0, sin(a))

static func bolt_dist(sec: int, seed_: int) -> float:
	return 500.0 + 1400.0 * _h(float(sec) * 2.917 + float(seed_) * 0.031)

## Thunder of a bolt dist m away: delay (speed of sound) and volume.
static func thunder_delay(dist: float) -> float:
	return dist / SOUND_SPEED

static func thunder_db(dist: float) -> float:
	return lerpf(0.0, -12.0, clampf((dist - 500.0) / 1400.0, 0.0, 1.0))

# ------------------------------------------------------------------ the node (rendering machines only)
var world: Node3D
var moon: DirectionalLight3D
var mist: MeshInstance3D
var mist_mat: ShaderMaterial
var bolt: MeshInstance3D
var bolt_mat: ShaderMaterial
var bolt_t := -1.0             # s since the bolt struck, < 0 none
var bolt_sec := -1
var bolt_dist_m := 0.0
var flash_pulse := 0.0         # 0..1 brightness of the current return stroke (sky flash, light)
var mist_amount := 0.0
var meteor := -1.0
var bolt_hold := false         # debug renders: keep the bolt at its first stroke
var meteor_debug := Vector3.ZERO   # debug renders: a shooting star frozen mid-flight around this direction

func setup(w: Node3D) -> void:
	world = w
	moon = DirectionalLight3D.new()
	moon.name = "Moon"
	moon.sky_mode = DirectionalLight3D.SKY_MODE_LIGHT_ONLY   # the sky shader draws the moon itself
	moon.light_color = MOON_COLOR
	moon.light_energy = 0.0
	moon.light_specular = 1.6                                 # a clear moon path on the sea
	moon.shadow_enabled = false
	moon.directional_shadow_mode = DirectionalLight3D.SHADOW_ORTHOGONAL
	moon.directional_shadow_max_distance = 45.0
	moon.shadow_opacity = 0.75
	moon.visible = false
	add_child(moon)
	# morning mist: one full-screen pass (exponential height fog over the sea and low ground)
	mist_mat = ShaderMaterial.new()
	mist_mat.shader = load("res://shaders/mist.gdshader")
	mist_mat.render_priority = 100   # after the sea and the other transparent things
	var nt := NoiseTexture2D.new()
	nt.seamless = true; nt.width = 128; nt.height = 128; nt.generate_mipmaps = true
	var fn := FastNoiseLite.new(); fn.frequency = 0.03; fn.fractal_octaves = 3
	nt.noise = fn
	mist_mat.set_shader_parameter("mist_noise", nt)
	var q := QuadMesh.new(); q.size = Vector2(2, 2)
	mist = MeshInstance3D.new()
	mist.name = "Mist"
	mist.mesh = q
	mist.material_override = mist_mat
	mist.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mist.custom_aabb = AABB(Vector3(-1e5, -1e5, -1e5), Vector3(2e5, 2e5, 2e5))
	mist.visible = false
	add_child(mist)
	bolt_mat = ShaderMaterial.new()
	bolt_mat.shader = load("res://shaders/bolt.gdshader")
	bolt = MeshInstance3D.new()
	bolt.name = "Bolt"
	bolt.material_override = bolt_mat
	bolt.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	bolt.visible = false
	add_child(bolt)

## Per frame (world._update_day): moonlight, the night sky, rainbow, mist and the bolt.
func sky_tick(t: float, dt: float, sky_mat: ShaderMaterial, storm: float, rainbow: float) -> void:
	var cam := get_viewport().get_camera_3d()
	var under := false
	if cam:
		var cp := cam.global_position
		under = cp.y < Waves.height(cp.x, cp.z, t) - 0.05
	# moon
	var md := moon_dir(t)
	var me := moon_energy(t, storm)
	moon.light_energy = me
	moon.visible = me > 0.002
	if moon.visible and md.y > 0.01:
		moon.basis = Basis.looking_at(-md, Vector3.UP)
	# one shadow map at a time: the moon casts (soft, faint) shadows only while the sun is down
	moon.shadow_enabled = world.sun.shadow_enabled and not world.sun.visible
	var nl := night_level(t) * (1.0 - storm)
	sky_mat.set_shader_parameter("night", nl)
	sky_mat.set_shader_parameter("star_rot", star_basis(t))
	sky_mat.set_shader_parameter("sky_time", fposmod(t, 1000.0))
	if cam: sky_mat.set_shader_parameter("pix_angle", deg_to_rad(cam.fov) / maxf(get_viewport().get_visible_rect().size.y, 1.0))
	sky_mat.set_shader_parameter("moon_dir", md)
	var clear := 1.0 - 0.9 * clampf(storm * 1.4, 0.0, 1.0)
	sky_mat.set_shader_parameter("moon_bright", moon_factor(t) * clear * (1.0 - smoothstep(-0.12, 0.04, sun_dir(t).y)))
	var day := clampf(sun_dir(t).y * 3.0 + 0.3, 0.0, 1.0)
	sky_mat.set_shader_parameter("moon_show", lerpf(1.0, 0.22, day) * clear * smoothstep(-0.03, 0.01, md.y))
	sky_mat.set_shader_parameter("rainbow", rainbow)
	_meteor(t, nl, sky_mat)
	# mist
	mist_amount = mist_level(t, Game.world_seed) * (1.0 - clampf(storm * 2.0, 0.0, 1.0))
	mist.visible = mist_amount > 0.003 and not under
	if mist.visible:
		var sd := sun_dir(t)
		var hor: Color = world.sky_mat.sky_horizon_color
		mist_mat.set_shader_parameter("amount", mist_amount)
		mist_mat.set_shader_parameter("sun_dir", sd)
		mist_mat.set_shader_parameter("mist_color", hor.lerp(Color(0.86, 0.86, 0.88), 0.35))
		mist_mat.set_shader_parameter("sun_color", world.sun.light_color * clampf(world.sun.light_energy, 0.0, 1.2))
		mist_mat.set_shader_parameter("drift", Vector2(t * 0.0011, t * 0.0004))
	# lightning bolt: a few return strokes, then gone
	flash_pulse = 0.0
	if bolt_t >= 0.0:
		if not bolt_hold: bolt_t += dt
		if bolt_t > BOLT_LIFE:
			bolt_t = -1.0
			bolt.visible = false
		else:
			flash_pulse = _strokes(bolt_t)
			var far := lerpf(1.0, 0.5, clampf((bolt_dist_m - 500.0) / 1400.0, 0.0, 1.0))
			bolt_mat.set_shader_parameter("intensity", flash_pulse * far)
	sky_mat.set_shader_parameter("flash", flash_pulse * 0.6)

## Brightness of the return strokes of a bolt tau s old.
static func _strokes(tau: float) -> float:
	var s := 0.0
	for k in [[0.0, 1.0], [0.085, 0.75], [0.2, 0.55], [0.31, 0.3]]:
		var dt0: float = tau - float(k[0])
		if dt0 >= 0.0: s = maxf(s, float(k[1]) * exp(-dt0 * 20.0))
	return clampf(s, 0.0, 1.0)

## Show bolt sec (same shape, direction and distance for every player) seen from cam_pos.
func strike(cam_pos: Vector3, sec: int) -> void:
	var dir := bolt_dir(sec, Game.world_seed)
	bolt_dist_m = bolt_dist(sec, Game.world_seed)
	if bolt_sec != sec:
		bolt.mesh = _bolt_mesh(sec * 7919 + Game.world_seed)
		bolt_sec = sec
	var p := Vector3(cam_pos.x, 0.0, cam_pos.z) + dir * bolt_dist_m
	var to_cam := Vector3(cam_pos.x, 0.0, cam_pos.z) - p
	bolt.transform = Transform3D(Basis(Vector3.UP, atan2(to_cam.x, to_cam.z)), p)   # the bolt's plane faces the viewer
	bolt_t = 0.0
	bolt.visible = true
	bolt_mat.set_shader_parameter("intensity", 1.0)

## Horizontal direction from the viewer to the current bolt.
func bolt_world_dir() -> Vector3:
	var cam := get_viewport().get_camera_3d()
	var cp := cam.global_position if cam else Vector3.ZERO
	var d := bolt.global_position - cp
	d.y = 0.0
	return d.normalized() if d.length() > 1.0 else Vector3(1, 0, 0)

func bolt_active() -> bool:
	return bolt_t >= 0.0 and bolt.visible

## Branching bolt in its own XY plane: a jagged main channel from the cloud base to the sea and a few thinner,
## fading branches. UV.x runs across a strip (the shader draws a hot core and a soft glow), UV.y = height / top.
static func _bolt_mesh(seed_: int) -> ArrayMesh:
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var top := rng.randf_range(380.0, 520.0)
	var pts: Array = [Vector2(0.0, top)]
	var x := 0.0
	var y := top
	var lean := rng.randf_range(-0.35, 0.35)
	while y > 0.0:
		var stp := rng.randf_range(10.0, 26.0)
		y = maxf(y - stp, 0.0)
		x += (rng.randf_range(-1.0, 1.0) * 0.8 + lean) * stp
		pts.append(Vector2(x, y))
	_strip(st, pts, 14.0, 1.0, 1.0, top)
	for b in rng.randi_range(3, 6):
		var i0 := rng.randi_range(1, maxi(pts.size() * 2 / 3, 2))
		var p0: Vector2 = pts[i0]
		var side := -1.0 if rng.randf() < 0.5 else 1.0
		var bp: Array = [p0]
		var bx := p0.x
		var by := p0.y
		for k in rng.randi_range(4, 11):
			var s := rng.randf_range(9.0, 22.0)
			by -= s * rng.randf_range(0.45, 1.0)
			bx += side * s * rng.randf_range(0.3, 1.1)
			if by < 8.0: break
			bp.append(Vector2(bx, by))
		if bp.size() >= 2:
			_strip(st, bp, 8.0, 0.55, 0.1, top)
			# a twig off the branch
			if bp.size() >= 4 and rng.randf() < 0.6:
				var q0: Vector2 = bp[bp.size() / 2]
				var tw: Array = [q0]
				for k in 4:
					q0 += Vector2(-side * rng.randf_range(4.0, 12.0), -rng.randf_range(6.0, 14.0))
					tw.append(q0)
				_strip(st, tw, 5.0, 0.3, 0.05, top)
	return st.commit()

## One channel as a chain of quads, width w, brightness fading from a0 to a1 along it.
static func _strip(st: SurfaceTool, pts: Array, w: float, a0: float, a1: float, top: float) -> void:
	var n := pts.size()
	for i in n - 1:
		var p: Vector2 = pts[i]
		var q: Vector2 = pts[i + 1]
		var dv := (q - p).normalized()
		var nv := Vector2(-dv.y, dv.x) * w * 0.5
		var ap := lerpf(a0, a1, float(i) / float(n - 1))
		var aq := lerpf(a0, a1, float(i + 1) / float(n - 1))
		var v := [Vector3(p.x - nv.x, p.y - nv.y, 0), Vector3(p.x + nv.x, p.y + nv.y, 0),
			Vector3(q.x + nv.x, q.y + nv.y, 0), Vector3(q.x - nv.x, q.y - nv.y, 0)]
		var uv := [Vector2(0, p.y / top), Vector2(1, p.y / top), Vector2(1, q.y / top), Vector2(0, q.y / top)]
		var al := [ap, ap, aq, aq]
		for k in [0, 1, 2, 0, 2, 3]:
			st.set_color(Color(1, 1, 1, al[k]))
			st.set_uv(uv[k])
			st.add_vertex(v[k])

## Shooting stars: now and then on clear nights a short streak (deterministic slots of 11 s).
func _meteor(t: float, nl: float, sky_mat: ShaderMaterial) -> void:
	meteor = -1.0
	if meteor_debug != Vector3.ZERO:
		var da := meteor_debug.normalized()
		sky_mat.set_shader_parameter("meteor_a", da)
		sky_mat.set_shader_parameter("meteor_b", (da + Vector3(0.22, -0.1, 0.12)).normalized())
		meteor = 0.6
	elif nl > 0.3:
		var slot := floorf(t / 11.0)
		if _h(slot * 1.37 + 0.5) < 0.3:
			var t0 := slot * 11.0 + _h(slot * 2.1 + 0.3) * 9.0
			var dur := 0.6 + 0.5 * _h(slot * 3.3)
			var k := (t - t0) / dur
			if k >= 0.0 and k <= 1.0:
				var az := _h(slot * 4.7) * TAU
				var el := deg_to_rad(lerpf(25.0, 65.0, _h(slot * 5.9)))
				var a := Vector3(cos(az) * cos(el), sin(el), sin(az) * cos(el))
				var mz := az + PI * 0.5 + lerpf(-1.0, 1.0, _h(slot * 6.1))
				var b := (a + Vector3(cos(mz), -0.4, sin(mz)).normalized() * deg_to_rad(lerpf(9.0, 18.0, _h(slot * 7.3)))).normalized()
				sky_mat.set_shader_parameter("meteor_a", a)
				sky_mat.set_shader_parameter("meteor_b", b)
				meteor = k
	sky_mat.set_shader_parameter("meteor_t", meteor)
