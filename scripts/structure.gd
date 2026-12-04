class_name Structure
extends AnimatableBody3D
## A raft (floating, moving) or a land base (static). Pieces live on a half-cell grid:
## cell centres at even (hx, hz), edges where exactly one coordinate is odd.

var sid := 0
var is_land := false
var pieces := {}     # key -> {"kind", "hp", "rot", "data"}
var _nodes := {}     # key -> Array[Node]

# motion state (rafts)
var pos2 := Vector2.ZERO
var base_y := 0.0      # land bases: fixed height
var yaw := 0.0
var vel := Vector2.ZERO
var yaw_rate := 0.0
var throttle := 0      # -1..3
var steer := 0.0
var controller := 0    # peer id at helm
var _snap := {}        # last server state for clients
var _bob := 0.0
var _send_acc := 0.0
var _foundations := 0
var _sails := 0
var _bows := 0
var _sterns := 0
var _outriggers := 0
var _anchor_down := false
var _cached_cells := []
var _helm_rot := 0
var _motors := []
var motor_running := false
var _fuel_sync := 0.0
var _engine_snd: AudioStreamPlayer3D
var _smoke: CPUParticles3D
var _m17_fx := {}      # --- M17 cooking: key -> cosmetic nodes of a cooking station / trap (clients only)
var _m17_fx_t := 0.0

const CURRENT := Vector2(1.0, 0.3)

func _ready() -> void:
	sync_to_physics = true
	collision_layer = 2
	collision_mask = 0
	set_process(false)   # --- M17 cooking: _process only runs while a cooking station / trap shows effects

static func key_of(hx: int, lvl: int, hz: int, slot: String) -> String:
	return "%d,%d,%d,%s" % [hx, lvl, hz, slot]

static func parse_key(k: String) -> Array:
	var p := k.split(",")
	return [int(p[0]), int(p[1]), int(p[2]), p[3]]

func local_pos_of(hx: int, lvl: int, hz: int) -> Vector3:
	return Vector3(hx * Game.CELL * 0.5, lvl * Game.LEVEL_H, hz * Game.CELL * 0.5)

func piece_transform(k: String, rot: int) -> Transform3D:
	var p := parse_key(k)
	var b := Basis()
	if p[3] == "w":
		if posmod(p[0], 2) == 1: b = Basis(Vector3.UP, PI / 2)
	else:
		b = Basis(Vector3.UP, rot * PI / 2)
	return Transform3D(b, local_pos_of(p[0], p[1], p[2]))

# ------------------------------------------------------------------ pieces
func set_piece(k: String, kind: String, rot: int, hp: float, data: Dictionary) -> void:
	if pieces.has(k): _remove_nodes(k)
	pieces[k] = {"kind": kind, "hp": hp, "rot": rot, "data": data}
	_build_nodes(k)
	_recount()
	if k.ends_with(",w"): _m17_trophy_refresh(k)   # --- M17 apex: a trophy board backing onto this edge

func remove_piece(k: String) -> void:
	if not pieces.has(k): return
	_remove_nodes(k)
	pieces.erase(k)
	_recount()
	if k.ends_with(",w"): _m17_trophy_refresh(k)   # --- M17 apex

func _remove_nodes(k: String) -> void:
	_m17_fx.erase(k)   # --- M17 cooking
	if _nodes.has(k):
		for n in _nodes[k]:
			if is_instance_valid(n): n.queue_free()
		_nodes.erase(k)

func _build_nodes(k: String) -> void:
	var pc: Dictionary = pieces[k]
	var kind: String = pc["kind"]
	var def: Dictionary = Items.PIECES[kind]
	var xf := piece_transform(k, pc["rot"])
	var list := []
	var mi := MeshInstance3D.new()
	mi.mesh = Game.model_mesh("wall_door" if kind == "door" else kind)
	if kind == "outrigger":
		# point the float away from the hull
		var pp := parse_key(k)
		var inner: String = key_of(pp[0] + 1, pp[1], pp[2], "f") if posmod(pp[0], 2) == 1 else key_of(pp[0], pp[1], pp[2] + 1, "f")
		if not (pieces.has(inner) and Items.is_hull(pieces[inner]["kind"])):
			xf = xf * Transform3D(Basis(Vector3.UP, PI), Vector3.ZERO)
	if kind == "fish_trap": xf = _m17_trap_xf(k, xf)   # --- M17 cooking: hangs over the raft edge into the water
	mi.transform = xf
	mi.set_meta("piece_key", k)
	var paint_i: int = int(pc["data"].get("paint", 0))   # --- M24 base comfort: painted tint
	if paint_i > 0 and not Game.dedicated:
		_m24_apply_paint(mi, paint_i)
	add_child(mi)
	list.append(mi)
	for sh in shapes_for(kind):
		var cs := CollisionShape3D.new()
		cs.shape = sh[0]
		cs.transform = xf * sh[1]
		cs.set_meta("piece_key", k)
		add_child(cs)
		list.append(cs)
	# extras
	match kind:
		"campfire":
			var l := OmniLight3D.new()
			l.light_color = Color(1.0, 0.6, 0.25); l.light_energy = 2.2; l.omni_range = 9.0
			l.shadow_enabled = false
			l.position = xf.origin + Vector3(0, 0.7, 0)
			l.set_script(preload("res://scripts/flicker.gd"))
			add_child(l); list.append(l)
			var fire := _make_fire()
			fire.position = xf.origin + Vector3(0, 0.15, 0)
			add_child(fire); list.append(fire)
		"smelter":
			var l := OmniLight3D.new()
			l.light_color = Color(1.0, 0.5, 0.2); l.light_energy = 1.4; l.omni_range = 5.0
			l.position = xf.origin + Vector3(0, 0.4, 0) + xf.basis * Vector3(0, 0, 0.6)
			l.set_script(preload("res://scripts/flicker.gd"))
			add_child(l); list.append(l)
		"net":
			var items: Dictionary = pc["data"].get("items", {})
			if not items.is_empty():
				var bundle := MeshInstance3D.new()
				bundle.mesh = Game.model_mesh("barrel" if items.size() > 2 else "plank")
				bundle.transform = xf * Transform3D(Basis().scaled(Vector3.ONE * 0.6), Vector3(0, -0.2, 0.25))
				add_child(bundle); list.append(bundle)
		"door":
			var open: bool = pc["data"].get("open", false)
			var panel_xf := Transform3D(Basis(Vector3.UP, -PI / 2 if open else 0.0), Vector3(-0.55, 0, 0))
			var panel_off := Transform3D(Basis(), Vector3(0.55, 0, 0))
			var pmi := MeshInstance3D.new()
			pmi.mesh = Game.model_mesh("door_panel")
			pmi.transform = xf * panel_xf * panel_off
			pmi.set_meta("piece_key", k)
			add_child(pmi); list.append(pmi)
			var pcs := CollisionShape3D.new()
			var pb := BoxShape3D.new(); pb.size = Vector3(1.1, 2.2, 0.08)
			pcs.shape = pb
			pcs.transform = xf * panel_xf * panel_off * Transform3D(Basis(), Vector3(0, 1.12, 0))
			pcs.set_meta("piece_key", k)
			add_child(pcs); list.append(pcs)
		"torch":
			var l := OmniLight3D.new()
			l.light_color = Color(1.0, 0.62, 0.3); l.light_energy = 1.6; l.omni_range = 8.0
			l.position = xf.origin + Vector3(0, 1.5, 0)
			l.set_script(preload("res://scripts/flicker.gd"))
			add_child(l); list.append(l)
			var fire := _make_fire()
			fire.scale = Vector3.ONE * 0.35
			fire.position = xf.origin + Vector3(0, 1.4, 0)
			add_child(fire); list.append(fire)
		"lantern":
			var l := OmniLight3D.new()
			l.light_color = Color(1.0, 0.82, 0.55); l.light_energy = 2.2; l.omni_range = 12.0
			l.position = xf.origin + xf.basis * Vector3(0, 1.3, -0.38)
			add_child(l); list.append(l)
		"wall_lamp":   # --- M24 base comfort: toggleable warm oil lamp
			if not Game.dedicated and bool(pc["data"].get("lit", true)):
				var l := OmniLight3D.new()
				l.light_color = Color(1.0, 0.78, 0.42); l.light_energy = 2.4; l.omni_range = 11.0
				l.position = xf.origin + xf.basis * Vector3(0.24, 1.06, 0.0)
				add_child(l); list.append(l)
		"rain_catcher":
			var w: float = float(pc["data"].get("water", 0.0))
			if w >= 1.0:
				var disc := MeshInstance3D.new()
				var cm := CylinderMesh.new(); cm.top_radius = 0.32; cm.bottom_radius = 0.32; cm.height = 0.01
				var wm := StandardMaterial3D.new(); wm.albedo_color = Color(0.35, 0.6, 0.75, 0.8); wm.roughness = 0.05
				wm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
				cm.material = wm
				disc.mesh = cm
				disc.transform = xf * Transform3D(Basis(), Vector3(0, 0.88 + minf(w, 4.0) * 0.025, 0))
				add_child(disc); list.append(disc)
		"spit_roast", "smoker", "fish_trap", "crab_trap":   # --- M17 cooking: fire, smoke, food on the spit, the catch
			if not Game.dedicated: _m17_fx_build(k, xf, list)
		"trophy_mount":   # --- M17 apex: on the wall behind it or on a post, with the mounted trophy
			_m17_trophy_build(k, pc, xf, mi, list)
		"canoe":   # --- M18 verify: keeps the sea surface out of the open hull (cosmetic)
			if not Game.dedicated: _m18_lid_build(xf, list)
		"crop_plot":
			if pc["data"].get("planted", -1.0) >= 0.0:
				var plant := MeshInstance3D.new()
				plant.mesh = Game.model_mesh("crop_plant")
				var grown := crop_progress(pc["data"])
				plant.transform = xf * Transform3D(Basis().scaled(Vector3.ONE * lerpf(0.3, 1.3, grown)), Vector3(0, 0.3, 0))
				plant.set_meta("crop_plant", true)
				add_child(plant); list.append(plant)
	_nodes[k] = list

static func crop_progress(data: Dictionary) -> float:
	var t0: float = float(data.get("planted", -1.0))
	if t0 < 0.0: return 0.0
	var boost: float = float(data.get("boost", 0.0))   # --- M22 farm: watered crops accumulate bonus growth seconds
	return clampf((Game.now() - t0 + boost) / 240.0, 0.0, 1.0)

static func m22_crop_watered(data: Dictionary) -> bool:
	return float(data.get("water", 0.0)) > 1.0

