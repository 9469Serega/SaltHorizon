extends CharacterBody3D
## Player: first-person controller (local) or interpolated puppet (remote).

const WALK := 4.6
const RUN := 7.0
const SWIM := 3.4
const JUMP := 5.2
const GRAV := 15.0
const INV_SIZE := 36
const HOTBAR := 9

var peer_id := 1
var is_local := false

# stats
var health := 100.0
var food := 100.0
var water := 100.0
var oxygen := 100.0
var dead := false
var swimming := false
var under := false
var _death_t := 0.0

# inventory: Array of {id, n} or null
var inv: Array = []
var sel := 0
var held := ""

# nodes
var cam: Camera3D
var model: Node3D
var parts := {}
var view_holder: Node3D
var view_item: Node3D
var fp_arm: Node3D
const FP_POS := Vector3(0.24, -0.27, -0.4)
const FP_ROT := Vector3(-25, 15, -10)
var hand_item: Node3D
var name_tag: Label3D
var rope_mesh: MeshInstance3D
var ghost: MeshInstance3D
var _ghost_mat_ok: StandardMaterial3D
var _ghost_mat_bad: StandardMaterial3D

# camera
var pitch := 0.0
var _bob_t := 0.0

# structure attachment
var on_sid := 0
var helm_sid := 0
var _throttle := 0
var _steer := 0.0
var _helm_send := 0.0

# network
var _send_acc := 0.0
var _net := {}
var _anim_speed := 0.0
var _remote_flags := 0

# tools
var _swing_t := 0.0
var _cooldown := 0.0
var hook_state := "idle"   # idle charging flying water reeling
var hook_pos := Vector3.ZERO
var hook_vel := Vector3.ZERO
var hook_charge := 0.0
var hook_node: Node3D
var hooked := []           # debris ids carried by the hook
var fish_state := "idle"   # idle flying water bite
var fish_t := 0.0
var build_kind := "foundation"
var build_rot := 0
var _target := {}
var _build := {}
var bed := {}
var asleep := false
var discovered := {}
var _disc_acc := 0.0

var world: Node
var hud: Node

func _ready() -> void:
	world = get_parent().get_parent()
	is_local = peer_id == Game.my_id()
	collision_layer = 4
	collision_mask = 1 | 2
	floor_max_angle = deg_to_rad(62)
	floor_snap_length = 0.4
	var cs := CollisionShape3D.new()
	var cap := CapsuleShape3D.new(); cap.radius = 0.32; cap.height = 1.75
	cs.shape = cap; cs.position.y = 0.875
	add_child(cs)
	# --- M21 char: choose male/female procedural model + skin/hair/shirt appearance
	char_look = Game.player_look(peer_id)
	_m21_build_body(char_look)
	if is_local:
		_setup_local()
	else:
		Game.players_changed.connect(_m21_on_players_changed)
		name_tag = Label3D.new()
		name_tag.text = Game.player_label(peer_id)
		name_tag.billboard = BaseMaterial3D.BILLBOARD_ENABLED
		name_tag.position.y = 2.15
		name_tag.font_size = 48
		name_tag.pixel_size = 0.004
		name_tag.outline_size = 10
		name_tag.no_depth_test = true
		# --- M19 verify: drawn after the sea surface (priority 0, transparent, sorted nearer): the sea covered the
		# part of the name that lay over the water on screen (seen from a raft or a canoe)
		name_tag.render_priority = 3
		name_tag.outline_render_priority = 2
		add_child(name_tag)
		set_physics_process(false)

# --- M21 char: build/rebuild character body model and apply shirt, skin and hair tints
var char_look := {"body": "m", "skin": 1, "hair": 0}
var m21_body_model := "player"

func _m21_build_body(look: Dictionary) -> void:
	char_look = Game.sanitize_look(look)
	var want_m := "player_female" if str(char_look["body"]) == "f" else "player"
	if model != null and is_instance_valid(model):
		model.queue_free()
		model = null
	_m19p_done = false
	_m19p_rig.clear()
	parts.clear()
	m21_body_model = want_m
	model = Game.model_instance(want_m)
	add_child(model)
	for n in ["torso", "head", "arm_l", "arm_r", "leg_l", "leg_r"]:
		parts[n] = model.find_child(n, true, false)
	_tint(Game.player_color(peer_id))
	_m21_tint_node(model, char_look)
	if hand_item == null or not is_instance_valid(hand_item):
		hand_item = Node3D.new()
	elif hand_item.get_parent() != null:
		hand_item.get_parent().remove_child(hand_item)
	if parts["arm_r"]:
		parts["arm_r"].add_child(hand_item)
		hand_item.position = Vector3(0, -0.62, 0.05)
		hand_item.rotation = Vector3(-PI / 2, 0, 0)
	if is_local:
		for n in Game._all_children(model):
			if n is GeometryInstance3D:
				n.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY

func _m21_tint_node(root_n: Node, look: Dictionary) -> void:
	if root_n == null: return
	var skin_col: Color = Game.SKIN_TONES[clampi(int(look.get("skin", 1)), 0, Game.SKIN_TONES.size() - 1)]
	var hair_col: Color = Game.HAIR_COLORS[clampi(int(look.get("hair", 0)), 0, Game.HAIR_COLORS.size() - 1)]
	var shirt_col: Color = Game.player_color(peer_id)
	for n in Game._all_children(root_n):
		if n is MeshInstance3D and n.mesh:
			for i in n.mesh.get_surface_count():
				var m: Material = n.mesh.surface_get_material(i)
				if not (m is StandardMaterial3D): continue
				var rnm: String = m.resource_name.to_lower()
				if rnm.begins_with("skin") or rnm.begins_with("arm_skin") or rnm.begins_with("hand") or rnm.begins_with("fp_skin"):
					var ms: StandardMaterial3D = m.duplicate()
					ms.albedo_color = skin_col
					n.set_surface_override_material(i, ms)
				elif rnm.begins_with("hair") and not rnm.begins_with("hair_tie"):
					var mh: StandardMaterial3D = m.duplicate()
					mh.albedo_color = hair_col
					n.set_surface_override_material(i, mh)
				elif rnm.begins_with("shirt") or rnm.begins_with("sleeve") or rnm.begins_with("linen"):
					var mc: StandardMaterial3D = m.duplicate()
					mc.albedo_color = shirt_col
					n.set_surface_override_material(i, mc)

func m21_set_look(look: Dictionary) -> void:
	var nl := Game.sanitize_look(look)
	var body_changed := str(nl["body"]) != str(char_look.get("body", "m"))
	char_look = nl
	if body_changed or model == null:
		_m21_build_body(char_look)
		_make_held_models()
		if is_local and view_holder != null:
			_m21_rebuild_fp_arms()
	else:
		_m21_tint_node(model, char_look)
		if is_local:
			_m21_tint_node(fp_arm, char_look)
			_m21_tint_node(_fp_lh, char_look)

func _m21_rebuild_fp_arms() -> void:
	var arm_name := "fp_arm_female" if str(char_look.get("body", "m")) == "f" else "fp_arm"
	if fp_arm != null and is_instance_valid(fp_arm):
		fp_arm.queue_free()
	fp_arm = Game.model_instance(arm_name)
	for n in Game._all_children(fp_arm):
		if n is GeometryInstance3D: n.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_m21_tint_node(fp_arm, char_look)
	view_holder.add_child(fp_arm)
	if _fp_lh != null and is_instance_valid(_fp_lh):
		for c in _fp_lh.get_children(): c.queue_free()
		var arm_l := Game.model_instance(arm_name)
		_fp_mirror_x(arm_l)
		_m21_tint_node(arm_l, char_look)
		_fp_lh.add_child(arm_l)

func _m21_on_players_changed() -> void:
	if is_local or not is_inside_tree(): return
	if Game.players.has(peer_id):
		var nl := Game.player_look(peer_id)
		if nl != char_look:
			m21_set_look(nl)
		if name_tag: name_tag.text = Game.player_label(peer_id)
# --- end M21 char

func _tint(c: Color) -> void:
	for n in Game._all_children(model):
		if n is MeshInstance3D and n.mesh:
			for i in n.mesh.get_surface_count():
				var m: Material = n.mesh.surface_get_material(i)
				if m and m.resource_name.begins_with("shirt") and m is StandardMaterial3D:
					var m2: StandardMaterial3D = m.duplicate()
					m2.albedo_color = c
					n.set_surface_override_material(i, m2)

func _setup_local() -> void:
	cam = Camera3D.new()
	cam.position = Vector3(0, 1.62, 0)
	cam.fov = 75.0
	cam.near = 0.05
	cam.far = 3000.0
	add_child(cam)
	cam.current = true
	for n in Game._all_children(model):
		if n is GeometryInstance3D:
			n.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY
	view_holder = Node3D.new()
	view_holder.position = FP_POS
	view_holder.rotation_degrees = FP_ROT
	view_holder.scale = Vector3.ONE * 0.8
	cam.add_child(view_holder)
	var arm_name := "fp_arm_female" if str(char_look.get("body", "m")) == "f" else "fp_arm"   # --- M21 char
	fp_arm = Game.model_instance(arm_name)
	for n in Game._all_children(fp_arm):
		if n is GeometryInstance3D: n.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_m21_tint_node(fp_arm, char_look)
	view_holder.add_child(fp_arm)
	_fp_setup()
	rope_mesh = MeshInstance3D.new()
	rope_mesh.mesh = ImmediateMesh.new()
	rope_mesh.top_level = true
	var rm := StandardMaterial3D.new(); rm.albedo_color = Color(0.85, 0.75, 0.5); rm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	rope_mesh.material_override = rm
	add_child(rope_mesh)
	hook_node = Node3D.new()
	hook_node.top_level = true
	add_child(hook_node)
	ghost = MeshInstance3D.new()
	ghost.top_level = true
	ghost.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(ghost)
	_ghost_mat_ok = StandardMaterial3D.new()
	_ghost_mat_ok.albedo_color = Color(0.3, 1.0, 0.4, 0.4)
	_ghost_mat_ok.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_ghost_mat_ok.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_ghost_mat_bad = _ghost_mat_ok.duplicate()
	_ghost_mat_bad.albedo_color = Color(1.0, 0.25, 0.2, 0.4)
	inv.resize(INV_SIZE)
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED

func spawn_init() -> void:
	if not load_character():
		inv.fill(null)
		add_item("hook", 1); add_item("hammer", 1)
		add_item("wood", 6); add_item("leaves", 4); add_item("plastic", 4); add_item("rope", 1); add_item("stick", 2)
	_on_slot_changed()

# ================================================================== inventory
func count(id: String) -> int:
	var c := 0
	for s in inv:
		if s and s["id"] == id: c += s["n"]
	return c

func has_cost(cost: Dictionary) -> bool:
	for k in cost:
		if count(k) < cost[k]: return false
	return true

func pay(cost: Dictionary) -> bool:
	if not has_cost(cost): return false
	for k in cost:
		remove_item(k, cost[k])
	return true

func remove_item(id: String, n: int) -> void:
	for i in range(inv.size() - 1, -1, -1):
		if n <= 0: break
		var s = inv[i]
		if s and s["id"] == id:
			var take := mini(n, s["n"])
			s["n"] -= take; n -= take
			if s["n"] <= 0: inv[i] = null
	_on_inv_changed()

func add_item(id: String, n: int) -> int:
	var st := Items.stack_of(id)
	for s in inv:
		if n <= 0: break
		if s and s["id"] == id and s["n"] < st:
			var old_n: int = int(s["n"])
			var add := mini(n, st - old_n); s["n"] = old_n + add; n -= add
			if s.has("spoil"):   # --- M22 farm: fresh additions average stack spoilage
				s["spoil"] = float(s["spoil"]) * float(old_n) / float(s["n"])
	for i in inv.size():
		if n <= 0: break
		if inv[i] == null:
			var add := mini(n, st)
			inv[i] = {"id": id, "n": add}; n -= add
	_on_inv_changed()
	return n

func receive_items(items: Dictionary) -> void:
	for k in items:
		var n := int(items[k])
		if n <= 0: continue
		var left := add_item(k, n)
		if hud: hud.notify("+%d %s" % [n - left, Items.item_name(k)])
		if left > 0 and hud: hud.notify("Инвентарь полон!")

func _on_inv_changed() -> void:
	_on_slot_changed()
	if hud: hud.refresh_inventory()

func _on_slot_changed() -> void:
	var s = inv[sel] if inv.size() > sel else null
	var id: String = s["id"] if s else ""
	if id != held:
		held = id
		_m21_equip_t = 0.20   # --- M21 FP: smooth equip raise when changing slot
		_cancel_tools()
		_make_held_models()
		_send_state(true)
	if hud: hud.refresh_hotbar()

func _make_held_models() -> void:
	for n in hand_item.get_children(): n.queue_free()
	var keep := _fp_keep_eaten_item()
	if view_holder:
		for n in view_holder.get_children():
			if n != fp_arm and n != keep: n.queue_free()
		view_item = null
	_update_dive_light()
	var mname := _held_model_name(held)
	if mname == "": return
	var mi := MeshInstance3D.new(); mi.mesh = Game.model_mesh(mname)
	# the local body is shadow-only (see _setup_local); its third-person item must be too, or it floats in
	# front of the first-person camera while swimming (the swim pose swings that arm forward)
	if is_local: mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY
	hand_item.add_child(mi)
	if view_holder:
		var v := MeshInstance3D.new(); v.mesh = Game.model_mesh(mname)
		v.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		# tools: handle (model -Z) runs through the fist along +Y, blade/head up
		v.rotation_degrees = Vector3(90, -90, 0)
		v.position = Vector3(0, -0.1, 0)
		if held.begins_with("spear"): v.position = Vector3(0, -0.75, 0)
		elif held == "rod": v.position = Vector3(0, -0.35, 0)
		elif held == "bow": v.rotation = Vector3.ZERO; v.position = Vector3(0, 0, 0.18)   # grip the riser, string toward the eye
		elif held == "paint_brush": v.rotation_degrees = Vector3(0, 0, 0); v.position = Vector3(0, 0.08, 0)   # --- M24: bristles up out of fist
		if Items.ITEMS.get(held, {}).get("kind", "") != "tool":
			# small items rest on top of the fist
			v.rotation = Vector3(0.3, 0.4, 0); v.scale = Vector3.ONE * 0.5; v.position = Vector3(0.0, 0.06, -0.02)
			# --- M18 visual: items that floated above the fist are placed by the centre of their mesh (whatever its origin)
			if M18_VIS_GRIP.has(held) and v.mesh:
				var vg: Array = M18_VIS_GRIP[held]
				v.rotation = vg[1]; v.scale = Vector3.ONE * float(vg[2])
				v.position = (vg[0] as Vector3) - v.transform.basis * v.mesh.get_aabb().get_center()
		if keep: v.visible = false   # shown once the eaten one is gone
		if m18_seat_sid != 0: v.visible = false   # --- M18 boats: seated, the hands hold the paddle instead
		view_holder.add_child(v)
		view_item = v

# --- M18 visual: first-person grip of small hand items whose model floated above the fist: [where the centre of the
# model sits in the fist (view holder space: the thumb / index ring opening is at about +0.03 y), rotation, scale].
# The pearl lies in the ring of thumb and index finger; the vine coil lies across the fist, its lower loops gripped.
const M18_VIS_GRIP := {
	"pearl": [Vector3(0.0, 0.044, -0.018), Vector3(0.3, 0.4, 0.0), 0.55],
	"vine": [Vector3(0.0, 0.045, -0.02), Vector3(0.25, 0.4, 1.45), 0.42],
}

var _dive_light: SpotLight3D
func _update_dive_light() -> void:
	var want := held == "dive_lamp"
	if want and _dive_light == null:
		_dive_light = SpotLight3D.new()
		_dive_light.light_color = Color(1.0, 0.95, 0.8)
		_dive_light.light_energy = 6.0
		_dive_light.spot_range = 28.0
		_dive_light.spot_angle = 28.0
		_dive_light.spot_attenuation = 0.8
		_dive_light.shadow_enabled = is_local
		_dive_light.light_volumetric_fog_energy = 2.0
		if is_local: cam.add_child(_dive_light)
		else:
			_dive_light.position = Vector3(0, 1.5, 0)
			add_child(_dive_light)
	elif not want and _dive_light != null:
		_dive_light.queue_free(); _dive_light = null

func _held_model_name(id: String) -> String:
	if id == "": return ""
	var it: Dictionary = Items.ITEMS.get(id, {})
	if it.has("model"): return it["model"]
	match id:
		"cup", "cup_salt", "cup_fresh": return id
		"coconut", "coconut_open": return "coconut"
		"stick": return "stick"
		"vine": return "vine"
		"crab_meat", "cooked_crab": return "crab"
		"pearl": return "pearl"
		"oyster": return "oyster"
		"sea_cucumber", "cooked_cucumber": return "sea_cucumber"
		"air_tank": return "air_tank"
		"flippers": return "flippers"
		"stone": return "stone_item"
		"raw_fish": return "fish"
		"cooked_fish": return "fish_cooked"
		"wood": return "plank"
		"leaves": return "leaves"
		"plastic": return "bottle"
		"scrap": return "scrap"
		"iron_ore": return "ore"
		"map": return "map"
		"rope": return "rope_coil"
		"ingot": return "ingot"
		"clay": return "clay_item"
		"arrow": return "arrow"
		"dried_meat", "dried_fish": return "jerky"
		"fish_soup", "meat_stew": return "soup_bowl"
		"herbal_tea": return "cup_fresh"
		"obsidian": return "obsidian"
		"turtle_shell": return "turtle_shell"
		"berries": return "berries"
		"raw_meat": return "meat_raw"
		"cooked_meat": return "meat_cooked"
		"raw_shark": return "shark_raw"
		"cooked_shark": return "shark_cooked"
		"bandage": return "bandage"
	return ""

# ================================================================== input
func _unhandled_input(e: InputEvent) -> void:
	if not is_local or dead: return
	if hud and hud.is_menu_open(): return
	if e is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		var ms19 := Game.mouse_sens * m19s_sens()   # --- M19 spyglass: slower through the eyepiece
		rotation.y -= e.relative.x * ms19
		pitch = clampf(pitch - e.relative.y * ms19, -1.5, 1.5)
		cam.rotation.x = pitch
	if e is InputEventMouseButton and e.pressed:
		if e.button_index == MOUSE_BUTTON_WHEEL_UP: _select((sel + HOTBAR - 1) % HOTBAR)
		elif e.button_index == MOUSE_BUTTON_WHEEL_DOWN: _select((sel + 1) % HOTBAR)
		elif e.button_index == MOUSE_BUTTON_LEFT: _primary_press()
		elif e.button_index == MOUSE_BUTTON_RIGHT: _secondary_press()
	if e is InputEventMouseButton and not e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
		_primary_release()
	if e is InputEventKey and e.pressed and not e.echo:
		if e.keycode >= KEY_1 and e.keycode <= KEY_9:
			_select(e.keycode - KEY_1)
		elif Game.matches_key("interact", e.keycode):   # --- M20 UI: rebindable controls
			_interact()
		elif Game.matches_key("station", e.keycode):   # --- M20 UI: open station window directly
			_m20_open_target_station()
		elif Game.matches_key("rotate", e.keycode) and held == "hammer":
			build_rot = (build_rot + 1) % 4
		elif Game.matches_key("drop", e.keycode):
			_drop_selected()
		elif Game.matches_key("map", e.keycode):
			if count("map") > 0:
				if hud: hud.toggle_map()
			elif hud: hud.notify("Нужна карта (исследование «Картография»)")
		elif helm_sid != 0:
			if Game.matches_key("move_fwd", e.keycode): _throttle = mini(_throttle + 1, 3); _helm_send = 1.0
			elif Game.matches_key("move_back", e.keycode): _throttle = maxi(_throttle - 1, -1); _helm_send = 1.0
			elif Game.matches_key("jump", e.keycode): _release_helm()

func _select(i: int) -> void:
	sel = i
	_on_slot_changed()

func _drop_selected() -> void:
	var s = inv[sel]
	if s == null: return
	if hud: hud.notify("Выброшено: %s" % Items.item_name(s["id"]))
	s["n"] -= 1
	if s["n"] <= 0: inv[sel] = null
	_on_inv_changed()

# ================================================================== physics
func _physics_process(dt: float) -> void:
	if dead:
		_death_t -= dt
		if _death_t <= 0.0: _respawn()
		return
	if m18_seat_sid != 0:   # --- M18 boats: seated in a canoe (not a physics body until standing up)
		_m18_seated_tick(dt)
		return
	var t := Game.now()
	var surf := Waves.height(global_position.x, global_position.z, t)
	var feet := global_position.y
	var was_swimming := swimming
	swimming = feet < surf - 1.05 and not is_on_floor()
	if feet < surf - 1.05 and is_on_floor() and feet < surf - 1.4: swimming = true
	if swimming and not was_swimming:
		if velocity.y < -7.0: Game.sfx("dive_splash", global_position, -5.0, 0.05)
		elif velocity.y < -2.0: Game.sfx("splash", global_position, -2.0)
	under = cam.global_position.y < surf - 0.05
	_breath_sfx(dt)
	var menu: bool = (hud != null and hud.is_menu_open()) or asleep
	var input := Vector2.ZERO
	if not menu and helm_sid == 0:
		input = Input.get_vector("ui_left", "ui_right", "ui_up", "ui_down")
		var k := Vector2(float(Game.is_action_down("move_right")) - float(Game.is_action_down("move_left")), float(Game.is_action_down("move_back")) - float(Game.is_action_down("move_fwd")))   # --- M20 UI
		if k != Vector2.ZERO: input = k.normalized()
	var basis_y := Basis(Vector3.UP, rotation.y)
	var dir := basis_y * Vector3(input.x, 0, input.y)
	if swimming:
		var look := (global_transform.basis * Basis(Vector3.RIGHT, cam.rotation.x)) * Vector3(input.x, 0, input.y)
		var v := look * SWIM * (1.45 if count("flippers") > 0 else 1.0)
		v *= m17_swim_mul()   # --- M17 status: a broken leg swims slower
		v *= Skills.swim_mul(skill_level("swimming"))   # --- M18 skills: a trained swimmer is faster
		if Game.is_action_down("jump") and not menu: v.y += 3.0
		if Game.is_action_down("dive") and not menu: v.y -= 3.0
		# buoyancy: float with head just above surface
		var target_y := surf - 1.25
		if not Game.is_action_down("dive") and look.y > -0.3:
			v.y += clampf((target_y - feet) * 3.0, -2.0, 3.0)
		velocity = velocity.lerp(v, 1.0 - exp(-dt * 4.0))
		if Game.is_action_down("jump") and is_on_wall() and not menu:
			velocity.y = 7.0
	else:
		var spd := m18_ground_speed(Game.is_action_down("sprint"))   # --- M17 status: fracture / fatigue limit speed (--- M18 skills: + fitness)
		var hv := dir * spd
		var acc := 12.0 if is_on_floor() else 3.0
		velocity.x = lerpf(velocity.x, hv.x, 1.0 - exp(-dt * acc))
		velocity.z = lerpf(velocity.z, hv.z, 1.0 - exp(-dt * acc))
		velocity.y -= GRAV * dt
		if is_on_floor() and Game.is_action_down("jump") and not menu and m17_can_jump():   # --- M17 status
			velocity.y = JUMP
	if feet < Game.SEA_FLOOR + 0.5: velocity.y = maxf(velocity.y, 0.0)
	move_and_slide()
	# what are we standing on?
	on_sid = 0
	if is_on_floor():
		for i in get_slide_collision_count():
			var c := get_slide_collision(i)
			if c.get_collider() is Structure:
				on_sid = c.get_collider().sid
				break
	if helm_sid != 0:
		var s: Structure = world.structures.get(helm_sid)
		if s == null: helm_sid = 0
		else:
			var st := float(Game.is_action_down("move_left")) - float(Game.is_action_down("move_right"))   # --- M20 UI
			if st != _steer: _steer = st; _helm_send = 1.0
			_helm_send += dt
			if _helm_send >= 0.25:
				_helm_send = 0.0
				world.rq_interact.rpc_id(1, helm_sid, _helm_key(s), "helm_input", [_throttle, _steer])
	_anim_speed = Vector2(velocity.x, velocity.z).length()
	_survival(dt)
	_m18_skills_tick(dt)   # --- M18 skills: fitness and swimming experience
	_qt += dt
	if _qt > 1.0:
		_qt = 0.0
		quest_tick()
	_discover_tick(dt)   # --- M18 boats: moved into a function (it also runs while seated in a canoe)
	_tools(dt, t)
	_update_target()
	_animate(dt)
	_send_acc += dt
	if _send_acc > 0.066:
		_send_acc = 0.0
		_send_state(false)

## New islands and wrecks come into view (once a second).
func _discover_tick(dt: float) -> void:
	_disc_acc += dt
	if _disc_acc > 1.0:
		_disc_acc = 0.0
		for isl in world.islands:
			if not discovered.has(str(isl.idx)) and Vector2(isl.position.x - global_position.x, isl.position.z - global_position.z).length() < isl.radius + 220.0:
				discovered[str(isl.idx)] = true
				if hud and isl.idx > 0: hud.notify("Открыт новый остров!")
		for wi in world.wrecks.size():
			var wp: Vector3 = world.wrecks[wi]["node"].global_position
			# --- M19 review: a wreck only charted through the spyglass ("sw<i>" beside "w<i>") is found once reached
			if (not discovered.has("w%d" % wi) or discovered.has("sw%d" % wi)) and wp.distance_to(global_position) < 90.0:
				discovered["w%d" % wi] = true
				discovered.erase("sw%d" % wi)
				if hud: hud.notify("Найден затонувший корабль!")

func _helm_key(s: Structure) -> String:
	for k in s.pieces:
		if s.pieces[k]["kind"] == "helm": return k
	return ""

## Breath bubbles (local player, cosmetic). They are released in puffs on a ring just above and in front
## of the face, around the line of sight rather than across it, and drift up and away in world space.
## The material fades out everything nearer than ~0.6 m to the camera (so no bubble ever covers the view)
## and anything that reaches the water surface; clear centre, silvery rim and a sharp highlight.
const BUBBLE_SHADER := """
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_back, specular_schlick_ggx, shadows_disabled;
uniform float fade_near = 0.6;
uniform float fade_far = 1.0;
uniform float surface_y = 0.0;
void fragment() {
	float rim = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 2.2);
	float wy = (INV_VIEW_MATRIX * vec4(VERTEX, 1.0)).y;
	float fade = smoothstep(fade_near, fade_far, length(VERTEX)) * smoothstep(surface_y + 0.02, surface_y - 0.15, wy);
	ALBEDO = vec3(0.75, 0.9, 0.95);
	ROUGHNESS = 0.04;
	SPECULAR = 1.0;
	float glint = pow(clamp(dot(NORMAL, normalize(vec3(0.35, 0.75, 0.55))), 0.0, 1.0), 48.0);
	EMISSION = vec3(0.5, 0.72, 0.78) * rim * 0.6 + vec3(0.9) * glint;
	ALPHA = clamp(0.06 + rim * 0.8 + glint, 0.0, 1.0) * fade;
}
"""
var _bubbles: GPUParticles3D
var _bubble_mat: ShaderMaterial
func _update_bubbles() -> void:
	if _bubbles == null:
		if not under: return
		_bubbles = GPUParticles3D.new()
		_bubbles.amount = 12
		_bubbles.lifetime = 2.4
		_bubbles.explosiveness = 0.55          # one puff per exhale
		_bubbles.randomness = 0.3
		_bubbles.local_coords = false
		_bubbles.visibility_aabb = AABB(Vector3(-2, -1, -2), Vector3(4, 7, 4))
		var pm := ParticleProcessMaterial.new()
		pm.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_RING
		pm.emission_ring_axis = Vector3(0, 1, 0)
		pm.emission_ring_radius = 0.24; pm.emission_ring_inner_radius = 0.14; pm.emission_ring_height = 0.06
		pm.direction = Vector3(0, 1, -0.2); pm.spread = 18.0
		pm.initial_velocity_min = 0.35; pm.initial_velocity_max = 0.7
		pm.gravity = Vector3(0, 1.1, 0)       # buoyancy
		pm.damping_min = 0.3; pm.damping_max = 0.6
		pm.scale_min = 0.5; pm.scale_max = 1.4
		pm.turbulence_enabled = true; pm.turbulence_noise_strength = 0.25; pm.turbulence_noise_scale = 2.0
		_bubbles.process_material = pm
		var q := SphereMesh.new(); q.radius = 0.01; q.height = 0.02; q.radial_segments = 12; q.rings = 6
		var sh := Shader.new(); sh.code = BUBBLE_SHADER
		_bubble_mat = ShaderMaterial.new(); _bubble_mat.shader = sh
		q.material = _bubble_mat
		_bubbles.draw_pass_1 = q
		_bubbles.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		cam.add_child(_bubbles)
		_bubbles.top_level = true             # yaw-only emitter frame: buoyancy stays world-up
	if under:
		var yb := Basis(Vector3.UP, cam.global_rotation.y)
		_bubbles.global_transform = Transform3D(yb, cam.global_position + yb * Vector3(0.0, 0.12, -0.3))
		var cp := cam.global_position
		_bubble_mat.set_shader_parameter("surface_y", Waves.height(cp.x, cp.z, Game.now()))
	_bubbles.emitting = under

