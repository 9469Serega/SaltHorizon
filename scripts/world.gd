extends Node3D
## The shared world: ocean, sky, islands, structures, debris, creatures and all world RPCs.

const PlayerScript := preload("res://scripts/player.gd")
const DAY_LENGTH := 1200.0
const DEBRIS_MAX := 70
const SAVE_DIR := "user://saves/"

var islands: Array = []
var structures := {}      # sid -> Structure
var debris := {}          # id -> {kind, p, t, v, node}
var creatures := {}       # cid -> Creature
var res_regrow := {}      # res_id -> time when it regrows (server)
var _next_id := 1
var _rng := RandomNumberGenerator.new()
var _debris_acc := 0.0
var _creature_acc := 0.0
var _creature_send := 0.0
var _save_acc := 0.0
var _respawn_queue := []  # [time, kind, island]
var ready_for_play := false
var studied := {}         # item -> true (research progress, shared)
var researched := {}      # research id -> true
var sleeping := {}        # peer -> true

var structures_node: Node3D
var players_node: Node3D
var debris_node: Node3D
var creatures_node: Node3D
var ocean: MeshInstance3D
var ocean_mat: ShaderMaterial
var sun: DirectionalLight3D
var env: Environment
var sky_mat: CloudSky
var _cloud_off := Vector2.ZERO
var local_player: Node = null
var chars := {}               # server: player name -> character data (multiplayer clients)
var pending_char: Dictionary = {}
var _autosave_acc := 0.0
const AUTOSAVE_SECS := 240.0
var hud: Node = null
var gulls: Node3D
var wrecks: Array = []
var caves: Array = []   # {"node", "crate", "rid"}
var note_nodes: Array = []
var lighthouse: Node3D
var lighthouse_island := -1
var rescued := false
var rain: GPUParticles3D
var amb := {}
var storm := 0.0
var _last_flash := -1
var _flash := 0.0

signal world_ready

func _ready() -> void:
	name = "World"
	structures_node = _mk("Structures"); players_node = _mk("Players")
	debris_node = _mk("Debris"); creatures_node = _mk("Creatures")
	_make_environment()
	_make_ocean()
	_make_weather()
	Game.players_changed.connect(_on_players_changed)
	multiplayer.peer_disconnected.connect(_on_peer_left)

func _mk(n: String) -> Node3D:
	var x := Node3D.new(); x.name = n; add_child(x); return x

# ================================================================== environment
func _make_environment() -> void:
	var we := WorldEnvironment.new()
	env = Environment.new()
	env.background_mode = Environment.BG_SKY
	var sky := Sky.new()
	sky_mat = CloudSky.new()
	sky_mat.sky_top_color = Color(0.22, 0.45, 0.78)
	sky_mat.sky_horizon_color = Color(0.68, 0.8, 0.9)
	sky_mat.ground_horizon_color = Color(0.5, 0.65, 0.75)
	sky_mat.ground_bottom_color = Color(0.05, 0.15, 0.25)
	sky_mat.sun_angle_max = 20.0
	sky.sky_material = sky_mat
	sky.radiance_size = Sky.RADIANCE_SIZE_128
	sky.process_mode = Sky.PROCESS_MODE_INCREMENTAL
	env.sky = sky
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.ambient_light_energy = 0.9
	env.ambient_light_color = Color(0.4, 0.48, 0.66)   # --- M18 sky: the night's starlight floor (see _update_day)
	env.tonemap_mode = Environment.TONE_MAPPER_ACES
	env.tonemap_exposure = 1.0
	env.tonemap_white = 6.0
	env.fog_enabled = true
	env.fog_mode = Environment.FOG_MODE_DEPTH
	env.fog_light_color = Color(0.62, 0.74, 0.85) * FOG_TINT
	env.fog_sun_scatter = 0.05
	_set_fog(FOG_MAX, FOG_BEGIN, FOG_END, FOG_CURVE, 0.5, 0.12)
	env.ssao_enabled = true
	env.ssao_radius = 1.2
	env.ssao_intensity = 1.6
	env.glow_enabled = true
	env.glow_intensity = 0.5
	env.glow_bloom = 0.06
	env.glow_hdr_threshold = 1.1
	env.adjustment_enabled = true
	env.adjustment_saturation = 1.12
	env.adjustment_contrast = 1.05
	we.environment = env
	add_child(we)
	_setup_underwater_fx()
	sun = DirectionalLight3D.new()
	sun.shadow_enabled = true
	sun.directional_shadow_max_distance = 90.0
	sun.light_energy = 1.2
	add_child(sun)
	# --- M18 sky: moon and moonlight, night sky, rainbow, morning mist, lightning bolts (nothing of it on the dedicated server)
	if not Game.dedicated:
		m18_sky = SkyFxScript.new()
		m18_sky.name = "SkyFx"
		add_child(m18_sky)
		m18_sky.setup(self)
	# --- end M18 sky

func _make_ocean() -> void:
	ocean = MeshInstance3D.new()
	var pm := PlaneMesh.new()
	pm.size = Vector2(700, 700)
	pm.subdivide_width = 280; pm.subdivide_depth = 280
	ocean.mesh = pm
	ocean_mat = ShaderMaterial.new()
	ocean_mat.shader = load("res://shaders/ocean.gdshader")
	var nt := NoiseTexture2D.new()
	nt.seamless = true; nt.width = 256; nt.height = 256; nt.generate_mipmaps = true
	var fn := FastNoiseLite.new(); fn.frequency = 0.02
	nt.noise = fn
	ocean_mat.set_shader_parameter("noise_tex", nt)
	ocean.material_override = ocean_mat
	ocean.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	ocean.extra_cull_margin = 16.0
	add_child(ocean)
	# far ocean ring (flat, cheap)
	var far := MeshInstance3D.new()
	var fp := PlaneMesh.new(); fp.size = Vector2(6000, 6000); fp.subdivide_width = 2; fp.subdivide_depth = 2
	far.mesh = fp
	far.material_override = ocean_mat
	far.position.y = -0.35
	far.name = "FarOcean"
	far.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(far)
	# sea floor
	var floor_mi := MeshInstance3D.new()
	var fm := PlaneMesh.new(); fm.size = Vector2(3000, 3000)
	floor_mi.mesh = fm
	var m := StandardMaterial3D.new(); m.albedo_color = Color(0.42, 0.4, 0.3); m.roughness = 1.0
	floor_mi.material_override = m
	floor_mi.position.y = Game.SEA_FLOOR
	floor_mi.name = "SeaFloor"
	add_child(floor_mi)

func _make_weather() -> void:
	rain = GPUParticles3D.new()
	rain.amount = 3000
	rain.lifetime = 1.2
	rain.visibility_aabb = AABB(Vector3(-30, -30, -30), Vector3(60, 60, 60))
	var pm := ParticleProcessMaterial.new()
	pm.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_BOX
	pm.emission_box_extents = Vector3(25, 0.5, 25)
	pm.direction = Vector3(0.15, -1, 0.05)
	pm.spread = 3.0
	pm.initial_velocity_min = 20.0; pm.initial_velocity_max = 24.0
	pm.gravity = Vector3(0, -5, 0)
	rain.process_material = pm
	var q := QuadMesh.new(); q.size = Vector2(0.025, 0.6)
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.albedo_color = Color(0.75, 0.82, 0.9, 0.35)
	m.billboard_mode = BaseMaterial3D.BILLBOARD_FIXED_Y
	q.material = m
	rain.draw_pass_1 = q
	rain.emitting = false
	add_child(rain)
	if not Game.dedicated:
		for n in AMB_LOOPS:
			var pl := Game.loop_player(n, -80.0)
			if n == "amb_underwater": pl.bus = &"Master"   # already sounds submerged: keep it out of the low-pass
			add_child(pl)
			amb[n] = pl
			_amb_gain[n] = 0.0
			_amb_db[n] = -80.0

var storm_override := -1.0
func storm_level(t: float) -> float:
	if storm_override >= 0.0: return storm_override
	var seg := floorf(t / 600.0)
	var r := fposmod(sin(seg * 12.9898 + Game.world_seed * 0.37) * 43758.5453, 1.0)
	if r < 0.62: return 0.0
	var f := fposmod(t, 600.0) / 600.0
	return smoothstep(0.0, 0.2, f) * smoothstep(1.0, 0.8, f) * (0.6 + 0.4 * r)

func wind_strength() -> float:
	return 1.0 + storm * 0.7

func _update_weather(t: float, dt: float, cam_pos: Vector3, under: bool) -> void:
	m23_weather = m23_weather_at(t)   # --- M23 weather: clear / fog / monsoon / storm
	storm = storm_level(t)
	if m23_weather == "monsoon": storm = maxf(storm, 0.58)
	elif m23_weather == "storm": storm = maxf(storm, 0.85)
	Waves.amp_scale = 1.0 + 1.5 * storm
	ocean_mat.set_shader_parameter("amp_scale", Waves.amp_scale)
	ocean_mat.set_shader_parameter("tide_y", Waves.m23_tide(t))   # --- M23 tides
	rain.emitting = storm > 0.2 and not under
	rain.amount_ratio = clampf((storm - 0.2) * 1.6, 0.05, 1.0)
	rain.global_position = cam_pos + Vector3(0, 14, 0)
	# --- M18 sky: the (unshaded) rain streaks follow the light: faint at night, lit up by a lightning flash
	var rk := clampf(lerpf(0.12, 1.0, _m18_day) + (m18_sky.flash_pulse if m18_sky else 0.0), 0.0, 1.0)
	var rmat := (rain.draw_pass_1 as QuadMesh).material as StandardMaterial3D
	if rmat: rmat.albedo_color = Color(0.75 * rk, 0.82 * rk, 0.9 * rk, 0.35)
	# weather loops: target levels only, _update_ambience fades the players towards them
	_amb_db["wind_loop"] = lerpf(-30.0, -4.0, storm) if not under else -40.0
	_amb_db["rain_loop"] = lerpf(-45.0, -6.0, clampf((storm - 0.2) * 1.5, 0, 1)) if not under else -45.0
	_amb_db["ocean_loop"] = (-6.0 + storm * 4.0) if not under else -30.0
	# lightning: deterministic per second so every player sees the same flashes
	var sec := int(t)
	if sec != _last_flash:
		_last_flash = sec
		var h := fposmod(sin(sec * 78.233 + Game.world_seed) * 43758.5453, 1.0)
		if storm > 0.55 and h < 0.04:
			_flash = 0.4   # --- M18 sky: long enough for the bolt's return strokes (was 0.25)
			# --- M18 sky: a branching bolt far out over the sea (direction, distance and shape from the same second,
			# so every player sees the same one); the thunder comes later the further away it struck
			var bd := SkyFxScript.bolt_dist(sec, Game.world_seed)
			if m18_sky: m18_sky.strike(cam_pos, sec)
			var tdb := -2.0 + SkyFxScript.thunder_db(bd)
			get_tree().create_timer(SkyFxScript.thunder_delay(bd)).timeout.connect(func(): Game.sfx("thunder", null, tdb, 0.15))
			# --- end M18 sky
	_flash = maxf(_flash - dt, 0.0)

func wind_dir() -> Vector2:
	var a := sin(Game.now() * 0.004) * 1.2 + 0.3
	return Vector2(cos(a), sin(a))

# ================================================================== ambience & music (client cosmetics)
## Ambience loops (non-positional). Each fades towards a target level in _amb_db; the levels come from
## the weather (wind, rain, ocean) and from where the camera is: near or on an island by day or by
## night, close to a waterline, on a raft at sea, under water. Nothing of this exists on the dedicated server.
const AMB_LOOPS := ["ocean_loop", "wind_loop", "rain_loop", "amb_birds_day", "amb_jungle_night", "amb_shore",
	"amb_underwater", "raft_creak_loop"]
const AMB_SILENT := 0.0003            # linear gain below which a loop is paused
const BIOME_LIFE := {"jungle": 1.0, "mangrove": 0.9, "beach": 0.8, "rocky": 0.45, "volcanic": 0.4, "sandbar": 0.25}
const FIRE_DIST := 18.0               # campfire crackle is heard within this distance
const FIRE_DB := -2.0
const MUSIC_DB := -14.0
const MUSIC_GAP := 420.0              # at least this many seconds between two passes of the music
var _amb_gain := {}                   # loop -> current linear gain
var _amb_db := {}                     # loop -> target level (dB, -80 = off)
var _amb_acc := 1.0
var _amb_fast := 0.0                  # quick crossfade time left after going under / over the surface
var _amb_under := false
var _amb_land := 0.0                  # 0..1: island around the camera
var _amb_life := 0.8                  # how much wildlife the nearest island has
var _amb_shore := 0.0                 # 0..1: closeness to a waterline
var _amb_inland := 0.0                # 0..1: deep inland, far from any water (the open-sea loop fades)
var _amb_raft := 0.0                  # 0..1: standing on a raft at sea
var _muffle_amt := 0.0
var _fires: Array = []                # pool of 2 campfire crackle players: {p, id, want, pos, g}
var _music: AudioStreamPlayer
var _music_t := -1.0                  # seconds into the current pass, -1 = silent
var _music_cd := 45.0                 # no music before this many seconds
var _music_phase := -1.0
var _music_landed := {}               # island idx -> landed on it this session

func _update_ambience(dt: float, t: float, cp: Vector3, under: bool) -> void:
	if amb.is_empty() or dt <= 0.0: return
	_amb_acc += dt
	if _amb_acc >= 0.25:
		_amb_acc = 0.0
		_probe_ambience(cp)
		_probe_fires(cp)
	if under != _amb_under:
		_amb_under = under
		_amb_fast = 0.6
	_amb_fast = maxf(_amb_fast - dt, 0.0)
	var phase := fposmod(t / DAY_LENGTH + 0.3, 1.0)
	var day := clampf(sin((phase - 0.25) * TAU) * 3.0 + 0.3, 0.0, 1.0)
	var calm := 1.0 - storm * 0.75
	var duck := 0.12 if under else 1.0   # everything above the surface fades under water
	var life := _amb_land * _amb_life * calm * duck
	_amb_db["amb_birds_day"] = _amb_level(-6.0, life * smoothstep(0.15, 0.7, day))
	_amb_db["amb_jungle_night"] = _amb_level(-7.0, life * (1.0 - smoothstep(0.05, 0.5, day)))
	_amb_db["amb_shore"] = _amb_level(-5.0 + storm * 3.0, _amb_shore * _amb_shore * duck)
	_amb_db["raft_creak_loop"] = _amb_level(-8.0 + storm * 4.0, _amb_raft * (0.35 if under else 1.0))
	_amb_db["amb_underwater"] = -6.0 if under else -80.0
	_amb_db["ocean_loop"] = float(_amb_db["ocean_loop"]) - 10.0 * _amb_inland
	var k := 1.0 - exp(-dt * (7.0 if _amb_fast > 0.0 else 1.3))
	for n in amb:
		var pl: AudioStreamPlayer = amb[n]
		var goal := db_to_linear(float(_amb_db[n])) if float(_amb_db[n]) > -79.0 else 0.0
		var g: float = lerpf(float(_amb_gain[n]), goal, k)
		if absf(g - goal) < 0.0001: g = goal
		_amb_gain[n] = g
		var silent := g < AMB_SILENT and goal < AMB_SILENT
		if pl.stream_paused != silent: pl.stream_paused = silent
		if not silent: pl.volume_db = linear_to_db(maxf(g, 0.00001)) + Game.sfx_volume
	_muffle_amt = lerpf(_muffle_amt, 1.0 if under else 0.0, 1.0 - exp(-dt * 9.0))
	if not under and _muffle_amt < 0.01: _muffle_amt = 0.0
	Game.set_muffle(_muffle_amt)
	_update_fires(dt)
	_update_music(dt, phase)

static func _amb_level(full_db: float, amount: float) -> float:
	return full_db + linear_to_db(amount) if amount > 0.003 else -80.0

## A few times per second: how close the camera is to an island and to its waterline, and whether
## the local player stands on a raft at sea. Also notices the first landing on each island (music).
func _probe_ambience(cp: Vector3) -> void:
	var best: Island = null
	var bd := 1e9
	for isl in islands:
		var d: float = Vector2(cp.x - isl.position.x, cp.z - isl.position.z).length() - isl.radius
		if d < bd: bd = d; best = isl
	_amb_land = 0.0
	_amb_shore = 0.0
	_amb_inland = 0.0
	if best != null:
		_amb_land = clampf(1.0 - bd / 80.0, 0.0, 1.0)
		var lf: float = BIOME_LIFE.get(best.biome, 0.7)
		_amb_life = lf
		if bd < 60.0:
			var sd := _shore_distance(best, cp)
			_amb_shore = clampf(1.0 - (sd - 4.0) / 28.0, 0.0, 1.0)
			if best.height_world(cp.x, cp.z) > 0.0: _amb_inland = clampf((sd - 25.0) / 50.0, 0.0, 1.0)
	_amb_raft = 0.0
	var lp = local_player
	if lp == null or lp.dead: return
	var sid: int = lp.helm_sid if lp.helm_sid != 0 else lp.on_sid
	var s: Structure = structures.get(sid)
	if s != null and not s.is_land: _amb_raft = 1.0
	if best != null and lp.on_sid == 0 and not lp.swimming and lp.is_on_floor() and not _music_landed.has(best.idx):
		var gp: Vector3 = lp.global_position
		if best.height_world(gp.x, gp.z) > 0.3 and Vector2(gp.x - best.position.x, gp.z - best.position.z).length() < best.extent():
			_music_landed[best.idx] = true
			_music_cue()

## Distance from p to the island's waterline, measured along the line through the island centre
## (bisection on the analytic height: 9 samples).
func _shore_distance(isl: Island, p: Vector3) -> float:
	var v := Vector2(p.x - isl.position.x, p.z - isl.position.z)
	var d := v.length()
	var dir := v / d if d > 0.01 else Vector2(1, 0)
	var lo := isl.radius * 0.25        # inland: above water
	var hi := isl.radius * 1.6         # off the coast: under water
	if isl.height_local(dir.x * lo, dir.y * lo) <= 0.0: return 1e6
	for i in 8:
		var mid := (lo + hi) * 0.5
		if isl.height_local(dir.x * mid, dir.y * mid) > 0.0: lo = mid
		else: hi = mid
	return absf(d - (lo + hi) * 0.5)

## The two nearest campfires within FIRE_DIST get a crackle loop (3D). A slot moving to another fire
## fades out first, so nothing ever pops.
func _probe_fires(cp: Vector3) -> void:
	if _fires.is_empty():
		for i in 2:
			var p := Game.loop_player_3d("fire_crackle_loop", -80.0, FIRE_DIST)
			add_child(p)
			_fires.append({"p": p, "id": "", "want": "", "pos": Vector3.ZERO, "wpos": Vector3.ZERO, "g": 0.0})
	var found: Array = []
	for s in structures.values():
		if (s as Node3D).global_position.distance_squared_to(cp) > 6400.0: continue
		for k in s.pieces:
			if s.pieces[k]["kind"] != "campfire": continue
			var fp: Vector3 = s.nearest_cell_world(k) + Vector3(0, 0.3, 0)
			var d2 := fp.distance_squared_to(cp)
			if d2 < FIRE_DIST * FIRE_DIST: found.append([d2, "%d:%s" % [s.sid, k], fp])
	if found.size() > 1: found.sort_custom(func(a, b): return a[0] < b[0])
	var free_slots: Array = []
	var left: Array = []
	for f in _fires: f["want"] = ""
	for i in mini(found.size(), 2):
		var hit := false
		for f in _fires:
			if f["id"] == found[i][1]:
				f["want"] = f["id"]; f["wpos"] = found[i][2]; hit = true
				break
		if not hit: left.append(found[i])
	for f in _fires:
		if f["want"] == "": free_slots.append(f)
	for i in mini(left.size(), free_slots.size()):
		free_slots[i]["want"] = left[i][1]
		free_slots[i]["wpos"] = left[i][2]

func _update_fires(dt: float) -> void:
	for f in _fires:
		var p: AudioStreamPlayer3D = f["p"]
		var tgt := 0.0
		if f["want"] != "":
			if f["id"] == f["want"]:
				tgt = 1.0
				f["pos"] = f["wpos"]
			elif float(f["g"]) <= 0.001:
				f["id"] = f["want"]; f["pos"] = f["wpos"]; tgt = 1.0
		var g := move_toward(float(f["g"]), tgt, dt * 1.5)
		f["g"] = g
		if g <= 0.001:
			if p.playing: p.stop()
			continue
		p.global_position = f["pos"]
		p.volume_db = FIRE_DB + linear_to_db(g) + Game.sfx_volume
		if not p.playing: p.play(randf() * 10.0)

## A soft music pass now and then: at dawn and on the first landing on an island, at most once
## every MUSIC_GAP seconds; it fades in, plays once and fades out.
func _music_cue() -> void:
	if _music_t >= 0.0 or _music_cd > 0.0 or storm > 0.45 or Game.dedicated: return
	if _music == null:
		_music = AudioStreamPlayer.new()
		_music.stream = Game.stream("music_calm")
		_music.bus = &"Music"
		add_child(_music)
	_music.volume_db = -80.0
	_music.play()
	_music_t = 0.0
	_music_cd = MUSIC_GAP

func _update_music(dt: float, phase: float) -> void:
	_music_cd -= dt
	if _music_phase >= 0.0 and _music_phase < 0.255 and phase >= 0.255 and phase - _music_phase < 0.02:
		_music_cue()   # sunrise
	_music_phase = phase
	if _music_t < 0.0 or _music == null: return
	_music_t += dt
	var length := _music.stream.get_length()
	if _music_t >= length or not _music.playing:
		_music.stop()
		_music_t = -1.0
		return
	var g := minf(_music_t / 4.0, 1.0) * clampf((length - _music_t) / 8.0, 0.0, 1.0) * (1.0 - storm)
	_music.volume_db = MUSIC_DB + Game.sfx_volume + linear_to_db(maxf(g, 0.00001))

func _exit_tree() -> void:
	Game.set_muffle(0.0)

func _process(dt: float) -> void:
	var t := Game.now()
	if not Game.is_server(): Creature.net_rt = _cm_clock.render_time()   # --- M17 net: creature playout time
	ocean_mat.set_shader_parameter("wtime", t)
	for isl in islands:
		if isl.terrain_mat: isl.terrain_mat.set_shader_parameter("wtime", t)
	var cam := get_viewport().get_camera_3d()
	if cam:
		var cp := cam.global_position
		ocean.global_position = Vector3(snappedf(cp.x, 2.5), 0, snappedf(cp.z, 2.5))
		get_node("FarOcean").global_position = Vector3(cp.x, -0.6, cp.z)
		get_node("SeaFloor").global_position = Vector3(cp.x, Game.SEA_FLOOR, cp.z)
		var under := cp.y < Waves.height(cp.x, cp.z, t) - 0.05
		_update_weather(t, dt, cp, under)
		_update_ambience(dt, t, cp, under)
		ocean_mat.set_shader_parameter("underwater", 1.0 if under else 0.0)
		if under:
			env.fog_light_color = Color(0.03, 0.2, 0.27)
			_set_fog(1.0, 0.0, 70.0, 0.5, 0.4, 0.3)     # ~ the old exponential 0.035 murk
		else:
			env.fog_light_color = _fog_col * FOG_TINT
			_set_fog(FOG_MAX, FOG_BEGIN, FOG_END, FOG_CURVE, 0.5, 0.12)
		sky_mat.set_shader_parameter("bounce", 0.0 if under else 1.0)
		_update_snow(cp, under, t)
		get_node("FarOcean").visible = not under
		env.background_mode = Environment.BG_COLOR if under else Environment.BG_SKY
		env.background_color = Color(0.03, 0.2, 0.27)
	# --- M18 review: sun, sky colours and light are cosmetic: nothing draws them on the headless dedicated server
	if not Game.dedicated:
		_update_day(t)
		sky_mat.set_shader_parameter("cover", 0.38 + storm * 0.6)
		if storm > 0.0 or _flash > 0.0:
			var grey := Color(0.32, 0.36, 0.4) * lerpf(0.42, 1.0, _m18_day)   # --- M18 sky: storm clouds are dark at night
			sky_mat.sky_top_color = sky_mat.sky_top_color.lerp(grey * 0.7, storm * 0.85)
			sky_mat.sky_horizon_color = sky_mat.sky_horizon_color.lerp(grey, storm * 0.8)
			sky_mat.ground_horizon_color = sky_mat.sky_horizon_color
			_fog_col = sky_mat.sky_horizon_color
			sun.light_energy *= 1.0 - storm * 0.65
			if not get_viewport().get_camera_3d() or get_viewport().get_camera_3d().global_position.y > 0.0:
				var fog_k := maxf(storm, 0.72 if m23_weather == "fog" else 0.0)   # --- M23 weather: foggy day
				_set_fog(lerpf(FOG_MAX, 0.97, fog_k), FOG_BEGIN * (1.0 - fog_k), lerpf(FOG_END, 260.0, fog_k), lerpf(FOG_CURVE, 0.5, fog_k), 0.5, 0.12 + fog_k * 0.2)
			if _flash > 0.0:
				_m18_flash_light()   # --- M18 sky: the flash follows the bolt's return strokes, from the bolt's side
	# debris bobbing
	for id in debris:
		var d: Dictionary = debris[id]
		var n: Node3D = d["node"]
		if n == null or d.get("hooked", false): continue
		var p := debris_pos(d, t)
		n.global_position = p
		n.rotation.z = sin(t * 1.3 + id) * 0.12
	_m17_apex_client(dt)   # --- M17 apex: octopus hold, trophy quests (local player)
	if not Game.dedicated:
		_m19_hazards_client(dt)   # --- M19 hazards: clam valves, a clam's hold, jellyfish glow
		_m23_client_tick(dt)      # --- M23 weather: waterspout rotation & spray
	if Game.is_server() and ready_for_play:
		_server_tick(dt)

var _fog_col := Color(0.62, 0.74, 0.85)
# Aerial perspective: depth fog, so nothing within ~30 m is hazed (crisp near image) while distant islands
# and the sea fade into a light blue haze. The same fog mode is used under water (a short, dense range
# close to the old exponential murk), so diving never switches shader variants.
const FOG_BEGIN := 30.0
const FOG_END := 1000.0
const FOG_MAX := 0.88
const FOG_CURVE := 0.7                      # ~5 % at 100 m, ~15 % at 200 m, ~50 % at 500 m
const FOG_TINT := Color(0.88, 0.95, 1.06)   # horizon colour -> slightly bluer haze, never grey

func _set_fog(amount: float, begin: float, end: float, curve: float, aerial: float, sky: float) -> void:
	env.fog_density = amount      # FOG_MODE_DEPTH: maximum fog amount reached at fog_depth_end
	env.fog_depth_begin = begin
	env.fog_depth_end = end
	env.fog_depth_curve = curve
	env.fog_aerial_perspective = aerial
	env.fog_sky_affect = sky

var _snow: GPUParticles3D
var _shafts: MultiMeshInstance3D
var _shaft_mat: StandardMaterial3D
var _shaft_cell := Vector2i(1 << 30, 0)