# --- M24 base comfort: paint palette & shark net query
const M24_PAINTS := [
	Color(1.0, 1.0, 1.0),
	Color(0.46, 0.90, 0.90),   # 1: turquoise
	Color(0.98, 0.58, 0.48),   # 2: coral
	Color(0.98, 0.84, 0.48),   # 3: warm ochre
	Color(0.48, 0.68, 0.96),   # 4: sea blue
	Color(0.52, 0.86, 0.54),   # 5: palm emerald
]
const M24_PAINT_NAMES := ["Натуральный", "Бирюзовый", "Коралловый", "Охра", "Морской синий", "Изумрудный"]

static func _m24_apply_paint(mi: MeshInstance3D, idx: int) -> void:
	if mi == null or mi.mesh == null or idx <= 0: return
	var tint: Color = M24_PAINTS[idx % M24_PAINTS.size()]
	for si in mi.mesh.get_surface_count():
		var src := mi.mesh.surface_get_material(si)
		var m: StandardMaterial3D = (src.duplicate() as StandardMaterial3D) if src is StandardMaterial3D else StandardMaterial3D.new()
		m.albedo_color = m.albedo_color * tint
		mi.set_surface_override_material(si, m)

var m24_moored := false   # --- M24 base comfort: moored to a boat_dock (clears when player boards / sails)

func m24_has_shark_net() -> bool:
	for pc in pieces.values():
		if str(pc["kind"]) == "shark_net": return true
	return false
# --- end M24 base comfort

func _make_fire() -> Node3D:
	return _make_fire_static()

static func _make_fire_static() -> Node3D:
	var p := CPUParticles3D.new()
	p.amount = 24
	p.lifetime = 0.8
	p.emission_shape = CPUParticles3D.EMISSION_SHAPE_SPHERE
	p.emission_sphere_radius = 0.15
	p.direction = Vector3.UP
	p.spread = 12.0
	p.gravity = Vector3(0, 1.5, 0)
	p.initial_velocity_min = 0.3; p.initial_velocity_max = 0.8
	p.scale_amount_min = 0.25; p.scale_amount_max = 0.45
	var curve := Curve.new(); curve.add_point(Vector2(0, 1)); curve.add_point(Vector2(1, 0))
	p.scale_amount_curve = curve
	var q := QuadMesh.new(); q.size = Vector2(0.5, 0.5)
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	m.albedo_color = Color(1.0, 0.55, 0.15, 0.8)
	m.vertex_color_use_as_albedo = true
	q.material = m
	p.mesh = q
	var g := Gradient.new()
	g.set_color(0, Color(1, 0.85, 0.4, 1)); g.set_color(1, Color(0.9, 0.2, 0.05, 0))
	p.color_ramp = g
	return p

static func shapes_for(kind: String) -> Array:
	var def: Dictionary = Items.PIECES[kind]
	var out := []
	if def.get("stairs", false):
		var ang := atan2(Game.LEVEL_H, 2.0)
		var len := sqrt(4.0 + Game.LEVEL_H * Game.LEVEL_H)
		var b := BoxShape3D.new(); b.size = Vector3(1.5, 0.15, len)
		out.append([b, Transform3D(Basis(Vector3.RIGHT, ang), Vector3(0, Game.LEVEL_H * 0.5, 0))])
		return out
	if def.get("door", false):
		var s1 := BoxShape3D.new(); s1.size = Vector3(0.45, 3.0, 0.16)
		out.append([s1, Transform3D(Basis(), Vector3(-0.78, 1.5, 0))])
		out.append([s1, Transform3D(Basis(), Vector3(0.78, 1.5, 0))])
		var s2 := BoxShape3D.new(); s2.size = Vector3(1.2, 0.75, 0.16)
		out.append([s2, Transform3D(Basis(), Vector3(0, 2.62, 0))])
		return out
	var b := BoxShape3D.new(); b.size = def["box"]
	out.append([b, Transform3D(Basis(), Vector3(0, def["box_y"], 0))])
	return out

func _recount() -> void:
	_foundations = 0; _sails = 0; _anchor_down = false; _bows = 0; _sterns = 0; _outriggers = 0
	_motors = []
	_cached_cells = []
	for k in pieces:
		var kind: String = pieces[k]["kind"]
		if Items.is_hull(kind):
			_foundations += 1
			var p := parse_key(k)
			_cached_cells.append(Vector2(p[0], p[2]))
			if kind == "hull_bow": _bows += 1
			elif kind == "hull_stern": _sterns += 1
		elif kind == "sail": _sails += 1
		elif kind == "big_sail": _sails += 2
		elif kind == "outrigger": _outriggers += 1
		elif kind == "helm": _helm_rot = pieces[k]["rot"]
		elif kind == "motor": _motors.append(k)
		elif kind == "anchor" and pieces[k]["data"].get("down", false): _anchor_down = true
	var was18 := _m18_canoe   # --- M18 boats
	_m18_canoe = pieces.size() == 1 and str(pieces.get(M18_CANOE_KEY, {}).get("kind", "")) == "canoe"   # --- M18 boats
	if _m18_canoe and not was18 and is_inside_tree(): _m18_canoe_transform()   # --- M18 boats: seats are right at once

func has_helm() -> bool:
	for k in pieces:
		if pieces[k]["kind"] == "helm": return true
	return false

func foundation_count() -> int:
	return _foundations

func sail_count() -> int:
	return _sails

func anchored() -> bool:
	return _anchor_down

# ------------------------------------------------------------------ placement rules
func can_place(k: String, kind: String) -> bool:
	if pieces.has(k): return false
	if _m18_canoe or Items.PIECES.get(kind, {}).get("boat", false): return false   # --- M18 boats: nothing is built on or as a canoe
	var m17 := _m17_can_place(k, kind)   # --- M17 cooking: free-standing stations and traps
	if m17 >= 0: return m17 == 1
	var p := parse_key(k)
	var hx: int = p[0]; var lvl: int = p[1]; var hz: int = p[2]; var slot: String = p[3]
	var def: Dictionary = Items.PIECES[kind]
	if def["slot"] != slot: return false
	if def.get("raft_only", false) and is_land: return false
	if lvl < 0 or lvl > 6: return false
	match slot:
		"f":
			if posmod(hx, 2) != 0 or posmod(hz, 2) != 0: return false
			if Items.is_hull(kind):
				if lvl != 0: return false
				if pieces.is_empty(): return true
				for d in [Vector2i(2, 0), Vector2i(-2, 0), Vector2i(0, 2), Vector2i(0, -2)]:
					if pieces.has(key_of(hx + d.x, 0, hz + d.y, "f")) and Items.is_hull(pieces[key_of(hx + d.x, 0, hz + d.y, "f")]["kind"]):
						return true
				# land bases may start a new foundation island anywhere nearby
				return is_land and pieces.size() < 2
			if lvl == 0:
				return is_land  # floors on the ground for land bases
			for e in [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]:
				if pieces.has(key_of(hx + e.x, lvl - 1, hz + e.y, "w")): return true
			for d in [Vector2i(2, 0), Vector2i(-2, 0), Vector2i(0, 2), Vector2i(0, -2)]:
				if pieces.has(key_of(hx + d.x, lvl, hz + d.y, "f")): return true
			return false
		"w":
			if posmod(hx + hz, 2) != 1: return false
			var c1: Vector2i; var c2: Vector2i
			if posmod(hx, 2) == 1:
				c1 = Vector2i(hx - 1, hz); c2 = Vector2i(hx + 1, hz)
			else:
				c1 = Vector2i(hx, hz - 1); c2 = Vector2i(hx, hz + 1)
			if pieces.has(key_of(c1.x, lvl, c1.y, "f")) or pieces.has(key_of(c2.x, lvl, c2.y, "f")): return true
			if lvl > 0 and pieces.has(key_of(hx, lvl - 1, hz, "w")): return true
			return false
		"o":
			if posmod(hx, 2) != 0 or posmod(hz, 2) != 0: return false
			return pieces.has(key_of(hx, lvl, hz, "f"))
	return false

func world_to_grid(local: Vector3) -> Vector3:
	return Vector3(local.x / (Game.CELL * 0.5), local.y / Game.LEVEL_H, local.z / (Game.CELL * 0.5))

# ------------------------------------------------------------------ motion
func setup_motion(p: Vector2, y: float, yw: float) -> void:
	pos2 = p; base_y = y; yaw = yw
	_apply_transform(0.0)

func _apply_transform(_dt: float) -> void:
	if _m18_canoe:   # --- M18 boats: a light hull rides the waves its own way
		_m18_canoe_transform()
		return
	var t := Game.now()
	var y := base_y
	var tilt := Basis()
	if not is_land:
		var h := Waves.height(pos2.x, pos2.y, t)
		var fwd := Vector2(sin(yaw), cos(yaw))
		var right := Vector2(fwd.y, -fwd.x)
		var size := 2.0 + sqrt(float(maxi(_foundations, 1)))
		var hf := Waves.height(pos2.x + fwd.x * size, pos2.y + fwd.y * size, t)
		var hb := Waves.height(pos2.x - fwd.x * size, pos2.y - fwd.y * size, t)
		var hr := Waves.height(pos2.x + right.x * size, pos2.y + right.y * size, t)
		var hl := Waves.height(pos2.x - right.x * size, pos2.y - right.y * size, t)
		var avg := (h * 2.0 + hf + hb + hr + hl) / 6.0
		y = avg * 0.8 + 0.28
		var stab := 0.4 if _outriggers > 0 else 1.0
		var pitch := clampf(atan((hf - hb) / (2.0 * size)) * 0.5, -0.05, 0.05) * stab
		var roll := clampf(atan((hr - hl) / (2.0 * size)) * 0.5, -0.05, 0.05) * stab
		tilt = Basis(Vector3.RIGHT, -pitch) * Basis(Vector3.FORWARD, roll)
	global_transform = Transform3D(Basis(Vector3.UP, yaw) * tilt, Vector3(pos2.x, y, pos2.y))

func _physics_process(dt: float) -> void:
	if is_land:
		return
	if Game.is_server():
		_server_motion(dt)
		_send_acc += dt
		if _send_acc > 0.1:
			_send_acc = 0.0
			Game.net_note("raft_state", [sid, pos2, yaw, vel, yaw_rate, Game.now(), throttle, motor_running])   # --- M17 net
			get_parent().get_parent().raft_state.rpc(sid, pos2, yaw, vel, yaw_rate, Game.now(), throttle, motor_running)
	else:
		pos2 += vel * dt
		yaw += yaw_rate * dt
		if not _snap.is_empty():
			var age: float = Game.now() - _snap["t"]
			var target: Vector2 = _snap["p"] + _snap["v"] * age
			var tyaw: float = _snap["y"] + _snap["r"] * age
			if pos2.distance_to(target) > 6.0: pos2 = target
			else: pos2 = pos2.lerp(target, 1.0 - exp(-dt * 2.5))
			yaw = lerp_angle(yaw, tyaw, 1.0 - exp(-dt * 2.5))
	_apply_transform(dt)
	_engine_fx()