func _survival(dt: float) -> void:
	if is_local: _update_bubbles()
	food = maxf(food - dt * 100.0 / 1500.0, 0.0)
	water = maxf(water - dt * 100.0 / 900.0 * (1.5 if swimming else 1.0), 0.0)
	if under:
		oxygen = maxf(oxygen - dt * 100.0 / m18_air_seconds(), 0.0)   # --- M18 skills: was (80 with an air tank, else 30) s, now x swimming
	else:
		oxygen = minf(oxygen + dt * 40.0, 100.0)
	if poison > 0.0:
		poison = maxf(poison - dt, 0.0)
		hurt(dt * 0.9, "Яд змеи")
	if food <= 0.0: hurt(dt * 0.8, "Голод")
	if water <= 0.0: hurt(dt * 1.2, "Жажда")
	if oxygen <= 0.0: hurt(dt * 8.0, "Утонул")
	m17_status(dt)   # --- M17 status effects (bleeding, food poisoning, fracture, exposure, fatigue)
	m19_hazard_tick(dt)   # --- M19 hazards: jellyfish burn, urchin spines, lionfish venom; touch checks
	m22_spoil_tick(dt)    # --- M22 farm: perishable food spoilage in inventory
	if world.m23_in_land_cave(global_position):   # --- M23 biomes: rocky grotto shelters from storm & cold
		warmth = minf(warmth + dt * 2.5, 100.0)
	_m24_comfort_tick(dt)   # --- M24 base comfort: shelter under canopy & cozy base energy/warmth bonus
	if food > 60.0 and water > 60.0 and health < 100.0 and not m17_blocks_regen():
		health = minf(health + dt * 0.4, 100.0)

func hurt(dmg: float, src: String) -> void:
	if dead: return
	health -= dmg
	if dmg >= 3.0:
		if hud: hud.flash_damage()
		var hs := "hurt"
		if src in ["Акула", "Молот-акула", "Барракуда"]: hs = "shark_bite"
		elif src in ["Кабан", "Мурена", "Змея"]: hs = "bite"
		Game.sfx(hs, null, -3.0, 0.05)
	if health <= 0.0:
		health = 0.0
		dead = true
		_death_t = 6.0
		_cancel_tools()
		_release_helm()
		m18_stand_up()   # --- M18 boats: out of the canoe
		if hud: hud.show_death(src)
	else:
		_m17_on_hurt(dmg, src)   # --- M17 status: big bites can start bleeding

func _respawn() -> void:
	dead = false
	_m17_reset()   # --- M17 status: a fresh start clears all effects
	_m19_reset()   # --- M19 hazards
	if asleep:     # --- M17 review: died in bed at night: up again, or input stays blocked with no overlay
		asleep = false
		world.rq_sleep.rpc_id(1, false)
		if hud: hud.show_sleep(false)
	health = 60.0; food = maxf(food, 40.0); water = maxf(water, 40.0); oxygen = 100.0
	velocity = Vector3.ZERO
	_under_t = 0.0   # no surface gasp on the first frame after respawning on land
	var placed := false
	if not bed.is_empty():
		var s: Structure = world.structures.get(int(bed["sid"]))
		if s and s.pieces.has(bed["key"]):
			global_position = s.nearest_cell_world(bed["key"]) + Vector3(0, 1.0, 0)
			placed = true
	if not placed:
		var raft: Structure = world.nearest_raft(global_position)
		if raft: global_position = raft.global_position + Vector3(0, 1.5, 0)
		else: global_position = Vector3(0, 3, 0)
	if hud: hud.hide_death()

func eat(id: String, slot_idx := -1) -> void:
	var it: Dictionary = Items.ITEMS[id]
	_fp_action("drink" if it.get("kind", "") == "drink" else "eat", 0.8)
	if it.get("kind", "") == "drink": get_tree().create_timer(0.27).timeout.connect(Game.sfx.bind("drink_gulp", null, -10.0, 0.04))
	else: get_tree().create_timer(0.27).timeout.connect(Game.sfx.bind("eat_crunch", null, -4.0, 0.06))
	food = clampf(food + it.get("food", 0), 0, 100)
	water = clampf(water + it.get("water", 0), 0, 100)
	if it.has("energy"):   # --- M22 farm: milk / stew / coco_milk restore energy
		energy = clampf(energy + float(it["energy"]), 0.0, 100.0)
	if it.get("cure", false) and poison > 0.0:
		poison = 0.0
		if hud: hud.notify("Яд выведен")
	var hp: float = it.get("hp", 0)
	if hp < 0: hurt(-hp, "Отравление")
	else: health = minf(health + hp, 100)
	_m18_meal_bonus(id, it)   # --- M18 skills: a practised cook's food restores more
	_m17_on_eat(id, it)   # --- M17 status: raw food may poison, herbal tea cures
	_m19_on_eat(it)   # --- M19 hazards: herbal tea cures lionfish venom
	var idx: int = sel if slot_idx < 0 else slot_idx
	var s = inv[idx]
	if s != null:
		s["n"] -= 1
		if s["n"] <= 0: inv[idx] = null
	if it.has("returns"):
		if inv[idx] == null: inv[idx] = {"id": it["returns"], "n": 1}
		else: add_item(it["returns"], 1)
	_on_inv_changed()

# ================================================================== targeting
func _ray(length: float, mask: int, areas := false) -> Dictionary:
	var from := cam.global_position
	var to := from - cam.global_transform.basis.z * length
	var q := PhysicsRayQueryParameters3D.create(from, to, mask, [get_rid()])
	q.collide_with_areas = areas
	return get_world_3d().direct_space_state.intersect_ray(q)

func _piece_from_hit(hit: Dictionary) -> Array:
	if hit.is_empty() or not (hit["collider"] is Structure): return []
	var s: Structure = hit["collider"]
	var owner_id := s.shape_find_owner(hit["shape"])
	var n = s.shape_owner_get_owner(owner_id)
	if n and n.has_meta("piece_key"): return [s, n.get_meta("piece_key")]
	return []

func _debris_in_view(max_d: float) -> int:
	var o := cam.global_position
	var d := -cam.global_transform.basis.z
	var best := -1; var bd := 1e9
	for id in world.debris:
		var n: Node3D = world.debris[id]["node"]
		if n == null: continue
		var to := n.global_position - o
		var along := to.dot(d)
		if along < 0 or along > max_d: continue
		var perp := (to - d * along).length()
		if perp < 0.9 and along < bd: bd = along; best = id
	return best

func _update_target() -> void:
	_target = {}
	if helm_sid != 0:
		_hint("W/S — паруса (%d), A/D — поворот, Пробел — отпустить штурвал" % _throttle)
		ghost.visible = false
		return
	var hit := _ray(4.0, 1 | 2 | 8, true)
	var did := _debris_in_view(3.5)
	if did >= 0:
		_target = {"type": "debris", "id": did}
		_hint("E — подобрать")
	elif not hit.is_empty():
		var col = hit["collider"]
		if col is Area3D and col.has_meta("creature_id"):
			var cid22 := int(col.get_meta("creature_id"))
			_target = {"type": "creature", "id": cid22}
			var gh22 := _m22_goat_hint(cid22)   # --- M22 fauna: tame / milk goat hint
			if gh22 != "": _hint(gh22)
			else: _hint("ЛКМ — атаковать" if held in ["spear", "axe", "spear_metal", "axe_metal", "spear_obsidian", "axe_obsidian", "knife"] else "")
		elif col is StaticBody3D and col.has_meta("note_id"):
			_target = {"type": "note", "id": int(col.get_meta("note_id"))}
			_hint("E — прочитать записку экспедиции")
		elif col is StaticBody3D and col.has_meta("lighthouse"):
			_target = {"type": "lighthouse"}
			if world.rescued: _hint("Сигнальный огонь горит")
			else: _hint("E — зажечь сигнальный огонь (20 досок, 6 ткани, 5 верёвок, прочитано записок: %d/%d)" % [notes_read.size(), Story.NOTES_NEEDED])
		elif col is StaticBody3D and col.has_meta("m19_clam"):   # --- M19 hazards: a giant clam (hint in _m19_update_target)
			_target = {"type": "m19_clam", "id": int(col.get_meta("m19_clam"))}
		elif col is StaticBody3D and col.has_meta("m23_spring"):   # --- M23 biomes: freshwater spring / waterfall
			_target = {"type": "m23_spring", "id": int(col.get_meta("m23_spring"))}
			_hint("E — набрать пресной воды в кружку" if count("cup") > 0 else "E — попить пресной воды из родника")
		elif col is StaticBody3D and col.has_meta("m23_kelp"):   # --- M23 biomes: giant kelp harvest
			_target = {"type": "m23_kelp", "id": str(col.get_meta("m23_kelp"))}
			_hint("E — собрать морскую ламинарию")
		elif col is StaticBody3D and col.has_meta("m23_cave_ore"):   # --- M23 biomes: land cave ore & salt vein
			_target = {"type": "m23_cave_ore", "id": str(col.get_meta("m23_cave_ore"))}
			_hint("E — добыть руду и каменную соль")
		elif col is StaticBody3D and col.has_meta("res_id"):
			var kind: String = col.get_meta("res_kind")
			_target = {"type": "res", "id": col.get_meta("res_id"), "kind": kind}
			match kind:
				"palm": _hint("ЛКМ — рубить пальму" if held.begins_with("axe") else "Нужен топор, чтобы рубить")
				"rock": _hint("ЛКМ — добыть камень" if held == "pickaxe" else "Нужна кирка, чтобы добыть камень")
				"ore": _hint("ЛКМ — добыть железную руду" if held == "pickaxe" else "Нужна кирка, чтобы добыть руду")
				"obsidian": _hint("ЛКМ — отколоть обсидиан" if held == "pickaxe" else "Нужна кирка, чтобы отколоть обсидиан")
				"mangrove": _hint("ЛКМ — рубить мангровое дерево" if held.begins_with("axe") else "Нужен топор, чтобы рубить")
				"wreck_crate": _hint("E — обыскать ящик с затонувшего корабля")
				"bush": _hint("E — сорвать листья и лианы")
				"sapling": _hint("E — наломать палок")
				"berry": _hint("E — собрать ягоды")
				"oyster": _hint("E — собрать устрицу")
				"seacuke": _hint("E — подобрать морского огурца")
				"clay": _hint("E — накопать глины")
				"cave_crate": _hint("E — открыть сундук в подводной пещере")
		else:
			var pk := _piece_from_hit(hit)
			if not pk.is_empty():
				var s: Structure = pk[0]; var k: String = pk[1]
				var pc: Dictionary = s.pieces.get(k, {})
				_target = {"type": "piece", "s": s, "key": k, "kind": pc.get("kind", "")}
				var nm: String = Items.PIECES.get(pc.get("kind", ""), {}).get("name", "")
				var hpmax: float = Items.PIECES.get(pc.get("kind", ""), {}).get("hp", 100)
				var dmg_txt := "" if pc.get("hp", hpmax) >= hpmax else "  (повреждено: E — починить, 1 доска)" if held == "hammer" else "  (повреждено)"
				match pc.get("kind", ""):
					"helm": _hint("E — встать за штурвал")
					"anchor": _hint("E — " + ("поднять якорь" if pc["data"].get("down", false) else "бросить якорь"))
					"chest": _hint("E — открыть сундук")
					"storage_shelf": _hint("E — открыть стеллаж-склад")   # --- M24 base comfort
					"wood_chair": _hint("E — присесть и отдохнуть (+бодрость)")
					"wall_lamp": _hint("E — " + ("выключить светильник" if bool(pc["data"].get("lit", true)) else "включить светильник"))
					"boat_dock": _hint("E — пришвартовать ближайший плот или каноэ")
					"canopy": _hint("Навес (защищает от дождя и холода)" + (" · ЛКМ — покрасить" if held == "paint_brush" else ""))
					"shark_net": _hint("Сетка от акул (защищает край плота)" + (" · ЛКМ — покрасить" if held == "paint_brush" else ""))
					"bed": _hint("E — лечь спать (пропустить ночь)" if world.is_night() else ("E — отдохнуть (вы устали)" if energy < M17_NAP_BELOW else "E — сделать точкой возрождения"))   # --- M17 status: daytime rest
					"campfire": _hint("E — открыть костёр (готовка и кипячение)")
					"research_table": _hint("E — открыть стол исследований")
					"motor": _hint("E — заправить мотор доской (топливо: %d с) · %s — окно" % [int(pc["data"].get("fuel", 0.0)), Game.key_name("station")])
					"smelter": _hint("E — открыть плавильню (слитки и гвозди)")
					"net":
						var n := 0
						for x in pc["data"].get("items", {}).values(): n += int(x)
						_hint("E — забрать улов из сети (%d)" % n if n > 0 else "Сеть пуста: она ловит проплывающий мусор")
					"desalinator":
						var t0: float = pc["data"].get("t0", -1.0)
						if t0 < 0.0: _hint("E — залить солёную воду (есть: %d) · %s — окно" % [count("cup_salt"), Game.key_name("station")])
						elif Game.now() - t0 >= 25.0: _hint("E — забрать пресную воду · %s — окно" % Game.key_name("station"))
						else: _hint("Опресняется… %d%% · %s — окно" % [int((Game.now() - t0) / 25.0 * 100), Game.key_name("station")])
					"clay_pot": _hint("E — открыть котелок (супы и отвары)")
					"spit_roast", "smoker", "fish_trap", "crab_trap": _hint(Structure.m17_hint(self, pc["kind"], pc["data"]) + " · %s — окно" % Game.key_name("station"))   # --- M17 cooking / M20 UI
					"drying_rack":
						var dk: String = pc["data"].get("item", "")
						if dk == "": _hint("E — повесить сырое мясо или рыбу · %s — окно" % Game.key_name("station"))
						elif Game.now() - float(pc["data"].get("t0", 0.0)) >= 90.0: _hint("E — снять вяленое · %s — окно" % Game.key_name("station"))
						else: _hint("Вялится… %d%% · %s — окно" % [int((Game.now() - float(pc["data"].get("t0", 0.0))) / 90.0 * 100), Game.key_name("station")])
					"door": _hint("E — " + ("закрыть дверь" if pc["data"].get("open", false) else "открыть дверь"))
					"trophy_mount": _hint(world.m17_trophy_hint(self, pc))   # --- M17 apex
					"canoe": _hint(_m18_canoe_hint(s))   # --- M18 boats
					"rain_catcher":
						var wl := int(float(pc["data"].get("water", 0.0)))
						_hint("E — набрать дождевой воды в кружку (порций: %d)" % wl if wl > 0 else "Дождесборник пуст: вода собирается во время дождя")
					"crop_plot":
						var d: Dictionary = pc["data"]
						if d.get("planted", -1.0) < 0.0: _hint("E — посадить семена (есть: %d)" % count("seeds"))
						elif Structure.crop_progress(d) >= 1.0: _hint("E — собрать урожай")
						else:
							var pct := int(Structure.crop_progress(d) * 100)
							if Structure.m22_crop_watered(d): _hint("Растёт (полито, ×2)… %d%% · %s — окно" % [pct, Game.key_name("station")])
							else: _hint("Растёт… %d%% · E — полить (пресная вода / кокос) · %s — окно" % [pct, Game.key_name("station")])
					_:
						if held == "paint_brush":
							var cur_p: int = int(pc["data"].get("paint", 0))
							_hint("ЛКМ — покрасить «%s» (цвет: %s)" % [nm, Structure.M24_PAINT_NAMES[cur_p % Structure.M24_PAINT_NAMES.size()]])
						else: _hint(nm + dmg_txt if held == "hammer" else "")
			else:
				_hint("")
	else:
		_hint("")
	if held == "cup" and _target.is_empty() and _water_in_reach():
		_hint("ЛКМ — зачерпнуть морскую воду")
	var it: Dictionary = Items.ITEMS.get(held, {})
	if _target.is_empty() and it.get("kind", "") in ["food", "drink", "heal"]:
		_hint("ЛКМ — " + ("выпить" if it["kind"] == "drink" else "использовать" if it["kind"] == "heal" else "съесть"))
	if _target.is_empty() and held == "coconut": _hint(Structure.m17_coconut_hint(self))   # --- M17 cooking
	_update_build()
	_m18_update_target()   # --- M18 boats: canoe ghost on the water, paddle hints, hold E on a canoe
	_m19_update_target()   # --- M19 hazards: urchins, clams, lionfish, jellyfish; the cures in hand

func _hint(t: String) -> void:
	if hud:
		hud.set_hint(t)
		if hud.has_method("m20_set_target"): hud.m20_set_target(_target, t)   # --- M20 UI: contextual crosshair & action icon

func _water_in_reach() -> bool:
	if swimming: return true
	var o := cam.global_position
	var d := -cam.global_transform.basis.z
	if d.y >= -0.05: return false
	var tt := (Waves.height(o.x, o.z, Game.now()) - o.y) / d.y
	return tt > 0 and tt < 4.5 and _ray(tt, 1 | 2).is_empty()

# ================================================================== interact
func wake_up() -> void:
	if asleep:
		asleep = false
		food = maxf(food - 10.0, 0.0); water = maxf(water - 15.0, 0.0)
		_m17_slept()   # --- M17 status: a night in bed restores energy
		if hud: hud.show_sleep(false)

func _interact() -> void:
	if asleep:
		asleep = false
		world.rq_sleep.rpc_id(1, false)
		if hud: hud.show_sleep(false)
		return
	if helm_sid != 0:
		_release_helm(); return
	if m18_seat_sid != 0:   # --- M18 boats: E stands up again
		m18_stand_up(); return
	match _target.get("type", ""):
		"creature":   # --- M22 fauna: feed / milk goat
			_m22_interact_creature(int(_target["id"]))
		"note":
			read_note(int(_target["id"]))
		"lighthouse":
			try_signal()
		"m19_clam":   # --- M19 hazards: reach into a giant clam
			world.m19_clam_use(self, int(_target["id"]))
		"m23_spring":   # --- M23 biomes: fill cup or drink directly from freshwater spring
			m23_use_spring(int(_target["id"]))
		"m23_kelp", "m23_cave_ore":   # --- M23 biomes: harvest kelp leaf or cave ore/salt
			_fp_action("pick", 0.5)
			world.rq_m23_harvest.rpc_id(1, str(_target["id"]))
		"debris":
			_fp_action("pick", 0.45)
			world.rq_pickup.rpc_id(1, _target["id"])
		"res":
			if _target["kind"] == "urchin":   # --- M19 hazards: knife / spear cut it, a bare hand gets the spines
				_m19_urchin_e()
			elif _target["kind"] in ["bush", "berry", "wreck_crate", "sapling", "oyster", "seacuke", "cave_crate", "clay"]:
				_fp_action("pick", 0.45)
				world.rq_harvest.rpc_id(1, _target["id"], "hand")
		"piece":
			var s: Structure = _target["s"]; var k: String = _target["key"]
			var pc: Dictionary = s.pieces.get(k, {})
			var kind: String = pc.get("kind", "")
			var hpmax: float = Items.PIECES.get(kind, {}).get("hp", 100)
			if held == "hammer" and pc.get("hp", hpmax) < hpmax:
				if count("wood") > 0:
					_fp_action("chop", 0.5)
					m18_repair_cost()   # --- M18 skills: was remove_item("wood", 1); a skilled builder sometimes needs no plank
					world.rq_repair.rpc_id(1, s.sid, k)
				elif hud: hud.notify("Нужна доска для ремонта")
				return
			match kind:
				"helm": world.rq_interact.rpc_id(1, s.sid, k, "helm_take", null)
				"anchor": world.rq_interact.rpc_id(1, s.sid, k, "anchor", null)
				"net": world.rq_interact.rpc_id(1, s.sid, k, "net_take", null)
				"research_table": if hud: hud.open_research()
				"motor":
					if float(pc["data"].get("fuel", 0.0)) > 860.0:
						if hud: hud.notify("Бак полон")
					elif count("wood") > 0:
						remove_item("wood", 1)
						world.rq_interact.rpc_id(1, s.sid, k, "fuel", null)
					elif hud: hud.notify("Нужна доска как топливо")
				"desalinator":
					var t0: float = pc["data"].get("t0", -1.0)
					if t0 < 0.0:
						if count("cup_salt") > 0:
							remove_item("cup_salt", 1)
							world.rq_interact.rpc_id(1, s.sid, k, "desal_put", null)
						elif hud: hud.notify("Нужна кружка солёной воды")
					elif Game.now() - t0 >= 25.0:
						world.rq_interact.rpc_id(1, s.sid, k, "desal_take", null)
				"chest", "storage_shelf": if hud: hud.open_chest(s.sid, k)   # --- M24: shelf acts as large storage
				"wood_chair":   # --- M24 base comfort: quick rest on chair restores energy
					if Game.now() < _m24_chair_cd:
						if hud: hud.notify("Вы недавно отдыхали")
					else:
						_m24_chair_cd = Game.now() + 30.0
						energy = minf(energy + 18.0, 100.0)
						warmth = minf(warmth + 10.0, 100.0)
						_fp_action("use", 0.6)
						if hud: hud.notify("Вы передохнули на стуле (+18 бодрости)")
				"wall_lamp": world.rq_interact.rpc_id(1, s.sid, k, "lamp", null)
				"boat_dock": world.rq_interact.rpc_id(1, s.sid, k, "dock_moor", null)
				"campfire", "smelter", "clay_pot": if hud and hud.has_method("m20_open_station"): hud.m20_open_station(s.sid, k)   # --- M20 UI: station window
				"door": world.rq_interact.rpc_id(1, s.sid, k, "door", null)
				"trophy_mount": world.m17_trophy_use(self, s, k, pc)   # --- M17 apex: hang / take down a trophy
				"canoe": _m18_canoe_e(s)   # --- M18 boats: tap E to sit down, hold E to take it out of the water
				"spit_roast", "smoker", "fish_trap", "crab_trap": Structure.m17_use(self, s, k)   # --- M17 cooking
				"drying_rack":
					var dk: String = pc["data"].get("item", "")
					if dk == "":
						var raw := ""
						if held in ["raw_meat", "raw_fish", "raw_shark"]: raw = held
						else:
							for r in ["raw_meat", "raw_fish", "raw_shark"]:
								if count(r) > 0: raw = r; break
						if raw == "":
							if hud: hud.notify("Нужно сырое мясо или рыба")
						else:
							remove_item(raw, 1)
							world.rq_interact.rpc_id(1, s.sid, k, "dry_put", raw)
					elif Game.now() - float(pc["data"].get("t0", 0.0)) >= 90.0:
						world.rq_interact.rpc_id(1, s.sid, k, "dry_take", null)
				"rain_catcher":
					if float(pc["data"].get("water", 0.0)) < 1.0:
						if hud: hud.notify("Воды пока нет")
					elif count("cup") > 0:
						remove_item("cup", 1)
						world.rq_interact.rpc_id(1, s.sid, k, "rain_take", null)
					elif hud: hud.notify("Нужна пустая кружка")
				"bed":
					bed = {"sid": s.sid, "key": k}
					if hud: hud.notify("Точка возрождения сохранена")
					if world.is_night():
						asleep = true
						world.rq_sleep.rpc_id(1, true)
						if hud: hud.show_sleep(true)
					elif energy < M17_NAP_BELOW:
						m17_nap()   # --- M17 status: a short daytime rest when tired
				"crop_plot":
					var d: Dictionary = pc["data"]
					if d.get("planted", -1.0) < 0.0:
						if count("seeds") > 0:
							remove_item("seeds", 1)
							world.rq_interact.rpc_id(1, s.sid, k, "plant", null)
						elif hud: hud.notify("Нет семян")
					elif Structure.crop_progress(d) >= 1.0:
						world.rq_interact.rpc_id(1, s.sid, k, "harvest", null)
					else:   # --- M22 farm: water growing crop with fresh water or open coconut
						m22_water_crop(s.sid, k)

func _m20_open_target_station() -> void:   # --- M20 UI: open a station's UI window with F
	if hud == null or _target.get("type", "") != "piece": return
	var s: Structure = _target["s"]; var k: String = _target["key"]
	var kind: String = str(s.pieces.get(k, {}).get("kind", ""))
	if kind == "chest":
		hud.open_chest(s.sid, k)
	elif kind == "research_table":
		hud.open_research()
	elif kind in ["campfire", "smelter", "clay_pot", "spit_roast", "smoker", "drying_rack", "desalinator", "rain_catcher", "crop_plot", "motor", "fish_trap", "crab_trap"]:
		if hud.has_method("m20_open_station"): hud.m20_open_station(s.sid, k)

func m20_use_inv_slot(i: int) -> bool:   # --- M20 UI: RMB in inventory uses/eats/drinks/heals
	if i < 0 or i >= inv.size() or inv[i] == null: return false
	var id: String = str(inv[i]["id"])
	var it: Dictionary = Items.ITEMS.get(id, {})
	var kind: String = str(it.get("kind", ""))
	if kind == "food" or kind == "drink":
		eat(id, i)
		return true
	if kind == "heal":
		return use_heal(id, i)
	if id == "map" and hud:
		hud.toggle_map()
		return true
	return false

func on_helm(sid: int, mine: bool) -> void:
	if mine:
		helm_sid = sid
		var s: Structure = world.structures.get(sid)
		_throttle = s.throttle if s else 0
		if hud: hud.notify("Вы у штурвала")
	elif helm_sid == sid:
		helm_sid = 0

func _release_helm() -> void:
	if helm_sid != 0:
		var s: Structure = world.structures.get(helm_sid)
		if s: world.rq_interact.rpc_id(1, helm_sid, _helm_key(s), "helm_release", null)
		helm_sid = 0

# ================================================================== tools
func _primary_press() -> void:
	if _cooldown > 0.0: return
	if m18_seat_sid != 0: return   # --- M18 boats: both hands are on the paddle
	var it: Dictionary = Items.ITEMS.get(held, {})
	match held:
		"hook":
			if hook_state == "idle": hook_state = "charging"; hook_charge = 0.0
			elif hook_state == "water": hook_state = "reeling"
		"rod":
			_fish_click()
		"hammer":
			_place()
		"axe", "spear", "axe_metal", "spear_metal", "pickaxe", "knife", "spear_obsidian", "axe_obsidian":
			_attack(it)
		"bow":
			if count("arrow") > 0:
				_bow_draw = 0.0; _drawing = true
				_bow_snd = Game.sfx("bow_draw", null, -2.0, 0.03)
			elif hud: hud.notify("Нет стрел")
		"cup":
			if _water_in_reach():
				_fp_action("pick", 0.45)
				Game.sfx("step_water", null, -12.0, 0.1)
				inv[sel] = {"id": "cup_salt", "n": 1}
				_on_inv_changed()
		"coconut": if Structure.m17_crack_coconut(self): _cooldown = 0.6   # --- M17 cooking: knife, axe or a stone
		"paddle": _m18_raft_stroke()   # --- M18 boats: a stroke at the raft edge
		"canoe": _m18_place_canoe()   # --- M18 boats: put the canoe in the water
		"paint_brush": m24_paint_target()   # --- M24 base comfort: cycle tropical paint color on aimed piece
		"":
			_swing_t = 0.3; _cooldown = 0.4
			_fp_action("punch", 0.4)
			if _target.get("type", "") == "creature":
				_m19_melee(int(_target["id"]))   # --- M19 hazards: a fist on a lionfish or a jellyfish
				world.rq_hit.rpc_id(1, _target["id"], 4.0)
		_:
			if it.get("kind", "") in ["food", "drink"]:
				eat(held); _cooldown = 0.5
			elif it.get("kind", "") == "heal":
				# --- M17 status: bandage heals and stops bleeding / venom, splint sets a broken leg
				if use_heal(held): _cooldown = 0.8

func _primary_release() -> void:
	if held == "bow" and _drawing:
		_drawing = false
		if _bow_snd != null and is_instance_valid(_bow_snd): _bow_snd.queue_free()
		_bow_snd = null
		if hud: hud.set_charge(0.0)
		shoot_arrow(_bow_draw)
		return
	if held == "hook":
		if hook_state == "charging":
			var d := -cam.global_transform.basis.z
			hook_pos = cam.global_position + d * 0.6 + Vector3(0, -0.2, 0)
			hook_vel = d * (6.0 + 16.0 * hook_charge) + Vector3(0, 2.5, 0)
			hook_state = "flying"
			_fp_action("cast", 0.4)
			Game.sfx("throw", null, -6.0)
			_show_hook(true)
		elif hook_state == "reeling":
			hook_state = "water"

func _secondary_press() -> void:
	if m18_seat_sid != 0: return   # --- M18 boats
	if _m19_secondary(): return   # --- M19 hazards: rinse a jellyfish burn, pull out urchin spines
	if held == "hook" and hook_state != "idle":
		_cancel_tools()
	elif held == "hammer":
		if _target.get("type", "") == "piece":
			world.rq_remove.rpc_id(1, _target["s"].sid, _target["key"])
	elif held == "rod" and fish_state != "idle":
		_cancel_tools()

var _bow_draw := 0.0
var _drawing := false
var _bow_snd: Node = null
var poison := 0.0
func shoot_arrow(draw: float) -> void:
	if count("arrow") <= 0: return
	remove_item("arrow", 1)
	_cooldown = 0.5
	_fp_action("shoot", 0.4)
	Game.sfx("bow_release", null, -6.0, 0.05)
	var dist := 15.0 + 45.0 * draw
	var hit := _ray(dist, 1 | 8, true)
	var from := cam.global_position + cam.global_transform.basis * Vector3(0.15, -0.1, -0.5)
	var to: Vector3 = hit["position"] if not hit.is_empty() else cam.global_position - cam.global_transform.basis.z * dist
	if not hit.is_empty():
		var col = hit["collider"]
		if col is Area3D and col.has_meta("creature_id"):
			m18_weapon_hit(int(col.get_meta("creature_id")), 12.0 + 40.0 * draw)   # --- M18 skills: was rq_hit; + hunting bonus and experience
	# visual arrow
	var a := MeshInstance3D.new()
	a.mesh = Game.model_mesh("arrow")
	world.add_child(a)
	a.global_position = from
	if from.distance_to(to) > 0.1: a.look_at(to)
	var tw := a.create_tween()
	tw.tween_property(a, "global_position", to, from.distance_to(to) / 55.0)
	if not hit.is_empty(): tw.tween_callback(Game.sfx.bind("arrow_hit", to, -3.0, 0.06, 60.0))
	tw.tween_interval(6.0)
	tw.tween_callback(a.queue_free)