func _setup_underwater_fx() -> void:
	# light shafts from the surface (y-billboards, additive)
	var img := Image.create(32, 128, false, Image.FORMAT_RGBA8)
	for y in 128:
		for x in 32:
			var u := float(x) / 31.0; var v := 1.0 - float(y) / 127.0
			var a := pow(sin(PI * u), 2.0) * pow(v, 1.6) * (0.75 + 0.25 * sin(u * 19.0 + v * 3.0))
			img.set_pixel(x, y, Color(1, 1, 1, a))
	var stex := ImageTexture.create_from_image(img)
	_shaft_mat = StandardMaterial3D.new()
	_shaft_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_shaft_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	_shaft_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_shaft_mat.billboard_mode = BaseMaterial3D.BILLBOARD_FIXED_Y
	_shaft_mat.billboard_keep_scale = true
	_shaft_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	_shaft_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	_shaft_mat.albedo_texture = stex
	_shaft_mat.albedo_color = Color(0.55, 0.85, 0.8, 0.15)
	# --- M18 shafts: fade out where a shaft meets the sea bed, a rock or a cave wall instead of a hard cut line
	_shaft_mat.proximity_fade_enabled = true
	_shaft_mat.proximity_fade_distance = 1.6
	# drawn after the sea surface (also a transparent pass object, sorted as the nearest): before, its underside
	# covered the bright upper part of every shaft and they only showed against dark rock, i.e. inside the caves
	_shaft_mat.render_priority = 1
	var sq := QuadMesh.new(); sq.size = Vector2(1, 1); sq.material = _shaft_mat
	var smm := MultiMesh.new(); smm.transform_format = MultiMesh.TRANSFORM_3D; smm.mesh = sq
	smm.instance_count = 49
	_shafts = MultiMeshInstance3D.new()
	_shafts.multimesh = smm
	_shafts.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_shafts.custom_aabb = AABB(Vector3(-30, -30, -30), Vector3(60, 32, 60))
	_shafts.visible = false
	add_child(_shafts)
	# floating particles ("marine snow") around the camera underwater
	_snow = GPUParticles3D.new()
	_snow.amount = 220
	_snow.lifetime = 6.0
	_snow.preprocess = 6.0
	_snow.local_coords = false
	_snow.visibility_aabb = AABB(Vector3(-14, -14, -14), Vector3(28, 28, 28))
	var pm := ParticleProcessMaterial.new()
	pm.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_BOX
	pm.emission_box_extents = Vector3(12, 8, 12)
	pm.gravity = Vector3(0, -0.05, 0)
	pm.initial_velocity_min = 0.0; pm.initial_velocity_max = 0.15
	pm.spread = 180.0
	pm.turbulence_enabled = true; pm.turbulence_noise_strength = 0.3; pm.turbulence_noise_speed_random = 0.2
	pm.scale_min = 0.5; pm.scale_max = 1.5
	_snow.process_material = pm
	var q := QuadMesh.new(); q.size = Vector2(0.03, 0.03)
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.albedo_color = Color(0.8, 0.95, 0.9, 0.45)
	# round soft specks instead of little squares
	var speck := GradientTexture2D.new()
	speck.width = 16; speck.height = 16
	speck.fill = GradientTexture2D.FILL_RADIAL
	speck.fill_from = Vector2(0.5, 0.5); speck.fill_to = Vector2(1.0, 0.5)
	var sg := Gradient.new()
	sg.set_color(0, Color(1, 1, 1, 1)); sg.set_color(1, Color(1, 1, 1, 0))
	speck.gradient = sg
	m.albedo_texture = speck
	# specks right in front of the lens would be drawn as big squares: fade them in from 0.35 m
	m.distance_fade_mode = BaseMaterial3D.DISTANCE_FADE_PIXEL_ALPHA
	m.distance_fade_min_distance = 0.35
	m.distance_fade_max_distance = 0.9
	q.material = m
	_snow.draw_pass_1 = q
	_snow.emitting = false
	add_child(_snow)

func _update_snow(cp: Vector3, under: bool, t: float) -> void:
	if _snow == null: return
	_snow.global_position = cp
	if _snow.emitting != under: _snow.emitting = under
	_snow.visible = under
	_shafts.visible = under and not m18_in_cave(cp)   # --- M18 shafts: no surface light shafts inside a sea cave
	if ocean_mat: ocean_mat.set_shader_parameter("underwater", 1.0 if under else 0.0)
	if under:
		# shafts drift slowly with the waves; fade at night, in storms and deep down
		# world-anchored shafts: one hashed candidate per 7 m cell around the camera
		var cell := Vector2i(floori(cp.x / 7.0), floori(cp.z / 7.0))
		if cell != _shaft_cell:
			_shaft_cell = cell
			_shafts.global_position = Vector3(cell.x * 7.0, 0.0, cell.y * 7.0)
			var mm := _shafts.multimesh
			var i := 0
			for dx in range(-3, 4):
				for dz in range(-3, 4):
					var hsh := hash(Vector2i(cell.x + dx, cell.y + dz))
					var rr := RandomNumberGenerator.new(); rr.seed = hsh
					var on := rr.randf() < 0.55
					var w := rr.randf_range(0.8, 2.6); var h := rr.randf_range(14.0, 24.0)
					var off := Vector3(dx * 7.0 + rr.randf() * 7.0, -h * 0.5 + 0.3, dz * 7.0 + rr.randf() * 7.0)
					# --- M18 shafts: a shaft ends where its column meets the sea bed, a rock, a wreck or a cave roof
					if on:
						var wx := cell.x * 7.0 + off.x; var wz := cell.y * 7.0 + off.z
						h = m18_shaft_len(wx, wz, w * 0.5, h)
						on = h >= 2.5
						off.y = -h * 0.5 + 0.3
					mm.set_instance_transform(i, Transform3D(Basis().scaled(Vector3(w if on else 0.0, h, 1)), off))
					i += 1
		var day := clampf(sun.light_energy / 1.2, 0.0, 1.0) if sun else 1.0
		var depth_fade := clampf(1.0 + cp.y / 30.0, 0.2, 1.0)
		_shaft_mat.albedo_color.a = 0.16 * day * depth_fade * (0.85 + 0.15 * sin(t * 0.7)) * (1.0 - storm * 0.7) * m18_shaft_boost

# --- M18 shafts ------------------------------------------------------------------------------------------------
## Light shafts are y-billboards up to 2.6 m wide: each is cut to the free water below the surface along its column,
## tested on the centre line and on four points half a width out (the quad turns to face the camera), against the
## island terrain (height function, also where a ray would start inside the ground) and against everything solid on
## layer 1 (rocks, cave shells, wrecks) by a ray. The texture fades out towards the bottom end, so a cut shaft dies
## away before the obstacle; the proximity fade of the material hides what is left of the contact.
var m18_shaft_boost := 1.0   # debug renders only (tools/dbg/m18_terrain.gd)
var _m18_cave_aabb := AABB()

func m18_shaft_len(x: float, z: float, half_w: float, h: float) -> float:
	const TOP := 0.3
	var space := get_world_3d().direct_space_state if is_inside_tree() else null
	var best := h
	for o in [Vector2.ZERO, Vector2(half_w, 0), Vector2(-half_w, 0), Vector2(0, half_w), Vector2(0, -half_w)]:
		var px: float = x + o.x; var pz: float = z + o.y
		var ground := terrain_height(px, pz)
		best = minf(best, TOP - ground - 0.6)
		if best < 2.5: return 0.0
		if space:
			var q := PhysicsRayQueryParameters3D.create(Vector3(px, TOP, pz), Vector3(px, TOP - best, pz), 1)
			var hit := space.intersect_ray(q)
			if not hit.is_empty(): best = minf(best, TOP - (hit["position"] as Vector3).y - 0.6)
	return maxf(best, 0.0)

## True when p is inside one of the sea caves (inside the bounds of its rock shell).
func m18_in_cave(p: Vector3) -> bool:
	if caves.is_empty(): return false
	if _m18_cave_aabb.size == Vector3.ZERO:
		var cm := Game.model_mesh("sea_cave")
		_m18_cave_aabb = cm.get_aabb().grow(-0.3) if cm else AABB(Vector3(-6, 0, -10), Vector3(12, 7, 20))
	for cv in caves:
		var c: Node3D = cv["node"]
		if c.global_position.distance_squared_to(p) > 900.0: continue
		if _m18_cave_aabb.has_point(c.to_local(p)): return true
	return false
func _update_day(t: float) -> void:
	# --- M18 sky: the sun rises in the east and sets in the west (SkyFx.sun_dir) instead of bobbing up and down at
	# one azimuth; the light, the sky's colours and the sunrise / sunset glow follow its height, the night belongs to
	# the moon (SkyFx.sky_tick). Full daylight keeps the v17 colours and energies.
	var phase := fposmod(t / DAY_LENGTH + 0.3, 1.0)     # 0.25 = sunrise, 0.75 = sunset
	var elev := sin((phase - 0.25) * TAU)         # >0 day
	var sd: Vector3 = SkyFxScript.sun_dir(t)
	var e := rad_to_deg(asin(clampf(sd.y, -1.0, 1.0)))
	var day := clampf(elev * 3.0 + 0.3, 0.0, 1.0)
	_m18_day = day
	var se := lerpf(0.0, 1.25, day) * smoothstep(-0.04, 0.02, sd.y)
	sun.light_energy = se
	sun.visible = se > 0.002            # a sun below the horizon casts nothing: no shadow pass at night
	if sd.y > -0.1: sun.basis = Basis.looking_at(-sd, Vector3.UP)
	# golden hour: the light warms as the sun gets low, orange right at the horizon (the day colour from ~18 deg up)
	var warm := 1.0 - smoothstep(0.0, 0.32, sd.y)
	sun.light_color = Color(1, 0.95, 0.88).lerp(Color(1.0, 0.63, 0.37), warm * 0.85).lerp(Color(1.0, 0.45, 0.24), (1.0 - smoothstep(-0.02, 0.1, sd.y)) * 0.6)
	var mb := SkyFxScript.moon_factor(t) * (1.0 - smoothstep(-0.12, 0.04, sd.y))   # moonlit night sky
	var cols := _m18_sky_cols(e)
	var top: Color = cols[0]
	var hor: Color = cols[1]
	sky_mat.sky_top_color = top + Color(0.035, 0.06, 0.12) * mb
	sky_mat.sky_horizon_color = hor + Color(0.09, 0.12, 0.2) * mb
	sky_mat.ground_horizon_color = sky_mat.sky_horizon_color
	sky_mat.ground_bottom_color = (Color(0.015, 0.03, 0.055) + Color(0.025, 0.05, 0.09) * mb).lerp(Color(0.05, 0.15, 0.25), day)
	_fog_col = sky_mat.sky_horizon_color
	# night: the eye adapts (a little more exposure) and starlight / airglow keep a faint bluish floor of light, so
	# even a new-moon night is dark but never pitch black; the moon adds its own light on top (SkyFx)
	var nf := 1.0 - smoothstep(-0.2, -0.04, sd.y)
	env.ambient_light_energy = lerpf(lerpf(0.25, 0.9, day), 0.5, nf)
	env.ambient_light_sky_contribution = lerpf(1.0, 0.45, nf)
	env.tonemap_exposure = lerpf(1.0, 1.3, nf)
	_cloud_off = Vector2(t * 0.004, t * 0.0015)
	sky_mat.set_shader_parameter("cloud_offset", _cloud_off)
	sky_mat.set_shader_parameter("day", day)
	sky_mat.set_shader_parameter("sun_tint", sun.light_color)
	sky_mat.set_shader_parameter("sun_dir", sd)
	sky_mat.set_shader_parameter("sun_energy", se * (1.0 - storm * 0.65))
	sky_mat.set_shader_parameter("glow", smoothstep(-9.5, -1.5, e) * (1.0 - smoothstep(4.0, 16.0, e)) * (1.0 - clampf(storm * 1.5, 0.0, 1.0)))
	ocean_mat.set_shader_parameter("deep_color", Color(0.005, 0.03, 0.06).lerp(Color(0.015, 0.14, 0.3), day))
	ocean_mat.set_shader_parameter("shallow_color", Color(0.02, 0.08, 0.12).lerp(Color(0.1, 0.68, 0.66), day))
	ocean_mat.set_shader_parameter("foam_color", Color(0.22, 0.25, 0.3).lerp(Color(0.92, 0.96, 0.98), day))
	if m18_sky: m18_sky.sky_tick(t, get_process_delta_time(), sky_mat, storm, m18_rainbow_level(t))

# ================================================================== M18 sky: sun and moon, sky colours, rainbow, flash
const SkyFxScript := preload("res://scripts/sky_fx.gd")
var m18_sky: Node3D = null          # SkyFx: moon, mist, bolts, night-sky uniforms (null on the dedicated server)
var m18_rainbow_force := -1.0       # debug / tests (--rainbow=1): >= 0 forces the rainbow's strength
var _m18_day := 1.0
## Sky colours by the sun's height in degrees: [elevation, zenith, horizon]. From 14 deg up it is the v17 day.
const M18_SKY_KEYS := [
	[-18.0, Color(0.016, 0.025, 0.055), Color(0.065, 0.085, 0.14)],
	[-10.0, Color(0.024, 0.04, 0.09), Color(0.075, 0.095, 0.16)],
	[-5.0, Color(0.045, 0.09, 0.24), Color(0.2, 0.24, 0.4)],
	[-1.0, Color(0.1, 0.2, 0.46), Color(0.48, 0.48, 0.56)],
	[3.0, Color(0.16, 0.34, 0.68), Color(0.68, 0.67, 0.7)],
	[8.0, Color(0.21, 0.43, 0.76), Color(0.68, 0.76, 0.85)],
	[14.0, Color(0.22, 0.45, 0.78), Color(0.68, 0.8, 0.9)],
]

func _m18_sky_cols(e: float) -> Array:
	var keys: Array = M18_SKY_KEYS
	var first: Array = keys[0]
	if e <= float(first[0]): return [first[1], first[2]]
	for i in range(1, keys.size()):
		var b: Array = keys[i]
		if e <= float(b[0]):
			var a: Array = keys[i - 1]
			var f := (e - float(a[0])) / (float(b[0]) - float(a[0]))
			return [(a[1] as Color).lerp(b[1], f), (a[2] as Color).lerp(b[2], f)]
	var last: Array = keys[keys.size() - 1]
	return [last[1], last[2]]

## Rainbow strength at world time t (the same for every player): for a minute or two after real rain stops, with the
## sun between ~5 and ~40 deg high (a higher sun puts the 42 deg bow below the horizon). Never at night.
func m18_rainbow_level(t: float) -> float:
	if m18_rainbow_force >= 0.0: return m18_rainbow_force
	var sy := SkyFxScript.sun_dir(t).y
	var sun_ok := smoothstep(0.06, 0.12, sy) * (1.0 - smoothstep(0.55, 0.66, sy))
	if sun_ok <= 0.0: return 0.0
	var now_rain := storm_level(t)
	if now_rain >= 0.25: return 0.0
	var recent := 0.0
	for k in range(1, 9): recent = maxf(recent, storm_level(t - 15.0 * k))
	return sun_ok * smoothstep(0.3, 0.45, recent) * (1.0 - smoothstep(0.08, 0.25, now_rain))

## Lightning flash: the scene is lit from the bolt's side in time with its return strokes (the sun light is borrowed
## for it, also at night when it is otherwise off; the next _update_day puts it back).
func _m18_flash_light() -> void:
	var pulse: float = m18_sky.flash_pulse if m18_sky else clampf(_flash / 0.25, 0.0, 1.0)
	sky_mat.sky_horizon_color = sky_mat.sky_horizon_color.lerp(Color(0.9, 0.92, 1.0), pulse * lerpf(0.3, 0.8, _m18_day))
	if pulse <= 0.01: return
	var bd := SkyFxScript.bolt_dir(_last_flash, Game.world_seed)
	if m18_sky: bd = m18_sky.bolt_world_dir()
	sky_mat.set_shader_parameter("flash_dir", bd)
	sun.visible = true
	sun.basis = Basis.looking_at(-(bd + Vector3(0.0, 0.9, 0.0)).normalized(), Vector3.UP)
	sun.light_color = Color(0.85, 0.9, 1.0)
	sun.light_energy = maxf(sun.light_energy, 2.6 * pulse)

## Debug renders: a bolt in direction dir (horizontal) at once, with its flash, held until called with dist <= 0.
func m18_debug_bolt(dir: Vector3, dist: float) -> void:
	if m18_sky == null: return
	if dist <= 0.0:
		m18_sky.bolt_hold = false
		_flash = 0.0
		return
	var cam := get_viewport().get_camera_3d()
	var cp: Vector3 = cam.global_position if cam else Vector3.ZERO
	var sec := int(Game.now())
	m18_sky.strike(cp, sec)
	m18_sky.bolt.transform = Transform3D(Basis(Vector3.UP, atan2(-dir.x, -dir.z)), Vector3(cp.x, 0.0, cp.z) + dir.normalized() * dist)
	m18_sky.bolt_dist_m = dist
	m18_sky.bolt_hold = true
	_last_flash = sec
	_flash = 1e6
# --- end M18 sky

func time_of_day_text() -> String:
	var phase := fmod(Game.now() / DAY_LENGTH + 0.3, 1.0)
	var h := int(phase * 24.0)
	var m := int(fmod(phase * 24.0, 1.0) * 60.0)
	return "%02d:%02d" % [h, m]

# ================================================================== world generation
func generate(seed_: int) -> void:
	Game.world_seed = seed_
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_
	var centers := []
	# first island lies downstream so new players find land soon
	var cur := Structure.CURRENT.normalized()
	centers.append([Vector2(cur.x, cur.y) * 170.0 + Vector2(0, 25), 34.0])
	var tries := 0
	var bl: Array = []
	for k in 5: bl.append_array(["beach", "jungle", "rocky", "volcanic", "mangrove", "sandbar"])
	# deterministic shuffle
	for k in range(bl.size() - 1, 0, -1):
		var j := rng.randi() % (k + 1)
		var tmp = bl[k]; bl[k] = bl[j]; bl[j] = tmp
	var biomes_for := ["beach"]
	while centers.size() < 24 and tries < 800:
		tries += 1
		var a := rng.randf() * TAU
		var r := rng.randf_range(160.0, 1800.0)
		var c := Vector2(cos(a), sin(a)) * r
		var bio: String = bl[centers.size() % bl.size()]
		var rad := rng.randf_range(24.0, 62.0)
		match bio:
			"sandbar": rad = rng.randf_range(11.0, 17.0)
			"volcanic": rad = rng.randf_range(45.0, 70.0)
			"mangrove": rad = rng.randf_range(30.0, 55.0)
		var ok := true
		for o in centers:
			if c.distance_to(o[0]) < (rad + o[1]) * 1.7 + 40.0: ok = false; break
		if ok:
			centers.append([c, rad]); biomes_for.append(bio)
	for i in centers.size():
		var isl := Island.new()
		var biome: String = biomes_for[i]
		isl.biome = biome
		var pk := rng.randf_range(5.0, 13.0)
		match biome:
			"rocky": pk += 5.0
			"volcanic": pk = rng.randf_range(18.0, 26.0)
			"mangrove": pk = rng.randf_range(1.8, 2.8)
			"sandbar": pk = rng.randf_range(1.5, 2.3)
		isl.setup(i, centers[i][0], centers[i][1], pk, seed_ * 100 + i)
		add_child(isl)
		isl.build()
		islands.append(isl)
	gulls = preload("res://scripts/gulls.gd").new()
	add_child(gulls)
	_make_wrecks(rng)
	_make_caves(rng)
	_make_story(rng)
	for isl in islands:
		var a := rng.randf() * TAU
		if Game.dedicated: continue   # --- M19 review: cosmetic, none on the dedicated server (the draw stays: same world)
		var fs := preload("res://scripts/fish_school.gd").new()
		fs.center = isl.position + Vector3(cos(a), 0, sin(a)) * (isl.radius * 1.25 + 8.0)
		fs.radius = 6.0
		add_child(fs)
	_m17_make_apex_lairs(seed_)   # --- M17 apex: lairs of the crocodiles, groupers and octopuses + their notes
	_m19_hazards_generate(seed_)   # --- M19 hazards: urchins, lionfish patches, giant clams, the note (own RNG)
	_m23_generate(seed_)           # --- M23 biomes: atolls, kelp forests, freshwater springs, land caves (own RNG)
	# --- M19 reef: reef decoration streaming, reef fish, the sea-depth map of the shallows for the sea shader and the
	# under-water upwelling light (scripts/reef_life.gd); cosmetic only, nothing of it on the dedicated server
	if not Game.dedicated and m19_reef == null:
		m19_reef = M19ReefLifeScript.new()
		add_child(m19_reef)
		m19_reef.setup(self)
	# --- end M19 reef
	apply_graphics()

func _make_wrecks(rng: RandomNumberGenerator) -> void:
	var wmesh := Game.model_mesh("wreck")
	var shape := wmesh.create_trimesh_shape()
	for i in range(1, mini(9, islands.size())):
		var isl: Island = islands[i]
		var pos := Vector3.ZERO
		var found := false
		for k in 12:
			var a := rng.randf() * TAU
			pos = isl.position + Vector3(cos(a), 0, sin(a)) * (isl.radius * 1.5 + rng.randf_range(15.0, 30.0))
			if terrain_height(pos.x, pos.z) < -7.0:
				found = true; break
		if not found: continue
		var w := StaticBody3D.new()
		w.name = "Wreck%d" % wrecks.size()
		w.position = pos + Vector3(0, -0.45, 0)
		w.rotation.y = rng.randf() * TAU
		var mi := MeshInstance3D.new(); mi.mesh = wmesh
		mi.visibility_range_end = 600.0
		w.add_child(mi)
		var cs := CollisionShape3D.new(); cs.shape = shape
		w.add_child(cs)
		add_child(w)
		var crates := {}
		var wi := wrecks.size()
		for k in 3:
			var rid := "w%d_%d" % [wi, k]
			var c := StaticBody3D.new()
			c.position = Vector3(rng.randf_range(-0.7, 0.7), -0.1, -2.4 + k * 1.9)
			c.rotation.y = rng.randf() * TAU
			c.set_meta("res_id", rid); c.set_meta("res_kind", "wreck_crate")
			var cm := MeshInstance3D.new(); cm.mesh = Game.model_mesh("crate")
			c.add_child(cm)
			var ccs := CollisionShape3D.new(); var bx := BoxShape3D.new(); bx.size = Vector3(0.75, 0.75, 0.75)
			ccs.shape = bx; c.add_child(ccs)
			w.add_child(c)
			crates[rid] = c
		wrecks.append({"node": w, "crates": crates})

func _note_body(i: int, pos: Vector3, yaw: float) -> void:
	var b := StaticBody3D.new()
	b.set_meta("note_id", i)
	b.position = pos; b.rotation.y = yaw
	var mi := MeshInstance3D.new(); mi.mesh = Game.model_mesh("note_scroll")
	b.add_child(mi)
	var cs := CollisionShape3D.new(); var bx := BoxShape3D.new(); bx.size = Vector3(0.5, 0.3, 0.5)
	cs.shape = bx; cs.position.y = 0.1; b.add_child(cs)
	add_child(b)
	while note_nodes.size() <= i: note_nodes.append(null)
	note_nodes[i] = b

func _camp(isl: Island, rng: RandomNumberGenerator, note_i: int) -> void:
	if isl.beach_points.is_empty(): return
	var bp: Vector3 = isl.beach_points[rng.randi() % isl.beach_points.size()]
	var inward := -Vector3(bp.x, 0, bp.z).normalized()
	var p := bp + inward * 3.0
	p.y = isl.height_local(p.x, p.z)
	var tent := MeshInstance3D.new(); tent.mesh = Game.model_mesh("camp_tent")
	tent.position = isl.position + p; tent.rotation.y = atan2(inward.x, inward.z)
	add_child(tent)
	var q := p + inward.rotated(Vector3.UP, 1.2) * 2.2
	q.y = isl.height_local(q.x, q.z)
	_note_body(note_i, isl.position + q + Vector3(0, 0.02, 0), rng.randf() * TAU)

func _make_story(rng: RandomNumberGenerator) -> void:
	# lighthouse on the island farthest from the start that is big enough
	var best := -1; var bd := 0.0
	for i in range(1, islands.size()):
		var il: Island = islands[i]
		if il.radius < 28.0 or il.biome == "mangrove": continue
		var d := il.position.length()
		if d > bd: bd = d; best = i
	lighthouse_island = best
	var nid := 0
	_camp(islands[0], rng, 0); nid = 1
	for wi in mini(3, wrecks.size()):
		var w: Node3D = wrecks[wi]["node"]
		_note_body(nid, w.to_global(Vector3(0.3, 0.1, 0.4)), rng.randf() * TAU); nid += 1
	# notes 4-5: camps on islands 3 and 6 (or whatever exists)
	for ii in [3, 6]:
		if ii < islands.size() and ii != best: _camp(islands[ii], rng, nid)
		nid += 1
	for ci in mini(2, caves.size()):
		var c: Node3D = caves[ci]["node"]
		_note_body(nid, _m17_cave_note_pos(c, -1.0), rng.randf() * TAU); nid += 1   # --- M17 review: out of the grouper's reach
	# notes 8-9 on a volcanic and a mangrove island
	for bio in ["volcanic", "mangrove"]:
		for i in range(1, islands.size()):
			if islands[i].biome == bio and i != best:
				_camp(islands[i], rng, nid); break
		nid += 1
	if best >= 0:
		var il: Island = islands[best]
		var top := Vector3.ZERO; var th := -99.0
		for k in 60:
			var a := rng.randf() * TAU; var r := sqrt(rng.randf()) * il.radius * 0.55
			var h := il.height_local(cos(a) * r, sin(a) * r)
			if h > th and h < 18.0: th = h; top = Vector3(cos(a) * r, h, sin(a) * r)
		lighthouse = StaticBody3D.new()
		lighthouse.set_meta("lighthouse", true)
		lighthouse.position = il.position + top - Vector3(0, 0.4, 0)
		var mi := MeshInstance3D.new(); mi.mesh = Game.model_mesh("lighthouse")
		lighthouse.add_child(mi)
		var cs := CollisionShape3D.new(); var cyl := CylinderShape3D.new(); cyl.radius = 2.4; cyl.height = 13.0
		cs.shape = cyl; cs.position.y = 6.5
		lighthouse.add_child(cs)
		add_child(lighthouse)
		_camp(il, rng, 10)
		var face := -top.normalized() if top.length() > 0.1 else Vector3(1, 0, 0)
		_note_body(11, lighthouse.position + Vector3(-face.x, 0, -face.z) * 3.2 + Vector3(0, 0.3, 0), 0.0)

@rpc("any_peer", "reliable", "call_local")
func rq_signal() -> void:
	if not Game.is_server() or rescued: return
	var sender := multiplayer.get_remote_sender_id()
	if sender == 0: sender = 1
	rescue_event.rpc(Game.player_label(sender))

@rpc("authority", "reliable", "call_local")
func rescue_event(who: String) -> void:
	rescued = true
	_light_beacon()
	if hud: hud.show_rescue(who)
	if local_player: local_player.on_rescued()

func _light_beacon() -> void:
	if lighthouse == null or lighthouse.has_node("Beacon"): return
	var l := OmniLight3D.new(); l.name = "Beacon"
	l.light_color = Color(1.0, 0.6, 0.25); l.light_energy = 8.0; l.omni_range = 60.0
	l.position = Vector3(0, 13.2, 0)
	l.set_script(preload("res://scripts/flicker.gd"))
	lighthouse.add_child(l)
	var f := Structure._make_fire_static()
	f.scale = Vector3.ONE * 3.0
	f.position = Vector3(0, 12.8, 0)
	lighthouse.add_child(f)

