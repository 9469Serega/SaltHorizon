class_name Creature
extends Node3D
## Shark or boar. The server runs the AI; clients interpolate broadcast states.
## M17 apex predators (crocodile, grouper, octopus): see the "M17 apex" block at the end.

var cid := 0
var kind := "shark"
var hp := 200.0
var max_hp := 200.0
var mode := "circle"
var island_idx := -1

# server AI
var home_sid := 0
var target_peer := 0
var target_key := ""
var attack_cd := 40.0
var bite_cd := 0.0
var bites := 0
var mode_t := 0.0
var orbit_a := 0.0
var wander_target := Vector3.ZERO
var speed := 0.0
var rest_t := 0.0          # standing still (grazing / resting) after reaching a wander target

# client interpolation
var _tpos := Vector3.ZERO
var _tyaw := 0.0
var _last_pos := Vector3.ZERO
var model: Node3D
var legs := []
var _swim_mi: MeshInstance3D = null

# ------------------------------------------------------------------ cosmetic animation state
# Everything here is client-side only (host and clients, never the dedicated server) and is
# derived from replicated state: the rendered (interpolated) position and yaw, mode and hp.
const ANIM_DIST := 90.0                       # full animation only within this camera distance
const TROT_OFF = [0.0, 0.5, 0.5, 0.0]         # fl fr bl br: diagonal pairs move together
const GALLOP_OFF = [0.0, 0.12, 0.58, 0.46]    # transverse gallop: hind pair, then front pair
const DEAD_LEG = [0.35, 0.2, -0.3, -0.15]     # stiff splayed legs when lying dead
const FLINCH_TIME := 0.45
const BOAR_NECK_Y := 0.25                     # boar head pivot offset from the head origin (up, back)
const BOAR_NECK_Z := 0.07
const BOAR_GRAZE_PITCH := -0.74               # head bow while rooting
const BOAR_GRAZE_DROP := Vector3(0.0, -0.05, -0.06)
static var _cam_frame := -1
static var _cam_pos := Vector3.ZERO
static var _cam_ok := false

var _t := 0.0             # free-running animation time
var _anim_acc := 0.0      # time since the last animation update (far creatures update every 8th frame)
var _spd := 0.0           # smoothed horizontal speed from position deltas (m/s)
var _vy := 0.0            # smoothed vertical speed
var _yaw_rate := 0.0      # smoothed turn rate (rad/s), + = turning left
var _last_yaw := 0.0
var _last_mode := ""
var _last_hp := 0.0
var _gait := 0.0          # gait cycle phase (rad)
var _flinch_t := -1.0     # seconds since the last hit, -1 = none
var _dead_t := -1.0       # seconds since death, -1 = alive
var _side := 1.0          # side to fall / roll towards (crab: which side it walks)
var _act := 0             # idle action: 0 none, 1 graze (crab: claw raise), 2 look around
var _act_left := 1.0
var _graze := 0.0
var _look := 0.0
var _look_to := 0.0
var _charge := 0.0        # boar charge / snake strike pose blend
var _swim_amt := 0.0      # eased swim intensity sent to the swim shader
var _swim_rate := 1.0     # eased stroke cadence multiplier
var _swim_clock := 0.0    # CPU-driven stroke clock (rad), shader uniform "clock"
var _swim_freq := 1.0
var _swim_ph := 0.0
var _clk_on := false
var _head: Node3D = null
var _tail: Node3D = null
var _head_rest := Vector3.ZERO
var _neck := Vector3.ZERO  # head pivot offset from the head origin, inside the body (hides the joint)
var _leg_rest := []

func setup(id: int, k: String, p: Vector3) -> void:
	cid = id; kind = k
	name = "C%d" % id
	position = p; _tpos = p; _last_pos = p
	max_hp = {"shark": 200.0, "boar": 70.0, "eel": 60.0, "crab": 8.0, "ray": 40.0, "turtle": 60.0, "barracuda": 45.0, "hammerhead": 260.0, "goat": 45.0, "snake": 20.0,
		"crocodile": 240.0, "grouper": 130.0, "octopus": 150.0,   # --- M17 apex
		"jellyfish": 4.0, "lionfish": 14.0,   # --- M19 hazards
		"dolphin": 120.0, "whale": 900.0, "coconut_crab": 40.0, "tropibird": 15.0}[kind]   # --- M22 fauna
	hp = max_hp

func _ready() -> void:
	if kind == "jellyfish":   # --- M19 hazards: a translucent drifter with its own shader
		_m19_jelly_model()
	elif kind in ["shark", "eel", "crab", "ray", "turtle", "barracuda", "hammerhead", "snake", "grouper", "octopus", "lionfish", "dolphin", "whale", "coconut_crab"]:   # --- M22 fauna
		model = Node3D.new()
		var mi := MeshInstance3D.new()
		mi.mesh = Game.model_mesh(kind)
		model.add_child(mi)
		add_child(model)
		if Game.SWIM_KINDS.has(kind):
			Game.apply_swim(mi, kind)
			var cfg: Array = Game.SWIM_KINDS[kind]
			_swim_freq = float(cfg[2])
			_swim_ph = randf() * 10.0
			mi.set_instance_shader_parameter("phase", _swim_ph)
			if kind == "turtle": mi.set_instance_shader_parameter("flap_in", 0.42)   # rigid shell, flippers stroke
			_swim_mi = mi
		if kind == "lionfish": model.scale = Vector3.ONE * M19_LION_SCALE   # --- M19 hazards
		if kind == "whale" and not Game.dedicated: _m22_make_spout()   # --- M22 fauna: whale blowhole spray
	else:
		model = Game.model_instance(kind)
		add_child(model)
		for n in ["leg_fl", "leg_fr", "leg_bl", "leg_br"]:
			var l = model.find_child(n, true, false)
			if l:
				legs.append(l)
				_leg_rest.append((l as Node3D).position)
		_head = model.find_child("head", true, false) as Node3D
		if _head:
			_head_rest = _head.position + Vector3(0.0, 0.0, 0.03)   # tuck the head into the shoulders a bit
			# boar: hinge at the top of the neck, just under the front of the mane, so a bowed head
			# stays tucked under the crest instead of leaving the bristles standing up as a bare arc
			_neck = Vector3(0.0, BOAR_NECK_Y, BOAR_NECK_Z) if kind == "boar" else Vector3(0.0, -0.04, 0.12)
			if kind == "boar" and not Game.dedicated: _add_neck_plug()
		_tail = model.find_child("tail", true, false) as Node3D
		if kind == "crocodile": _croc_setup()   # --- M17 apex
		if kind == "tropibird":   # --- M22 fauna: cache bird wings for flapping
			_m22_wing_l = model.find_child("wing_l", true, false) as Node3D
			_m22_wing_r = model.find_child("wing_r", true, false) as Node3D
	_last_mode = mode
	_last_hp = hp
	_last_yaw = rotation.y
	_call_t = randf_range(2.0, 12.0)
	_side = 1.0 if randf() < 0.5 else -1.0
	_act_left = randf_range(0.5, 3.0)
	var area := Area3D.new()
	area.collision_layer = 8
	area.collision_mask = 0
	area.monitoring = false
	area.set_meta("creature_id", cid)
	var cs := CollisionShape3D.new()
	var b := BoxShape3D.new()
	if kind == "shark":
		b.size = Vector3(1.0, 1.0, 3.2)
	elif kind == "eel":
		b.size = Vector3(0.5, 0.5, 2.0)
	elif kind == "crab":
		b.size = Vector3(0.6, 0.4, 0.6); cs.position = Vector3(0, 0.15, 0)
	elif kind == "ray":
		b.size = Vector3(1.4, 0.4, 1.4)
	elif kind == "snake":
		b.size = Vector3(0.8, 0.4, 0.8); cs.position = Vector3(0, 0.15, 0)
	elif kind == "turtle":
		b.size = Vector3(1.2, 0.5, 1.2)
	elif kind == "barracuda":
		b.size = Vector3(0.4, 0.4, 1.4)
	elif kind == "hammerhead":
		b.size = Vector3(1.4, 1.1, 3.8)
	elif kind == "crocodile":   # --- M17 apex
		b.size = Vector3(0.95, 0.6, 3.7); cs.position = Vector3(0, 0.3, -0.15)
	elif kind == "grouper":
		b.size = Vector3(0.75, 0.95, 2.1)
	elif kind == "octopus":     # the mantle and the arm crown (the player held in its arms looks down at it)
		b.size = Vector3(2.2, 1.2, 2.2); cs.position = Vector3(0, 0.55, 0)
	elif kind == "jellyfish":   # --- M19 hazards: the bell and the curtain of tentacles under it
		var js := m19_jelly_scale(cid)
		b.size = Vector3(0.5, 1.3, 0.5) * js; cs.position = Vector3(0, -0.55 * js, 0)
	elif kind == "lionfish":    # --- M19 hazards: body and the fan of spines
		b.size = Vector3(0.36, 0.42, 0.55)
	elif kind == "dolphin":     # --- M22 fauna
		b.size = Vector3(0.8, 0.75, 2.5)
	elif kind == "whale":
		b.size = Vector3(3.4, 2.8, 12.2)
	elif kind == "coconut_crab":
		b.size = Vector3(0.85, 0.50, 0.85); cs.position = Vector3(0, 0.22, 0)
	elif kind == "tropibird":
		b.size = Vector3(0.55, 0.45, 0.55); cs.position = Vector3(0, 0.22, 0)
	else:
		b.size = Vector3(0.8, 1.0, 1.6); cs.position = Vector3(0, 0.6, 0)
	cs.shape = b
	area.add_child(cs)
	add_child(area)

func _process(dt: float) -> void:
	if not Game.is_server():
		_net_apply(dt)   # --- M17 net: interpolation buffer of the server's motion
		if kind == "jellyfish": _m19_jelly_client(dt)   # --- M19 hazards: drifts on its own clock (never streamed)
	if Game.dedicated or model == null: return
	var fr := Engine.get_process_frames()
	if fr != _cam_frame:
		_cam_frame = fr
		var cam := get_viewport().get_camera_3d()
		_cam_ok = cam != null
		if _cam_ok: _cam_pos = cam.global_position
	if not _cam_ok: return   # nobody is looking
	_anim_acc += dt
	var anim_r := 340.0 if kind == "whale" else ANIM_DIST   # --- M22 fauna: whale spout visible afar
	var near := _cam_pos.distance_squared_to(global_position) < anim_r * anim_r
	if not near and (fr + cid) % 8 != 0: return
	_animate(_anim_acc, near)
	_anim_acc = 0.0

static func _ease(cur: float, to: float, rate: float, dt: float) -> float:
	return lerpf(cur, to, 1.0 - exp(-dt * rate))

## 0 -> 1 -> 0 jolt curve after a hit: fast rise, slower settle.
func _flinch_amt() -> float:
	if _flinch_t < 0.0: return 0.0
	return sin(PI * sqrt(clampf(_flinch_t / FLINCH_TIME, 0.0, 1.0)))

func _animate(dt: float, near: bool) -> void:
	_t += dt
	# motion from the rendered position: identical for the host and for remote clients
	var idt := 1.0 / maxf(dt, 0.0001)
	var dp := position - _last_pos
	_last_pos = position
	var hs := Vector2(dp.x, dp.z).length() * idt
	var vs := dp.y * idt
	if hs > 25.0:   # spawn / teleport snap
		hs = 0.0; vs = 0.0
	var k := 1.0 - exp(-dt * 6.0)
	_spd = lerpf(_spd, hs, k)
	_vy = lerpf(_vy, clampf(vs, -4.0, 4.0), k)
	var yr := wrapf(rotation.y - _last_yaw, -PI, PI) * idt
	_last_yaw = rotation.y
	_yaw_rate = _ease(_yaw_rate, clampf(yr, -3.0, 3.0), 4.0, dt)
	# hits and death: hp is only known where the AI runs; remote clients read hits from mode changes
	if mode != _last_mode:
		if mode == "dead":
			_dead_t = 0.0
			_hurt_voice(true)
		elif not Game.is_server() and (mode == "flee" or (kind == "boar" and mode == "hunt")):
			_flinch_t = 0.0
			_hurt_voice(false)
		_last_mode = mode
	if hp < _last_hp - 0.01 and mode != "dead":
		_flinch_t = 0.0
		_hurt_voice(false)
	_last_hp = hp
	_voice(dt)
	if mode != "dead": _dead_t = -1.0
	elif _dead_t >= 0.0: _dead_t += dt
	if _flinch_t >= 0.0:
		_flinch_t += dt
		if _flinch_t > FLINCH_TIME: _flinch_t = -1.0
	if kind == "boar" or kind == "goat": _anim_quad(dt, near)
	elif kind == "crab" or kind == "coconut_crab": _anim_crab(dt, near)   # --- M22 fauna
	elif kind == "tropibird": _m22_anim_bird(dt, near)   # --- M22 fauna
	elif kind == "dolphin" or kind == "whale": _m22_anim_cetacean(dt, near)   # --- M22 fauna
	elif kind == "crocodile": _anim_croc(dt, near)     # --- M17 apex
	elif kind == "octopus": _anim_octopus(dt, near)    # --- M17 apex
	elif kind == "jellyfish": _m19_anim_jelly(dt, near)   # --- M19 hazards
	elif kind == "lionfish": _m19_anim_lion(dt, near)     # --- M19 hazards
	elif _swim_mi: _anim_swim(dt, near)