# ------------------------------------------------------------------ story & quests
var notes_read := {}
var quests_done := {}
var _flags := {}
var _qt := 0.0

func read_note(i: int) -> void:
	var first := not notes_read.has(str(i))
	notes_read[str(i)] = true
	if hud: hud.show_note(i)
	if first:
		Game.sfx("pickup", null, -6.0)
		quest_tick()

func try_signal() -> void:
	if world.rescued: return
	if notes_read.size() < Story.NOTES_NEEDED:
		if hud: hud.notify("Сначала узнайте историю «Альбатроса»: прочитайте %d записок (сейчас %d)" % [Story.NOTES_NEEDED, notes_read.size()])
		return
	for k in Story.SIGNAL_COST:
		if count(k) < Story.SIGNAL_COST[k]:
			if hud: hud.notify("Для огня нужно: 20 досок, 6 ткани, 5 верёвок")
			return
	pay(Story.SIGNAL_COST)
	world.rq_signal.rpc_id(1)

func on_rescued() -> void:
	quest_tick()

func on_crafted(r: Dictionary) -> void:
	if r.get("station", "") == "campfire": _flags["cooked"] = true
	if r["out"] == "knife": _flags["knife"] = true
	if r.has("returns"): add_item(str(r["returns"]), 1)   # --- M22 farm: salt / stew return empty cup
	m18_on_crafted(r)   # --- M18 skills: crafting (or cooking) experience, a chance to get a material back
	quest_tick()

func _quest_done(id: String) -> bool:
	match id:
		"wood": return count("wood") >= 10 or _flags.get("wood", false)
		"raft9":
			for s in world.structures.values():
				if not s.is_land and s.foundation_count() >= 9: return true
			return false
		"land": return not swimming and world.terrain_height(global_position.x, global_position.z) > 0.3 and is_on_floor()
		"knife": return count("knife") > 0 or _flags.get("knife", false)
		"cook": return _flags.get("cooked", false)
		"note1": return notes_read.size() >= 1
		"metal": return world.is_unlocked("metallurgy")
		"wreck":
			for k in discovered:
				if str(k).begins_with("w") and not discovered.has("s" + str(k)): return true   # --- M19 review: reached, not only charted
			return false
		"cave":
			for c in world.caves:
				if c["node"].global_position.distance_to(global_position) < 14.0: return true
			return _flags.get("cave", false)
		"notes5": return notes_read.size() >= Story.NOTES_NEEDED
		"lighthouse": return world.lighthouse != null and world.lighthouse.global_position.distance_to(global_position) < 40.0
		"signal": return world.rescued
	return false

func quest_tick() -> void:
	if not is_local or dead: return
	for q in Story.QUESTS:
		if quests_done.has(q["id"]): continue
		if _quest_done(q["id"]):
			quests_done[q["id"]] = true
			if q["id"] == "cave": _flags["cave"] = true
			for k in q["reward"]: add_item(k, q["reward"][k])
			if hud: hud.notify("Задание выполнено: " + q["title"])
			Game.sfx("craft", null, -4.0)
		break   # quests unlock in order: only the first open one is checked

func current_quest() -> Dictionary:
	for q in Story.QUESTS:
		if not quests_done.has(q["id"]): return q
	return {}

func _attack(it: Dictionary) -> void:
	_swing_t = 0.35; _cooldown = 0.6
	if held.begins_with("spear"): _fp_action("thrust", 0.5)
	elif held == "knife": _fp_action("slash", 0.4)
	elif held == "pickaxe": _fp_action("mine", 0.58)   # --- M21 FP: dedicated mining strike for pickaxe
	else: _fp_action("chop", 0.55)
	Game.sfx("swing", null, -8.0)
	var reach: float = it.get("reach", 2.6)
	var hit := _ray(reach, 1 | 8, true)
	if hit.is_empty(): return
	var col = hit["collider"]
	if col is Area3D and col.has_meta("creature_id"):
		_m19_melee(int(col.get_meta("creature_id")))   # --- M19 hazards: a knife reaches into the spines / tentacles
		m18_weapon_hit(int(col.get_meta("creature_id")), float(it.get("dmg", 10)))   # --- M18 skills: was rq_hit; + hunting bonus and experience
	elif col is StaticBody3D and col.has_meta("res_id") and (held.begins_with("axe") or held == "pickaxe"):
		world.rq_harvest.rpc_id(1, col.get_meta("res_id"), held)
	elif col is StaticBody3D and col.has_meta("res_id") and str(col.get_meta("res_kind")) == "urchin" and (held == "knife" or held.begins_with("spear")):   # --- M19 hazards
		world.rq_harvest.rpc_id(1, col.get_meta("res_id"), held)

func _show_hook(v: bool) -> void:
	for n in hook_node.get_children(): n.queue_free()
	if v:
		var mi := MeshInstance3D.new()
		mi.mesh = Game.model_mesh("hook_head") if held == "hook" else _bobber_mesh()
		hook_node.add_child(mi)

func _bobber_mesh() -> Mesh:
	var s := SphereMesh.new(); s.radius = 0.06; s.height = 0.12
	var m := StandardMaterial3D.new(); m.albedo_color = Color(0.95, 0.2, 0.15)
	s.material = m
	return s

func _cancel_tools() -> void:
	hook_state = "idle"; fish_state = "idle"
	for id in hooked:
		if world.debris.has(id): world.debris[id]["hooked"] = false
	hooked.clear()
	if hook_node: _show_hook(false)
	_drawing = false
	if rope_mesh: (rope_mesh.mesh as ImmediateMesh).clear_surfaces()

func _tools(dt: float, t: float) -> void:
	_cooldown -= dt
	if _drawing:
		_bow_draw = minf(_bow_draw + dt * 0.9, 1.0)
		if hud: hud.set_charge(_bow_draw)
	_swing_t = maxf(_swing_t - dt, 0.0)
	var hand := cam.global_position + cam.global_transform.basis * Vector3(0.3, -0.25, -0.6)
	if held == "hook":
		match hook_state:
			"charging":
				hook_charge = minf(hook_charge + dt, 1.0)
				if hud: hud.set_charge(hook_charge)
			"flying":
				hook_vel.y -= 14.0 * dt
				hook_pos += hook_vel * dt
				var hs := Waves.height(hook_pos.x, hook_pos.z, t)
				if hook_pos.y <= hs:
					hook_state = "water"
					Game.sfx("splash", hook_pos, -8.0)
				elif world.terrain_height(hook_pos.x, hook_pos.z) > hook_pos.y or hook_pos.distance_to(hand) > 40.0:
					_cancel_tools()
			"water", "reeling":
				hook_pos.y = Waves.height(hook_pos.x, hook_pos.z, t)
				if hook_state == "reeling":
					var to := global_position - hook_pos; to.y = 0
					hook_pos += to.normalized() * 7.0 * dt
					if to.length() < 1.8:
						for id in hooked: world.rq_pickup.rpc_id(1, id)
						_cancel_tools()
				for id in world.debris:
					if id in hooked: continue
					var d: Dictionary = world.debris[id]
					if d["node"] and d["node"].global_position.distance_to(hook_pos) < 1.3:
						hooked.append(id); d["hooked"] = true
				var k := 0
				for id in hooked:
					if world.debris.has(id) and world.debris[id]["node"]:
						world.debris[id]["node"].global_position = hook_pos + Vector3(0.3 * k, 0, 0.2 * k)
					k += 1
		if hud and hook_state != "charging": hud.set_charge(-1)
	elif held == "rod":
		match fish_state:
			"flying":
				hook_vel.y -= 12.0 * dt
				hook_pos += hook_vel * dt
				if hook_pos.y <= Waves.height(hook_pos.x, hook_pos.z, t):
					fish_state = "water"; fish_t = randf_range(4.0, 12.0) * m18_bite_mul()   # --- M18 skills: fishing
					if world.terrain_height(hook_pos.x, hook_pos.z) > -1.0:
						if hud: hud.notify("Здесь слишком мелко для рыбы")
						_cancel_tools()
			"water":
				hook_pos.y = Waves.height(hook_pos.x, hook_pos.z, t)
				fish_t -= dt
				if fish_t <= 0.0:
					fish_state = "bite"; fish_t = 1.6
					Game.sfx("plop", hook_pos)
			"bite":
				hook_pos.y = Waves.height(hook_pos.x, hook_pos.z, t) - 0.15 + sin(t * 30.0) * 0.05
				fish_t -= dt
				_hint("Клюёт! ЛКМ — подсечь!")
				if fish_t <= 0.0:
					fish_state = "water"; fish_t = randf_range(5.0, 12.0) * m18_bite_mul()   # --- M18 skills: fishing
					if hud: hud.notify("Рыба сорвалась")
	hook_node.global_position = hook_pos
	var im := rope_mesh.mesh as ImmediateMesh
	im.clear_surfaces()
	if (held == "hook" and hook_state in ["flying", "water", "reeling"]) or (held == "rod" and fish_state != "idle"):
		var tip := hand
		if held == "rod": tip = cam.global_position + cam.global_transform.basis * Vector3(0.35, 0.6, -1.6)
		im.surface_begin(Mesh.PRIMITIVE_LINES)
		var n := 12
		for i in n:
			var a := tip.lerp(hook_pos, float(i) / n) + Vector3(0, -sin(PI * i / n) * 0.4, 0)
			var b := tip.lerp(hook_pos, float(i + 1) / n) + Vector3(0, -sin(PI * (i + 1) / n) * 0.4, 0)
			im.surface_add_vertex(a); im.surface_add_vertex(b)
		im.surface_end()

func _fish_click() -> void:
	match fish_state:
		"idle":
			var d := -cam.global_transform.basis.z
			hook_pos = cam.global_position + d * 1.0
			hook_vel = d * 11.0 + Vector3(0, 3.0, 0)
			fish_state = "flying"
			_fp_action("cast", 0.4)
			_show_hook(true)
		"bite":
			_fp_action("yank", 0.45)
			Game.sfx("splash", hook_pos, -6.0)
			var n18 := m18_rod_catch()   # --- M18 skills: fishing experience, a chance of a double catch
			var left := add_item("raw_fish", n18)
			if hud: hud.notify(("+%d Сырая рыба" % (n18 - left)) if left < n18 else "Инвентарь полон!")
			_cancel_tools()
		"water":
			_fp_action("yank", 0.35)
			_cancel_tools()

func on_debris_collected(id: int) -> void:
	hooked.erase(id)

# ================================================================== building
func _update_build() -> void:
	if held != "hammer" or helm_sid != 0:
		ghost.visible = false; _build = {}; return
	_build = _compute_build()
	if _build.is_empty():
		ghost.visible = false; return
	ghost.visible = true
	ghost.mesh = Game.model_mesh(build_kind)
	ghost.global_transform = _build["xf"]
	var ok: bool = _build["valid"] and has_cost(Items.PIECES[build_kind]["cost"])
	ghost.material_override = _ghost_mat_ok if ok else _ghost_mat_bad
	if hud: hud.set_build_info(build_kind, ok, _build["valid"])

func _compute_build() -> Dictionary:
	var def: Dictionary = Items.PIECES[build_kind]
	var slot: String = def["slot"]
	if def.get("free", false):   # --- M17 cooking: stations / traps straight onto the ground or sea floor, fish traps on raft edges
		var m17b: Dictionary = Structure.m17_build(self, build_kind)
		if not m17b.is_empty(): return m17b
	var o := cam.global_position
	var d := -cam.global_transform.basis.z
	var hit := _ray(9.0, 1 | 2)
	var s: Structure = null
	if not hit.is_empty() and hit["collider"] is Structure:
		s = hit["collider"]
	elif on_sid != 0:
		s = world.structures.get(on_sid)
	if s == null:
		var best := 10.0
		var aim: Vector3 = hit["position"] if not hit.is_empty() else o + d * 5.0
		for st in world.structures.values():
			for k in st.pieces:
				var dd: float = st.nearest_cell_world(k).distance_to(aim)
				if dd < best:
					best = dd; s = st
	if s != null:
		var lo := s.to_local(o)
		var ld := s.global_transform.basis.inverse() * d
		var feet_l := s.to_local(global_position).y
		var lp := clampi(roundi(feet_l / Game.LEVEL_H), 0, 6)
		var lvl := lp
		if Items.is_hull(build_kind): lvl = 0
		elif build_kind in ["floor", "roof"]:
			lvl = lp + 1
			if s.is_land and lp == 0 and ld.y < 0: lvl = 0
		var plane_y := lvl * Game.LEVEL_H
		if build_kind in ["floor", "roof"] and lvl > lp: plane_y = lvl * Game.LEVEL_H
		var pt: Vector3
		if absf(ld.y) > 0.02:
			var tt := (plane_y - lo.y) / ld.y
			if tt < 0.0 or tt > 9.0:
				if hit.is_empty(): return {}
				pt = s.to_local(hit["position"])
			else:
				pt = lo + ld * tt
		elif not hit.is_empty():
			pt = s.to_local(hit["position"])
		else:
			return {}
		var hx: int; var hz: int
		if slot == "w":
			var cx := roundi(pt.x / 2.0) * 2; var cz := roundi(pt.z / 2.0) * 2
			var off := Vector2(pt.x - cx, pt.z - cz)
			if absf(off.x) > absf(off.y): hx = cx + (1 if off.x > 0 else -1); hz = cz
			else: hx = cx; hz = cz + (1 if off.y > 0 else -1)
		else:
			hx = roundi(pt.x / 2.0) * 2; hz = roundi(pt.z / 2.0) * 2
		var rel := rotation.y - s.global_rotation.y
		var rot := posmod(roundi(rel / (PI / 2)) + build_rot, 4)
		var k := Structure.key_of(hx, lvl, hz, slot)
		var xf := s.global_transform * s.piece_transform(k, rot)
		return {"sid": s.sid, "key": k, "rot": rot, "valid": s.can_place(k, build_kind), "xf": xf, "new": {}}
	# nothing nearby: start a new raft on water or a base on land
	if not Items.is_hull(build_kind): return {}
	var pos: Vector3
	var land := false
	if not hit.is_empty():
		pos = hit["position"]; land = true
	else:
		if d.y > -0.05: return {}
		var tt := (0.0 - o.y) / d.y
		if tt > 9.0: return {}
		pos = o + d * tt
	var valid := true
	if land:
		valid = pos.y > -0.5 and hit["collider"].has_meta("terrain")
		pos.y += 0.3
	else:
		valid = world.terrain_height(pos.x, pos.z) < -1.5
		pos.y = 0.28
	var yw := rotation.y
	var xf := Transform3D(Basis(Vector3.UP, yw), pos)
	return {"sid": 0, "key": Structure.key_of(0, 0, 0, "f"), "rot": 0, "valid": valid, "xf": xf,
		"new": {"land": land, "p": Vector2(pos.x, pos.z), "y": pos.y, "yaw": yw}}

func _place() -> void:
	if _build.is_empty() or not _build["valid"]: return
	var rs: String = Items.PIECES[build_kind].get("research", "")
	if not world.is_unlocked(rs):
		if hud: hud.notify("Сначала изучите: %s" % Items.research_name(rs))
		return
	var cost: Dictionary = Items.PIECES[build_kind]["cost"]
	if not pay(cost):
		if hud: hud.notify("Не хватает: " + Items.cost_text(cost))
		return
	_cooldown = 0.25
	_swing_t = 0.25
	_fp_action("place", 0.3)
	world.rq_place.rpc_id(1, _build["sid"], _build["key"], build_kind, _build["rot"], _build["new"])

# ================================================================== animation & net
func _animate(dt: float) -> void:
	# step phase: one step lands each time sin(_bob_t) crosses zero (lowest point of the camera bob)
	var bob0 := _bob_t
	_bob_t += dt * _anim_speed * 1.6
	_limbs(_anim_speed, swimming, dt)
	_step_sfx(bob0)

func _limbs(spd: float, swim: bool, dt: float) -> void:
	if parts.is_empty() or parts["leg_l"] == null: return
	var w := sin(_bob_t) * clampf(spd / 4.0, 0, 1) * 0.7
	if swim:
		var t := Game.now() * 4.0
		parts["arm_l"].rotation.x = sin(t) * 1.2 - 1.4
		parts["arm_r"].rotation.x = -sin(t) * 1.2 - 1.4
		parts["leg_l"].rotation.x = sin(t * 1.5) * 0.4
		parts["leg_r"].rotation.x = -sin(t * 1.5) * 0.4
		model.rotation.x = lerpf(model.rotation.x, -1.1, dt * 4.0)
	else:
		model.rotation.x = lerpf(model.rotation.x, 0.0, dt * 6.0)
		parts["leg_l"].rotation.x = w
		parts["leg_r"].rotation.x = -w
		parts["arm_l"].rotation.x = -w * 0.8
		var swing := sin((0.35 - _swing_t) / 0.35 * PI) if _swing_t > 0 else 0.0
		parts["arm_r"].rotation.x = w * 0.8 - swing * 1.6 - (0.5 if held != "" else 0.0)
	if parts["head"]: parts["head"].rotation.x = clampf(pitch, -0.8, 0.8)

func _send_state(reliable: bool) -> void:
	if Game.mode == "single": return
	var s: Structure = world.structures.get(on_sid)
	var lp := s.to_local(global_position) if s else global_position
	var ly := rotation.y - (s.global_rotation.y if s else 0.0)
	var flags := (1 if swimming else 0) | (2 if dead else 0) | (4 if _swing_t > 0 else 0)
	flags |= _m18_flags()   # --- M18 boats: seated (8) / paddling (16)
	flags |= m19s_flags()   # --- M19 spyglass: looking through the spyglass (32)
	flags |= m21_action_flags()   # --- M21 anim: eat (64), use (128), climb (256), aim (512)
	var hh: String = "paddle" if m18_seat_sid != 0 else held   # --- M18 boats: a seated player holds the paddle
	var t := Game.now()   # --- M17 net: timestamped, remote copies interpolate
	if reliable:
		net_state_r.rpc(on_sid if s else 0, lp, ly, pitch, flags, hh, t)
	else:
		Game.net_note("player_state", [on_sid if s else 0, lp, ly, pitch, flags, hh, t])
		net_state.rpc(on_sid if s else 0, lp, ly, pitch, flags, hh, t)

@rpc("authority", "unreliable_ordered")
func net_state(sid: int, lp: Vector3, ly: float, p: float, flags: int, h: String, t: float = -1.0) -> void:
	_net = {"sid": sid, "p": lp, "y": ly, "pitch": p}
	if t >= 0.0: _net_push(t, sid, lp, ly, p)   # --- M17 net
	var was_swim := swimming
	swimming = flags & 1 != 0
	if swimming and not was_swim and not is_local: Game.sfx("splash", global_position, -6.0, 0.1, 40.0)
	dead = flags & 2 != 0
	if flags & 4 and _swing_t <= 0.0: _swing_t = 0.35
	_remote_flags = flags   # --- M18 boats: seated / paddling (read by _m18_puppet_pose)
	if h != held:
		held = h
		_make_held_models()

@rpc("authority", "reliable")
func net_state_r(sid: int, lp: Vector3, ly: float, p: float, flags: int, h: String, t: float = -1.0) -> void:
	net_state(sid, lp, ly, p, flags, h, t)

# --- M17 net: remote players are shown through a small interpolation buffer: samples stamped with the owner's
# clock, played back NET_DELAY s late by a per-player playout clock (sends come at ~15 Hz). Each sample is in the
# frame of the structure the player stood on; both ends are taken to world space with the structures' current
# transforms before blending, so stepping on or off a moving raft blends cleanly too.
const NetInterp := preload("res://scripts/net_interp.gd")
const NET_DELAY := 0.1
var _nclock = null            # NetInterp playout clock (remote copies only)
var _nbuf: Array = []         # [t, sid, local pos, local yaw, pitch], oldest first
var gift_ack := 0             # highest numbered item gift from the server applied here (uploaded with the character)

func _net_push(t: float, sid: int, lp: Vector3, ly: float, p: float) -> void:
	if is_local: return
	if _nclock == null: _nclock = NetInterp.new(NET_DELAY)
	if not _nbuf.is_empty() and t <= float(_nbuf[-1][0]): return   # older than what we have (reliable copy)
	_nclock.sample(t)
	_nbuf.append([t, sid, lp, ly, p])
	if _nbuf.size() > 16: _nbuf.pop_front()

func _net_world(e: Array) -> Array:
	var s: Structure = world.structures.get(int(e[1]))
	if s: return [s.to_global(e[2]), float(e[3]) + s.global_rotation.y, s]
	return [e[2], float(e[3]), null]

## [world pos, yaw, pitch, structure, interpolating] at playout time rt (the newest state without samples).
func net_sample(rt: float) -> Array:
	if _nbuf.is_empty():
		var w0 := _net_world([0.0, _net["sid"], _net["p"], _net["y"]])
		return [w0[0], w0[1], float(_net["pitch"]), w0[2], false]
	var i := NetInterp.trim(_nbuf, rt)
	var a: Array = _nbuf[0]
	var wa := _net_world(a)
	if i < 0 or _nbuf.size() < 2: return [wa[0], wa[1], float(a[4]), wa[2], false]
	var b: Array = _nbuf[1]
	var wb := _net_world(b)
	var f := NetInterp.blend(float(a[0]), float(b[0]), rt)
	return [(wa[0] as Vector3).lerp(wb[0], f), lerp_angle(float(wa[1]), float(wb[1]), f), lerpf(float(a[4]), float(b[4]), minf(f, 1.0)),
		wb[2] if f >= 0.5 else wa[2], f <= 1.0]
# --- end M17 net

var _upload_acc := 0.0

func _process(dt: float) -> void:
	if is_local and Game.mode == "client":
		_upload_acc += dt
		if _upload_acc > 20.0:
			_upload_acc = 0.0
			upload_character()
	if is_local:
		_fp_update(dt)
		_m18_fp_paddle(dt)   # --- M18 boats: both hands on the paddle (seated, or holding it)
		_m17_view(dt)   # --- M17 status: shivering hands, sway, limp, fatigue blinks (after the base view pose)
		_m19s_tick(dt)   # --- M19 spyglass: raise to the eye, zoom, sway, discovery (after the other view layers)
		_swim_sfx(dt)
	if is_local or _net.is_empty(): return
	# --- M17 net: the interpolated pose at this player's playout time (was: chase the newest state)
	var ns := net_sample(_nclock.render_time() if _nclock else 0.0)
	var s: Structure = ns[3]
	var target: Vector3 = ns[0]
	var tyaw: float = ns[1]
	var prev := global_position
	if global_position.distance_to(target) > 8.0: global_position = target
	else: global_position = global_position.lerp(target, 1.0 - exp(-dt * 30.0))
	rotation.y = lerp_angle(rotation.y, tyaw, 1.0 - exp(-dt * 30.0))
	pitch = ns[2]
	var mv := global_position - prev
	if s: mv -= (s.vel.length() * dt) * Vector3.ZERO
	_anim_speed = lerpf(_anim_speed, Vector2(mv.x, mv.z).length() / maxf(dt, 0.001), 0.2)
	var bob0 := _bob_t
	_bob_t += dt * _anim_speed * 1.6
	_swing_t = maxf(_swing_t - dt, 0.0)
	_limbs(_anim_speed, swimming, dt)
	_m18_puppet_pose(dt)   # --- M18 boats: sitting in a canoe and paddling
	_m19p_puppet_pose(dt)   # --- M19 poses: bending elbows, swimming, the spyglass at the eye, breathing
	_remote_sfx(bob0, s, mv.y / maxf(dt, 0.001), dt)
	visible = true
	model.rotation.z = PI / 2 if dead else 0.0