func _make_caves(rng: RandomNumberGenerator) -> void:
	var cmesh := Game.model_mesh("sea_cave")
	var shape := cmesh.create_trimesh_shape()
	var order: Array = []
	for i in range(1, islands.size()):
		if islands[i].biome in ["rocky", "volcanic"]: order.push_front(i)
		else: order.push_back(i)
	var anem := [Game.model_mesh("anemone0"), Game.model_mesh("anemone1")]
	for i in order:
		if caves.size() >= 7: break
		var isl: Island = islands[i]
		var pos := Vector3.ZERO
		var found := false
		var outdir := Vector3.ZERO
		for k in 60:
			var a := rng.randf() * TAU
			outdir = Vector3(cos(a), 0, sin(a))
			pos = isl.position + outdir * (isl.radius * 1.25 + 4.0 + k * 1.0)
			var hs: Array = []
			for o in [Vector2.ZERO, Vector2(7, 0), Vector2(-7, 0), Vector2(0, 7), Vector2(0, -7)]:
				hs.append(terrain_height(pos.x + o.x, pos.z + o.y))
			var mn: float = hs.min(); var mx: float = hs.max()
			if mn > -29.0 and mx < -7.0 and mx - mn < 3.5:
				pos.y = mx - 0.3
				found = true; break
		if not found: continue
		var ci := caves.size()
		var c := StaticBody3D.new()
		c.name = "Cave%d" % ci
		c.position = pos
		var d := -outdir   # entrance faces the island
		c.rotation.y = atan2(-d.x, -d.z)
		var mi := MeshInstance3D.new(); mi.mesh = cmesh
		mi.visibility_range_end = 400.0
		c.add_child(mi)
		var cs := CollisionShape3D.new(); cs.shape = shape
		c.add_child(cs)
		var lt := OmniLight3D.new()
		lt.light_color = Color(0.3, 0.9, 1.0); lt.light_energy = 1.6; lt.omni_range = 9.0
		lt.position = Vector3(0, 2.2, 2.0)
		c.add_child(lt)
		for k in 9:
			var am := MeshInstance3D.new(); am.mesh = anem[k % 2]
			var aa := rng.randf_range(-2.6, 2.6)
			am.position = Vector3(sin(aa) * rng.randf_range(3.5, 5.0), 0.0, cos(aa) * rng.randf_range(3.0, 4.2))
			am.rotation.y = rng.randf() * TAU
			am.scale = Vector3.ONE * rng.randf_range(0.8, 1.5)
			c.add_child(am)
		var rid := "c%d" % ci
		var cr := StaticBody3D.new()
		cr.position = Vector3(rng.randf_range(-1.0, 1.0), 0.0, 4.0)
		cr.rotation.y = PI + rng.randf_range(-0.4, 0.4)
		cr.set_meta("res_id", rid); cr.set_meta("res_kind", "cave_crate")
		var cm := MeshInstance3D.new(); cm.mesh = Game.model_mesh("treasure_chest")
		cr.add_child(cm)
		var ccs := CollisionShape3D.new(); var bx := BoxShape3D.new(); bx.size = Vector3(0.9, 0.7, 0.6)
		ccs.position.y = 0.35; ccs.shape = bx; cr.add_child(ccs)
		c.add_child(cr)
		add_child(c)
		caves.append({"node": c, "crate": cr, "rid": rid, "island": i})

func terrain_height(x: float, z: float) -> float:
	var best := Game.SEA_FLOOR
	for isl in islands:
		var dx: float = x - isl.position.x
		var dz: float = z - isl.position.z
		var e: float = isl.extent()
		if dx * dx + dz * dz < e * e:
			best = maxf(best, isl.height_local(dx, dz))
	return best

func island_near(p: Vector3, margin := 0.0) -> Island:
	for isl in islands:
		if Vector2(p.x - isl.position.x, p.z - isl.position.z).length() < isl.extent() + margin:
			return isl
	return null

func nearest_raft(p: Vector3) -> Structure:
	var best: Structure = null
	var bd := 1e9
	for s in structures.values():
		if s.is_land or s.foundation_count() == 0: continue
		var d: float = s.global_position.distance_to(p)
		if d < bd: bd = d; best = s
	return best

# ================================================================== graphics settings
var _gfx_connected := false

func apply_graphics() -> void:
	if not _gfx_connected:
		_gfx_connected = true
		Game.settings_changed.connect(apply_graphics)
	var q := Game.quality
	if env:
		env.ssao_enabled = q >= 2
		env.ssao_radius = 1.2 if q < 3 else 1.6
		env.glow_enabled = q >= 1
		env.ssil_enabled = q >= 3
		env.sdfgi_enabled = false
	if sun:
		sun.shadow_enabled = q >= 1
		sun.directional_shadow_max_distance = [40.0, 60.0, 90.0, 140.0][q]
		sun.directional_shadow_mode = DirectionalLight3D.SHADOW_ORTHOGONAL if q == 1 else DirectionalLight3D.SHADOW_PARALLEL_4_SPLITS
	RenderingServer.directional_shadow_atlas_set_size([1024, 2048, 4096, 8192][q], q >= 2)
	var vp := get_viewport()
	if vp:
		vp.scaling_3d_scale = [0.67, 0.85, 1.0, 1.0][q]
		# MSAA breaks the depth texture the water reads on several drivers: use FXAA/TAA instead
		vp.msaa_3d = Viewport.MSAA_DISABLED
		vp.use_taa = q >= 3
		vp.screen_space_aa = Viewport.SCREEN_SPACE_AA_FXAA if q <= 2 else Viewport.SCREEN_SPACE_AA_DISABLED
	_apply_view_distance(self)
	if local_player and is_instance_valid(local_player) and local_player.get("cam"):
		local_player.cam.fov = Game.fov
		local_player.cam.far = 3000.0 * clamp(Game.view_dist, 0.5, 1.0)

func _apply_view_distance(n: Node) -> void:
	if n is GeometryInstance3D:
		var g := n as GeometryInstance3D
		if g.visibility_range_end > 0.0 or g.has_meta("vis_base"):
			if not g.has_meta("vis_base"): g.set_meta("vis_base", g.visibility_range_end)
			g.visibility_range_end = float(g.get_meta("vis_base")) * Game.view_dist
	for c in n.get_children():
		_apply_view_distance(c)

# ================================================================== start / snapshot
func start_server(load_save: bool) -> void:
	var data := {}
	if load_save:
		data = _read_save()
	if data.is_empty():
		generate(Game.world_seed)
		var s := _create_structure(_alloc_id(), false, Vector2.ZERO, 0.0, 0.0)
		for k in [Structure.key_of(0, 0, 0, "f"), Structure.key_of(2, 0, 0, "f"), Structure.key_of(0, 0, 2, "f"), Structure.key_of(2, 0, 2, "f")]:
			s.set_piece(k, "foundation", 0, 100.0, {})
	else:
		Game.time_offset = float(data.get("time", 0.0)) - Time.get_ticks_msec() / 1000.0
		generate(int(data["seed"]))
		_next_id = int(data.get("next_id", 1))
		for sd in data["structures"]:
			_load_structure(sd)
		for rid in data.get("res", {}):
			res_regrow[rid] = Game.now() + float(data["res"][rid])
			_set_res(rid, false)
		for it in data.get("studied", []): studied[it] = true
		var ch = data.get("chars", {})
		if ch is Dictionary: chars = ch
		_net_gifts_load(data.get("gifts", {}))   # --- M17 net (optional save field)
	if data.get("rescued", false):
		rescued = true; _light_beacon()
		_recheck_research()
	_m17_apex_load(data)   # --- M17 apex: respawn timers of killed apex animals (optional save field)
	_m19_hazards_load(data)   # --- M19 hazards: clams kept shut (optional save field)
	_spawn_initial_creatures()
	_m22_load(data)   # --- M22 fauna: restore tamed goats (optional save field)
	_m23_load(data)   # --- M23 biomes: restore kelp/cave regrow timers (optional save field)
	ready_for_play = true
	if not Game.dedicated: _spawn_player_node(1)
	world_ready.emit()

func _alloc_id() -> int:
	_next_id += 1
	return _next_id

func _create_structure(id: int, land: bool, p: Vector2, y: float, yw: float) -> Structure:
	var s := Structure.new()
	s.sid = id; s.is_land = land
	s.name = "S%d" % id
	# --- M17 net: placed before it enters the tree. A structure is an AnimatableBody3D with sync_to_physics: a
	# transform set from code once it is in the tree only shows after the next physics step (until then it still
	# reports the origin), so a client spawning on a raft just loaded from a join snapshot, a sound or a player
	# placed at a fresh piece the same frame, all landed at the world origin.
	s.setup_motion(p, y, yw)
	structures_node.add_child(s)
	structures[id] = s
	return s

func _load_structure(sd: Dictionary) -> Structure:
	var s := _create_structure(int(sd["id"]), bool(sd["land"]), Vector2(sd["p"][0], sd["p"][1]), float(sd["y"]), float(sd["yaw"]))
	for k in sd["pieces"]:
		var pc: Dictionary = sd["pieces"][k]
		s.set_piece(k, pc["kind"], int(pc["rot"]), float(pc["hp"]), pc.get("data", {}))
	if sd.has("v"): s.vel = Vector2(sd["v"][0], sd["v"][1])
	return s

func _snapshot() -> Dictionary:
	var ss := []
	for s in structures.values(): ss.append(s.to_dict())
	var dd := []
	for id in debris:
		var d: Dictionary = debris[id]
		dd.append([id, d["kind"], d["p"], d["t"], d["v"]])
	var cc := []
	for c in creatures.values():
		cc.append([c.cid, c.kind, c.position, c.island_idx, c.mode, c.rotation.y])   # --- M17 net: + yaw
	var dead_res := res_regrow.keys()
	var snap := {"seed": Game.world_seed, "time": Game.now(), "structures": ss, "debris": dd, "creatures": cc, "res": dead_res, "studied": studied.keys(), "rescued": rescued}
	_net_snapshot_extra(snap)   # --- M17 net: helm holders, the modes the stream continues from
	_m18_snapshot_extra(snap)   # --- M18 boats: who sits in which canoe
	_m19_snapshot_extra(snap)   # --- M19 hazards: jellyfish release data, clams kept shut
	_m22_snapshot_extra(snap)   # --- M22 fauna: tamed goats & milk cooldowns
	_m23_snapshot_extra(snap)   # --- M23 biomes & weather: harvested kelp/ore & waterspout
	return snap

@rpc("authority", "reliable")
func load_snapshot(data: Dictionary) -> void:
	Game.set_server_time(float(data["time"]))   # --- M17 net: latency-compensated clock (no second, raw reset)
	generate(int(data["seed"]))
	for sd in data["structures"]:
		_load_structure(sd)
	for d in data["debris"]:
		_add_debris(int(d[0]), d[1], d[2], float(d[3]), d[4])
	for c in data["creatures"]:
		_add_creature(int(c[0]), c[1], c[2], int(c[3]))
		_net_snapshot_creature(c)   # --- M17 net: mode and heading at join (hunting, grabbing, dead...)
	for rid in data["res"]:
		_set_res(rid, false)
	for it in data.get("studied", []): studied[it] = true
	if data.get("rescued", false):
		rescued = true; _light_beacon()
	_recheck_research()
	_m18_snapshot_loaded(data)   # --- M18 boats: canoe seats
	_m19_snapshot_loaded(data)   # --- M19 hazards: jellyfish drift from their release data, clams kept shut
	_m22_snapshot_loaded(data)   # --- M22 fauna: tamed goats
	_m23_snapshot_loaded(data)   # --- M23 biomes & weather: kelp/ore & waterspout
	_net_snapshot_loaded(data)   # --- M17 net: helm holders; tell the server the world is here (motion may start)
	ready_for_play = true
	for id in Game.players:
		_spawn_player_node(int(id))
	world_ready.emit()

func _on_players_changed() -> void:
	if not ready_for_play: return
	for id in Game.players:
		if not players_node.has_node(str(id)):
			_spawn_player_node(int(id))
			if Game.is_server() and id != 1:
				load_snapshot.rpc_id(id, _snapshot())
				var nm: String = Game.players[id]["name"]
				char_data.rpc_id(id, chars.get(nm, {}))
				_net_gift_resend(int(id), nm)   # --- M17 net: items given while it was away / in flight when it left
	# drop nodes of players that are gone (e.g. client side after a peer left)
	for n in players_node.get_children():
		if not Game.players.has(int(str(n.name))) and not n.is_queued_for_deletion():
			n.queue_free()

## client -> server: store my character on the server (inventory, stats, journal)
@rpc("any_peer", "reliable")
func rq_store_char(data: Dictionary) -> void:
	if not Game.is_server(): return
	var id := multiplayer.get_remote_sender_id()
	if not Game.players.has(id): return
	if not data.has("inv") or (data["inv"] as Array).size() > 64: return
	chars[Game.players[id]["name"]] = data
	_net_gift_ack(Game.players[id]["name"], int(data.get("gift_ack", 0)))   # --- M17 net

## server -> client: character stored on this server ({} = none)
@rpc("authority", "reliable")
func char_data(data: Dictionary) -> void:
	if data.is_empty(): return
	if local_player: local_player.apply_char_data(data)
	else: pending_char = data

func _on_peer_left(id: int) -> void:
	var n := players_node.get_node_or_null(str(id))
	if n:
		players_node.remove_child(n)   # --- M17 net: out of the tree now, so no AI picks it as prey this frame
		n.queue_free()
	for s in structures.values():
		if s.controller == id: s.controller = 0
	_m18_peer_left(id)   # --- M18 boats: its canoe seat is free again
	_net_peer_left(id)   # --- M17 net: sleep vote, octopus hold, hunters, motion stream

func _spawn_player_node(id: int) -> void:
	if players_node.has_node(str(id)): return
	var p := CharacterBody3D.new()
	p.set_script(PlayerScript)
	p.name = str(id)
	p.peer_id = id
	p.set_multiplayer_authority(id)
	players_node.add_child(p)
	if id == Game.my_id():
		local_player = p
		apply_graphics.call_deferred()
		p.global_position = _net_spawn_point()   # --- M17 net: on the raft where it is now (joining a running world)
		p.spawn_init()
		if not pending_char.is_empty():
			p.apply_char_data(pending_char); pending_char = {}

# ================================================================== server loop
func _server_tick(dt: float) -> void:
	var t := Game.now()
	_debris_acc += dt
	if _debris_acc > 1.2:
		_debris_acc = 0.0
		_server_debris()
	_creature_acc += dt
	for c in creatures.values():
		c.server_tick(dt, self)
	_creature_send += dt
	if _creature_send >= NET_SEND_DT and Game.mode == "host":
		_creature_send = 0.0 if _creature_send >= NET_SEND_DT * 2.0 else _creature_send - NET_SEND_DT
		_net_send_creatures()   # --- M17 net: packed per-client motion under the MTU + reliable mode changes
	# regrowth
	for rid in res_regrow.keys():
		if t >= res_regrow[rid]:
			res_regrow.erase(rid)
			res_set.rpc(rid, true)
	for i in range(_respawn_queue.size() - 1, -1, -1):
		var q: Array = _respawn_queue[i]
		if t >= q[0]:
			_respawn_queue.remove_at(i)
			_server_spawn_creature(q[1], q[2])
	if int(t) % 5 == 0 and fmod(t, 5.0) < dt and Game.mode == "host":
		time_sync.rpc(t)
	_autosave_acc += dt
	if _autosave_acc > AUTOSAVE_SECS and Game.mode == "host":
		_autosave_acc = 0.0
		save_world()
		Game.log_line("autosave (%d players online)" % Game.players.size())
	_rain_acc += dt
	if _rain_acc > 10.0:
		_server_rain(_rain_acc)
		_rain_acc = 0.0
	_save_acc += dt
	if _save_acc > 60.0:
		_save_acc = 0.0
		save_world()
	_m17_cook_tick(dt)   # --- M17 cooking: fish / crab traps fill up
	_m19_hazards_server(dt)   # --- M19 hazards: jellyfish blooms
	_m23_server_tick(dt)      # --- M23 biomes & weather: kelp regrow, waterspout, storm wear

@rpc("authority", "unreliable")
func time_sync(t: float) -> void:
	Game.set_server_time(t)

func _server_debris() -> void:
	var t := Game.now()
	var anchors := []
	for pl in players_node.get_children(): anchors.append(pl.global_position)
	# despawn far debris
	for id in debris.keys():
		var p := debris_pos(debris[id], t)
		var near := false
		for a in anchors:
			if Vector2(a.x - p.x, a.z - p.z).length() < 130.0: near = true; break
		if not near or terrain_height(p.x, p.z) > -0.5:
			debris_remove.rpc(id, 0)
	_server_nets(t)
	if debris.size() >= DEBRIS_MAX or anchors.is_empty(): return
	var a: Vector3 = anchors[_rng.randi() % anchors.size()]
	var cur := Structure.CURRENT.normalized()
	var side := Vector2(-cur.y, cur.x)
	var p2 := Vector2(a.x, a.z) - cur * _rng.randf_range(45.0, 75.0) + side * _rng.randf_range(-25.0, 25.0)
	if terrain_height(p2.x, p2.y) > -2.0: return
	var kind := Items.pick_debris_kind(_rng)
	var v := cur * _rng.randf_range(1.1, 1.5)
	debris_spawn.rpc(_alloc_id(), kind, Vector3(p2.x, 0, p2.y), t, v)

func _server_nets(t: float) -> void:
	for s in structures.values():
		if s.is_land: continue
		for k in s.pieces.keys():
			if s.pieces[k]["kind"] != "net": continue
			var np: Vector3 = s.nearest_cell_world(k)
			var data: Dictionary = s.pieces[k]["data"].duplicate(true)
			var items: Dictionary = data.get("items", {})
			var total := 0
			for x in items.values(): total += int(x)
			var changed := false
			for id in debris.keys():
				if total >= 30: break
				var dp := debris_pos(debris[id], t)
				if Vector2(dp.x - np.x, dp.z - np.z).length() < 2.6:
					var loot := Items.roll_loot(debris[id]["kind"], _rng)
					for li in loot:
						items[li] = int(items.get(li, 0)) + loot[li]; total += loot[li]
					debris_remove.rpc(id, 0)
					changed = true
			if changed:
				data["items"] = items
				piece_set.rpc(s.sid, k, "net", s.pieces[k]["rot"], s.pieces[k]["hp"], data)

func debris_pos(d: Dictionary, t: float) -> Vector3:
	var dt: float = t - d["t"]
	var p: Vector3 = d["p"]
	var v: Vector2 = d["v"]
	var x := p.x + v.x * dt
	var z := p.z + v.y * dt
	return Vector3(x, Waves.height(x, z, t) - 0.05, z)

@rpc("authority", "reliable", "call_local")
func debris_spawn(id: int, kind: String, p: Vector3, t: float, v: Vector2) -> void:
	_add_debris(id, kind, p, t, v)

func _add_debris(id: int, kind: String, p: Vector3, t: float, v: Vector2) -> void:
	if debris.has(id): return
	var n := MeshInstance3D.new()
	n.mesh = Game.model_mesh(Items.DEBRIS[kind]["model"])
	n.rotation.y = randf() * TAU
	n.visibility_range_end = 160.0
	n.set_meta("debris_id", id)
	debris_node.add_child(n)
	debris[id] = {"kind": kind, "p": p, "t": t, "v": v, "node": n}
	n.global_position = debris_pos(debris[id], Game.now())

@rpc("authority", "reliable", "call_local")
func debris_remove(id: int, by_peer: int) -> void:
	if not debris.has(id): return
	var n = debris[id]["node"]
	if n and by_peer != 0: Game.sfx("pickup", n.global_position, -4.0)
	if n: n.queue_free()
	debris.erase(id)
	if by_peer == Game.my_id() and local_player:
		local_player.on_debris_collected(id)

@rpc("any_peer", "reliable", "call_local")
func rq_pickup(id: int) -> void:
	if not Game.is_server(): return
	var sender := multiplayer.get_remote_sender_id()
	if sender == 0: sender = 1
	if not debris.has(id): return
	var kind: String = debris[id]["kind"]
	debris_remove.rpc(id, sender)
	give(sender, Items.roll_loot(kind, _rng))

func give(peer: int, items: Dictionary) -> void:
	if peer == Game.my_id(): give_items(items)
	else: _net_give(peer, items)   # --- M17 net: kept until the client confirms it (or sent on its next join)

@rpc("authority", "reliable")
func give_items(items: Dictionary, seq: int = 0) -> void:
	if local_player:
		local_player.receive_items(items)
		if seq > 0: local_player.gift_ack = maxi(int(local_player.gift_ack), seq)   # --- M17 net

# ================================================================== resources
func _set_res(rid: String, alive: bool) -> void:
	if rid.begins_with("c"):
		var ci := int(rid.substr(1))
		if ci < caves.size():
			var c: StaticBody3D = caves[ci]["crate"]
			c.visible = alive
			c.collision_layer = 1 if alive else 0
		return
	if rid.begins_with("w"):
		var wi := int(rid.substr(1).split("_")[0])
		if wi < wrecks.size() and wrecks[wi]["crates"].has(rid):
			var c: StaticBody3D = wrecks[wi]["crates"][rid]
			c.visible = alive
			c.process_mode = Node.PROCESS_MODE_INHERIT if alive else Node.PROCESS_MODE_DISABLED
			c.collision_layer = 1 if alive else 0
		return
	var parts := rid.split("_")
	var i := int(parts[0])
	if i >= 0 and i < islands.size():
		islands[i].set_res_alive(rid, alive)

@rpc("authority", "reliable", "call_local")
func res_set(rid: String, alive: bool) -> void:
	_set_res(rid, alive)

var _res_hits := {}
@rpc("any_peer", "reliable", "call_local")
func rq_harvest(rid: String, tool: String) -> void:
	if not Game.is_server(): return
	var sender := multiplayer.get_remote_sender_id()
	if sender == 0: sender = 1
	if sender != 1 and not m19_harvest_reach_ok(sender, rid): return   # --- M19 review: a remote player harvests only within reach
	if rid.begins_with("c"):
		if res_regrow.has(rid) or int(rid.substr(1)) >= caves.size(): return
		var cloot := {"pearl": _rng.randi_range(1, 3), "ingot": _rng.randi_range(1, 3), "nails": _rng.randi_range(2, 6),
			"cloth": _rng.randi_range(0, 2), "rope": _rng.randi_range(0, 2)}
		var r := _rng.randf()
		if r < 0.12: cloot["flippers"] = 1
		elif r < 0.22: cloot["air_tank"] = 1
		elif r < 0.3: cloot["spear_metal"] = 1
		for k in cloot.keys():
			if cloot[k] <= 0: cloot.erase(k)
		res_regrow[rid] = Game.now() + 1500.0
		res_set.rpc(rid, false)
		m18_award_xp(sender, "foraging", float(Skills.FORAGE_XP["crate"]))   # --- M18 skills
		give(sender, cloot)
		return
	if rid.begins_with("w"):
		if res_regrow.has(rid): return
		var wloot := {"scrap": _rng.randi_range(2, 4), "nails": _rng.randi_range(0, 6), "ingot": _rng.randi_range(0, 2),
			"cloth": _rng.randi_range(0, 2), "rope": _rng.randi_range(0, 2)}
		if _rng.randf() < 0.08: wloot["axe_metal" if _rng.randf() < 0.5 else "spear_metal"] = 1
		for k in wloot.keys():
			if wloot[k] <= 0: wloot.erase(k)
		res_regrow[rid] = Game.now() + 900.0
		res_set.rpc(rid, false)
		m18_award_xp(sender, "foraging", float(Skills.FORAGE_XP["crate"]))   # --- M18 skills
		give(sender, wloot)
		return
	var i := int(rid.split("_")[0])
	if i < 0 or i >= islands.size(): return
	var isl: Island = islands[i]
	if not isl.resources.has(rid) or not isl.resources[rid]["alive"]: return
	var kind: String = isl.resources[rid]["kind"]
	var need: int = Island.RES_KINDS[kind]["hits"]
	if kind == "palm" and not tool.begins_with("axe"):
		return
	if kind in ["rock", "ore", "obsidian"] and tool != "pickaxe":
		return
	if kind == "mangrove" and not tool.begins_with("axe"):
		return
	if kind == "urchin" and not (tool == "knife" or tool.begins_with("spear")):   # --- M19 hazards: never with bare hands
		return
	_res_hits[rid] = _res_hits.get(rid, 0) + (2 if tool in ["axe_metal", "axe_obsidian"] else 1)
	var snd := "chop_wood"
	match kind:
		"rock", "ore", "obsidian": snd = "hit_stone"
		"bush", "berry", "sapling": snd = "harvest_leaves"
		"clay": snd = "dig"
		"oyster", "seacuke": snd = "pickup"
		"urchin": snd = "pickup"   # --- M19 hazards
	if _res_hits[rid] < need:
		hit_fx.rpc(isl.resources[rid]["pos"] + isl.position + Vector3(0, 1, 0), snd)
		return
	hit_fx.rpc(isl.resources[rid]["pos"] + isl.position + Vector3(0, 1, 0), snd)
	_res_hits.erase(rid)
	var loot := {}
	match kind:
		"palm": loot = {"wood": _rng.randi_range(3, 5), "leaves": _rng.randi_range(2, 4), "coconut": _rng.randi_range(0, 2), "stick": _rng.randi_range(1, 2)}
		"rock": loot = {"stone": _rng.randi_range(2, 4), "scrap": 1 if _rng.randf() < 0.3 else 0}
		"ore": loot = {"iron_ore": _rng.randi_range(2, 3), "stone": 1}
		"bush": loot = {"leaves": _rng.randi_range(2, 3), "vine": _rng.randi_range(0, 2) + (1 if isl.biome == "jungle" else 0)}
		"sapling": loot = {"stick": _rng.randi_range(2, 3), "leaves": 1}
		"berry": loot = {"berries": _rng.randi_range(2, 4), "seeds": _rng.randi_range(0, 2), "leaves": 1}
		"oyster": loot = {"oyster": _rng.randi_range(1, 2), "pearl": 1 if _rng.randf() < 0.3 else 0}
		"seacuke": loot = {"sea_cucumber": 1}
		"obsidian": loot = {"obsidian": _rng.randi_range(2, 3), "stone": 1}
		"clay": loot = {"clay": _rng.randi_range(2, 4)}
		"mangrove": loot = {"wood": _rng.randi_range(2, 4), "stick": _rng.randi_range(1, 3), "vine": _rng.randi_range(1, 2)}
		"urchin": loot = {"urchin_roe": _rng.randi_range(1, 2)}   # --- M19 hazards
	for k in loot.keys():
		if loot[k] <= 0: loot.erase(k)
	res_regrow[rid] = Game.now() + (600.0 if kind in ["palm", "rock", "ore", "obsidian", "mangrove"] else 240.0)
	if kind == "urchin": res_regrow[rid] = Game.now() + M19_URCHIN_REGROW   # --- M19 hazards: urchins grow back slowly
	res_set.rpc(rid, false)
	m18_forage(sender, kind, loot)   # --- M18 skills: foraging experience, a chance of one more item
	give(sender, loot)

## Playback volume (dB) of the impact sounds hit_fx can play; anything else plays at 0 dB.
const HIT_DB := {"chop_wood": -3.0, "hit_stone": -1.0, "harvest_leaves": -2.0, "dig": -4.0, "shark_bite": -4.0,
	"hammer_build": -3.0, "pickup": -6.0}

@rpc("authority", "unreliable", "call_local")
func hit_fx(p: Vector3, snd := "hit") -> void:
	if snd != "":
		var vdb: float = HIT_DB.get(snd, 0.0)
		Game.sfx(snd, p, vdb, 0.06 if snd != "hit" else 0.1)
	var fx := CPUParticles3D.new()
	fx.one_shot = true; fx.emitting = true; fx.amount = 12; fx.lifetime = 0.6
	fx.explosiveness = 1.0; fx.initial_velocity_min = 2; fx.initial_velocity_max = 4
	fx.direction = Vector3.UP; fx.spread = 60
	var b := BoxMesh.new(); b.size = Vector3(0.06, 0.06, 0.06)
	var m := StandardMaterial3D.new(); m.albedo_color = Color(0.6, 0.45, 0.3); b.material = m
	fx.mesh = b
	add_child(fx)
	fx.global_position = p
	get_tree().create_timer(1.0).timeout.connect(fx.queue_free)

# ================================================================== building
@rpc("any_peer", "reliable", "call_local")
func rq_place(sid: int, k: String, kind: String, rot: int, new_info: Dictionary) -> void:
	if not Game.is_server(): return
	var sender := multiplayer.get_remote_sender_id()
	if sender == 0: sender = 1
	var s: Structure = structures.get(sid)
	# --- M17 cooking: a free-standing station / trap starts its own little land base, if the spot suits it
	if s == null and Items.PIECES.get(kind, {}).get("free", false):
		var fp: Vector2 = new_info.get("p", Vector2.ZERO)
		if not bool(new_info.get("land", false)) or not Structure.m17_spot_ok(self, kind, Vector3(fp.x, float(new_info.get("y", 0.0)), fp.y)):
			refund(sender, kind)
			return
	# --- end M17 cooking
	if s == null:
		if new_info.is_empty(): return
		# new raft or land base
		var land: bool = new_info["land"]
		if not land and not Items.is_hull(kind): return
		var nid := _alloc_id()
		new_structure.rpc(nid, land, new_info["p"], new_info["y"], new_info["yaw"])
		s = structures[nid]
	if not s.can_place(k, kind):
		refund(sender, kind)
		return
	piece_set.rpc(s.sid, k, kind, rot, float(Items.PIECES[kind]["hp"]), {})
	m18_award_xp(sender, "crafting", Skills.craft_xp(Items.PIECES[kind]["cost"]))   # --- M18 skills: building counts for crafting