# ------------------------------------------------------------------ voices (client cosmetics)
## Idle calls when the camera is close (boar grunts, goat bleats, rare crab clicks), a squeal or
## bleat when hit or killed. Driven from _animate, so never on the dedicated server; Game.sfx
## rate-limits each kind and caps the number of sounds playing at once.
const CALL_DIST := {"boar": 25.0, "goat": 30.0, "crab": 8.0}
var _call_t := 5.0
var _was_fast := false

func _voice(dt: float) -> void:
	if not CALL_DIST.has(kind) or _dead_t >= 0.0: return
	var pos := global_position + Vector3(0.0, 0.5, 0.0)
	if kind == "goat":   # startled into a run: a bleat now and then
		var fast := _spd > 3.5
		if fast and not _was_fast and randf() < 0.5: _call_t = minf(_call_t, 0.2)
		_was_fast = fast
	_call_t -= dt
	if _call_t > 0.0: return
	var md: float = CALL_DIST[kind]
	match kind:
		"boar": _call_t = randf_range(2.0, 4.5) if mode == "hunt" else randf_range(6.0, 16.0)
		"goat": _call_t = randf_range(9.0, 22.0)
		_: _call_t = randf_range(6.0, 18.0)
	if _cam_pos.distance_squared_to(pos) > md * md: return
	match kind:
		"boar": Game.sfx("boar_grunt", pos, 2.0 if mode == "hunt" else 0.0, 0.05, md)
		"goat": Game.sfx("goat_bleat", pos, -6.0, 0.05, md)
		"crab":
			if _spd > 0.1 or _act == 1: Game.sfx("crab_click", pos, 0.0, 0.08, md)

func _hurt_voice(killed: bool) -> void:
	var pos := global_position + Vector3(0.0, 0.5, 0.0)
	match kind:
		"boar": Game.sfx("boar_squeal", pos, -3.0 if killed else -5.0, 0.05, 45.0)
		"goat": Game.sfx("goat_bleat", pos, -3.0, 0.04, 40.0)

## Boar and goat: diagonal-pair walk/trot blending into a gallop, grazing and looking around
## when standing, lowered head on a charge, flinch on hits and a fall onto the side on death.
func _anim_quad(dt: float, near: bool) -> void:
	var goat := kind == "goat"
	var alive := _dead_t < 0.0
	var v := _spd if alive else 0.0
	var run := clampf((v - 2.4) / 2.0, 0.0, 1.0)            # 0 walk/trot .. 1 gallop
	var stride := lerpf(0.85 if goat else 0.8, 2.1 if goat else 1.8, run)
	_gait = fmod(_gait + TAU * v / stride * dt, TAU * 16.0)
	var mv := clampf(v / 0.9, 0.0, 1.0)
	# idle behaviour: graze (boar: root) for a few seconds, or turn the head and look around
	var idle := alive and v < 0.3 and mode != "hunt"
	_act_left -= dt
	if not idle:
		_act = 0
		_act_left = maxf(_act_left, 0.8)
	elif _act_left <= 0.0:
		if _act == 0:
			if randf() < 0.6:
				_act = 1; _act_left = randf_range(2.5, 6.0)
			else:
				_act = 2; _act_left = randf_range(1.2, 2.6); _look_to = randf_range(-0.55, 0.55) * (1.0 if goat else 0.45)
		else:
			_act = 0; _act_left = randf_range(0.6, 2.5)
	_graze = _ease(_graze, 1.0 if _act == 1 else 0.0, 3.0, dt)
	_look = _ease(_look, _look_to if _act == 2 else 0.0, 3.5, dt)
	_charge = _ease(_charge, 1.0 if (alive and mode == "hunt") else 0.0, 4.0, dt)
	if not near: return
	var gf := _ground_fit(dt)                                 # x pitch, y height, z roll from the slope
	var nl := legs.size()
	if not alive:
		# fall onto the side (accelerating, ~0.6 s), a small settle bounce, then lie still
		var p := clampf(_dead_t / 0.6, 0.0, 1.0)
		var a := p * p
		var settle := 0.0
		if _dead_t > 0.6: settle = sin((_dead_t - 0.6) * 16.0) * exp(-(_dead_t - 0.6) * 8.0) * 0.07
		var lie := 0.25 if goat else 0.34                    # half body width: rests on its flank
		model.rotation = Vector3(0.0, 0.0, _side * (PI * 0.5 * a - settle))
		model.position = Vector3(_side * 0.35 * a, lie * a + gf.y, 0.0)
		var kk := 1.0 - exp(-dt * 6.0)
		for i in nl:
			var l: Node3D = legs[i]
			var dl: float = DEAD_LEG[i] if i < 4 else 0.0
			l.rotation = Vector3(lerpf(l.rotation.x, dl, kk), 0.0, 0.0)
			l.position = _leg_rest[i]
		if _head:
			_graze = _ease(_graze, 0.0, 4.0, dt); _look = _ease(_look, 0.0, 4.0, dt)
			_pose_head(-0.12 + (BOAR_GRAZE_PITCH if not goat else -0.85) * _graze, _look, _head_rest)
		return
	var fl := _flinch_amt()
	var amp := lerpf(0.3, 0.6, run) * mv
	var lift := lerpf(0.035, 0.08, run) * mv
	if nl == 4:
		for i in 4:
			var o0: float = TROT_OFF[i]
			var o1: float = GALLOP_OFF[i]
			var ph := _gait + TAU * lerpf(o0, o1, run)
			var l: Node3D = legs[i]
			l.rotation = Vector3(amp * sin(ph), 0.0, 0.0)                    # + swings the hoof forward
			l.position = _leg_rest[i] + Vector3(0.0, maxf(cos(ph), 0.0) * lift, 0.0)   # lift while swinging
	# body: dip so the planted diagonal stays on the ground, gallop rocking, lean into turns
	var leg_len := 0.62 if goat else 0.6
	var bob := -leg_len * (1.0 - cos(amp * sin(_gait))) * (1.0 - run)
	bob += (sin(_gait - 0.6) * 0.045 - 0.02) * run
	var pitch := sin(_gait * 2.0) * 0.012 * mv * (1.0 - run) + sin(_gait + 0.9) * 0.07 * run
	var roll := sin(_gait) * 0.025 * mv * (1.0 - run) + clampf(_yaw_rate * 0.05 * clampf(v / 3.0, 0.0, 1.0), -0.12, 0.12)
	model.position = Vector3(0.0, bob + 0.04 * fl + gf.y, 0.05 * fl)
	model.rotation = Vector3(pitch + 0.1 * fl + gf.x, 0.0, roll + 0.06 * fl * _side + gf.z)
	if _head:
		var hpitch := sin(_gait * 2.0 + 0.8) * 0.04 * mv * (1.0 - run) + sin(_gait + 1.6) * 0.08 * run
		var hpos := _head_rest
		if goat:
			# browse: bow the head and chew
			hpitch += (-0.7 + sin(_t * 7.0) * 0.04) * _graze
			hpos += Vector3(0.0, -0.05, -0.02) * _graze
		else:
			# root / sniff low: bow less and let the whole head sink and reach forward a little, so the
			# crest runs on into the top of the head and the snout ends just above the ground
			var root := sin(_t * 5.0)
			hpitch += (BOAR_GRAZE_PITCH + root * 0.05) * _graze - 0.3 * _charge
			hpos += (BOAR_GRAZE_DROP + Vector3(0.0, -0.01 * root, 0.01 * root)) * _graze + Vector3(0.0, -0.03, 0.0) * _charge
		_pose_head(hpitch + 0.15 * fl, _look * (1.0 - mv * 0.7), hpos)
	if _tail:
		var flick := pow(maxf(sin(_t * 0.8 + float(cid)), 0.0), 8.0)
		_tail.rotation = Vector3(0.0, sin(_t * 14.0) * 0.5 * flick + sin(_gait) * 0.15 * mv, 0.0)

## Ground fit (cosmetic, client side): the server keeps goats and boars at the terrain height under
## their centre, which leaves the hooves in the air on ridges and in the ground on slopes. The body is
## pitched, rolled and shifted to the plane through the rendered terrain under the four hooves. Only
## re-sampled after the animal moved or turned; eased so steps on the 1.5 m terrain grid never pop.
var _gfit := Vector3.ZERO
var _gfit_to := Vector3.ZERO
var _gfit_at := Vector4(1e9, 0.0, 0.0, 0.0)
var _gfit_isl: Island = null

func _ground_fit(dt: float) -> Vector3:
	var gp := global_position
	var yw := global_rotation.y
	if absf(gp.x - _gfit_at.x) + absf(gp.y - _gfit_at.y) + absf(gp.z - _gfit_at.z) > 0.04 or absf(wrapf(yw - _gfit_at.w, -PI, PI)) > 0.03:
		_gfit_at = Vector4(gp.x, gp.y, gp.z, yw)
		_gfit_to = _ground_target(gp)
	_gfit = _gfit.lerp(_gfit_to, 1.0 - exp(-dt * 10.0))
	return _gfit

func _ground_target(gp: Vector3) -> Vector3:
	if _gfit_isl == null:
		var w: Node = get_parent().get_parent() if get_parent() else null
		var arr: Variant = w.get("islands") if w else null
		if not (arr is Array) or island_idx < 0 or island_idx >= (arr as Array).size(): return Vector3.ZERO
		_gfit_isl = (arr as Array)[island_idx] as Island
		if _gfit_isl == null: return Vector3.ZERO
	var goat := kind == "goat"
	var hx := 0.15 if goat else 0.18
	var fz := -0.32 if goat else -0.38       # front hooves (the body faces -z)
	var bz := 0.35 if goat else 0.42
	var b := global_transform.basis
	var h := PackedFloat32Array()
	for f in [Vector3(hx, 0.0, fz), Vector3(-hx, 0.0, fz), Vector3(hx, 0.0, bz), Vector3(-hx, 0.0, bz)]:
		var wp: Vector3 = gp + b * f
		h.append(_terrain_mesh_height(_gfit_isl, wp.x, wp.z))
	var pitch := atan2((h[0] + h[1]) - (h[2] + h[3]), 2.0 * (bz - fz))   # + lifts the front
	var roll := atan2((h[0] + h[2]) - (h[1] + h[3]), 4.0 * hx)            # + lifts the +x side
	var dy := (h[0] + h[1] + h[2] + h[3]) * 0.25 - gp.y
	return Vector3(clampf(pitch, -0.45, 0.45), clampf(dy, -0.5, 0.3), clampf(roll, -0.3, 0.3))

## Height of the island's rendered terrain mesh (1.5 m grid, split along the (i+1, j)-(i, j+1) diagonal
## as in Island.build), which can sit a little above or below the smooth height function between nodes.
static func _terrain_mesh_height(isl: Island, x: float, z: float) -> float:
	var st := Island.STEP
	var fx := (x - isl.position.x) / st
	var fz := (z - isl.position.z) / st
	var i := floorf(fx)
	var j := floorf(fz)
	var u := fx - i
	var v := fz - j
	var h10 := isl.height_local((i + 1.0) * st, j * st)
	var h01 := isl.height_local(i * st, (j + 1.0) * st)
	if u + v <= 1.0:
		var h00 := isl.height_local(i * st, j * st)
		return h00 + u * (h10 - h00) + v * (h01 - h00)
	var h11 := isl.height_local((i + 1.0) * st, (j + 1.0) * st)
	return h11 + (1.0 - u) * (h01 - h11) + (1.0 - v) * (h10 - h11)

## Rotate the head about a neck pivot set back inside the body, so the joint never opens up.
func _pose_head(pitch: float, yaw: float, pos: Vector3) -> void:
	var hb := Basis.from_euler(Vector3(pitch, yaw, 0.0))
	var piv := _head_rest + _neck
	_head.transform = Transform3D(hb, piv + hb * (pos - piv))

## The boar's coat is an open tube at the front that only the head closes (ring about x +-0.26,
## y 0.56..1.2 at z -0.55). Rooting, charging and looking around swing the head away from it, which
## would show the ground through the body, so a coat-covered ellipsoid fills the neck from inside.
static var _plug_mesh: SphereMesh = null
func _add_neck_plug() -> void:
	var body := model.find_child("body", true, false) as MeshInstance3D
	if body == null or body.mesh == null: return
	if _plug_mesh == null:
		_plug_mesh = SphereMesh.new()
		_plug_mesh.radius = 0.5; _plug_mesh.height = 1.0
		_plug_mesh.radial_segments = 16; _plug_mesh.rings = 8
		_plug_mesh.material = body.mesh.surface_get_material(0)
	var mi := MeshInstance3D.new()
	mi.mesh = _plug_mesh
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.transform = Transform3D(Basis.from_scale(Vector3(0.6, 0.76, 0.32)), Vector3(0.0, 0.885, -0.42))
	body.add_child(mi)