# ================================================================== first-person view (local cosmetics)
## Hand and camera feel for the local player only. Purely visual: everything is derived from state
## the game already has (velocity, floor contact, swimming, held item, tool states) plus _fp_action()
## calls where an action happens. Gameplay timings (_cooldown, when hits register, _swing_t that the
## network flag uses) are untouched. Nothing here runs on remote puppets or the dedicated server.
const FP_CAM_Y := 1.62
const FP_SCALE := 0.8
const FP_ROLL_MAX := 1.5   # camera roll limit, degrees
const FP_GRIP := Vector3(0, 1, 0)             # fp_arm model: handle axis through the fist
const FP_FORE := Vector3(0.254, -0.516, 0.819) # fp_arm model: wrist -> elbow
## Key poses are given as the direction of the tool (grip axis) and of the forearm (wrist -> elbow) in
## camera space, so the forearm always trails back toward the elbow and never swings into the lens.
## One-shot actions: [progress 0..1, hand offset from FP_POS, tool dir, forearm dir, ease into this key]
## (tool dir ZERO = the base pose; ease: 0 smooth, 1 accelerate (strikes), 2 decelerate (wind-ups, stops)).
const FP_KEYS := {
	# axe / pickaxe / hammer repair: wind-up over the shoulder, diagonal chop, short impact stop
	"chop": [[0.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0],
		[0.24, Vector3(0.08, 0.05, 0.02), Vector3(0.5, 0.86, 0.0), Vector3(0.35, -0.8, 0.5), 2],
		[0.4, Vector3(-0.11, -0.09, -0.1), Vector3(-0.6, -0.3, -0.74), Vector3(0.45, -0.35, 0.82), 1],
		[0.46, Vector3(-0.1, -0.08, -0.095), Vector3(-0.58, -0.25, -0.77), Vector3(0.45, -0.35, 0.82), 2],
		[0.56, Vector3(-0.1, -0.08, -0.095), Vector3(-0.58, -0.25, -0.77), Vector3(0.45, -0.35, 0.82), 0],
		[1.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0]],
	# spear: level the point, thrust forward, recover
	"thrust": [[0.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0],
		[0.24, Vector3(-0.02, 0.05, 0.07), Vector3(-0.1, 0.12, -0.99), Vector3(0.45, -0.72, 0.52), 2],
		[0.4, Vector3(-0.06, 0.07, -0.24), Vector3(-0.1, 0.12, -0.99), Vector3(0.45, -0.72, 0.52), 1],
		[0.52, Vector3(-0.06, 0.07, -0.22), Vector3(-0.1, 0.12, -0.99), Vector3(0.45, -0.72, 0.52), 2],
		[1.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0]],
	# knife: cock to the right, quick slash across to the left
	"slash": [[0.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0],
		[0.2, Vector3(0.05, 0.05, 0.02), Vector3(0.55, 0.75, 0.3), Vector3(0.3, -0.65, 0.7), 2],
		[0.4, Vector3(-0.17, -0.03, -0.1), Vector3(-0.85, 0.05, -0.52), Vector3(0.5, -0.35, 0.8), 1],
		[0.5, Vector3(-0.18, -0.035, -0.1), Vector3(-0.86, 0.0, -0.5), Vector3(0.5, -0.35, 0.8), 2],
		[1.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0]],
	# empty hand: short pull back and a jab toward the centre
	"punch": [[0.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0],
		[0.18, Vector3(0.02, -0.02, 0.05), Vector3(0.05, 0.95, -0.3), Vector3(0.4, -0.3, 0.86), 2],
		[0.4, Vector3(-0.12, 0.06, -0.2), Vector3(-0.1, 0.8, -0.6), Vector3(0.25, -0.4, 0.88), 1],
		[0.5, Vector3(-0.115, 0.055, -0.19), Vector3(-0.1, 0.8, -0.6), Vector3(0.25, -0.4, 0.88), 2],
		[1.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0]],
	# pick up / harvest / scoop water: quick reach down and forward, close the hand, come back
	"pick": [[0.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0],
		[0.38, Vector3(-0.07, -0.1, -0.2), Vector3(-0.1, 0.55, -0.83), Vector3(0.35, -0.35, 0.87), 2],
		[0.52, Vector3(-0.07, -0.11, -0.19), Vector3(-0.1, 0.5, -0.86), Vector3(0.35, -0.35, 0.87), 0],
		[1.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0]],
	# hammer: short push toward the piece with a little tap
	"place": [[0.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0],
		[0.3, Vector3(-0.03, 0.02, -0.1), Vector3(0.0, 0.8, -0.6), Vector3(0.4, -0.25, 0.88), 2],
		[0.45, Vector3(-0.03, 0.0, -0.11), Vector3(0.0, 0.6, -0.8), Vector3(0.4, -0.25, 0.88), 1],
		[1.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0]],
	# food: bring the hand up to the mouth (bottom centre of the view), chew, lower it again
	"eat": [[0.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0],
		[0.36, Vector3(-0.2, 0.08, 0.15), Vector3(-0.15, 0.95, 0.1), Vector3(0.3, -0.85, 0.4), 0],
		[0.64, Vector3(-0.2, 0.08, 0.15), Vector3(-0.15, 0.95, 0.1), Vector3(0.3, -0.85, 0.4), 0],
		[1.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0]],
	# drink: the same, with the cup tipped toward the face
	"drink": [[0.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0],
		[0.36, Vector3(-0.2, 0.1, 0.14), Vector3(-0.1, 0.65, 0.75), Vector3(0.3, -0.9, -0.1), 0],
		[0.64, Vector3(-0.2, 0.1, 0.14), Vector3(-0.1, 0.5, 0.86), Vector3(0.3, -0.9, -0.1), 0],
		[1.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0]],
	# bandage: hand to the middle, a couple of wrapping turns
	"use": [[0.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0],
		[0.3, Vector3(-0.12, -0.03, 0.04), Vector3(-0.6, 0.7, -0.3), Vector3(0.4, -0.6, 0.7), 0],
		[0.5, Vector3(-0.11, -0.04, 0.04), Vector3(-0.9, 0.3, -0.3), Vector3(0.4, -0.6, 0.7), 0],
		[0.7, Vector3(-0.12, -0.03, 0.04), Vector3(-0.6, 0.7, -0.3), Vector3(0.4, -0.6, 0.7), 0],
		[1.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0]],
	# hook / rod: flick forward out of the wind-up
	"cast": [[0.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0],
		[0.22, Vector3(-0.03, 0.03, -0.14), Vector3(0.0, 0.45, -0.9), Vector3(0.4, -0.5, 0.77), 1],
		[0.4, Vector3(-0.03, 0.02, -0.12), Vector3(0.0, 0.5, -0.87), Vector3(0.4, -0.5, 0.77), 2],
		[1.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0]],
	# rod: strike when a fish bites / pull the line in
	"yank": [[0.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0],
		[0.22, Vector3(0.02, 0.07, 0.07), Vector3(0.05, 0.98, 0.2), Vector3(0.4, -0.5, 0.75), 2],
		[1.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0]],
	# bow: release kick out of the drawn pose
	"shoot": [[0.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0],
		[0.12, Vector3(0.0, 0.02, -0.05), Vector3(0.0, 0.92, -0.4), Vector3(0.4, -0.2, 0.9), 2],
		[1.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0]],
	# --- M21 FP: pickaxe overhead mining strike
	"mine": [[0.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0],
		[0.32, Vector3(0.06, 0.14, 0.08), Vector3(0.15, 0.96, 0.22), Vector3(0.4, -0.2, 0.88), 0],
		[0.52, Vector3(-0.08, -0.14, -0.18), Vector3(-0.2, 0.42, -0.88), Vector3(0.35, -0.45, 0.82), 2],
		[0.64, Vector3(-0.08, -0.15, -0.16), Vector3(-0.2, 0.38, -0.90), Vector3(0.35, -0.45, 0.82), 0],
		[1.0, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, 0]],
}
# --- M21 FP: tailored resting hand pose [pos_offset, rot_deg] per tool / item so every item feels distinct in hand
const M21_FP_POSE := {
	"knife": [Vector3(-0.02, -0.02, -0.03), Vector3(12.0, -18.0, 8.0)],
	"axe": [Vector3(0.02, 0.01, -0.02), Vector3(-6.0, 6.0, -4.0)],
	"axe_obsidian": [Vector3(0.02, 0.01, -0.02), Vector3(-6.0, 6.0, -4.0)],
	"axe_metal": [Vector3(0.02, 0.01, -0.02), Vector3(-6.0, 6.0, -4.0)],
	"pickaxe": [Vector3(0.03, 0.02, -0.02), Vector3(-8.0, 10.0, -6.0)],
	"spear": [Vector3(0.04, -0.03, -0.06), Vector3(-24.0, 12.0, -8.0)],
	"spear_obsidian": [Vector3(0.04, -0.03, -0.06), Vector3(-24.0, 12.0, -8.0)],
	"spear_metal": [Vector3(0.04, -0.03, -0.06), Vector3(-24.0, 12.0, -8.0)],
	"hammer": [Vector3(-0.01, 0.01, -0.03), Vector3(6.0, -12.0, 4.0)],
	"hook": [Vector3(0.02, -0.02, -0.02), Vector3(-12.0, 8.0, -5.0)],
	"rod": [Vector3(0.01, 0.03, -0.04), Vector3(-18.0, 4.0, 0.0)],
	"bow": [Vector3(-0.06, 0.02, -0.05), Vector3(4.0, 16.0, 6.0)],
	"dive_lamp": [Vector3(-0.03, -0.01, -0.07), Vector3(22.0, -10.0, 4.0)],
	"spyglass": [Vector3(-0.02, -0.04, -0.02), Vector3(10.0, -8.0, 6.0)],
	"paddle": [Vector3(0.03, -0.02, -0.04), Vector3(-14.0, 10.0, -8.0)],
	"bandage": [Vector3(-0.03, 0.02, 0.02), Vector3(8.0, -14.0, 12.0)],
	"splint": [Vector3(-0.03, 0.02, 0.02), Vector3(8.0, -14.0, 12.0)],
	"cup": [Vector3(-0.02, 0.02, 0.02), Vector3(14.0, -8.0, 6.0)],
	"cup_salt": [Vector3(-0.02, 0.02, 0.02), Vector3(14.0, -8.0, 6.0)],
	"cup_fresh": [Vector3(-0.02, 0.02, 0.02), Vector3(14.0, -8.0, 6.0)],
	"herbal_tea": [Vector3(-0.02, 0.02, 0.02), Vector3(14.0, -8.0, 6.0)],
	"milk": [Vector3(-0.02, 0.02, 0.02), Vector3(14.0, -8.0, 6.0)],          # --- M22
	"coco_milk": [Vector3(-0.02, 0.02, 0.02), Vector3(12.0, -6.0, 5.0)],
	"tropical_stew": [Vector3(-0.02, 0.02, 0.02), Vector3(10.0, -6.0, 4.0)],
	"salt": [Vector3(-0.02, 0.01, 0.02), Vector3(8.0, -10.0, 6.0)],
	"kelp_leaf": [Vector3(-0.02, 0.01, 0.02), Vector3(8.0, -8.0, 6.0)],      # --- M23
	"kelp_salad": [Vector3(-0.02, 0.02, 0.02), Vector3(10.0, -6.0, 4.0)],
	"paint_brush": [Vector3(-0.02, 0.01, -0.03), Vector3(14.0, -14.0, 8.0)], # --- M24
}
var _m21_equip_t := 0.0
var _m21_pose_off := Vector3.ZERO
var _m21_pose_rot := Vector3.ZERO
## Breaststroke, right arm (the left one is its mirror), looping: same layout, absolute hand position.
const FP_STROKE := [[0.0, Vector3(0.09, -0.22, -0.33), Vector3(-0.7, 0.5, -0.5), Vector3(0.45, -0.65, 0.6), 0],
	[0.32, Vector3(0.07, -0.13, -0.55), Vector3(-0.95, 0.0, -0.3), Vector3(0.3, -0.45, 0.84), 0],
	[0.45, Vector3(0.08, -0.13, -0.56), Vector3(-0.95, 0.0, -0.3), Vector3(0.3, -0.45, 0.84), 0],
	[0.72, Vector3(0.33, -0.17, -0.45), Vector3(-0.4, -0.8, -0.45), Vector3(0.1, -0.25, 0.96), 0],
	[0.88, Vector3(0.24, -0.28, -0.33), Vector3(-0.6, -0.3, -0.75), Vector3(0.4, -0.5, 0.75), 0],
	[1.0, Vector3(0.09, -0.22, -0.33), Vector3(-0.7, 0.5, -0.5), Vector3(0.45, -0.65, 0.6), 0]]

var _fp_act := ""            # current one-shot action (a key of FP_KEYS)
var _fp_act_t := 0.0         # time left in it
var _fp_act_len := 1.0
var _fp_old_item: Node3D     # eaten item kept in the hand until it reaches the mouth
var _fp_rest_q := Quaternion.IDENTITY
var _fp_kp := Vector3.ZERO   # pose sampling result: hand position
var _fp_kq := Quaternion.IDENTITY  # pose sampling result: hand rotation
var _fp_t := 0.0
var _fp_prev_yaw := 0.0
var _fp_prev_pitch := 0.0
var _fp_look := Vector2.ZERO # smoothed look angular velocity (yaw, pitch), rad/s
var _fp_strafe := 0.0
var _fp_move := 0.0          # ground movement amount (0 in the air / water)
var _fp_sprint := 0.0
var _fp_swim := 0.0
var _fp_both := 0.0          # both arms stroking (swimming empty-handed)
var _fp_swim_mv := 0.0
var _fp_stroke := 0.0        # breaststroke phase 0..1
var _fp_air := false
var _fp_fall_v := 0.0
var _fp_vy := 0.0
var _fp_land := 0.0          # landing dip spring (m) and its velocity
var _fp_land_v := 0.0
var _fp_bow := 0.0
var _fp_hook := 0.0
var _fp_dead := 0.0
var _fp_lh: Node3D           # left hand (mirrored copy of fp_arm), only shown while swimming empty-handed

func _fp_setup() -> void:
	_fp_rest_q = Quaternion.from_euler(FP_ROT * (PI / 180.0))
	_fp_lh = Node3D.new()
	_fp_lh.visible = false
	cam.add_child(_fp_lh)
	var arm_name := "fp_arm_female" if str(char_look.get("body", "m")) == "f" else "fp_arm"   # --- M21 char
	var arm := Game.model_instance(arm_name)
	_fp_mirror_x(arm)
	_m21_tint_node(arm, char_look)
	_fp_lh.add_child(arm)
	_fp_prev_yaw = rotation.y
	_fp_prev_pitch = pitch

## Turn a model instance into its mirror image across local X (real geometry, so lighting stays right).
func _fp_mirror_x(root: Node3D) -> void:
	var fx := Transform3D(Basis.FLIP_X, Vector3.ZERO)
	for n in Game._all_children(root):
		if n is Node3D: n.transform = fx * n.transform * fx
		if n is MeshInstance3D and n.mesh:
			n.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			var src: Mesh = n.mesh
			var am := ArrayMesh.new()
			for si in src.get_surface_count():
				var arr := src.surface_get_arrays(si)
				var vs: PackedVector3Array = arr[Mesh.ARRAY_VERTEX]
				for i in vs.size(): vs[i] = Vector3(-vs[i].x, vs[i].y, vs[i].z)
				arr[Mesh.ARRAY_VERTEX] = vs
				if arr[Mesh.ARRAY_NORMAL] != null:
					var ns: PackedVector3Array = arr[Mesh.ARRAY_NORMAL]
					for i in ns.size(): ns[i] = Vector3(-ns[i].x, ns[i].y, ns[i].z)
					arr[Mesh.ARRAY_NORMAL] = ns
				if arr[Mesh.ARRAY_TANGENT] != null:
					var ts: PackedFloat32Array = arr[Mesh.ARRAY_TANGENT]
					for i in range(0, ts.size(), 4):
						ts[i] = -ts[i]; ts[i + 3] = -ts[i + 3]
					arr[Mesh.ARRAY_TANGENT] = ts
				if arr[Mesh.ARRAY_INDEX] != null:
					var ix: PackedInt32Array = arr[Mesh.ARRAY_INDEX]
					for i in range(0, ix.size() - 2, 3):
						var tmp := ix[i + 1]; ix[i + 1] = ix[i + 2]; ix[i + 2] = tmp
					arr[Mesh.ARRAY_INDEX] = ix
				am.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
				am.surface_set_material(si, src.surface_get_material(si))
			n.mesh = am

## Start a one-shot hand animation (cosmetic locally, flagged in net state for remote puppets).
func _fp_action(kind: String, length: float) -> void:
	_fp_act = kind
	_fp_act_len = length
	_fp_act_t = length
	if is_local and Game.mode != "single" and kind in ["eat", "drink", "use", "chop", "slash", "thrust", "mine", "place", "shoot"]:
		_send_state(false)   # --- M21 anim: push action bit right away to peers

func _fp_eating() -> bool:
	return (_fp_act == "eat" or _fp_act == "drink" or _fp_act == "use") and _fp_act_t > _fp_act_len * 0.5

## Called when the held models are rebuilt: an item being eaten stays visible until it reaches the mouth.
func _fp_keep_eaten_item() -> Node3D:
	if view_holder == null: return null
	if not _fp_eating():
		_fp_old_item = null   # freed with the other held models
		return null
	if _fp_old_item == null and view_item != null and is_instance_valid(view_item) and not view_item.is_queued_for_deletion():
		_fp_old_item = view_item
	return _fp_old_item

func _fp_update(dt: float) -> void:
	if view_holder == null or dt <= 0.0: return
	dt = minf(dt, 0.1)
	_fp_t += dt
	var fl := is_on_floor()
	var on_ground := fl and not swimming
	var lv := global_transform.basis.inverse() * velocity
	var hspd := Vector2(velocity.x, velocity.z).length()
	var k6 := 1.0 - exp(-dt * 6.0)
	var k10 := 1.0 - exp(-dt * 10.0)
	var acting := _fp_act_t > 0.0 or _drawing or hook_state == "charging"
	_fp_move = lerpf(_fp_move, clampf(hspd / WALK, 0.0, 1.6) if on_ground else 0.0, k10)
	_fp_sprint = lerpf(_fp_sprint, 1.0 if on_ground and hspd > WALK + 0.8 and not acting else 0.0, k6)
	_fp_strafe = lerpf(_fp_strafe, clampf(lv.x / WALK, -1.0, 1.0) * (0.4 if swimming else 1.0), k6)
	_fp_swim = lerpf(_fp_swim, 1.0 if swimming else 0.0, 1.0 - exp(-dt * 4.0))
	_fp_both = lerpf(_fp_both, 1.0 if swimming and held == "" and not dead and _fp_act_t <= 0.0 else 0.0, 1.0 - exp(-dt * 5.0))
	_fp_swim_mv = lerpf(_fp_swim_mv, clampf(velocity.length() / SWIM, 0.0, 1.0) if swimming else 0.0, 1.0 - exp(-dt * 2.5))
	_fp_vy = lerpf(_fp_vy, 0.0 if fl or swimming else clampf(velocity.y, -8.0, 6.0), k6)
	_fp_bow = lerpf(_fp_bow, _bow_draw if _drawing else 0.0, 1.0 - exp(-dt * (7.0 if _drawing else 14.0)))
	_fp_hook = lerpf(_fp_hook, hook_charge if hook_state == "charging" else 0.0, 1.0 - exp(-dt * (12.0 if hook_state == "charging" else 9.0)))
	_fp_dead = lerpf(_fp_dead, 1.0 if dead else 0.0, k6)
	# look lag: the hands trail the camera's angular velocity
	var w := Vector2(wrapf(rotation.y - _fp_prev_yaw, -PI, PI), pitch - _fp_prev_pitch) / dt
	_fp_prev_yaw = rotation.y
	_fp_prev_pitch = pitch
	_fp_look = _fp_look.lerp(w.clamp(Vector2(-6, -6), Vector2(6, 6)), 1.0 - exp(-dt * 9.0))
	# landing: a damped spring kicked by the fall speed
	if fl and _fp_air and not swimming and _fp_fall_v < -2.5:
		_fp_land_v -= clampf((-_fp_fall_v - 2.5) * 0.28, 0.0, 2.2)
	_fp_air = not fl
	_fp_fall_v = 0.0 if fl else velocity.y
	var sdt := minf(dt, 0.033)
	_fp_land_v += (-150.0 * _fp_land - 17.0 * _fp_land_v) * sdt
	_fp_land = clampf(_fp_land + _fp_land_v * sdt, -0.09, 0.03)
	_fp_camera()
	_fp_hands(dt)

## Camera: bob only while walking on the ground, a slow float sway in the water, strafe roll.
## The bob is lowest when sin(_bob_t) crosses zero - that is where a footstep lands.
func _fp_camera() -> void:
	var m := _fp_move
	var sw := _fp_swim * (0.5 if under else 1.0)
	var bob := -cos(2.0 * _bob_t) * 0.016 * m
	var float_y := sin(_fp_t * 0.85) * 0.012 * sw
	cam.position.y = FP_CAM_Y + bob + float_y + _fp_land
	var roll := -_fp_strafe * 1.1 + sin(_bob_t) * 0.25 * m + sin(_fp_t * 0.6 + 1.0) * 0.6 * sw
	cam.rotation.z = deg_to_rad(clampf(roll, -FP_ROLL_MAX, FP_ROLL_MAX))

func _fp_hands(dt: float) -> void:
	# base pose: rest, or breaststrokes while swimming empty-handed (treading water when still)
	var pos := FP_POS
	var q := _fp_rest_q
	if _fp_both > 0.001:
		var rate := lerpf(0.3, 0.4 if under else 0.5, _fp_swim_mv)
		_fp_stroke = fposmod(_fp_stroke + dt * rate, 1.0)
		_fp_swim_pose(_fp_stroke)
		pos = pos.lerp(_fp_kp, _fp_both)
		q = q.slerp(_fp_kq, _fp_both)
	# one-shot action, blended out of and back into the base pose
	if _fp_act_t > 0.0:
		_fp_act_t = maxf(_fp_act_t - dt, 0.0)
		if FP_KEYS.has(_fp_act):
			var pr := 1.0 - _fp_act_t / maxf(_fp_act_len, 0.01)
			_fp_sample(FP_KEYS[_fp_act], pr, pos, q, FP_POS)
			pos = _fp_kp
			q = _fp_kq
			if (_fp_act == "eat" or _fp_act == "drink") and pr > 0.36 and pr < 0.64:
				pos.y += sin((pr - 0.36) / 0.28 * TAU * 2.0) * 0.006
	# additive layers: position offset (m) and rotation about the camera axes (deg)
	var off := Vector3.ZERO
	var rot := Vector3.ZERO
	var m := _fp_move
	var calm := 1.0 - _fp_both
	var br := sin(_fp_t * 1.35)   # breathing
	off.y += br * 0.0035 * calm
	rot.x += br * 0.5 * calm
	# walking: the hands swing gently with the steps
	off += Vector3(sin(_bob_t) * 0.011, cos(2.0 * _bob_t) * 0.006 - 0.004, 0.0) * m
	rot += Vector3(sin(2.0 * _bob_t) * 1.2, 0.0, sin(_bob_t) * 1.8) * m
	# sprinting: lower the held item and tilt it across the body
	off += Vector3(0.02, -0.05 if held == "" else -0.07, 0.03) * _fp_sprint
	rot += Vector3(8.0, 10.0, 22.0) * _fp_sprint
	# look lag and strafe tilt
	off += Vector3(_fp_look.x * 0.006 - _fp_strafe * 0.012, -_fp_look.y * 0.006, 0.0)
	rot += Vector3(-_fp_look.y * 1.6, -_fp_look.x * 1.6, _fp_look.x * 1.2 - _fp_strafe * 4.0)
	# in the air the hands float up while falling; landing dips them a little more than the camera
	off.y += -_fp_vy * 0.004 + _fp_land * 0.6
	rot.x += -_fp_vy * 0.6 + _fp_land * 60.0
	# water: a gentle float sway (calmer under water)
	if _fp_swim > 0.001:
		var s := _fp_swim * (0.6 if under else 1.0)
		off += Vector3(sin(_fp_t * 0.8) * 0.008, sin(_fp_t * 1.1) * 0.01 - 0.02 * calm, 0.02 * calm) * s
		rot += Vector3(sin(_fp_t * 1.1) * 1.5 + 3.0 * calm, 0.0, sin(_fp_t * 0.8) * 2.0) * s
	# tools with a held state
	off += Vector3(0.015, 0.03, 0.05) * _fp_hook
	rot.x += 18.0 * _fp_hook
	if held == "hook" and hook_state == "reeling":
		off += Vector3(sin(_fp_t * 11.0), cos(_fp_t * 11.0), 0.0) * 0.007
	elif held == "rod" and fish_state == "bite":
		rot.x += sin(_fp_t * 37.0) * 2.0
	if _fp_bow > 0.001:
		var b := _fp_bow
		var shake := b * b * b * b * 0.0025
		off += Vector3(-0.12, 0.1, 0.05) * b + Vector3(sin(_fp_t * 21.0), cos(_fp_t * 17.0), 0.0) * shake
		rot += Vector3(4.0, 8.0, 18.0) * b
	# --- M21 FP: per-tool tailored resting grip pose + smooth equip bob
	var want_off := Vector3.ZERO
	var want_rot := Vector3.ZERO
	if M21_FP_POSE.has(held) and _fp_both < 0.2:
		var pr21: Array = M21_FP_POSE[held]
		want_off = pr21[0] as Vector3
		want_rot = pr21[1] as Vector3
	var k12 := 1.0 - exp(-dt * 12.0)
	_m21_pose_off = _m21_pose_off.lerp(want_off, k12)
	_m21_pose_rot = _m21_pose_rot.lerp(want_rot, k12)
	var pose_w := 1.0 - _fp_both
	off += _m21_pose_off * pose_w
	rot += _m21_pose_rot * pose_w
	if _m21_equip_t > 0.0:
		_m21_equip_t = maxf(_m21_equip_t - dt, 0.0)
		var eq := _m21_equip_t / 0.20
		off.y -= eq * eq * 0.14
		rot.x -= eq * eq * 18.0
	off.y -= _fp_dead * 0.5
	if _fp_old_item != null and not _fp_eating():
		if is_instance_valid(_fp_old_item): _fp_old_item.queue_free()
		_fp_old_item = null
		if view_item != null and is_instance_valid(view_item): view_item.visible = true
	var bas := Basis.from_euler(rot * (PI / 180.0)) * Basis(q)
	view_holder.transform = Transform3D(bas * Basis.from_scale(Vector3.ONE * FP_SCALE), pos + off)
	_fp_mirror_left()

## Left arm = mirror image of the right one, slid in from below while it fades in.
func _fp_mirror_left() -> void:
	var on := _fp_both > 0.02
	_fp_lh.visible = on
	if on:
		var fx := Transform3D(Basis.FLIP_X, Vector3.ZERO)
		_fp_lh.transform = fx * view_holder.transform * fx
		_fp_lh.position.y -= (1.0 - _fp_both) * 0.45

func _fp_swim_pose(ph: float) -> void:
	_fp_sample(FP_STROKE, ph, FP_POS, _fp_rest_q, Vector3.ZERO)
	var sp := _fp_kp
	var sq := _fp_kq
	# treading water: small slow sculling circles
	var a := ph * TAU
	var tp := Vector3(0.19 + sin(a) * 0.035, -0.22 + cos(a) * 0.012, -0.4 + cos(a) * 0.02)
	var tq := _fp_quat(Vector3(-0.9, -0.1 + sin(a) * 0.3, -0.4), Vector3(0.4, -0.5, 0.75))
	_fp_kp = tp.lerp(sp, _fp_swim_mv)
	_fp_kq = tq.slerp(sq, _fp_swim_mv)

## Rotation that points the fist's grip axis along `tool` with the forearm as close to `fore` as it goes.
static func _fp_quat(tool: Vector3, fore: Vector3) -> Quaternion:
	var a := tool.normalized()
	var b := (fore - a * fore.dot(a)).normalized()
	var lb := (FP_FORE - FP_GRIP * FP_FORE.dot(FP_GRIP)).normalized()
	var dst := Basis(a, b, a.cross(b))
	var src := Basis(FP_GRIP, lb, FP_GRIP.cross(lb))
	return Quaternion((dst * src.transposed()).orthonormalized())

## Sample a key pose track at progress p into _fp_kp / _fp_kq. Keys with a ZERO tool dir use the base pose.
func _fp_sample(keys: Array, p: float, base_p: Vector3, base_q: Quaternion, origin: Vector3) -> void:
	var n := keys.size()
	for i in range(1, n):
		var k1: Array = keys[i]
		var b: float = k1[0]
		if p <= b or i == n - 1:
			var k0: Array = keys[i - 1]
			var a: float = k0[0]
			var x := clampf((p - a) / maxf(b - a, 0.0001), 0.0, 1.0)
			match int(k1[4]):
				1: x = x * x * x
				2: x = 1.0 - (1.0 - x) * (1.0 - x) * (1.0 - x)
				_: x = x * x * (3.0 - 2.0 * x)
			var t0: Vector3 = k0[2]
			var t1: Vector3 = k1[2]
			var p0: Vector3 = base_p if t0 == Vector3.ZERO else origin + (k0[1] as Vector3)
			var p1: Vector3 = base_p if t1 == Vector3.ZERO else origin + (k1[1] as Vector3)
			var q0: Quaternion = base_q if t0 == Vector3.ZERO else _fp_quat(t0, k0[3])
			var q1: Quaternion = base_q if t1 == Vector3.ZERO else _fp_quat(t1, k1[3])
			_fp_kp = p0.lerp(p1, x)
			_fp_kq = q0.slerp(q1, x)
			return

# ================================================================== sounds (local cosmetics)
## Footsteps, swim strokes and breathing. Purely cosmetic and derived from state every peer already
## has (no RPCs): the local player hears its own steps in 2D, remote players are heard as quiet 3D
## sounds within REMOTE_SFX_DIST. Nothing here runs on the dedicated server (Game.sfx returns at once).
const STEP_DB := {"sand": -12.0, "grass": -10.0, "rock": -12.0, "wood": -13.0, "water": -11.0}
const REMOTE_SFX_DIST := 25.0
var _was_floor := true
var _fall_v := 0.0          # fastest fall speed while in the air (for the landing thump)
var _under_t := 0.0         # seconds the head has been under water
var _stroke_prev := 0.0
var _stroke_own := 0.0
var _r_lpos := Vector3.ZERO # remote: last position in the frame of the structure it stands on
var _r_spd := 0.0           # remote: walking speed relative to that structure
var _r_stroke := 0.0

## Local footsteps: one each time sin(_bob_t) crosses zero (the low point of the camera bob), plus a
## heavier one when landing from a real fall.
func _step_sfx(bob0: float) -> void:
	if Game.dedicated: return
	var fl := is_on_floor()
	if fl:
		if not _was_floor and _fall_v < -4.5 and not swimming and not dead: _footstep(3.0)
		_fall_v = 0.0
	else:
		_fall_v = minf(_fall_v, velocity.y)
	_was_floor = fl
	if not fl or swimming or dead or helm_sid != 0 or _anim_speed < 1.0: return
	if floori(_bob_t / PI) == floori(bob0 / PI): return
	_footstep(2.0 if _anim_speed > WALK + 0.8 else 0.0)

func _footstep(extra_db: float) -> void:
	var surf := _step_surface(0)
	var vdb: float = STEP_DB.get(surf, -12.0)
	Game.sfx("step_" + surf, null, vdb + extra_db, 0.09)

## What the feet are on: structures, wrecks and crates are wood, resource rocks are rock, shallow
## water splashes; otherwise the island terrain decides (the same weights Island.build paints with).
func _step_surface(remote_sid: int) -> String:
	if is_local:
		if on_sid != 0: return "wood"
		for i in get_slide_collision_count():
			var c := get_slide_collision(i)
			if c.get_normal().y < 0.5: continue
			var col := c.get_collider()
			if col is Structure: return "wood"
			if col is Node:
				var nd := col as Node
				if nd.has_meta("res_kind"):
					var rk: String = nd.get_meta("res_kind")
					if rk in ["rock", "ore", "obsidian", "oyster", "seacuke"]: return "rock"
					if rk in ["bush", "berry", "sapling"]: return "grass"
					if rk == "clay": return "sand"
					return "wood"   # palm and mangrove roots, crates
				if not nd.has_meta("terrain"): return "wood"   # wreck hull, lighthouse, camp
			break
	elif remote_sid != 0:
		return "wood"
	var p := global_position
	if p.y < Waves.height(p.x, p.z, Game.now()) - 0.12: return "water"
	var isl: Island = null
	var top := -1e9
	for il in world.islands:   # the island whose terrain is under the feet (extents can overlap)
		var dx: float = p.x - il.position.x
		var dz: float = p.z - il.position.z
		var e: float = il.extent()
		if dx * dx + dz * dz > e * e: continue
		var hh: float = il.height_local(dx, dz)
		if hh > top: top = hh; isl = il
	if isl == null: return "wood"   # nothing natural out at sea: a wreck deck
	return _terrain_surface(isl, p)

static func _terrain_surface(isl: Island, p: Vector3) -> String:
	var lx := p.x - isl.position.x
	var lz := p.z - isl.position.z
	var h := isl.height_local(lx, lz)
	if h < -0.2: return "sand"   # wet sand the waves just left
	var e := Island.STEP
	var slope := Vector2(isl.height_local(lx + e, lz) - isl.height_local(lx - e, lz),
		isl.height_local(lx, lz + e) - isl.height_local(lx, lz - e)).length() / (2.0 * e)
	var wrock := 0.0
	if slope > 0.75 and h > 0.5: wrock = clampf((slope - 0.75) * 3.0, 0.0, 1.0)
	if isl.biome == "volcanic" and h > isl.peak * 0.35: wrock = maxf(wrock, clampf((h - isl.peak * 0.35) / (isl.peak * 0.2), 0.0, 1.0))
	if isl.biome == "rocky" and h > 2.0: wrock = maxf(wrock, clampf(isl.noise.get_noise_2d(lx * 1.5, lz * 1.5) * 1.5 + 0.2, 0.0, 0.8))
	if wrock > 0.45: return "rock"
	if isl.biome == "mangrove" and h > -0.6 and h < 1.8 and absf(h - 0.4) < 0.5: return "water"   # wet mud
	var wgrass := clampf((h - 1.4) / 0.8, 0.0, 1.0) if isl.biome != "sandbar" else 0.0
	return "grass" if wgrass > 0.5 else "sand"

## Swim strokes: on the pull of the breaststroke the empty hands show, otherwise every ~2 s while moving.
func _swim_sfx(dt: float) -> void:
	if not swimming or dead or Game.dedicated: return
	var moving := velocity.length() > 0.9
	var fire := false
	if _fp_both > 0.5:
		var ph := _fp_stroke
		fire = (_stroke_prev < 0.45 and ph >= 0.45) or (ph < _stroke_prev and (_stroke_prev < 0.45 or ph >= 0.45))
		_stroke_prev = ph
	else:
		_stroke_own += dt * 0.45
		if _stroke_own >= 1.0:
			_stroke_own -= 1.0
			fire = true
	if fire and moving: Game.sfx("swim_stroke", null, -10.0 if under else -8.0, 0.08)