func _engine_fx() -> void:
	if Game.dedicated: return   # sound and smoke are client-side cosmetics
	var on := motor_running and not _motors.is_empty()
	if on and _engine_snd == null:
		_engine_snd = AudioStreamPlayer3D.new()
		var st: AudioStreamWAV = Game.stream("engine_loop").duplicate()
		st.loop_mode = AudioStreamWAV.LOOP_FORWARD; st.loop_end = int(st.get_length() * st.mix_rate)
		_engine_snd.stream = st; _engine_snd.unit_size = 8.0; _engine_snd.volume_db = -6.0; _engine_snd.bus = &"World"
		add_child(_engine_snd); _engine_snd.play()
		_smoke = CPUParticles3D.new()
		_smoke.amount = 20; _smoke.lifetime = 2.0; _smoke.gravity = Vector3(0, 1.2, 0)
		_smoke.initial_velocity_min = 0.3; _smoke.initial_velocity_max = 0.6
		_smoke.scale_amount_min = 0.3; _smoke.scale_amount_max = 0.7
		var q := SphereMesh.new(); q.radius = 0.15; q.height = 0.3
		var m := StandardMaterial3D.new(); m.albedo_color = Color(0.3, 0.3, 0.3, 0.5)
		m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA; q.material = m
		_smoke.mesh = q
		add_child(_smoke)
	if _engine_snd:
		if not on:
			_engine_snd.queue_free(); _engine_snd = null
			_smoke.queue_free(); _smoke = null
		else:
			_engine_snd.pitch_scale = 0.8 + 0.15 * throttle
			var mk: String = _motors[0]
			var xf := piece_transform(mk, pieces[mk]["rot"])
			_engine_snd.position = xf.origin
			_smoke.position = xf.origin + xf.basis * Vector3(0.25, 1.2, -0.25)

func apply_snapshot(p: Vector2, yw: float, v: Vector2, r: float, t: float) -> void:
	_snap = {"p": p, "y": yw, "v": v, "r": r, "t": t}
	vel = v; yaw_rate = r

func _server_motion(dt: float) -> void:
	var world = get_parent().get_parent()
	if _m18_canoe:   # --- M18 boats: paddled by its seated players
		_m18_canoe_motion(dt, world)
		return
	if controller != 0 and throttle != 0: m24_moored = false   # --- M24: unmoor on departure
	var cur := CURRENT.normalized() * 0.45
	var target_v := Vector2.ZERO if (_anchor_down or m24_moored) else cur
	var ha := yaw + _helm_rot * PI / 2.0
	var fwd := Vector2(-sin(ha), -cos(ha))  # helm faces -Z
	var mass := sqrt(float(maxi(_foundations, 1)))
	if controller != 0 and not world.players_node.has_node(str(controller)):
		controller = 0
	if controller == 0:
		throttle = 0 if throttle > 0 and _sails == 0 else throttle
		steer = 0.0
	motor_running = false
	if not _anchor_down and throttle > 0 and controller != 0:
		var fuel_total := 0.0
		for mk in _motors:
			var d: Dictionary = pieces[mk]["data"]
			if float(d.get("fuel", 0.0)) > 0.0:
				d["fuel"] = maxf(float(d["fuel"]) - dt * float(throttle) / 3.0, 0.0)
				fuel_total += 1.0
		if fuel_total > 0.0:
			motor_running = true
			target_v += fwd * (float(throttle) / 3.0) * (3.2 * minf(fuel_total, 3.0)) / pow(mass, 0.3) * hull_speed_factor()
		_fuel_sync += dt
		if _fuel_sync > 8.0 and not _motors.is_empty():
			_fuel_sync = 0.0
			for mk in _motors:
				world.piece_set.rpc(sid, mk, "motor", pieces[mk]["rot"], pieces[mk]["hp"], pieces[mk]["data"])
	if not _anchor_down and throttle != 0 and _sails > 0:
		var wind: Vector2 = world.wind_dir()
		var wind_f := 0.55 + 0.45 * maxf(0.0, fwd.dot(wind))
		var sp: float = float(throttle) / 3.0 * (2.2 + 1.3 * minf(_sails, 6)) * wind_f * world.wind_strength() / pow(mass, 0.35)
		sp *= hull_speed_factor()
		if throttle < 0: sp = -0.8
		target_v += fwd * sp
	vel = vel.lerp(target_v, 1.0 - exp(-dt * 0.9 / sqrt(mass)))
	var target_r := 0.0 if _anchor_down else steer * 0.35 / pow(mass, 0.5) * clampf(vel.length() / 2.0 + 0.3, 0.3, 1.0) * (1.5 if _sterns > 0 else 1.0)
	yaw_rate = lerpf(yaw_rate, target_r, 1.0 - exp(-dt * 1.5))
	var np := pos2 + vel * dt
	var ny := yaw + yaw_rate * dt
	if _grounded_at(np, ny, world):
		if not _grounded_at(pos2, ny, world):
			yaw = ny
		vel = -vel * 0.2
		yaw_rate = 0.0
	else:
		pos2 = np; yaw = ny

func hull_speed_factor() -> float:
	return 1.0 + 0.2 * minf(_bows, 2) + (0.05 if _outriggers > 0 else 0.0)

func _grounded_at(p: Vector2, yw: float, world) -> bool:
	var b := Basis(Vector3.UP, yw)
	for c in _cached_cells:
		var lp := b * Vector3(c.x, 0, c.y)
		for off in [Vector3.ZERO, Vector3(0.9, 0, 0.9), Vector3(-0.9, 0, -0.9), Vector3(0.9, 0, -0.9), Vector3(-0.9, 0, 0.9)]:
			var wp: Vector3 = Vector3(p.x, 0, p.y) + lp + b * off
			if world.terrain_height(wp.x, wp.z) > -0.7:
				return true
	return false

# ------------------------------------------------------------------ serialization
func to_dict() -> Dictionary:
	return {"id": sid, "land": is_land, "p": [pos2.x, pos2.y], "y": base_y, "yaw": yaw, "v": [vel.x, vel.y], "pieces": pieces}

func nearest_cell_world(k: String) -> Vector3:
	var p := parse_key(k)
	return to_global(local_pos_of(p[0], p[1], p[2]))

# ================================================================== M17 cooking: spit roast, smoker, fish / crab traps
## Station state lives in the piece data: server-authoritative, replicated with world.piece_set and saved with
## the structure. Every field is optional (a freshly built piece starts with {}), so older saves load as they are.
## Cooking is timestamp based: "fuel_end" is the game time the fire burns out and every slot {"id", "c"} keeps
## the seconds of fire it has had up to the last settle time "ts". Progress = c + fire seen since ts, so the
## server and every client compute it from the data and Game.now() alone: nothing ticks, a fire burns out on
## its own, and a night skipped in bed cooks (or chars) whatever hangs over a burning spit.
## Traps are ticked by the server (world._m17_cook_tick): "n" catches waiting (max 3), "next" game time of the
## next catch, "bait" baited catches left (a baited trap catches 2.5x faster).
const M17_COOKERS := {"spit_roast": 3, "smoker": 4}     # station -> slots
const M17_COOK := {"raw_meat": ["cooked_meat", 40.0], "raw_fish": ["cooked_fish", 30.0], "crab_meat": ["cooked_crab", 30.0],
	"raw_shark": ["cooked_shark", 50.0], "sea_cucumber": ["cooked_cucumber", 25.0]}   # raw -> [cooked, seconds of fire]
const M17_BURN_AFTER := 70.0     # seconds of fire after it is done before it chars into burnt_food
const M17_SMOKE := {"raw_meat": ["dried_meat", 1], "raw_fish": ["dried_fish", 1], "raw_shark": ["dried_meat", 2]}
const M17_SMOKE_T := 45.0        # seconds of smoke per batch (the drying rack needs 90 s for a single piece)
const M17_FUEL := {"stick": 25.0, "wood": 60.0, "leaves": 10.0}   # seconds of fire per item
const M17_FUEL_ORDER := ["stick", "wood", "leaves"]
const M17_FUEL_MAX := 600.0
const M17_TRAPS := {"fish_trap": "raw_fish", "crab_trap": "crab_meat"}   # trap -> what it catches
const M17_TRAP_MAX := 3
const M17_TRAP_T := Vector2(240.0, 480.0)   # game seconds between two catches (4-8 minutes)
const M17_TRAP_BAITED := 0.4                # a baited trap waits 0.4x as long
const M17_BAIT := {"burnt_food": 1, "berries": 2, "raw_fish": 2, "crab_meat": 2, "oyster": 3, "raw_meat": 3, "raw_shark": 3}   # bait -> catches
const M17_BAIT_AUTO := ["burnt_food", "berries"]   # used from the bag without holding them (meat only from the hand)
const M17_BAIT_MAX := 6
const M17_SPIT_Y := 0.755        # spit axis in the spit_roast model (forked stakes at x = +-0.65, crank on +X)
const M17_SMOKER_TOP := Vector3(0.0, 1.7, 0.22)   # chimney top of the smoker model (fire mouth at the front, -Z)
const M17_MODEL := {"raw_meat": "meat_raw", "cooked_meat": "meat_cooked", "raw_fish": "fish", "cooked_fish": "fish_cooked",
	"raw_shark": "shark_raw", "cooked_shark": "shark_cooked", "crab_meat": "crab", "cooked_crab": "crab",
	"sea_cucumber": "sea_cucumber", "cooked_cucumber": "sea_cucumber", "dried_meat": "jerky", "dried_fish": "jerky", "berries": "berries"}
const M17_COCONUT_TOOLS := ["knife", "axe_metal", "axe_obsidian", "axe", "stone"]   # a stone: smash it open
var _m17_burnt: StandardMaterial3D

static func m17_is_station(kind: String) -> bool:
	return M17_COOKERS.has(kind) or M17_TRAPS.has(kind)

static func _m17_slots(data: Dictionary) -> Array:
	var raw: Variant = data.get("slots", null)
	if raw is Array: return raw
	return []

## Fills in missing fields (fresh piece or older data) on a copy the caller owns (server).
static func m17_init(kind: String, data: Dictionary, t: float) -> void:
	if not M17_COOKERS.has(kind): return
	var slots: Array = _m17_slots(data)
	while slots.size() < int(M17_COOKERS[kind]): slots.append({})
	for i in slots.size():
		if not (slots[i] is Dictionary): slots[i] = {}
	data["slots"] = slots
	if not data.has("ts"): data["ts"] = t
	if not data.has("fuel_end"): data["fuel_end"] = 0.0

static func m17_lit(data: Dictionary, t: float) -> bool:
	return float(data.get("fuel_end", 0.0)) > t

static func m17_fuel_left(data: Dictionary, t: float) -> float:
	return maxf(float(data.get("fuel_end", 0.0)) - t, 0.0)