## Crab: sideways scuttle with a fast jitter and roll; raises its claws now and then when idle.
func _anim_crab(dt: float, near: bool) -> void:
	var alive := _dead_t < 0.0
	var v := _spd if alive else 0.0
	_gait = fmod(_gait + TAU * minf(v / 0.16, 9.0) * dt, TAU * 16.0)
	var mv := clampf(v / 0.4, 0.0, 1.0)
	var idle := alive and v < 0.12
	_act_left -= dt
	if not idle:
		_act = 0
		_act_left = maxf(_act_left, 0.6)
	elif _act_left <= 0.0:
		if _act == 0 and randf() < 0.7:
			_act = 1; _act_left = randf_range(0.8, 2.0)
		else:
			_act = 0; _act_left = randf_range(1.5, 5.0)
	_graze = _ease(_graze, 1.0 if _act == 1 else 0.0, 6.0, dt)
	if not near: return
	var yaw := PI * 0.5 * _side      # the body is turned across the walking direction
	if not alive:
		var a := smoothstep(0.0, 1.0, _dead_t / 0.45)
		model.position = Vector3(0.0, 0.19 * a + 0.12 * sin(PI * a), 0.0)
		model.rotation = Vector3(0.0, yaw, PI * a * _side)
		return
	var fl := _flinch_amt()
	var jit := absf(sin(_gait)) * 0.012 * mv
	var claw := _graze * (0.26 + sin(_t * 5.0) * 0.06)
	model.position = Vector3(0.0, jit + 0.04 * _graze + 0.07 * fl, 0.0)
	model.rotation = Vector3(claw + sin(_gait * 2.0) * 0.03 * mv + 0.2 * fl, yaw + sin(_gait * 0.5) * 0.05 * mv, sin(_gait) * 0.08 * mv)

## Sea creatures and the snake: eased swim intensity and stroke cadence driven by speed
## (the shader takes the stroke clock), banking into turns, pitch with climb/dive.
func _anim_swim(dt: float, near: bool) -> void:
	var alive := _dead_t < 0.0
	var v := sqrt(_spd * _spd + _vy * _vy)
	var fl := _flinch_amt()
	var tsw := 0.0
	var rate := 0.4
	if alive:
		match kind:
			"turtle":
				tsw = clampf(0.45 + v * 0.35, 0.45, 1.3); rate = clampf(0.55 + v * 0.45, 0.55, 2.0)
			"ray":
				tsw = clampf(0.4 + v * 0.25, 0.4, 1.2); rate = clampf(0.6 + v * 0.35, 0.6, 2.0)
			"snake":
				tsw = clampf(0.3 + v * 0.9, 0.3, 1.8); rate = clampf(0.25 + v * 1.1, 0.25, 3.0)
			_:
				tsw = clampf(0.45 + v * 0.22, 0.45, 1.8); rate = clampf(0.7 + v * 0.12, 0.7, 1.9)
		if mode == "bite": tsw = maxf(tsw, 1.4)
		tsw += 0.8 * fl; rate += 1.5 * fl
	_swim_amt = _ease(_swim_amt, tsw, 1.6, dt)
	_swim_rate = _ease(_swim_rate, rate, 2.0, dt)
	_swim_clock = fmod(_swim_clock + dt * _swim_freq * _swim_rate, TAU * 64.0)
	_charge = _ease(_charge, 1.0 if (alive and mode == "attack") else 0.0, 5.0, dt)
	if not near:
		if _clk_on:   # hand the stroke back to the shader clock while nobody is close
			_clk_on = false
			_swim_mi.set_instance_shader_parameter("clock", -1.0)
		return
	_clk_on = true
	_swim_mi.set_instance_shader_parameter("swim", _swim_amt)
	_swim_mi.set_instance_shader_parameter("clock", _swim_clock)
	if kind == "snake":
		var a := smoothstep(0.0, 1.0, _dead_t / 0.6) if not alive else 0.0
		# strike pose: the raised neck rears up and back and weaves; dead: lies flat, belly up
		_swim_mi.set_instance_shader_parameter("rear", _charge * (0.55 + sin(_t * 3.0) * 0.08) - 0.95 * a)
		model.position = Vector3(0.0, 0.07 * a + 0.3 * sin(PI * a) + 0.03 * fl, 0.04 * fl)
		model.rotation = Vector3(0.0, sin(_t * 2.4) * 0.12 * _charge, PI * a * _side)
		return
	if not alive:
		var a2 := smoothstep(0.0, 1.0, _dead_t / 1.6)
		model.position = Vector3.ZERO
		model.rotation = Vector3(0.0, 0.0, PI * a2 * _side)   # belly up
		return
	var s := _swim_clock + _swim_ph             # stroke phase as the shader sees it
	var sharkish := kind == "shark" or kind == "hammerhead"
	var bank_max := 0.45 if sharkish else 0.25
	var bank := clampf(_yaw_rate * (0.35 if sharkish else 0.2) * clampf(v / 2.0, 0.3, 1.5), -bank_max, bank_max)
	var pitch := clampf(_vy / maxf(v, 0.6), -0.6, 0.6) * 0.5
	var y_off := 0.0
	if kind == "ray" or kind == "turtle":
		# the body rises a little on every downstroke of the wings / flippers
		y_off = -sin(s) * (0.04 if kind == "ray" else 0.035) * _swim_amt
		pitch += cos(s) * 0.035 * _swim_amt
	if mode == "bite":   # shark tearing at the raft: head thrash
		pitch += sin(_t * 6.0) * 0.15
		bank += sin(_t * 4.3) * 0.12
	model.position = Vector3(0.0, y_off, 0.0)
	model.rotation = Vector3(pitch + 0.12 * fl, sin(_t * 31.0) * 0.08 * fl, bank + 0.25 * fl * _side)

## Jump straight to a state (no interpolation), e.g. from a snapshot.
func net_state(p: Vector3, yw: float, m: String) -> void:
	_tpos = p; _tyaw = yw
	_nbuf.clear()
	position = p; rotation.y = yw
	if m != mode:
		mode = m

# --- M17 net: snapshot interpolation of the server's motion (clients). The world feeds timestamped samples
# (server clock) from the packed creature stream and sets net_rt, the playout time of that stream, each frame;
# the creature is shown between the two samples around it (or up to NetInterp.MAX_EXTRAP s past the newest).
const NetInterp := preload("res://scripts/net_interp.gd")
static var net_rt := 0.0
var _nbuf: Array = []        # [t, pos, yaw], oldest first

## A sample from the server. `hold_t` > 0: the creature stood on its previous sample's spot until then.
func net_push(t: float, p: Vector3, yw: float, hold_t := -1.0) -> void:
	if not _nbuf.is_empty():
		var last: Array = _nbuf[-1]
		if t <= float(last[0]): return   # late or duplicate packet
		if hold_t > float(last[0]) and hold_t < t: _nbuf.append([hold_t, last[1], last[2]])
	_nbuf.append([t, p, yw])
	if _nbuf.size() > 16: _nbuf.pop_front()
	_tpos = p; _tyaw = yw

## Newest position the server sent (tests).
func net_newest() -> Vector3:
	return _nbuf[-1][1] if not _nbuf.is_empty() else position

## The pose at playout time rt: [pos, yaw, interpolating (false: before the first / past the newest sample)].
## Drops the samples no longer needed (rt only moves forward).
func net_sample(rt: float) -> Array:
	var i := NetInterp.trim(_nbuf, rt)
	if i < 0:
		return [_nbuf[0][1], _nbuf[0][2], false] if not _nbuf.is_empty() else [position, rotation.y, false]
	var a: Array = _nbuf[0]
	if _nbuf.size() < 2: return [a[1], a[2], false]
	var b: Array = _nbuf[1]
	var f := NetInterp.blend(float(a[0]), float(b[0]), rt)
	return [(a[1] as Vector3).lerp(b[1], f), lerp_angle(float(a[2]), float(b[2]), f), f <= 1.0]

func _net_apply(dt: float) -> void:
	if _nbuf.is_empty(): return
	var s := net_sample(net_rt)
	var p: Vector3 = s[0]
	if position.distance_squared_to(p) > 36.0: position = p   # a jump (respawn, teleport): no sliding across
	else: position = position.lerp(p, 1.0 - exp(-dt * 30.0))   # hides the odd small correction
	rotation.y = lerp_angle(rotation.y, float(s[1]), 1.0 - exp(-dt * 30.0))
# --- end M17 net

# ------------------------------------------------------------------ server AI
func server_tick(dt: float, world) -> void:
	mode_t += dt
	bite_cd -= dt
	attack_cd -= dt
	if kind == "shark": _shark_ai(dt, world)
	elif kind == "eel": _eel_ai(dt, world)
	elif kind == "crab": _crab_ai(dt, world)
	elif kind in ["ray", "turtle", "barracuda", "hammerhead"]: _sea_ai(dt, world)
	elif kind == "snake": _snake_ai(dt, world)
	elif kind == "goat": _goat_ai(dt, world)
	elif kind == "crocodile": _croc_ai(dt, world)      # --- M17 apex
	elif kind == "grouper": _grouper_ai(dt, world)
	elif kind == "octopus": _octopus_ai(dt, world)
	elif kind == "jellyfish": _m19_jelly_ai(dt, world)   # --- M19 hazards
	elif kind == "lionfish": _m19_lion_ai(dt, world)     # --- M19 hazards
	elif kind == "dolphin": _m22_dolphin_ai(dt, world)   # --- M22 fauna
	elif kind == "whale": _m22_whale_ai(dt, world)
	elif kind == "coconut_crab": _m22_coco_crab_ai(dt, world)
	elif kind == "tropibird": _m22_bird_ai(dt, world)
	else: _boar_ai(dt, world)

func _crab_ai(dt: float, world) -> void:
	if mode == "dead": return
	var isl: Island = world.islands[island_idx]
	var threat = null
	for pl in world.players_node.get_children():
		if not pl.dead and pl.global_position.distance_to(position) < 4.5: threat = pl
	if threat:
		rest_t = 0.0
		var away: Vector3 = position - threat.global_position; away.y = 0
		# crabs scuttle sideways
		_move_toward(position + away.normalized() * 4.0, 3.0, dt, 6.0)
	elif not _rest(dt):
		if wander_target == Vector3.ZERO or Vector2(position.x - wander_target.x, position.z - wander_target.z).length() < 0.5 or mode_t > 8.0:
			if wander_target != Vector3.ZERO and randf() < 0.6: rest_t = randf_range(1.5, 5.0)
			mode_t = 0.0
			if not isl.beach_points.is_empty():
				var bp: Vector3 = isl.beach_points[randi() % isl.beach_points.size()]
				wander_target = isl.position + bp + Vector3(randf_range(-3, 3), 0, randf_range(-3, 3))
		_move_toward(wander_target, 0.8, dt, 3.0)
	var h := isl.height_world(position.x, position.z)
	if h < -0.5 or h > 3.0:
		var back: Vector3 = (isl.position - position); back.y = 0
		if h < -0.5: position += back.normalized() * dt * 2.0
		else: position -= back.normalized() * dt * 2.0
	position.y = isl.height_world(position.x, position.z)

# Generic sea creature: rays glide over the reef, turtles cruise the shallows,
# barracudas guard underwater caves, hammerheads roam deep open water.
var home_pos := Vector3.ZERO
func _sea_target_depth(world, p: Vector3) -> float:
	var ground: float = world.terrain_height(p.x, p.z)
	match kind:
		"ray": return ground + 0.5
		"turtle": return maxf(ground + 1.2, -2.2)
		"barracuda": return maxf(ground + 2.0, home_pos.y + sin(Game.now() * 0.3 + cid) * 0.8)
		_: return clampf(ground + 6.0, -14.0, -3.0)

func _pick_wander(world) -> Vector3:
	for i in 12:
		var a := randf() * TAU
		var c := Vector3.ZERO
		var r := 0.0
		match kind:
			"ray", "turtle":
				var isl: Island = world.islands[island_idx]
				c = isl.position
				r = isl.radius * (randf_range(1.1, 1.6) if kind == "ray" else randf_range(1.25, 1.9))
			"barracuda":
				c = home_pos; r = randf_range(3.0, 9.0)
			_:
				c = home_pos; r = randf_range(10.0, 60.0)
		var p := c + Vector3(cos(a) * r, 0, sin(a) * r)
		var g: float = world.terrain_height(p.x, p.z)
		var ok := true
		match kind:
			"ray": ok = g < -1.5 and g > -10.0
			"turtle": ok = g < -1.5
			"hammerhead": ok = g < -15.0
		if ok: return p
	return home_pos