func refund(peer: int, kind: String, frac := 1.0) -> void:
	var c: Dictionary = Items.PIECES[kind]["cost"]
	var out := {}
	for k in c:
		var n := int(ceil(c[k] * frac))
		if n > 0: out[k] = n
	give(peer, out)

@rpc("authority", "reliable", "call_local")
func new_structure(id: int, land: bool, p: Vector2, y: float, yw: float) -> void:
	if not structures.has(id):
		_create_structure(id, land, p, y, yw)

@rpc("authority", "reliable", "call_local")
func piece_set(sid: int, k: String, kind: String, rot: int, hp: float, data: Dictionary) -> void:
	var s: Structure = structures.get(sid)
	if s:
		var fresh := not s.pieces.has(k)
		s.set_piece(k, kind, rot, hp, data)
		if fresh and ready_for_play: Game.sfx("splash" if kind == "canoe" else "hammer_build", s.nearest_cell_world(k), -3.0, 0.06)   # --- M18 boats: a canoe is put in the water
	_m17_touch_piece(sid, k)   # --- M17 review
	if hud and hud.has_method("m20_on_piece_updated"): hud.m20_on_piece_updated(sid, k)   # --- M20 UI

@rpc("authority", "reliable", "call_local")
func piece_remove(sid: int, k: String) -> void:
	_m17_touch_piece(sid, k)   # --- M17 review
	var s: Structure = structures.get(sid)
	if s == null: return
	s.remove_piece(k)
	if s.pieces.is_empty():
		structures.erase(sid)
		s.queue_free()
	if hud and hud.has_method("m20_on_piece_updated"): hud.m20_on_piece_updated(sid, k)   # --- M20 UI

@rpc("any_peer", "reliable", "call_local")
func rq_remove(sid: int, k: String) -> void:
	if not Game.is_server(): return
	var sender := multiplayer.get_remote_sender_id()
	if sender == 0: sender = 1
	var s: Structure = structures.get(sid)
	if s == null or not s.pieces.has(k): return
	if s.m18_is_canoe() and not s.m18_empty(): return   # --- M18 boats: not while someone sits in it
	if s.m18_is_canoe() and not _m18_near(sender, s.global_position, M18_HAMMER_REACH): return   # --- M18 review: only within hammer reach
	var kind: String = s.pieces[k]["kind"]
	# --- M17 review: what the piece holds goes back to the player. Read before _remove_cascade erases it (the old
	# read of data.items after it was always empty, so a chest's items were lost too).
	var back := _m17_piece_contents(s, k)
	# don't strand the last foundation under a player
	_remove_cascade(s, k)
	refund(sender, kind, 0.5)
	if not back.is_empty(): give(sender, back)

## --- M17 review: the items a demolished piece holds (and the object on a foundation the cascade takes with it):
## a chest's items, a mounted trophy, food on a spit roast / in a smoker, the catch waiting in a trap.
func _m17_piece_contents(s: Structure, k: String) -> Dictionary:
	var out := {}
	var keys := [k]
	var pk := Structure.parse_key(k)
	if pk[3] == "f": keys.append(Structure.key_of(pk[0], pk[1], pk[2], "o"))
	for kk in keys:
		if not s.pieces.has(kk): continue
		var pc: Dictionary = s.pieces[kk]
		var data: Dictionary = pc.get("data", {})
		var got := Structure.m17_contents(str(pc["kind"]), data, Game.now())
		var items: Variant = data.get("items", {})
		if items is Dictionary:
			for id in items: got[id] = int(got.get(id, 0)) + int(items[id])
		var tr := str(data.get("trophy", ""))
		if tr in TROPHIES: got[tr] = int(got.get(tr, 0)) + 1
		for id in got:
			if Items.ITEMS.has(id) and int(got[id]) > 0: out[id] = int(out.get(id, 0)) + int(got[id])
	return out

func _remove_cascade(s: Structure, k: String) -> void:
	var p := Structure.parse_key(k)
	var kind: String = s.pieces[k]["kind"]
	if kind in ["chest", "storage_shelf"]:   # --- M24 base comfort: return shelf contents on deconstruct
		var items: Dictionary = s.pieces[k]["data"].get("items", {})
		if not items.is_empty():
			for pl in players_node.get_children():
				pass
	piece_remove.rpc(s.sid, k)
	if p[3] == "f":
		var ok := Structure.key_of(p[0], p[1], p[2], "o")
		if s.pieces.has(ok): piece_remove.rpc(s.sid, ok)

func damage_piece(sid: int, k: String, dmg: float) -> void:
	var s: Structure = structures.get(sid)
	if s == null or not s.pieces.has(k): return
	s.pieces[k]["hp"] -= dmg
	piece_hurt.rpc(sid, k, s.pieces[k]["hp"])
	if s.pieces[k]["hp"] <= 0:
		_remove_cascade(s, k)
		notify_all.rpc("Акула разрушила часть плота!")

@rpc("authority", "reliable", "call_local")
func piece_hurt(sid: int, k: String, hp: float) -> void:
	var s: Structure = structures.get(sid)
	if s and s.pieces.has(k):
		var full: float = Items.PIECES[s.pieces[k]["kind"]]["hp"]
		var repaired: bool = hp >= full
		s.pieces[k]["hp"] = hp
		hit_fx(s.nearest_cell_world(k) + Vector3(0, 0.2, 0), "hammer_build" if repaired else "shark_bite")

@rpc("any_peer", "reliable", "call_local")
func rq_repair(sid: int, k: String) -> void:
	if not Game.is_server(): return
	var s: Structure = structures.get(sid)
	if s == null or not s.pieces.has(k): return
	var kind: String = s.pieces[k]["kind"]
	piece_hurt.rpc(sid, k, float(Items.PIECES[kind]["hp"]))

@rpc("authority", "reliable", "call_local")
func notify_all(text: String) -> void:
	if hud: hud.notify(text)

# ================================================================== interactions with pieces
@rpc("any_peer", "reliable", "call_local")
func rq_interact(sid: int, k: String, action: String, arg: Variant) -> void:
	if not Game.is_server(): return
	var sender := multiplayer.get_remote_sender_id()
	if sender == 0: sender = 1
	var s: Structure = structures.get(sid)
	if s == null or not s.pieces.has(k): return
	var pc: Dictionary = s.pieces[k]
	var data: Dictionary = pc["data"].duplicate(true)
	match action:
		"helm_take":
			if s.controller == 0 or s.controller == sender:
				s.controller = sender
				helm_granted.rpc(sid, sender)
		"helm_release":
			if s.controller == sender:
				s.controller = 0
				helm_granted.rpc(sid, 0)
		"helm_input":
			if s.controller == sender:
				s.throttle = clampi(int(arg[0]), -1, 3)
				s.steer = clampf(float(arg[1]), -1.0, 1.0)
		"anchor":
			data["down"] = not data.get("down", false)
			piece_set.rpc(sid, k, pc["kind"], pc["rot"], pc["hp"], data)
			if data["down"]:
				s.throttle = 0
		"plant":
			if data.get("planted", -1.0) < 0.0:
				data["planted"] = Game.now()
				data["boost"] = 0.0   # --- M22 farm: reset watering boost on new planting
				piece_set.rpc(sid, k, pc["kind"], pc["rot"], pc["hp"], data)
			else:
				give(sender, {"seeds": 1})
		"water_crop":   # --- M22 farm: water crop_plot for 2x growth speed
			if pc["kind"] == "crop_plot" and float(data.get("planted", -1.0)) >= 0.0:
				data["water"] = minf(float(data.get("water", 0.0)) + 120.0, 240.0)
				piece_set.rpc(sid, k, pc["kind"], pc["rot"], pc["hp"], data)
		"harvest":
			if data.get("planted", -1.0) >= 0.0 and Structure.crop_progress(data) >= 1.0:
				data["planted"] = -1.0
				data["boost"] = 0.0
				data["water"] = 0.0
				piece_set.rpc(sid, k, pc["kind"], pc["rot"], pc["hp"], data)
				var crop18 := {"berries": _rng.randi_range(3, 6), "seeds": _rng.randi_range(1, 2)}
				m18_forage(sender, "crop", crop18)   # --- M18 skills: foraging experience, a chance of one more item
				give(sender, crop18)
		"net_take", "desal_take":
			if action == "desal_take":
				if data.get("t0", -1.0) < 0.0 or Game.now() - float(data["t0"]) < 25.0: return
				data["t0"] = -1.0
				piece_set.rpc(sid, k, pc["kind"], pc["rot"], pc["hp"], data)
				give(sender, {"cup_fresh": 1, "salt": 1})   # --- M22 farm: sea salt byproduct from desalination
				return
			var items: Dictionary = data.get("items", {})
			if items.is_empty(): return
			data["items"] = {}
			piece_set.rpc(sid, k, pc["kind"], pc["rot"], pc["hp"], data)
			give(sender, items)
		"fuel":
			data["fuel"] = minf(float(data.get("fuel", 0.0)) + 45.0, 900.0)
			piece_set.rpc(sid, k, pc["kind"], pc["rot"], pc["hp"], data)
		"door":
			data["open"] = not data.get("open", false)
			piece_set.rpc(sid, k, pc["kind"], pc["rot"], pc["hp"], data)
		"lamp":   # --- M24 base comfort: toggle warm oil lamp
			data["lit"] = not bool(data.get("lit", true))
			piece_set.rpc(sid, k, pc["kind"], pc["rot"], pc["hp"], data)
		"dock_moor":   # --- M24 base comfort: moor nearest canoe or raft within 14 m to the dock
			var dock_p := s.nearest_cell_world(k)
			var best_b: Structure = null
			var bd := 14.0
			for other in structures.values():
				if other == s or not is_instance_valid(other) or other.is_land: continue
				var d: float = other.global_position.distance_to(dock_p)
				if d < bd: bd = d; best_b = other
			if best_b != null:
				best_b.m24_moored = true
				best_b.vel = Vector2.ZERO
				best_b.throttle = 0
				var dir := Vector2(best_b.global_position.x - dock_p.x, best_b.global_position.z - dock_p.z)
				if dir.length() < 0.1: dir = Vector2(1.0, 0.0)
				var spot := Vector2(dock_p.x, dock_p.z) + dir.normalized() * (3.2 if best_b.m18_is_canoe() else 5.0)
				best_b.pos2 = spot
				best_b.global_position = Vector3(spot.x, best_b.global_position.y, spot.y)
				notify_all.rpc("Лодка пришвартована у причала")
			else:
				notify_all.rpc("Поблизости нет плота или каноэ для швартовки (радиус 14 м)")
		"dry_put":
			if data.get("item", "") != "":
				give(sender, {str(arg): 1}); return
			data["item"] = str(arg); data["t0"] = Game.now()
			piece_set.rpc(sid, k, pc["kind"], pc["rot"], pc["hp"], data)
		"dry_take":
			var it: String = data.get("item", "")
			if it == "" or Game.now() - float(data.get("t0", 0.0)) < 90.0: return
			data["item"] = ""
			piece_set.rpc(sid, k, pc["kind"], pc["rot"], pc["hp"], data)
			give(sender, {"dried_fish" if it == "raw_fish" else "dried_meat": 2 if it == "raw_shark" else 1})
			m18_award_xp(sender, "cooking", Skills.XP_SMOKE)   # --- M18 skills
		"rain_take":
			if float(data.get("water", 0.0)) < 1.0:
				give(sender, {"cup": 1}); return
			data["water"] = float(data["water"]) - 1.0
			piece_set.rpc(sid, k, pc["kind"], pc["rot"], pc["hp"], data)
			give(sender, {"cup_fresh": 1})
		"desal_put":
			if data.get("t0", -1.0) >= 0.0:
				give(sender, {"cup_salt": 1}); return
			data["t0"] = Game.now()
			piece_set.rpc(sid, k, pc["kind"], pc["rot"], pc["hp"], data)
		"chest_put":
			var items: Dictionary = data.get("items", {})
			items[arg[0]] = int(items.get(arg[0], 0)) + int(arg[1])
			data["items"] = items
			piece_set.rpc(sid, k, pc["kind"], pc["rot"], pc["hp"], data)
		"chest_take":
			var items: Dictionary = data.get("items", {})
			var have := int(items.get(arg[0], 0))
			var n := mini(have, int(arg[1]))
			if n <= 0: return
			if have - n <= 0: items.erase(arg[0])
			else: items[arg[0]] = have - n
			data["items"] = items
			piece_set.rpc(sid, k, pc["kind"], pc["rot"], pc["hp"], data)
			give(sender, {arg[0]: n})

@rpc("authority", "reliable", "call_local")
func helm_granted(sid: int, peer: int) -> void:
	var s: Structure = structures.get(sid)
	if s: s.controller = peer
	if local_player:
		local_player.on_helm(sid, peer == Game.my_id())

@rpc("authority", "unreliable_ordered")
func raft_state(sid: int, p: Vector2, yw: float, v: Vector2, r: float, t: float, thr: int = 0, mot: bool = false) -> void:
	var s: Structure = structures.get(sid)
	if s:
		s.apply_snapshot(p, yw, v, r, t)
		s.throttle = thr
		s.motor_running = mot

# ================================================================== creatures
func _spawn_initial_creatures() -> void:
	_server_spawn_creature("shark", -1)
	for w in wrecks.size():
		_server_spawn_creature("eel", w)
	for i in islands.size():
		for j in 3:
			_server_spawn_creature("crab", i)
	for i in islands.size():
		_server_spawn_creature("ray", i)
		if i % 2 == 0: _server_spawn_creature("turtle", i)
	for ci in caves.size():
		for j in 2: _server_spawn_creature("barracuda", ci)
	for i in islands.size():
		if islands[i].biome in ["rocky", "volcanic"]:
			for j in 3: _server_spawn_creature("goat", i)
		elif islands[i].biome in ["jungle", "mangrove"]:
			for j in 3: _server_spawn_creature("snake", i)
	for j in 3: _server_spawn_creature("hammerhead", -1)
	for i in islands.size():
		if islands[i].radius > 30.0:
			for j in 2:
				_server_spawn_creature("boar", i)
	_m17_spawn_apex()   # --- M17 apex
	_m19_spawn_lionfish()   # --- M19 hazards: a lionfish at each of its reef patches
	_m22_spawn_fauna()   # --- M22 fauna: dolphins, whales, coconut crabs, tropical birds (own RNG)

func _server_spawn_creature(kind: String, isl: int) -> void:
	if kind == "lionfish":   # --- M19 hazards: at its reef patch (isl = site index)
		if isl >= 0 and isl < m19_lion_sites.size():
			creature_spawn.rpc(_alloc_id(), kind, m19_lion_sites[isl]["pos"], isl)
		return
	if kind in APEX_KINDS:   # --- M17 apex: at its lair (isl = lair index)
		if isl >= 0 and isl < apex_lairs.size():
			creature_spawn.rpc(_alloc_id(), kind, apex_lairs[isl]["pos"], isl)
		return
	var p := Vector3.ZERO
	if kind == "shark":
		var raft := nearest_raft(Vector3.ZERO)
		var c := raft.global_position if raft else Vector3.ZERO
		p = c + Vector3(30, -2, 20)
	elif kind == "eel":
		p = wrecks[isl]["node"].global_position + Vector3(0, -1.0, 0)
	elif kind == "crab":
		var island: Island = islands[isl]
		if island.beach_points.is_empty(): return
		p = island.position + island.beach_points[_rng.randi() % island.beach_points.size()]
	elif kind == "ray" or kind == "turtle":
		var island: Island = islands[isl]
		var okp := false
		for k in 60:
			var a := _rng.randf() * TAU
			p = island.position + Vector3(cos(a), 0, sin(a)) * island.radius * _rng.randf_range(1.1, 2.2)
			p.y = terrain_height(p.x, p.z) + 0.6
			if p.y < -1.5 and p.y > -10.0: okp = true; break
		if not okp: return
	elif kind == "barracuda":
		p = caves[isl]["node"].global_position + Vector3(_rng.randf_range(-4, 4), 7.8, _rng.randf_range(-4, 4))
	elif kind == "hammerhead":
		for k in 40:
			p = Vector3(_rng.randf_range(-500, 500), -8.0, _rng.randf_range(-500, 500))
			if terrain_height(p.x, p.z) < -20.0: break
	elif kind == "dolphin":   # --- M22 fauna
		var ang := _rng.randf() * TAU
		var r := _rng.randf_range(55.0, 140.0)
		p = Vector3(cos(ang) * r, -1.0, sin(ang) * r)
	elif kind == "whale":
		var ang := _rng.randf() * TAU
		var r := _rng.randf_range(160.0, 260.0)
		p = Vector3(cos(ang) * r, -2.5, sin(ang) * r)
	else:
		var island: Island = islands[isl]
		if island.spawn_points.is_empty(): return
		p = island.position + island.spawn_points[_rng.randi() % island.spawn_points.size()]
	creature_spawn.rpc(_alloc_id(), kind, p, isl)

@rpc("authority", "reliable", "call_local")
func creature_spawn(id: int, kind: String, p: Vector3, isl: int) -> void:
	_add_creature(id, kind, p, isl)

func _add_creature(id: int, kind: String, p: Vector3, isl: int) -> void:
	if creatures.has(id): return
	var c := Creature.new()
	c.setup(id, kind, p)
	c.island_idx = isl
	creatures_node.add_child(c)
	creatures[id] = c
	if Game.is_server(): _net_modes[id] = c.mode   # --- M17 net: clients start a new creature in the same mode

@rpc("authority", "reliable", "call_local")
func creature_remove(id: int) -> void:
	if creatures.has(id):
		creatures[id].queue_free()
		creatures.erase(id)
	_net_modes.erase(id)   # --- M17 net
	for st in _net_peers.values(): (st["sent"] as Dictionary).erase(id)
	_m19_far.erase(id)   # --- M19 review: a jellyfish that stranded or was killed while far from everyone

@rpc("any_peer", "reliable", "call_local")
func rq_hit(cid: int, dmg: float) -> void:
	if not Game.is_server(): return
	var sender := multiplayer.get_remote_sender_id()
	if sender == 0: sender = 1
	var c: Creature = creatures.get(cid)
	if c == null: return
	# --- M18 review: the cap grows with the sender's hunting bonus (applied by the client in m18_weapon_hit)
	c.on_hit(clampf(dmg, 0, 60.0 * Skills.damage_mul(m18_skill_level(sender, "hunting"))), sender, self)
	hit_fx.rpc(c.global_position + Vector3(0, 0.5, 0))

var _rain_acc := 0.0
func _server_rain(dt: float) -> void:
	for s in structures.values():
		for k in s.pieces:
			var pc: Dictionary = s.pieces[k]
			if pc["kind"] == "rain_catcher":
				var w: float = float(pc["data"].get("water", 0.0))
				if w >= 4.0: continue
				var nw := minf(w + dt * (0.004 + storm * 0.06), 4.0)
				var data: Dictionary = pc["data"].duplicate(true)
				data["water"] = nw
				if int(nw) != int(w) or nw >= 4.0:
					piece_set.rpc(s.sid, k, pc["kind"], pc["rot"], pc["hp"], data)
				else:
					pc["data"]["water"] = nw
			elif pc["kind"] == "crop_plot" and float(pc["data"].get("planted", -1.0)) >= 0.0:   # --- M22 farm: rain & watering boost
				var cw: float = float(pc["data"].get("water", 0.0))
				var changed := false
				if storm > 0.25 and cw < 180.0:
					cw = minf(cw + dt * 6.0 * storm, 180.0)
					changed = true
				var cb: float = float(pc["data"].get("boost", 0.0))
				if cw > 0.0:
					var use := minf(cw, dt)
					cw -= use
					cb += use
					changed = true
				if changed:
					var cd: Dictionary = pc["data"].duplicate(true)
					cd["water"] = cw
					cd["boost"] = cb
					piece_set.rpc(s.sid, k, pc["kind"], pc["rot"], pc["hp"], cd)

func creature_killed(c: Creature, by_peer: int) -> void:
	m18_kill(c, by_peer)   # --- M18 skills: hunting (and spear-fishing) experience, a chance of an extra piece of meat
	if _m17_apex_killed(c, by_peer): pass   # --- M17 apex: loot, notice, respawn in a few days
	elif _m19_hazard_killed(c, by_peer): pass   # --- M19 hazards: a lionfish (cook it), a jellyfish (nothing)
	elif c.kind == "shark":
		give(by_peer, {"raw_shark": 4})
		notify_all.rpc("%s победил акулу!" % Game.player_label(by_peer))
		_respawn_queue.append([Game.now() + 150.0, "shark", -1])
	elif c.kind == "crab":
		give(by_peer, {"crab_meat": 1})
		_respawn_queue.append([Game.now() + 180.0, "crab", c.island_idx])
	elif c.kind == "goat":
		give(by_peer, {"raw_meat": 2, "hide": 1})
		_respawn_queue.append([Game.now() + 260.0, "goat", c.island_idx])
	elif c.kind == "snake":
		give(by_peer, {"raw_meat": 1})
		_respawn_queue.append([Game.now() + 300.0, "snake", c.island_idx])
	elif c.kind == "ray":
		give(by_peer, {"raw_fish": 3})
		_respawn_queue.append([Game.now() + 240.0, "ray", c.island_idx])
	elif c.kind == "turtle":
		give(by_peer, {"raw_meat": 2, "turtle_shell": 1})
		_respawn_queue.append([Game.now() + 420.0, "turtle", c.island_idx])
	elif c.kind == "barracuda":
		give(by_peer, {"raw_fish": 3})
		_respawn_queue.append([Game.now() + 300.0, "barracuda", c.island_idx])
	elif c.kind == "hammerhead":
		give(by_peer, {"raw_shark": 5})
		notify_all.rpc("%s победил молот-акулу!" % Game.player_label(by_peer))
		_respawn_queue.append([Game.now() + 400.0, "hammerhead", -1])
	elif c.kind == "eel":
		give(by_peer, {"raw_fish": 3})
		_respawn_queue.append([Game.now() + 300.0, "eel", c.island_idx])
	elif c.kind == "coconut_crab":   # --- M22 fauna
		give(by_peer, {"crab_meat": 2, "hide": 1})
		_respawn_queue.append([Game.now() + 240.0, "coconut_crab", c.island_idx])
	elif c.kind == "tropibird":
		give(by_peer, {"raw_meat": 1, "arrow": 2})
		_respawn_queue.append([Game.now() + 220.0, "tropibird", c.island_idx])
	elif c.kind == "dolphin":
		give(by_peer, {"raw_fish": 3})
		_respawn_queue.append([Game.now() + 300.0, "dolphin", c.island_idx])
	elif c.kind == "whale":
		give(by_peer, {"raw_meat": 8, "hide": 4})
		_respawn_queue.append([Game.now() + 600.0, "whale", c.island_idx])
	else:
		give(by_peer, {"raw_meat": 3, "hide": 2})
		_respawn_queue.append([Game.now() + 240.0, "boar", c.island_idx])
	_net_flush_modes()   # --- M17 net: "dead" goes out reliably right away
	var id := c.cid
	get_tree().create_timer(8.0).timeout.connect(func(): creature_remove.rpc(id))

func poison_player(peer: int, secs: float) -> void:
	if peer == Game.my_id(): take_poison(secs)
	elif _net_connected(peer): take_poison.rpc_id(peer, secs)   # --- M17 net: not a peer that just left

@rpc("authority", "reliable")
func take_poison(secs: float) -> void:
	if local_player:
		local_player.poison = maxf(local_player.poison, secs)
		if hud: hud.notify("Вас укусила змея! Яд: выпейте травяной отвар или перевяжитесь")

func damage_player(peer: int, dmg: float, src: String) -> void:
	if peer == Game.my_id(): take_damage(dmg, src)
	elif _net_connected(peer): take_damage.rpc_id(peer, dmg, src)   # --- M17 net: not a peer that just left

@rpc("authority", "reliable")
func take_damage(dmg: float, src: String) -> void:
	if local_player: local_player.hurt(dmg, src)

# ================================================================== save / load
func save_world() -> void:
	if not Game.is_server(): return
	DirAccess.make_dir_recursive_absolute(SAVE_DIR)
	var ss := []
	for s in structures.values(): ss.append(s.to_dict())
	var res := {}
	for rid in res_regrow: res[rid] = res_regrow[rid] - Game.now()
	var data := {"seed": Game.world_seed, "time": Game.now(), "next_id": _next_id, "structures": ss, "res": res, "studied": studied.keys(), "rescued": rescued, "chars": chars}
	data["saved_at"] = Time.get_datetime_string_from_system(false, true)   # --- M20 UI: timestamp for save list
	data["apex"] = _m17_apex_save()   # --- M17 apex
	_m19_hazards_save(data)   # --- M19 hazards: clams kept shut
	_m22_save(data)   # --- M22 fauna: tamed goats (optional save field)
	_m23_save(data)   # --- M23 biomes: kelp/cave regrow timers (optional save field)
	if not _gifts.is_empty(): data["gifts"] = _gifts   # --- M17 net: items not yet confirmed by their client
	var f := FileAccess.open(SAVE_DIR + Game.save_slot + ".json", FileAccess.WRITE)
	if f:
		f.store_string(JSON.stringify(_to_json(data)))
	if local_player: local_player.save_character()

func _read_save() -> Dictionary:
	var path := SAVE_DIR + Game.save_slot + ".json"
	if not FileAccess.file_exists(path): return {}
	var txt := FileAccess.get_file_as_string(path)
	var d = JSON.parse_string(txt)
	return d if d is Dictionary else {}

static func save_exists(slot: String) -> bool:
	return FileAccess.file_exists(SAVE_DIR + slot + ".json")

# --- M20 UI: list saved worlds with save time, game day and seed (newest first)
static func list_saves() -> Array:
	var out: Array = []
	var da := DirAccess.open(SAVE_DIR)
	if da == null: return out
	da.list_dir_begin()
	var fn := da.get_next()
	while fn != "":
		if not da.current_is_dir() and fn.ends_with(".json") and not fn.begins_with("char_"):
			var slot := fn.trim_suffix(".json")
			var path := SAVE_DIR + fn
			var mtime := FileAccess.get_modified_time(path)
			var day := 1
			var saved_at := ""
			var seed_v := 0
			var parsed = JSON.parse_string(FileAccess.get_file_as_string(path))
			if parsed is Dictionary:
				var d: Dictionary = parsed
				var tm := float(d.get("time", 0.0))
				day = maxi(1, int(floor(maxf(tm, 0.0) / DAY_LENGTH)) + 1)
				saved_at = str(d.get("saved_at", ""))
				seed_v = int(d.get("seed", 0))
			if saved_at == "" and mtime > 0:
				saved_at = Time.get_datetime_string_from_unix_time(mtime, true)
			out.append({"slot": slot, "day": day, "saved_at": saved_at, "mtime": mtime, "seed": seed_v})
		fn = da.get_next()
	da.list_dir_end()
	out.sort_custom(func(a, b): return int(a["mtime"]) > int(b["mtime"]))
	return out

static func delete_save(slot: String) -> void:
	var path := SAVE_DIR + slot + ".json"
	if FileAccess.file_exists(path):
		DirAccess.remove_absolute(path)
# --- end M20 UI

func _to_json(v: Variant) -> Variant:
	if v is Dictionary:
		var o := {}
		for k in v: o[str(k)] = _to_json(v[k])
		return o
	if v is Array:
		var a := []
		for x in v: a.append(_to_json(x))
		return a
	if v is Vector2: return [v.x, v.y]
	if v is Vector3: return [v.x, v.y, v.z]
	return v

# ================================================================== research
@rpc("any_peer", "reliable", "call_local")
func rq_study(item: String) -> void:
	if not Game.is_server(): return
	if studied.has(item): return
	research_state.rpc(studied.keys() + [item])
	notify_all.rpc("Изучено: %s" % Items.item_name(item))

@rpc("authority", "reliable", "call_local")
func research_state(items: Array) -> void:
	var before := researched.duplicate()
	studied.clear()
	for it in items: studied[it] = true
	_recheck_research()
	for r in researched:
		if not before.has(r) and hud:
			hud.notify("Открыто исследование: %s!" % Items.research_name(r))
			Game.sfx("craft")
	if hud: hud.refresh_inventory()