## Seconds of fire a slot has had by game time t.
static func m17_progress(data: Dictionary, sl: Dictionary, t: float) -> float:
	if sl.is_empty(): return 0.0
	var ts: float = float(data.get("ts", t))
	return float(sl.get("c", 0.0)) + maxf(0.0, minf(t, float(data.get("fuel_end", 0.0))) - ts)

## -1 empty, 0 raw / still cooking, 1 done, 2 burnt (spit roast only: the smoker never chars anything)
## --- M21 polish: optional burn_mul lets hints and station UI match a skilled cook's wider burn window.
static func m17_stage(kind: String, sl: Dictionary, prog: float, burn_mul := 1.0) -> int:
	if sl.is_empty(): return -1
	if kind == "smoker":
		return 1 if prog >= M17_SMOKE_T else 0
	var ck: Array = M17_COOK.get(str(sl.get("id", "")), ["cooked_meat", 30.0])
	var need: float = float(ck[1])
	if prog >= need + M17_BURN_AFTER * maxf(burn_mul, 1.0): return 2
	return 1 if prog >= need else 0

## What a finished slot gives: [item, count].
static func m17_result(kind: String, id: String, stage: int) -> Array:
	if kind == "smoker":
		var sm: Array = M17_SMOKE.get(id, ["dried_meat", 1])
		return [str(sm[0]), int(sm[1])]
	if stage == 2: return ["burnt_food", 1]
	var ck: Array = M17_COOK.get(id, ["cooked_meat", 30.0])
	return [str(ck[0]), 1]

static func m17_accepts(kind: String, item: String) -> bool:
	if kind == "spit_roast": return M17_COOK.has(item)
	if kind == "smoker": return M17_SMOKE.has(item)
	return false

## Items a refused action gives back (only what the action really takes; kind "" = the piece is gone).
static func m17_refundable(kind: String, action: String, item: String) -> bool:
	match action:
		"m17_fuel": return M17_FUEL.has(item)
		"m17_put": return m17_accepts(kind, item) if kind != "" else (M17_COOK.has(item) or M17_SMOKE.has(item))
		"m17_bait": return M17_BAIT.has(item)
	return false

## Server: fold the fire seen since "ts" into every slot (before fuel or slots change).
static func m17_settle(data: Dictionary, t: float) -> void:
	var slots: Array = _m17_slots(data)
	for i in slots.size():
		var sl: Dictionary = slots[i]
		if not sl.is_empty(): sl["c"] = m17_progress(data, sl, t)
	data["ts"] = t

static func m17_trap_interval(bait: int, rng: RandomNumberGenerator) -> float:
	return rng.randf_range(M17_TRAP_T.x, M17_TRAP_T.y) * (M17_TRAP_BAITED if bait > 0 else 1.0)

## Server tick of one trap (data is the caller's copy): true when it changed.
static func m17_trap_tick(data: Dictionary, t: float, rng: RandomNumberGenerator) -> bool:
	var changed := false
	if not data.has("next"):
		data["next"] = t + m17_trap_interval(int(data.get("bait", 0)), rng)
		changed = true
	var n := int(data.get("n", 0))
	while n < M17_TRAP_MAX and t >= float(data["next"]):
		n += 1
		var b := int(data.get("bait", 0))
		if b > 0: data["bait"] = b - 1
		data["next"] = float(data["next"]) + m17_trap_interval(int(data.get("bait", 0)), rng)
		changed = true
	data["n"] = n
	return changed

## Server: a player's action on a station / trap. Changes data (the caller's copy) and returns
## {"ok": applied, "give": items for the player}. world.rq_m17_cook refunds the item of a refused action.
static func m17_apply(kind: String, data: Dictionary, action: String, item: String, t: float, rng: RandomNumberGenerator) -> Dictionary:
	var out := {"ok": false, "give": {}}
	if M17_COOKERS.has(kind):
		m17_init(kind, data, t)
		m17_settle(data, t)
		var slots: Array = data["slots"]
		match action:
			"m17_fuel":
				if not M17_FUEL.has(item): return out
				var fe: float = maxf(float(data["fuel_end"]), t)
				if fe - t > M17_FUEL_MAX - 5.0: return out
				data["fuel_end"] = minf(fe + float(M17_FUEL[item]), t + M17_FUEL_MAX)
				out["ok"] = true
			"m17_put":
				if not m17_accepts(kind, item): return out
				for i in slots.size():
					if (slots[i] as Dictionary).is_empty():
						slots[i] = {"id": item, "c": 0.0}
						out["ok"] = true
						break
			"m17_take":
				var give := {}
				for i in slots.size():
					var sl: Dictionary = slots[i]
					var st := m17_stage(kind, sl, m17_progress(data, sl, t))
					if st >= 1:
						var r := m17_result(kind, str(sl["id"]), st)
						give[r[0]] = int(give.get(r[0], 0)) + int(r[1])
						slots[i] = {}
				if not give.is_empty():
					out["ok"] = true
					out["give"] = give
	elif M17_TRAPS.has(kind):
		match action:
			"m17_bait":
				if not M17_BAIT.has(item): return out
				var b := int(data.get("bait", 0))
				if b >= M17_BAIT_MAX: return out
				data["bait"] = b + int(M17_BAIT[item])
				var nx := t + m17_trap_interval(1, rng)   # fresh bait: the next catch comes sooner
				if not data.has("next") or float(data["next"]) > nx: data["next"] = nx
				out["ok"] = true
			"m17_collect":
				var n := int(data.get("n", 0))
				if n <= 0: return out
				out["give"] = {M17_TRAPS[kind]: n}
				data["n"] = 0
				if float(data.get("next", 0.0)) <= t: data["next"] = t + m17_trap_interval(int(data.get("bait", 0)), rng)
				out["ok"] = true
	return out

## --- M17 review: what a demolished station / trap gives back (world._m17_piece_contents): the food in its slots
## as it is by now (raw, done or charred) and the catch waiting in a trap. Fuel already burning and bait are spent.
static func m17_contents(kind: String, data: Dictionary, t: float) -> Dictionary:
	var out := {}
	if M17_COOKERS.has(kind):
		for sl in _m17_slots(data):
			if not (sl is Dictionary): continue
			var d: Dictionary = sl
			var id := str(d.get("id", ""))
			if id == "": continue
			var st := m17_stage(kind, d, m17_progress(data, d, t))
			var r: Array = m17_result(kind, id, st) if st >= 1 else [id, 1]
			out[r[0]] = int(out.get(r[0], 0)) + int(r[1])
	elif M17_TRAPS.has(kind):
		var n := int(data.get("n", 0))
		if n > 0: out[M17_TRAPS[kind]] = n
	return out

# ------------------------------------------------------------------ M17 cooking: placement
## can_place for M17 pieces: 1 allowed, 0 refused, -1 not an M17 piece (normal rules).
func _m17_can_place(k: String, kind: String) -> int:
	if not m17_is_station(kind): return -1
	var p := parse_key(k)
	if is_land and pieces.is_empty():   # free-standing: its own little base (world.rq_place checks the spot)
		return 1 if p[3] == Items.PIECES[kind]["slot"] else 0
	if kind == "crab_trap": return 0
	if kind == "fish_trap":
		if is_land or p[3] != "w" or p[1] != 0 or posmod(p[0] + p[2], 2) != 1: return 0
		var a: String; var b: String
		if posmod(p[0], 2) == 1:
			a = key_of(p[0] - 1, 0, p[2], "f"); b = key_of(p[0] + 1, 0, p[2], "f")
		else:
			a = key_of(p[0], 0, p[2] - 1, "f"); b = key_of(p[0], 0, p[2] + 1, "f")
		var ha: bool = pieces.has(a) and Items.is_hull(pieces[a]["kind"])
		var hb: bool = pieces.has(b) and Items.is_hull(pieces[b]["kind"])
		return 1 if ha != hb else 0   # only an outer edge of the hull: the trap hangs into the water
	return -1   # spit roast / smoker on a floor or raft cell: the usual "o" rules (like the campfire)

## Where a free-standing piece may stand; pos = its origin on the ground / sea floor.
static func m17_spot_ok(world, kind: String, pos: Vector3) -> bool:
	var h: float = world.terrain_height(pos.x, pos.z)
	if absf(pos.y - h) > 1.0: return false
	match kind:
		"fish_trap": return h <= -0.3 and h >= -3.0   # 0.3-3 m of water
		"crab_trap": return h >= -3.0 and h <= 1.6    # beach sand or shallow water
	return h >= 0.15                                  # spit roast / smoker: dry ground

## A fish trap on a raft hangs from the outer edge: along the edge, out over the water, mostly submerged.
func _m17_trap_xf(k: String, xf: Transform3D) -> Transform3D:
	if is_land: return xf
	var p := parse_key(k)
	var inner: String = key_of(p[0] + 1, p[1], p[2], "f") if posmod(p[0], 2) == 1 else key_of(p[0], p[1], p[2] + 1, "f")
	var out_z := -1.0 if (pieces.has(inner) and Items.is_hull(pieces[inner]["kind"])) else 1.0
	return xf * Transform3D(Basis(Vector3.UP, PI / 2), Vector3(0, -0.8, 0.45 * out_z))

func m17_piece_xf(k: String, kind: String, rot: int) -> Transform3D:
	var xf := piece_transform(k, rot)
	return _m17_trap_xf(k, xf) if kind == "fish_trap" else xf

## Build ghost for M17 pieces (player._compute_build): straight onto the ground / sea floor when aiming at the
## terrain, a fish trap onto the outer edge of a raft. {} = the normal grid placement.
static func m17_build(p, kind: String) -> Dictionary:
	var hit: Dictionary = p._ray(9.0, 1 | 2)
	var world = p.world
	var s: Structure = null
	if not hit.is_empty() and hit["collider"] is Structure: s = hit["collider"]
	elif hit.is_empty() and int(p.on_sid) != 0: s = world.structures.get(int(p.on_sid))
	if s != null:
		if kind != "fish_trap" or s.is_land: return {}
		var cam: Camera3D = p.cam
		var lo := s.to_local(cam.global_position)
		var ld := s.global_transform.basis.inverse() * -cam.global_transform.basis.z
		var pt: Vector3
		if not hit.is_empty():
			pt = s.to_local(hit["position"])
		elif absf(ld.y) > 0.02:
			var tt := (-0.3 - lo.y) / ld.y
			if tt < 0.0 or tt > 9.0: return {}
			pt = lo + ld * tt
		else:
			return {}
		var cx := roundi(pt.x / 2.0) * 2
		var cz := roundi(pt.z / 2.0) * 2
		var hx := cx; var hz := cz
		if absf(pt.x - cx) > absf(pt.z - cz): hx = cx + (1 if pt.x > cx else -1)
		else: hz = cz + (1 if pt.z > cz else -1)
		var k := key_of(hx, 0, hz, "w")
		return {"sid": s.sid, "key": k, "rot": 0, "valid": s.can_place(k, kind), "xf": s.global_transform * s.m17_piece_xf(k, kind, 0), "new": {}}
	if hit.is_empty(): return {}
	var pos: Vector3 = hit["position"]
	var yaw: float = float(p.rotation.y) + int(p.build_rot) * PI / 2.0
	var valid: bool = hit["collider"].has_meta("terrain") and m17_spot_ok(world, kind, pos)
	var slot: String = Items.PIECES[kind]["slot"]
	return {"sid": 0, "key": key_of(0, 0, 0, slot), "rot": 0, "valid": valid, "xf": Transform3D(Basis(Vector3.UP, yaw), pos),
		"new": {"land": true, "p": Vector2(pos.x, pos.z), "y": pos.y, "yaw": yaw}}