func _sea_ai(dt: float, world) -> void:
	if mode == "dead":
		position.y = lerpf(position.y, Waves.height(position.x, position.z, Game.now()) - 0.3, dt * 0.5)
		return
	if home_pos == Vector3.ZERO: home_pos = position
	var aggressive := kind in ["barracuda", "hammerhead"]
	var sense: float = {"ray": 5.0, "turtle": 4.0, "barracuda": 9.0, "hammerhead": 22.0}[kind]
	var near_pl = null
	var best: float = sense
	for pl in world.players_node.get_children():
		if pl.dead: continue
		if aggressive and not pl.swimming: continue
		var d: float = pl.global_position.distance_to(position)
		if d < best: best = d; near_pl = pl
	if kind == "barracuda" and near_pl and near_pl.global_position.distance_to(home_pos) > 16.0: near_pl = null
	if kind == "hammerhead" and near_pl and world.terrain_height(near_pl.global_position.x, near_pl.global_position.z) > -10.0: near_pl = null
	var spd: float = {"ray": 1.4, "turtle": 0.9, "barracuda": 2.2, "hammerhead": 3.5}[kind]
	var ty := 0.0
	if near_pl and mode != "flee":
		if aggressive:
			if mode != "hunt": _set_mode("hunt")
			target_peer = int(str(near_pl.name))
			var tp: Vector3 = near_pl.global_position + Vector3(0, 0.8, 0)
			var d := _move_toward(tp, 7.0 if kind == "barracuda" else 7.8, dt, 4.0)
			ty = tp.y
			if d < (1.4 if kind == "barracuda" else 2.4) and absf(tp.y - position.y) < 2.0 and bite_cd <= 0.0:
				bite_cd = 1.5 if kind == "barracuda" else 2.0
				world.damage_player(target_peer, 12.0 if kind == "barracuda" else 25.0, "Барракуда" if kind == "barracuda" else "Молот-акула")
		else:
			var away: Vector3 = position - near_pl.global_position; away.y = 0
			_move_toward(position + away.normalized() * 6.0, spd * 3.0, dt, 3.0)
			ty = _sea_target_depth(world, position)
	else:
		if mode == "flee" and mode_t > 7.0: _set_mode("circle")
		if mode == "hunt": _set_mode("circle")
		if mode == "flee":
			var away2: Vector3 = position - home_pos; away2.y = 0
			if away2.length() < 0.1: away2 = Vector3(1, 0, 0)
			_move_toward(position + away2.normalized() * 6.0, spd * 3.0, dt, 3.0)
		else:
			if wander_target == Vector3.ZERO or Vector2(position.x - wander_target.x, position.z - wander_target.z).length() < 1.5 or mode_t > 25.0:
				wander_target = _pick_wander(world); mode_t = 0.0
			_move_toward(wander_target, spd, dt, 1.2)
		ty = _sea_target_depth(world, position)
	if world.terrain_height(position.x, position.z) > -1.2 and island_idx >= 0 and kind in ["ray", "turtle"]:
		var out: Vector3 = position - world.islands[island_idx].position; out.y = 0
		position += out.normalized() * dt * 3.0
	var surf := Waves.height(position.x, position.z, Game.now())
	ty = minf(ty, surf - 0.4)
	ty = maxf(ty, world.terrain_height(position.x, position.z) + 0.3)
	position.y = lerpf(position.y, ty, dt * 1.5)

func _snake_ai(dt: float, world) -> void:
	if mode == "dead": return
	var isl: Island = world.islands[island_idx]
	if home_pos == Vector3.ZERO: home_pos = position
	var prey = null
	for pl in world.players_node.get_children():
		if not pl.dead and not pl.swimming and pl.global_position.distance_to(position) < 4.0: prey = pl
	if prey:
		rest_t = 0.0
		if mode != "attack": _set_mode("attack")
		target_peer = int(str(prey.name))
		var d := _move_toward(prey.global_position, 2.6, dt, 5.0)
		if d < 1.6 and bite_cd <= 0.0:
			bite_cd = 2.5
			world.damage_player(target_peer, 6.0, "Змея")
			world.poison_player(target_peer, 25.0)
	else:
		if mode == "attack": _set_mode("circle")
		if not _rest(dt):
			if wander_target == Vector3.ZERO or Vector2(position.x - wander_target.x, position.z - wander_target.z).length() < 0.4 or mode_t > 10.0:
				if wander_target != Vector3.ZERO and randf() < 0.5: rest_t = randf_range(2.0, 7.0)
				mode_t = 0.0
				wander_target = home_pos + Vector3(randf_range(-3, 3), 0, randf_range(-3, 3))
			_move_toward(wander_target, 0.5, dt, 2.0)
	if position.distance_to(home_pos) > 12.0:
		position += (home_pos - position).normalized() * dt
	position.y = isl.height_world(position.x, position.z)

func _goat_ai(dt: float, world) -> void:
	if mode == "dead": return
	var isl: Island = world.islands[island_idx]
	# --- M22 fauna: tamed goats stay friendly & follow food; wild goats spook further on sprint noise
	var threat = null
	var feeder = null
	for pl in world.players_node.get_children():
		if pl.dead: continue
		var d: float = pl.global_position.distance_to(position)
		var holds_food: bool = pl.held in ["berries", "leaves"]
		var noisy: bool = pl.velocity.length() > 5.0
		if m22_tame >= 3:
			if holds_food and d < 14.0: feeder = pl
		else:
			var spook_r := 13.5 if noisy else (2.0 if holds_food else 7.0)
			if d < spook_r: threat = pl
	if threat or (mode == "flee" and mode_t < 5.0):
		rest_t = 0.0
		if threat: target_peer = int(str(threat.name))
		var src: Vector3 = threat.global_position if threat else position - global_transform.basis.z
		var away: Vector3 = position - src; away.y = 0
		_move_toward(position + away.normalized() * 6.0, 5.8, dt, 5.0)
	elif feeder != null:
		rest_t = 0.0
		if mode != "follow": _set_mode("follow")
		var d_f: float = position.distance_to(feeder.global_position)
		if d_f > 2.3:
			_move_toward(feeder.global_position, 2.7, dt, 3.8)
		else:
			speed = lerpf(speed, 0.0, 1.0 - exp(-dt * 4.0))
	else:
		if mode == "flee" or mode == "follow": _set_mode("circle")   # calmed down
		if not _rest(dt):
			if wander_target == Vector3.ZERO or Vector2(position.x - wander_target.x, position.z - wander_target.z).length() < 1.0 or mode_t > 12.0:
				if wander_target != Vector3.ZERO and randf() < 0.7: rest_t = randf_range(3.0, 8.0)
				if isl.spawn_points.size() > 0:
					wander_target = isl.position + isl.spawn_points[randi() % isl.spawn_points.size()]
				mode_t = 0.0
			_move_toward(wander_target, 1.3, dt, 2.5)
	var h := isl.height_world(position.x, position.z)
	if h < 0.3:
		var back := isl.position - position; back.y = 0
		position += back.normalized() * dt * 3.0
		h = isl.height_world(position.x, position.z)
	position.y = h

func _eel_ai(dt: float, world) -> void:
	if mode == "dead":
		position.y = lerpf(position.y, Waves.height(position.x, position.z, Game.now()), dt)
		return
	var home: Vector3 = world.wrecks[island_idx]["node"].global_position + Vector3(0, -1.0, 0)
	var prey = null
	var best := 7.0
	for pl in world.players_node.get_children():
		if pl.swimming and not pl.dead:
			var d: float = pl.global_position.distance_to(home)
			if d < best: best = d; prey = pl
	if prey and mode != "flee":
		target_peer = int(str(prey.name))
		var tp: Vector3 = prey.global_position + Vector3(0, 0.8, 0)
		var d := _move_toward(tp, 5.5, dt, 5.0)
		position.y = lerpf(position.y, tp.y, dt * 3.0)
		if d < 1.4 and bite_cd <= 0.0:
			bite_cd = 2.0
			world.damage_player(target_peer, 15.0, "Мурена")
	else:
		if mode == "flee" and mode_t > 8.0: _set_mode("circle")
		orbit_a += dt * 0.6
		var spot := home + Vector3(cos(orbit_a) * 1.5, sin(orbit_a * 0.7) * 0.3, sin(orbit_a) * 2.5)
		_move_toward(spot, 1.5, dt, 2.5)
		position.y = lerpf(position.y, spot.y, dt * 2.0)

## Server: stand still (graze / rest) while rest_t runs, coasting smoothly to a stop.
func _rest(dt: float) -> bool:
	if rest_t <= 0.0: return false
	rest_t -= dt
	speed = lerpf(speed, 0.0, 1.0 - exp(-dt * 3.0))
	var fwd := -global_transform.basis.z
	position += Vector3(fwd.x, 0, fwd.z).normalized() * speed * dt
	return true

func _move_toward(target: Vector3, spd: float, dt: float, turn := 2.0) -> float:
	var to := target - position
	var flat := Vector2(to.x, to.z)
	if flat.length() > 0.05:
		var want := atan2(-flat.x, -flat.y)
		rotation.y = rotate_toward(rotation.y, want, turn * dt)
	var fwd := -global_transform.basis.z
	speed = lerpf(speed, spd, 1.0 - exp(-dt * 2.0))
	position += Vector3(fwd.x, 0, fwd.z).normalized() * speed * dt
	return flat.length()

func _shark_ai(dt: float, world) -> void:
	if mode == "dead":
		position.y = lerpf(position.y, Waves.height(position.x, position.z, Game.now()), dt)
		return
	var home: Structure = world.structures.get(home_sid)
	if home == null or home.is_land or home.foundation_count() == 0:
		home = world.nearest_raft(position)
		home_sid = home.sid if home else 0
	var swimmer: Node3D = null
	var best := 28.0
	for pl in world.players_node.get_children():
		if pl.swimming and not pl.dead:
			var d: float = pl.global_position.distance_to(position)
			if d < best: best = d; swimmer = pl
	var depth := -0.55
	match mode:
		"flee":
			if home:
				var away: Vector3 = position - home.global_position; away.y = 0
				_move_toward(position + away.normalized() * 10.0, 8.0, dt, 3.0)
			if mode_t > 12.0: _set_mode("circle")
		"circle", "bite":
			if swimmer and mode != "bite":
				target_peer = int(str(swimmer.name)); _set_mode("hunt"); return
			if mode == "bite":
				_raft_attack(dt, world, home)
				return
			if home == null:
				orbit_a += dt * 0.1
				_move_toward(position + Vector3(cos(orbit_a), 0, sin(orbit_a)) * 10.0, 3.0, dt)
			else:
				orbit_a += dt * 0.35
				var r := 7.0 + sqrt(float(home.foundation_count())) * 2.0
				var c := home.global_position
				_move_toward(c + Vector3(cos(orbit_a), 0, sin(orbit_a)) * r, 4.5, dt, 1.6)
				if attack_cd <= 0.0 and home.foundation_count() > 0:
					target_key = _pick_edge(home)
					if target_key != "":
						bites = 0
						_set_mode("bite")
		"hunt":
			var pl = world.players_node.get_node_or_null(str(target_peer))
			if pl == null or not pl.swimming or pl.dead or pl.global_position.distance_to(position) > 40.0:
				_set_mode("circle")
			else:
				var d := _move_toward(pl.global_position, 7.5, dt, 3.5)
				depth = clampf(pl.global_position.y - position.y, -2.0, -0.4)
				if d < 2.0 and bite_cd <= 0.0:
					bite_cd = 1.6
					world.damage_player(target_peer, 18.0, "Акула")
	var surf := Waves.height(position.x, position.z, Game.now())
	position.y = lerpf(position.y, surf + depth, dt * 2.0)
	# keep out of shallow water
	if world.terrain_height(position.x, position.z) > -3.0:
		rotation.y += dt * 3.0
		position += global_transform.basis.z * dt * 4.0

func _pick_edge(home: Structure) -> String:
	var edges := []
	for k in home.pieces:
		if not Items.is_hull(home.pieces[k]["kind"]): continue
		var p := Structure.parse_key(k)
		var n := 0
		for d in [Vector2i(2, 0), Vector2i(-2, 0), Vector2i(0, 2), Vector2i(0, -2)]:
			if home.pieces.has(Structure.key_of(p[0] + d.x, 0, p[2] + d.y, "f")): n += 1
		if n < 4: edges.append(k)
	if edges.is_empty(): return ""
	return edges[randi() % edges.size()]

func _raft_attack(dt: float, world, home: Structure) -> void:
	if home == null or not home.pieces.has(target_key):
		attack_cd = randf_range(50, 90); _set_mode("circle"); return
	var cell := home.nearest_cell_world(target_key)
	var out := cell - home.global_position; out.y = 0
	var spot := cell + out.normalized() * 1.6
	var d := _move_toward(spot, 5.0, dt, 3.0)
	if d < 1.2:
		rotation.y = rotate_toward(rotation.y, atan2(-(cell.x - position.x), -(cell.z - position.z)), dt * 4.0)
		if bite_cd <= 0.0:
			bite_cd = 1.7
			bites += 1
			if home.m24_has_shark_net():   # --- M24 base comfort: shark net absorbs most damage and scares shark off
				world.damage_piece(home.sid, target_key, 6.0)
				attack_cd = randf_range(75, 120)
				_set_mode("flee")
				world.notify_all.rpc("Сетка от акул отбила атаку!")
				return
			world.damage_piece(home.sid, target_key, 22.0)
			if bites >= 5:
				attack_cd = randf_range(60, 110); _set_mode("circle")
	var surf := Waves.height(position.x, position.z, Game.now())
	position.y = lerpf(position.y, surf - 0.6, dt * 2.0)