func _recheck_research() -> void:
	for r in Items.RESEARCH:
		var ok := true
		for it in r["needs"]:
			if not studied.has(it): ok = false; break
		if ok: researched[r["id"]] = true

func is_unlocked(research_id: String) -> bool:
	return research_id == "" or researched.has(research_id)

# ================================================================== sleep
func is_night() -> bool:
	var phase := fposmod(Game.now() / DAY_LENGTH + 0.3, 1.0)
	return phase > 0.875 or phase < 0.22

@rpc("any_peer", "reliable", "call_local")
func rq_sleep(on: bool) -> void:
	if not Game.is_server(): return
	var sender := multiplayer.get_remote_sender_id()
	if sender == 0: sender = 1
	if on: sleeping[sender] = true
	else: sleeping.erase(sender)
	_sleep_check()   # --- M17 net: also re-run when a player leaves

func _sleep_check() -> void:
	if not is_night() or sleeping.is_empty(): return
	for id in Game.players:
		if not sleeping.has(int(id)): return
	# everyone sleeps: jump to 06:00
	var phase := fposmod(Game.now() / DAY_LENGTH + 0.3, 1.0)
	var target := 0.25
	var delta := fposmod(target - phase, 1.0) * DAY_LENGTH
	sleeping.clear()
	time_jump.rpc(Game.now() + delta)

@rpc("authority", "reliable", "call_local")
func time_jump(new_t: float) -> void:
	Game.time_offset = new_t - Time.get_ticks_msec() / 1000.0
	Game._clock_slew = 0.0   # --- M17 net
	for s in structures.values():
		s._snap = {}
	if local_player: local_player.wake_up()
	if hud: hud.notify("Наступило утро")

# ================================================================== M17 cooking: spit roast, smoker, traps
## The station logic lives in structure.gd (Structure.m17_*); the server applies it here and replicates the
## new piece data with piece_set (it is saved with the structure like every piece's data).
var _m17_cook_acc := 0.0

## Server: traps catch on their own (cooking needs no tick: its progress is computed from timestamps).
func _m17_cook_tick(dt: float) -> void:
	_m17_cook_acc += dt
	if _m17_cook_acc < 2.0: return
	_m17_cook_acc = 0.0
	var t := Game.now()
	for s in structures.values():
		for k in s.pieces.keys():
			var pc: Dictionary = s.pieces[k]
			if not Structure.M17_TRAPS.has(pc["kind"]): continue
			var data: Dictionary = pc["data"].duplicate(true)
			if Structure.m17_trap_tick(data, t, _rng):
				piece_set.rpc(s.sid, k, pc["kind"], pc["rot"], pc["hp"], data)

## A player's action on a spit roast / smoker / trap: m17_fuel, m17_put, m17_take (stations), m17_bait,
## m17_collect (traps). The client already took the item it uses; a refused action gives it back.
@rpc("any_peer", "reliable", "call_local")
func rq_m17_cook(sid: int, k: String, action: String, item: String) -> void:
	if not Game.is_server(): return
	var sender := multiplayer.get_remote_sender_id()
	if sender == 0: sender = 1
	var s: Structure = structures.get(sid)
	if s == null or not s.pieces.has(k):
		if item != "" and Structure.m17_refundable("", action, item) and _m17_lost_race(sid, k): give(sender, {item: 1})
		return
	var pc: Dictionary = s.pieces[k]
	var kind: String = pc["kind"]
	if not Structure.m17_is_station(kind): return
	var data: Dictionary = pc["data"].duplicate(true)
	if action == "m17_take" and kind == "spit_roast": m18_burn_window(sender, data)   # --- M18 skills: a practised cook's wider window
	var res := Structure.m17_apply(kind, data, action, item, Game.now(), _rng)
	if res["ok"]:
		piece_set.rpc(sid, k, kind, pc["rot"], pc["hp"], data)
		var got: Dictionary = res["give"]
		m18_station(sender, kind, action, got)   # --- M18 skills: cooking / fishing experience, a double trap catch
		if not got.is_empty(): give(sender, got)
	elif item != "" and Structure.m17_refundable(kind, action, item) and _m17_lost_race(sid, k):
		give(sender, {item: 1})

# --- M17 review: a refused station / trophy request gives its item back only when it lost a race: the piece
# changed or was removed in the last few seconds (another player was quicker, or a quick E outran the replicated
# state). A request about a piece nobody touched (a made-up id, a board full for long) gets nothing back.
const M17_RACE_S := 5.0
var _m17_touch := {}   # server: "sid/key" -> game time the piece last changed or was removed

func _m17_touch_piece(sid: int, k: String) -> void:
	if not Game.is_server(): return
	var t := Game.now()
	if _m17_touch.size() > 64:
		for key in _m17_touch.keys():
			if t - float(_m17_touch[key]) > M17_RACE_S: _m17_touch.erase(key)
	_m17_touch["%d/%s" % [sid, k]] = t

func _m17_lost_race(sid: int, k: String) -> bool:
	var key := "%d/%s" % [sid, k]
	return _m17_touch.has(key) and absf(Game.now() - float(_m17_touch[key])) <= M17_RACE_S

# ================================================================== M17 apex predators
## Lairs of the three apex animals are part of world generation: deterministic from the seed and built on every
## peer (with their own RNG, so nothing else in the world moves): a salt crocodile on the mud bank of up to two
## mangrove islands, a stone grouper in every sea cave (and by the last big wreck), a giant octopus on the reef
## floor off the lighthouse island (and by a wreck). An expedition note lies near the first lair of each kind.
## The animals are ordinary server-run creatures tied to their lair (Creature.island_idx = lair index); a killed
## one returns after a few in-game days, and that timer is kept in the save ("apex": optional, older saves spawn
## every lair). The trophy board (piece "trophy_mount") shows a trophy kept in its piece data.
const APEX_KINDS := ["crocodile", "grouper", "octopus"]
const APEX_RESPAWN_DAYS := {"crocodile": 2.5, "grouper": 1.5, "octopus": 2.0}
const APEX_LOOT := {"crocodile": {"raw_meat": 5, "hide": 3, "croc_tooth": 1}, "grouper": {"raw_fish": 6, "grouper_scale": 1},
	"octopus": {"raw_meat": 3, "octopus_ink": 1}}
const APEX_TITLE := {"crocodile": "солёного крокодила", "grouper": "каменного групера", "octopus": "гигантского осьминога"}
const APEX_NOTE := {"crocodile": 12, "grouper": 13, "octopus": 14}   # Story.NOTES index of the note by each lair
const TROPHIES := ["croc_tooth", "grouper_scale", "octopus_ink"]
# --- M17 review: warning notes are read out of reach of the animal they warn about
const M17_NOTE_CROC_D := 11.0   # m from the crocodile's lair to its note (lunge range Creature.CROC_SENSE = 6 m)
var apex_lairs: Array = []      # {"kind", "pos", "yaw", "isl", "site", optional "hide" / "note" / "note_yaw"}
var _apex_saved := {}           # server: lair index -> seconds until it respawns (read from the save)
var _apex_grab_cid := 0         # client: the octopus holding the local player (0 = free)
var _apex_grab_t := 0.0
var _apex_q_acc := 0.0

func _m17_make_apex_lairs(seed_: int) -> void:
	apex_lairs.clear()
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_ * 31 + 1717
	var crocs := 0
	for i in range(1, islands.size()):
		if crocs >= 2: break
		var isl: Island = islands[i]
		if isl.biome != "mangrove" or i == lighthouse_island: continue
		var bank := _m17_mud_bank(isl, rng)
		if bank.is_empty(): continue
		bank["kind"] = "crocodile"; bank["isl"] = i; bank["site"] = "m%d" % i
		apex_lairs.append(bank)
		crocs += 1
	for ci in caves.size():
		var c: Node3D = caves[ci]["node"]
		apex_lairs.append({"kind": "grouper", "pos": c.to_global(Vector3(0.0, 1.7, 1.4)), "yaw": c.rotation.y, "isl": int(caves[ci]["island"]),
			"site": "c%d" % ci, "hide": c.to_global(Vector3(0.5, 1.4, 4.2))})
	if wrecks.size() >= 4:
		var w: Node3D = wrecks[wrecks.size() - 1]["node"]
		apex_lairs.append({"kind": "grouper", "pos": w.to_global(Vector3(-3.0, 0.8, 0.5)), "yaw": w.rotation.y, "isl": -1,
			"site": "w%d" % (wrecks.size() - 1), "hide": w.to_global(Vector3(-2.3, 0.4, 3.0))})
	if lighthouse_island >= 0:
		var reef := _m17_reef_floor(islands[lighthouse_island], rng)
		if not reef.is_empty():
			reef["kind"] = "octopus"; reef["isl"] = lighthouse_island; reef["site"] = "lh"
			apex_lairs.append(reef)
	if wrecks.size() >= 5:
		var w3: Node3D = wrecks[3]["node"]
		var wp := w3.to_global(Vector3(-4.0, 0.0, -5.0))
		wp.y = terrain_height(wp.x, wp.z)
		apex_lairs.append({"kind": "octopus", "pos": wp, "yaw": rng.randf() * TAU, "isl": -1, "site": "w3"})
	# expedition notes by the first lair of each kind (the grouper's in a cave without a note of its own)
	for kind in APEX_NOTE:
		var lair := _m17_note_lair(kind)
		if lair.is_empty(): continue
		var np: Vector3
		if lair.has("note"): np = lair["note"]
		else:
			var site: String = lair["site"]
			if site.begins_with("c"): np = _m17_cave_note_pos(caves[int(site.substr(1))]["node"], 1.0)   # --- M17 review
			else: continue
		_note_body(int(APEX_NOTE[kind]), np, float(lair.get("note_yaw", rng.randf() * TAU)))

## --- M17 review: a note in a sea cave lies on the sand of the entrance tunnel (7 m out from the chamber centre,
## side -1 / +1 = left / right of it), ~8.5 m from the grouper's hover spot: out of its 6.5 m reach, so a diver
## reads it before swimming into the chamber the grouper guards. Where the sea floor rises into the tunnel, it
## lies on the sea floor just outside the mouth instead (never inside the rock).
func _m17_cave_note_pos(c: Node3D, side: float) -> Vector3:
	var p := c.to_global(Vector3(side * 1.1, -0.52, -7.0))
	var g := terrain_height(p.x, p.z)
	if g - c.global_position.y < 1.0:
		p.y = maxf(p.y, g + 0.02)
		return p
	p = c.to_global(Vector3(side * 1.1, 0.0, -10.5))
	p.y = terrain_height(p.x, p.z) + 0.02
	return p

## The lair whose note it is: crocodile / octopus: the first one; grouper: a cave without an expedition note.
func _m17_note_lair(kind: String) -> Dictionary:
	var first := {}
	for l in apex_lairs:
		if l["kind"] != kind: continue
		if first.is_empty(): first = l
		if kind == "grouper" and str(l["site"]) == "c%d" % mini(2, caves.size() - 1): return l
	return first

## A mud bank at the water's edge: shallow water (0.2 - 0.8 m) right off the shore, the note a little inland.
func _m17_mud_bank(isl: Island, rng: RandomNumberGenerator) -> Dictionary:
	for k in 48:
		var a := rng.randf() * TAU
		var dir := Vector3(cos(a), 0.0, sin(a))
		var land_r := -1.0
		for j in 90:
			var r := isl.radius * (0.3 + j * 0.02)
			var h := isl.height_local(dir.x * r, dir.z * r)
			if h > 0.4: land_r = r
			elif h < -0.8: break
			elif h < -0.2 and land_r > 0.0:
				# --- M17 review: the note lies inland, out of the crocodile's lunge range (and the 4 m reach of E)
				var nr := minf(land_r - 1.5, r - M17_NOTE_CROC_D)
				if nr < 0.0: break
				var nh := isl.height_local(dir.x * nr, dir.z * nr)
				if nh < 0.3: break
				var lp := isl.position + dir * r + Vector3(0.0, h, 0.0)
				if _m17_note_near(lp, M17_NOTE_CROC_D): break   # --- M17 review: nor by an older note (a camp)
				return {"pos": lp, "yaw": atan2(dir.x, dir.z),
					"note": isl.position + dir * nr + Vector3(0.0, nh + 0.02, 0.0), "note_yaw": rng.randf() * TAU}
	return {}

## --- M17 review: an expedition note already lies within d metres of p.
func _m17_note_near(p: Vector3, d: float) -> bool:
	for n in note_nodes:
		if n != null and is_instance_valid(n) and (n as Node3D).global_position.distance_to(p) < d: return true
	return false

## Reef floor 8 - 24 m deep off the island, and a beach spot facing it for the note.
func _m17_reef_floor(isl: Island, rng: RandomNumberGenerator) -> Dictionary:
	for k in 80:
		var a := rng.randf() * TAU
		var dir := Vector3(cos(a), 0.0, sin(a))
		var r := isl.radius * rng.randf_range(1.3, 2.4)
		var p := isl.position + dir * r
		var g := terrain_height(p.x, p.z)
		if g > -8.0 or g < -24.0: continue
		var out := {"pos": Vector3(p.x, g, p.z), "yaw": atan2(dir.x, dir.z)}
		var rr := r
		while rr > 0.0:
			var h := isl.height_local(dir.x * rr, dir.z * rr)
			if h > 0.6:
				rr = maxf(rr - 1.0, 0.0)
				out["note"] = isl.position + dir * rr + Vector3(0.0, isl.height_local(dir.x * rr, dir.z * rr) + 0.02, 0.0)
				out["note_yaw"] = rng.randf() * TAU
				break
			rr -= 1.5
		return out
	return {}

## Server: one animal per lair, unless the save says it was killed and is still due back.
func _m17_spawn_apex() -> void:
	for li in apex_lairs.size():
		var kind: String = apex_lairs[li]["kind"]
		if _apex_saved.has(li): _respawn_queue.append([Game.now() + float(_apex_saved[li]), kind, li])
		else: _server_spawn_creature(kind, li)
	_apex_saved.clear()

## Server: loot, a notice for everyone and the respawn timer of an apex animal. False for every other kind.
func _m17_apex_killed(c: Creature, by_peer: int) -> bool:
	if not c.kind in APEX_KINDS: return false
	give(by_peer, (APEX_LOOT[c.kind] as Dictionary).duplicate())
	notify_all.rpc("%s победил %s!" % [Game.player_label(by_peer), APEX_TITLE[c.kind]])
	_respawn_queue.append([Game.now() + float(APEX_RESPAWN_DAYS[c.kind]) * DAY_LENGTH, c.kind, c.island_idx])
	return true

## Save: [[lair index, kind, seconds left], ...] for apex animals waiting to come back.
func _m17_apex_save() -> Array:
	var out := []
	for q in _respawn_queue:
		if q[1] in APEX_KINDS: out.append([int(q[2]), str(q[1]), maxf(float(q[0]) - Game.now(), 0.0)])
	return out

func _m17_apex_load(data: Dictionary) -> void:
	_apex_saved.clear()
	var arr: Variant = data.get("apex", [])
	if not (arr is Array): return
	for e in arr:
		if e is Array and (e as Array).size() >= 3:
			_apex_saved[int(e[0])] = float(e[2])

# ------------------------------------------------------------------ apex RPCs and client side
## Server -> the peer an octopus holds (secs > 0) or lets go (secs = 0).
func m17_grab_player(peer: int, cid: int, secs: float) -> void:
	if peer == Game.my_id(): apex_grab(cid, secs)
	elif peer > 1 and Game.players.has(peer): apex_grab.rpc_id(peer, cid, secs)

@rpc("authority", "reliable")
func apex_grab(cid: int, secs: float) -> void:
	if secs > 0.0:
		_apex_grab_cid = cid; _apex_grab_t = secs
		if hud: hud.notify("Гигантский осьминог схватил вас! Бейте его, чтобы вырваться")
	elif cid == _apex_grab_cid:
		_apex_grab_cid = 0; _apex_grab_t = 0.0

## Server -> a bitten peer: a status effect, if the player script has one for it (bleeding).
func m17_apex_effect(peer: int, effect: String) -> void:
	if peer == Game.my_id(): apex_effect(effect)
	elif peer > 1 and Game.players.has(peer): apex_effect.rpc_id(peer, effect)

@rpc("authority", "reliable")
func apex_effect(effect: String) -> void:
	var lp = local_player
	if lp == null or not is_instance_valid(lp) or lp.dead: return
	if lp.has_method("apply_effect"): lp.apply_effect(effect)
	elif effect == "bleeding" and lp.has_method("m17_start"): lp.m17_start("bleed")

## Every peer with a local player: trophy quests once a second; while an octopus holds us we are dragged into
## its arms and the air is squeezed out (the server deals the damage).
func _m17_apex_client(dt: float) -> void:
	var lp = local_player
	if lp == null or not is_instance_valid(lp): return
	_apex_q_acc += dt
	if _apex_q_acc > 1.0:
		_apex_q_acc = 0.0
		Story.apex_quest_tick(lp)
	if _apex_grab_t <= 0.0: return
	_apex_grab_t -= dt
	var c: Creature = creatures.get(_apex_grab_cid)
	if c == null or c.mode in ["dead", "flee"] or lp.dead or _apex_grab_t <= 0.0:
		_apex_grab_t = 0.0; _apex_grab_cid = 0
		return
	var hold: Vector3 = c.global_position + Vector3(0.0, 0.35, 0.0) - c.global_transform.basis.z * 0.7
	lp.global_position = lp.global_position.lerp(hold, 1.0 - exp(-dt * 5.0))
	lp.velocity = Vector3.ZERO
	lp.oxygen = maxf(lp.oxygen - dt * 9.0, 0.0)

func m17_is_grabbed() -> bool:
	return _apex_grab_t > 0.0

# ------------------------------------------------------------------ trophy board
## The player's side of E on a trophy board (player.gd calls these): hang the trophy in hand (or the first one
## in the bag), or take the mounted one down.
func m17_trophy_hint(p, pc: Dictionary) -> String:
	var tr: String = str(pc.get("data", {}).get("trophy", ""))
	if tr != "": return "Трофей: %s  (E — снять)" % Items.item_name(tr)
	var have := _m17_trophy_of(p)
	if have != "": return "E — повесить трофей: " + Items.item_name(have)
	return "Трофейная доска: добудьте зуб крокодила, чешую групера или чернила осьминога"

func _m17_trophy_of(p) -> String:
	if str(p.held) in TROPHIES: return str(p.held)
	for t in TROPHIES:
		if p.count(t) > 0: return t
	return ""

func m17_trophy_use(p, s: Structure, k: String, pc: Dictionary) -> void:
	var tr: String = str(pc.get("data", {}).get("trophy", ""))
	if tr != "":
		rq_m17_trophy.rpc_id(1, s.sid, k, "")
		return
	var it := _m17_trophy_of(p)
	if it == "":
		if hud: hud.notify("Нужен трофей: зуб крокодила, чешуя групера или чернила осьминога")
		return
	Story.apex_quest_tick(p)   # the trophy counts for its quest before it leaves the bag
	p.remove_item(it, 1)
	rq_m17_trophy.rpc_id(1, s.sid, k, it)

## Client -> server: hang `item` on the board (the client already took it from its bag), or "" to take it down.
@rpc("any_peer", "reliable", "call_local")
func rq_m17_trophy(sid: int, k: String, item: String) -> void:
	if not Game.is_server(): return
	var sender := multiplayer.get_remote_sender_id()
	if sender == 0: sender = 1
	if item != "" and not item in TROPHIES: return
	var s: Structure = structures.get(sid)
	if s == null or not s.pieces.has(k) or s.pieces[k]["kind"] != "trophy_mount":
		if item != "" and _m17_lost_race(sid, k): give(sender, {item: 1})   # --- M17 review: only a lost race
		return
	var pc: Dictionary = s.pieces[k]
	var data: Dictionary = pc["data"].duplicate(true)
	var cur := str(data.get("trophy", ""))
	if item == "":
		if cur == "": return
		data.erase("trophy")
		piece_set.rpc(sid, k, pc["kind"], pc["rot"], pc["hp"], data)
		give(sender, {cur: 1})
	elif cur != "":
		if _m17_lost_race(sid, k): give(sender, {item: 1})   # --- M17 review: only a lost race
	else:
		data["trophy"] = item
		piece_set.rpc(sid, k, pc["kind"], pc["rot"], pc["hp"], data)

# ================================================================== M17 net: creature stream, join, disconnects
## Creature motion goes to each client on its own, packed and chunked below the ENet MTU (the old broadcast of every
## creature as a Variant array was ~12.7 KB, 10 times a second, always fragmented):
##   creature_motion(t, tp, buf) (unreliable): t = server time of the samples, tp = time of the previous send tick,
##   buf = CM_BYTES per creature: u32 id (bit 31: it stood still at tp, the client holds it there until tp),
##   f32 x, f32 z, s16 y (cm), u16 yaw. A creature is sent while it moves (10 Hz within NET_NEAR of that client's
##   player, 2 Hz within NET_MID, 1 Hz beyond), once more when it stops, and as a keep-alive every NET_KEEPALIVE s.
## Modes (circle, hunt, flee, grab, dead...) matter for gameplay and change rarely: they go reliably, in order with
## spawns and removals (creature_modes), and with the join snapshot. A client gets motion only once it reported
## its snapshot loaded (rq_net_ready). Clients show the motion through a small interpolation buffer (Creature).
const NetInterp := preload("res://scripts/net_interp.gd")
const NET_SEND_DT := 0.1
const NET_NEAR := 160.0
const NET_MID := 400.0
const NET_KEEPALIVE := 3.0
const CM_BYTES := 16
const CM_HELD := 0x80000000
var _net_peers := {}        # server: peer -> {"sent": {cid: [t, pos, yaw, still_t, moving, tick pos, tick yaw]}}
var _net_modes := {}        # server: cid -> mode the clients have
var _net_prev_t := 0.0      # server: time of the previous send tick
var _cm_clock = NetInterp.new(0.12)   # client: playout clock of the creature stream
var net_rx := {"packets": 0, "max": 0, "bytes": 0}   # client: creature motion received (tests)
var _gifts := {}            # server: player name -> {"seq": last number, "q": [[seq, items], ...] unconfirmed}

## Where a new local player appears: above a hull cell of the raft nearest the world origin (the starting raft),
## as before. Taken from the raft's own motion state, not its node: a structure just loaded from a join snapshot
## still reports its old transform (the origin) until the next physics step (sync_to_physics), and a client
## joining a world whose raft had drifted away used to drop into the sea at the origin.
func _net_spawn_point() -> Vector3:
	var best: Structure = null
	var bd := 1e18
	for s in structures.values():
		if s.is_land or s.foundation_count() == 0: continue
		var d: float = s.pos2.length_squared()
		if d < bd: bd = d; best = s
	if best == null: return Vector3(0, 2, 0)
	var cells: Array = best._cached_cells
	var cell := Vector2.ZERO if cells.has(Vector2.ZERO) or cells.is_empty() else cells[0] as Vector2
	var xf := Transform3D(Basis(Vector3.UP, best.yaw), Vector3(best.pos2.x, 0.3, best.pos2.y))   # deck ~ 0.28 + waves
	return xf * best.local_pos_of(int(cell.x), 0, int(cell.y)) + Vector3(0, 1.2, 0)

func _net_connected(peer: int) -> bool:
	return multiplayer.multiplayer_peer != null and multiplayer.get_peers().has(peer)

## Server, every NET_SEND_DT: mode changes to everyone, then each ready client its motion packets.
func _net_send_creatures() -> void:
	var t := Game.now()
	_net_flush_modes()
	for peer in multiplayer.get_peers():
		var st: Dictionary = _net_peers.get(peer, {})
		if st.is_empty(): continue   # still loading the world
		var pl := players_node.get_node_or_null(str(peer)) as Node3D
		var anchor: Vector3 = pl.global_position if pl else Vector3(1e6, 0, 1e6)
		for buf in net_pack_creatures(st, anchor, t, _net_prev_t):
			Game.net_note("creature_motion", [t, _net_prev_t, buf])
			creature_motion.rpc_id(peer, t, _net_prev_t, buf)
	_net_prev_t = t

## The motion packets one client needs now (updates `st`, that client's record of what it was sent).
func net_pack_creatures(st: Dictionary, anchor: Vector3, t: float, tp: float) -> Array:
	var sent: Dictionary = st["sent"]
	var out := []
	var buf := PackedByteArray()
	for c in creatures.values():
		if c.kind in Creature.M19_NO_STREAM: continue   # --- M19 hazards: jellyfish drift on every peer's own clock
		var cid: int = c.cid
		var pos: Vector3 = c.position
		var yaw: float = c.rotation.y
		var e: Array = sent.get(cid, [])
		var held := false
		if e.is_empty():
			e = [t, pos, yaw, t, false, pos, yaw]   # sent: time, pos, yaw; last tick still; sent moving; pos, yaw at the last tick
			sent[cid] = e
		else:
			var d2 := anchor.distance_squared_to(pos)
			var gap := NET_SEND_DT if d2 < NET_NEAR * NET_NEAR else (0.5 if d2 < NET_MID * NET_MID else 1.0)
			var since: float = t - float(e[0])
			# moving = it moved since the previous tick (more than 0.5 mm / a hair of a turn): sent at the gap rate
			var moving: bool = pos.distance_squared_to(e[5]) > 2.5e-7 or absf(angle_difference(yaw, float(e[6]))) > 0.0005
			e[5] = pos; e[6] = yaw
			if moving:
				if since < gap - 0.02: continue
				held = float(e[3]) >= tp - 0.001 and tp > float(e[0])   # stood still at the previous tick: hold until then
				e[4] = true
			else:
				e[3] = t   # standing still now
				var off: bool = pos.distance_squared_to(e[1]) > 0.0004 or absf(angle_difference(yaw, float(e[2]))) > 0.01
				# one sample at rest after moving (the client stops there, no overshoot), else only a keep-alive
				if not (((off or bool(e[4])) and since >= gap - 0.02) or since >= NET_KEEPALIVE): continue
				e[4] = false
			e[0] = t; e[1] = pos; e[2] = yaw
		if buf.size() + CM_BYTES > Game.NET_CHUNK:
			out.append(buf)
			buf = PackedByteArray()
		var o := buf.size()
		buf.resize(o + CM_BYTES)
		buf.encode_u32(o, (cid & 0x7FFFFFFF) | (CM_HELD if held else 0))
		buf.encode_float(o + 4, pos.x)
		buf.encode_float(o + 8, pos.z)
		buf.encode_s16(o + 12, clampi(roundi(pos.y * 100.0), -32768, 32767))
		buf.encode_u16(o + 14, int(fposmod(yaw, TAU) / TAU * 65536.0) & 0xFFFF)
	if not buf.is_empty(): out.append(buf)
	return out

## Decoded entries of one motion packet: [[cid, pos, yaw, held], ...].
static func net_unpack_creatures(buf: PackedByteArray) -> Array:
	var out := []
	for i in buf.size() / CM_BYTES:
		var o := i * CM_BYTES
		var raw := buf.decode_u32(o)
		var p := Vector3(buf.decode_float(o + 4), buf.decode_s16(o + 12) / 100.0, buf.decode_float(o + 8))
		out.append([raw & 0x7FFFFFFF, p, buf.decode_u16(o + 14) / 65536.0 * TAU, raw & CM_HELD != 0])
	return out

@rpc("authority", "unreliable")
func creature_motion(t: float, tp: float, buf: PackedByteArray) -> void:
	_cm_clock.sample(t)
	net_rx["packets"] += 1
	net_rx["bytes"] += buf.size()
	net_rx["max"] = maxi(int(net_rx["max"]), buf.size())
	for e in net_unpack_creatures(buf):
		var c: Creature = creatures.get(int(e[0]))
		if c: c.net_push(t, e[1], e[2], tp if e[3] else -1.0)

## Server: send every mode change since the last call (reliable, ordered with spawns and removals).
func _net_flush_modes() -> void:
	var ids := PackedInt32Array()
	var ms := PackedStringArray()
	for c in creatures.values():
		if str(_net_modes.get(c.cid, "")) != c.mode:
			_net_modes[c.cid] = c.mode
			ids.append(c.cid); ms.append(c.mode)
	if ids.is_empty() or Game.mode == "single": return
	Game.net_note("creature_modes", [ids, ms])
	creature_modes.rpc(ids, ms)