# ------------------------------------------------------------------ M17 cooking: using a station (local player)
const M21Skills := preload("res://scripts/skills.gd")   # --- M21 polish: cooking skill burn bonus in spit hint

static func m21_cook_burn_mul(p) -> float:
	if p != null and p.has_method("skill_level"):
		return M21Skills.burn_mul(int(p.skill_level("cooking")))
	return 1.0

## What pressing E does for this player right now: {"action": rq action or "", "item": what it uses, "text": hint}.
static func m17_choice(p, kind: String, data: Dictionary) -> Dictionary:
	var t := Game.now()
	var held: String = p.held
	var bmul := m21_cook_burn_mul(p) if kind == "spit_roast" else 1.0
	if M17_COOKERS.has(kind):
		var used := 0; var done := 0; var good := 0
		for sl in _m17_slots(data):
			var d: Dictionary = sl
			if d.is_empty(): continue
			used += 1
			var st := m17_stage(kind, d, m17_progress(data, d, t), bmul)
			if st >= 1: done += 1
			if st == 1: good += 1
		var left := m17_fuel_left(data, t)
		if done > 0:
			return {"action": "m17_take", "item": "", "good": good, "text": "E — снять готовое (%d)" % done}
		if M17_FUEL.has(held) and left < M17_FUEL_MAX - 5.0:
			return {"action": "m17_fuel", "item": held, "text": "E — подбросить в огонь: " + Items.item_name(held)}
		if used < int(M17_COOKERS[kind]):
			var raw: String = held if m17_accepts(kind, held) else ""
			if raw == "":
				var pool: Dictionary = M17_COOK if kind == "spit_roast" else M17_SMOKE
				for r in pool:
					if int(p.count(r)) > 0:
						raw = r
						break
			if raw != "":
				return {"action": "m17_put", "item": raw, "text": ("E — насадить на вертел: " if kind == "spit_roast" else "E — повесить коптиться: ") + Items.item_name(raw)}
		if left <= 0.0 or (used > 0 and left < 15.0):
			for f in M17_FUEL_ORDER:
				if int(p.count(f)) > 0:
					return {"action": "m17_fuel", "item": f, "text": ("E — разжечь огонь: " if left <= 0.0 else "E — подбросить в огонь: ") + Items.item_name(f)}
			return {"action": "", "item": "", "text": "Нужно топливо: палки, доски или листья"}
		if used == 0:
			return {"action": "", "item": "", "text": "Нужно сырое мясо, рыба или краб" if kind == "spit_roast" else "Нужно сырое мясо или рыба"}
		return {"action": "", "item": "", "text": "Жарится… не дайте подгореть" if kind == "spit_roast" else "Коптится…"}
	if M17_TRAPS.has(kind):
		var n := int(data.get("n", 0))
		var bait := int(data.get("bait", 0))
		if n > 0:
			return {"action": "m17_collect", "item": "", "text": "E — забрать улов: %s ×%d" % [Items.item_name(M17_TRAPS[kind]), n]}
		if bait < M17_BAIT_MAX:
			if M17_BAIT.has(held):
				return {"action": "m17_bait", "item": held, "text": "E — положить приманку: " + Items.item_name(held)}
			if bait == 0:
				for b in M17_BAIT_AUTO:
					if int(p.count(b)) > 0:
						return {"action": "m17_bait", "item": b, "text": "E — положить приманку: " + Items.item_name(b)}
		return {"action": "", "item": "", "text": "Ловушка ждёт улова" if bait > 0 else "Ловушка ждёт улова (приманка в руке ускорит лов)"}
	return {"action": "", "item": "", "text": ""}

## Status line: fire time left and every slot's progress, or the trap's catch and bait.
static func m17_status(kind: String, data: Dictionary, t: float, burn_mul := 1.0) -> String:
	var parts: Array = []
	if M17_COOKERS.has(kind):
		var left := m17_fuel_left(data, t)
		parts.append(("огонь %s" % _m17_clock(left)) if left > 0.0 else "огонь не горит")
		for sl in _m17_slots(data):
			var d: Dictionary = sl
			if d.is_empty(): continue
			var id := str(d.get("id", ""))
			var pr := m17_progress(data, d, t)
			var st := m17_stage(kind, d, pr, burn_mul)
			if st == 2:
				parts.append(Items.item_name("burnt_food"))
			elif st == 1:
				parts.append(Items.item_name(str(m17_result(kind, id, 1)[0])) + " — готово")
			else:
				var ck: Array = M17_COOK.get(id, ["", 30.0])
				var need: float = M17_SMOKE_T if kind == "smoker" else float(ck[1])
				parts.append("%s %d%%" % [Items.item_name(id), int(pr / need * 100.0)])
	elif M17_TRAPS.has(kind):
		parts.append("улов %d/%d" % [int(data.get("n", 0)), M17_TRAP_MAX])
		var b := int(data.get("bait", 0))
		parts.append(("приманка: %d" % b) if b > 0 else "без приманки")
	return " · ".join(parts)

static func _m17_clock(sec: float) -> String:
	var s := int(ceil(sec))
	return "%d:%02d" % [floori(s / 60.0), s % 60]

## Hint for player._update_target.
static func m17_hint(p, kind: String, data: Dictionary) -> String:
	if str(p.held) == "hammer": return str(Items.PIECES[kind]["name"])
	var c := m17_choice(p, kind, data)
	var bmul := m21_cook_burn_mul(p) if kind == "spit_roast" else 1.0   # --- M21 polish
	return "%s   [%s: %s]" % [c["text"], Items.PIECES[kind]["name"], m17_status(kind, data, Game.now(), bmul)]

## E on a station / trap (player._interact): takes the item from the bag, then asks the server.
static func m17_use(p, s: Structure, k: String) -> void:
	var pc: Dictionary = s.pieces.get(k, {})
	if pc.is_empty(): return
	var kind: String = pc["kind"]
	var c := m17_choice(p, kind, pc["data"])
	var act: String = c["action"]
	var item: String = c["item"]
	var at := s.nearest_cell_world(k)
	if act == "":
		if p.hud: p.hud.notify(c["text"])
		return
	if item != "":
		if int(p.count(item)) <= 0: return
		p.remove_item(item, 1)
		p._fp_action("place", 0.3)
		Game.sfx("harvest_leaves" if act == "m17_fuel" else ("splash" if kind == "fish_trap" else "place"), at, -8.0)
	else:
		p._fp_action("pick", 0.45)
		Game.sfx("splash" if kind == "fish_trap" else "pickup", at, -6.0)
		if act == "m17_take" and int(c.get("good", 0)) > 0:
			p._flags["cooked"] = true   # the quest "cook a meal" counts the spit roast and the smoker too
			p.quest_tick()
	p.world.rq_m17_cook.rpc_id(1, s.sid, k, act, item)

# ------------------------------------------------------------------ M17 cooking: coconuts
static func m17_coconut_tool(p) -> String:
	for tl in M17_COCONUT_TOOLS:
		if int(p.count(tl)) > 0: return tl
	return ""

static func m17_coconut_hint(p) -> String:
	var tl := m17_coconut_tool(p)
	if tl == "": return "Кокос: нечем расколоть — нужен нож, топор или камень"
	return "ЛКМ — расколоть кокос (%s)" % Items.item_name(tl)

## LMB with a coconut in hand: crack it with a knife or an axe, or smash it on a stone (the stone stays).
static func m17_crack_coconut(p) -> bool:
	var tl := m17_coconut_tool(p)
	if tl == "":
		if p.hud: p.hud.notify("Нечем расколоть кокос: нужен нож, топор или камень")
		return false
	var sel: int = p.sel
	var cur: Variant = p.inv[sel]
	if cur != null and str(cur["id"]) == "coconut" and int(cur["n"]) == 1:
		p.inv[sel] = {"id": "coconut_open", "n": 1}   # the open coconut stays in the hand, ready to drink
		p._on_inv_changed()
	else:
		p.remove_item("coconut", 1)
		if int(p.add_item("coconut_open", 1)) > 0:
			p.add_item("coconut", 1)
			if p.hud: p.hud.notify("Инвентарь полон!")
			return false
	p._fp_action("chop", 0.5)
	Game.sfx("hit_stone" if tl == "stone" else "chop", null, -6.0, 0.08)
	if p.hud: p.hud.notify("Кокос расколот")
	return true

# ------------------------------------------------------------------ M17 cooking: cosmetics (never on the dedicated server)
## Fire, light, smoke and crackle while a station burns; the food on the spit / racks (raw, cooked or charred
## models, the spit turning slowly) and the catch inside a trap. Refreshed a few times a second from the data.
func _m17_fx_build(k: String, xf: Transform3D, list: Array) -> void:
	var root := Node3D.new()
	root.transform = xf
	add_child(root); list.append(root)
	var fire := Node3D.new(); root.add_child(fire)
	var food := Node3D.new(); root.add_child(food)
	_m17_fx[k] = {"fire": fire, "food": food, "lit": -1, "sig": "", "pivot": null, "swim": []}
	_m17_fx_refresh(k, Game.now())
	set_process(true)

func _process(dt: float) -> void:
	if _m17_fx.is_empty():
		set_process(false)
		return
	var t := Game.now()
	_m17_fx_t -= dt
	if _m17_fx_t <= 0.0:
		_m17_fx_t = 0.25
		for k in _m17_fx.keys():
			if pieces.has(k): _m17_fx_refresh(k, t)
	for k in _m17_fx:
		var e: Dictionary = _m17_fx[k]
		var piv: Variant = e["pivot"]
		if int(e["lit"]) == 1 and is_instance_valid(piv): (piv as Node3D).rotation.x = fmod(t * 0.9, TAU)
		for sw in e["swim"]:
			if is_instance_valid(sw[0]): (sw[0] as Node3D).rotation.y = float(sw[1]) + sin(t * 2.6 + float(sw[1]) * 3.0) * 0.3