func _boar_ai(dt: float, world) -> void:
	var isl: Island = world.islands[island_idx]
	if mode == "dead":
		return
	match mode:
		"circle", "wander":
			if not _rest(dt):
				if wander_target == Vector3.ZERO or Vector2(position.x - wander_target.x, position.z - wander_target.z).length() < 1.0 or mode_t > 12.0:
					if wander_target != Vector3.ZERO and randf() < 0.7: rest_t = randf_range(3.0, 9.0)
					if isl.spawn_points.size() > 0:
						wander_target = isl.position + isl.spawn_points[randi() % isl.spawn_points.size()]
					mode_t = 0.0
				_move_toward(wander_target, 1.6, dt, 2.5)
		"hunt":
			var pl = world.players_node.get_node_or_null(str(target_peer))
			if pl == null or pl.dead or mode_t > 15.0 or pl.global_position.distance_to(position) > 25.0:
				_set_mode("wander")
			else:
				var d := _move_toward(pl.global_position, 5.2, dt, 4.0)
				if d < 1.6 and bite_cd <= 0.0:
					bite_cd = 1.4
					world.damage_player(target_peer, 12.0, "Кабан")
		"flee":
			var pl = world.players_node.get_node_or_null(str(target_peer))
			if pl:
				var away: Vector3 = position - pl.global_position; away.y = 0
				_move_toward(position + away.normalized() * 6.0, 5.5, dt, 4.0)
			if mode_t > 6.0: _set_mode("wander")
	# stay on the island
	var h := isl.height_world(position.x, position.z)
	if h < 0.3:
		var back := isl.position - position; back.y = 0
		position += back.normalized() * dt * 3.0
		wander_target = isl.position
		h = isl.height_world(position.x, position.z)
	position.y = h

func on_hit(dmg: float, by_peer: int, world) -> void:
	if mode == "dead": return
	var was_grab := kind == "octopus" and mode == "grab"   # --- M17 apex: any hit breaks the octopus' hold
	if was_grab: _octo_release(world)
	hp -= dmg
	target_peer = by_peer
	if hp <= 0.0:
		_set_mode("dead")
		world.creature_killed(self, by_peer)
		return
	if kind == "shark":
		if mode == "bite" or randf() < 0.5: _set_mode("flee")
		else: _set_mode("hunt")
	elif kind == "eel":
		if hp < 30.0: _set_mode("flee")
	elif kind in ["ray", "turtle", "goat"]:
		_set_mode("flee")
	elif kind in ["barracuda", "hammerhead"]:
		if hp < max_hp * 0.3: _set_mode("flee")
	elif kind in APEX:   # --- M17 apex
		_apex_hit(was_grab)
	elif kind in M19_KINDS:   # --- M19 hazards
		_m19_hit()
	elif kind in M22_KINDS:   # --- M22 fauna
		_m22_hit()
	else:
		_set_mode("flee" if hp < 25.0 else "hunt")

func _set_mode(m: String) -> void:
	mode = m; mode_t = 0.0; rest_t = 0.0

# ================================================================== M17 apex predators
## Three original apex animals, each tied to a lair in world.apex_lairs (island_idx = lair index, generated with
## the world on every peer). The salt crocodile lies in wait half-submerged on a mangrove mud bank and lunges at
## anyone within ~6 m (slow on land, fast in the water), the stone grouper hovers in a sea cave (or by a big
## wreck) and rams divers who come close, the giant octopus lurks on a deep reef floor and holds a swimmer in its
## arms until it is hit. AI on the server (modes are replicated like every creature's); the poses, the jaw snap,
## the death roll and the ink cloud are client cosmetics derived from the replicated mode and motion.
const APEX := ["crocodile", "grouper", "octopus"]
const CROC_SENSE := 6.0         # lunge range (m)
const CROC_SPINE_Y := 0.29      # height of the croc's spine axis: the death roll turns about it
const OCTO_GRAB_TIME := 4.5     # s a hold lasts unless the octopus is hit
var _jaw: Node3D = null
var _jaw_rest := Basis()
var _jaw_open := 0.0
var _water_amt := 0.0           # crocodile: 0 on land .. 1 afloat (client, probed from the terrain under it)
var _water_to := 0.0
var _water_probe := 0.0
var _apex_mode := ""            # last mode the client cosmetics reacted to (sounds, ink)
var _ink_n := 0                 # octopus: ink clouds released here (client)
var _grip := 0.0
var _jet := 0.0
var grab_t := 0.0               # octopus (server): how long the current hold has lasted
var _grab_tick := 0.0
static var _ink_mesh: QuadMesh = null

## The lair this animal belongs to ({} if the world has none for it).
func _apex_lair(world) -> Dictionary:
	var lairs: Array = world.apex_lairs
	if island_idx < 0 or island_idx >= lairs.size(): return {}
	return lairs[island_idx]

## Nearest living player within `rng` metres (only swimmers if asked).
func _apex_prey(world, rng: float, swimmers: bool) -> Node3D:
	var best: Node3D = null
	var bd := rng
	for pl in world.players_node.get_children():
		if pl.dead or (swimmers and not pl.swimming): continue
		var d: float = pl.global_position.distance_to(position)
		if d < bd: bd = d; best = pl
	return best

func _apex_target(world) -> Node3D:
	if target_peer == 0: return null
	var pl = world.players_node.get_node_or_null(str(target_peer))
	if pl == null or pl.dead: return null
	return pl

## Server: reaction to a hit that did not kill (the octopus already let go in on_hit).
func _apex_hit(was_grab: bool) -> void:
	match kind:
		"crocodile":
			if hp < max_hp * 0.3:
				attack_cd = 14.0; _set_mode("flee")
			elif mode in ["circle", "lurk", "return"]:
				_set_mode("hunt")
		"grouper":
			if hp < max_hp * 0.25: _set_mode("flee")
			elif mode in ["circle", "hover"]:
				attack_cd = 0.0; _set_mode("attack")
		"octopus":
			if was_grab or hp < max_hp * 0.45:
				attack_cd = 15.0; _set_mode("flee")
			elif mode in ["circle", "lurk", "return"]:
				_set_mode("reach")

# ------------------------------------------------------------------ salt crocodile (server)
func _croc_ai(dt: float, world) -> void:
	if mode == "dead": return
	var lair := _apex_lair(world)
	if lair.is_empty(): return
	if home_pos == Vector3.ZERO: home_pos = lair["pos"]
	var t := Game.now()
	var ground: float = world.terrain_height(position.x, position.z)
	var wet := ground < Waves.height(position.x, position.z, t) - 0.45      # deep enough to swim
	var tgt = _apex_target(world)   # untyped: player fields (swimming, dead) are looked up at run time
	match mode:
		"circle", "lurk":
			if mode != "lurk": _set_mode("lurk")
			# lie still in the shallows, nose to the shore path, drifting back onto the spot
			speed = 0.0
			var back := home_pos - position; back.y = 0.0
			if back.length() > 0.3: position += back.limit_length(dt * 0.4)
			rotation.y = rotate_toward(rotation.y, float(lair.get("yaw", rotation.y)), dt * 0.6)
			var prey := _apex_prey(world, CROC_SENSE, false)
			if prey and attack_cd <= 0.0:
				target_peer = int(str(prey.name))
				speed = 3.5
				_set_mode("lunge")
		"return":
			# --- M17 review: slows down and turns harder close to the lair: at 2.6 m/s and 2 rad/s its turning circle
			# (1.3 m) could hold a lair near its centre, and it circled it forever without settling
			var dh := Vector2(home_pos.x - position.x, home_pos.z - position.z).length()
			var d := _move_toward(home_pos, (2.6 if wet else 1.3) * clampf(dh / 2.5, 0.35, 1.0), dt, 2.0 if dh > 2.5 else 4.0)
			var prey2 := _apex_prey(world, CROC_SENSE, false)
			if prey2 and attack_cd <= 0.0:
				target_peer = int(str(prey2.name)); _set_mode("lunge")
			elif d < 0.8 or (mode_t > 20.0 and d < 3.0): _set_mode("lurk")
		"lunge":   # a short explosive burst
			if tgt == null:
				_set_mode("return")
			else:
				var d := _move_toward(tgt.global_position, 7.5 if wet else 5.0, dt, 6.0)
				if d < 1.9 and absf(tgt.global_position.y - position.y) < 1.7 and bite_cd <= 0.0:
					_croc_bite(world)
				elif mode_t > 1.3:
					_set_mode("hunt")
		"bite":    # jaws shut on the prey: a moment's pause before the chase goes on
			speed = lerpf(speed, 0.0, 1.0 - exp(-dt * 6.0))
			position += -global_transform.basis.z * speed * dt
			if mode_t > 0.55: _set_mode("hunt")
		"hunt":
			if tgt == null or mode_t > 20.0 or tgt.global_position.distance_to(position) > 14.0 or position.distance_to(home_pos) > 24.0:
				attack_cd = 6.0; _set_mode("return")
			else:
				var d := _move_toward(tgt.global_position, 5.2 if wet else 2.1, dt, 3.0)   # slow on land, fast in the water
				if d < 1.8 and absf(tgt.global_position.y - position.y) < 1.7 and bite_cd <= 0.0:
					_croc_bite(world)
		"flee":    # badly hurt: off into deeper water, back to the lair later
			var isl: Island = world.islands[int(lair["isl"])]
			var away := position - isl.position; away.y = 0.0
			if tgt:
				var a2: Vector3 = position - tgt.global_position; a2.y = 0.0
				away = away.normalized() + a2.normalized()
			if away.length() < 0.01: away = Vector3(1, 0, 0)
			_move_toward(position + away.normalized() * 6.0, 6.0 if wet else 2.8, dt, 4.0)
			if mode_t > 9.0: _set_mode("return")
	# stay near the lair, out of the open sea
	var off := position - home_pos; off.y = 0.0
	if off.length() > 30.0 or world.terrain_height(position.x, position.z) < -6.0:
		position -= off.normalized() * dt * 3.0
	# afloat in deeper water with the eyes, nostrils and the ridge of the back just above it; on the mud otherwise
	ground = world.terrain_height(position.x, position.z)
	var surf := Waves.height(position.x, position.z, t)
	var ty := surf - 0.32 if ground < surf - 0.45 else ground
	position.y = lerpf(position.y, ty, 1.0 - exp(-dt * 5.0))

func _croc_bite(world) -> void:
	bite_cd = 1.8
	_set_mode("bite")
	world.damage_player(target_peer, 26.0, "Крокодил")
	world.m17_apex_effect(target_peer, "bleeding")

# ------------------------------------------------------------------ stone grouper (server)
func _grouper_ai(dt: float, world) -> void:
	if mode == "dead": return   # stays where it died (in a cave a floating body would rise through the roof)
	var lair := _apex_lair(world)
	if lair.is_empty(): return
	if home_pos == Vector3.ZERO: home_pos = lair["pos"]
	var ty := home_pos.y
	match mode:
		"circle", "hover":
			if mode != "hover": _set_mode("hover")
			# hangs in its lair, sculling slowly round a small loop
			orbit_a += dt * 0.22
			var spot := home_pos + Vector3(cos(orbit_a) * 1.3, sin(orbit_a * 0.7) * 0.25, sin(orbit_a) * 0.9)
			_move_toward(spot, 0.45, dt, 0.9)
			ty = spot.y
			var prey := _apex_prey(world, 6.5, true)
			if prey and attack_cd <= 0.0 and prey.global_position.distance_to(home_pos) < 10.0:
				target_peer = int(str(prey.name)); _set_mode("attack")
		"attack":
			var tgt = _apex_target(world)   # untyped: player fields (swimming, dead) are looked up at run time
			if tgt == null or not tgt.swimming or tgt.global_position.distance_to(home_pos) > 11.0 or mode_t > 14.0:
				attack_cd = 3.0; _set_mode("hover")
			else:
				var tp: Vector3 = tgt.global_position + Vector3(0, 0.7, 0)
				var d := _move_toward(tp, 4.2, dt, 3.2)
				ty = tp.y
				if d < 1.8 and absf(tp.y - position.y) < 1.5 and bite_cd <= 0.0:
					bite_cd = 2.4
					world.damage_player(target_peer, 14.0, "Каменный групер")
					_set_mode("back")
		"back":    # backs off after a ram, then comes again
			_move_toward(home_pos, 2.4, dt, 3.0)
			if mode_t > 1.4: _set_mode("attack")
		"flee":    # hides at the back of its lair
			var hide: Vector3 = lair.get("hide", home_pos)
			_move_toward(hide, 2.8, dt, 3.0)
			ty = hide.y
			if mode_t > 8.0: _set_mode("hover")
	if position.distance_to(home_pos) > 9.0:
		position += (home_pos - position).normalized() * dt * 2.0
	position.y = lerpf(position.y, ty, 1.0 - exp(-dt * 2.0))
	var lo: float = world.terrain_height(position.x, position.z) + 0.5
	var hi := Waves.height(position.x, position.z, Game.now()) - 0.8
	position.y = clampf(position.y, minf(lo, hi), hi)