@rpc("authority", "reliable")
func creature_modes(ids: PackedInt32Array, ms: PackedStringArray) -> void:
	for i in mini(ids.size(), ms.size()):
		var c: Creature = creatures.get(ids[i])
		if c: c.mode = ms[i]

## Client -> server: the join snapshot is loaded, start the motion stream (a full set first).
@rpc("any_peer", "reliable")
func rq_net_ready() -> void:
	if not Game.is_server(): return
	var id := multiplayer.get_remote_sender_id()
	if id > 1 and Game.players.has(id): _net_peers[id] = {"sent": {}}

func _net_snapshot_extra(snap: Dictionary) -> void:
	var ctl := {}
	for s in structures.values():
		if s.controller != 0: ctl[s.sid] = s.controller
	snap["ctl"] = ctl

func _net_snapshot_creature(c: Array) -> void:
	var cr: Creature = creatures.get(int(c[0]))
	if cr == null: return
	if c.size() > 4: cr.mode = str(c[4])
	if c.size() > 5: cr.rotation.y = float(c[5])

func _net_snapshot_loaded(data: Dictionary) -> void:
	var ctl = data.get("ctl", {})
	if ctl is Dictionary:
		for sid in ctl:
			var s: Structure = structures.get(int(sid))
			if s: s.controller = int(ctl[sid])
	rq_net_ready.rpc_id(1)

## Server: a peer left. Nothing may keep waiting on it: its sleep vote (the others may sleep through the night now),
## an octopus holding it, animals hunting it, its motion stream.
func _net_peer_left(id: int) -> void:
	_net_peers.erase(id)
	if not Game.is_server(): return
	for c in creatures.values():
		if c.target_peer != id: continue
		if c.kind == "octopus" and c.mode == "grab":
			c.grab_t = 0.0
			c.attack_cd = 8.0
			c._set_mode("return")
		c.target_peer = 0
	sleeping.erase(id)
	_sleep_check()   # the others may all be asleep now (it was the one awake, or the one still in bed)
	Game.log_line("peer %d cleaned up (stale refs %d)" % [id, net_stale_refs().size()])

## Server: references to peers that are not connected any more (must stay empty).
func net_stale_refs() -> Array:
	var out := []
	var live := {}
	for id in Game.players: live[int(id)] = true
	for id in sleeping:
		if not live.has(int(id)): out.append("sleeping %d" % int(id))
	for s in structures.values():
		if s.controller != 0 and not live.has(s.controller): out.append("helm %d of S%d" % [s.controller, s.sid])
	for c in creatures.values():
		if c.target_peer != 0 and not live.has(c.target_peer) and c.mode != "dead":
			out.append("%s %d %s -> %d" % [c.kind, c.cid, c.mode, c.target_peer])
		elif c.kind == "octopus" and c.mode == "grab" and not live.has(c.target_peer):
			out.append("octopus %d holds nobody" % c.cid)
	for id in _net_peers:
		if not live.has(int(id)): out.append("stream %d" % int(id))
	out.append_array(_m18_stale_refs(live))   # --- M18 boats: canoe seats
	for n in players_node.get_children():
		if not live.has(int(str(n.name))) and not n.is_queued_for_deletion(): out.append("player node %s" % n.name)
	return out

# ------------------------------------------------------------------ items given to clients (gift ledger)
## Items the server gives a client (loot, a trap's catch, refunds) stay in a ledger under the player's name until
## the client confirms them: every gift carries a number and the uploaded character carries the highest one it
## got ("gift_ack"). A client that leaves while a gift is still on its way (collects a catch and quits at once,
## loses the connection) gets it again on its next join, after its stored character. Saved with the world.
func _net_give(peer: int, items: Dictionary) -> void:
	if items.is_empty(): return
	var nm := str(Game.players[peer]["name"]) if Game.players.has(peer) else ""
	if nm == "" or Game.mode == "single":
		if _net_connected(peer): give_items.rpc_id(peer, items, 0)
		return
	var g: Dictionary = _gifts.get(nm, {"seq": 0, "q": []})
	var stored = chars.get(nm, {})
	var base := int(stored.get("gift_ack", 0)) if stored is Dictionary else 0
	g["seq"] = maxi(int(g["seq"]), base) + 1
	(g["q"] as Array).append([int(g["seq"]), items.duplicate()])
	_gifts[nm] = g
	if _net_connected(peer): give_items.rpc_id(peer, items, int(g["seq"]))

func _net_gift_ack(nm: String, ack: int) -> void:
	if not _gifts.has(nm): return
	var q: Array = _gifts[nm]["q"]
	for i in range(q.size() - 1, -1, -1):
		if int(q[i][0]) <= ack: q.remove_at(i)

## On a (re)join, right after the stored character: the gifts it never confirmed. Only when the server has a stored
## character for it (otherwise the client starts from its own save, which may already hold them).
func _net_gift_resend(peer: int, nm: String) -> void:
	if not _gifts.has(nm) or not chars.has(nm): return
	var ack := int((chars[nm] as Dictionary).get("gift_ack", 0)) if chars[nm] is Dictionary else 0
	_net_gift_ack(nm, ack)
	for e in _gifts[nm]["q"]:
		give_items.rpc_id(peer, e[1], int(e[0]))

func _net_gifts_load(v: Variant) -> void:
	_gifts = {}
	if not (v is Dictionary): return
	for nm in v:
		var g = v[nm]
		if not (g is Dictionary): continue
		var q := []
		for e in g.get("q", []):
			if e is Array and (e as Array).size() >= 2 and e[1] is Dictionary:
				var items := {}
				for k in e[1]: items[str(k)] = int(e[1][k])
				q.append([int(e[0]), items])
		_gifts[str(nm)] = {"seq": int(g.get("seq", 0)), "q": q}

# ------------------------------------------------------------------ state digest (tests, diagnostics)
## A compact summary of the replicated world: built the same way on the server and on a client, so a client can
## check that what it got (join snapshot + everything since) matches the server. Two fields are left out on
## purpose: they run on the server and reach clients only in steps (rain catcher water, motor fuel).
const NET_DIGEST_SKIP := {"rain_catcher": "water", "motor": "fuel"}
func net_digest() -> Dictionary:
	var pieces := {}
	for s in structures.values():
		var lines := []
		for k in s.pieces:
			var pc: Dictionary = s.pieces[k]
			var data: Dictionary = pc.get("data", {})
			if NET_DIGEST_SKIP.has(pc["kind"]):
				data = data.duplicate(); data.erase(NET_DIGEST_SKIP[pc["kind"]])
			lines.append("%s|%s|%d|%d|%s" % [k, pc["kind"], int(pc["rot"]), int(ceilf(float(pc["hp"]))), JSON.stringify(data, "", true)])
		lines.sort()
		pieces[str(s.sid)] = "\n".join(lines)
	var cr := {}
	for c in creatures.values():
		cr[str(c.cid)] = [c.kind, c.mode, c.position if Game.is_server() else c.net_newest()]
	var dd := []
	for id in debris: dd.append(int(id))
	dd.sort()
	var ctl := {}
	for s in structures.values():
		if s.controller != 0: ctl[str(s.sid)] = s.controller
	return {"pieces": pieces, "creatures": cr, "debris": dd, "studied": studied.size(), "rescued": rescued, "ctl": ctl}

## Client -> server (test runs only): send me your digest and the stale peer references.
@rpc("any_peer", "reliable")
func rq_net_digest() -> void:
	if not Game.is_server() or not Game.net_test_hooks: return   # a test / diagnostics tool, off in normal play
	var id := multiplayer.get_remote_sender_id()
	_net_flush_modes()   # the reply must not overtake a mode change
	var d := net_digest()
	d["stale"] = net_stale_refs()
	d["gifts"] = (_gifts.get(str(Game.players[id]["name"]), {"q": []})["q"] as Array).size() if Game.players.has(id) else 0
	net_digest_reply.rpc_id(id, d)

var net_server_digest := {}   # client: the last digest the server sent
var net_local_digest := {}    # client: ours, taken the moment it came (everything sent before it has been applied)
@rpc("authority", "reliable")
func net_digest_reply(d: Dictionary) -> void:
	net_server_digest = d
	net_local_digest = net_digest()

## Differences between the server's digest and ours: [] when they match. Creature positions may differ by `tol` m
## (three times that beyond NET_NEAR of our player, where the stream is slower).
func net_digest_diff(sd: Dictionary, me: Dictionary, tol := 3.0) -> Array:
	var me_at: Vector3 = local_player.global_position if local_player else Vector3(1e6, 0, 1e6)
	var out := []
	var sp: Dictionary = sd.get("pieces", {})
	var mp: Dictionary = me["pieces"]
	for sid in sp:
		if not mp.has(sid): out.append("structure %s missing" % sid)
		elif mp[sid] != sp[sid]:
			var a: PackedStringArray = str(sp[sid]).split("\n")
			var b: PackedStringArray = str(mp[sid]).split("\n")
			for ln in a:
				if not b.has(ln): out.append("S%s server piece %s" % [sid, ln.substr(0, 160)])
			for ln in b:
				if not a.has(ln): out.append("S%s client piece %s" % [sid, ln.substr(0, 160)])
	for sid in mp:
		if not sp.has(sid): out.append("structure %s extra" % sid)
	var sc: Dictionary = sd.get("creatures", {})
	var mc: Dictionary = me["creatures"]
	var far := 0
	for cid in sc:
		if not mc.has(cid): out.append("creature %s (%s) missing" % [cid, sc[cid][0]]); continue
		if mc[cid][0] != sc[cid][0] or mc[cid][1] != sc[cid][1]:
			out.append("creature %s: server %s/%s, client %s/%s" % [cid, sc[cid][0], sc[cid][1], mc[cid][0], mc[cid][1]])
		var newest: Vector3 = mc[cid][2]
		var sp3: Vector3 = sc[cid][2]
		if newest.distance_to(sp3) > (tol if sp3.distance_to(me_at) < NET_NEAR else tol * 3.0): far += 1
	for cid in mc:
		if not sc.has(cid): out.append("creature %s (%s) extra" % [cid, mc[cid][0]])
	if far > maxi(2, sc.size() / 20): out.append("%d creatures off by more than %.0f m" % [far, tol])
	if sd.get("debris", []) != me["debris"]: out.append("debris %d vs %d" % [(sd.get("debris", []) as Array).size(), (me["debris"] as Array).size()])
	if int(sd.get("studied", 0)) != int(me["studied"]) or bool(sd.get("rescued", false)) != bool(me["rescued"]): out.append("research / rescue differ")
	if str(sd.get("ctl", {})) != str(me["ctl"]): out.append("helm holders differ")
	return out

## Test hooks (only with Game.net_test_hooks, i.e. test runs): put the sender in a situation to leave from.
##   "grab": the nearest octopus seizes the sender (as if it had caught it swimming).
@rpc("any_peer", "reliable")
func rq_net_test(action: String) -> void:
	if not Game.is_server() or not Game.net_test_hooks: return
	var id := multiplayer.get_remote_sender_id()
	if id == 0: id = 1
	match action:
		"grab":
			var pl := players_node.get_node_or_null(str(id)) as Node3D
			var best: Creature = null
			for c in creatures.values():
				if c.kind != "octopus" or c.mode == "dead": continue
				if best == null or (pl and c.position.distance_to(pl.global_position) < best.position.distance_to(pl.global_position)): best = c
			if best == null: return
			best.target_peer = id
			best._set_mode("grab")
			best.grab_t = 0.0
			m17_grab_player(id, best.cid, 30.0)
			_net_flush_modes()

# ================================================================== M18 boats: canoe seats, paddling, canoes in and out of the water
## The canoe itself is a Structure (see structure.gd, M18 boats). Everything here is server-authoritative: clients
## ask (rq_*), the server checks the sender is close enough, then changes the world and replicates it. Seats are not
## saved; a player who disconnects frees its seat at once (_m18_peer_left).
const M18_REACH := 5.5          # m from a canoe's centre a player may sit down in it / pick it up
const M18_PLACE_REACH := 12.0   # m from the player a canoe may be put in the water
const M18_HAMMER_REACH := 8.0   # --- M18 review: m from a canoe's centre a player may take it apart with the hammer
const M18_PADDLE_CD := 0.6      # s between two raft strokes of one player
var _m18_paddle_t := {}         # server: peer -> game time of its last raft stroke

func _m18_sender() -> int:
	var id := multiplayer.get_remote_sender_id()
	return 1 if id == 0 else id

## Server: is this peer's player within d m of p (the dedicated server has no player of its own)?
func _m18_near(peer: int, p: Vector3, d: float) -> bool:
	var pl := players_node.get_node_or_null(str(peer)) as Node3D
	return pl != null and pl.global_position.distance_to(p) <= d

func _m18_canoe(sid: int) -> Structure:
	var s: Structure = structures.get(sid)
	return s if s != null and s.m18_is_canoe() else null

## Client -> server: put the canoe from my bag in the water at p (the client already took the item; it gets it back
## when the spot is refused).
@rpc("any_peer", "reliable", "call_local")
func rq_canoe_place(p: Vector2, yw: float) -> void:
	if not Game.is_server(): return
	var sender := _m18_sender()
	if not Structure.m18_spot_ok(self, p, yw) or not _m18_near(sender, Vector3(p.x, 0.0, p.y), M18_PLACE_REACH):
		give(sender, {"canoe": 1})
		return
	var nid := _alloc_id()
	new_structure.rpc(nid, false, p, 0.0, wrapf(yw, -PI, PI))
	piece_set.rpc(nid, Structure.M18_CANOE_KEY, "canoe", 0, float(Items.PIECES["canoe"]["hp"]), {})

## Client -> server: sit down in a free seat of this canoe (the one nearer to me when both are free).
@rpc("any_peer", "reliable", "call_local")
func rq_canoe_sit(sid: int) -> void:
	if not Game.is_server(): return
	var sender := _m18_sender()
	var s := _m18_canoe(sid)
	if s == null or s.m18_seat_of(sender) >= 0: return
	if not _m18_near(sender, s.global_position, M18_REACH): return
	if bool(players_node.get_node(str(sender)).get("dead")): return
	for o in structures.values():   # never in two canoes at once
		if o != s and o.m18_is_canoe() and o.m18_seat_of(sender) >= 0: m18_unseat(o, sender)
	var i := s.m18_free_seat()
	if i < 0: return
	if int(s.m18_seats[1 - i]) == 0:
		var pl := players_node.get_node_or_null(str(sender)) as Node3D
		if pl and pl.global_position.distance_to(s.m18_seat_xf(1).origin) < pl.global_position.distance_to(s.m18_seat_xf(0).origin): i = 1
	s.m18_seats[i] = sender
	s.m18_input[i] = Vector2.ZERO
	if s.controller == 0 or s.m18_seat_of(s.controller) < 0: s.controller = sender
	canoe_seats.rpc(sid, int(s.m18_seats[0]), int(s.m18_seats[1]), s.controller)

## Client -> server: I stood up (the client puts itself on the nearest safe spot on its own).
@rpc("any_peer", "reliable", "call_local")
func rq_canoe_stand(sid: int) -> void:
	if not Game.is_server(): return
	var s := _m18_canoe(sid)
	if s != null: m18_unseat(s, _m18_sender())

## Server: free a peer's seat; the other sitter (if any) steers from now on.
func m18_unseat(s: Structure, peer: int) -> void:
	var i := s.m18_seat_of(peer)
	if i < 0: return
	s.m18_seats[i] = 0
	s.m18_input[i] = Vector2.ZERO
	s.m18_phase[i] = 0.0
	if s.controller == 0 or s.m18_seat_of(s.controller) < 0:
		s.controller = int(s.m18_seats[0]) if int(s.m18_seats[0]) != 0 else int(s.m18_seats[1])
	canoe_seats.rpc(s.sid, int(s.m18_seats[0]), int(s.m18_seats[1]), s.controller)

## Server -> everyone: who sits where in a canoe, and who steers it.
@rpc("authority", "reliable", "call_local")
func canoe_seats(sid: int, a: int, b: int, ctl: int) -> void:
	var s: Structure = structures.get(sid)
	if s == null: return
	s.m18_seats = [a, b]
	s.controller = ctl
	if local_player: local_player.m18_on_seats(s)

## Client -> server: my paddling input (forward -1..1, turn -1..1), sent when it changes and a few times a second.
@rpc("any_peer", "reliable", "call_local")
func rq_canoe_input(sid: int, fwd: float, turn: float) -> void:
	if not Game.is_server(): return
	var s := _m18_canoe(sid)
	if s == null or not (is_finite(fwd) and is_finite(turn)): return
	var i := s.m18_seat_of(_m18_sender())
	if i >= 0: s.m18_input[i] = Vector2(clampf(fwd, -1.0, 1.0), clampf(turn, -1.0, 1.0))

## Client -> server: take an empty canoe out of the water (back into my bag).
@rpc("any_peer", "reliable", "call_local")
func rq_canoe_pickup(sid: int) -> void:
	if not Game.is_server(): return
	var sender := _m18_sender()
	var s := _m18_canoe(sid)
	if s == null or not s.m18_empty() or not _m18_near(sender, s.global_position, M18_REACH): return
	piece_remove.rpc(sid, Structure.M18_CANOE_KEY)
	give(sender, {"canoe": 1})

## Client -> server: a paddle stroke at the edge of a raft I stand on, along my view; `at` is where the blade went in
## (for the splash the others see).
@rpc("any_peer", "reliable", "call_local")
func rq_paddle(sid: int, dir: Vector2, at: Vector3) -> void:
	if not Game.is_server(): return
	var sender := _m18_sender()
	var s: Structure = structures.get(sid)
	if s == null or s.is_land or s.m18_is_canoe() or not dir.is_finite() or not at.is_finite(): return
	var t := Game.now()
	if t - float(_m18_paddle_t.get(sender, -100.0)) < M18_PADDLE_CD: return
	var pl := players_node.get_node_or_null(str(sender)) as Node3D
	if pl == null or pl.global_position.distance_to(at) > 5.0: return
	var near := false
	for k in s.pieces:
		if Items.is_hull(s.pieces[k]["kind"]) and s.nearest_cell_world(k).distance_to(pl.global_position) < 3.2: near = true; break
	if not near: return
	_m18_paddle_t[sender] = t
	if s.m18_paddle(dir, t, sender):
		for peer in multiplayer.get_peers():
			if peer != sender: m18_splash.rpc_id(peer, at, false)
		if sender != 1 and not Game.dedicated: m18_splash_fx(at, false)

## Server -> others: someone's paddle went into the water here.
@rpc("authority", "unreliable")
func m18_splash(at: Vector3, big: bool) -> void:
	m18_splash_fx(at, big)

## A short spray of water and a splash where a paddle blade goes in (cosmetic).
func m18_splash_fx(at: Vector3, big: bool) -> void:
	if Game.dedicated: return
	var snd: String = ["splash", "swim_stroke", "plop"][randi() % 3]
	Game.sfx(snd, at, (-9.0 if snd == "splash" else -5.0) + (3.0 if big else 0.0), 0.18, 30.0)
	var fx := CPUParticles3D.new()
	fx.one_shot = true; fx.emitting = true
	fx.amount = 16 if big else 10
	fx.lifetime = 0.7
	fx.explosiveness = 0.85
	fx.emission_shape = CPUParticles3D.EMISSION_SHAPE_SPHERE
	fx.emission_sphere_radius = 0.08
	fx.direction = Vector3.UP; fx.spread = 32.0
	fx.initial_velocity_min = 1.0; fx.initial_velocity_max = 2.6 if big else 2.0
	fx.gravity = Vector3(0, -9.0, 0)
	fx.scale_amount_min = 0.25; fx.scale_amount_max = 0.6
	var curve := Curve.new(); curve.add_point(Vector2(0, 0.6)); curve.add_point(Vector2(1, 1.0))
	fx.scale_amount_curve = curve
	var q := QuadMesh.new(); q.size = Vector2(0.16, 0.16)
	var m := StandardMaterial3D.new()
	m.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.vertex_color_use_as_albedo = true
	m.albedo_texture = Structure._m17_soft_tex()
	m.roughness = 0.2
	q.material = m
	fx.mesh = q
	var g := Gradient.new()
	g.set_color(0, Color(0.93, 0.97, 1.0, 0.85)); g.set_color(1, Color(0.85, 0.92, 0.96, 0.0))
	fx.color_ramp = g
	add_child(fx)
	fx.global_position = at
	get_tree().create_timer(1.2).timeout.connect(fx.queue_free)

func _m18_snapshot_extra(snap: Dictionary) -> void:
	var seats := {}
	for s in structures.values():
		if s.m18_is_canoe() and not s.m18_empty(): seats[s.sid] = [int(s.m18_seats[0]), int(s.m18_seats[1])]
	snap["m18_seats"] = seats

func _m18_snapshot_loaded(data: Dictionary) -> void:
	var seats = data.get("m18_seats", {})
	if not (seats is Dictionary): return
	for sid in seats:
		var s: Structure = structures.get(int(sid))
		var a = seats[sid]
		if s != null and a is Array and (a as Array).size() == 2: s.m18_seats = [int(a[0]), int(a[1])]

func _m18_peer_left(id: int) -> void:
	if not Game.is_server(): return
	for s in structures.values():
		if s.m18_is_canoe() and s.m18_seat_of(id) >= 0: m18_unseat(s, id)

func _m18_stale_refs(live: Dictionary) -> Array:
	var out := []
	for s in structures.values():
		for p in s.m18_seats:
			if int(p) != 0 and not live.has(int(p)): out.append("canoe seat %d of S%d" % [int(p), s.sid])
	return out
# --- end M18 boats

# ================================================================== M18 skills (server side)
# --- M18 skills
## The server sees finished harvests, kills, trap catches, food taken off the stations and building: it sends the
## player who did it the experience (skill_gain; its own player directly) and applies the bonuses that change what
## it gives: one more item of a harvest (foraging), an extra piece of meat (hunting), a double trap catch (fishing)
## and a wider window before food chars on the spit (cooking). The skills are the client's (stored with its
## character): the server reads a client's levels from the character it stored here, uploaded on every level-up.
const Skills := preload("res://scripts/skills.gd")

func m18_award_xp(peer: int, skill: String, xp: float) -> void:
	if peer <= 0 or xp <= 0.0: return
	if peer == Game.my_id():
		if local_player: local_player.add_skill_xp(skill, xp)
	elif _net_connected(peer):
		skill_gain.rpc_id(peer, skill, xp)

## server -> client: experience for something the server saw this player do
@rpc("authority", "reliable")
func skill_gain(skill: String, xp: float) -> void:
	if local_player and Skills.INFO.has(skill): local_player.add_skill_xp(skill, clampf(xp, 0.0, Skills.XP_MAX_EVENT))

## A player's level of a skill as the server knows it (1 for anyone it knows nothing about).
func m18_skill_level(peer: int, skill: String) -> int:
	if peer == Game.my_id():
		if local_player == null: return 1
		return int(local_player.skill_level(skill))
	if not Game.players.has(peer): return 1
	var cd: Variant = chars.get(str((Game.players[peer] as Dictionary).get("name", "")), {})
	if not (cd is Dictionary): return 1
	return Skills.level_in((cd as Dictionary).get("skills", {}), skill)

## Foraging: experience for a finished harvest and, with the skill, one more of a random item of its loot.
func m18_forage(peer: int, kind: String, loot: Dictionary) -> void:
	m18_award_xp(peer, "foraging", float(Skills.FORAGE_XP.get(kind, 3)))
	if loot.is_empty() or not Skills.chance(Skills.extra_yield(m18_skill_level(peer, "foraging"))): return
	var ks: Array = loot.keys()
	var k: String = str(ks[randi() % ks.size()])
	loot[k] = int(loot[k]) + 1

## Hunting: experience for a kill (a fish killed with a weapon counts for fishing too), maybe one more piece of meat.
func m18_kill(c: Creature, peer: int) -> void:
	if peer <= 0: return
	if c.kind in Creature.M19_KINDS:   # --- M19 hazards: hunting; the extra catch of a lionfish is a lionfish, a jellyfish has none
		m18_award_xp(peer, "hunting", float(M19_KILL_XP.get(c.kind, 10)))
		if c.kind == "lionfish" and Skills.chance(Skills.extra_meat(m18_skill_level(peer, "hunting"))): give(peer, {"lionfish": 1})
		return
	m18_award_xp(peer, "hunting", float(Skills.KILL_XP.get(c.kind, 10)))
	if c.kind in Skills.FISH_KINDS: m18_award_xp(peer, "fishing", Skills.XP_SPEAR_FISH)
	if Skills.chance(Skills.extra_meat(m18_skill_level(peer, "hunting"))):
		give(peer, {str(Skills.MEAT_OF.get(c.kind, "raw_meat")): 1})

## Stations: food taken off a spit roast or out of a smoker (cooking; charred food teaches nothing), the catch taken
## out of a trap (fishing, and now and then one more).
func m18_station(peer: int, kind: String, action: String, got: Dictionary) -> void:
	if action == "m17_collect":
		var n := 0
		for k in got: n += int(got[k])
		m18_award_xp(peer, "fishing", Skills.XP_TRAP * n)
		if n > 0 and Skills.chance(Skills.double_catch(m18_skill_level(peer, "fishing"))):
			var k0: String = str(got.keys()[0])
			got[k0] = int(got[k0]) + 1
	elif action == "m17_take":
		var good := 0
		for k in got:
			if str(k) != "burnt_food": good += int(got[k])
		m18_award_xp(peer, "cooking", (Skills.XP_SMOKE if kind == "smoker" else Skills.XP_COOK) * good)

## A practised cook takes food off the spit a little later before it chars: on the server's copy of the spit
## (just before the take) a slot past the usual burn point, but within this cook's wider window, is set back to
## just done. Everyone else's view of the spit is unchanged.
func m18_burn_window(peer: int, data: Dictionary) -> void:
	var mul := Skills.burn_mul(m18_skill_level(peer, "cooking"))
	if mul <= 1.0: return
	var t := Game.now()
	Structure.m17_init("spit_roast", data, t)
	Structure.m17_settle(data, t)
	for sl in data["slots"]:
		if not (sl is Dictionary) or (sl as Dictionary).is_empty(): continue
		var d: Dictionary = sl
		var ck: Array = Structure.M17_COOK.get(str(d.get("id", "")), ["cooked_meat", 30.0])
		var burn: float = float(ck[1]) + Structure.M17_BURN_AFTER
		var c := float(d.get("c", 0.0))
		if c >= burn and c < float(ck[1]) + Structure.M17_BURN_AFTER * mul:
			d["c"] = burn - 0.5
# --- end M18 skills

# --- M19 reef ------------------------------------------------------------------------------------------------
const M19ReefLifeScript := preload("res://scripts/reef_life.gd")
var m19_reef: Node3D = null         # ReefLife (null on the dedicated server)
# --- end M19 reef