## A gasp for air when the head comes up after a dive of more than 5 s.
func _breath_sfx(dt: float) -> void:
	if under:
		_under_t += dt
		return
	if _under_t > 5.0 and not dead: Game.sfx("surface_gasp", null, -5.0, 0.03)
	_under_t = 0.0

## Remote players: quiet 3D footsteps (timed like their leg swing) and swim strokes, only close by.
func _remote_sfx(bob0: float, s: Structure, vy: float, dt: float) -> void:
	if Game.dedicated or dead: return
	var lpos := s.to_local(global_position) if s else global_position
	var lv := (lpos - _r_lpos) / maxf(dt, 0.001)
	_r_lpos = lpos
	_r_spd = lerpf(_r_spd, minf(Vector2(lv.x, lv.z).length(), 12.0), 0.2)
	var cam := get_viewport().get_camera_3d()
	if cam == null or cam.global_position.distance_squared_to(global_position) > REMOTE_SFX_DIST * REMOTE_SFX_DIST: return
	if swimming:
		var ph := Game.now() * 4.0 / TAU   # the arm cycle of _limbs
		if floori(ph) != floori(_r_stroke) and _r_spd > 0.8:
			Game.sfx("swim_stroke", global_position + Vector3(0, 1.2, 0), -12.0, 0.08, 20.0)
		_r_stroke = ph
		return
	if _r_spd < 1.0 or absf(vy) > 2.5: return
	if floori(_bob_t / PI) == floori(bob0 / PI): return
	var surf := _step_surface(s.sid if s else 0)
	var vdb: float = STEP_DB.get(surf, -12.0)
	Game.sfx("step_" + surf, global_position, vdb - 2.0, 0.09, REMOTE_SFX_DIST)

# ================================================================== M17 status effects (local player)
## Survival status effects. Every one of them is local to the player that has it (nothing replicates):
## bleeding from big bites and hard falls (bandage), food poisoning from raw food (herbal tea), a broken
## leg from a long fall (splint), exposure when wet at night with no fire or roof close by, and fatigue
## (a night in a bed, or a short rest in it by day). Snake venom (`poison`) predates these and keeps its
## own rules; it is shown and saved together with them. Saved with the character ("fx" in char_dict),
## so it also lives in the dedicated server's character storage (world.chars).
const M17_BLEED_SRC := ["Акула", "Молот-акула", "Кабан", "Крокодил", "Барракуда", "Мурена"]
const M17_SELF_SRC := ["Голод", "Жажда", "Утонул", "Отравление", "Яд змеи", "Падение", "Кровопотеря", "Пищевое отравление", "Переохлаждение"]
## chance that eating the raw item gives food poisoning (an item can set its own with "poison_chance")
const M17_FOOD_POISON := {"raw_meat": 0.35, "raw_shark": 0.3, "raw_fish": 0.25, "crab_meat": 0.1, "sea_cucumber": 0.1}
const M17_BLEED_TIME := 120.0     # s: a wound clots on its own after this (a bandage stops it at once)
const M17_BLEED_DPS := 0.25
const M17_POISON_TIME := 180.0
const M17_POISON_DPS := 0.12
const M17_FRACTURE_TIME := 720.0  # s: a broken leg knits on its own after 12 min (a splint sets it at once)
const M17_FALL_SAFE := 4.5        # m: a fall below this does no harm
const M17_FALL_BLEED := 6.0       # m: may open a wound
const M17_FALL_BREAK := 9.0       # m: breaks a leg
const M17_HEAT := ["campfire", "torch", "smelter", "spit_roast", "smoker"]   # --- M17 review: + the lit cooking fires
const M17_HEAT_RANGE := 6.0
const M17_COLD_ON := 35.0         # warmth below this: cold (until it is back above M17_COLD_OFF)
const M17_COLD_OFF := 45.0
const M17_TIRED_ON := 25.0        # energy below this: tired (until it is back above M17_TIRED_OFF)
const M17_TIRED_OFF := 30.0
const M17_NAP_BELOW := 70.0       # below this energy a bed offers a short rest by day
const M17_NAP_TIME := 6.0
const M17_MSG := {
	"bleed": ["Кровотечение! Перевяжите рану бинтом", "Кровотечение остановилось"],
	"food_poison": ["Пищевое отравление! Выпейте травяной отвар (глиняный котелок)", "Отравление прошло"],
	"fracture": ["Перелом ноги! Наложите шину: 2 палки и ткань (Tab — крафт)", "Перелом вылечен"],
	"cold": ["Вы замёрзли! Согрейтесь у костра или факела, укройтесь под крышей", "Вы согрелись"],
	"tired": ["Вы очень устали: отдохните в кровати", "Усталость прошла"],
}
var fx_bleed := 0.0          # seconds of bleeding left (0 = none)
var fx_food_poison := 0.0    # seconds of food poisoning left
var fx_fracture := 0.0       # seconds until a broken leg knits on its own (0 = none)
var energy := 100.0          # fatigue: 100 rested .. 0 exhausted
var warmth := 100.0          # exposure: 100 warm .. 0 freezing
var wetness := 0.0           # 0 dry .. 100 soaked
var m17_test_roll := -1.0    # tests: a fixed random roll (0..1) instead of randf(); -1 = random
var m17_blink := 0.0         # cosmetic, read by the HUD: eyelids closing (fatigue)
var m17_blur := 0.0          # cosmetic, read by the HUD: blur around a blink
var _m17_cold := false
var _m17_tired := false
var _m17_heat := false       # a fire within M17_HEAT_RANGE (refreshed twice a second)
var _m17_roof := false       # something overhead (refreshed twice a second)
var _m17_env_t := 0.0
var _m17_fall_vy := 0.0      # fastest fall speed of the current flight
var _m17_shown := {}         # effect -> announced as active (start / end notifications)
var _m17_blink_cd := 20.0
var _m17_blink_t := -1.0
var _m17_nap_t := 0.0
var _m17_sway := 0.0

func _m17_roll() -> float:
	return m17_test_roll if m17_test_roll >= 0.0 else randf()

## One survival step: called from _survival every physics frame (tests call it with a big dt).
func m17_status(dt: float) -> void:
	_m17_falls()
	if fx_bleed > 0.0:
		fx_bleed = maxf(fx_bleed - dt, 0.0)
		hurt(dt * M17_BLEED_DPS, "Кровопотеря")
	if fx_food_poison > 0.0:
		fx_food_poison = maxf(fx_food_poison - dt, 0.0)
		food = maxf(food - dt * 100.0 / 1500.0 * 1.5, 0.0)   # 2.5x the normal hunger
		water = maxf(water - dt * 100.0 / 900.0, 0.0)        # 2x the normal thirst
		hurt(dt * M17_POISON_DPS, "Пищевое отравление")
	if fx_fracture > 0.0:
		fx_fracture = maxf(fx_fracture - dt, 0.0)
	if dead: return
	_m17_exposure(dt)
	_m17_fatigue(dt)
	_m17_notify_changes()

func m17_start(kind: String) -> void:
	match kind:
		"bleed": fx_bleed = maxf(fx_bleed, M17_BLEED_TIME)
		"food_poison": fx_food_poison = maxf(fx_food_poison, M17_POISON_TIME)
		"fracture": fx_fracture = maxf(fx_fracture, M17_FRACTURE_TIME)
	_m17_notify_changes()

## Active effects in display order (ids used by the HUD and the notifications).
func m17_effects() -> Array:
	var out := []
	if fx_bleed > 0.0: out.append("bleed")
	if fx_food_poison > 0.0: out.append("food_poison")
	if poison > 0.0: out.append("venom")
	if fx_fracture > 0.0: out.append("fracture")
	if _m17_cold: out.append("cold")
	elif m17_exposed(): out.append("wet")   # a warning: wet in the night air, getting cold
	if _m17_tired: out.append("tired")
	_m19_effects(out)   # --- M19 hazards: jellyfish burn, urchin spines, lionfish venom
	return out

func m17_is_cold() -> bool:
	return _m17_cold

func m17_is_tired() -> bool:
	return _m17_tired

func _m17_notify_changes() -> void:
	if dead: return
	var cur := m17_effects()
	for id in M17_MSG:
		var on: bool = id in cur
		if on != bool(_m17_shown.get(id, false)):
			_m17_shown[id] = on
			if hud: hud.notify(M17_MSG[id][0 if on else 1])

# ------------------------------------------------------------------ movement limits
func m17_ground_speed(sprint: bool) -> float:
	if fx_fracture > 0.0: return WALK * 0.55   # limping: no sprint
	if not sprint: return WALK
	if _m17_tired: return lerpf(WALK, RUN, 0.25 + 0.4 * clampf(energy / M17_TIRED_ON, 0.0, 1.0))
	return RUN

func m17_can_jump() -> bool:
	return fx_fracture <= 0.0

func m17_swim_mul() -> float:
	return (0.7 if fx_fracture > 0.0 else 1.0) * m19_slow()   # --- M19 hazards: urchin spines slow the swimmer too

func m17_blocks_regen() -> bool:
	return fx_bleed > 0.0 or fx_food_poison > 0.0 or _m17_cold or m19_blocks_regen()   # --- M19 hazards: + burn, venom

# ------------------------------------------------------------------ causes
## Bites and other big hits may open a wound (chance grows with the damage).
func _m17_on_hurt(dmg: float, src: String) -> void:
	if src in M17_SELF_SRC or dmg < 8.0: return
	if src in M17_BLEED_SRC or dmg >= 20.0:
		if _m17_roll() < clampf(dmg * 0.022 + 0.05, 0.0, 0.7): m17_start("bleed")

func _m17_on_eat(id: String, it: Dictionary) -> void:
	if it.get("cure", false) and fx_food_poison > 0.0:
		fx_food_poison = 0.0
	var ch: float = float(it.get("poison_chance", M17_FOOD_POISON.get(id, 0.0)))
	ch *= Skills.poison_mul(skill_level("cooking"))   # --- M18 skills: a practised cook gets sick less often
	if ch > 0.0 and _m17_roll() < ch: m17_start("food_poison")
	_m17_notify_changes()

## Hard landings: the fall height comes from the impact speed (teleports do not count).
func _m17_falls() -> void:
	if swimming or dead:
		_m17_fall_vy = 0.0
		return
	if is_on_floor():
		var v := _m17_fall_vy
		_m17_fall_vy = 0.0
		if v < -8.0:
			var p := global_position
			if p.y > Waves.height(p.x, p.z, Game.now()) - 0.3:   # water deeper than that breaks the fall
				_m17_land(v * v / (2.0 * GRAV))
	else:
		_m17_fall_vy = minf(_m17_fall_vy, velocity.y)

func _m17_land(h: float) -> void:
	if h < M17_FALL_SAFE: return
	hurt((h - M17_FALL_SAFE) * 5.0, "Падение")
	if dead: return
	if h >= M17_FALL_BREAK:
		m17_start("fracture")
		if _m17_roll() < 0.6: m17_start("bleed")
	elif h >= M17_FALL_BLEED and _m17_roll() < 0.5:
		m17_start("bleed")

# ------------------------------------------------------------------ cures
## Use a healing item (bandage, splint, ...). Returns false, and uses nothing up, when it would do nothing.
func use_heal(id: String, slot_idx := -1) -> bool:
	var it: Dictionary = Items.ITEMS.get(id, {})
	if it.get("treats", "") == "fracture":
		if fx_fracture <= 0.0:
			if hud: hud.notify("Шина не нужна: переломов нет")
			return false
		fx_fracture = 0.0
	else:
		if health >= 99.5 and fx_bleed <= 0.0 and poison <= 0.0 and fx_lion <= 0.0:   # --- M19 hazards: + lionfish venom
			if hud: hud.notify("Лечение сейчас не нужно")
			return false
		health = minf(health + float(it.get("hp", 0)), 100.0)
		poison = 0.0
		fx_bleed = 0.0
		_m19_bandaged()   # --- M19 hazards: a bandage stops lionfish venom too
	_fp_action("use", 0.8)
	var idx: int = sel if slot_idx < 0 else slot_idx
	var s = inv[idx]
	if s != null and s["id"] == id:
		s["n"] -= 1
		if s["n"] <= 0: inv[idx] = null
		_on_inv_changed()
	else:
		remove_item(id, 1)
	_m17_notify_changes()
	return true

# ------------------------------------------------------------------ exposure
func _m17_exposure(dt: float) -> void:
	_m17_env_t -= dt
	if _m17_env_t <= 0.0:
		_m17_env_t = 0.5
		_m17_heat = m17_heat_near()
		_m17_roof = m17_sheltered()
	var night: bool = world.is_night()
	var rain: float = world.storm if world.storm > 0.2 else 0.0
	if swimming or under:
		wetness = 100.0
	elif rain > 0.0 and not _m17_roof and not _m17_heat:
		wetness = minf(wetness + dt * (3.0 + 8.0 * rain), 100.0)
	else:
		wetness = maxf(wetness - dt * (6.0 if _m17_heat else (0.6 if night else 1.5)), 0.0)
	# soaked in the night air: ~5 min from warm to cold; a short night swim alone is not enough
	if m17_exposed():
		warmth = maxf(warmth - dt * (0.08 + 0.22 * wetness / 100.0), 0.0)
	else:
		warmth = minf(warmth + dt * (4.0 if _m17_heat else (0.5 if night else 1.0)), 100.0)
	_m17_cold = warmth < (M17_COLD_OFF if _m17_cold else M17_COLD_ON)
	if _m17_cold:
		hurt(dt * 0.12 * (1.0 + (M17_COLD_ON - minf(warmth, M17_COLD_ON)) / M17_COLD_ON), "Переохлаждение")

## Wet in the night air with no fire close by and nothing overhead: the body cools down.
func m17_exposed() -> bool:
	return wetness > 20.0 and not _m17_heat and not _m17_roof and world.is_night()

func m17_heat_near() -> bool:
	var me := global_position
	for s in world.structures.values():
		if s.global_position.distance_to(me) > 150.0: continue
		for k in s.pieces:
			var pc: Dictionary = s.pieces[k]
			if not pc.get("kind", "") in M17_HEAT: continue
			var pd: Dictionary = pc.get("data", {})
			if not pd.get("lit", true): continue
			if Structure.M17_COOKERS.has(pc["kind"]) and not Structure.m17_lit(pd, Game.now()): continue   # --- M17 review
			if s.nearest_cell_world(k).distance_to(me) < M17_HEAT_RANGE: return true
	return false

## A roof, a floor above, a rock overhang or a wreck deck over the head.
func m17_sheltered() -> bool:
	if not is_inside_tree(): return false
	var from := global_position + Vector3(0, 1.7, 0)
	var q := PhysicsRayQueryParameters3D.create(from, from + Vector3(0, 12.0, 0), 1 | 2, [get_rid()])
	return not get_world_3d().direct_space_state.intersect_ray(q).is_empty()

# ------------------------------------------------------------------ fatigue
func _m17_fatigue(dt: float) -> void:
	if asleep:
		energy = minf(energy + dt * 100.0 / (M17_NAP_TIME if _m17_nap_t > 0.0 else 90.0), 100.0)
		if _m17_nap_t > 0.0:
			_m17_nap_t -= dt
			if _m17_nap_t <= 0.0: _m17_nap_end(true)
	else:
		if _m17_nap_t > 0.0: _m17_nap_end(false)   # got up early (E)
		var rate := 100.0 / 2700.0                   # ~45 min awake from rested to exhausted
		if swimming: rate *= 1.8
		elif is_on_floor() and _anim_speed > WALK + 0.6: rate *= 2.5 * Skills.sprint_tire_mul(skill_level("fitness"))   # --- M18 skills: fitness
		if fx_food_poison > 0.0 or _m17_cold: rate *= 1.3
		energy = maxf(energy - dt * rate, 0.0)
	_m17_tired = energy < (M17_TIRED_OFF if _m17_tired else M17_TIRED_ON)
	if energy < 20.0 and not asleep:
		_m17_blink_cd -= dt
		if _m17_blink_cd <= 0.0:
			_m17_blink_cd = lerpf(8.0, 28.0, energy / 20.0) * randf_range(0.8, 1.25)
			_m17_blink_t = 0.0

## Lie down in a bed by day for a short rest (the night skip stays the server's sleep).
func m17_nap() -> void:
	if asleep or dead: return
	asleep = true
	_m17_nap_t = M17_NAP_TIME
	if hud: hud.m17_show_rest(true)

func _m17_nap_end(done: bool) -> void:
	_m17_nap_t = 0.0
	if done:
		asleep = false
		food = maxf(food - 4.0, 0.0); water = maxf(water - 6.0, 0.0)
		if hud: hud.notify("Вы отдохнули")
	if hud: hud.m17_show_rest(false)

## Called from wake_up() after a night in bed.
func _m17_slept() -> void:
	energy = 100.0
	if _m17_nap_t > 0.0: _m17_nap_end(false)

# ------------------------------------------------------------------ view (local cosmetics)
## Runs after _fp_update() has set the base camera and hand pose for this frame, so everything here is
## an offset on top of it (nothing accumulates). Nothing here runs on remote puppets or the server.
func _m17_view(dt: float) -> void:
	if view_holder == null or dt <= 0.0: return
	var t := _fp_t
	if _m17_blink_t >= 0.0:
		_m17_blink_t += dt
		var b := _m17_blink_t / 0.8
		m17_blink = sin(clampf(b, 0.0, 1.0) * PI)
		m17_blur = maxf(m17_blur, m17_blink)
		if b >= 1.0:
			_m17_blink_t = -1.0
			m17_blink = 0.0
	else:
		m17_blur = maxf(m17_blur - dt * 0.5, 0.2 if energy < 10.0 and not asleep and not dead else 0.0)
	# cold: the hands shiver
	var cold := clampf((M17_COLD_OFF - warmth) / M17_COLD_OFF, 0.0, 1.0)
	if cold > 0.0 and not dead:
		view_holder.position += Vector3(sin(t * 43.0) + 0.5 * sin(t * 71.0), cos(t * 57.0), 0.0) * 0.0016 * (0.4 + cold)
	# food poisoning (and venom, weaker): the view sways slowly
	var sick := 1.0 if fx_food_poison > 0.0 else (0.5 if poison > 0.0 or fx_lion > 0.0 else 0.0)   # --- M19 hazards: + lionfish venom
	_m17_sway = move_toward(_m17_sway, sick, dt * 0.5)
	if _m17_sway > 0.0:
		cam.rotation.z += deg_to_rad(sin(t * 0.7) * 1.4 + sin(t * 1.9) * 0.4) * _m17_sway
		cam.position.y += sin(t * 0.55) * 0.012 * _m17_sway
	# broken leg: the view dips on every other step
	if fx_fracture > 0.0 and not swimming:
		cam.position.y -= maxf(sin(_bob_t), 0.0) * 0.045 * clampf(_fp_move, 0.0, 1.0)

# ------------------------------------------------------------------ save / respawn
func m17_fx_dict() -> Dictionary:
	return {"bleed": fx_bleed, "food_poison": fx_food_poison, "fracture": fx_fracture, "venom": poison,
		"energy": energy, "warmth": warmth, "wet": wetness}

## Restore from saved character data; old saves (no "fx") load with no effects and full energy.
func m17_apply_fx(fx: Variant) -> void:
	var d: Dictionary = fx if fx is Dictionary else {}
	fx_bleed = maxf(float(d.get("bleed", 0.0)), 0.0)
	fx_food_poison = maxf(float(d.get("food_poison", 0.0)), 0.0)
	fx_fracture = maxf(float(d.get("fracture", 0.0)), 0.0)
	poison = maxf(float(d.get("venom", 0.0)), 0.0)
	energy = clampf(float(d.get("energy", 100.0)), 0.0, 100.0)
	warmth = clampf(float(d.get("warmth", 100.0)), 0.0, 100.0)
	wetness = clampf(float(d.get("wet", 0.0)), 0.0, 100.0)
	_m17_cold = warmth < M17_COLD_ON
	_m17_tired = energy < M17_TIRED_ON
	_m17_fall_vy = 0.0
	_m17_shown = {}
	for id in m17_effects(): _m17_shown[id] = true   # restored silently, the HUD shows them

func _m17_reset() -> void:
	fx_bleed = 0.0; fx_food_poison = 0.0; fx_fracture = 0.0; poison = 0.0
	warmth = 100.0; wetness = 0.0; energy = maxf(energy, 60.0)
	_m17_cold = false; _m17_tired = false
	_m17_fall_vy = 0.0
	_m17_shown = {}
	_m17_blink_t = -1.0; m17_blink = 0.0; m17_blur = 0.0
	if _m17_nap_t > 0.0:
		_m17_nap_end(false)
		asleep = false   # --- M17 review: a rest cut short (by death) must not leave the player lying down

# ================================================================== character save
func _char_path() -> String:
	var tag: String = Game.save_slot if Game.mode != "client" else "client_" + Game.join_ip.replace(".", "_").replace(":", "_")
	return "user://saves/char_%s.json" % tag

func char_dict() -> Dictionary:
	var d := {"inv": inv, "health": health, "food": food, "water": water, "bed": bed, "disc": discovered.keys(), "notes": notes_read.keys(), "quests": quests_done.keys()}
	d["fx"] = m17_fx_dict()   # --- M17 status effects (optional field; old saves load with defaults)
	(d["fx"] as Dictionary).merge(m19_fx_dict())   # --- M19 hazards: burn, spines, venom (optional keys)
	d["gift_ack"] = gift_ack   # --- M17 net: server item gifts applied so far (optional field)
	d["skills"] = skill_xp.duplicate()   # --- M18 skills: experience per skill (optional field; old saves: all at level 1)
	d["look"] = char_look.duplicate()   # --- M21 char: optional appearance field (old saves keep defaults)
	return d

func save_character() -> void:
	if not is_local: return
	DirAccess.make_dir_recursive_absolute("user://saves/")
	var f := FileAccess.open(_char_path(), FileAccess.WRITE)
	if f: f.store_string(JSON.stringify(char_dict()))

## multiplayer client: keep a copy of the character on the server
func upload_character() -> void:
	if not is_local or Game.mode != "client": return
	if multiplayer.multiplayer_peer == null or multiplayer.multiplayer_peer.get_connection_status() != MultiplayerPeer.CONNECTION_CONNECTED: return
	world.rq_store_char.rpc_id(1, JSON.parse_string(JSON.stringify(char_dict())))

func load_character() -> bool:
	var p := _char_path()
	if Game.new_world and Game.mode != "client": return false
	if not FileAccess.file_exists(p): return false
	var d = JSON.parse_string(FileAccess.get_file_as_string(p))
	if not d is Dictionary: return false
	apply_char_data(d, false)
	return true

func apply_char_data(d: Dictionary, refresh := true) -> void:
	inv.fill(null)
	var arr: Array = d.get("inv", [])
	for i in mini(arr.size(), INV_SIZE):
		if arr[i] is Dictionary: inv[i] = {"id": str(arr[i]["id"]), "n": int(arr[i]["n"])}
	health = float(d.get("health", 100.0)); food = float(d.get("food", 100.0)); water = float(d.get("water", 100.0))
	for k in d.get("disc", []): discovered[str(k)] = true
	for k in d.get("notes", []): notes_read[str(k)] = true
	for k in d.get("quests", []): quests_done[str(k)] = true
	var b = d.get("bed", {})
	bed = {"sid": int(b["sid"]), "key": b["key"]} if b is Dictionary and b.has("sid") else {}
	m17_apply_fx(d.get("fx", {}))   # --- M17 status effects
	m19_apply_fx(d.get("fx", {}))   # --- M19 hazards
	gift_ack = int(d.get("gift_ack", 0))   # --- M17 net
	skill_xp = Skills.sanitize(d.get("skills", {}))   # --- M18 skills
	if d.has("look") and d["look"] is Dictionary:   # --- M21 char (old saves keep current choice)
		m21_set_look(d["look"])
	if refresh:
		_on_inv_changed()
		_on_slot_changed()

# ================================================================== M18 boats: canoe seat and paddling (local player), seated puppets
## Seating is server-authoritative: E on a canoe asks for a seat (world.rq_canoe_sit); world.canoe_seats tells every
## peer who sits where, and m18_on_seats() moves the local player into or out of its seat. While seated the player is
## no physics body: _physics_process hands over to _m18_seated_tick(), which keeps it on its seat (the origin
## M18_SIT_DROP below the seat top, so the camera is at a seated eye height), sends the paddling input
## (world.rq_canoe_input) and does the rest of the usual per-tick work. Both hands hold a paddle, even without one in
## the bag, and stroke on alternating sides (_m18_fp_paddle, cosmetic). E stands up onto the nearest safe spot.
## Remote copies: net flag 8 = seated, 16 = paddling; their puppet sits on its seat, legs forward, and paddles.
const M18_SIT_DROP := 0.84        # m: player origin below the seat top (eye 0.78 m above the seat)
const M18_HOLD_E := 0.7           # s: hold E on an empty canoe to take it out of the water
const M18_RAFT_LEN := 0.8         # s: a paddle stroke standing on a raft
const M18_PDL_GRIP := 0.9         # m: from the paddle's model origin up to the T-grip (model -Z)
const M18_PDL_BLADE := 1.17       # m: from the T-grip down to the middle of the blade
const M18_ELBOW := Vector3(0.21, -0.52, 0.04)   # right elbow in the torso frame (eye origin, -Z ahead)
## Paddle poses in the torso frame (eye origin, +X right, -Z ahead): [progress, T-grip position, shaft direction
## (blade -> grip)]. Written for a stroke on the LEFT side (the right hand on top); a right-side stroke is the mirror.
const M18_STROKE := [[0.0, Vector3(-0.12, -0.08, -0.48), Vector3(0.36, 0.88, 0.3)],     # catch: blade in ahead
	[0.45, Vector3(-0.1, -0.12, -0.36), Vector3(0.36, 0.9, -0.22)],                     # pulled back to the hip, top hand pushed ahead
	[0.6, Vector3(-0.04, -0.06, -0.32), Vector3(0.62, 0.72, -0.3)],                     # out of the water, swung out sideways
	[0.82, Vector3(-0.04, -0.02, -0.42), Vector3(0.6, 0.7, 0.38)],                      # swung forward in the air
	[1.0, Vector3(-0.12, -0.08, -0.48), Vector3(0.36, 0.88, 0.3)]]
## Crossing over to stroke on the other side: from "out of the water" over the bow to the other side's catch.
const M18_CROSS := [[0.6, Vector3(-0.04, -0.06, -0.32), Vector3(0.62, 0.72, -0.3)],
	[0.8, Vector3(0.0, -0.06, -0.4), Vector3(0.02, 0.5, 0.87)],
	[1.0, Vector3(0.12, -0.08, -0.48), Vector3(-0.36, 0.88, 0.3)]]
const M18_REST := [Vector3(0.26, -0.22, -0.48), Vector3(0.95, 0.22, -0.2)]   # paddle across the lap, blade to the left
## Standing on a raft: paddle held across the body, one stroke ahead-left down into the water and back.
const M18_HOLD := [Vector3(0.24, -0.2, -0.42), Vector3(0.75, 0.38, 0.54)]
const M18_RAFT_KEYS := [[0.0, Vector3(0.24, -0.2, -0.42), Vector3(0.75, 0.38, 0.54)],
	[0.3, Vector3(0.14, -0.08, -0.52), Vector3(0.3, 0.84, 0.45)],     # reaching ahead, blade down into the water
	[0.62, Vector3(0.12, -0.14, -0.42), Vector3(0.28, 0.95, -0.12)],  # pulled back (the top hand stays in view)
	[0.8, Vector3(0.2, -0.16, -0.4), Vector3(0.7, 0.6, 0.25)],        # out of the water
	[1.0, Vector3(0.24, -0.2, -0.42), Vector3(0.75, 0.38, 0.54)]]
var m18_seat_sid := 0             # canoe the local player sits in (0 = none)
var m18_seat_i := -1              # its seat (0 front, 1 back)
var m18_force_input = null        # tests: Vector2(forward, turn) instead of the keys
var _m18_stand_sid := 0           # --- M18 review: canoe we stood up from, until the server's seat list drops us
var _m18_stand_ms := 0
var _m18_in := Vector2.ZERO       # paddling input (forward -1..1, turn -1..1)
var _m18_send := 0.0
var _m18_ph := 0.0                # stroke animation: whole part = stroke number, fraction = progress (cosmetic)
var _m18_side := -1.0             # side of the stroke under way (-1 left, +1 right)
var _m18_act := 0.0               # 0..1: blends the strokes in and out of the resting pose
var _m18_back := false
var _m18_hold := -1.0             # seconds E has been held on an empty canoe (-1 = not holding)
var _m18_hold_sid := 0
var _m18_raft_t := 0.0            # standing raft stroke: time left
var _m18_pdl: MeshInstance3D      # first-person paddle (child of the camera)
var _m18_ghost_ok := false        # canoe placement: the spot the ghost shows is valid
var _m18_ghost_p := Vector2.ZERO
var _m18_ghost_yaw := 0.0
var _m18_gmat: Array = []         # the canoe ghost's materials (ok, bad)
var _m18_posed := false           # the body model is in the seated pose
var _m18_r_ph := 0.0              # remote puppet: stroke phase
var _m18_was_on := false          # the first-person paddle was shown last frame
var _m18_tp_pdl: MeshInstance3D   # remote copies: the paddle in both hands of a seated puppet
var _m18_r_act := 0.0             # remote copies: blend from the resting pose into the strokes

# ------------------------------------------------------------------ seat
func _m18_flags() -> int:
	if m18_seat_sid == 0: return 0
	return 8 | (16 if _m18_in != Vector2.ZERO else 0)