# ------------------------------------------------------------------ giant octopus (server)
func _octopus_ai(dt: float, world) -> void:
	var t := Game.now()
	if mode == "dead":
		position.y = lerpf(position.y, Waves.height(position.x, position.z, t) - 0.6, dt * 0.25)
		return
	var lair := _apex_lair(world)
	if lair.is_empty(): return
	if home_pos == Vector3.ZERO: home_pos = lair["pos"]
	var ground: float = world.terrain_height(position.x, position.z)
	var ty := ground + 0.05
	var tgt = _apex_target(world)   # untyped: player fields (swimming, dead) are looked up at run time
	match mode:
		"circle", "lurk":
			if mode != "lurk": _set_mode("lurk")
			var back := home_pos - position; back.y = 0.0
			if back.length() > 0.6: _move_toward(home_pos, 0.6, dt, 1.0)
			else: speed = 0.0
			var prey := _apex_prey(world, 7.5, true)
			if prey and attack_cd <= 0.0 and prey.global_position.distance_to(home_pos) < 16.0:
				target_peer = int(str(prey.name)); _set_mode("reach")
		"reach":   # rises off the bottom towards the swimmer
			if tgt == null or not tgt.swimming or mode_t > 9.0 or tgt.global_position.distance_to(home_pos) > 18.0:
				attack_cd = 4.0; _set_mode("return")
			else:
				var tp: Vector3 = tgt.global_position
				_move_toward(tp, 2.8, dt, 3.0)
				ty = tp.y - 0.6
				if position.distance_to(tp + Vector3(0, -0.4, 0)) < 2.4:
					_set_mode("grab")
					grab_t = 0.0; _grab_tick = 0.0
					world.m17_grab_player(target_peer, cid, OCTO_GRAB_TIME)
		"grab":    # holds on: the client is dragged into the arms, air and health drain
			grab_t += dt
			speed = 0.0
			ty = position.y
			_grab_tick += dt
			if _grab_tick >= 1.0:
				_grab_tick -= 1.0
				if tgt: world.damage_player(target_peer, 4.0, "Гигантский осьминог")
			if tgt == null or grab_t >= OCTO_GRAB_TIME:
				_octo_release(world)
				attack_cd = 8.0
				_set_mode("return")
		"return":
			var d := _move_toward(home_pos, 1.6, dt, 2.0)
			if d < 0.8: _set_mode("lurk")
		"flee":    # jets away in a cloud of ink (client), then creeps home
			var src: Vector3 = tgt.global_position if tgt else home_pos + Vector3(0, 0, 1)
			var away := position - src; away.y = 0.0
			if away.length() < 0.1: away = Vector3(1, 0, 0)
			_move_toward(position + away.normalized() * 6.0, 6.5 if mode_t < 2.5 else 2.0, dt, 5.0)
			ty = ground + 1.5
			if mode_t > 7.0: _set_mode("return")
	var off := position - home_pos; off.y = 0.0
	if off.length() > 22.0: position -= off.normalized() * dt * 2.0
	ground = world.terrain_height(position.x, position.z)
	ty = clampf(ty, ground + 0.05, maxf(ground + 0.05, Waves.height(position.x, position.z, t) - 0.9))
	position.y = lerpf(position.y, ty, 1.0 - exp(-dt * 2.0))
	if position.y < ground + 0.05: position.y = ground + 0.05

## Server: let go of the held swimmer (timer over, hit, or killed).
func _octo_release(world) -> void:
	if target_peer != 0: world.m17_grab_player(target_peer, cid, 0.0)
	grab_t = 0.0

# ------------------------------------------------------------------ crocodile poses (client)
func _croc_setup() -> void:
	if _head:
		_head_rest = _head.position
		_jaw = _head.find_child("jaw", true, false) as Node3D
		if _jaw: _jaw_rest = _jaw.transform.basis

## Belly crawl with the legs sprawled to the sides (diagonal pairs swing horizontally, the foot lifts while it
## swings forward) and an S-wave down the spine into the tail; legs tucked back and the tail sculling when
## afloat; jaws agape while basking on the mud, wide open in a lunge, snapped shut on a bite; a death roll that
## ends belly up.
func _anim_croc(dt: float, near: bool) -> void:
	var alive := _dead_t < 0.0
	_water_probe -= dt
	if _water_probe <= 0.0:
		_water_probe = 0.25
		var w = get_parent().get_parent() if get_parent() else null
		if w and w.has_method("terrain_height"):
			var g: float = w.terrain_height(global_position.x, global_position.z)
			_water_to = 1.0 if g < Waves.height(global_position.x, global_position.z, Game.now()) - 0.45 else 0.0
	_water_amt = _ease(_water_amt, _water_to, 3.0, dt)
	var v := _spd if alive else 0.0
	var swim := _water_amt
	var walk := clampf(v / 0.8, 0.0, 1.0) * (1.0 - swim)
	_gait = fmod(_gait + TAU * v / 1.1 * dt * (1.0 - swim), TAU * 16.0)
	_swim_clock = fmod(_swim_clock + dt * (1.3 + v * 0.8), TAU * 64.0)
	var jaw_to := 0.0
	match mode:
		"lunge": jaw_to = 1.0
		"hunt": jaw_to = 0.25 + 0.15 * sin(_t * 3.0)
		"lurk": jaw_to = 0.55 if swim < 0.5 else 0.0
	if not alive: jaw_to = 0.3
	_jaw_open = _ease(_jaw_open, jaw_to, 32.0 if mode == "bite" else 5.0, dt)
	if mode != _apex_mode:
		if near and alive:
			var pos := global_position + Vector3(0.0, 0.4, 0.0)
			if mode == "bite": Game.sfx("bite", pos, 0.0, 0.05, 35.0)
			elif mode == "lunge" and swim > 0.3: Game.sfx("splash", pos, -2.0, 0.08, 40.0)
		_apex_mode = mode
	if not near: return
	if not alive:
		_croc_death_pose()
		return
	var fl := _flinch_amt()
	for i in legs.size():
		var l: Node3D = legs[i]
		var rest: Vector3 = _leg_rest[i]
		var s := 1.0 if rest.x > 0.0 else -1.0
		var front := rest.z < 0.0
		var ph := _gait + (0.0 if front == (s > 0.0) else PI)    # fl + br, then fr + bl
		var swing := sin(ph) * 0.55 * walk                       # + swings the foot forward
		var lift := maxf(cos(ph), 0.0) * 0.4 * walk
		l.rotation = Vector3(0.0, s * (swing * (1.0 - swim) - 1.05 * swim), s * (lift * (1.0 - swim) + 0.22 * swim))
		l.position = rest
	var und := sin(_gait) * 0.07 * walk
	model.position = Vector3(0.0, absf(sin(_gait)) * 0.012 * walk + 0.03 * fl, 0.0)
	model.rotation = Vector3(0.06 * fl, und + sin(_swim_clock + 1.0) * 0.04 * swim, sin(_t * 0.9) * 0.02 * swim + 0.05 * fl * _side)
	if _tail:
		var sway := -sin(_gait - 0.9) * 0.28 * walk
		sway += sin(_swim_clock) * (0.22 + 0.3 * clampf(v / 4.0, 0.0, 1.0)) * swim
		sway += sin(_t * 0.6 + float(cid)) * 0.06 * (1.0 - walk)
		_tail.rotation = Vector3(-0.04 * swim, sway, 0.0)
	if _head:
		var hpitch := _jaw_open * 0.2 + (0.1 if mode == "lunge" else 0.0) + 0.1 * fl
		_head.position = _head_rest
		_head.rotation = Vector3(hpitch, -sin(_gait + 0.4) * 0.08 * walk - sin(_swim_clock + 0.6) * 0.05 * swim, 0.0)
	if _jaw:
		_jaw.transform = Transform3D(_jaw_rest * Basis(Vector3.RIGHT, -_jaw_open * 0.62), _jaw.position)

func _croc_death_pose() -> void:
	var p := clampf(_dead_t / 1.5, 0.0, 1.0)
	var ang := _side * (TAU + PI) * (1.0 - pow(1.0 - p, 3.0))   # one and a half turns about the spine
	model.rotation = Vector3(0.0, 0.0, ang)
	model.position = Vector3(CROC_SPINE_Y * sin(ang), CROC_SPINE_Y * (1.0 - cos(ang)), 0.0)
	var twitch := sin(_dead_t * 9.0) * exp(-_dead_t * 1.2)
	for i in legs.size():
		var l: Node3D = legs[i]
		var s := 1.0 if (_leg_rest[i] as Vector3).x > 0.0 else -1.0
		l.rotation = Vector3(0.0, s * 0.25 * twitch, s * (0.35 + 0.15 * twitch))
	if _tail: _tail.rotation = Vector3(0.0, sin(_dead_t * 5.0) * 0.5 * exp(-_dead_t * 0.8), 0.0)
	if _head: _head.rotation = Vector3(-0.1, 0.0, 0.0)
	if _jaw: _jaw.transform = Transform3D(_jaw_rest * Basis(Vector3.RIGHT, -_jaw_open * 0.62), _jaw.position)

# ------------------------------------------------------------------ octopus poses (client)
## Arms wave and curl from the tentacle mode of the swim shader; they curl up and in around the prey while it
## holds on (grip) and sweep back into a bundle when it jets away (jet) behind a cloud of ink.
func _anim_octopus(dt: float, near: bool) -> void:
	var alive := _dead_t < 0.0
	var v := sqrt(_spd * _spd + _vy * _vy)
	var fl := _flinch_amt()
	if mode != _apex_mode:
		if mode == "flee" and alive: _ink_cloud()
		_apex_mode = mode
	var tsw := 0.0
	var rate := 0.3
	if alive:
		match mode:
			"grab": tsw = 0.5; rate = 1.4
			"reach": tsw = 1.0; rate = 1.3
			"flee": tsw = 1.3; rate = 2.2
			_: tsw = clampf(0.55 + v * 0.3, 0.55, 1.2); rate = clampf(0.6 + v * 0.4, 0.6, 1.6)
		tsw += 0.6 * fl; rate += 1.0 * fl
	_swim_amt = _ease(_swim_amt, tsw, 2.0, dt)
	_swim_rate = _ease(_swim_rate, rate, 2.0, dt)
	_swim_clock = fmod(_swim_clock + dt * _swim_freq * _swim_rate, TAU * 64.0)
	var grip_to := 0.0
	if alive and mode == "grab": grip_to = 1.0
	elif alive and mode == "reach": grip_to = 0.25
	elif not alive: grip_to = 0.35
	_grip = _ease(_grip, grip_to, 4.0 if grip_to > _grip else 2.0, dt)
	_jet = _ease(_jet, 1.0 if (alive and mode == "flee" and v > 1.0) else 0.0, 3.0, dt)
	if not near:
		if _clk_on:
			_clk_on = false
			_swim_mi.set_instance_shader_parameter("clock", -1.0)
		return
	_clk_on = true
	_swim_mi.set_instance_shader_parameter("swim", _swim_amt)
	_swim_mi.set_instance_shader_parameter("clock", _swim_clock)
	_swim_mi.set_instance_shader_parameter("grip", _grip)
	_swim_mi.set_instance_shader_parameter("jet", _jet)
	if not alive:
		var a := smoothstep(0.0, 1.0, _dead_t / 2.0)
		model.position = Vector3.ZERO
		model.rotation = Vector3(0.0, 0.0, 0.5 * a * _side)   # limp, slumped to one side
		return
	model.position = Vector3(0.0, sin(_t * 0.8) * 0.03, 0.0)
	model.rotation = Vector3(-0.3 * _jet + 0.12 * fl, 0.0, sin(_t * 0.5) * 0.03 + 0.08 * fl * _side)

## A cloud of dark ink left in the water where the octopus started to flee (client cosmetic).
func _ink_cloud() -> void:
	if Game.dedicated or get_parent() == null: return
	_ink_n += 1
	if _ink_mesh == null:
		var g := Gradient.new()
		g.set_color(0, Color(1, 1, 1, 1)); g.set_color(1, Color(1, 1, 1, 0))
		var gt := GradientTexture2D.new()
		gt.gradient = g; gt.fill = GradientTexture2D.FILL_RADIAL
		gt.fill_from = Vector2(0.5, 0.5); gt.fill_to = Vector2(1.0, 0.5)
		gt.width = 64; gt.height = 64
		var m := StandardMaterial3D.new()
		m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		m.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
		m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		m.vertex_color_use_as_albedo = true
		m.albedo_texture = gt
		m.albedo_color = Color(0.05, 0.04, 0.07, 0.85)
		_ink_mesh = QuadMesh.new()
		_ink_mesh.size = Vector2(1.2, 1.2)
		_ink_mesh.material = m
	var p := CPUParticles3D.new()
	p.mesh = _ink_mesh
	p.amount = 32
	p.lifetime = 5.0
	p.one_shot = true
	p.explosiveness = 0.85
	p.local_coords = false
	p.emission_shape = CPUParticles3D.EMISSION_SHAPE_SPHERE
	p.emission_sphere_radius = 0.5
	p.direction = Vector3(0.0, 0.3, 1.0)
	p.spread = 75.0
	p.gravity = Vector3(0.0, 0.04, 0.0)
	p.initial_velocity_min = 0.3; p.initial_velocity_max = 1.5
	p.damping_min = 0.6; p.damping_max = 1.2
	p.scale_amount_min = 0.7; p.scale_amount_max = 1.6
	var curve := Curve.new(); curve.add_point(Vector2(0, 0.35)); curve.add_point(Vector2(1, 1.6))
	p.scale_amount_curve = curve
	var ramp := Gradient.new()
	ramp.set_color(0, Color(1, 1, 1, 0.9)); ramp.set_color(1, Color(1, 1, 1, 0.0))
	p.color_ramp = ramp
	get_parent().add_child(p)
	p.global_position = global_position + Vector3(0.0, 0.4, 0.0) + global_transform.basis.z * 0.5
	p.emitting = true
	get_tree().create_timer(6.0).timeout.connect(p.queue_free)