# ================================================================== M19 hazards: jellyfish, sea urchins, lionfish, giant clams
# --- M19 hazards
## Four small sea hazards. Jellyfish and lionfish are creatures (creature.gd "M19 hazards"); urchins are island
## resources (kind "urchin", ids "<island>_u<n>", harvested through rq_harvest, regrow saved with the other resources);
## giant clams are static reef pieces whose open / closed cycle follows from the clock (every peer computes it), with
## a server-owned "shut until" time per clam (replicated, saved). Everything is generated with the world from its
## own RNG (seed * 31 + 1919), after the v18 draws, so the islands of an existing seed stay as they were.
## Jellyfish blooms are spawned by the server near the players (more at dusk and at night, few in a storm) as
## deterministic drifters: one reliable RPC per jellyfish (id, release spot and time), no motion traffic after that.
## The stings are the touched player's own business (client-owned effects, player.gd "M19 hazards"): each peer checks
## its own player against the jellyfish tentacles and the urchins; the server only reports a lionfish sting and a clam
## snapping shut. Test runs (--autotest, a --wait test host) start with m19_live off: no natural blooms and no stings
## from touches, so the older tests are not disturbed; the M19 tests switch it on.
const M19_URCHIN_REGROW := 1500.0   # s until a harvested urchin is back
const M19_JELLY_MAX := 40           # jellyfish alive in the whole world
const M19_JELLY_NEAR := 160.0       # m: the bloom count around a player is taken within this
const M19_JELLY_FAR := 230.0        # m: a jellyfish this far from every player for M19_JELLY_FAR_S is removed
const M19_JELLY_FAR_S := 20.0
const M19_JELLY_LIFE := 1200.0      # s a bloom lives
const M19_LION_RESPAWN := 420.0     # s
const M19_CLAM_REACH := 3.5         # m from a clam a player may reach into it
const M19_CLAM_HOLD := 2.6          # s a clam holds the player who reached in when it snapped
const M19_CLAM_ANGLE := 0.55        # rad: the top valve fully open
const M19_CLAM_PEARL_CD := 900.0    # s a clam stays shut after giving a pearl
const M19_CLAM_EMPTY_CD := 40.0     # ... after a look into an empty one
const M19_KILL_XP := {"jellyfish": 4, "lionfish": 12}
var m19_live := not Game.net_test_hooks   # natural blooms, touch stings and lionfish stings (tests switch it on)
var m19_urchins := {}               # island idx -> [urchin resource ids]
var m19_lion_sites: Array = []      # {"pos", "isl"}: one lionfish each (Creature.island_idx = site index)
var m19_clams: Array = []           # {"pos", "yaw", "isl", "scale", "node", "top", "ang"}
var m19_clam_shut := {}             # clam index -> game time until which it stays shut (every peer; saved)
var m19_note_clam := -1             # the clam the expedition note lies by
var m19_test_roll := -1.0           # tests: the clam's roll (0..1) instead of a random one
var m19_test_state := {}            # MP test client: the last state the server sent (rq_m19_test)
var _m19_acc := 0.0
var _m19_far := {}                  # server: jellyfish id -> game time it was first seen far from every player
var _m19_hold_t := 0.0              # local player: held by a clam for this long
var _m19_hold_ci := -1
var _m19_cam_acc := 0.0

static func m19_note_index() -> int:
	for i in Story.NOTES.size():
		if str((Story.NOTES[i] as Dictionary).get("tag", "")) == "m19_hazards": return i
	return -1

# ------------------------------------------------------------------ generation (every peer)
func _m19_hazards_generate(seed_: int) -> void:
	m19_urchins.clear()
	m19_lion_sites.clear()
	for c in m19_clams:
		if c["node"] != null and is_instance_valid(c["node"]): (c["node"] as Node).queue_free()
	m19_clams.clear()
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_ * 31 + 1919
	for isl in islands:
		_m19_gen_urchins(isl, rng)
		_m19_gen_lions(isl, rng)
		_m19_gen_clams(isl, rng)
	var keep := {}   # island idx -> [Vector4(local x, y, z, radius)]: the reef decoration leaves the clams clear
	for c in m19_clams:
		var ci_isl: Island = islands[int(c["isl"])]
		var lp: Vector3 = (c["pos"] as Vector3) - ci_isl.position
		if not keep.has(ci_isl.idx): keep[ci_isl.idx] = []
		(keep[ci_isl.idx] as Array).append(Vector4(lp.x, lp.y, lp.z, 2.6 * float(c["scale"])))
	# --- M19 review: no coral or seagrass hides a lionfish at home either (the urchins: Island.m19_context)
	for ls in m19_lion_sites:
		var ls_isl: Island = islands[int(ls["isl"])]
		var llp: Vector3 = (ls["pos"] as Vector3) - ls_isl.position
		if not keep.has(ls_isl.idx): keep[ls_isl.idx] = []
		(keep[ls_isl.idx] as Array).append(Vector4(llp.x, llp.y, llp.z, M19_LION_CLEAR))
	for isl in islands:
		isl.set_meta("m19_keep", keep.get(isl.idx, []))
	if not Game.dedicated:
		for ci in m19_clams.size(): _m19_clam_node(ci)
	_m19_place_note(rng)

## A sea-floor spot off the island: drawn ground between lo and hi (m), r between rmin and rmax island radii, the
## ground no steeper than `slope` (0 = any), clear of caves, wrecks, lairs and notes.
func _m19_floor_spot(isl: Island, rng: RandomNumberGenerator, lo: float, hi: float, rmin: float, rmax: float, slope := 0.0) -> Vector3:
	for k in 40:
		var a := rng.randf() * TAU
		var r := isl.radius * rng.randf_range(rmin, rmax)
		var lx := cos(a) * r
		var lz := sin(a) * r
		if maxf(absf(lx), absf(lz)) > isl.extent() - 3.0: continue
		var g := isl.m19_ground(lx, lz)
		if g.x < lo or g.x > hi: continue
		if slope > 0.0 and Vector2(g.y, g.z).length() > slope: continue
		var p := isl.position + Vector3(lx, g.x, lz)
		if terrain_height(p.x, p.z) > isl.height_local(lx, lz) + 0.01: continue   # another island's ground here
		if _m19_blocked(p): continue
		return p
	return Vector3.INF

func _m19_blocked(p: Vector3) -> bool:
	for c in caves:
		if (c["node"] as Node3D).position.distance_to(p) < 18.0: return true
	for w in wrecks:
		if (w["node"] as Node3D).position.distance_to(p) < 12.0: return true
	for l in apex_lairs:
		if (l["pos"] as Vector3).distance_to(p) < 10.0: return true
	return _m17_note_near(p, 4.0)

## Urchins in clumps of 2 - 4 on the rocky shallows (1.2 - 4 m) and one or two clumps at wading depth by the beach.
func _m19_gen_urchins(isl: Island, rng: RandomNumberGenerator) -> void:
	var mul: float = {"rocky": 1.6, "volcanic": 1.6, "mangrove": 0.5, "sandbar": 0.6}.get(isl.biome, 1.0)
	var groups := maxi(int((isl.radius * 0.06 + 1.5) * mul), 1)
	var ids: Array = []
	var k := 0
	for gi in groups:
		var shallow := gi == 0 or (gi == 1 and isl.biome in ["rocky", "volcanic", "beach"])
		var lo := -1.15 if shallow else -4.0
		var hi := -0.85 if shallow else -1.2
		var c := _m19_floor_spot(isl, rng, lo, hi, 0.7 if shallow else 0.9, 1.4 if shallow else 2.0)
		if c == Vector3.INF: continue
		var n := rng.randi_range(2, 4)
		for j in n:
			var p := c
			if j > 0: p += Vector3(rng.randf_range(-1.6, 1.6), 0.0, rng.randf_range(-1.6, 1.6))
			var lx := p.x - isl.position.x
			var lz := p.z - isl.position.z
			var g := isl.m19_ground(lx, lz)
			var yaw := rng.randf() * TAU
			var sc := rng.randf_range(0.9, 1.4)
			if g.x < lo - 0.6 or g.x > hi + 0.15: continue
			var rid := "%d_u%d" % [isl.idx, k]
			k += 1
			isl.resources[rid] = {"kind": "urchin", "pos": Vector3(lx, g.x - 0.02, lz), "model": "urchin", "yaw": yaw,
				"scale": sc, "alive": true, "node": null}
			isl._spawn_res_node(rid)
			ids.append(rid)
	m19_urchins[isl.idx] = ids

## One or two lionfish patches off each island (2.5 - 8 m deep): the fish hovers a little under a metre up.
func _m19_gen_lions(isl: Island, rng: RandomNumberGenerator) -> void:
	var n := 1 if isl.biome in ["sandbar", "mangrove"] or isl.radius < 30.0 else 2
	for j in n:
		var p := _m19_floor_spot(isl, rng, -8.0, -2.5, 0.95, 2.0)
		if p == Vector3.INF: continue
		p.y = minf(p.y + 0.9, -1.5)
		m19_lion_sites.append({"pos": p, "isl": isl.idx})

## Giant clams on flat reef floor 3 - 10 m deep, at least 6 m apart.
func _m19_gen_clams(isl: Island, rng: RandomNumberGenerator) -> void:
	var n := 1 + int(isl.radius / 24.0)
	for j in n:
		var p := _m19_floor_spot(isl, rng, -10.0, -3.0, 1.0, 2.1, 0.3)
		if p == Vector3.INF: continue
		var yaw := rng.randf() * TAU
		var sc := rng.randf_range(1.15, 1.45)
		var ok := true
		for c in m19_clams:
			if (c["pos"] as Vector3).distance_to(p) < 6.0: ok = false; break
		if not ok: continue
		p.y -= 0.03 * sc
		m19_clams.append({"pos": p, "yaw": yaw, "isl": isl.idx, "scale": sc, "node": null, "top": null, "ang": 0.0})

func _m19_clam_node(ci: int) -> void:
	var c: Dictionary = m19_clams[ci]
	var sc: float = c["scale"]
	var b := StaticBody3D.new()
	b.name = "M19Clam%d" % ci
	b.collision_layer = 1
	b.set_meta("m19_clam", ci)
	b.position = c["pos"]
	b.rotation.y = c["yaw"]
	var m := Game.model_instance("clam_giant")
	m.scale = Vector3.ONE * sc
	b.add_child(m)
	for n in Game._all_children(m):
		if n is GeometryInstance3D: (n as GeometryInstance3D).visibility_range_end = 70.0
	var cs := CollisionShape3D.new()
	var bx := BoxShape3D.new()
	bx.size = Vector3(0.84, 0.32, 0.52) * sc
	cs.shape = bx
	cs.position = Vector3(0.0, 0.15, -0.05) * sc
	b.add_child(cs)
	add_child(b)
	c["node"] = b
	c["top"] = m.find_child("shell_top", true, false)

## The expedition note about the hazards: on the beach inland of the first clam (island 0 first) that has dry land
## towards the island's middle and no other note close by.
func _m19_place_note(rng: RandomNumberGenerator) -> void:
	m19_note_clam = -1
	var ni := m19_note_index()
	if ni < 0: return
	for ci in m19_clams.size():
		var c: Dictionary = m19_clams[ci]
		var isl: Island = islands[int(c["isl"])]
		var cp: Vector3 = c["pos"]
		var off := Vector3(cp.x - isl.position.x, 0.0, cp.z - isl.position.z)
		var dir := off.normalized()
		var r := off.length()
		while r > 0.0:
			if isl.height_local(dir.x * r, dir.z * r) > 0.6:
				r = maxf(r - 1.5, 0.0)
				var np := isl.position + dir * r
				np.y = isl.m19_ground(dir.x * r, dir.z * r).x + 0.02
				if np.y < 0.4 or _m17_note_near(np, 10.0): break
				_note_body(ni, np, rng.randf() * TAU)
				m19_note_clam = ci
				return
			r -= 1.0

# ------------------------------------------------------------------ save / load / join
func _m19_hazards_save(data: Dictionary) -> void:
	var cl := {}
	var t := Game.now()
	for ci in m19_clam_shut:
		var left := float(m19_clam_shut[ci]) - t
		if left > 0.0: cl[str(ci)] = left
	data["m19"] = {"clams": cl}

## Optional save field: old saves have every clam on its normal cycle.
func _m19_hazards_load(data: Dictionary) -> void:
	m19_clam_shut.clear()
	var m: Variant = data.get("m19", {})
	if not (m is Dictionary): return
	var cl: Variant = (m as Dictionary).get("clams", {})
	if not (cl is Dictionary): return
	var t := Game.now()
	for k in cl:
		var ci := int(k)
		if ci >= 0 and ci < m19_clams.size(): m19_clam_shut[ci] = t + clampf(float(cl[k]), 0.0, 4.0 * M19_CLAM_PEARL_CD)

func _m19_snapshot_extra(snap: Dictionary) -> void:
	var jl := {}
	for c in creatures.values():
		if c.kind == "jellyfish": jl[c.cid] = [c.m19_home, c.m19_t0]
	var cl := {}
	var t := Game.now()
	for ci in m19_clam_shut:
		if float(m19_clam_shut[ci]) > t: cl[ci] = float(m19_clam_shut[ci])
	snap["m19"] = {"jelly": jl, "clams": cl}

func _m19_snapshot_loaded(data: Dictionary) -> void:
	var m: Variant = data.get("m19", {})
	if not (m is Dictionary): return
	var jl: Variant = (m as Dictionary).get("jelly", {})
	if jl is Dictionary:
		for id in jl:
			var c: Creature = creatures.get(int(id))
			var e: Variant = jl[id]
			if c == null or not (e is Array) or (e as Array).size() != 2: continue
			var hv: Variant = e[0]
			if hv is Vector3: c.m19_home = hv
			c.m19_t0 = float(e[1])
			if c.mode != "dead": c._m19_jelly_place()
	var cl: Variant = (m as Dictionary).get("clams", {})
	if cl is Dictionary:
		for ci in cl: m19_clam_shut[int(ci)] = float(cl[ci])

# ------------------------------------------------------------------ jellyfish (server spawns, every peer drifts them)
## How many jellyfish are about: 1 by day, 2.2 from dusk to dawn, much fewer in a storm.
func m19_jelly_mood(t: float) -> float:
	var ph := fposmod(t / DAY_LENGTH + 0.3, 1.0)
	var m := 2.2 if (ph > 0.68 or ph < 0.22) else 1.0
	if storm_level(t) > 0.25: m *= 0.3
	return m

## Server, every 4 s: blooms that drifted away, aged or ran onto the shallows go; new ones come upstream of a
## player with too few around.
func _m19_hazards_server(dt: float) -> void:
	_m19_acc += dt
	if _m19_acc < 4.0: return
	_m19_acc = 0.0
	var t := Game.now()
	var pls: Array = []
	for pl in players_node.get_children():
		if not pl.is_queued_for_deletion(): pls.append((pl as Node3D).global_position)
	var n := 0
	for c in creatures.values():
		if c.kind != "jellyfish" or c.mode == "dead": continue
		var far := not pls.is_empty()
		for pp in pls:
			if (pp as Vector3).distance_to(c.position) < M19_JELLY_FAR: far = false; break
		if far: _m19_far[c.cid] = float(_m19_far.get(c.cid, t))
		else: _m19_far.erase(c.cid)
		if (far and t - float(_m19_far[c.cid]) > M19_JELLY_FAR_S) or t - c.m19_t0 > M19_JELLY_LIFE:
			_m19_far.erase(c.cid)
			creature_remove.rpc(c.cid)
			continue
		if terrain_height(c.position.x, c.position.z) > c.position.y - 1.3 * Creature.m19_jelly_scale(c.cid) - 0.2:
			_m19_jelly_die(c)   # stranded: goes limp and fades
			continue
		n += 1
	if not m19_live: return
	var want := roundi(6.0 * m19_jelly_mood(t))
	for pp in pls:
		if n >= M19_JELLY_MAX: break
		var near := 0
		for c in creatures.values():
			if c.kind == "jellyfish" and c.mode != "dead" and c.position.distance_to(pp) < M19_JELLY_NEAR: near += 1
		if near >= want: continue
		var spot := _m19_bloom_spot(pp)
		if spot == Vector3.INF: continue
		n += m19_spawn_bloom(spot, _rng.randi_range(3, 8 if want > 8 else 5))

## A spot 40 - 90 m upstream of p over water at least 6.5 m deep (the bloom drifts towards p).
func _m19_bloom_spot(p: Vector3) -> Vector3:
	var cur := Structure.CURRENT.normalized()
	var up := Vector3(-cur.x, 0.0, -cur.y)
	var side := Vector3(-up.z, 0.0, up.x)
	for k in 8:
		var q: Vector3 = p + up * _rng.randf_range(40.0, 90.0) + side * _rng.randf_range(-35.0, 35.0)
		if terrain_height(q.x, q.z) < -6.5: return Vector3(q.x, 0.0, q.z)
	return Vector3.INF

## Server: n jellyfish released around `center` now (0.9 - 2.6 m under the surface). Returns how many.
func m19_spawn_bloom(center: Vector3, n: int) -> int:
	var t := Game.now()
	for k in n:
		var home := center + Vector3(_rng.randf_range(-5.0, 5.0), 0.0, _rng.randf_range(-5.0, 5.0))
		home.y = -_rng.randf_range(0.9, 2.6)
		m19_jelly_spawn.rpc(_alloc_id(), home, t)
	return n

@rpc("authority", "reliable", "call_local")
func m19_jelly_spawn(id: int, home: Vector3, t0: float) -> void:
	_add_creature(id, "jellyfish", Creature.m19_jelly_pos(id, home, t0, Game.now()), -1)
	var c: Creature = creatures.get(id)
	if c == null: return
	c.m19_home = home
	c.m19_t0 = t0
	c._m19_jelly_place()

func _m19_jelly_die(c: Creature) -> void:
	c._set_mode("dead")
	_net_flush_modes()
	var id := c.cid
	get_tree().create_timer(8.0).timeout.connect(_m19_remove.bind(id))

func _m19_remove(id: int) -> void:
	if creatures.has(id): creature_remove.rpc(id)

## Client: the jellyfish whose tentacles the body of a player with its feet at `feet` touches (0 = none).
func m19_jelly_touch(feet: Vector3) -> int:
	for c in creatures.values():
		if c.kind != "jellyfish" or c.mode == "dead": continue
		var jp: Vector3 = c.global_position
		if absf(jp.x - feet.x) > 2.5 or absf(jp.z - feet.z) > 2.5: continue
		var s := Creature.m19_jelly_scale(c.cid)
		if jp.y + 0.08 * s < feet.y + 0.05 or jp.y - 1.25 * s > feet.y + 1.6: continue
		if Vector2(jp.x - feet.x, jp.z - feet.z).length() < 0.22 * s + 0.3: return c.cid
	return 0

# ------------------------------------------------------------------ urchins
## Client: the live urchin the body of a player with its feet at `feet` touches ("" = none).
func m19_urchin_touch(feet: Vector3) -> String:
	var isl := island_near(feet)
	if isl == null: return ""
	for rid in m19_urchins.get(isl.idx, []):
		var r: Dictionary = isl.resources.get(rid, {})
		if r.is_empty() or not r["alive"]: continue
		var s := float(r["scale"])
		var cp: Vector3 = isl.position + (r["pos"] as Vector3) + Vector3(0.0, 0.08 * s, 0.0)
		if Creature.m19_body_dist(feet, cp) < 0.32 + 0.14 * s + 0.06: return rid
	return ""

# ------------------------------------------------------------------ lionfish
func _m19_spawn_lionfish() -> void:
	for si in m19_lion_sites.size(): _server_spawn_creature("lionfish", si)

## Server: loot and respawn of the two hazard creatures; false for every other kind.
func _m19_hazard_killed(c: Creature, by_peer: int) -> bool:
	if c.kind == "lionfish":
		give(by_peer, {"lionfish": 1})
		_respawn_queue.append([Game.now() + M19_LION_RESPAWN, "lionfish", c.island_idx])
		return true
	return c.kind == "jellyfish"   # no loot, the next bloom brings others

## Server -> the peer a lionfish stung ("lion"); only while the hazards are live.
func m19_hazard_fx(peer: int, kind: String) -> void:
	if not m19_live: return
	if peer == Game.my_id(): m19_hazard_hit(kind)
	elif _net_connected(peer): m19_hazard_hit.rpc_id(peer, kind)

@rpc("authority", "reliable")
func m19_hazard_hit(kind: String) -> void:
	if not kind in ["lion", "clam"]: return
	var lp = local_player
	if lp == null or not is_instance_valid(lp) or lp.dead: return
	lp.m19_hazard(kind)

# ------------------------------------------------------------------ giant clams
## Where clam ci is in its cycle at time t (0..1): 0 - 0.3 shut, 0.3 - 0.42 opening, 0.42 - 0.88 open (0.8 - 0.88:
## the valves tremble before they close), 0.88 - 1 closing. Each clam has its own period and offset.
func m19_clam_phase(ci: int, t: float) -> float:
	var per := 24.0 + float((ci * 37) % 10)
	return fposmod(t / per + float((ci * 53) % 100) / 100.0, 1.0)

## How far open clam ci is at time t (0 shut .. 1 open); shut while the server keeps it shut.
func m19_clam_open(ci: int, t: float) -> float:
	if t < float(m19_clam_shut.get(ci, 0.0)): return 0.0
	var ph := m19_clam_phase(ci, t)
	if ph < 0.3: return 0.0
	if ph < 0.42: return smoothstep(0.3, 0.42, ph)
	if ph < 0.88: return 1.0
	return 1.0 - smoothstep(0.88, 1.0, ph)

## The trembling just before it closes on its own: reaching in now is asking to be caught.
func m19_clam_late(ci: int, t: float) -> bool:
	var ph := m19_clam_phase(ci, t)
	return ph >= 0.8 and ph < 0.88 and t >= float(m19_clam_shut.get(ci, 0.0))

## Where a caught player is held: at the clam's lip.
func m19_clam_hold_point(ci: int) -> Vector3:
	var c: Dictionary = m19_clams[ci]
	var fwd := Basis(Vector3.UP, float(c["yaw"])) * Vector3(0.0, 0.0, -1.0)
	return (c["pos"] as Vector3) + fwd * 0.75 * float(c["scale"]) + Vector3(0.0, 0.1, 0.0)

## The player's E on a clam.
func m19_clam_use(p, ci: int) -> void:
	if ci < 0 or ci >= m19_clams.size(): return
	if m19_clam_open(ci, Game.now()) < 0.5:
		if hud: hud.notify("Тридакна закрыта: подождите, пока створки раскроются")
		return
	p._fp_action("pick", 0.45)
	rq_m19_clam.rpc_id(1, ci)

## Client -> server: reach into clam ci. It may hold a pearl, be empty or snap shut on the hand (likely when it
## trembles); then it stays shut a while (longest after a pearl).
@rpc("any_peer", "reliable", "call_local")
func rq_m19_clam(ci: int) -> void:
	if not Game.is_server(): return
	var peer := _m18_sender()
	if ci < 0 or ci >= m19_clams.size(): return
	if not _m18_near(peer, m19_clams[ci]["pos"], M19_CLAM_REACH): return
	var t := Game.now()
	if m19_clam_open(ci, t) < 0.5 and m19_clam_open(ci, t - 0.6) < 0.5: return   # (a little slack for the trip here)
	var snap := 0.85 if (m19_clam_late(ci, t) or m19_clam_late(ci, t - 0.6)) else 0.12
	var roll := m19_test_roll if m19_test_roll >= 0.0 else _rng.randf()
	var ev := 0
	var until := t + M19_CLAM_EMPTY_CD
	if roll < snap:
		ev = 2
		until = t + M19_CLAM_HOLD + 10.0
	elif (roll - snap) / (1.0 - snap) < 0.5:
		ev = 1
		until = t + M19_CLAM_PEARL_CD
		m18_award_xp(peer, "foraging", 8.0)   # --- M18 skills: a pearl from a clam
		give(peer, {"pearl": 1})
	m19_clam_set.rpc(ci, until, peer, ev)

## Server -> everyone: clam ci stays shut until `until`; ev: 0 empty, 1 a pearl, 2 snapped on `peer`.
@rpc("authority", "reliable", "call_local")
func m19_clam_set(ci: int, until: float, peer: int, ev: int) -> void:
	if ci < 0 or ci >= m19_clams.size(): return
	m19_clam_shut[ci] = until
	if ev == 2 and not Game.dedicated:
		var c: Dictionary = m19_clams[ci]
		c["ang"] = minf(float(c["ang"]), 0.12)   # it snaps: no slow close
	if peer != Game.my_id() or local_player == null: return
	match ev:
		0:
			if hud: hud.notify("Раковина пуста")
		1:
			if hud: hud.notify("В раковине тридакны жемчужина!")
		2:
			_m19_hold_ci = ci
			_m19_hold_t = M19_CLAM_HOLD
			if local_player.has_method("m19_hazard"): local_player.m19_hazard("clam")
			if hud: hud.notify("Тридакна захлопнулась на руке! Воздух уходит…")

func m19_is_held() -> bool:
	return _m19_hold_t > 0.0

# ------------------------------------------------------------------ client side (not on the dedicated server)
func _m19_hazards_client(dt: float) -> void:
	var t := Game.now()
	if Creature.m19_jelly_mat != null:
		Creature.m19_jelly_mat.set_shader_parameter("glow", clampf(1.0 - _m18_day, 0.0, 1.0))
	# a clam holding the local player: pulled to its lip, losing air
	if _m19_hold_t > 0.0:
		_m19_hold_t -= dt
		var lp = local_player
		if lp == null or not is_instance_valid(lp) or lp.dead or _m19_hold_ci < 0 or _m19_hold_ci >= m19_clams.size():
			_m19_hold_t = 0.0
		else:
			lp.global_position = lp.global_position.lerp(m19_clam_hold_point(_m19_hold_ci), 1.0 - exp(-dt * 6.0))
			lp.velocity = Vector3.ZERO
			lp.oxygen = maxf(lp.oxygen - dt * 7.0, 0.0)
	# the valves: follow the cycle (they snap shut fast), tremble before closing
	var cam := get_viewport().get_camera_3d()
	if cam == null: return
	var cp := cam.global_position
	for ci in m19_clams.size():
		var c: Dictionary = m19_clams[ci]
		var top: Node3D = c["top"]
		if top == null: continue
		if (c["pos"] as Vector3).distance_squared_to(cp) > 4900.0: continue
		var target := m19_clam_open(ci, t) * M19_CLAM_ANGLE
		var ang: float = c["ang"]
		if target < ang and t < float(m19_clam_shut.get(ci, 0.0)): ang = move_toward(ang, target, dt * 5.0)
		else: ang = lerpf(ang, target, 1.0 - exp(-dt * 4.0))
		c["ang"] = ang
		var tr := 0.03 if m19_clam_late(ci, t) else 0.0
		top.rotation.x = ang + sin(t * 41.0 + ci) * tr

# ------------------------------------------------------------------ tests (cloud only)
## Client -> server (test runs only): "bloom" (4 jellyfish next to me), "roll:<0..1>" (the clam roll, -1 random),
## "state"; the server answers with its state (m19_test_reply).
@rpc("any_peer", "reliable")
func rq_m19_test(action: String) -> void:
	if not Game.is_server() or not Game.net_test_hooks: return
	var id := _m18_sender()
	var parts := action.split(":")
	match parts[0]:
		"bloom":
			var pl := players_node.get_node_or_null(str(id)) as Node3D
			if pl: m19_spawn_bloom(pl.global_position + Vector3(5.0, 0.0, 5.0), 4)
		"roll":
			m19_test_roll = float(parts[1]) if parts.size() > 1 else -1.0
	if id != Game.my_id(): m19_test_reply.rpc_id(id, m19_state())

@rpc("authority", "reliable")
func m19_test_reply(d: Dictionary) -> void:
	m19_test_state = d

## The hazard state as this peer sees it: time, jellyfish positions and modes, clam shut times.
func m19_state() -> Dictionary:
	var jl := {}
	for c in creatures.values():
		if c.kind == "jellyfish": jl[c.cid] = [c.position, c.mode]
	return {"t": Game.now(), "jelly": jl, "clams": m19_clam_shut.duplicate(), "urchins": m19_urchins.size(), "clam_n": m19_clams.size()}
# --- end M19 hazards

# --- M19 review -------------------------------------------------------------------------------------------------
## A remote player harvests (rq_harvest) only a resource, wreck crate or cave chest within M19_HARVEST_REACH of its
## body: the client's ray reaches 4 m from the eyes, the rest covers the body height and the net delay. The host's own
## player (peer 1) is not checked. Unknown ids are refused.
const M19_HARVEST_REACH := 9.0
const M19_LION_CLEAR := 2.5         # m around a lionfish's home kept clear of reef decoration
func m19_harvest_reach_ok(peer: int, rid: String) -> bool:
	var at := m19_res_world_pos(rid)
	return at != Vector3.INF and _m18_near(peer, at, M19_HARVEST_REACH)