## world.canoe_seats arrived: sit down in the seat the server gave us, or leave the one it took away.
func m18_on_seats(s: Structure) -> void:
	var i := s.m18_seat_of(peer_id)
	# --- M18 review: a seat list the server sent before it got our stand request still has us in the canoe:
	# stay up (it used to put us back on the seat) until a list without us confirms it
	if _m18_stand_sid == s.sid:
		if i < 0 or Time.get_ticks_msec() - _m18_stand_ms > 4000: _m18_stand_sid = 0
		else: return
	if i >= 0 and (m18_seat_sid != s.sid or m18_seat_i != i):
		if dead:   # died on the way in: give the seat back
			world.rq_canoe_stand.rpc_id(1, s.sid)
			return
		_m18_enter_seat(s, i)
	elif i < 0 and m18_seat_sid == s.sid:
		_m18_leave_seat()

func _m18_enter_seat(s: Structure, i: int) -> void:
	_cancel_tools()
	_release_helm()
	m18_seat_sid = s.sid
	m18_seat_i = i
	_m18_in = Vector2.ZERO
	_m18_send = 1.0
	_m18_ph = 0.0
	_m18_act = 0.0
	_m18_side = -1.0
	_m18_hold = -1.0
	_target = {}
	velocity = Vector3.ZERO
	rotation.y = s.yaw   # face the bow
	pitch = -0.22; cam.rotation.x = pitch
	if ghost: ghost.visible = false
	global_position = s.m18_seat_xf(i).origin - Vector3(0.0, M18_SIT_DROP, 0.0)
	_make_held_models()
	Game.sfx("step_wood", null, -8.0, 0.1)
	if hud:
		hud.notify("Вы сели в каноэ")
		hud.refresh_hotbar()
	_send_state(true)

## E while seated: stand up onto the nearest safe spot and give the seat back.
func m18_stand_up() -> void:
	if m18_seat_sid == 0: return
	world.rq_canoe_stand.rpc_id(1, _m18_stand_local())   # --- M18 review: the local half is _m18_stand_local

## --- M18 review: the local half of standing up (leave the seat at once, remember the request is on its way).
func _m18_stand_local() -> int:
	var sid := m18_seat_sid
	_m18_leave_seat()
	_m18_stand_sid = sid
	_m18_stand_ms = Time.get_ticks_msec()
	return sid

func _m18_leave_seat() -> void:
	var s: Structure = world.structures.get(m18_seat_sid)
	var spot := _m18_exit_spot(s)
	m18_seat_sid = 0
	m18_seat_i = -1
	_m18_in = Vector2.ZERO
	_m18_act = 0.0
	if not dead:
		global_position = spot
		velocity = Vector3.ZERO
	_m18_unpose()
	_make_held_models()
	_hint("")
	if hud: hud.refresh_hotbar()
	_send_state(true)

## Where to stand up: a raft deck (or any structure) beside the canoe first, then the beach or the shallows,
## otherwise into the water next to it.
func _m18_exit_spot(s: Structure) -> Vector3:
	var here := global_position + Vector3(0.0, M18_SIT_DROP, 0.0)
	if s == null or m18_seat_i < 0: return here
	var seat := s.m18_seat_xf(m18_seat_i).origin
	var b := Basis(Vector3.UP, s.yaw)
	var t := Game.now()
	var best := here
	var best_score := 1e9
	var excl: Array[RID] = [get_rid(), s.get_rid()]
	for off in [Vector3(1.0, 0, 0), Vector3(-1.0, 0, 0), Vector3(1.4, 0, -0.8), Vector3(-1.4, 0, -0.8), Vector3(1.4, 0, 0.8),
			Vector3(-1.4, 0, 0.8), Vector3(0, 0, -2.8), Vector3(0, 0, 2.8), Vector3(2.0, 0, 0), Vector3(-2.0, 0, 0)]:
		var p: Vector3 = seat + b * (off as Vector3)
		var surf := Waves.height(p.x, p.z, t)
		var q := PhysicsRayQueryParameters3D.create(p + Vector3(0, 3.0, 0), p + Vector3(0, -6.0, 0), 1 | 2, excl)
		var hit := get_world_3d().direct_space_state.intersect_ray(q)
		var score := (off as Vector3).length() * 0.1
		var pos := Vector3(p.x, surf - 1.25, p.z)   # treading water, the head just above the surface
		if not hit.is_empty():
			var hp: Vector3 = hit["position"]
			if hit["collider"] is Structure:
				score -= 10.0
				pos = hp + Vector3(0, 0.05, 0)
			elif hp.y > surf - 0.6:   # the beach, or shallows to stand in
				score -= 5.0
				pos = hp + Vector3(0, 0.05, 0)
		if score < best_score:
			best_score = score
			best = pos
	return best

func _m18_seated_tick(dt: float) -> void:
	var s: Structure = world.structures.get(m18_seat_sid)
	if s == null or not s.m18_is_canoe() or s.m18_seat_of(peer_id) != m18_seat_i:   # the canoe was taken away
		_m18_leave_seat()
		return
	var t := Game.now()
	global_position = s.m18_seat_xf(m18_seat_i).origin - Vector3(0.0, M18_SIT_DROP, 0.0)
	velocity = Vector3.ZERO
	swimming = false
	on_sid = s.sid
	under = cam.global_position.y < Waves.height(cam.global_position.x, cam.global_position.z, t) - 0.05
	_breath_sfx(dt)
	var menu: bool = (hud != null and hud.is_menu_open()) or asleep
	var inp := Vector2.ZERO
	if m18_force_input is Vector2: inp = m18_force_input
	elif not menu:
		inp.x = float(Game.is_action_down("move_fwd") or Input.is_action_pressed("ui_up")) - float(Game.is_action_down("move_back") or Input.is_action_pressed("ui_down"))   # --- M20 UI
		inp.y = float(Game.is_action_down("move_left") or Input.is_action_pressed("ui_left")) - float(Game.is_action_down("move_right") or Input.is_action_pressed("ui_right"))
	if s.controller != peer_id: inp.y = 0.0   # the one who sat down first steers, the other paddles along
	if m19s_s > 0.0: inp = Vector2.ZERO   # --- M19 spyglass: both hands on the spyglass, the paddle rests
	_m18_send += dt
	if inp != _m18_in or _m18_send >= 0.25:
		_m18_in = inp
		_m18_send = 0.0
		world.rq_canoe_input.rpc_id(1, s.sid, inp.x, inp.y)
	_m18_stroke_anim(dt, s)
	_anim_speed = 0.0
	_survival(dt)
	_qt += dt
	if _qt > 1.0:
		_qt = 0.0
		quest_tick()
	_discover_tick(dt)
	_tools(dt, t)
	if menu: _hint("")   # --- M18 verify: no paddling hint over an open window (skills, map, inventory)
	else: _hint(_m19s_canoe_hint(s))   # --- M19 UI: a short line (was: the keys spelled out and the speed always)
	_animate(dt)
	var nx := _m18_next_side() if _m18_in != Vector2.ZERO else _m18_side
	_m18_body_pose(s, _m18_seated_pose(_m18_side, nx, _m18_ph - floorf(_m18_ph), _m18_act, _m18_back))
	_send_acc += dt
	if _send_acc > 0.066:
		_send_acc = 0.0
		_send_state(false)

## Stroke animation phase (cosmetic): strokes alternate sides; turning strokes go on one side (A = turn left: on
## the right). A stroke under way is finished when the input stops, then the paddle comes to rest across the lap.
func _m18_stroke_anim(dt: float, s: Structure) -> void:
	var on := _m18_in != Vector2.ZERO
	_m18_act = move_toward(_m18_act, 1.0 if on else 0.0, dt * 2.5)
	var frac := _m18_ph - floorf(_m18_ph)
	if not on and frac == 0.0: return
	var prev := _m18_ph
	_m18_ph += dt / Structure.M18_STROKE_T
	if floorf(_m18_ph) != floorf(prev):
		if not on: _m18_ph = floorf(_m18_ph)
		_m18_side = _m18_next_side()
		_m18_back = _m18_in.x < 0.0
	var f1 := _m18_ph - floorf(_m18_ph)
	if on and _m18_act > 0.3 and frac < 0.05 and f1 >= 0.05:   # the blade goes in
		var at := _m18_blade_world(_m18_pose_at(_m18_side, _m18_side, 0.0)[0], _m18_pose_at(_m18_side, _m18_side, 0.0)[1], s)
		world.m18_splash_fx(at, false)
		if randf() < 0.18: Game.sfx("raft_creak_loop", s.global_position, -20.0, 0.2, 20.0)

func _m18_next_side() -> float:
	if _m18_in.x < 0.0: return _m18_side   # backward strokes stay on one side
	if _m18_in.y > 0.0: return 1.0
	if _m18_in.y < 0.0: return -1.0
	return -_m18_side

## World point where the blade of a seated pose (torso frame T, u) meets the water.
func _m18_blade_world(tp: Vector3, u: Vector3, s: Structure) -> Vector3:
	var torso := _m18_torso_yaw(s)
	var bc := tp - u.normalized() * M18_PDL_BLADE
	var p := global_position + Vector3(0.0, FP_CAM_Y, 0.0) + Basis(Vector3.UP, torso) * bc
	p.y = Waves.height(p.x, p.z, Game.now())
	return p

## Torso yaw while seated: faces the bow, follows the head a little.
func _m18_torso_yaw(s: Structure) -> float:
	if s == null: return rotation.y
	var rel := wrapf(rotation.y - s.yaw, -PI, PI)
	return s.yaw + clampf(rel * 0.5, -0.45, 0.45)

# ------------------------------------------------------------------ getting in, taking the canoe out, putting it in
func _m18_canoe_hint(s: Structure) -> String:
	if held == "hammer": return "Каноэ-долблёнка   (ПКМ — разобрать)"
	if s.m18_empty(): return "E — сесть в каноэ, удерживайте E — поднять каноэ"
	if s.m18_free_seat() >= 0: return "E — сесть в каноэ (свободно одно место)"
	return "Каноэ занято"

## E on a canoe: tap to sit down; on an empty one, holding E takes it out of the water instead.
func _m18_canoe_e(s: Structure) -> void:
	if s.m18_empty():
		_m18_hold = 0.0
		_m18_hold_sid = s.sid
		return
	m18_sit(s)

func m18_sit(s: Structure) -> void:
	if s.m18_free_seat() < 0:
		if hud: hud.notify("В каноэ нет свободного места")
		return
	world.rq_canoe_sit.rpc_id(1, s.sid)

func m18_pick_up(s: Structure) -> void:
	if not s.m18_empty():
		if hud: hud.notify("Сначала все должны выйти из каноэ")
		return
	_fp_action("pick", 0.45)
	world.rq_canoe_pickup.rpc_id(1, s.sid)

## Per tick while not seated (from _update_target): the hold-E decision, the canoe ghost, paddle hints.
func _m18_update_target() -> void:
	if _m18_hold >= 0.0:
		var hs: Structure = world.structures.get(_m18_hold_sid)
		if hs == null or not hs.m18_is_canoe():
			_m18_hold = -1.0
			if hud: hud.set_charge(-1.0)
		elif Game.is_action_down("interact"):   # --- M20 UI
			_m18_hold += get_physics_process_delta_time()
			if hud: hud.set_charge(clampf(_m18_hold / M18_HOLD_E, 0.0, 1.0))
			if _m18_hold >= M18_HOLD_E:
				_m18_hold = -1.0
				if hud: hud.set_charge(-1.0)
				m18_pick_up(hs)
		else:
			_m18_hold = -1.0
			if hud: hud.set_charge(-1.0)
			m18_sit(hs)
	_m18_ghost_ok = false
	if held == "canoe":
		var g := _m18_canoe_spot()
		if g.is_empty():
			_hint("Каноэ: посмотрите на воду рядом, чтобы спустить его")
			return
		_m18_ghost_p = g["p"]
		_m18_ghost_yaw = g["yaw"]
		_m18_ghost_ok = Structure.m18_spot_ok(world, _m18_ghost_p, _m18_ghost_yaw)
		ghost.visible = true
		ghost.mesh = Game.model_mesh("canoe")
		var gy := Waves.height(_m18_ghost_p.x, _m18_ghost_p.y, Game.now()) - Structure.M18_DRAFT
		ghost.global_transform = Transform3D(Basis(Vector3.UP, _m18_ghost_yaw), Vector3(_m18_ghost_p.x, gy, _m18_ghost_p.y))
		if _m18_gmat.is_empty():   # drawn after the sea surface (out on the water there is no deck under the ghost)
			for m in [_ghost_mat_ok, _ghost_mat_bad]:
				var gm: StandardMaterial3D = m.duplicate()
				gm.render_priority = 2
				_m18_gmat.append(gm)
		ghost.material_override = _m18_gmat[0] if _m18_ghost_ok else _m18_gmat[1]
		_hint("ЛКМ — спустить каноэ на воду" if _m18_ghost_ok else "Здесь каноэ не спустить: нужна вода поглубже и свободное место")
	elif held == "paddle" and _target.is_empty():
		var rs: Structure = world.structures.get(on_sid)
		if rs != null and not rs.is_land and not rs.m18_is_canoe():
			_hint("ЛКМ — грести: плот поплывёт туда, куда вы смотрите" if _water_in_reach() else "Весло: подойдите к краю плота и посмотрите на воду")
		else:
			_hint("Весло: грести можно с края плота или сидя в каноэ")

## Where the canoe would go: on the water ahead (at least 2 m away), lying across the view.
func _m18_canoe_spot() -> Dictionary:
	var o := cam.global_position
	var d := -cam.global_transform.basis.z
	var flat := Vector2(d.x, d.z)
	var hlen := flat.length()
	if hlen < 0.05: return {}
	flat = flat / hlen
	var dist := 4.0
	if d.y < -0.05: dist = o.y / -d.y * hlen   # where the view meets the sea
	if dist > 9.0: return {}
	dist = maxf(dist, 2.2)
	var p := Vector2(o.x, o.z) + flat * dist
	return {"p": p, "yaw": rotation.y + PI / 2.0}

## LMB with the canoe in hand.
func _m18_place_canoe() -> void:
	if not _m18_ghost_ok or count("canoe") <= 0:
		if hud: hud.notify("Здесь каноэ не спустить на воду")
		return
	remove_item("canoe", 1)
	_cooldown = 0.6
	_fp_action("place", 0.4)
	world.rq_canoe_place.rpc_id(1, _m18_ghost_p, _m18_ghost_yaw)

## LMB with the paddle standing at the edge of a raft: a stroke along the view (the server moves the raft).
func _m18_raft_stroke() -> void:
	var s: Structure = world.structures.get(on_sid)
	if s == null or s.is_land or s.m18_is_canoe():
		if hud: hud.notify("Грести веслом можно с края плота или сидя в каноэ")
		return
	if not _water_in_reach():
		if hud: hud.notify("Подойдите к краю плота и посмотрите на воду")
		return
	if s.anchored() and hud: hud.notify("Плот стоит на якоре")
	_cooldown = 0.75
	_swing_t = 0.35
	_m18_raft_t = M18_RAFT_LEN
	var o := cam.global_position
	var d := -cam.global_transform.basis.z
	var tt := clampf((Waves.height(o.x, o.z, Game.now()) - o.y) / minf(d.y, -0.05), 0.5, 3.0)
	var at := o + d * tt
	at.y = Waves.height(at.x, at.z, Game.now())
	world.rq_paddle.rpc_id(1, s.sid, Vector2(d.x, d.z), at)
	get_tree().create_timer(M18_RAFT_LEN * 0.3).timeout.connect(world.m18_splash_fx.bind(at, false))

# ------------------------------------------------------------------ first-person paddle (local cosmetics)
static func _m18_key(keys: Array, p: float) -> Array:
	var n := keys.size()
	for i in range(1, n):
		var k1: Array = keys[i]
		if p <= float(k1[0]) or i == n - 1:
			var k0: Array = keys[i - 1]
			var x := clampf((p - float(k0[0])) / maxf(float(k1[0]) - float(k0[0]), 0.0001), 0.0, 1.0)
			x = x * x * (3.0 - 2.0 * x)
			return [(k0[1] as Vector3).lerp(k1[1], x), (k0[2] as Vector3).normalized().lerp((k1[2] as Vector3).normalized(), x).normalized()]
	return [keys[0][1], keys[0][2]]

static func _m18_mirror(e: Array) -> Array:
	var a: Vector3 = e[0]
	var b: Vector3 = e[1]
	return [Vector3(-a.x, a.y, a.z), Vector3(-b.x, b.y, b.z)]

## Seated pose at stroke progress p on side `side` (next stroke on `next`): [T-grip, shaft dir (blade -> grip)].
func _m18_pose_at(side: float, next: float, p: float) -> Array:
	var e: Array
	if p > 0.6 and next != side: e = _m18_key(M18_CROSS, p)   # written for left -> right
	else: e = _m18_key(M18_STROKE, p)
	return _m18_mirror(e) if side > 0.0 else e

## Seated paddle pose in the torso frame: [T-grip, shaft dir (blade -> grip), hand swap (0: right hand on top,
## 1: left hand on top)], blended from the resting pose by `act`; backward strokes run the stroke in reverse.
func _m18_seated_pose(side: float, next: float, p: float, act: float, back: bool) -> Array:
	if back: p = fposmod(0.6 - p, 1.0)
	var st := _m18_pose_at(side, next, p)
	var rest: Array = M18_REST if side < 0.0 else _m18_mirror(M18_REST)
	var tp: Vector3 = (rest[0] as Vector3).lerp(st[0], act)
	var u: Vector3 = (rest[1] as Vector3).normalized().lerp(st[1], act).normalized()
	var swap := 0.0 if side < 0.0 else 1.0
	if p > 0.6 and next != side and not back:
		var x := clampf((p - 0.6) / 0.4, 0.0, 1.0)
		x = x * x * (3.0 - 2.0 * x) * act
		swap = lerpf(swap, 1.0 - swap, x)
	return [tp, u, swap, act]

func _m18_fp_paddle(dt: float) -> void:
	var seated := m18_seat_sid != 0
	var standing := held == "paddle" and not seated and not swimming
	var on := (seated or standing) and not dead and view_holder != null
	if _m18_pdl == null:
		if not on: return
		_m18_pdl = MeshInstance3D.new()
		_m18_pdl.mesh = Game.model_mesh("paddle")
		_m18_pdl.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		cam.add_child(_m18_pdl)
	_m18_pdl.visible = on
	if on != _m18_was_on and view_item != null and is_instance_valid(view_item) and _fp_old_item == null: view_item.visible = not on
	_m18_was_on = on
	if not on: return
	if view_item != null and is_instance_valid(view_item): view_item.visible = false
	var tp: Vector3
	var u: Vector3
	var swap := 0.0     # 0: right hand on top, 1: left hand on top
	var follow := 0.3   # how much the pose follows the camera pitch (0 = fixed to the body)
	var torso_rel := 0.0
	var s: Structure = world.structures.get(m18_seat_sid) if seated else null
	if seated:
		torso_rel = _m18_torso_yaw(s) - rotation.y
		var next := _m18_next_side() if _m18_in != Vector2.ZERO else _m18_side
		var sp := _m18_seated_pose(_m18_side, next, _m18_ph - floorf(_m18_ph), _m18_act, _m18_back)
		tp = sp[0]
		u = sp[1]
		swap = sp[2]
		# the canoe rocks under the paddler
		cam.rotation.z += sin(_m18_ph * PI) * 0.012 * _m18_act
	else:
		follow = 0.6
		_m18_raft_t = maxf(_m18_raft_t - dt, 0.0)
		if _m18_raft_t > 0.0:
			var e := _m18_key(M18_RAFT_KEYS, 1.0 - _m18_raft_t / M18_RAFT_LEN)
			tp = e[0]
			u = e[1]
		else:
			tp = M18_HOLD[0]
			u = (M18_HOLD[1] as Vector3).normalized()
		# walking sways the paddle a little
		tp += Vector3(sin(_bob_t) * 0.012, cos(2.0 * _bob_t) * 0.008, 0.0) * _fp_move
	var r := Basis(Vector3.RIGHT, -pitch * (1.0 - follow)) * Basis(Vector3.UP, torso_rel)
	var uc := r * u
	var tc := r * tp
	# the paddle: model -Z (shaft up to the T-grip) along u, the blade face across the stroke
	var w0 := r * Vector3(1, 0, 0)
	var wx := (w0 - uc * w0.dot(uc)).normalized()
	var mz := -uc
	var my := mz.cross(wx)
	_m18_pdl.transform = Transform3D(Basis(wx, my, mz), tc - uc * M18_PDL_GRIP)
	# the hands on the shaft: the top one just under the T-grip, the other 0.5 m lower
	var top_d := 0.05
	var low_d := 0.52
	var dr := lerpf(top_d, low_d, swap)
	var dl := lerpf(low_d, top_d, swap)
	var hr := tp - u * dr
	var hl := tp - u * dl
	var er := M18_ELBOW
	var el := Vector3(-M18_ELBOW.x, M18_ELBOW.y, M18_ELBOW.z)
	var fr := (er - hr)
	var fl := (el - hl)
	if fr.length() < 0.05: fr = Vector3(0.3, -0.5, 0.8)
	if fl.length() < 0.05: fl = Vector3(-0.3, -0.5, 0.8)
	view_holder.transform = Transform3D(Basis(_fp_quat(uc, r * fr.normalized())) * Basis.from_scale(Vector3.ONE * FP_SCALE), r * hr)
	_fp_lh.visible = true
	_fp_lh.transform = Transform3D(Basis(_m18_quat_l(uc, r * fl.normalized())) * Basis.from_scale(Vector3.ONE * FP_SCALE), r * hl)

## _fp_quat for the mirrored left arm (its forearm runs to the other side of the fist).
static func _m18_quat_l(tool: Vector3, fore: Vector3) -> Quaternion:
	var a := tool.normalized()
	var b := (fore - a * fore.dot(a)).normalized()
	var ff := Vector3(-FP_FORE.x, FP_FORE.y, FP_FORE.z)
	var lb := (ff - FP_GRIP * ff.dot(FP_GRIP)).normalized()
	var dst := Basis(a, b, a.cross(b))
	var src := Basis(FP_GRIP, lb, FP_GRIP.cross(lb))
	return Quaternion((dst * src.transposed()).orthonormalized())

# ------------------------------------------------------------------ body pose (the local shadow and remote puppets)
## Sitting on the seat facing the bow, legs out along the canoe floor, both arms reaching for the paddle (the pose
## of _m18_seated_pose, in the body's own frame). A remote copy holds a paddle of its own in both hands; the local
## body only casts the shadow (its paddle is the first-person one).
func _m18_body_pose(s: Structure, pose: Array) -> void:
	if parts.is_empty() or parts["leg_l"] == null or s == null: return
	_m18_posed = true
	model.rotation.y = wrapf(_m18_torso_yaw(s) - rotation.y, -PI, PI)
	model.rotation.x = 0.0
	parts["leg_l"].rotation = Vector3(1.38, 0.0, 0.08)
	parts["leg_r"].rotation = Vector3(1.38, 0.0, -0.08)
	if hand_item: hand_item.visible = false
	var bt := Basis(Vector3.UP, model.rotation.y)
	var tp: Vector3 = pose[0]
	var u: Vector3 = (pose[1] as Vector3).normalized()
	var swap: float = pose[2]
	tp += Vector3(0.0, -0.2, 0.12) * (1.0 - float(pose[3]))   # resting: the paddle lies lower, across the lap (first person shows it higher)
	var eye := Vector3(0.0, FP_CAM_Y, 0.0)
	# the model faces -Z: its right arm is the one on +X
	var ra: Node3D = parts["arm_l"] if parts["arm_l"].position.x > parts["arm_r"].position.x else parts["arm_r"]
	var la: Node3D = parts["arm_r"] if ra == parts["arm_l"] else parts["arm_l"]
	var top_r := swap < 0.5
	var shift := Vector3.ZERO
	for e in [[ra, lerpf(0.05, 0.52, swap), top_r], [la, lerpf(0.52, 0.05, swap), not top_r]]:
		var arm: Node3D = e[0]
		var target := to_global(eye + bt * (tp - u * float(e[1])))
		var dv: Vector3 = (arm.get_parent() as Node3D).to_local(target) - arm.position
		if dv.length() > 0.01: arm.quaternion = Quaternion(Vector3.DOWN, dv.normalized())
		if e[2]: shift = to_local(arm.to_global(Vector3(0.0, -0.62, 0.0))) - to_local(target)   # where the top hand really is
	if is_local: return
	if _m18_tp_pdl == null:
		_m18_tp_pdl = MeshInstance3D.new()
		_m18_tp_pdl.mesh = Game.model_mesh("paddle")
		add_child(_m18_tp_pdl)
	_m18_tp_pdl.visible = true
	var uw := bt * u
	var w0 := bt * Vector3.RIGHT
	var wx := (w0 - uw * w0.dot(uw)).normalized()
	var mz := -uw
	_m18_tp_pdl.transform = Transform3D(Basis(wx, mz.cross(wx), mz), eye + bt * tp - uw * M18_PDL_GRIP + shift)
	_m19p_paddle(bt, tp, u, swap, eye)   # --- M19 poses: both hands on the shaft, elbows bent

func _m18_unpose() -> void:
	if not _m18_posed: return
	_m18_posed = false
	model.rotation.y = 0.0
	if hand_item: hand_item.visible = true
	if _m18_tp_pdl != null: _m18_tp_pdl.visible = false
	if parts.is_empty() or parts["leg_l"] == null: return
	for n in ["leg_l", "leg_r", "arm_l", "arm_r"]: parts[n].rotation = Vector3.ZERO

## Remote copies: on the seat this player has in its canoe, paddling while its flag says so (splashes nearby).
func _m18_puppet_pose(dt: float) -> void:
	if _remote_flags & 8 == 0 or Game.dedicated:
		_m18_unpose()
		return
	var s: Structure = world.structures.get(int(_net.get("sid", 0)))
	if s == null or not s.m18_is_canoe(): return
	var i := s.m18_seat_of(peer_id)
	if i >= 0: global_position = s.m18_seat_xf(i).origin - Vector3(0.0, M18_SIT_DROP, 0.0)
	var paddling := _remote_flags & 16 != 0
	var prev := _m18_r_ph
	_m18_r_act = move_toward(_m18_r_act, 1.0 if paddling else 0.0, dt * 2.5)
	if paddling or _m18_r_act > 0.0: _m18_r_ph += dt / Structure.M18_STROKE_T
	var side := -1.0 if int(floorf(_m18_r_ph)) % 2 == 0 else 1.0
	_m18_body_pose(s, _m18_seated_pose(side, -side, _m18_r_ph - floorf(_m18_r_ph), _m18_r_act, false))
	if paddling and floorf(prev + 0.95) != floorf(_m18_r_ph + 0.95):
		var cam3 := get_viewport().get_camera_3d()
		if cam3 and cam3.global_position.distance_to(global_position) < REMOTE_SFX_DIST:
			var at := s.m18_xf * Vector3(side * 0.62, 0.0, float(Structure.M18_SEATS[maxi(i, 0)].z) - 0.5)
			at.y = Waves.height(at.x, at.z, Game.now())
			world.m18_splash_fx(at, false)
# --- end M18 boats

# ================================================================== M18 skills: Навыки (local player)
# --- M18 skills
## Seven skills (scripts/skills.gd) grow from doing the thing. Experience is earned here on the client (walking,
## sprinting, swimming and diving, weapon hits, rod catches, crafting, repairs) and on the server, which sends it
## with world.skill_gain (finished harvests, kills, trap catches, food taken off the stations, building). Skills
## belong to the character like the inventory: saved with it ("skills": id -> experience, optional), uploaded to the
## server (stored there by name; a client uploads on every level-up so the server-side bonuses follow at once) and
## kept through death. Every bonus is 0 at level 1; each hook below is one call from the code path it changes.
const Skills := preload("res://scripts/skills.gd")
var skill_xp := {}               # skill id -> experience (float); the level follows from it (Skills.level_for)
var _m18_fit_acc := 0.0          # fitness / swimming experience gathered since the last flush (once a second)
var _m18_swim_acc := 0.0
var _m18_skill_t := 0.0

func skill_level(id: String) -> int:
	return Skills.level_for(float(skill_xp.get(id, 0.0)))

func add_skill_xp(id: String, xp: float) -> void:
	if not Skills.INFO.has(id) or xp <= 0.0 or not Skills.gain_enabled(): return
	var before := skill_level(id)
	skill_xp[id] = minf(float(skill_xp.get(id, 0.0)) + xp, Skills.XP_CAP)
	var after := skill_level(id)
	if after > before:
		if hud:
			hud.notify("Навык «%s» повышен до %d" % [Skills.title(id), after])
			hud.m18_tint_last_note()
		upload_character()   # a client's copy on the server: its bonuses use the new level right away

## Fitness from distance on foot (sprinting counts most) and in the water, swimming from time in it (under water
## three times as much). Gathered every frame, added once a second.
func _m18_skills_tick(dt: float) -> void:
	m18_motion_xp(dt, velocity, is_on_floor(), swimming or under, under)

func m18_motion_xp(dt: float, vel: Vector3, ground: bool, in_water: bool, diving: bool) -> void:
	var hv := Vector2(vel.x, vel.z).length()
	if in_water:
		var sv := vel.length()
		_m18_fit_acc += Skills.XP_SWIM_M * sv * dt
		if diving: _m18_swim_acc += Skills.XP_DIVE_S * dt
		elif sv > 0.5: _m18_swim_acc += Skills.XP_SWIM_S * dt
	elif ground and hv > 0.5:
		_m18_fit_acc += (Skills.XP_SPRINT_M if hv > WALK + 0.6 else Skills.XP_WALK_M) * hv * dt
	_m18_skill_t += dt
	if _m18_skill_t >= 1.0:
		_m18_skill_t = 0.0
		if _m18_fit_acc > 0.0: add_skill_xp("fitness", _m18_fit_acc)
		if _m18_swim_acc > 0.0: add_skill_xp("swimming", _m18_swim_acc)
		_m18_fit_acc = 0.0
		_m18_swim_acc = 0.0