# ================================================================== M19 hazards: jellyfish, lionfish
# --- M19 hazards
## Two reef hazards are creatures (see World "M19 hazards" for spawning and the other two, urchins and clams).
## A jellyfish is a deterministic drifter: where it is follows from its id, the spot and the time it was released
## (m19_home, m19_t0: set by World on every peer from the spawn RPC or the join snapshot) and the clock, so it never
## enters the creature motion stream. It pulses and trails its tentacles (shaders/jelly.gdshader) and stings whoever
## swims or wades into them (checked on that player's own peer: World.m19_jelly_touch). A spear kills it (no loot);
## dead, it goes limp, sinks and fades. A lionfish hovers over its patch of reef (server AI like any fish, streamed):
## a swimmer closer than M19_LION_SPINE_R makes it stop and turn its venomous spines towards them (mode "spines": it
## faces the swimmer head down, so the fan of dorsal spines points at them); touching it stings (World.m19_hazard_fx).
## A spear or an arrow kills it safely; a knife or a fist means touching the spines (player.gd).
const M19_KINDS := ["jellyfish", "lionfish"]
const M19_NO_STREAM := ["jellyfish"]   # kinds the server never sends motion for
const M19_LION_SPINE_R := 1.7          # m from its body to a swimmer's body: spines turned to them
const M19_LION_STING_R := 0.7          # m: touching it
const M19_LION_SCALE := 1.25
const M19_JELLY_VIS := 85.0
var m19_home := Vector3.ZERO           # jellyfish: release spot (all peers)
var m19_t0 := 0.0                      # jellyfish: release time (game clock)
var _m19_pulse := 1.0
var _m19_fan := 0.0
var _m19_mi: MeshInstance3D = null
static var m19_jelly_mat: ShaderMaterial = null

static func _m19_hash(id: int, k: int) -> float:
	return float(posmod(id * 7919 + k * 104729, 1000)) / 1000.0

## Model scale of jellyfish `id` (bell 0.5 - 0.75 m across, tentacles 1.4 - 2.2 m long).
static func m19_jelly_scale(id: int) -> float:
	return 1.1 + 0.6 * _m19_hash(id, 3)

## Where jellyfish `id`, released at `home` at time `t0`, is at time `t`: it drifts with the current (10 - 18 cm/s)
## and wanders slowly around that line, bobbing a little. Every peer computes the same.
static func m19_jelly_pos(id: int, home: Vector3, t0: float, t: float) -> Vector3:
	var h1 := _m19_hash(id, 1)
	var h2 := _m19_hash(id, 2)
	var cur := Structure.CURRENT.normalized()
	var age := maxf(t - t0, 0.0)
	var drift := Vector3(cur.x, 0.0, cur.y) * (0.1 + 0.08 * h1) * age
	var wob := Vector3(sin(t * (0.045 + 0.03 * h1) + h2 * 40.0) * 1.8, sin(t * (0.19 + 0.08 * h2) + h1 * 30.0) * 0.3,
		cos(t * (0.035 + 0.025 * h2) + h1 * 25.0) * 1.8)
	return home + drift + wob

static func m19_jelly_yaw(id: int, t: float) -> float:
	return t * (0.12 * _m19_hash(id, 4) - 0.06) + _m19_hash(id, 5) * TAU

## Distance from point p to the body of a player standing (or swimming) with its feet at `feet` (the capsule axis).
static func m19_body_dist(feet: Vector3, p: Vector3) -> float:
	var y := clampf(p.y, feet.y + 0.32, feet.y + 1.43)
	return p.distance_to(Vector3(feet.x, y, feet.z))

static func m19_jelly_material() -> ShaderMaterial:
	if m19_jelly_mat == null:
		m19_jelly_mat = ShaderMaterial.new()
		m19_jelly_mat.shader = load("res://shaders/jelly.gdshader")
		# --- M19 verify: drawn after the sea surface (priority 0, depth_draw_never), like the light shafts and the
		# plankton sparks: otherwise the surface, sorted nearer, covered every jellyfish whose bell lay over it on
		# screen (from below only the nearest one or the tentacle tips showed). Seen from above the water the shader
		# itself dims and tints them for the water over them (jelly.gdshader "M19 verify").
		m19_jelly_mat.render_priority = 1
		var src := Game.model_mesh("jellyfish")
		if src and src.get_surface_count() > 0 and src.surface_get_material(0) is BaseMaterial3D:
			var b := src.surface_get_material(0) as BaseMaterial3D
			if b.albedo_texture: m19_jelly_mat.set_shader_parameter("albedo_tex", b.albedo_texture)
	return m19_jelly_mat

func _m19_jelly_model() -> void:
	model = Node3D.new()
	add_child(model)
	if Game.dedicated: return   # no visuals on the dedicated server
	var mi := MeshInstance3D.new()
	mi.mesh = Game.model_mesh("jellyfish")
	mi.material_override = m19_jelly_material()
	mi.scale = Vector3.ONE * m19_jelly_scale(cid)
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.visibility_range_end = M19_JELLY_VIS
	mi.set_instance_shader_parameter("phase", _m19_hash(cid, 6) * TAU)
	model.add_child(mi)
	_m19_mi = mi

## Server: alive it is where its drift puts it; dead it sinks.
func _m19_jelly_ai(dt: float, _world) -> void:
	if mode == "dead":
		position.y -= dt * 0.25
		return
	_m19_jelly_place()

func _m19_jelly_place() -> void:
	if m19_t0 == 0.0 and m19_home == Vector3.ZERO: return   # its release data has not come yet
	var t := Game.now()
	position = m19_jelly_pos(cid, m19_home, m19_t0, t)
	rotation.y = m19_jelly_yaw(cid, t)

## Clients: the same drift on the local (synced) clock; a dead one sinks.
func _m19_jelly_client(dt: float) -> void:
	if mode == "dead": position.y -= dt * 0.25
	else: _m19_jelly_place()

## Client cosmetics: the swaying tilt of a drifting bell, a jolt when hit; dead: limp, tipped over, fading.
func _m19_anim_jelly(dt: float, near: bool) -> void:
	if _m19_mi == null: return
	var alive := _dead_t < 0.0
	_m19_pulse = _ease(_m19_pulse, 1.0 if alive else 0.0, 1.2, dt)
	if not near: return
	var fl := _flinch_amt()
	_m19_mi.set_instance_shader_parameter("pulse", _m19_pulse)
	if not alive:
		var a := smoothstep(0.0, 1.0, _dead_t / 3.0)
		_m19_mi.set_instance_shader_parameter("fade", 1.0 - smoothstep(2.0, 7.5, _dead_t))
		model.rotation = Vector3(1.1 * a, 0.0, 0.5 * a * _side)
		return
	var ph := _m19_hash(cid, 7) * TAU
	model.rotation = Vector3(sin(_t * 0.37 + ph) * 0.09 + 0.35 * fl, 0.0, cos(_t * 0.29 + ph) * 0.09 + 0.3 * fl * _side)

## Server: hovers over its reef patch; turns its spines to a swimmer who comes close, stings one who touches it.
func _m19_lion_ai(dt: float, world) -> void:
	var t := Game.now()
	if mode == "dead":
		position.y = lerpf(position.y, Waves.height(position.x, position.z, t) - 0.3, dt * 0.2)
		return
	if home_pos == Vector3.ZERO: home_pos = position
	var near: Node3D = null
	var nd := M19_LION_SPINE_R
	for pl in world.players_node.get_children():
		if pl.dead: continue
		var d := m19_body_dist(pl.global_position, position)
		if d < nd: nd = d; near = pl
	var ground: float = world.terrain_height(position.x, position.z)
	var ty := home_pos.y
	if mode == "flee":   # hit: darts off a few metres, then back to its patch
		var src: Vector3 = near.global_position if near else position + global_transform.basis.z
		var away := position - src; away.y = 0.0
		if away.length() < 0.05: away = Vector3(1, 0, 0)
		_move_toward(position + away.normalized() * 4.0, 1.8, dt, 4.0)
		if mode_t > 3.0: _set_mode("circle")
	elif near != null:
		if mode != "spines": _set_mode("spines")
		target_peer = int(str(near.name))
		speed = lerpf(speed, 0.0, 1.0 - exp(-dt * 4.0))
		var to: Vector3 = near.global_position + Vector3(0.0, 0.9, 0.0) - position
		rotation.y = rotate_toward(rotation.y, atan2(-to.x, -to.z), dt * 2.2)
		position += -global_transform.basis.z * speed * dt
		if nd < M19_LION_STING_R and bite_cd <= 0.0:
			bite_cd = 3.5
			world.m19_hazard_fx(target_peer, "lion")
	else:
		if mode == "spines":
			if mode_t > 1.0:
				_set_mode("circle"); target_peer = 0
		elif not _rest(dt):
			if wander_target == Vector3.ZERO or Vector2(position.x - wander_target.x, position.z - wander_target.z).length() < 0.4 or mode_t > 14.0:
				if wander_target != Vector3.ZERO and randf() < 0.6: rest_t = randf_range(2.0, 7.0)
				mode_t = 0.0
				var a := randf() * TAU
				wander_target = home_pos + Vector3(cos(a), 0.0, sin(a)) * randf_range(0.5, 3.0)
			_move_toward(wander_target, 0.3, dt, 1.2)
	if Vector2(position.x - home_pos.x, position.z - home_pos.z).length() > 6.0:
		var back := home_pos - position; back.y = 0.0
		position += back.normalized() * dt * 0.8
	ground = world.terrain_height(position.x, position.z)
	var hi := Waves.height(position.x, position.z, t) - 0.7
	ty = clampf(ty, minf(ground + 0.35, hi), hi)
	position.y = lerpf(position.y, ty, 1.0 - exp(-dt * 1.5))
	if position.y < ground + 0.25: position.y = minf(ground + 0.25, hi)

## Server: a lionfish that was hit and lives darts away; a jellyfish has no reaction.
func _m19_hit() -> void:
	if kind == "lionfish":
		target_peer = 0
		_set_mode("flee")

## Client cosmetics: a slow hover with rippling fins; in "spines" it stops, tips head down so the fan of dorsal spines
## points at the swimmer, spreads its fins and rocks a little.
func _m19_anim_lion(dt: float, near: bool) -> void:
	_anim_swim(dt, near)
	_m19_fan = _ease(_m19_fan, 1.0 if (_dead_t < 0.0 and mode == "spines") else 0.0, 3.0, dt)
	if not near or _dead_t >= 0.0 or _swim_mi == null: return
	if _m19_fan > 0.01:
		model.rotation.x -= 0.55 * _m19_fan
		model.rotation.z += sin(_t * 1.6) * 0.07 * _m19_fan
		model.position.y += 0.06 * _m19_fan
		_swim_mi.set_instance_shader_parameter("swim", lerpf(_swim_amt, 0.3, _m19_fan))
# --- end M19 hazards

# ================================================================== M22 fauna & taming
# --- M22 fauna
const M22_KINDS := ["dolphin", "whale", "coconut_crab", "tropibird"]
const M22_MILK_CD := 180.0
var m22_tame := 0                 # goats: 0..3 (>= 3: tamed, follows berries/leaves, can be milked)
var m22_milk_t := 0.0             # goats: Game.now() timestamp when next milk is ready
var _m22_leap_cd := 8.0           # dolphin: next jump cooldown
var _m22_spout_cd := 16.0         # whale: next surface blow cooldown
var _m22_spout: GPUParticles3D = null
var _m22_wing_l: Node3D = null
var _m22_wing_r: Node3D = null
var _m22_fly_alt := 0.0           # bird target flight height above ground

func m22_is_tamed() -> bool:
	return kind == "goat" and m22_tame >= 3

func m22_can_milk() -> bool:
	return m22_is_tamed() and Game.now() >= m22_milk_t

func _m22_hit() -> void:
	match kind:
		"dolphin", "whale":
			_set_mode("flee")
		"tropibird":
			_set_mode("fly")
			_m22_fly_alt = 7.0
		"coconut_crab":
			_set_mode("flee" if hp < max_hp * 0.35 else "hunt")