func _m17_fx_refresh(k: String, t: float) -> void:
	var e: Dictionary = _m17_fx[k]
	var pc: Dictionary = pieces[k]
	var kind: String = pc["kind"]
	var data: Dictionary = pc["data"]
	if M17_COOKERS.has(kind):
		var lit := 1 if m17_lit(data, t) else 0
		if lit != int(e["lit"]):
			e["lit"] = lit
			_m17_clear(e["fire"])
			if lit == 1: _m17_fire_fx(kind, e["fire"])
	var sig := _m17_sig(kind, data, t)
	if sig != str(e["sig"]):
		e["sig"] = sig
		_m17_clear(e["food"])
		e["pivot"] = null
		e["swim"] = []
		_m17_food_fx(kind, data, t, e)

static func _m17_clear(n: Node) -> void:
	for c in n.get_children(): c.queue_free()

static func _m17_sig(kind: String, data: Dictionary, t: float) -> String:
	if M17_TRAPS.has(kind): return "%d|%d" % [int(data.get("n", 0)), 1 if int(data.get("bait", 0)) > 0 else 0]
	var sig := ""
	for sl in _m17_slots(data):
		var d: Dictionary = sl
		sig += "-|" if d.is_empty() else "%s:%d|" % [str(d.get("id", "")), m17_stage(kind, d, m17_progress(data, d, t))]
	return sig

func _m17_fire_fx(kind: String, parent: Node3D) -> void:
	var spit := kind == "spit_roast"
	var fire := _make_fire()
	var fm: StandardMaterial3D = ((fire as CPUParticles3D).mesh as QuadMesh).material
	fm.albedo_texture = _m17_soft_tex()   # soft round flames instead of hard squares
	fire.scale = Vector3.ONE * (0.8 if spit else 0.3)
	fire.position = Vector3(0, 0.08, 0) if spit else Vector3(0, 0.12, -0.36)
	parent.add_child(fire)
	var l := OmniLight3D.new()
	l.light_color = Color(1.0, 0.58, 0.25); l.omni_range = 7.0 if spit else 3.5
	l.shadow_enabled = false
	l.position = Vector3(0, 0.55, 0) if spit else Vector3(0, 0.25, -0.62)
	l.set_script(preload("res://scripts/flicker.gd"))
	l.set("base", 1.8 if spit else 0.9)
	parent.add_child(l)
	var smoke := _m17_smoke_fx(8 if spit else 16, 2.8 if spit else 4.5, 0.4 if spit else 0.6)
	smoke.position = Vector3(0, 1.0, 0) if spit else M17_SMOKER_TOP
	parent.add_child(smoke)
	var snd := Game.loop_player_3d("fire_crackle_loop", (-8.0 if spit else -14.0) + Game.sfx_volume, 14.0)
	snd.position = Vector3(0, 0.3, 0)
	snd.autoplay = true
	parent.add_child(snd)

## Soft grey puffs that rise, grow and drift a little downwind.
static func _m17_smoke_fx(amount: int, life: float, size: float) -> CPUParticles3D:
	var p := CPUParticles3D.new()
	p.amount = amount
	p.lifetime = life
	p.emission_shape = CPUParticles3D.EMISSION_SHAPE_SPHERE
	p.emission_sphere_radius = 0.08
	p.direction = Vector3.UP
	p.spread = 12.0
	p.gravity = Vector3(0.18, 0.45, 0.06)
	p.initial_velocity_min = 0.25; p.initial_velocity_max = 0.5
	p.scale_amount_min = size * 0.7; p.scale_amount_max = size
	var curve := Curve.new(); curve.max_value = 2.0
	curve.add_point(Vector2(0, 0.35)); curve.add_point(Vector2(1, 1.8))
	p.scale_amount_curve = curve
	var q := QuadMesh.new(); q.size = Vector2(0.6, 0.6)
	var m := StandardMaterial3D.new()
	m.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.vertex_color_use_as_albedo = true
	m.roughness = 1.0
	m.albedo_texture = _m17_soft_tex()
	q.material = m
	p.mesh = q
	var g := Gradient.new()
	g.set_color(0, Color(0.5, 0.48, 0.45, 0.0)); g.set_color(1, Color(0.62, 0.62, 0.62, 0.0))
	g.add_point(0.12, Color(0.56, 0.55, 0.53, 0.5))
	g.add_point(0.6, Color(0.64, 0.64, 0.62, 0.28))
	p.color_ramp = g
	return p

static var _m17_soft: GradientTexture2D
## A soft round blob (white, alpha fading to the edge) for flames and smoke puffs.
static func _m17_soft_tex() -> GradientTexture2D:
	if _m17_soft == null:
		_m17_soft = GradientTexture2D.new()
		_m17_soft.fill = GradientTexture2D.FILL_RADIAL
		_m17_soft.fill_from = Vector2(0.5, 0.5); _m17_soft.fill_to = Vector2(1.0, 0.5)
		_m17_soft.width = 64; _m17_soft.height = 64
		var gg := Gradient.new()
		gg.set_color(0, Color(1, 1, 1, 1)); gg.set_color(1, Color(1, 1, 1, 0))
		gg.add_point(0.45, Color(1, 1, 1, 0.6))
		_m17_soft.gradient = gg
	return _m17_soft

func _m17_food_fx(kind: String, data: Dictionary, t: float, e: Dictionary) -> void:
	var parent: Node3D = e["food"]
	if M17_COOKERS.has(kind):
		var spit := kind == "spit_roast"
		var piv := Node3D.new()
		if spit:
			piv.position = Vector3(0, M17_SPIT_Y, 0)
			piv.rotation.x = fmod(t * 0.9, TAU)
			e["pivot"] = piv
		parent.add_child(piv)
		var rack := [Vector3(-0.2, 1.02, 0.0), Vector3(0.2, 1.02, 0.0), Vector3(-0.2, 0.74, 0.04), Vector3(0.2, 0.74, 0.04)]
		var slots := _m17_slots(data)
		for i in slots.size():
			var d: Dictionary = slots[i]
			if d.is_empty(): continue
			var id := str(d.get("id", ""))
			var st := m17_stage(kind, d, m17_progress(data, d, t))
			var shown: String = id if st <= 0 else str(m17_result(kind, id, 1)[0])
			var at: Vector3 = Vector3((i - 1) * 0.36, 0, 0) if spit else rack[i % rack.size()]
			piv.add_child(_m17_food_mesh(shown, 0.34 if spit else 0.24, at, true, st == 2))
	else:
		var fish := kind == "fish_trap"
		var spots: Array = [Vector3(0.02, 0.2, -0.2), Vector3(-0.08, 0.24, 0.12), Vector3(0.08, 0.18, 0.0)] if fish else [Vector3(-0.12, 0.02, -0.1), Vector3(0.12, 0.02, 0.06), Vector3(-0.02, 0.02, 0.14)]
		for i in mini(int(data.get("n", 0)), M17_TRAP_MAX):
			var h := _m17_food_mesh("raw_fish" if fish else "crab_meat", 0.3 if fish else 0.17, spots[i], false, false)
			var yaw: float = (-0.35 + i * 0.4) if fish else i * 2.1
			h.rotation.y = yaw
			parent.add_child(h)
			if fish: (e["swim"] as Array).append([h, yaw])
		if int(data.get("bait", 0)) > 0:
			parent.add_child(_m17_food_mesh("berries", 0.12, Vector3(0, 0.05, 0.3) if fish else Vector3(0, 0.02, 0), false, false))

## A food model centred on a holder node, scaled so its long side is `size` m (turned along X when along_x).
func _m17_food_mesh(item: String, size: float, at: Vector3, along_x: bool, burnt: bool) -> Node3D:
	var holder := Node3D.new()
	holder.position = at
	var mesh := Game.model_mesh(str(M17_MODEL.get(item, "meat_raw")))
	if mesh == null: return holder
	var ab := mesh.get_aabb()
	var turn := along_x and ab.size.z > ab.size.x
	var b := Basis(Vector3.UP, PI / 2 if turn else 0.0).scaled(Vector3.ONE * size / maxf(maxf(ab.size.x, ab.size.z), 0.01))
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	mi.transform = Transform3D(b, -(b * ab.get_center()))
	if burnt:
		if _m17_burnt == null:
			_m17_burnt = StandardMaterial3D.new()
			_m17_burnt.albedo_color = Color(0.07, 0.05, 0.04)
			_m17_burnt.roughness = 1.0
		mi.material_override = _m17_burnt
	holder.add_child(mi)
	return holder

# ================================================================== M17 apex: trophy board
## The trophy board ("trophy_mount", an object on a floor cell) hangs on the wall behind it when the cell edge it
## backs onto holds a solid wall; otherwise it stands on a post. It backs onto the -Z edge of its piece frame (the
## edge the builder looks at: build rotation follows the view) and faces the builder (+Z). The mounted
## trophy is the piece data "trophy" (an item id), so it is saved and replicated with the piece. A board is
## rebuilt when the wall behind it is built or removed.
const M17_TROPHY_XF := {   # trophy -> [position on the board (board frame: back at z = 0, front -Z), tilt about X, scale]
	"croc_tooth": [Vector3(0.0, 0.36, -0.024), -PI / 2, 2.0],      # hung on the boards, tip down
	"grouper_scale": [Vector3(0.0, 0.36, -0.024), -PI / 2, 1.8],   # pinned flat to the boards
	"octopus_ink": [Vector3(0.0, 0.14, -0.06), 0.0, 1.5]}          # the bottle stands on the ledge

## Key of the solid wall right behind a board ("" if none).
func _m17_trophy_wall(k: String, rot: int) -> String:
	var p := parse_key(k)
	var d: Vector3 = Basis(Vector3.UP, rot * PI / 2) * Vector3(0.0, 0.0, -1.0)
	var ek := key_of(p[0] + roundi(d.x), p[1], p[2] + roundi(d.z), "w")
	if not pieces.has(ek): return ""
	var def: Dictionary = Items.PIECES.get(pieces[ek]["kind"], {})
	var box: Vector3 = def.get("box", Vector3.ZERO)
	if def.get("door", false) or box.y < 2.5: return ""
	return ek

## Board transform in the piece frame (the model's front is its -Z, turned to face +Z): on the wall face at eye
## height, or leaning back a little on top of a post.
func _m17_trophy_board_xf(k: String, rot: int) -> Transform3D:
	var ek := _m17_trophy_wall(k, rot)
	if ek != "":
		var box: Vector3 = Items.PIECES[pieces[ek]["kind"]]["box"]
		return Transform3D(Basis(Vector3.UP, PI), Vector3(0.0, 1.25, -(Game.CELL * 0.5 - box.z * 0.5 - 0.004)))
	return Transform3D(Basis(Vector3.UP, PI) * Basis(Vector3.RIGHT, 0.12), Vector3(0.0, 0.92, -0.12))