## Ground speed with the fitness bonus on a sprint (a broken leg cannot sprint at all).
func m18_ground_speed(sprint: bool) -> float:
	var spd := m17_ground_speed(sprint)
	if sprint and fx_fracture <= 0.0: spd *= Skills.sprint_mul(skill_level("fitness"))
	spd *= m19_slow()   # --- M19 hazards: urchin spines in the foot
	return spd

## Seconds a full breath lasts under water (30, 80 with an air tank) with the swimming bonus.
func m18_air_seconds() -> float:
	return (80.0 if count("air_tank") > 0 else 30.0) * Skills.air_mul(skill_level("swimming"))

## A weapon hit on a creature: hunting damage bonus, experience while it is alive.
func m18_weapon_hit(cid: int, dmg: float) -> void:
	var c: Variant = world.creatures.get(cid)
	if c != null and is_instance_valid(c) and str(c.mode) != "dead": add_skill_xp("hunting", Skills.XP_HIT)
	world.rq_hit.rpc_id(1, cid, dmg * Skills.damage_mul(skill_level("hunting")))

func m18_bite_mul() -> float:
	return Skills.bite_mul(skill_level("fishing"))

## A fish on the rod: experience, and how many fish it is (a double catch at high levels).
func m18_rod_catch() -> int:
	add_skill_xp("fishing", Skills.XP_ROD)
	return 2 if Skills.chance(Skills.double_catch(skill_level("fishing"))) else 1

## Cooked food restores more with the cooking skill (only what it restores: costs such as thirst stay as they are).
func _m18_meal_bonus(id: String, it: Dictionary) -> void:
	if not Skills.is_cooked(id): return
	var k := Skills.food_mul(skill_level("cooking")) - 1.0
	if k <= 0.0: return
	food = clampf(food + maxf(float(it.get("food", 0)), 0.0) * k, 0.0, 100.0)
	water = clampf(water + maxf(float(it.get("water", 0)), 0.0) * k, 0.0, 100.0)
	health = minf(health + maxf(float(it.get("hp", 0)), 0.0) * k, 100.0)

## A finished craft (hud._craft): kitchen recipes count for cooking, everything else for crafting, which may give
## one of the materials back.
func m18_on_crafted(r: Dictionary) -> void:
	if str(r.get("cat", "")) == "Кухня":
		add_skill_xp("cooking", Skills.recipe_cook_xp(r))
		return
	var cost: Dictionary = r.get("cost", {})
	add_skill_xp("crafting", Skills.craft_xp(cost))
	if not Skills.chance(Skills.refund_chance(skill_level("crafting"))): return
	var ks: Array = []
	for k in cost:
		if not str(k).begins_with("cup"): ks.append(str(k))
	if ks.is_empty(): return
	var back: String = ks[randi() % ks.size()]
	add_item(back, 1)
	if hud: hud.notify("Ремесло: материал сэкономлен — %s" % Items.item_name(back))

## A repair with the hammer: a plank, or none now and then for a skilled builder.
func m18_repair_cost() -> void:
	add_skill_xp("crafting", Skills.XP_REPAIR)
	if Skills.chance(Skills.free_repair(skill_level("crafting"))):
		if hud: hud.notify("Ремесло: починено без доски")
	else:
		remove_item("wood", 1)
# --- end M18 skills

# ================================================================== M19 hazards: stings, spines and venom (local player)
# --- M19 hazards
## The sea hazards' effects on the local player, kept with the M17 status effects (the HUD shows them with those,
## char_dict saves them in "fx", so they also live in the server's character storage): a jellyfish burn (rinse it
## with fresh water: a cup of it in hand, RMB), urchin spines (slower on foot and swimming, a wound may open while
## moving on them; the knife pulls them out: knife in hand, RMB) and lionfish venom (milder and shorter than a
## snake's: herbal tea or a bandage). Touches are checked on the player's own peer (world.m19_jelly_touch,
## world.m19_urchin_touch) while world.m19_live; the server reports a lionfish sting and a clam snapping shut.
const M19_JELLY_TIME := 60.0
const M19_JELLY_DPS := 0.15
const M19_SPINES_TIME := 600.0     # s: the spines work themselves out on their own after this
const M19_SPINES_SLOW := 0.72
const M19_SPINES_BLEED := 0.06     # chance per 10 s of moving on them that a wound opens
const M19_LION_TIME := 35.0
const M19_LION_DPS := 0.35
const M19_TOUCH_CD := 2.5          # s between two touch stings
const M19_MSG := {
	"jelly": ["Ожог медузы! Промойте кожу пресной водой: кружка пресной воды в руке, ПКМ", "Ожог медузы прошёл"],
	"spines": ["Вы укололись об иглы морского ежа! Вытащите их ножом: нож в руке, ПКМ", "Иглы ежа вышли"],
	"lion": ["Яд крылатки! Выпейте травяной отвар или перевяжитесь бинтом", "Яд крылатки выведен"],
}
var fx_jelly := 0.0          # seconds of jellyfish burn left
var fx_spines := 0.0         # seconds until urchin spines work themselves out (0 = none)
var fx_lion := 0.0           # seconds of lionfish venom left
var m19_sting_n := 0         # stings so far (the HUD flashes on a new one; tests)
var _m19_touch_cd := 0.0
var _m19_probe := 0.0
var _m19_spine_acc := 0.0
var _m19_shown := {}

## A hazard got the player: "jelly", "urchin", "lion" (stings, start their effect) or "clam" (a pinch).
func m19_hazard(kind: String) -> void:
	if dead: return
	match kind:
		"jelly":
			fx_jelly = maxf(fx_jelly, M19_JELLY_TIME)
			_m19_touch_cd = M19_TOUCH_CD
			m19_sting_n += 1
			hurt(4.0, "Медуза")
		"urchin":
			fx_spines = maxf(fx_spines, M19_SPINES_TIME)
			_m19_touch_cd = M19_TOUCH_CD
			m19_sting_n += 1
			velocity = Vector3(-velocity.x * 0.5, maxf(velocity.y, 0.0) + 1.8, -velocity.z * 0.5)   # a jerk back off the spines
			hurt(5.0, "Морской ёж")
			if not dead and _m17_roll() < 0.2: m17_start("bleed")
		"lion":
			fx_lion = maxf(fx_lion, M19_LION_TIME)
			m19_sting_n += 1
			hurt(6.0, "Крылатка")
		"clam":
			hurt(3.0, "Тридакна")
	_m19_notify_changes()

## One step (from _survival; tests call it with a big dt): the effects run down and hurt, then the touch checks.
func m19_hazard_tick(dt: float) -> void:
	if fx_jelly > 0.0:
		fx_jelly = maxf(fx_jelly - dt, 0.0)
		hurt(dt * M19_JELLY_DPS, "Ожог медузы")
	if fx_lion > 0.0:
		fx_lion = maxf(fx_lion - dt, 0.0)
		hurt(dt * M19_LION_DPS, "Яд крылатки")
	if fx_spines > 0.0:
		fx_spines = maxf(fx_spines - dt, 0.0)
		if Vector2(velocity.x, velocity.z).length() > 1.0:
			_m19_spine_acc += dt
			while _m19_spine_acc >= 10.0:
				_m19_spine_acc -= 10.0
				if _m17_roll() < M19_SPINES_BLEED: m17_start("bleed")
	if dead: return
	_m19_touch_cd -= dt
	_m19_probe -= dt
	if _m19_probe <= 0.0:
		_m19_probe = 0.1
		if _m19_touch_cd <= 0.0 and is_local and world != null and world.m19_live: _m19_touch_check()
	_m19_notify_changes()

## In the water: the tentacles of a jellyfish, the spines of an urchin under the feet.
func _m19_touch_check() -> void:
	var fp := global_position
	if fp.y > Waves.height(fp.x, fp.z, Game.now()) - 0.12: return   # feet out of the water
	if int(world.m19_jelly_touch(fp)) > 0: m19_hazard("jelly")
	elif str(world.m19_urchin_touch(fp)) != "": m19_hazard("urchin")

func _m19_effects(out: Array) -> void:
	if fx_jelly > 0.0: out.append("jelly")
	if fx_spines > 0.0: out.append("spines")
	if fx_lion > 0.0: out.append("lion")

func _m19_on(id: String) -> bool:
	match id:
		"jelly": return fx_jelly > 0.0
		"spines": return fx_spines > 0.0
		"lion": return fx_lion > 0.0
	return false

func _m19_notify_changes() -> void:
	if dead: return
	for id in M19_MSG:
		var on := _m19_on(id)
		if on != bool(_m19_shown.get(id, false)):
			_m19_shown[id] = on
			if hud: hud.notify(M19_MSG[id][0 if on else 1])

func m19_blocks_regen() -> bool:
	return fx_jelly > 0.0 or fx_lion > 0.0

func m19_slow() -> float:
	return M19_SPINES_SLOW if fx_spines > 0.0 else 1.0

# ------------------------------------------------------------------ cures
func _m19_cured(id: String, msg: String) -> void:
	_m19_shown[id] = false
	if hud: hud.notify(msg)

func _m19_on_eat(it: Dictionary) -> void:
	if it.get("cure", false) and fx_lion > 0.0:
		fx_lion = 0.0
		_m19_cured("lion", "Яд крылатки выведен")

func _m19_bandaged() -> void:
	if fx_lion > 0.0:
		fx_lion = 0.0
		_m19_cured("lion", "Яд крылатки выведен")

## RMB: rinse a jellyfish burn with the cup of fresh water in hand, pull urchin spines out with the knife in hand.
func _m19_secondary() -> bool:
	if held == "cup_fresh" and fx_jelly > 0.0: return m19_rinse()
	if held == "knife" and fx_spines > 0.0: return m19_pull_spines()
	return false

## Fresh water on the burn: the cup is emptied (salt water would only make it worse).
func m19_rinse() -> bool:
	if fx_jelly <= 0.0: return false
	var s = inv[sel]
	if s != null and s["id"] == "cup_fresh":
		if int(s["n"]) > 1:
			s["n"] = int(s["n"]) - 1
			add_item("cup", 1)
		else:
			inv[sel] = {"id": "cup", "n": 1}
	elif count("cup_fresh") > 0:
		remove_item("cup_fresh", 1)
		add_item("cup", 1)
	else:
		return false
	fx_jelly = 0.0
	_fp_action("use", 0.8)
	Game.sfx("step_water", null, -10.0, 0.1)
	_on_inv_changed()
	_m19_cured("jelly", "Ожог промыт пресной водой, боль стихает")
	return true

## The knife digs the spines out (a little blood).
func m19_pull_spines() -> bool:
	if fx_spines <= 0.0 or count("knife") <= 0: return false
	fx_spines = 0.0
	_m19_spine_acc = 0.0
	_fp_action("use", 0.8)
	hurt(1.0, "Морской ёж")
	_m19_cured("spines", "Иглы ежа вытащены ножом")
	return true

# ------------------------------------------------------------------ interaction
## E on an urchin: the knife or a spear cuts it loose (roe), a bare hand grabs the spines.
func _m19_urchin_e() -> void:
	var rid: String = str(_target["id"])
	if held == "knife" or held.begins_with("spear"):
		_fp_action("slash" if held == "knife" else "thrust", 0.45)
		world.rq_harvest.rpc_id(1, rid, held)
	else:
		_fp_action("pick", 0.45)
		m19_hazard("urchin")

## A knife or a fist on a lionfish or a jellyfish means touching it (a spear, an axe or an arrow keeps it away).
func _m19_melee(cid: int) -> void:
	if held.begins_with("spear") or held.begins_with("axe") or held == "pickaxe": return
	var c: Variant = world.creatures.get(cid)
	if c == null or not is_instance_valid(c) or str(c.mode) == "dead": return
	if str(c.kind) == "lionfish": m19_hazard("lion")
	elif str(c.kind) == "jellyfish": m19_hazard("jelly")

func _m19_update_target() -> void:
	var tt := str(_target.get("type", ""))
	var spear := held.begins_with("spear")
	if tt == "res" and str(_target.get("kind", "")) == "urchin":
		_hint("E — срезать ежа: внутри съедобная икра" if held == "knife" or spear else "Морской ёж: голыми руками не трогать, нужен нож или копьё")
	elif tt == "m19_clam":
		var ci := int(_target["id"])
		var t := Game.now()
		if world.m19_clam_open(ci, t) >= 0.5:
			_hint("E — сунуть руку в раковину (створки дрожат: опасно!)" if world.m19_clam_late(ci, t) else "E — заглянуть в раковину тридакны: бывает жемчуг")
		else:
			_hint("Тридакна закрыта: подождите, пока створки раскроются")
	elif tt == "creature":
		var c: Variant = world.creatures.get(_target["id"])
		if c != null and is_instance_valid(c) and str(c.mode) != "dead":
			if str(c.kind) == "lionfish": _hint("ЛКМ — бить копьём, держась подальше от шипов" if spear else "Крылатка: шипы ядовиты! Бейте копьём или из лука")
			elif str(c.kind) == "jellyfish": _hint("ЛКМ — пронзить медузу копьём" if spear else "Медуза: не касайтесь щупалец")
	elif _target.is_empty():
		if held == "cup_fresh" and fx_jelly > 0.0: _hint("ЛКМ — выпить, ПКМ — промыть ожог медузы")
		elif held == "knife" and fx_spines > 0.0: _hint("ПКМ — вытащить иглы ежа ножом")

# ------------------------------------------------------------------ save / respawn
func m19_fx_dict() -> Dictionary:
	return {"jelly": fx_jelly, "spines": fx_spines, "lion": fx_lion}

## Old saves (no keys) load with none of them; restored silently (the HUD shows them).
func m19_apply_fx(fx: Variant) -> void:
	var d: Dictionary = fx if fx is Dictionary else {}
	fx_jelly = clampf(float(d.get("jelly", 0.0)), 0.0, M19_JELLY_TIME)
	fx_spines = clampf(float(d.get("spines", 0.0)), 0.0, M19_SPINES_TIME)
	fx_lion = clampf(float(d.get("lion", 0.0)), 0.0, M19_LION_TIME)
	_m19_shown = {"jelly": fx_jelly > 0.0, "spines": fx_spines > 0.0, "lion": fx_lion > 0.0}

func _m19_reset() -> void:
	fx_jelly = 0.0; fx_spines = 0.0; fx_lion = 0.0
	_m19_shown = {}
	_m19_touch_cd = 0.0
	_m19_spine_acc = 0.0
# --- end M19 hazards

# ================================================================== M19 spyglass: Подзорная труба (local player)
# --- M19 spyglass
## Hold RMB with the spyglass in hand (standing, treading water at the surface, at the helm or seated in a canoe, where
## the paddle rests while it is up): the hand brings it up to the eye, the view closes into the round eyepiece (the HUD
## mask, hud.gd "# --- M19 spyglass") and the camera zooms smoothly from the FOV setting to M19S_FOV; the mouse turns
## slower in proportion and the view sways a little with the hand. Resting the view M19S_DWELL s on an island within
## M19S_RANGE that is not on the chart yet marks it discovered: the same per-player discovered[str(idx)] the map reads
## (saved with the character, uploaded to the server); a wreck ("w<i>", within the distance it is drawn at) and the
## lighthouse (it is charted with its island) the same. Remote copies see it through net flag 32 ("# --- M19 poses").
const M19S_FOV := 14.0
const M19S_RANGE := 1200.0
const M19S_WRECK_RANGE := 600.0   # wrecks are drawn up to 600 m away
const M19S_DWELL := 1.5
const M19S_UP := 0.55             # s: hand up, eyepiece at the eye, zoomed all the way in
const M19S_DOWN := 0.35           # s: back down
## First-person hand at the eye (camera space): palm position, tool direction (the spyglass, objective ahead), forearm.
const M19S_EYE := [Vector3(0.035, -0.06, -0.27), Vector3(0.0, 0.05, -1.0), Vector3(0.35, -0.8, 0.5)]
const M19S_NEAR := Vector3(0.012, -0.022, -0.2)   # the last bit: right up to the eye as the mask closes
var m19s_force = null             # tests: true / false instead of the RMB
var m19s_hold := -1.0             # renders: hold the raise timeline at this value (-1: off)
var m19s_s := 0.0                 # 0 lowered .. 1 at the eye, zoomed in (timeline of m19s_hand / m19s_mask / m19s_zoom)
var m19s_key := ""                # what the view rests on: "i<idx>" island, "w<i>" wreck, "lh" the lighthouse
var m19s_t := 0.0                 # for how long
var m19s_info := ""               # caption under the eyepiece (HUD)
var m19s_prog := -1.0             # 0..1 while charting something new (HUD arc); -1: nothing to chart
var m19s_found := 0               # things charted through the spyglass (tests)
var _m19s_info_t := 0.0
var _m19s_fov_on := false
var _m19s_flag := false
var _m19s_sway := Vector2.ZERO    # view sway (yaw, pitch), rad

static func _m19s_ss(a: float, b: float, x: float) -> float:
	var t := clampf((x - a) / (b - a), 0.0, 1.0)
	return t * t * (3.0 - 2.0 * t)

## The timeline: the hand comes up first, the eyepiece mask closes in, then the zoom.
func m19s_hand() -> float:
	return _m19s_ss(0.0, 0.5, m19s_s)

func m19s_mask() -> float:
	return _m19s_ss(0.3, 0.62, m19s_s)

func m19s_zoom() -> float:
	return _m19s_ss(0.45, 1.0, m19s_s)

func m19s_flags() -> int:
	return 32 if m19s_s > 0.5 else 0

## Mouse look slows down with the zoom (the same turn on screen at any FOV).
func m19s_sens() -> float:
	if m19s_s <= 0.0 or cam == null: return 1.0
	return clampf(cam.fov / maxf(Game.fov, 1.0), 0.05, 1.0)

func m19s_wanted() -> bool:
	if held != "spyglass" or dead or asleep or cam == null: return false
	if m19s_force != null: return bool(m19s_force)
	if under or (hud != null and hud.is_menu_open()): return false
	return Input.mouse_mode == Input.MOUSE_MODE_CAPTURED and Input.is_mouse_button_pressed(MOUSE_BUTTON_RIGHT)

## Per frame (local, after the other first-person layers): raise / lower, FOV, sway, hands, discovery, net flag.
func _m19s_tick(dt: float) -> void:
	if cam == null or dt <= 0.0: return
	var want := m19s_wanted()
	var was := m19s_s
	m19s_s = move_toward(m19s_s, 1.0 if want else 0.0, dt / (M19S_UP if want else M19S_DOWN))
	if m19s_hold >= 0.0: m19s_s = m19s_hold
	var z := m19s_zoom()
	if m19s_s > 0.0:
		cam.fov = lerpf(Game.fov, M19S_FOV, z)
		_m19s_fov_on = true
		# the hand is never quite still: a slow breathing drift and a faint tremor, more on the move
		var t := _fp_t
		var k := deg_to_rad(0.08) * z * (1.0 + 1.5 * clampf(_fp_move + _fp_swim * 0.6, 0.0, 1.0))
		_m19s_sway = Vector2(sin(t * 0.83) * 0.7 + sin(t * 2.9 + 1.3) * 0.22, sin(t * 1.21 + 0.4) * 0.55 + cos(t * 3.7) * 0.18) * k
		cam.rotation.y = _m19s_sway.x
		cam.rotation.x = pitch + _m19s_sway.y
		_m19s_hands()
		# through the glass the distance haze thins (world.gd sets the fog afresh every frame before this runs)
		if z > 0.0 and not under and world != null and world.env != null:
			world.env.fog_density *= lerpf(1.0, 0.62, z)
			world.env.fog_depth_end *= lerpf(1.0, 1.6, z)
	elif _m19s_fov_on:
		_m19s_fov_on = false
		cam.fov = Game.fov
		cam.rotation.y = 0.0
		cam.rotation.x = pitch
		_m19s_sway = Vector2.ZERO
	if was > 0.0 and m19s_s <= 0.0:   # lowered: the hand and the item as the base layers left them
		if fp_arm: fp_arm.visible = true
		if view_item != null and is_instance_valid(view_item): view_item.visible = m18_seat_sid == 0
	var flag := m19s_s > 0.5
	if flag != _m19s_flag:
		_m19s_flag = flag
		_send_state(true)
	if z > 0.9: _m19s_look(dt)
	else:
		m19s_key = ""; m19s_t = 0.0; m19s_prog = -1.0
	if _m19s_info_t > 0.0: _m19s_info_t -= dt
	elif m19s_prog < 0.0 and m19s_key == "": m19s_info = ""
	if m19s_mask() > 0.3: _hint("")

## First person: the spyglass comes up to the eye over the base hand pose; once the mask has closed the hand is hidden
## (the narrow FOV would blow it up across the view). Seated in a canoe the paddle rests meanwhile.
func _m19s_hands() -> void:
	if view_holder == null: return
	var h := m19s_hand()
	var cur := view_holder.transform
	var cq := cur.basis.orthonormalized().get_rotation_quaternion()
	var tq := cq.slerp(_fp_quat(M19S_EYE[1], M19S_EYE[2]), h)
	var pos: Vector3 = (M19S_EYE[0] as Vector3).lerp(M19S_NEAR, _m19s_ss(0.5, 0.75, m19s_s))
	view_holder.transform = Transform3D(Basis(tq) * Basis.from_scale(Vector3.ONE * FP_SCALE), cur.origin.lerp(pos, h))
	var show := m19s_s < 0.7
	if view_item != null and is_instance_valid(view_item): view_item.visible = show
	if fp_arm: fp_arm.visible = show
	if m18_seat_sid != 0:
		if _m18_pdl != null: _m18_pdl.visible = false
		if _fp_lh != null: _fp_lh.visible = false

## What the eyepiece rests on (the nearest of the islands, wrecks and the lighthouse inside its angular size) and
## charting it once the view has stayed there long enough.
func _m19s_look(dt: float) -> void:
	var o := cam.global_position
	var f := -cam.global_transform.basis.z
	# every target inside its own cone: [key, chart key, label, how far off its centre (0 centre .. 1 its edge)];
	# the one most centred wins, and the one already being watched keeps it while it stays in view
	var cands := []
	for isl in world.islands:
		var c: Vector3 = isl.position + Vector3(0.0, maxf(float(isl.peak) * 0.35, 1.0), 0.0)
		var to := c - o
		var d := to.length()
		if d > M19S_RANGE + float(isl.radius) or d < 1.0: continue
		var lim := atan2(float(isl.radius) * 0.9 + 4.0, d) + deg_to_rad(0.5)
		var a := f.angle_to(to)
		if a <= lim: cands.append(["i%d" % isl.idx, str(isl.idx), _m19s_biome(str(isl.biome)), a / lim])
	for wi in world.wrecks.size():
		var wn: Node3D = world.wrecks[wi]["node"]
		if wn == null or not is_instance_valid(wn): continue
		var to := wn.global_position + Vector3(0.0, 1.0, 0.0) - o
		var d := to.length()
		if d > M19S_WRECK_RANGE or d < 1.0: continue
		var lim := atan2(9.0, d) + deg_to_rad(0.5)
		var a := f.angle_to(to)
		if a <= lim: cands.append(["w%d" % wi, "w%d" % wi, "затонувший корабль", a / lim * 0.8])
	if world.lighthouse != null and is_instance_valid(world.lighthouse) and world.lighthouse_island >= 0:
		var to: Vector3 = world.lighthouse.global_position + Vector3(0.0, 7.0, 0.0) - o
		var d := to.length()
		var lim := atan2(6.0, d) + deg_to_rad(0.5)
		var a := f.angle_to(to)
		# the tower stands on its island: on the tower it wins over the island
		if d <= M19S_RANGE and d > 1.0 and a <= lim: cands.append(["lh", str(world.lighthouse_island), "маяк", a / lim * 0.5])
	var best := ""
	var disc := ""
	var label := ""
	var score := 9.0
	for cd in cands:
		var sc: float = cd[3]
		if cd[0] == m19s_key: sc -= 1.0   # hold on to the one being watched
		# --- M19 review: anything not on the chart yet wins over what is (a wreck right in front of its charted island)
		if discovered.has(str(cd[1])): sc += 3.0
		if sc < score:
			score = sc; best = cd[0]; disc = cd[1]; label = cd[2]
	if best != m19s_key:
		m19s_key = best
		m19s_t = 0.0
	if best == "":
		m19s_prog = -1.0
		return
	if discovered.has(disc):
		m19s_prog = -1.0
		if _m19s_info_t <= 0.0: m19s_info = "%s · уже на карте" % label
		return
	m19s_t += dt
	m19s_prog = clampf(m19s_t / M19S_DWELL, 0.0, 1.0)
	if _m19s_info_t <= 0.0: m19s_info = "Наблюдение…"
	if m19s_t >= M19S_DWELL:
		discovered[disc] = true
		if best.begins_with("w"): discovered["s" + disc] = true   # --- M19 review: on the chart, not reached (the wreck quest)
		m19s_found += 1
		m19s_prog = -1.0
		var msg := "Остров отмечен на карте: %s" % label
		if best == "lh": msg = "Маяк отмечен на карте"
		elif best.begins_with("w"): msg = "Затонувший корабль отмечен на карте"
		m19s_info = msg
		_m19s_info_t = 2.5
		if hud: hud.notify(msg)

## --- M19 UI: the seated canoe hint in the middle of the view, kept short: the keys, the speed only while moving, who
## steers when we only paddle along.
func _m19s_canoe_hint(s: Structure) -> String:
	var v: float = s.vel.length()
	var sp := ("   %.1f м/с" % v) if v > 0.3 else ""
	if s.controller == peer_id: return "W/S, A/D — грести · E — встать" + sp
	return "W/S — грести (правит %s) · E — встать%s" % [Game.player_label(s.controller), sp]

## The island's kind as the chart writes it (hud.gd M18_BIOME_RU).
const M19S_BIOME := {"beach": "пляж", "jungle": "джунгли", "rocky": "скалы", "volcanic": "вулкан", "mangrove": "мангры", "sandbar": "отмель"}
func _m19s_biome(b: String) -> String:
	return str(M19S_BIOME.get(b, b))
# --- end M19 spyglass

# ================================================================== M19 poses: remote players (puppets)
# --- M19 poses
## Remote copies only (nothing on the dedicated server; the local body keeps its simple shadow pose). Each arm of the
## player model is one rigid piece: on a puppet it becomes a two-bone skinned arm at runtime (shoulder and elbow, the
## weights blended over a few cm around the elbow), so a hand can reach a point with the elbow bent (_m19p_reach:
## two-bone IK with a pole, the forearm bending in the arm's front plane like a real elbow). Poses on top of the walk:
## seated in a canoe both hands hold the paddle shaft through the stroke (the M18 seat pose decides where the paddle
## goes, pulled in until both grips are within reach); swimming the body levels out about the chest and does
## breaststrokes with a flutter kick, and treads water (sculling hands, slow kicks) when still; looking through the
## spyglass (net flag 32) the spyglass is at the right eye, the right hand on the barrel by the eyepiece, the left one
## under its front; at a raft's helm behind the wheel, both hands on its rim; standing: the elbows a little bent, slow
## breathing.
const M19P_HAND := 0.62           # shoulder -> palm centre (where the hand item sits)
const M19P_ELBOW := 0.48          # the elbow at this fraction of it
const M19P_PIVOT := Vector3(0.0, 1.15, 0.0)   # swimming: the body levels out about the chest
## Breaststroke, right hand (model space: +Y = the head's way, -Z = the chest side), looping: [progress, palm].
const M19P_BREAST := [[0.0, Vector3(0.13, 2.02, -0.14)], [0.28, Vector3(0.42, 1.9, -0.2)], [0.46, Vector3(0.3, 1.55, -0.38)],
	[0.6, Vector3(0.08, 1.62, -0.34)], [0.8, Vector3(0.1, 1.9, -0.22)], [1.0, Vector3(0.13, 2.02, -0.14)]]
var _m19p_rig := {}               # arm node -> {"sk": Skeleton3D, "a": upper arm length, "b": forearm length}
var _m19p_done := false
var _m19p_t := 0.0
var _m19p_zoom := 0.0             # 0..1 blend into the spyglass pose
var _m19p_tilt := 0.0             # swimming: body tilt about the chest (rad)
var _m19p_ph := 0.0               # swim stroke phase (loops 0..1)
var _m19p_spy: MeshInstance3D     # the spyglass at the eye
var m19p_mode := ""               # pose this frame: stand, swim, seat, dead (tests)
var m19p_hold := -1.0             # renders: hold the swim stroke phase (-1: off)
var m19p_speed := -1.0            # renders / tests: swimming speed instead of the measured one (-1: off)
var _m19p_lift := 0.0             # swimming: raised this much when level (the head clears the water)
## At a raft's helm (Structure.controller is this peer): stands behind the wheel, both hands on the rim, the hands
## going round it as the raft turns. Helm model: the wheel's centre and rim (its side toward the helmsman, +Z).
const M19P_WHEEL := Vector3(0.0, 1.1, 0.36)
const M19P_WHEEL_R := 0.46
const M19P_HELM_STAND := 0.8      # the helmsman's feet: this far behind the helm piece's origin
var _m19p_helm: Array = []        # [Structure, helm piece key] this player steers
var _m19p_helm_t := 0.0
var _m19p_helm_on := false
var _m19p_hoff := Vector3.ZERO    # model offset toward the standing spot (only a nudge: within 1.8 m)
var _m19p_hyaw := 0.0
var _m19p_hturn := 0.0