## Server: bottlenose dolphin pod. Swims in pods (shared island_idx = pod id), escorts moving rafts/canoes,
## and periodically leaps cleanly out of the ocean in an arc.
func _m22_dolphin_ai(dt: float, world) -> void:
	var t := Game.now()
	if mode == "dead":
		position.y = lerpf(position.y, Waves.height(position.x, position.z, t) - 0.3, dt * 0.4)
		return
	if home_pos == Vector3.ZERO: home_pos = position
	_m22_leap_cd -= dt
	var surf := Waves.height(position.x, position.z, t)
	if mode == "flee":
		var away := position - home_pos; away.y = 0.0
		if away.length() < 0.1: away = Vector3(1, 0, 0)
		_move_toward(position + away.normalized() * 14.0, 9.0, dt, 3.2)
		position.y = lerpf(position.y, surf - 1.4, dt * 2.5)
		if mode_t > 8.0: _set_mode("circle")
		return
	# Pod cohesion + escort nearest moving raft/canoe within 65 m
	var pod_c := Vector3.ZERO
	var pod_n := 0
	for other in world.creatures.values():
		if other != self and other.kind == "dolphin" and other.island_idx == island_idx and other.mode != "dead":
			pod_c += other.position; pod_n += 1
	var escort: Structure = null
	var best_r := 65.0
	for s in world.structures.values():
		if is_instance_valid(s) and not s.is_land:
			var d: float = s.global_position.distance_to(position)
			if d < best_r: best_r = d; escort = s
	if mode == "leap":
		var lp := clampf(mode_t / 1.25, 0.0, 1.0)
		var fwd := -global_transform.basis.z; fwd.y = 0.0
		if fwd.length() > 0.01: position += fwd.normalized() * 7.8 * dt
		position.y = surf - 0.55 + sin(lp * PI) * 2.65
		if mode_t >= 1.25:
			_m22_leap_cd = randf_range(7.0, 14.0)
			_set_mode("circle")
		return
	var target := wander_target
	var spd := 4.4
	if escort != null and escort.vel.length() > 0.6:
		var ang := float(cid % 5) * 1.1 + t * 0.35
		var ev := Vector3(escort.vel.x, 0.0, escort.vel.y).normalized()
		target = escort.global_position + ev * 9.0 + Vector3(cos(ang) * 7.0, 0.0, sin(ang) * 7.0)
		spd = clampf(escort.vel.length() + 1.8, 4.2, 7.5)
	else:
		if wander_target == Vector3.ZERO or Vector2(position.x - wander_target.x, position.z - wander_target.z).length() < 6.0 or mode_t > 24.0:
			var a := randf() * TAU
			var r := randf_range(35.0, 120.0)
			wander_target = home_pos + Vector3(cos(a) * r, 0.0, sin(a) * r)
			mode_t = 0.0
		target = wander_target
	if pod_n > 0:
		target = target.lerp(pod_c / float(pod_n), 0.30)
	_move_toward(target, spd, dt, 2.2)
	if world.terrain_height(position.x, position.z) > -3.5:
		rotation.y += dt * 2.8
		position += global_transform.basis.z * dt * 4.0
	position.y = lerpf(position.y, surf - 0.65, dt * 2.4)
	if _m22_leap_cd <= 0.0 and world.terrain_height(position.x, position.z) < -6.0:
		_set_mode("leap")

## Server: humpback whale cruising deep open sea far from islands, surfacing to spout periodically.
func _m22_whale_ai(dt: float, world) -> void:
	var t := Game.now()
	if mode == "dead":
		position.y = lerpf(position.y, Waves.height(position.x, position.z, t) - 0.8, dt * 0.2)
		return
	if home_pos == Vector3.ZERO: home_pos = position
	_m22_spout_cd -= dt
	orbit_a += dt * (0.016 if (cid % 2 == 0) else -0.016)
	var rad := 160.0 + float(cid % 3) * 45.0
	var goal := home_pos + Vector3(cos(orbit_a) * rad, 0.0, sin(orbit_a) * rad)
	var spd := 4.8 if mode == "flee" else 2.8
	_move_toward(goal, spd, dt, 0.45)
	if world.terrain_height(position.x, position.z) > -14.0:
		orbit_a += dt * 0.25
		var out := Vector3(position.x, 0.0, position.z).normalized()
		if out.length() > 0.1: position += out * dt * 4.0
	var surf := Waves.height(position.x, position.z, t)
	if mode == "flee" and mode_t > 12.0:
		_set_mode("circle")
	elif mode == "spout":
		position.y = lerpf(position.y, surf - 0.55, dt * 1.2)
		if mode_t > 4.2:
			_m22_spout_cd = randf_range(18.0, 28.0)
			_set_mode("circle")
	else:
		position.y = lerpf(position.y, surf - 2.4, dt * 0.8)
		if _m22_spout_cd <= 0.0 and world.terrain_height(position.x, position.z) < -14.0:
			_set_mode("spout")

## Server: palm coconut crab on beach/jungle islands. Defends itself when cornered or struck.
func _m22_coco_crab_ai(dt: float, world) -> void:
	if mode == "dead": return
	var isl: Island = world.islands[island_idx]
	var near_pl = null
	var nd := 4.5
	for pl in world.players_node.get_children():
		if not pl.dead and not pl.swimming:
			var d: float = pl.global_position.distance_to(position)
			if d < nd: nd = d; near_pl = pl
	if mode == "flee":
		var src: Vector3 = near_pl.global_position if near_pl else position - global_transform.basis.z
		var away: Vector3 = position - src; away.y = 0.0
		_move_toward(position + away.normalized() * 5.0, 2.4, dt, 5.0)
		if mode_t > 5.0: _set_mode("circle")
	elif near_pl != null and (mode == "hunt" or nd < 3.2):
		rest_t = 0.0
		target_peer = int(str(near_pl.name))
		if mode != "hunt": _set_mode("hunt")
		var d := _move_toward(near_pl.global_position, 2.1, dt, 4.5)
		if d < 1.55 and bite_cd <= 0.0:
			bite_cd = 2.0
			world.damage_player(target_peer, 10.0, "Краб-кокосник")
	else:
		if mode == "hunt": _set_mode("circle")
		if not _rest(dt):
			if wander_target == Vector3.ZERO or Vector2(position.x - wander_target.x, position.z - wander_target.z).length() < 0.7 or mode_t > 10.0:
				if wander_target != Vector3.ZERO and randf() < 0.65: rest_t = randf_range(2.0, 6.0)
				mode_t = 0.0
				if not isl.spawn_points.is_empty():
					wander_target = isl.position + isl.spawn_points[randi() % isl.spawn_points.size()]
			_move_toward(wander_target, 0.9, dt, 2.8)
	var h := isl.height_world(position.x, position.z)
	if h < 0.15:
		var back := isl.position - position; back.y = 0.0
		position += back.normalized() * dt * 2.5
		h = isl.height_world(position.x, position.z)
	position.y = h

## Server: tropical island bird. Forages on island ground, flushes into flight on player proximity or sprint noise.
func _m22_bird_ai(dt: float, world) -> void:
	if mode == "dead":
		if island_idx >= 0 and island_idx < world.islands.size():
			var gh_d: float = world.islands[island_idx].height_world(position.x, position.z)
			position.y = lerpf(position.y, gh_d, dt * 4.0)
		return
	var isl: Island = world.islands[island_idx]
	var gh: float = isl.height_world(position.x, position.z)
	if mode == "fly":
		orbit_a += dt * 1.15
		var rad := clampf(isl.radius * 0.55, 8.0, 26.0)
		var goal := isl.position + Vector3(cos(orbit_a) * rad, 0.0, sin(orbit_a) * rad)
		_move_toward(goal, 6.8, dt, 3.2)
		var want_y := maxf(gh, 1.0) + _m22_fly_alt * sin(clampf(mode_t / 6.0, 0.0, 1.0) * PI)
		position.y = lerpf(position.y, want_y, dt * 3.5)
		if mode_t > 6.0 and gh > 0.4:
			_set_mode("circle")
			wander_target = Vector3.ZERO
			rest_t = randf_range(2.0, 5.0)
		return
	# Startle check: wider radius when a player sprints (noise)
	var spooked := false
	for pl in world.players_node.get_children():
		if pl.dead: continue
		var d: float = pl.global_position.distance_to(position)
		var r := 13.0 if pl.velocity.length() > 5.0 else 6.5
		if d < r: spooked = true; break
	if spooked:
		_m22_fly_alt = randf_range(5.5, 9.0)
		orbit_a = atan2(position.z - isl.position.z, position.x - isl.position.x)
		_set_mode("fly")
		return
	if not _rest(dt):
		if wander_target == Vector3.ZERO or Vector2(position.x - wander_target.x, position.z - wander_target.z).length() < 0.6 or mode_t > 9.0:
			if wander_target != Vector3.ZERO and randf() < 0.7: rest_t = randf_range(2.0, 6.0)
			mode_t = 0.0
			if not isl.spawn_points.is_empty():
				wander_target = isl.position + isl.spawn_points[randi() % isl.spawn_points.size()]
		_move_toward(wander_target, 1.1, dt, 3.5)
	if gh < 0.3:
		var back := isl.position - position; back.y = 0.0
		position += back.normalized() * dt * 2.0
		gh = isl.height_world(position.x, position.z)
	position.y = gh

## Client cosmetic: whale blowhole water spout particles (never on dedicated server).
func _m22_make_spout() -> void:
	var gp := GPUParticles3D.new()
	gp.name = "WhaleSpout"
	gp.amount = 70
	gp.lifetime = 1.9
	gp.local_coords = false
	gp.emitting = false
	gp.position = Vector3(0.0, 1.35, -3.5)
	gp.visibility_aabb = AABB(Vector3(-8, -2, -8), Vector3(16, 18, 16))
	var pm := ParticleProcessMaterial.new()
	pm.direction = Vector3(0, 1, 0)
	pm.spread = 16.0
	pm.initial_velocity_min = 9.0
	pm.initial_velocity_max = 13.5
	pm.gravity = Vector3(0, -5.2, 0)
	pm.scale_min = 0.7
	pm.scale_max = 2.4
	gp.process_material = pm
	var q := QuadMesh.new(); q.size = Vector2(1.15, 1.15)
	var mat := StandardMaterial3D.new()
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.albedo_color = Color(0.94, 0.98, 1.0, 0.72)
	var gt := GradientTexture2D.new()
	gt.width = 32; gt.height = 32
	gt.fill = GradientTexture2D.FILL_RADIAL
	gt.fill_from = Vector2(0.5, 0.5); gt.fill_to = Vector2(1.0, 0.5)
	var gr := Gradient.new()
	gr.set_color(0, Color(1, 1, 1, 1)); gr.set_color(1, Color(1, 1, 1, 0))
	gt.gradient = gr
	mat.albedo_texture = gt
	q.material = mat
	gp.draw_pass_1 = q
	model.add_child(gp)
	_m22_spout = gp

## Client cosmetic: cetacean pitch along vertical arc (dolphin leap) + whale blowhole spout.
func _m22_anim_cetacean(dt: float, near: bool) -> void:
	_anim_swim(dt, near)
	if not near: return
	if _dead_t < 0.0:
		var pitch := clampf(_vy * 0.14, -0.75, 0.75)
		model.rotation.x = _ease(model.rotation.x, pitch, 6.0, dt)
	if kind == "whale" and _m22_spout != null:
		var spouting := _dead_t < 0.0 and mode == "spout"
		if _m22_spout.emitting != spouting:
			_m22_spout.emitting = spouting
			if spouting: Game.sfx("splash", global_position + Vector3(0, 2.0, 0), -4.0, 0.45, 280.0)

## Client cosmetic: tropical island bird flapping wings in flight, folded wings + bobbing hop on ground.
func _m22_anim_bird(dt: float, near: bool) -> void:
	if not near: return
	if _dead_t >= 0.0:
		var a := smoothstep(0.0, 1.0, _dead_t / 0.5)
		model.rotation = Vector3(0.0, 0.0, a * 1.45 * _side)
		model.position.y = 0.06 * a
		return
	var flying := mode == "fly"
	var fl := _flinch_amt()
	if flying:
		var flap := sin(_t * 17.0) * 0.85
		if _m22_wing_l: _m22_wing_l.rotation = Vector3(0.0, 0.0, flap)
		if _m22_wing_r: _m22_wing_r.rotation = Vector3(0.0, 0.0, -flap)
		model.rotation = Vector3(clampf(_vy * 0.12, -0.4, 0.45), 0.0, clampf(_yaw_rate * 0.22, -0.45, 0.45))
		model.position.y = sin(_t * 17.0 - 0.5) * 0.04
	else:
		if _m22_wing_l: _m22_wing_l.rotation = Vector3(0.12, -0.35, -1.05)
		if _m22_wing_r: _m22_wing_r.rotation = Vector3(0.12, 0.35, 1.05)
		var hop := absf(sin(_t * 9.0)) * clampf(_spd / 1.0, 0.0, 1.0)
		model.position.y = hop * 0.07
		model.rotation = Vector3(0.15 * hop + fl * 0.3, sin(_t * 1.4) * 0.12, 0.0)
	if _tail: _tail.rotation.x = sin(_t * (6.0 if flying else 2.2)) * 0.18
# --- end M22 fauna