func _m17_trophy_build(k: String, pc: Dictionary, xf: Transform3D, mi: MeshInstance3D, list: Array) -> void:
	var rot := int(pc["rot"])
	var bx := _m17_trophy_board_xf(k, rot)
	mi.transform = xf * bx
	mi.set_meta("m17_board", true)
	for n in list:
		if n is CollisionShape3D: (n as CollisionShape3D).transform = xf * bx * Transform3D(Basis(), Vector3(0.0, 0.31, -0.05))
	if _m17_trophy_wall(k, rot) == "":
		# a post with a round foot behind the board, in the board's own weathered wood
		var wood: Material = mi.mesh.surface_get_material(0) if mi.mesh else null
		for part in [[0.035, 0.045, 1.5, Vector3(0.0, 0.75, -0.2)], [0.2, 0.23, 0.05, Vector3(0.0, 0.025, -0.2)]]:
			var cm := CylinderMesh.new()
			cm.top_radius = part[0]; cm.bottom_radius = part[1]; cm.height = part[2]
			cm.radial_segments = 10; cm.rings = 1
			cm.material = wood
			var post := MeshInstance3D.new()
			post.mesh = cm
			post.transform = xf * Transform3D(Basis(), part[3])
			post.set_meta("piece_key", k)
			add_child(post); list.append(post)
	var tr := str(pc["data"].get("trophy", ""))
	if M17_TROPHY_XF.has(tr):
		var e: Array = M17_TROPHY_XF[tr]
		var t := MeshInstance3D.new()
		t.mesh = Game.model_mesh(tr)
		var at: Vector3 = e[0]
		t.transform = xf * bx * Transform3D(Basis(Vector3.RIGHT, float(e[1])).scaled(Vector3.ONE * float(e[2])), at)
		t.set_meta("m17_trophy", tr)
		t.set_meta("piece_key", k)
		add_child(t); list.append(t)

## A wall at edge `ek` came or went: rebuild the trophy boards of the two cells it borders.
func _m17_trophy_refresh(ek: String) -> void:
	var p := parse_key(ek)
	var cells: Array = [Vector2i(p[0] - 1, p[2]), Vector2i(p[0] + 1, p[2])] if posmod(p[0], 2) == 1 else [Vector2i(p[0], p[2] - 1), Vector2i(p[0], p[2] + 1)]
	for c in cells:
		var ok := key_of(c.x, p[1], c.y, "o")
		if pieces.has(ok) and pieces[ok]["kind"] == "trophy_mount":
			_remove_nodes(ok)
			_build_nodes(ok)

# ================================================================== M18 boats: dugout canoe, raft paddling
## A canoe is an ordinary non-land Structure holding the single piece "canoe" at M18_CANOE_KEY, so it is placed,
## replicated (new_structure / piece_set / raft_state), saved and sent to joining clients like a raft; nothing can be
## built on it (can_place). Its motion is its own (_m18_canoe_motion, server): paddle strokes of the seated players,
## drag, the sea current while nobody sits in it, waves and wind in a storm; it beaches on sand and stops at rocks.
## Seats are server-authoritative (m18_seats, changed by world.rq_canoe_sit / rq_canoe_stand, replicated with
## world.canoe_seats and the join snapshot) and never saved: everyone stands up on load. The first player to sit
## steers (controller); a second one only adds speed. Canoe model: keel-bottom origin, bow toward -Z, 4.14 x 0.75 m,
## seat tops 0.28 m above the keel at z = -0.9 (front) and z = +1.0 (back).
const M18_CANOE_KEY := "0,0,0,f"
const M18_SEATS := [Vector3(0.0, 0.28, -0.9), Vector3(0.0, 0.28, 1.0)]
const M18_KEEL := [Vector3(0.0, 0.0, -1.85), Vector3(0.0, 0.0, -0.9), Vector3.ZERO, Vector3(0.0, 0.0, 1.0),
	Vector3(0.0, 0.0, 1.85), Vector3(0.33, 0.0, 0.0), Vector3(-0.33, 0.0, 0.0)]   # where the hull touches bottom first
const M18_HALF_L := 2.0         # m: half the hull length
const M18_DRAFT := 0.13         # m: keel below the mean water line
const M18_STROKE_T := 0.9       # s: one paddle stroke (a single paddler alternates the sides)
const M18_STROKE_J := 1.3       # m/s gained per forward stroke (before drag)
const M18_BACK_J := 0.65        # m/s per backward stroke
const M18_SWEEP_J := 0.35       # a turning stroke without W / S still pushes forward a little
const M18_TURN_J := 0.8         # rad/s of yaw rate per turning stroke
const M18_SECOND := 0.5         # a second paddler adds half a stroke (diminishing returns)
const M18_DRAG1 := 0.15         # 1/s: linear drag
const M18_DRAG2 := 0.042        # 1/m: quadratic drag (one paddler tops out near 4.5 m/s, two near 5.8)
const M18_SIDE_DRAG := 2.5      # 1/s: the keel resists sliding sideways
const M18_YAW_DAMP := 1.8       # 1/s
const M18_DRIFT := 0.3          # m/s: an empty canoe at sea drifts with the current
const M18_SHALLOW := 0.25       # m: sand nearer than this below the mean water line beaches it
# raft paddling (world.rq_paddle): a stroke at the raft edge pushes it along the paddler's view
const M18_RAFT_J := 0.8         # m/s per stroke for one foundation (divided by mass^0.75)
const M18_RAFT_MAX := 1.6       # m/s: paddling never pushes a raft past this along the stroke (a sail is faster)
const M18_RAFT_WINDOW := 1.2    # s: strokes within this window of each other give less and less
var m18_seats := [0, 0]         # peer in the front / back seat, 0 = free
var m18_input := [Vector2.ZERO, Vector2.ZERO]   # server: per seat (forward -1..1, turn -1..1; turning is the controller's)
var m18_phase := [0.0, 0.0]     # server: stroke phase per seat
var m18_xf := Transform3D()     # canoe transform as last computed (the node's lags a physics step: sync_to_physics)
var _m18_canoe := false
var _m18_strokes: Array = []    # server: the latest raft paddle strokes [game time, peer]

func m18_is_canoe() -> bool:
	return _m18_canoe

## Seat index of a peer in this canoe (-1 = not in it).
func m18_seat_of(peer: int) -> int:
	if peer == 0: return -1
	for i in 2:
		if int(m18_seats[i]) == peer: return i
	return -1

func m18_free_seat() -> int:
	for i in 2:
		if int(m18_seats[i]) == 0: return i
	return -1

func m18_empty() -> bool:
	return int(m18_seats[0]) == 0 and int(m18_seats[1]) == 0

## World transform of seat i: its top surface, facing the bow (-Z).
func m18_seat_xf(i: int) -> Transform3D:
	return m18_xf * Transform3D(Basis(), M18_SEATS[clampi(i, 0, 1)])

## Bow direction on the water.
func m18_forward() -> Vector2:
	return Vector2(-sin(yaw), -cos(yaw))

static func m18_local2(p: Vector2, yw: float, l: Vector3) -> Vector2:
	return p + Vector2(l.x * cos(yw) + l.z * sin(yw), -l.x * sin(yw) + l.z * cos(yw))

## Highest sea floor under the keel at a pose (m, mean water line = 0).
static func m18_ground(world, p: Vector2, yw: float) -> float:
	var g := -1e9
	for l in M18_KEEL:
		var q := m18_local2(p, yw, l)
		g = maxf(g, float(world.terrain_height(q.x, q.y)))
	return g

## A spot where a canoe can be put in the water: deep enough under the whole keel, clear of other structures.
static func m18_spot_ok(world, p: Vector2, yw: float) -> bool:
	if not (p.is_finite() and is_finite(yw)): return false
	if m18_ground(world, p, yw) > -(M18_SHALLOW + 0.15): return false
	for s in world.structures.values():
		if s.is_land: continue
		if Vector2(s.pos2.x - p.x, s.pos2.y - p.y).length() < 2.6: return false
		for k in s.pieces:
			var c: Vector3 = s.nearest_cell_world(k)
			if Vector2(c.x - p.x, c.z - p.y).length() < 2.4: return false
	return true

func _m18_canoe_transform() -> void:
	var t := Game.now()
	var fz := Vector2(sin(yaw), cos(yaw))     # local +Z (stern)
	var fx := Vector2(cos(yaw), -sin(yaw))    # local +X (starboard)
	var hc := Waves.height(pos2.x, pos2.y, t)
	var hs := Waves.height(pos2.x + fz.x * 1.4, pos2.y + fz.y * 1.4, t)
	var hb := Waves.height(pos2.x - fz.x * 1.4, pos2.y - fz.y * 1.4, t)
	var hr := Waves.height(pos2.x + fx.x * 0.5, pos2.y + fx.y * 0.5, t)
	var hl := Waves.height(pos2.x - fx.x * 0.5, pos2.y - fx.y * 0.5, t)
	var y := (hc * 2.0 + hs + hb) * 0.25 - M18_DRAFT
	# --- M21 polish: in a storm a steep crest at the centre never pokes above the water lid (M18_LID_Y = 0.42)
	y = maxf(y, hc - 0.26)
	var spd := vel.length()
	var pitch := clampf(atan((hs - hb) / 2.8) * 0.8, -0.16, 0.16)   # > 0: the stern rides higher
	var roll := clampf(atan(hr - hl) * 0.3, -0.1, 0.1)              # > 0: starboard higher
	roll += sin(t * PI / M18_STROKE_T) * 0.02 * clampf(spd / 2.5, 0.0, 1.0)   # rocks a little with the strokes
	roll -= clampf(yaw_rate * spd * 0.03, -0.06, 0.06)                   # heels out of a fast turn
	var w: Node = get_parent().get_parent() if get_parent() != null else null
	if w != null and w.has_method("terrain_height"):
		# lying on the sand in the shallows: never sinks into the beach (the keel sweeps up 0.2 m at the ends)
		var gm: float = w.terrain_height(pos2.x, pos2.y)
		var gb: float = w.terrain_height(pos2.x - fz.x * 1.7, pos2.y - fz.y * 1.7)
		var gs: float = w.terrain_height(pos2.x + fz.x * 1.7, pos2.y + fz.y * 1.7)
		y = maxf(y, maxf(gm + 0.02, maxf(gb - 0.1, gs - 0.08)))
	m18_xf = Transform3D(Basis(Vector3.UP, yaw) * Basis(Vector3.RIGHT, -pitch) * Basis(Vector3.BACK, roll), Vector3(pos2.x, y, pos2.y))
	global_transform = m18_xf