## Turn both rigid arms into skinned two-bone arms (once). The hand item follows the forearm.
func _m19p_setup() -> void:
	if _m19p_done: return
	_m19p_done = true
	var a := M19P_HAND * M19P_ELBOW
	for n in ["arm_l", "arm_r"]:
		var arm := parts.get(n) as MeshInstance3D
		if arm == null or arm.mesh == null: continue
		var src: Mesh = arm.mesh
		var am := ArrayMesh.new()
		for si in src.get_surface_count():
			var arr := src.surface_get_arrays(si)
			var vs: PackedVector3Array = arr[Mesh.ARRAY_VERTEX]
			var bones := PackedInt32Array(); bones.resize(vs.size() * 4)
			var wts := PackedFloat32Array(); wts.resize(vs.size() * 4)
			for i in vs.size():
				var w := clampf((-vs[i].y - (a - 0.045)) / 0.09, 0.0, 1.0)
				w = w * w * (3.0 - 2.0 * w)
				bones[i * 4] = 0; bones[i * 4 + 1] = 1; bones[i * 4 + 2] = 0; bones[i * 4 + 3] = 0
				wts[i * 4] = 1.0 - w; wts[i * 4 + 1] = w; wts[i * 4 + 2] = 0.0; wts[i * 4 + 3] = 0.0
			arr[Mesh.ARRAY_BONES] = bones
			arr[Mesh.ARRAY_WEIGHTS] = wts
			am.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
			var mat: Material = arm.get_surface_override_material(si)
			if mat == null: mat = src.surface_get_material(si)
			am.surface_set_material(si, mat)
		var sk := Skeleton3D.new()
		sk.name = "M19Arm"
		sk.add_bone("upper")
		sk.add_bone("fore")
		sk.set_bone_parent(1, 0)
		sk.set_bone_rest(0, Transform3D())
		sk.set_bone_rest(1, Transform3D(Basis(), Vector3(0.0, -a, 0.0)))
		sk.reset_bone_poses()
		arm.add_child(sk)
		var mi := MeshInstance3D.new()
		mi.name = "M19ArmMesh"
		mi.mesh = am
		var skin := Skin.new()
		skin.add_bind(0, Transform3D())
		skin.add_bind(1, Transform3D(Basis(), Vector3(0.0, a, 0.0)))
		mi.skin = skin
		mi.custom_aabb = AABB(Vector3(-0.8, -0.8, -0.8), Vector3(1.6, 1.6, 1.6))
		sk.add_child(mi)
		mi.skeleton = NodePath("..")
		arm.mesh = null
		if hand_item != null and hand_item.get_parent() == arm:
			var ba := BoneAttachment3D.new()
			ba.name = "M19Hand"
			sk.add_child(ba)
			ba.bone_name = "fore"
			hand_item.reparent(ba, false)
			hand_item.position = Vector3(0.0, -(M19P_HAND - a), 0.05)
		_m19p_rig[arm] = {"sk": sk, "a": a, "b": M19P_HAND - a}

## Shortest-arc rotation taking direction a onto b.
static func _m19p_arc(a: Vector3, b: Vector3) -> Quaternion:
	a = a.normalized(); b = b.normalized()
	var d := a.dot(b)
	if d > 0.99999: return Quaternion.IDENTITY
	if d < -0.99999: return Quaternion(Vector3.RIGHT, PI)
	return Quaternion(a.cross(b).normalized(), acos(d))

## Two-bone reach in the model's space: the palm of `arm` to `target`, the elbow bending toward `pole`. Out of reach the
## arm points straight at it. Returns how far the palm stays from the target (m).
func _m19p_reach(arm: Node3D, target: Vector3, pole: Vector3) -> float:
	var rig: Dictionary = _m19p_rig.get(arm, {})
	var sh := arm.position
	var dv := target - sh
	var L := dv.length()
	if L < 0.001: return 0.0
	var e := dv / L
	if rig.is_empty():
		arm.quaternion = _m19p_arc(Vector3.DOWN, e)
		return absf(L - M19P_HAND)
	var a: float = rig["a"]
	var b: float = rig["b"]
	var lc := clampf(L, absf(a - b) + 0.04, a + b - 0.002)
	var ca := clampf((a * a + lc * lc - b * b) / (2.0 * a * lc), -1.0, 1.0)
	var p := pole - e * pole.dot(e)
	if p.length() < 0.001: p = e.cross(Vector3.RIGHT)
	p = p.normalized()
	var u1 := e * ca + p * sqrt(maxf(1.0 - ca * ca, 0.0))   # shoulder -> elbow
	var u2 := (sh + e * lc - (sh + u1 * a)).normalized()     # elbow -> palm
	# the upper arm's front (-Z) faces the way the forearm bends, so the elbow works like a hinge
	var bend := u2 - u1 * u2.dot(u1)
	if bend.length() < 0.01: bend = Vector3.FORWARD - u1 * Vector3.FORWARD.dot(u1)
	var zb := -bend.normalized()
	var yb := -u1
	var bas := Basis(yb.cross(zb), yb, zb).orthonormalized()
	arm.quaternion = bas.get_rotation_quaternion()
	var ul := bas.inverse() * u2
	(rig["sk"] as Skeleton3D).set_bone_pose_rotation(1, Quaternion(Vector3.RIGHT, atan2(-ul.z, -ul.y)))
	return maxf(L - lc, 0.0)

## The elbow alone (the walk pose turns the upper arm): flexed forward by `ang` rad.
func _m19p_elbow(arm: Node3D, ang: float) -> void:
	var rig: Dictionary = _m19p_rig.get(arm, {})
	if not rig.is_empty(): (rig["sk"] as Skeleton3D).set_bone_pose_rotation(1, Quaternion(Vector3.RIGHT, ang))

## The palm of an arm in the model's space (for blending a pose in from where the hand is).
func _m19p_palm(arm: Node3D) -> Vector3:
	var rig: Dictionary = _m19p_rig.get(arm, {})
	if rig.is_empty(): return arm.position + arm.quaternion * Vector3(0.0, -M19P_HAND, 0.0)
	var sk: Skeleton3D = rig["sk"]
	var fq := sk.get_bone_pose_rotation(1)
	var a: float = rig["a"]
	return arm.position + arm.quaternion * (Vector3(0.0, -a, 0.0) + fq * Vector3(0.0, -float(rig["b"]), 0.0))

## The model's right / left arm (it faces -Z: its right arm is the one on +X, whatever the part is called).
func _m19p_arms() -> Array:
	var ra: Node3D = parts["arm_l"] if parts["arm_l"].position.x > parts["arm_r"].position.x else parts["arm_r"]
	var la: Node3D = parts["arm_r"] if ra == parts["arm_l"] else parts["arm_l"]
	return [ra, la]

## Per frame on a remote copy, after the walk pose (_limbs) and the M18 seat pose.
func _m19p_puppet_pose(dt: float) -> void:
	if is_local or Game.dedicated or parts.is_empty() or parts.get("arm_r") == null or parts.get("arm_l") == null: return
	_m19p_setup()
	_m19p_t += dt
	var zoom := _remote_flags & 32 != 0 and not dead
	_m19p_zoom = move_toward(_m19p_zoom, 1.0 if zoom else 0.0, dt * 3.0)
	var mode := "stand"
	if dead: mode = "dead"
	elif _remote_flags & 8 != 0: mode = "seat"
	elif swimming: mode = "swim"
	elif _m19p_helm_find(dt): mode = "helm"
	m19p_mode = mode
	if mode == "swim": _m19p_swim(dt)
	else:
		_m19p_tilt = model.rotation.x
		_m19p_lift = 0.0
		if mode == "stand": _m19p_stand()
	# the body levels out about the chest (swimming), back up the same way
	model.position = Vector3.ZERO if mode == "dead" else M19P_PIVOT - Basis(Vector3.RIGHT, model.rotation.x) * M19P_PIVOT
	model.position.y += _m19p_lift
	if mode == "helm": _m19p_at_helm(dt)
	elif _m19p_helm_on:
		_m19p_helm_on = false
		_m19p_hoff = Vector3.ZERO
		if mode != "seat": model.rotation.y = 0.0
		if parts["head"]: parts["head"].rotation.y = 0.0
	if _m19p_zoom > 0.0 and mode != "dead": _m19p_spyglass(_m19p_zoom)
	elif _m19p_spy != null and _m19p_spy.visible:
		_m19p_spy.visible = false
		if hand_item and not _m18_posed: hand_item.visible = true
	_m21_puppet_action(dt, mode)   # --- M21 anim: remote eat / use / climb / aim / strike poses

# --- M21 anim: compact network action bits (64..512) and remote puppet action animations
const M21_F_EAT := 64
const M21_F_USE := 128
const M21_F_CLIMB := 256
const M21_F_AIM := 512
var m21p_action := ""   # active remote action name (autotests)
var _m21_climb_t := 0.0

func m21_action_flags() -> int:
	if dead or m18_seat_sid != 0: return 0
	var f := 0
	if _fp_act_t > 0.0:
		if _fp_act == "eat" or _fp_act == "drink": f |= M21_F_EAT
		elif _fp_act == "use" or _fp_act == "pick" or _fp_act == "place": f |= M21_F_USE
	if not swimming and (velocity.y > 0.8 and (is_on_wall() or is_on_floor())):
		f |= M21_F_CLIMB
	if _drawing or hook_state == "charging":
		f |= M21_F_AIM
	return f

func _m21_puppet_action(dt: float, mode: String) -> void:
	m21p_action = ""
	if mode != "stand" or _m19p_zoom > 0.05: return
	var arms := _m19p_arms()
	var ra: Node3D = arms[0]
	var la: Node3D = arms[1]
	var item_arm: Node3D = parts["arm_r"] if (parts.get("arm_r") != null and held != "") else ra
	var item_sgn := 1.0 if item_arm == ra else -1.0
	if _remote_flags & M21_F_EAT != 0:
		m21p_action = "eat"
		var bob := sin(_m19p_t * 9.0) * 0.035
		_m19p_reach(item_arm, Vector3(item_sgn * 0.05, 1.48 + bob, -0.22), Vector3(item_sgn * 0.9, -0.7, 0.35))
	elif _remote_flags & M21_F_USE != 0:
		m21p_action = "use"
		var wrap := sin(_m19p_t * 7.5) * 0.05
		_m19p_reach(ra, Vector3(0.08 + wrap, 1.18 + wrap * 0.4, -0.34), Vector3(0.9, -0.8, 0.35))
		_m19p_reach(la, Vector3(-0.08 - wrap, 1.18 - wrap * 0.4, -0.34), Vector3(-0.9, -0.8, 0.35))
	elif _remote_flags & M21_F_CLIMB != 0:
		m21p_action = "climb"
		_m21_climb_t += dt * 7.5
		var s := sin(_m21_climb_t)
		_m19p_reach(ra, Vector3(0.24, 1.62 + s * 0.22, -0.34), Vector3(0.7, -0.6, 0.4))
		_m19p_reach(la, Vector3(-0.24, 1.62 - s * 0.22, -0.34), Vector3(-0.7, -0.6, 0.4))
		if parts["leg_l"] and parts["leg_r"]:
			parts["leg_l"].rotation.x = 0.35 + s * 0.55
			parts["leg_r"].rotation.x = 0.35 - s * 0.55
	elif _remote_flags & M21_F_AIM != 0:
		m21p_action = "aim"
		_m19p_reach(la, Vector3(-0.04, 1.38, -0.58), Vector3(-0.8, -0.5, 0.3))
		_m19p_reach(ra, Vector3(0.14, 1.44, -0.20), Vector3(1.0, -0.2, 0.5))
	elif _swing_t > 0.0:
		m21p_action = "swing"
		var p := clampf((0.35 - _swing_t) / 0.35, 0.0, 1.0)
		var sw := sin(p * PI)
		_m19p_reach(item_arm, Vector3(item_sgn * (0.20 - p * 0.14), 1.62 - p * 0.52, -0.28 - sw * 0.26), Vector3(item_sgn * 0.9, -0.6, 0.4))
# --- end M21 anim

## Standing / walking: a slight bend in the elbows (more for the arm with the item: held in front), slow breathing.
func _m19p_stand() -> void:
	var arms := _m19p_arms()
	var br := sin(_m19p_t * 1.3)
	var still := 1.0 - clampf(_anim_speed / 2.0, 0.0, 1.0)
	for i in 2:
		var arm: Node3D = arms[i]
		var sgn := 1.0 if i == 0 else -1.0
		var item_arm: bool = arm == parts["arm_r"] and held != ""
		arm.rotation = Vector3(arm.rotation.x + br * 0.02 * still, 0.0, sgn * (0.07 + br * 0.012 * still))
		_m19p_elbow(arm, (0.9 if item_arm else 0.22) + br * 0.03 * still)
	if parts["torso"]: parts["torso"].rotation.x = br * 0.012 * still

## Swimming: level out and breaststroke on the move (the head up, looking ahead), tread water when still.
func _m19p_swim(dt: float) -> void:
	var mv := clampf(((_anim_speed if m19p_speed < 0.0 else m19p_speed) - 0.35) / 1.1, 0.0, 1.0)
	if _m19p_zoom > 0.0: mv = 0.0
	var tilt := lerpf(-0.16, -1.25 - clampf(pitch, -1.0, 1.0) * 0.5, mv)   # legs trailing a little low, the head up
	_m19p_tilt = lerpf(_m19p_tilt, tilt, 1.0 - exp(-dt * 3.0))
	model.rotation.x = _m19p_tilt
	_m19p_lift = 0.05 * clampf(-_m19p_tilt / 1.2, 0.0, 1.0)
	if parts["head"]: parts["head"].rotation.x = clampf(pitch - _m19p_tilt * 0.85, -0.6, 1.2)
	_m19p_ph = fposmod(_m19p_ph + dt / lerpf(2.4, 1.35, mv), 1.0)
	if m19p_hold >= 0.0: _m19p_ph = m19p_hold
	var ph := _m19p_ph
	var arms := _m19p_arms()
	# breaststroke track and treading circles, blended by speed
	var bs := _m19p_track(M19P_BREAST, ph)
	var a := ph * TAU
	var tr := Vector3(0.4 + sin(a) * 0.06, 1.12 + cos(a) * 0.03, -0.2 + cos(a) * 0.09)
	var pr := tr.lerp(bs, mv)
	_m19p_reach(arms[0], pr, Vector3(1.0, lerpf(-0.4, 0.3, mv), 0.6))
	_m19p_reach(arms[1], Vector3(-pr.x, pr.y, pr.z), Vector3(-1.0, lerpf(-0.4, 0.3, mv), 0.6))
	# legs: a flutter kick on the move, slow alternating kicks treading water
	var k := sin(ph * TAU * 2.0)
	var kt := sin(_m19p_t * 2.2)
	parts["leg_l"].rotation = Vector3(lerpf(0.2 + kt * 0.22, k * 0.3, mv), 0.0, lerpf(0.14, 0.05, mv))
	parts["leg_r"].rotation = Vector3(lerpf(0.2 - kt * 0.22, -k * 0.3, mv), 0.0, lerpf(-0.14, -0.05, mv))

## Does this player hold a raft's helm? (looked up twice a second)
func _m19p_helm_find(dt: float) -> bool:
	_m19p_helm_t -= dt
	if _m19p_helm_t <= 0.0 or (not _m19p_helm.is_empty() and not is_instance_valid(_m19p_helm[0])):
		_m19p_helm_t = 0.5
		_m19p_helm = []
		for st in world.structures.values():
			if not is_instance_valid(st) or st.controller != peer_id: continue
			for k in st.pieces:
				if st.pieces[k]["kind"] == "helm":
					_m19p_helm = [st, k]
					break
			if not _m19p_helm.is_empty(): break
	if _m19p_helm.is_empty(): return false
	var s: Structure = _m19p_helm[0]
	return s.controller == peer_id and s.pieces.has(_m19p_helm[1])

## At the helm: behind the wheel facing the way it steers (the head still looks where the player looks), legs
## straight, both hands on the rim a little above its middle; a turning raft swings them round it.
func _m19p_at_helm(dt: float) -> void:
	var s: Structure = _m19p_helm[0]
	var k: String = _m19p_helm[1]
	var xf: Transform3D = s.global_transform * s.piece_transform(k, int(s.pieces[k]["rot"]))
	if not _m19p_helm_on:
		_m19p_helm_on = true
		_m19p_hyaw = s.yaw
	var spot := global_transform.affine_inverse() * (xf * Vector3(0.0, 0.0, M19P_HELM_STAND))
	spot.y = 0.0
	if spot.length() > 1.8: spot = Vector3.ZERO
	_m19p_hoff = _m19p_hoff.lerp(spot, 1.0 - exp(-dt * 6.0)) if dt > 0.0 else spot
	model.position += _m19p_hoff
	var fw := xf.basis * Vector3.FORWARD
	model.rotation.y = wrapf(atan2(-fw.x, -fw.z) - rotation.y, -PI, PI)
	if parts["head"]: parts["head"].rotation.y = clampf(-model.rotation.y, -1.1, 1.1)
	var yr := wrapf(s.yaw - _m19p_hyaw, -PI, PI) / maxf(dt, 0.001)
	_m19p_hyaw = s.yaw
	_m19p_hturn = lerpf(_m19p_hturn, clampf(-yr * 2.0, -0.35, 0.35), 1.0 - exp(-dt * 3.0))
	parts["leg_l"].rotation = Vector3(0.0, 0.0, 0.04)
	parts["leg_r"].rotation = Vector3(0.0, 0.0, -0.04)
	var arms := _m19p_arms()
	for i in 2:
		var sg := 1.0 if i == 0 else -1.0
		var ang := sg * 1.1 + _m19p_hturn + sin(_m19p_t * 0.7) * 0.03
		var g := xf * (M19P_WHEEL + Vector3(sin(ang) * M19P_WHEEL_R, cos(ang) * M19P_WHEEL_R, 0.0))
		_m19p_reach(arms[i], model.to_local(g), Vector3(sg, -0.9, 0.3))

## The helm grips in the model's space (tests).
func m19p_helm_grips() -> Array:
	if _m19p_helm.is_empty() or not is_instance_valid(_m19p_helm[0]): return []
	var s: Structure = _m19p_helm[0]
	var k: String = _m19p_helm[1]
	var xf: Transform3D = s.global_transform * s.piece_transform(k, int(s.pieces[k]["rot"]))
	var out := []
	for i in 2:
		var ang := (1.0 if i == 0 else -1.0) * 1.1 + _m19p_hturn + sin(_m19p_t * 0.7) * 0.03
		out.append(model.to_local(xf * (M19P_WHEEL + Vector3(sin(ang) * M19P_WHEEL_R, cos(ang) * M19P_WHEEL_R, 0.0))))
	return out

static func _m19p_track(keys: Array, p: float) -> Vector3:
	for i in range(1, keys.size()):
		var k1: Array = keys[i]
		if p <= float(k1[0]) or i == keys.size() - 1:
			var k0: Array = keys[i - 1]
			var x := clampf((p - float(k0[0])) / maxf(float(k1[0]) - float(k0[0]), 0.0001), 0.0, 1.0)
			return (k0[1] as Vector3).lerp(k1[1], x * x * (3.0 - 2.0 * x))
	return keys[0][1]

## The eye the spyglass goes to, in the head's space (its front, at the height of the first-person camera).
func _m19p_eye() -> Vector3:
	var head := parts["head"] as MeshInstance3D
	var fz := -0.1
	if head != null and head.mesh != null: fz = head.mesh.get_aabb().position.z
	return Vector3(0.032, FP_CAM_Y - (head.position.y if head else 1.5), fz + 0.012)

## Looking through the spyglass: held at the right eye, the right hand on the barrel by the eyepiece, the left one
## under its front; blended in from wherever the hands are by k.
func _m19p_spyglass(k: float) -> void:
	var head := parts["head"] as Node3D
	if head == null: return
	if _m19p_spy == null:
		_m19p_spy = MeshInstance3D.new()
		_m19p_spy.name = "M19Spyglass"
		_m19p_spy.mesh = Game.model_mesh("spyglass")
		head.add_child(_m19p_spy)
	_m19p_spy.visible = k > 0.55
	_m19p_spy.position = _m19p_eye() - Vector3(0.0, 0.0, 0.14)   # the eyepiece end (model +Z 0.13) just at the eye
	_m19p_spy.rotation = Vector3.ZERO
	if hand_item: hand_item.visible = k <= 0.55 and not _m18_posed
	var arms := _m19p_arms()
	var gr := model.to_local(_m19p_spy.to_global(Vector3(0.0, -0.035, -0.06)))
	var gl := model.to_local(_m19p_spy.to_global(Vector3(0.0, -0.04, -0.17)))
	var x := k * k * (3.0 - 2.0 * k)
	_m19p_reach(arms[0], _m19p_palm(arms[0]).lerp(gr, x), Vector3(0.8, -1.0, 0.25))
	_m19p_reach(arms[1], _m19p_palm(arms[1]).lerp(gl, x), Vector3(-0.5, -1.0, 0.1))

## --- M19 poses: the end of _m18_body_pose on a remote copy: both hands on the shaft (the top one just under the
## T-grip, the other 0.47 m lower), the paddle pulled toward the body until both grips are within reach. While the
## spyglass is up the paddle lies across the lap instead.
func _m19p_paddle(bt: Basis, tp: Vector3, u: Vector3, swap: float, eye: Vector3) -> void:
	if _m19p_rig.is_empty() or _m18_tp_pdl == null: return
	var arms := _m19p_arms()
	var ra: Node3D = arms[0]
	var la: Node3D = arms[1]
	if _m19p_zoom > 0.5:
		var rest: Array = M18_REST
		tp = (rest[0] as Vector3) + Vector3(-0.1, -0.36, 0.2)
		u = Vector3(1.0, 0.12, 0.0).normalized()
	var sw := smoothstep(0.3, 0.7, swap)   # changing sides the hands pass each other quickly, mid-recovery
	var d_r := lerpf(0.05, 0.52, sw)
	var d_l := lerpf(0.52, 0.05, sw)
	var reach := M19P_HAND - 0.03
	var off := Vector3.ZERO
	for it in 8:
		var er := eye + tp + off - u * d_r - ra.position
		var el := eye + tp + off - u * d_l - la.position
		var fix := Vector3.ZERO
		if er.length() > reach: fix -= er.normalized() * (er.length() - reach)
		if el.length() > reach: fix -= el.normalized() * (el.length() - reach)
		if fix.length() < 0.002: break
		off += fix * 0.7
	var uw := bt * u
	var w0 := bt * Vector3.RIGHT
	var wx := (w0 - uw * w0.dot(uw)).normalized()
	var mz := -uw
	_m18_tp_pdl.transform = Transform3D(Basis(wx, mz.cross(wx), mz), eye + bt * (tp + off) - uw * M18_PDL_GRIP)
	if _m19p_zoom > 0.5: return
	_m19p_reach(ra, eye + tp + off - u * d_r, Vector3(0.6, -0.8, 0.35))
	_m19p_reach(la, eye + tp + off - u * d_l, Vector3(-0.6, -0.8, 0.35))
# --- end M19 poses

# ================================================================== M22 fauna & farm
# --- M22 fauna & farm
var _m22_spoil_acc := 0.0

## Advance food spoilage across inventory slots (ticked every 5 s; tests may call with large dt directly).
func m22_spoil_tick(dt: float, force := false) -> int:
	if dead: return 0
	var step := dt
	if not force:
		_m22_spoil_acc += dt
		if _m22_spoil_acc < 5.0: return 0
		step = _m22_spoil_acc
		_m22_spoil_acc = 0.0
	var spoiled_n := 0
	var dirty := false
	for i in inv.size():
		var s = inv[i]
		if s == null: continue
		var id: String = str(s["id"])
		var dur := Items.spoil_duration(id)
		if dur <= 0.0: continue
		var sp := float(s.get("spoil", 0.0)) + step / dur
		if sp >= 1.0:
			inv[i] = {"id": "spoiled_food", "n": int(s["n"])}
			spoiled_n += int(s["n"])
			dirty = true
		else:
			s["spoil"] = sp
	if dirty:
		_on_inv_changed()
		if hud: hud.notify("Часть еды испортилась — солите, вяльте или коптите запасы")
	return spoiled_n

func _m22_goat_hint(cid: int) -> String:
	var c: Creature = world.creatures.get(cid)
	if c == null or c.kind != "goat" or c.mode == "dead": return ""
	if c.m22_is_tamed():
		if c.m22_can_milk(): return "E — подоить приручённую козу (козье молоко)"
		var left := maxi(1, int(ceil(c.m22_milk_t - Game.now())))
		return "Приручённая коза (дойка через %d с)" % left
	if count("berries") > 0 or count("leaves") > 0:
		return "E — покормить козу (%d/3: ягоды или листья)" % c.m22_tame
	return "Дикая коза (возьмите ягоды или листья, чтобы приручить)"

func _m22_interact_creature(cid: int) -> void:
	var c: Creature = world.creatures.get(cid)
	if c == null or c.kind != "goat" or c.mode == "dead": return
	if c.m22_is_tamed():
		if c.m22_can_milk():
			_fp_action("use", 0.55)
			world.rq_m22_goat.rpc_id(1, cid, "milk")
		elif hud:
			hud.notify("Коза ещё не готова к дойке")
		return
	var feed := ""
	if held in ["berries", "leaves"] and count(held) > 0: feed = held
	elif count("berries") > 0: feed = "berries"
	elif count("leaves") > 0: feed = "leaves"
	if feed == "":
		if hud: hud.notify("Нужны ягоды или пальмовые листья, чтобы покормить козу")
		return
	remove_item(feed, 1)
	_fp_action("use", 0.45)
	world.rq_m22_goat.rpc_id(1, cid, "feed")
	if hud and c.m22_tame + 1 < 3:
		hud.notify("Коза приняла угощение (%d/3)" % (c.m22_tame + 1))

## Water a growing crop_plot using fresh water (returns empty cup) or an open coconut.
func m22_water_crop(sid: int, k: String) -> bool:
	if count("cup_fresh") > 0:
		remove_item("cup_fresh", 1)
		add_item("cup", 1)
	elif count("coconut_open") > 0:
		remove_item("coconut_open", 1)
	else:
		if hud: hud.notify("Нужна пресная вода или вскрытый кокос для полива")
		return false
	_fp_action("use", 0.5)
	world.rq_interact.rpc_id(1, sid, k, "water_crop", null)
	if hud: hud.notify("Грядка полита! Урожай растёт вдвое быстрее")
	return true
# --- end M22 fauna & farm

# --- M23 biomes: use freshwater spring (fill empty cup or drink directly)
func m23_use_spring(sid_i: int) -> bool:
	if count("cup") > 0:
		remove_item("cup", 1)
		_fp_action("use", 0.5)
		world.rq_m23_spring.rpc_id(1, sid_i, true)
		if hud: hud.notify("Набрана кружка пресной родниковой воды")
		return true
	_fp_action("drink", 0.7)
	Game.sfx("drink_gulp", null, -10.0, 0.04)
	water = clampf(water + 35.0, 0.0, 100.0)
	if hud: hud.notify("Вы напились прохладной родниковой воды (+35)")
	return true
# --- end M23 biomes

# ================================================================== M24 base comfort & painting
# --- M24 base comfort
const M24_COMFORT_KINDS := ["wood_table", "wood_chair", "storage_shelf", "canopy", "wall_lamp", "bed", "trophy_mount"]
var _m24_chair_cd := 0.0
var _m24_comfort_acc := 0.0
var m24_comfort := 0      # number of nearby unique comfort pieces (tested & applied every 1 s)
var m24_under_canopy := false

func m24_paint_target() -> bool:
	if _target.get("type", "") != "piece":
		if hud: hud.notify("Наведите кисть на любую постройку")
		return false
	var s: Structure = _target["s"]
	var k: String = _target["key"]
	var pc: Dictionary = s.pieces.get(k, {})
	if pc.is_empty(): return false
	var next_c: int = (int(pc["data"].get("paint", 0)) + 1) % Structure.M24_PAINTS.size()
	_cooldown = 0.35
	_fp_action("use", 0.35)
	world.rq_m24_paint.rpc_id(1, s.sid, k, next_c)
	if hud: hud.notify("Покрашено: %s" % Structure.M24_PAINT_NAMES[next_c])
	return true

func m24_comfort_level() -> int:
	var seen := {}
	m24_under_canopy = false
	for s in world.structures.values():
		if not is_instance_valid(s): continue
		if s.global_position.distance_squared_to(global_position) > 900.0: continue
		for k in s.pieces:
			var kd: String = str(s.pieces[k]["kind"])
			if not (kd in M24_COMFORT_KINDS): continue
			var wp: Vector3 = s.nearest_cell_world(k)
			var d: float = wp.distance_to(global_position)
			if d < 8.5:
				seen[kd] = true
				if kd == "canopy" and d < 3.2: m24_under_canopy = true
	m24_comfort = seen.size()
	return m24_comfort

func _m24_comfort_tick(dt: float) -> void:
	_m24_comfort_acc += dt
	if _m24_comfort_acc >= 1.0:
		_m24_comfort_acc = 0.0
		m24_comfort_level()
	if m24_under_canopy or m24_comfort >= 2:
		warmth = minf(warmth + dt * (2.2 if m24_under_canopy else 1.2), 100.0)
	if m24_comfort >= 2:
		energy = minf(energy + dt * (0.4 + 0.25 * float(mini(m24_comfort, 5))), 100.0)
# --- end M24 base comfort