## World position of a harvestable (island resource "<isl>_<k>", wreck crate "w<i>_<k>", cave chest "c<i>"); INF if none.
func m19_res_world_pos(rid: String) -> Vector3:
	if rid.begins_with("c"):
		var ci := int(rid.substr(1))
		if ci < 0 or ci >= caves.size(): return Vector3.INF
		var cr: Node3D = caves[ci]["crate"]
		return cr.global_position if cr != null and is_instance_valid(cr) else Vector3.INF
	if rid.begins_with("w"):
		var wi := int(rid.substr(1).split("_")[0])
		if wi < 0 or wi >= wrecks.size(): return Vector3.INF
		var wc: Node3D = (wrecks[wi]["crates"] as Dictionary).get(rid, null)
		return wc.global_position if wc != null and is_instance_valid(wc) else Vector3.INF
	var i := int(rid.split("_")[0])
	if i < 0 or i >= islands.size(): return Vector3.INF
	var isl: Island = islands[i]
	if not isl.resources.has(rid): return Vector3.INF
	return isl.position + (isl.resources[rid]["pos"] as Vector3)
# --- end M19 review

# ================================================================== M22 fauna & farm
# --- M22 fauna
## Separate RNG seeded from Game.world_seed so existing islands, resources and pre-M22 creatures are unchanged.
func _m22_spawn_fauna() -> void:
	var r := RandomNumberGenerator.new()
	r.seed = int(Game.world_seed) ^ 0x22FA1A
	# 2 dolphin pods (3 dolphins each) in open sea around the archipelago
	for pod in 2:
		var ang := r.randf() * TAU
		var dist := r.randf_range(55.0, 115.0)
		var base := Vector3(cos(ang) * dist, -0.8, sin(ang) * dist)
		for k in 3:
			var p := base + Vector3(r.randf_range(-8.0, 8.0), 0.0, r.randf_range(-8.0, 8.0))
			if terrain_height(p.x, p.z) > -5.0:
				p = base + Vector3(cos(ang) * 45.0, 0.0, sin(ang) * 45.0)
			creature_spawn.rpc(_alloc_id(), "dolphin", p, pod)
	# 2 distant humpback whales cruising deep open water
	for w in 2:
		var wp := Vector3.ZERO
		for _t in 30:
			var a := r.randf() * TAU
			var dist := r.randf_range(160.0, 260.0)
			wp = Vector3(cos(a) * dist, -2.0, sin(a) * dist)
			if terrain_height(wp.x, wp.z) < -14.0: break
		creature_spawn.rpc(_alloc_id(), "whale", wp, -1)
	# Palm coconut crabs on beach/jungle islands (up to 8) + tropical island birds (up to 12)
	var crabs_n := 0
	var birds_n := 0
	for i in islands.size():
		var isl: Island = islands[i]
		if isl.spawn_points.is_empty(): continue
		if isl.biome in ["beach", "jungle"] and crabs_n < 8:
			var sp: Vector3 = isl.position + isl.spawn_points[r.randi() % isl.spawn_points.size()]
			creature_spawn.rpc(_alloc_id(), "coconut_crab", sp, i)
			crabs_n += 1
		if isl.biome in ["beach", "jungle", "mangrove"] and birds_n < 12:
			for _b in 2:
				if birds_n >= 12: break
				var bp: Vector3 = isl.position + isl.spawn_points[r.randi() % isl.spawn_points.size()]
				creature_spawn.rpc(_alloc_id(), "tropibird", bp, i)
				birds_n += 1

## Client -> Server: feed (tame) or milk a goat. Validates peer, distance and cooldown.
@rpc("any_peer", "reliable", "call_local")
func rq_m22_goat(cid: int, act: String) -> void:
	if not Game.is_server(): return
	var sender := multiplayer.get_remote_sender_id()
	if sender == 0: sender = 1
	var c: Creature = creatures.get(cid)
	if c == null or c.kind != "goat" or c.mode == "dead": return
	if not _m18_near(sender, c.global_position, 5.5): return
	if act == "feed":
		if c.m22_tame < 3:
			c.m22_tame = mini(c.m22_tame + 1, 3)
			m22_goat_state.rpc(cid, c.m22_tame, c.m22_milk_t)
			if c.m22_tame >= 3:
				notify_all.rpc("%s приручил козу! Теперь её можно доить." % Game.player_label(sender))
	elif act == "milk":
		if c.m22_tame < 3: return
		var now := Game.now()
		if now < c.m22_milk_t: return
		c.m22_milk_t = now + Creature.M22_MILK_CD
		m22_goat_state.rpc(cid, c.m22_tame, c.m22_milk_t)
		give(sender, {"milk": 1})

@rpc("authority", "reliable", "call_local")
func m22_goat_state(cid: int, tame: int, milk_t: float) -> void:
	var c: Creature = creatures.get(cid)
	if c != null:
		c.m22_tame = clampi(tame, 0, 3)
		c.m22_milk_t = milk_t

func _m22_snapshot_extra(snap: Dictionary) -> void:
	var gs := {}
	for c in creatures.values():
		if c.kind == "goat" and c.m22_tame > 0:
			gs[c.cid] = [c.m22_tame, c.m22_milk_t]
	if not gs.is_empty(): snap["m22_goats"] = gs

func _m22_snapshot_loaded(data: Dictionary) -> void:
	var gs = data.get("m22_goats", {})
	if not (gs is Dictionary): return
	for k in gs:
		var cid := int(k)
		var arr: Array = gs[k]
		if arr.size() >= 2:
			m22_goat_state(cid, int(arr[0]), float(arr[1]))

func _m22_save(data: Dictionary) -> void:
	var out := []
	var now := Game.now()
	for c in creatures.values():
		if c.kind == "goat" and c.m22_tame > 0 and c.mode != "dead":
			out.append({"isl": c.island_idx, "tame": c.m22_tame, "cd": maxf(0.0, c.m22_milk_t - now)})
	if not out.is_empty(): data["m22_goats"] = out

func _m22_load(data: Dictionary) -> void:
	var raw = data.get("m22_goats", [])
	if not (raw is Array) or (raw as Array).is_empty(): return
	var used := {}
	var now := Game.now()
	for e in raw:
		if not (e is Dictionary): continue
		var isl := int(e.get("isl", -1))
		for c in creatures.values():
			if c.kind == "goat" and c.island_idx == isl and not used.has(c.cid):
				used[c.cid] = true
				c.m22_tame = clampi(int(e.get("tame", 0)), 0, 3)
				c.m22_milk_t = now + float(e.get("cd", 0.0))
				break
# --- end M22 fauna

# ================================================================== M23 biomes, fresh water & live weather
# --- M23 biomes & weather
var m23_atolls: Array = []          # [{"pos": Vector3, "rad": float}]
var m23_kelp_forests: Array = []    # [{"pos": Vector3, "rad": float}]
var m23_springs: Array = []         # [{"pos": Vector3, "isl": int, "node": Node3D}]
var m23_land_caves: Array = []      # [{"pos": Vector3, "isl": int, "node": Node3D}]
var m23_nodes := {}                 # id -> {"node": StaticBody3D, "pos": Vector3, "kind": "kelp" | "cave_ore"}
var m23_regrow := {}                # id -> Game.now() timestamp when node reappears
var m23_weather := "clear"          # "clear", "fog", "monsoon", "storm"
var m23_weather_override := ""      # optional override for tests / screenshots
var m23_spout_active := false
var m23_spout_pos := Vector3.ZERO
var _m23_spout_dir := Vector2(1.0, 0.0)
var _m23_spout_left := 0.0
var _m23_spout_cd := 45.0
var _m23_spout_send := 0.0
var _m23_spout_wear := 0.0
var _m23_storm_wear_acc := 0.0
var _m23_spout_node: Node3D = null
var _m23_root: Node3D = null

func m23_weather_at(t: float) -> String:
	if m23_weather_override != "": return m23_weather_override
	var sl := storm_level(t)
	if sl > 0.72: return "storm"
	if sl > 0.18: return "monsoon"   # steady tropical monsoon rain aligned with storm_level front
	var seg := floori(maxf(t, 0.0) / 300.0)
	if seg >= 2:
		var h := fposmod(sin(float(seg) * 31.713 + float(Game.world_seed) * 0.61) * 43758.5453, 1.0)
		var tod := fposmod(t, DAY_LENGTH) / DAY_LENGTH
		if h > 0.76 and (tod < 0.22 or tod > 0.68): return "fog"   # coastal fog outside bright midday
	return "clear"

func m23_weather_label() -> String:
	if m23_spout_active: return "Смерч!"
	match m23_weather:
		"fog": return "Туман"
		"monsoon": return "Сезон дождей"
		"storm": return "Шторм"
		_: return "Ясно"

func m23_in_land_cave(p: Vector3) -> bool:
	for cv in m23_land_caves:
		var cp: Vector3 = cv["pos"]
		if Vector2(p.x - cp.x, p.z - cp.z).length() < 4.5 and absf(p.y - cp.y) < 4.5:
			return true
	return false

## Separate RNG seeded from seed_ ^ 0x23B10E so existing 24 islands, wrecks, caves and resources are untouched.
func _m23_generate(seed_: int) -> void:
	if _m23_root != null and is_instance_valid(_m23_root): _m23_root.queue_free()
	_m23_root = Node3D.new(); _m23_root.name = "M23World"; add_child(_m23_root)
	m23_atolls.clear(); m23_kelp_forests.clear(); m23_springs.clear(); m23_land_caves.clear()
	m23_nodes.clear(); m23_regrow.clear()
	var r := RandomNumberGenerator.new()
	r.seed = int(seed_) ^ 0x23B10E

	# 1. Two ring atolls with calm turquoise lagoons in open sea (>= 140 m from origin and existing islands)
	var sand_mat: StandardMaterial3D = null
	if not Game.dedicated:
		sand_mat = StandardMaterial3D.new()
		sand_mat.albedo_color = Color(0.93, 0.87, 0.71)
		sand_mat.roughness = 0.88
	var palm_m := Game.model_mesh("palm0")
	var tries := 0
	while m23_atolls.size() < 2 and tries < 200:
		tries += 1
		var ang := r.randf() * TAU
		var dist := r.randf_range(260.0, 720.0)
		var pos := Vector3(cos(ang) * dist, 0.0, sin(ang) * dist)
		var ok := true
		for isl in islands:
			if Vector2(pos.x - isl.position.x, pos.z - isl.position.z).length() < isl.radius + 95.0:
				ok = false; break
		for a2 in m23_atolls:
			if pos.distance_to(a2["pos"]) < 200.0: ok = false; break
		if not ok: continue
		var rad := 26.0
		var ring_n := Node3D.new(); ring_n.position = pos; _m23_root.add_child(ring_n)
		for k in 10:
			if k == 0: continue   # boat channel opening into the lagoon
			var ka := float(k) * TAU / 10.0
			var sp := Vector3(cos(ka) * rad, 0.0, sin(ka) * rad)
			var sb := StaticBody3D.new(); sb.position = sp; ring_n.add_child(sb)
			var cs := CollisionShape3D.new(); var cyl := CylinderShape3D.new()
			cyl.radius = 7.2; cyl.height = 2.4; cs.shape = cyl; cs.position.y = -0.35; sb.add_child(cs)
			if not Game.dedicated:
				var mi := MeshInstance3D.new()
				var cm := CylinderMesh.new()
				cm.top_radius = 6.5; cm.bottom_radius = 9.5; cm.height = 2.6; cm.radial_segments = 14
				mi.mesh = cm; mi.material_override = sand_mat; mi.position.y = -0.45
				mi.visibility_range_end = 900.0; sb.add_child(mi)
				if k % 2 == 1 and palm_m != null:
					var pm := MeshInstance3D.new(); pm.mesh = palm_m
					pm.position = Vector3(r.randf_range(-1.8, 1.8), 0.78, r.randf_range(-1.8, 1.8))
					pm.rotation.y = r.randf() * TAU; pm.visibility_range_end = 650.0
					sb.add_child(pm)
		m23_atolls.append({"pos": pos, "rad": rad})

	# 2. Four giant kelp forests (MultiMesh visual + 4 harvestable kelp clusters per forest)
	var kelp_m := Game.model_mesh("kelp_giant")
	for fi in 4:
		if fi + 1 >= islands.size(): break
		var isl: Island = islands[(fi * 3 + 1) % islands.size()]
		var fpos := Vector3.ZERO
		var found := false
		for _t in 50:
			var a := r.randf() * TAU
			var d := isl.radius * r.randf_range(1.08, 1.75) + 3.0
			var p := isl.position + Vector3(cos(a) * d, 0.0, sin(a) * d)
			var gh := terrain_height(p.x, p.z)
			if gh < -3.5 and gh > -20.0:
				fpos = Vector3(p.x, gh, p.z); found = true; break
		if not found: continue
		m23_kelp_forests.append({"pos": fpos, "rad": 16.0})
		if not Game.dedicated and kelp_m != null:
			var mmi := MultiMeshInstance3D.new()
			var mm := MultiMesh.new()
			mm.transform_format = MultiMesh.TRANSFORM_3D
			mm.mesh = kelp_m; mm.instance_count = 28
			for j in 28:
				var a := r.randf() * TAU
				var dd := sqrt(r.randf()) * 14.0
				var wx := fpos.x + cos(a) * dd; var wz := fpos.z + sin(a) * dd
				var wy := terrain_height(wx, wz)
				var sc := r.randf_range(0.75, 1.25)
				var b := Basis(Vector3.UP, r.randf() * TAU).scaled(Vector3.ONE * sc)
				mm.set_instance_transform(j, Transform3D(b, Vector3(wx - fpos.x, wy - fpos.y, wz - fpos.z)))
			mmi.multimesh = mm; mmi.position = fpos; mmi.visibility_range_end = 140.0
			_m23_root.add_child(mmi)
		for k in 4:
			var a := float(k) * TAU / 4.0 + r.randf_range(-0.3, 0.3)
			var wx := fpos.x + cos(a) * 5.5; var wz := fpos.z + sin(a) * 5.5
			var wy := terrain_height(wx, wz)
			var kid := "m23k_%d_%d" % [fi, k]
			var kb := StaticBody3D.new(); kb.position = Vector3(wx, wy, wz)
			kb.set_meta("m23_kelp", kid)
			var cs := CollisionShape3D.new(); var bx := BoxShape3D.new(); bx.size = Vector3(1.1, 3.6, 1.1)
			cs.shape = bx; cs.position.y = 1.8; kb.add_child(cs)
			if not Game.dedicated and kelp_m != null:
				var mi := MeshInstance3D.new(); mi.mesh = kelp_m; mi.scale = Vector3.ONE * 0.72
				mi.visibility_range_end = 120.0; kb.add_child(mi)
			_m23_root.add_child(kb)
			m23_nodes[kid] = {"node": kb, "pos": Vector3(wx, wy + 1.5, wz), "kind": "kelp"}

	# 3. Four freshwater springs / waterfalls on islands (endless drinking & cup_fresh refill)
	var spr_m := Game.model_mesh("spring_pool")
	for i in islands.size():
		if m23_springs.size() >= 4: break
		var isl: Island = islands[i]
		if not (isl.biome in ["jungle", "rocky", "beach"]) or isl.spawn_points.is_empty(): continue
		var sp: Vector3 = isl.position + isl.spawn_points[r.randi() % isl.spawn_points.size()]
		sp.y = isl.height_world(sp.x, sp.z) - 0.15
		var sid_i := m23_springs.size()
		var sb := StaticBody3D.new(); sb.position = sp; sb.rotation.y = r.randf() * TAU
		sb.set_meta("m23_spring", sid_i)
		var cs := CollisionShape3D.new(); var bx := BoxShape3D.new(); bx.size = Vector3(3.0, 2.2, 3.0)
		cs.shape = bx; cs.position.y = 1.0; sb.add_child(cs)
		if not Game.dedicated and spr_m != null:
			var mi := MeshInstance3D.new(); mi.mesh = spr_m; mi.visibility_range_end = 350.0; sb.add_child(mi)
			var gp := GPUParticles3D.new(); gp.amount = 24; gp.lifetime = 0.85
			gp.position = Vector3(0, 1.55, 0.85)
			var pm := ParticleProcessMaterial.new()
			pm.direction = Vector3(0, -1, 0.25); pm.spread = 14.0
			pm.initial_velocity_min = 1.2; pm.initial_velocity_max = 2.4; pm.gravity = Vector3(0, -4.5, 0)
			gp.process_material = pm
			var q := QuadMesh.new(); q.size = Vector2(0.18, 0.18)
			var qm := StandardMaterial3D.new(); qm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
			qm.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED; qm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
			qm.albedo_color = Color(0.85, 0.96, 1.0, 0.6); q.material = qm; gp.draw_pass_1 = q
			sb.add_child(gp)
		_m23_root.add_child(sb)
		m23_springs.append({"pos": sp, "isl": i, "node": sb})

	# 4. Four rocky land caves on rocky/volcanic/jungle islands (weather shelter + ore/salt veins inside)
	var lc_m := Game.model_mesh("land_cave")
	var ore_m := Game.model_mesh("ore")
	for i in range(islands.size() - 1, -1, -1):
		if m23_land_caves.size() >= 4: break
		var isl: Island = islands[i]
		if not (isl.biome in ["rocky", "volcanic", "jungle"]) or isl.spawn_points.is_empty(): continue
		var cp: Vector3 = isl.position + isl.spawn_points[r.randi() % isl.spawn_points.size()]
		cp.y = isl.height_world(cp.x, cp.z) - 0.2
		var cb := StaticBody3D.new(); cb.position = cp; cb.rotation.y = r.randf() * TAU
		if not Game.dedicated and lc_m != null:
			var mi := MeshInstance3D.new(); mi.mesh = lc_m; mi.visibility_range_end = 420.0; cb.add_child(mi)
		_m23_root.add_child(cb)
		var cidx := m23_land_caves.size()
		m23_land_caves.append({"pos": cp, "isl": i, "node": cb})
		for oi in 2:
			var oid := "m23o_%d_%d" % [cidx, oi]
			var op := cp + Vector3(-1.1 + float(oi) * 2.2, 0.35, -0.8)
			var ob := StaticBody3D.new(); ob.position = op; ob.set_meta("m23_cave_ore", oid)
			var ocs := CollisionShape3D.new(); var obx := BoxShape3D.new(); obx.size = Vector3(0.85, 0.85, 0.85)
			ocs.shape = obx; ob.add_child(ocs)
			if not Game.dedicated and ore_m != null:
				var omi := MeshInstance3D.new(); omi.mesh = ore_m; omi.scale = Vector3.ONE * 1.4
				omi.visibility_range_end = 140.0; ob.add_child(omi)
			_m23_root.add_child(ob)
			m23_nodes[oid] = {"node": ob, "pos": op, "kind": "cave_ore"}

func _m23_set_node(id: String, on: bool) -> void:
	if not m23_nodes.has(id): return
	var n: StaticBody3D = m23_nodes[id]["node"]
	if n == null or not is_instance_valid(n): return
	n.visible = on
	for c in n.get_children():
		if c is CollisionShape3D: (c as CollisionShape3D).disabled = not on

@rpc("authority", "reliable", "call_local")
func m23_node_set(id: String, on: bool) -> void:
	_m23_set_node(id, on)

## Client -> Server: harvest giant kelp leaf or cave ore/salt vein (checks reach <= 8 m).
@rpc("any_peer", "reliable", "call_local")
func rq_m23_harvest(id: String) -> void:
	if not Game.is_server(): return
	var sender := multiplayer.get_remote_sender_id()
	if sender == 0: sender = 1
	if not m23_nodes.has(id) or m23_regrow.has(id): return
	var entry: Dictionary = m23_nodes[id]
	if not _m18_near(sender, entry["pos"], 8.5): return
	m23_regrow[id] = Game.now() + 180.0
	m23_node_set.rpc(id, false)
	if str(entry["kind"]) == "kelp":
		give(sender, {"kelp_leaf": _rng.randi_range(2, 3)})
	else:
		give(sender, {"iron_ore": 2, "salt": 2, "stone": 1})

## Client -> Server: fill cup at a freshwater spring (checks reach <= 6.5 m).
@rpc("any_peer", "reliable", "call_local")
func rq_m23_spring(sid_i: int, fill_cup: bool) -> void:
	if not Game.is_server(): return
	var sender := multiplayer.get_remote_sender_id()
	if sender == 0: sender = 1
	if sid_i < 0 or sid_i >= m23_springs.size(): return
	if not _m18_near(sender, m23_springs[sid_i]["pos"], 6.5): return
	if fill_cup:
		give(sender, {"cup_fresh": 1})

## Server: trigger a waterspout at a given open-sea position (also callable from autotests).
func m23_spawn_spout(pos: Vector3, dur := 42.0) -> void:
	if not Game.is_server(): return
	m23_spout_active = true
	m23_spout_pos = Vector3(pos.x, 0.0, pos.z)
	_m23_spout_dir = wind_dir().normalized()
	_m23_spout_left = dur
	m23_spout_sync.rpc(true, m23_spout_pos)
	notify_all.rpc("На горизонте поднялся водяной смерч! Держитесь подальше на плоту")

@rpc("authority", "reliable", "call_local")
func m23_spout_sync(active: bool, pos: Vector3) -> void:
	m23_spout_active = active
	m23_spout_pos = pos
	if not active and _m23_spout_node != null and is_instance_valid(_m23_spout_node):
		_m23_spout_node.visible = false

## Server: regrow M23 kelp/ore nodes, manage waterspout motion/raft pull, and apply severe storm wear.
func _m23_server_tick(dt: float) -> void:
	var t := Game.now()
	for id in m23_regrow.keys():
		if t >= float(m23_regrow[id]):
			m23_regrow.erase(id)
			m23_node_set.rpc(id, true)
	# Waterspout lifecycle during strong storms
	_m23_spout_cd -= dt
	if not m23_spout_active and storm > 0.72 and _m23_spout_cd <= 0.0:
		var raft := nearest_raft(Vector3.ZERO)
		var base := raft.global_position if raft else Vector3.ZERO
		var a := _rng.randf() * TAU
		var sp := base + Vector3(cos(a) * 75.0, 0.0, sin(a) * 75.0)
		if terrain_height(sp.x, sp.z) < -5.0:
			m23_spawn_spout(sp, 40.0)
	if m23_spout_active:
		_m23_spout_left -= dt
		m23_spout_pos += Vector3(_m23_spout_dir.x, 0.0, _m23_spout_dir.y) * 3.8 * dt
		_m23_spout_send += dt
		if _m23_spout_send >= 0.45:
			_m23_spout_send = 0.0
			m23_spout_sync.rpc(true, m23_spout_pos)
		_m23_spout_wear += dt
		for s in structures.values():
			if not is_instance_valid(s) or s.is_land or s.m18_is_canoe(): continue
			var diff := Vector2(m23_spout_pos.x - s.global_position.x, m23_spout_pos.z - s.global_position.z)
			var dist := diff.length()
			if dist < 26.0 and dist > 0.5:
				s.vel += diff.normalized() * (1.0 - dist / 26.0) * 1.4 * dt
				if dist < 14.0 and _m23_spout_wear >= 4.0:
					_m23_spout_wear = 0.0
					_m23_wear_raft_edge(s, 8.0, "Водяной смерч повредил край плота!")
		if _m23_spout_left <= 0.0 or storm < 0.25:
			m23_spout_active = false
			_m23_spout_cd = 140.0
			m23_spout_sync.rpc(false, m23_spout_pos)
	# Storm wear on unreinforced rafts during severe storms (floor at 25 HP so rafts never sink outright)
	if storm > 0.78:
		_m23_storm_wear_acc += dt
		if _m23_storm_wear_acc >= 18.0:
			_m23_storm_wear_acc = 0.0
			m23_apply_storm_wear()
	else:
		_m23_storm_wear_acc = 0.0

func m23_apply_storm_wear() -> int:
	if not Game.is_server(): return 0
	var hit_n := 0
	for s in structures.values():
		if not is_instance_valid(s) or s.is_land or s.m18_is_canoe(): continue
		if _m23_raft_reinforced(s): continue
		if _m23_wear_raft_edge(s, 6.0, "Шторм треплет плот! Почините молотком или поставьте дощатый корпус/аутригер"):
			hit_n += 1
	return hit_n

func _m23_raft_reinforced(s: Structure) -> bool:
	var has_out := false
	var plain_f := 0
	for pc in s.pieces.values():
		var k: String = str(pc["kind"])
		if k == "outrigger": has_out = true
		if k == "foundation": plain_f += 1
	return has_out or plain_f == 0

func _m23_wear_raft_edge(s: Structure, dmg: float, msg: String) -> bool:
	var cands := []
	for k in s.pieces:
		var pc: Dictionary = s.pieces[k]
		if str(pc["kind"]) == "foundation" and float(pc["hp"]) > 25.0:
			cands.append(k)
	if cands.is_empty(): return false
	var pick: String = cands[_rng.randi() % cands.size()]
	var new_hp := maxf(25.0, float(s.pieces[pick]["hp"]) - dmg)
	s.pieces[pick]["hp"] = new_hp
	piece_hurt.rpc(s.sid, pick, new_hp)
	notify_all.rpc(msg)
	return true

## Client cosmetic: spin waterspout funnel mesh on the ocean surface.
func _m23_client_tick(dt: float) -> void:
	if not m23_spout_active:
		if _m23_spout_node != null and is_instance_valid(_m23_spout_node): _m23_spout_node.visible = false
		return
	if _m23_spout_node == null or not is_instance_valid(_m23_spout_node):
		_m23_spout_node = Node3D.new(); _m23_spout_node.name = "Waterspout"
		var mi := MeshInstance3D.new(); mi.mesh = Game.model_mesh("waterspout")
		var sm := StandardMaterial3D.new()
		sm.albedo_color = Color(0.70, 0.78, 0.84, 0.52)
		sm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		sm.cull_mode = BaseMaterial3D.CULL_DISABLED
		sm.roughness = 0.65
		mi.material_override = sm
		mi.visibility_range_end = 900.0
		_m23_spout_node.add_child(mi)
		add_child(_m23_spout_node)
	_m23_spout_node.visible = true
	var wy := Waves.height(m23_spout_pos.x, m23_spout_pos.z, Game.now()) - 0.5
	_m23_spout_node.global_position = Vector3(m23_spout_pos.x, wy, m23_spout_pos.z)
	_m23_spout_node.rotation.y += dt * 2.6

func _m23_snapshot_extra(snap: Dictionary) -> void:
	var m23 := {}
	if not m23_regrow.is_empty(): m23["off"] = m23_regrow.keys()
	if m23_spout_active: m23["spout"] = [m23_spout_pos.x, m23_spout_pos.z]
	if not m23.is_empty(): snap["m23"] = m23

func _m23_snapshot_loaded(data: Dictionary) -> void:
	var m23 = data.get("m23", {})
	if not (m23 is Dictionary): return
	for id in m23.get("off", []):
		_m23_set_node(str(id), false)
	if m23.has("spout"):
		var sp: Array = m23["spout"]
		if sp.size() >= 2: m23_spout_sync(true, Vector3(float(sp[0]), 0.0, float(sp[1])))

func _m23_save(data: Dictionary) -> void:
	if m23_regrow.is_empty(): return
	var out := {}
	var now := Game.now()
	for id in m23_regrow:
		var left := float(m23_regrow[id]) - now
		if left > 1.0: out[id] = left
	if not out.is_empty(): data["m23_regrow"] = out

func _m23_load(data: Dictionary) -> void:
	var raw = data.get("m23_regrow", {})
	if not (raw is Dictionary): return
	var now := Game.now()
	for id in raw:
		var sid := str(id)
		m23_regrow[sid] = now + float(raw[id])
		_m23_set_node(sid, false)
# --- end M23 biomes & weather

# ================================================================== M24 base comfort & paint
# --- M24 base comfort
## Client -> Server: paint any building piece in one of 6 tropical colors (saved in piece data["paint"]).
@rpc("any_peer", "reliable", "call_local")
func rq_m24_paint(sid: int, k: String, paint_idx: int) -> void:
	if not Game.is_server(): return
	var sender := multiplayer.get_remote_sender_id()
	if sender == 0: sender = 1
	var s: Structure = structures.get(sid)
	if s == null or not s.pieces.has(k): return
	if not _m18_near(sender, s.nearest_cell_world(k), 7.5): return
	var pc: Dictionary = s.pieces[k]
	var data: Dictionary = pc["data"].duplicate(true)
	data["paint"] = clampi(paint_idx, 0, Structure.M24_PAINTS.size() - 1)
	piece_set.rpc(sid, k, pc["kind"], pc["rot"], pc["hp"], data)
# --- end M24 base comfort