func _m18_canoe_motion(dt: float, world) -> void:
	var t := Game.now()
	for i in 2:   # seats of players that are gone (normally freed at once by world._m18_peer_left)
		var pid := int(m18_seats[i])
		if pid != 0 and not world.players_node.has_node(str(pid)): world.m18_unseat(self, pid)
	var fwd := m18_forward()
	var side := Vector2(-fwd.y, fwd.x)
	var thrust := 0.0
	var torque := 0.0
	var n := 0
	for i in 2:
		var pid := int(m18_seats[i])
		var inp: Vector2 = m18_input[i]
		var turn: float = inp.y if pid != 0 and pid == controller else 0.0
		if pid == 0 or (inp.x == 0.0 and turn == 0.0):
			m18_phase[i] = 0.0
			continue
		var share := 1.0 if n == 0 else M18_SECOND
		n += 1
		m18_phase[i] = float(m18_phase[i]) + dt / M18_STROKE_T
		var pull := maxf(0.0, sin(float(m18_phase[i]) * TAU)) * PI / M18_STROKE_T   # integrates to 1 per stroke
		var j := M18_SWEEP_J
		if inp.x > 0.0: j = M18_STROKE_J * inp.x
		elif inp.x < 0.0: j = M18_BACK_J * inp.x
		thrust += j * share * pull
		torque += turn * M18_TURN_J * pull
	var g0 := m18_ground(world, pos2, yaw)
	var cur := Vector2.ZERO
	if not m18_empty(): m24_moored = false   # --- M24: unmoor when someone boards canoe
	if m18_empty() and not m24_moored and g0 < -1.0: cur = CURRENT.normalized() * M18_DRIFT   # adrift; in the shallows it stays put
	var rel := vel - cur
	var vf := rel.dot(fwd)
	var vs := rel.dot(side)
	vf += thrust * dt
	vf -= (M18_DRAG1 * vf + M18_DRAG2 * vf * absf(vf)) * dt
	vs -= vs * minf(dt * M18_SIDE_DRAG, 1.0)
	vel = cur + fwd * vf + side * vs
	yaw_rate += torque * dt
	yaw_rate -= yaw_rate * minf(dt * M18_YAW_DAMP, 1.0)
	var storm: float = world.storm_level(t)
	if storm > 0.05:
		# a small hull is shoved around in a storm: down the wave slopes, with the wind; the side slope slews the bow
		var raw := (1.0 + 1.5 * storm) / maxf(Waves.amp_scale, 0.01)
		var gx := (Waves.height(pos2.x + 1.0, pos2.y, t) - Waves.height(pos2.x - 1.0, pos2.y, t)) * 0.5 * raw
		var gz := (Waves.height(pos2.x, pos2.y + 1.0, t) - Waves.height(pos2.x, pos2.y - 1.0, t)) * 0.5 * raw
		var gr := Vector2(gx, gz)
		vel += (-gr * 3.0 + (world.wind_dir() as Vector2) * 0.35) * storm * dt
		yaw_rate += gr.dot(side) * 1.5 * storm * dt
	var np := pos2 + vel * dt
	var ny := yaw + yaw_rate * dt
	# --- M18 review: the whole move is swept (sideways drift and turning too); a turn alone is allowed only when it
	# is clear by itself (it used to be applied whenever the move was blocked, swinging the hull into rocks / rafts)
	if _m18_blocked(world, pos2, yaw, np, ny, g0):
		if not _m18_blocked(world, pos2, yaw, pos2, ny, g0): yaw = ny
		vel = -vel * 0.15
		yaw_rate *= 0.5
	else:
		pos2 = np
		yaw = ny

# --- M18 review: points of the hull's waterline outline, 0.4 m apart (bow tip, sides, stern tip; local, bow -Z)
const M18_OUTLINE := [Vector3(0.0, 0.0, -M18_HALF_L), Vector3(0.0, 0.0, M18_HALF_L),
	Vector3(0.25, 0.0, -1.6), Vector3(-0.25, 0.0, -1.6), Vector3(0.25, 0.0, 1.6), Vector3(-0.25, 0.0, 1.6),
	Vector3(0.33, 0.0, -1.2), Vector3(-0.33, 0.0, -1.2), Vector3(0.33, 0.0, 1.2), Vector3(-0.33, 0.0, 1.2),
	Vector3(0.37, 0.0, -0.8), Vector3(-0.37, 0.0, -0.8), Vector3(0.37, 0.0, 0.8), Vector3(-0.37, 0.0, 0.8),
	Vector3(0.37, 0.0, -0.4), Vector3(-0.37, 0.0, -0.4), Vector3(0.37, 0.0, 0.4), Vector3(-0.37, 0.0, 0.4),
	Vector3(0.37, 0.0, 0.0), Vector3(-0.37, 0.0, 0.0)]
const M18_RAY_Y := [0.12, 0.36]   # --- M18 review: m above the keel the outline is swept at (the hull side is 0.45 m)
static var _m18_probe: SphereShape3D = null

## Would the hull moving from pose (p0, y0) to (p, yw) run aground (sand under the keel shallower than M18_SHALLOW,
## and no deeper than where it is now, so it can always back out) or into a rock / the shore / another structure?
## --- M18 review: each outline point is swept at the waterline from where it is to where it would be (plus a
## margin), so sideways drift and turning are tested like moving ahead, and a hull that touches something can
## always move away from it (only points moving toward an obstacle hit it).
## Two heights on the hull's side (above the keel), so a raft or another hull riding a little higher or lower on the
## waves is still met. Nothing solid within reach of the hull at all (open sea) skips the rays.
func _m18_blocked(world, p0: Vector2, y0: float, p: Vector2, yw: float, g_now: float) -> bool:
	var g := m18_ground(world, p, yw)
	if g > -M18_SHALLOW and g >= g_now - 0.0001: return true
	if not is_inside_tree(): return false
	var space := get_world_3d().direct_space_state
	var ex: Array[RID] = [get_rid()]
	var base := m18_xf.origin.y
	if _m18_probe == null: _m18_probe = SphereShape3D.new()
	_m18_probe.radius = M18_HALF_L + 0.35 + p.distance_to(p0) + absf(wrapf(yw - y0, -PI, PI)) * M18_HALF_L
	var pq := PhysicsShapeQueryParameters3D.new()
	pq.shape = _m18_probe
	pq.transform = Transform3D(Basis(), Vector3(p0.x, base + 0.25, p0.y))
	pq.collision_mask = 1 | 2
	pq.exclude = ex
	if space.intersect_shape(pq, 1).is_empty(): return false
	for l in M18_OUTLINE:
		var a := m18_local2(p0, y0, l)
		var b := m18_local2(p, yw, l)
		var d := b - a
		var n := d.length()
		if n < 0.00001: continue
		var e := b + d / n * 0.15
		for hy in M18_RAY_Y:
			var h: float = base + float(hy)
			var q := PhysicsRayQueryParameters3D.create(Vector3(a.x, h, a.y), Vector3(e.x, h, e.y), 1 | 2, ex)
			if not space.intersect_ray(q).is_empty(): return true
	return false

## Server: one paddle stroke by player `peer` at the raft's edge, along `dir` (the paddler's view). Strokes of
## several players stack with diminishing returns (each other paddler who stroked within M18_RAFT_WINDOW makes this
## stroke weaker); a stroke never takes the raft past M18_RAFT_MAX along it, and an anchored raft does not move.
## Returns whether the stroke pushed the raft.
func m18_paddle(dir: Vector2, t: float, peer: int) -> bool:
	if is_land or _m18_canoe or _anchor_down or _foundations == 0: return false
	if not dir.is_finite() or dir.length() < 0.01: return false
	var d := dir.normalized()
	while not _m18_strokes.is_empty() and t - float(_m18_strokes[0][0]) > M18_RAFT_WINDOW: _m18_strokes.pop_front()
	var others := {}
	for e in _m18_strokes:
		if int(e[1]) != peer: others[int(e[1])] = true
	var share := 1.0 / (1.0 + 0.6 * others.size())
	_m18_strokes.append([t, peer])
	var along := vel.dot(d)
	if along < M18_RAFT_MAX:
		vel += d * minf(M18_RAFT_J * share / pow(sqrt(float(_foundations)), 0.75), M18_RAFT_MAX - along)
	return true
# --- end M18 boats

# --- M18 verify: water lid. The dugout's floor is 0.08 m above the keel and the keel 0.13 m below the waterline,
# so the sea surface cut through the open hull and showed inside it as a sheet of shallow-water foam (and the moon's
# glitter at night). An invisible lid across the hull just below the gunwales writes depth in the transparent pass
# before the sea is drawn (lower render priority), so the sea inside the hull fails the depth test; the hull
# interior (opaque, drawn earlier) stays as it is. Outline: the inner wall at the lid height, measured on canoe.glb
# (never wider than the outer wall less 8 mm, so no water outside the hull is hidden).
const M18_LID_Y := 0.42   # --- M21 polish: raised close to the 0.45 m gunwale so storm crests never enter the hull
const M18_LID_PROFILE := [Vector2(-1.78, 0.0), Vector2(-1.7, 0.139), Vector2(-1.6, 0.2), Vector2(-1.5, 0.234),
	Vector2(-1.3, 0.259), Vector2(-1.1, 0.285), Vector2(-0.9, 0.303), Vector2(-0.6, 0.316), Vector2(-0.3, 0.325),
	Vector2(0.0, 0.327), Vector2(0.3, 0.325), Vector2(0.6, 0.318), Vector2(0.9, 0.302), Vector2(1.1, 0.279),
	Vector2(1.3, 0.258), Vector2(1.5, 0.219), Vector2(1.6, 0.167), Vector2(1.68, 0.0)]   # (z, half width) in m
const M18_LID_PRIORITY := -1   # the sea is drawn at the default priority 0
static var _m18_lid_mesh: ArrayMesh = null

static func m18_lid_mesh() -> ArrayMesh:
	if _m18_lid_mesh != null: return _m18_lid_mesh
	var vs := PackedVector3Array()
	for i in M18_LID_PROFILE.size() - 1:
		var a: Vector2 = M18_LID_PROFILE[i]
		var b: Vector2 = M18_LID_PROFILE[i + 1]
		var al := Vector3(-a.y, M18_LID_Y, a.x); var ar := Vector3(a.y, M18_LID_Y, a.x)
		var bl := Vector3(-b.y, M18_LID_Y, b.x); var br := Vector3(b.y, M18_LID_Y, b.x)
		for v in [al, ar, br, al, br, bl]: vs.append(v)
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = vs
	var m := ArrayMesh.new()
	m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	var sh := Shader.new()
	sh.code = "shader_type spatial;\nrender_mode unshaded, cull_disabled, depth_draw_always, shadows_disabled;\nvoid fragment() { ALBEDO = vec3(0.0); ALPHA = 0.0; }\n"
	var mat := ShaderMaterial.new()
	mat.shader = sh
	mat.render_priority = M18_LID_PRIORITY
	m.surface_set_material(0, mat)
	_m18_lid_mesh = m
	return m

func _m18_lid_build(xf: Transform3D, list: Array) -> void:
	var lid := MeshInstance3D.new()
	lid.name = "M18WaterLid"
	lid.mesh = m18_lid_mesh()
	lid.transform = xf
	lid.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	lid.gi_mode = GeometryInstance3D.GI_MODE_DISABLED
	add_child(lid)
	list.append(lid)
# --- end M18 verify
