extends CanvasLayer
## In-game HUD and menus (inventory/crafting, build menu, chest, pause, death).

var player: Node
var world: Node
var root: Control
var hint: Label
var charge: ProgressBar
var bars := {}
var hotbar: HBoxContainer
var hot_slots := []
var sel_label: Label
var notes: VBoxContainer
var compass: Label
var build_info: Label
var damage_rect: ColorRect
var under_rect: ColorRect
var death_panel: Control
var death_label: Label

var inv_panel: Control
var inv_grid: GridContainer
var inv_buttons := []
var craft_list: VBoxContainer
var players_label: Label
var swap_from := -1

var build_panel: Control
var chest_panel: Control
var chest_ref := {}
var chest_list: VBoxContainer
var chest_inv: VBoxContainer
var pause_panel: Control
var research_panel: Control
var research_list: VBoxContainer
var map_panel: Control
var map_canvas: Control
var sleep_rect: ColorRect

const SLOT := 58

func _ready() -> void:
	layer = 5
	root = Control.new()
	root.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(root)
	under_rect = _rect(Color(0.0, 0.25, 0.35, 0.45)); under_rect.visible = false
	damage_rect = _rect(Color(0.8, 0.0, 0.0, 0.0))
	# crosshair
	var ch := ColorRect.new(); ch.color = Color(1, 1, 1, 0.85); ch.size = Vector2(4, 4)
	ch.set_anchors_preset(Control.PRESET_CENTER); ch.position = Vector2(-2, -2)
	ch.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(ch)
	hint = _label("", 20, Control.PRESET_CENTER)
	_place(hint, 0.5, 0.5, -400, 30, 800, 30)
	hint.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	charge = ProgressBar.new(); charge.show_percentage = false
	_place(charge, 0.5, 0.5, -60, 66, 120, 10)
	charge.max_value = 1.0; charge.visible = false
	root.add_child(charge)
	# stats
	var sb := VBoxContainer.new()
	_place(sb, 0.0, 1.0, 20, -150, 240, 130)
	root.add_child(sb)
	for k in [["health", "Здоровье", Color(0.85, 0.2, 0.2)], ["food", "Сытость", Color(0.95, 0.6, 0.15)], ["water", "Вода", Color(0.25, 0.6, 1.0)], ["oxygen", "Воздух", Color(0.75, 0.95, 1.0)]]:
		var row := HBoxContainer.new()
		var l := Label.new(); l.text = k[1]; l.custom_minimum_size = Vector2(90, 0)
		l.add_theme_font_size_override("font_size", 15)
		l.add_theme_color_override("font_outline_color", Color.BLACK); l.add_theme_constant_override("outline_size", 4)
		var pb := ProgressBar.new(); pb.custom_minimum_size = Vector2(130, 16); pb.show_percentage = false
		var st := StyleBoxFlat.new(); st.bg_color = k[2]; st.set_corner_radius_all(3)
		pb.add_theme_stylebox_override("fill", st)
		var bg := StyleBoxFlat.new(); bg.bg_color = Color(0, 0, 0, 0.45); bg.set_corner_radius_all(3)
		pb.add_theme_stylebox_override("background", bg)
		row.add_child(l); row.add_child(pb)
		sb.add_child(row)
		bars[k[0]] = [row, pb]
	# hotbar
	hotbar = HBoxContainer.new()
	_place(hotbar, 0.5, 1.0, -(SLOT + 4) * 9 / 2.0, -SLOT - 16, (SLOT + 4) * 9, SLOT)
	hotbar.add_theme_constant_override("separation", 4)
	root.add_child(hotbar)
	for i in 9:
		var p := _slot_panel(i, true)
		hotbar.add_child(p); hot_slots.append(p)
	sel_label = _label("", 18, Control.PRESET_CENTER_BOTTOM)
	_place(sel_label, 0.5, 1.0, -450, -SLOT - 46, 900, 24)
	sel_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	build_info = _label("", 16, Control.PRESET_CENTER_BOTTOM)
	_place(build_info, 0.5, 1.0, -400, -SLOT - 100, 800, 50)
	build_info.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	# notifications
	notes = VBoxContainer.new()
	_place(notes, 1.0, 0.0, -420, 50, 400, 300)
	notes.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(notes)
	compass = _label("", 18, Control.PRESET_CENTER_TOP)
	_place(compass, 0.5, 0.0, -300, 12, 600, 30)
	compass.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_make_inventory(); _make_build_menu(); _make_chest(); _make_pause(); _make_death()
	_make_research(); _make_map(); _make_story_ui(); _make_chat()
	sleep_rect = _rect(Color(0.0, 0.0, 0.05, 0.85)); sleep_rect.visible = false
	var sl := Label.new(); sl.text = "Вы спите… Ночь пройдёт, когда уснут все игроки.\nE — встать"
	sl.add_theme_font_size_override("font_size", 26)
	sl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_place(sl, 0.5, 0.5, -400, -40, 800, 90)
	sleep_rect.add_child(sl)
	_m17_make_status()   # --- M17 status effects: icons, energy / warmth bars, screen effects
	_m18_make_skills()   # --- M18 skills: the skills window (K)

func _place(c: Control, ax: float, ay: float, ox: float, oy: float, w: float, h: float) -> void:
	c.anchor_left = ax; c.anchor_right = ax; c.anchor_top = ay; c.anchor_bottom = ay
	c.offset_left = ox; c.offset_right = ox + w; c.offset_top = oy; c.offset_bottom = oy + h

func _rect(c: Color) -> ColorRect:
	var r := ColorRect.new(); r.color = c
	r.set_anchors_preset(Control.PRESET_FULL_RECT); r.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(r)
	return r

func _label(t: String, size: int, preset: int) -> Label:
	var l := Label.new(); l.text = t
	l.set_anchors_preset(preset)
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.9))
	l.add_theme_constant_override("outline_size", 5)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(l)
	return l

func _panel_style(alpha := 0.78) -> StyleBoxFlat:
	var s := StyleBoxFlat.new()
	s.bg_color = Color(0.07, 0.11, 0.14, alpha)
	s.border_color = Color(0.85, 0.75, 0.5, 0.6)
	s.set_border_width_all(2); s.set_corner_radius_all(8)
	s.set_content_margin_all(14)
	return s

func _slot_panel(i: int, hot: bool) -> Panel:
	var p := Panel.new()
	p.custom_minimum_size = Vector2(SLOT, SLOT)
	var st := StyleBoxFlat.new(); st.bg_color = Color(0.05, 0.08, 0.1, 0.65); st.set_corner_radius_all(6)
	st.border_color = Color(1, 1, 1, 0.25); st.set_border_width_all(2)
	p.add_theme_stylebox_override("panel", st)
	var icon := TextureRect.new(); icon.name = "Icon"; icon.position = Vector2(3, 3); icon.size = Vector2(SLOT - 6, SLOT - 6)
	icon.expand_mode = TextureRect.EXPAND_IGNORE_SIZE; icon.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	icon.mouse_filter = Control.MOUSE_FILTER_IGNORE
	p.add_child(icon)
	var ab := Label.new(); ab.name = "Abbr"; ab.position = Vector2(4, 12); ab.size = Vector2(SLOT - 8, 24)
	ab.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	ab.add_theme_font_size_override("font_size", 13)
	ab.add_theme_color_override("font_outline_color", Color.BLACK); ab.add_theme_constant_override("outline_size", 4)
	ab.mouse_filter = Control.MOUSE_FILTER_IGNORE
	p.add_child(ab)
	var n := Label.new(); n.name = "Num"; n.position = Vector2(0, SLOT - 22); n.size = Vector2(SLOT - 5, 20)
	n.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	n.add_theme_font_size_override("font_size", 14)
	n.add_theme_color_override("font_outline_color", Color.BLACK); n.add_theme_constant_override("outline_size", 4)
	n.mouse_filter = Control.MOUSE_FILTER_IGNORE
	p.add_child(n)
	if hot:
		var k := Label.new(); k.text = str(i + 1); k.position = Vector2(4, 1)
		k.add_theme_font_size_override("font_size", 11); k.modulate = Color(1, 1, 1, 0.6)
		k.mouse_filter = Control.MOUSE_FILTER_IGNORE
		p.add_child(k)
	return p

func _fill_slot(p: Control, s) -> void:
	var icon: TextureRect = p.get_node("Icon")
	var ab: Label = p.get_node("Abbr")
	var n: Label = p.get_node("Num")
	if s == null:
		icon.visible = false; ab.text = ""; n.text = ""
		p.tooltip_text = ""
		return
	icon.visible = true
	icon.texture = Items.icon(s["id"])
	var nm: String = Items.item_name(s["id"])
	ab.text = "" if icon.texture else nm.substr(0, 6)
	n.text = str(s["n"]) if s["n"] > 1 else ""
	var ds18: String = str(Items.ITEMS.get(s["id"], {}).get("desc", ""))   # --- M18 boats: what the item is for
	p.tooltip_text = nm if ds18 == "" else nm + "\n" + ds18

# ------------------------------------------------------------------ updates
func _process(dt: float) -> void:
	_update_online(dt)
	if fps_label:
		fps_label.visible = Game.show_fps
		if Game.show_fps: fps_label.text = "FPS %d" % Engine.get_frames_per_second()
	if player == null or not is_instance_valid(player): return
	bars["health"][1].value = player.health
	bars["food"][1].value = player.food
	bars["water"][1].value = player.water
	bars["oxygen"][1].value = player.oxygen
	bars["oxygen"][0].visible = player.oxygen < 99.0
	under_rect.visible = player.under
	if quest_label:
		var cq: Dictionary = player.current_quest()
		quest_label.text = ("Задание: " + cq["title"] + "   (J — журнал)") if not cq.is_empty() else "Все задания выполнены (J — журнал)"
	damage_rect.color.a = maxf(damage_rect.color.a - dt * 1.5, 0.0)
	var yaw: float = fposmod(-player.rotation.y, TAU)
	var dirs := ["С", "СВ", "В", "ЮВ", "Ю", "ЮЗ", "З", "СЗ"]
	var di := int(round(yaw / (TAU / 8))) % 8
	var w: Vector2 = world.wind_dir()
	var wa := fposmod(atan2(w.x, -w.y), TAU)
	var wi := int(round(wa / (TAU / 8))) % 8
	compass.text = "%s  •  ветер: %s  •  %s" % [dirs[di], dirs[wi], world.time_of_day_text()]
	for c in notes.get_children():
		c.set_meta("t", c.get_meta("t") - dt)
		if c.get_meta("t") < 1.0: c.modulate.a = maxf(c.get_meta("t"), 0.0)
		if c.get_meta("t") <= 0.0: c.queue_free()
	if player.held != "hammer": build_info.text = ""
	_m17_update_status(dt)   # --- M17 status effects
	_m19s_hud(dt)   # --- M19 spyglass: the eyepiece mask, the charting arc and caption

func refresh_hotbar() -> void:
	if player == null: return
	for i in 9:
		_fill_slot(hot_slots[i], player.inv[i])
		var st: StyleBoxFlat = hot_slots[i].get_theme_stylebox("panel")
		st.border_color = Color(1, 0.85, 0.4, 1) if i == player.sel else Color(1, 1, 1, 0.25)
	var s = player.inv[player.sel]
	sel_label.text = Items.item_name(s["id"]) if s else ""
	if s and s["id"] == "hammer": sel_label.text += "   (B — меню строительства, R — поворот, ПКМ — разобрать)"
	if s and s["id"] == "hook": sel_label.text += "   (держите ЛКМ — бросок, ЛКМ — тянуть)"
	if s and s["id"] == "spyglass": sel_label.text += "   (ПКМ — приблизить)"   # --- M19 spyglass
	if player.m18_seat_sid != 0: sel_label.text = "Весло"   # --- M18 boats: both hands on the paddle
	if player.m18_seat_sid != 0 and s and s["id"] == "spyglass": sel_label.text = "Весло · подзорная труба (ПКМ)"   # --- M19 spyglass

func refresh_inventory() -> void:
	refresh_hotbar()
	if inv_panel.visible: _refresh_inv_panel()
	if chest_panel.visible: _refresh_chest()

func set_hint(t: String) -> void:
	hint.text = t

func set_charge(v: float) -> void:
	charge.visible = v >= 0.0
	charge.value = maxf(v, 0.0)

func set_build_info(kind: String, ok: bool, valid: bool) -> void:
	var def: Dictionary = Items.PIECES[kind]
	var txt: String = "%s — %s" % [def["name"], Items.cost_text(def["cost"])]
	if not valid: txt += "\nСюда нельзя поставить"
	elif not ok: txt += "\nНе хватает материалов"
	build_info.text = txt
	build_info.modulate = Color(0.7, 1, 0.7) if ok else Color(1, 0.7, 0.6)

func notify(t: String) -> void:
	var l := Label.new(); l.text = t
	l.add_theme_font_size_override("font_size", 17)
	l.add_theme_color_override("font_outline_color", Color.BLACK); l.add_theme_constant_override("outline_size", 5)
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	l.set_meta("t", 4.0)
	notes.add_child(l)
	if notes.get_child_count() > 7: notes.get_child(0).queue_free()
	if not t.begins_with("+"): Game.sfx("notify", null, -14.0, 0.0)   # item gains have their own pickup sounds

func flash_damage() -> void:
	damage_rect.color.a = 0.35

func show_death(src: String) -> void:
	death_label.text = "Вы погибли (%s)\nВозрождение…" % src
	death_panel.visible = true

func hide_death() -> void:
	death_panel.visible = false

# ------------------------------------------------------------------ menus
func is_menu_open() -> bool:
	return (chat_edit != null and chat_edit.visible) or inv_panel.visible or build_panel.visible or chest_panel.visible or pause_panel.visible or research_panel.visible or map_panel.visible or journal_panel.visible or note_panel.visible or rescue_panel.visible \
		or (skills_panel != null and skills_panel.visible)   # --- M18 skills

func _set_menu(p: Control, v: bool) -> void:
	if v and not p.visible: Game.sfx("menu_open", null, -14.0, 0.04)
	for x in [inv_panel, build_panel, chest_panel, pause_panel, research_panel, map_panel, journal_panel, note_panel, rescue_panel, skills_panel]:   # --- M18 skills: + skills_panel
		x.visible = false
	p.visible = v
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE if v else Input.MOUSE_MODE_CAPTURED
	swap_from = -1

func _unhandled_input(e: InputEvent) -> void:
	if not (e is InputEventKey and e.pressed and not e.echo): return
	if player == null: return
	if (e.keycode == KEY_ENTER or e.keycode == KEY_KP_ENTER) and Game.mode != "single" and not is_menu_open():
		open_chat()
		get_viewport().set_input_as_handled()
		return
	match e.keycode:
		KEY_TAB, KEY_I:
			_set_menu(inv_panel, not inv_panel.visible)
			if inv_panel.visible: _refresh_inv_panel()
			get_viewport().set_input_as_handled()
		KEY_B:
			if player.held == "hammer":
				_refresh_build_menu()
				_set_menu(build_panel, not build_panel.visible)
				get_viewport().set_input_as_handled()
		KEY_J:
			if journal_panel.visible: _set_menu(journal_panel, false)
			else: open_journal()
			get_viewport().set_input_as_handled()
		KEY_M:
			if map_panel.visible:
				_set_menu(map_panel, false)
				get_viewport().set_input_as_handled()
		KEY_K:   # --- M18 skills
			m18_toggle_skills()
			get_viewport().set_input_as_handled()
		KEY_ESCAPE:
			if is_menu_open() and not pause_panel.visible: _set_menu(pause_panel, false)
			else: _set_menu(pause_panel, not pause_panel.visible)
			get_viewport().set_input_as_handled()

func _window(title: String, size: Vector2) -> PanelContainer:
	var pc := PanelContainer.new()
	pc.add_theme_stylebox_override("panel", _panel_style())
	_place(pc, 0.5, 0.5, -size.x / 2, -size.y / 2, size.x, size.y)
	pc.visible = false
	root.add_child(pc)
	var v := VBoxContainer.new(); v.name = "V"
	pc.add_child(v)
	var t := Label.new(); t.text = title
	t.add_theme_font_size_override("font_size", 24)
	t.add_theme_color_override("font_color", Color(1.0, 0.88, 0.6))
	v.add_child(t)
	return pc

func _make_inventory() -> void:
	inv_panel = _window("Инвентарь и крафт", Vector2(1040, 600))
	var h := HBoxContainer.new(); h.add_theme_constant_override("separation", 20)
	h.size_flags_vertical = Control.SIZE_EXPAND_FILL
	inv_panel.get_node("V").add_child(h)
	var left := VBoxContainer.new()
	h.add_child(left)
	var tip := Label.new(); tip.text = "Нажмите на ячейку, затем на другую, чтобы переложить. Верхний ряд — панель быстрого доступа."
	tip.autowrap_mode = TextServer.AUTOWRAP_WORD; tip.custom_minimum_size = Vector2(500, 0)
	tip.add_theme_font_size_override("font_size", 13)
	left.add_child(tip)
	inv_grid = GridContainer.new(); inv_grid.columns = 9
	inv_grid.add_theme_constant_override("h_separation", 4); inv_grid.add_theme_constant_override("v_separation", 4)
	left.add_child(inv_grid)
	for i in 36:
		var p := _slot_panel(i, i < 9)
		p.mouse_filter = Control.MOUSE_FILTER_STOP
		p.gui_input.connect(_on_inv_slot_input.bind(i))
		inv_grid.add_child(p)
		inv_buttons.append(p)
	players_label = Label.new(); players_label.add_theme_font_size_override("font_size", 14)
	left.add_child(players_label)
	var right := VBoxContainer.new(); right.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	h.add_child(right)
	var sc := ScrollContainer.new(); sc.custom_minimum_size = Vector2(440, 500)
	sc.size_flags_vertical = Control.SIZE_EXPAND_FILL
	right.add_child(sc)
	craft_list = VBoxContainer.new(); craft_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	sc.add_child(craft_list)

func _on_inv_slot_input(e: InputEvent, i: int) -> void:
	if not (e is InputEventMouseButton and e.pressed): return
	if e.button_index == MOUSE_BUTTON_RIGHT:
		if chest_panel.visible: _put_in_chest(i)
		return
	if e.button_index != MOUSE_BUTTON_LEFT: return
	if swap_from < 0:
		if player.inv[i] != null: swap_from = i
	else:
		var a = player.inv[swap_from]; var b = player.inv[i]
		if a and b and a["id"] == b["id"] and swap_from != i:
			var st := Items.stack_of(a["id"])
			var mv := mini(a["n"], st - b["n"])
			b["n"] += mv; a["n"] -= mv
			if a["n"] <= 0: player.inv[swap_from] = null
		else:
			player.inv[swap_from] = b; player.inv[i] = a
		swap_from = -1
		player._on_inv_changed()
	_refresh_inv_panel()

func _refresh_inv_panel() -> void:
	for i in 36:
		_fill_slot(inv_buttons[i], player.inv[i])
		var st: StyleBoxFlat = inv_buttons[i].get_theme_stylebox("panel")
		st.border_color = Color(0.4, 1, 0.5) if i == swap_from else Color(1, 1, 1, 0.25)
	for c in craft_list.get_children(): c.queue_free()
	var near_fire: bool = _near_station("campfire")
	var cat := ""
	var cats := []
	for r in Items.RECIPES:
		if not r["cat"] in cats: cats.append(r["cat"])
	var sorted_recipes := []
	for c in cats:
		for r in Items.RECIPES:
			if r["cat"] == c: sorted_recipes.append(r)
	for r in sorted_recipes:
		if r["cat"] != cat:
			cat = r["cat"]
			var cl := Label.new(); cl.text = cat
			cl.add_theme_font_size_override("font_size", 18); cl.add_theme_color_override("font_color", Color(1.0, 0.85, 0.55))
			craft_list.add_child(cl)
		var row := HBoxContainer.new()
		var b := Button.new()
		var station: String = r.get("station", "")
		var rs: String = r.get("research", "")
		var unlocked: bool = world.is_unlocked(rs)
		var tool_ok: bool = not r.has("tool") or Items.has_tool(player, r["tool"])   # --- M18 boats: any axe of the family
		var can: bool = unlocked and tool_ok and player.has_cost(r["cost"]) and (station == "" or _near_station(station))
		b.text = "Создать"
		b.disabled = not can
		b.custom_minimum_size = Vector2(90, 0)
		b.pressed.connect(_craft.bind(r))
		var ic := TextureRect.new(); ic.texture = Items.icon(r["out"])
		ic.custom_minimum_size = Vector2(34, 34); ic.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		ic.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		row.add_child(ic)
		var l := Label.new()
		l.text = "%s ×%d  ←  %s%s" % [Items.item_name(r["out"]), r["n"], Items.cost_text(r["cost"]), Items.station_text(station) + ("  [нужен: %s]" % Items.item_name(r["tool"]) if r.has("tool") else "") + ("" if unlocked else "  [нужно исследование: %s]" % Items.research_name(rs))]
		var ds18: String = str(Items.ITEMS.get(r["out"], {}).get("desc", ""))   # --- M18 boats: what the item is for
		if ds18 != "": l.text += "\n" + ds18
		l.add_theme_font_size_override("font_size", 14)
		l.modulate = Color.WHITE if can else Color(1, 1, 1, 0.55)
		l.autowrap_mode = TextServer.AUTOWRAP_WORD; l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		row.add_child(b); row.add_child(l)
		craft_list.add_child(row)
	var names := []
	for id in Game.players: names.append(Game.players[id]["name"])
	players_label.text = "Игроки: " + ", ".join(names)
	if Game.mode == "host": players_label.text += "\nВы сервер. Друзья подключаются к вашему IP, порт %d (UDP)." % Game.port

func _near_station(kind: String) -> bool:
	for s in world.structures.values():
		for k in s.pieces:
			if s.pieces[k]["kind"] == kind and s.nearest_cell_world(k).distance_to(player.global_position) < 5.0:
				return true
	return false

func _craft(r: Dictionary) -> void:
	if r.get("station", "") != "" and not _near_station(r["station"]): return
	if r.has("tool") and not Items.has_tool(player, r["tool"]): return   # --- M18 boats
	if not player.pay(r["cost"]): return
	Game.sfx("craft", null, -6.0)
	var left: int = player.add_item(r["out"], r["n"])
	player.on_crafted(r)
	# the water is used up, the cup stays (unless the dish keeps it until drunk)
	if r["cost"].has("cup_fresh") and r["out"] != "cup_fresh" and not Items.ITEMS[r["out"]].has("returns"):
		player.add_item("cup", int(r["cost"]["cup_fresh"]))
	notify("Создано: %s" % Items.item_name(r["out"]))
	if left > 0: notify("Инвентарь полон!")
	_refresh_inv_panel()

var build_buttons := {}
func _refresh_build_menu() -> void:
	for kind in build_buttons:
		var def: Dictionary = Items.PIECES[kind]
		var rs: String = def.get("research", "")
		var b: Button = build_buttons[kind]
		var ok: bool = world.is_unlocked(rs)
		b.disabled = not ok
		b.text = "%s\n%s" % [def["name"], Items.cost_text(def["cost"]) if ok else "Нужно исследование: " + Items.research_name(rs)]
	m17_fit_build_menu()   # --- M17 review

# --- M17 review: the build grid scrolls when the window is too short for it (no stretch mode: the UI is laid out in
# pixels, and 10 rows of pieces + the help line need ~820 px), and the window is centred on its real height.
var _m17_build_scroll: ScrollContainer = null
func m17_fit_build_menu(view_h := -1.0) -> void:
	if _m17_build_scroll == null or _m17_build_scroll.get_child_count() == 0: return
	var vh: float = view_h if view_h > 0.0 else get_viewport().get_visible_rect().size.y
	var g: Control = _m17_build_scroll.get_child(0)
	var need: float = g.get_combined_minimum_size().y
	_m17_build_scroll.custom_minimum_size = Vector2(0.0, clampf(vh - 150.0, minf(200.0, need), need))
	var ms: Vector2 = build_panel.get_combined_minimum_size()
	var w: float = maxf(ms.x, 1010.0)
	_place(build_panel, 0.5, 0.5, -w / 2.0, -ms.y / 2.0, w, ms.y)

func _make_build_menu() -> void:
	build_panel = _window("Строительство (молоток)", Vector2(1010, 800))
	var g := GridContainer.new(); g.columns = 4   # --- M17 cooking: 4 columns so the longer list (39 pieces) fits a 900 px screen
	g.add_theme_constant_override("h_separation", 8); g.add_theme_constant_override("v_separation", 8)
	_m17_build_scroll = ScrollContainer.new()   # --- M17 review: scrolls on short windows (m17_fit_build_menu)
	_m17_build_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	_m17_build_scroll.add_child(g)
	build_panel.get_node("V").add_child(_m17_build_scroll)
	build_panel.grow_vertical = Control.GROW_DIRECTION_BOTH
	for kind in Items.BUILD_ORDER:
		var def: Dictionary = Items.PIECES[kind]
		var b := Button.new()
		b.text = "%s\n%s" % [def["name"], Items.cost_text(def["cost"])]
		b.icon = Items.icon("piece_" + kind)
		b.expand_icon = false
		b.add_theme_constant_override("icon_max_width", 52)
		b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		b.autowrap_mode = TextServer.AUTOWRAP_WORD
		b.custom_minimum_size = Vector2(235, 64)
		b.add_theme_font_size_override("font_size", 13)
		build_buttons[kind] = b
		b.pressed.connect(func():
			player.build_kind = kind
			_set_menu(build_panel, false))
		g.add_child(b)
	var t := Label.new()
	t.text = "Основание ставится на воду рядом с плотом (или на землю — так начинается база на острове). Пол — над головой, стены — по краям клетки."
	t.autowrap_mode = TextServer.AUTOWRAP_WORD; t.custom_minimum_size = Vector2(940, 0)   # --- M17 cooking
	t.add_theme_font_size_override("font_size", 13)
	build_panel.get_node("V").add_child(t)

func _make_chest() -> void:
	chest_panel = _window("Сундук", Vector2(820, 520))
	var h := HBoxContainer.new(); h.add_theme_constant_override("separation", 20)
	chest_panel.get_node("V").add_child(h)
	var a := VBoxContainer.new(); a.custom_minimum_size = Vector2(380, 420)
	var b := VBoxContainer.new(); b.custom_minimum_size = Vector2(380, 420)
	h.add_child(a); h.add_child(b)
	var la := Label.new(); la.text = "В сундуке (нажмите, чтобы взять)"; a.add_child(la)
	var lb := Label.new(); lb.text = "У вас (нажмите, чтобы положить)"; b.add_child(lb)
	var sa := ScrollContainer.new(); sa.size_flags_vertical = Control.SIZE_EXPAND_FILL; a.add_child(sa)
	var sb := ScrollContainer.new(); sb.size_flags_vertical = Control.SIZE_EXPAND_FILL; b.add_child(sb)
	chest_list = VBoxContainer.new(); sa.add_child(chest_list)
	chest_inv = VBoxContainer.new(); sb.add_child(chest_inv)

func open_chest(sid: int, k: String) -> void:
	chest_ref = {"sid": sid, "key": k}
	_set_menu(chest_panel, true)
	_refresh_chest()

func _chest_items() -> Dictionary:
	var s = world.structures.get(chest_ref.get("sid", -1))
	if s == null or not s.pieces.has(chest_ref["key"]): return {}
	return s.pieces[chest_ref["key"]]["data"].get("items", {})

func _refresh_chest() -> void:
	for c in chest_list.get_children(): c.queue_free()
	for c in chest_inv.get_children(): c.queue_free()
	var items := _chest_items()
	for id in items:
		var b := Button.new(); b.text = "%s ×%d" % [Items.item_name(id), int(items[id])]
		b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		b.pressed.connect(func(): world.rq_interact.rpc_id(1, chest_ref["sid"], chest_ref["key"], "chest_take", [id, int(items[id])]))
		chest_list.add_child(b)
	for i in player.inv.size():
		var s = player.inv[i]
		if s == null: continue
		var b := Button.new(); b.text = "%s ×%d" % [Items.item_name(s["id"]), s["n"]]
		b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		b.pressed.connect(_put_in_chest.bind(i))
		chest_inv.add_child(b)

func _put_in_chest(i: int) -> void:
	var s = player.inv[i]
	if s == null or chest_ref.is_empty(): return
	world.rq_interact.rpc_id(1, chest_ref["sid"], chest_ref["key"], "chest_put", [s["id"], s["n"]])
	player.inv[i] = null
	player._on_inv_changed()
	_refresh_chest()

func _make_pause() -> void:
	pause_panel = _window("Пауза", Vector2(560, 640))
	var v: VBoxContainer = pause_panel.get_node("V")
	v.add_theme_constant_override("separation", 8)
	var b1 := Button.new(); b1.text = "Продолжить"; b1.pressed.connect(func(): _set_menu(pause_panel, false)); v.add_child(b1)
	var b2 := Button.new(); b2.text = "Сохранить"; v.add_child(b2)
	b2.pressed.connect(func():
		if Game.is_server(): world.save_world()
		else: player.save_character()
		notify("Сохранено"))
	var hd := Label.new(); hd.text = "Настройки"; hd.add_theme_color_override("font_color", Color(1.0, 0.88, 0.6)); v.add_child(hd)
	var g := GridContainer.new(); g.columns = 2
	g.add_theme_constant_override("h_separation", 14); g.add_theme_constant_override("v_separation", 6)
	v.add_child(g)
	var q := OptionButton.new(); q.name = "Quality"
	for t in ["Низкое (слабый ПК)", "Среднее", "Высокое", "Ультра"]: q.add_item(t)
	q.selected = Game.quality
	q.item_selected.connect(func(i): Game.quality = i; Game.save_settings(); Game.apply_system_settings())
	_setting_row(g, "Качество графики", q)
	_setting_row(g, "Дальность прорисовки", _setting_slider(0.5, 1.6, 0.05, Game.view_dist, func(x): Game.view_dist = x))
	_setting_row(g, "Поле зрения (FOV)", _setting_slider(60.0, 100.0, 1.0, Game.fov, func(x): Game.fov = x))
	_setting_row(g, "Громкость", _setting_slider(0.0, 1.0, 0.05, Game.volume, func(x): Game.volume = x))
	_setting_row(g, "Чувствительность мыши", _setting_slider(0.0005, 0.008, 0.0001, Game.mouse_sens, func(x): Game.mouse_sens = x))
	var fs := CheckBox.new(); fs.text = "вкл."; fs.button_pressed = Game.fullscreen
	fs.toggled.connect(func(on): Game.fullscreen = on; Game.save_settings(); Game.apply_system_settings())
	_setting_row(g, "Полный экран", fs)
	var fp := CheckBox.new(); fp.text = "вкл."; fp.button_pressed = Game.show_fps
	fp.toggled.connect(func(on): Game.show_fps = on; Game.save_settings(); Game.apply_system_settings())
	_setting_row(g, "Показывать FPS", fp)
	var help := Label.new()
	help.text = "WASD — ходьба, Shift — бег, Пробел — прыжок/всплыть, Ctrl — нырнуть\nE — действие, Tab — инвентарь, 1–9 — предметы, Q — выбросить\nJ — журнал, K — навыки, M — карта, B — строительство (молоток)\nПКМ с подзорной трубой — приблизить"   # --- M18 skills: + K (--- M19 spyglass: + the spyglass)
	help.add_theme_font_size_override("font_size", 13)
	help.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	v.add_child(help)
	online_label = Label.new(); online_label.add_theme_font_size_override("font_size", 13)
	online_label.add_theme_color_override("font_color", Color(0.75, 0.9, 1.0))
	online_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	v.add_child(online_label)
	var b3 := Button.new(); b3.text = "Выйти в главное меню"; v.add_child(b3)
	b3.pressed.connect(func(): get_tree().root.get_node("Main").quit_to_menu())
	fps_label = Label.new()
	_place(fps_label, 1.0, 0.0, -130, 8, 120, 24)
	fps_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	fps_label.add_theme_color_override("font_color", Color(0.8, 1.0, 0.7))
	fps_label.visible = Game.show_fps
	root.add_child(fps_label)

var fps_label: Label

func _setting_row(g: GridContainer, title: String, c: Control) -> void:
	var l := Label.new(); l.text = title; g.add_child(l)
	c.custom_minimum_size.x = 230
	g.add_child(c)

func _setting_slider(lo: float, hi: float, st: float, val: float, setter: Callable) -> HSlider:
	var sl := HSlider.new(); sl.min_value = lo; sl.max_value = hi; sl.step = st; sl.value = val
	sl.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	var tr := StyleBoxFlat.new(); tr.bg_color = Color(0.35, 0.4, 0.45, 0.9)
	tr.content_margin_top = 3; tr.content_margin_bottom = 3; tr.set_corner_radius_all(3)
	sl.add_theme_stylebox_override("slider", tr)
	var fill := StyleBoxFlat.new(); fill.bg_color = Color(0.95, 0.8, 0.45); fill.content_margin_top = 3; fill.content_margin_bottom = 3; fill.set_corner_radius_all(3)
	sl.add_theme_stylebox_override("grabber_area", fill); sl.add_theme_stylebox_override("grabber_area_highlight", fill)
	sl.value_changed.connect(func(x):
		setter.call(x)
		Game.save_settings()
		Game.apply_system_settings())
	return sl

func _make_death() -> void:
	death_panel = ColorRect.new()
	(death_panel as ColorRect).color = Color(0.1, 0, 0, 0.6)
	death_panel.set_anchors_preset(Control.PRESET_FULL_RECT)
	death_panel.visible = false
	root.add_child(death_panel)
	death_label = Label.new()
	_place(death_label, 0.5, 0.5, -400, -50, 800, 100)
	death_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	death_label.add_theme_font_size_override("font_size", 32)
	death_panel.add_child(death_label)


# ------------------------------------------------------------------ research
# ------------------------------------------------------------------ journal, notes, rescue
var journal_panel: Control
var journal_quests: VBoxContainer
var journal_notes: VBoxContainer
var note_panel: Control
var note_title: Label
var note_text: Label
var rescue_panel: Control
var rescue_text: Label
var quest_label: Label

# ------------------------------------------------------------------ chat & online
var chat_log: VBoxContainer
var chat_edit: LineEdit
var chat_history: Array = []      # [text, color, time]
var online_label: Label
var _online_acc := 0.0

func _make_chat() -> void:
	chat_log = VBoxContainer.new()
	_place(chat_log, 0.0, 1.0, 20, -380, 560, 210)
	chat_log.alignment = BoxContainer.ALIGNMENT_END
	chat_log.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(chat_log)
	chat_edit = LineEdit.new()
	_place(chat_edit, 0.0, 1.0, 20, -164, 560, 34)
	chat_edit.placeholder_text = "Сообщение (Enter — отправить, Esc — отмена)"
	chat_edit.max_length = 160
	chat_edit.visible = false
	root.add_child(chat_edit)
	chat_edit.text_submitted.connect(func(t):
		Game.send_chat(t)
		close_chat())
	chat_edit.gui_input.connect(func(ev):
		if ev is InputEventKey and ev.pressed and ev.keycode == KEY_ESCAPE:
			close_chat(); chat_edit.accept_event())
	Game.chat_received.connect(_on_chat)

func open_chat() -> void:
	chat_edit.text = ""
	chat_edit.visible = true
	chat_edit.grab_focus()
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	_redraw_chat()

func close_chat() -> void:
	chat_edit.release_focus()
	chat_edit.visible = false
	if not is_menu_open(): Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	_redraw_chat()

func _on_chat(from: String, text: String, color: Color) -> void:
	var line := ("%s: %s" % [from, text]) if from != "" else "• " + text
	chat_history.append([line, color, Time.get_ticks_msec() / 1000.0])
	if chat_history.size() > 40: chat_history.pop_front()
	if from != "": Game.sfx("pickup", null, -8.0)
	_redraw_chat()

func _redraw_chat() -> void:
	if chat_log == null: return
	for c in chat_log.get_children(): c.queue_free()
	var now := Time.get_ticks_msec() / 1000.0
	var open := chat_edit.visible
	var shown := 0
	for i in range(chat_history.size() - 1, -1, -1):
		var h: Array = chat_history[i]
		var age: float = now - float(h[2])
		if not open and age > 14.0: break
		var l := Label.new(); l.text = h[0]
		l.add_theme_font_size_override("font_size", 15)
		l.add_theme_color_override("font_color", h[1])
		l.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.85)); l.add_theme_constant_override("outline_size", 5)
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		l.mouse_filter = Control.MOUSE_FILTER_IGNORE
		if not open and age > 10.0: l.modulate.a = clampf((14.0 - age) / 4.0, 0.0, 1.0)
		chat_log.add_child(l); chat_log.move_child(l, 0)
		shown += 1
		if shown >= 8: break

func _update_online(dt: float) -> void:
	_online_acc += dt
	if _online_acc < 0.5: return
	_online_acc = 0.0
	if not chat_history.is_empty() and not chat_edit.visible: _redraw_chat()
	if online_label and pause_panel.visible:
		var names := []
		for id in Game.players: names.append(Game.players[id]["name"])
		var t := "Игроки онлайн (%d): %s" % [names.size(), ", ".join(names)]
		var pm := Game.ping_ms()
		if pm >= 0: t += "\nПинг до сервера: %d мс" % pm
		if Game.mode == "host": t += "\nВы сервер: друзья подключаются к вашему IP, порт %d (UDP)" % Game.port
		if Game.mode != "single": t += "\nEnter — чат"
		online_label.text = t

func _make_story_ui() -> void:
	journal_panel = _window("Журнал (J)", Vector2(900, 580))
	var h := HBoxContainer.new(); h.add_theme_constant_override("separation", 24)
	journal_panel.get_node("V").add_child(h)
	var lq := VBoxContainer.new(); lq.custom_minimum_size = Vector2(420, 500)
	var t1 := Label.new(); t1.text = "Задания"; t1.add_theme_font_size_override("font_size", 18)
	lq.add_child(t1)
	journal_quests = VBoxContainer.new(); lq.add_child(journal_quests)
	h.add_child(lq)
	var ln := VBoxContainer.new(); ln.custom_minimum_size = Vector2(420, 500)
	var t2 := Label.new(); t2.text = "Записки экспедиции «Альбатрос»"; t2.add_theme_font_size_override("font_size", 18)
	ln.add_child(t2)
	var sc := ScrollContainer.new(); sc.custom_minimum_size = Vector2(420, 460)
	journal_notes = VBoxContainer.new(); sc.add_child(journal_notes)
	ln.add_child(sc)
	h.add_child(ln)
	note_panel = _window("Записка", Vector2(720, 420))
	note_title = Label.new(); note_title.add_theme_font_size_override("font_size", 18)
	note_title.add_theme_color_override("font_color", Color(0.95, 0.9, 0.75))
	note_panel.get_node("V").add_child(note_title)
	note_text = Label.new(); note_text.autowrap_mode = TextServer.AUTOWRAP_WORD
	note_text.custom_minimum_size = Vector2(680, 300); note_text.add_theme_font_size_override("font_size", 16)
	note_panel.get_node("V").add_child(note_text)
	var close := Button.new(); close.text = "Закрыть"
	close.pressed.connect(func(): _set_menu(note_panel, false))
	note_panel.get_node("V").add_child(close)
	rescue_panel = _window("Спасение!", Vector2(700, 340))
	rescue_text = Label.new(); rescue_text.autowrap_mode = TextServer.AUTOWRAP_WORD
	rescue_text.custom_minimum_size = Vector2(660, 220); rescue_text.add_theme_font_size_override("font_size", 18)
	rescue_panel.get_node("V").add_child(rescue_text)
	var cont := Button.new(); cont.text = "Продолжить игру"
	cont.pressed.connect(func(): _set_menu(rescue_panel, false))
	rescue_panel.get_node("V").add_child(cont)
	quest_label = _label("", 15, Control.PRESET_TOP_LEFT)
	_place(quest_label, 0.0, 0.0, 20, 20, 520, 50)
	quest_label.add_theme_color_override("font_color", Color(1.0, 0.92, 0.65))

func open_journal() -> void:
	_set_menu(journal_panel, true)
	for c in journal_quests.get_children(): c.queue_free()
	for c in journal_notes.get_children(): c.queue_free()
	var cur: Dictionary = player.current_quest()
	for q in Story.QUESTS:
		var l := Label.new()
		var done: bool = player.quests_done.has(q["id"])
		l.text = ("✓ " if done else ("➤ " if q["id"] == cur.get("id", "") else "○ ")) + q["title"]
		l.add_theme_color_override("font_color", Color(0.6, 1.0, 0.6) if done else (Color(1.0, 0.9, 0.5) if q["id"] == cur.get("id", "") else Color(0.7, 0.7, 0.7)))
		journal_quests.add_child(l)
	for i in Story.NOTES.size():
		var b := Button.new()
		if player.notes_read.has(str(i)):
			b.text = Story.NOTES[i]["title"]
			b.pressed.connect(func(): show_note(i))
		else:
			b.text = "??? (не найдена)"; b.disabled = true
		b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		journal_notes.add_child(b)

func show_note(i: int) -> void:
	note_title.text = Story.NOTES[i]["title"]
	note_text.text = Story.NOTES[i]["text"]
	_set_menu(note_panel, true)

func show_rescue(who: String) -> void:
	rescue_text.text = "Сигнальный огонь на маяке горит! Его зажгли: %s.\n\nНа горизонте показались огни грузового судна «Северянка». Оно разворачивается к архипелагу: вас заметили.\n\nИстория «Альбатроса» закончилась, но океан никуда не делся. Можно продолжать играть: строить, исследовать и выживать." % who
	_set_menu(rescue_panel, true)

func _make_research() -> void:
	research_panel = _window("Стол исследований", Vector2(760, 560))
	var t := Label.new()
	t.text = "Изучайте предметы, чтобы открывать новые постройки и рецепты. Изученный предмет расходуется. Прогресс общий для всех игроков."
	t.autowrap_mode = TextServer.AUTOWRAP_WORD; t.custom_minimum_size = Vector2(720, 0)
	t.add_theme_font_size_override("font_size", 13)
	research_panel.get_node("V").add_child(t)
	var sc := ScrollContainer.new(); sc.custom_minimum_size = Vector2(720, 450)
	research_panel.get_node("V").add_child(sc)
	research_list = VBoxContainer.new(); research_list.add_theme_constant_override("separation", 8)
	sc.add_child(research_list)

func open_research() -> void:
	_set_menu(research_panel, true)
	_refresh_research()

func _refresh_research() -> void:
	for c in research_list.get_children(): c.queue_free()
	for r in Items.RESEARCH:
		var done: bool = world.researched.has(r["id"])
		var box := VBoxContainer.new()
		var title := Label.new()
		title.text = "%s %s — %s" % ["[готово]" if done else "", r["name"], r["desc"]]
		title.add_theme_font_size_override("font_size", 16)
		title.add_theme_color_override("font_color", Color(0.6, 1.0, 0.6) if done else Color(1.0, 0.88, 0.6))
		box.add_child(title)
		var row := HBoxContainer.new(); row.add_theme_constant_override("separation", 6)
		for it in r["needs"]:
			var studied: bool = world.studied.has(it)
			var b := Button.new()
			b.icon = Items.icon(it); b.expand_icon = false
			b.add_theme_constant_override("icon_max_width", 28)
			b.text = Items.item_name(it) + (" ✓" if studied else "")
			b.add_theme_font_size_override("font_size", 13)
			if studied:
				b.disabled = true
			elif player.count(it) > 0:
				b.tooltip_text = "Изучить (предмет будет потрачен)"
				b.pressed.connect(func():
					player.remove_item(it, 1)
					world.rq_study.rpc_id(1, it)
					get_tree().create_timer(0.3).timeout.connect(_refresh_research))
			else:
				b.disabled = true
				b.tooltip_text = "Нет в инвентаре"
			row.add_child(b)
		box.add_child(row)
		research_list.add_child(box)

func refresh_research_if_open() -> void:
	if research_panel.visible: _refresh_research()

# ------------------------------------------------------------------ map
# --- M18 map: a hand-drawn nautical chart on aged parchment. Discovered islands are drawn to scale from their real
# terrain (height_local) into small cached textures: land filled by biome with hill shading and faint contours, a dark
# ink coastline, a turquoise shallow-water halo with a dotted 5 m depth line; the sea is a blue wash over the
# parchment. A graticule with lettered / numbered squares, a compass rose, a scale bar, the player arrows (others with
# their names), rafts and canoes (non-land structures) and bases, and the wrecks / the lighthouse only once
# discovered (same rules as before: "w<i>" keys, the lighthouse with its island). Mouse wheel zooms in on the player.
# Island textures are built a few rows at a time (time budget per frame), so opening the map never stalls.
const M18_MAP_S := 88                       # island texture size (px)
const M18_MAP_REACH := 1.9                  # island texture half-size in island radii (covers the shallows)
const M18_MAP_LETTERS := "АБВГДЕЖЗИКЛМНОПРСТУФХЦЧШЭЮЯ"
const M18_INK := Color(0.23, 0.15, 0.08)
const M18_PAPER := Color(0.93, 0.86, 0.69)
const M18_BIOME_RU := {"beach": "пляж", "jungle": "джунгли", "rocky": "скалы", "volcanic": "вулкан", "mangrove": "мангры", "sandbar": "отмель"}
var m18_map_zoom := 1.0
var m18_map_stats := {}                     # what the last draw put on the chart (autotests)
var _m18_map_tex := {}                      # island instance id -> ImageTexture
var _m18_map_jobs := {}                     # island instance id -> {"isl", "h": PackedFloat32Array, "row"}
var _m18_paper: ImageTexture

func _make_map() -> void:
	map_panel = _window("Карта", Vector2(760, 720))
	map_canvas = Control.new()
	map_canvas.custom_minimum_size = Vector2(420, 320)
	map_canvas.size_flags_vertical = Control.SIZE_EXPAND_FILL
	map_canvas.clip_contents = true
	map_canvas.mouse_filter = Control.MOUSE_FILTER_STOP
	map_canvas.draw.connect(_draw_map)
	map_canvas.gui_input.connect(_m18_map_input)
	map_panel.get_node("V").add_child(map_canvas)
	var tm := Timer.new(); tm.wait_time = 0.5; tm.autostart = true
	tm.timeout.connect(_m18_map_tick)
	map_panel.add_child(tm)

func _m18_map_tick() -> void:
	if map_panel.visible: map_canvas.queue_redraw()   # other players and boats move while the chart is open

func toggle_map() -> void:
	# --- M18 map: the window fits the screen (it overflowed 720 px high windows)
	var vs := root.get_viewport_rect().size if root.is_inside_tree() else Vector2(1600, 900)
	var w := clampf(vs.x - 80.0, 560.0, 980.0); var h := clampf(vs.y - 170.0, 420.0, 860.0)   # --- M18 polish: leave the hotbar visible below the chart
	# --- M18 verify: below the quest line and the compass along the top edge (they were drawn over the title)
	var top := (vs.y - h) / 2.0
	if vs.y - h >= 73.0: top = maxf(top, 58.0)
	_place(map_panel, 0.5, 0.0, -w / 2.0, top, w, h)
	m19_fit_map(w, h)   # --- M19 UI: between the top line and the item name over the hotbar
	_set_menu(map_panel, not map_panel.visible)
	map_canvas.queue_redraw()

func _m18_map_input(e: InputEvent) -> void:
	if e is InputEventMouseButton and e.pressed:
		if e.button_index == MOUSE_BUTTON_WHEEL_UP: m18_map_zoom = minf(m18_map_zoom * 1.25, 8.0)
		elif e.button_index == MOUSE_BUTTON_WHEEL_DOWN: m18_map_zoom = maxf(m18_map_zoom / 1.25, 1.0)
		else: return
		map_canvas.queue_redraw()
		map_canvas.accept_event()

## Aged parchment: warm paper with soft stains, fibres and darker, browned edges (built once).
func _m18_paper_tex() -> ImageTexture:
	if _m18_paper: return _m18_paper
	var W := 160; var H := 128
	var img := Image.create(W, H, false, Image.FORMAT_RGB8)
	var n := FastNoiseLite.new(); n.seed = 1811; n.frequency = 0.035; n.fractal_octaves = 4
	var f := FastNoiseLite.new(); f.seed = 1812; f.frequency = 0.4; f.fractal_octaves = 1
	for y in H:
		for x in W:
			var st := n.get_noise_2d(x, y) * 0.5 + 0.5
			var fib := f.get_noise_2d(x * 0.3, y * 2.0) * 0.5 + 0.5
			var ex := minf(float(x), float(W - 1 - x)) / W; var ey := minf(float(y), float(H - 1 - y)) / H
			var edge := 1.0 - smoothstep(0.0, 0.16, minf(ex, ey))
			var c := M18_PAPER.lerp(Color(0.8, 0.68, 0.48), smoothstep(0.5, 0.8, st) * 0.55)
			c = c.lerp(Color(0.97, 0.92, 0.79), smoothstep(0.45, 0.2, st) * 0.4)
			c = c.darkened(fib * 0.05 + edge * 0.28)
			img.set_pixel(x, y, c)
	_m18_paper = ImageTexture.create_from_image(img)
	return _m18_paper

## Build up to budget_ms of pending island textures (rows of height samples); true when none is left.
func _m18_map_work(islands: Array, budget_ms: float) -> bool:
	var t0 := Time.get_ticks_usec()
	for isl in islands:
		var key: int = isl.get_instance_id()
		if _m18_map_tex.has(key): continue
		if not _m18_map_jobs.has(key):
			var hh := PackedFloat32Array(); hh.resize(M18_MAP_S * M18_MAP_S)
			_m18_map_jobs[key] = {"isl": isl, "h": hh, "row": 0}
		var job: Dictionary = _m18_map_jobs[key]
		var hs: PackedFloat32Array = job["h"]
		var R: float = isl.radius * M18_MAP_REACH
		var px := 2.0 * R / M18_MAP_S
		while int(job["row"]) < M18_MAP_S:
			var j := int(job["row"])
			for i in M18_MAP_S:
				hs[j * M18_MAP_S + i] = isl.height_local(-R + (i + 0.5) * px, -R + (j + 0.5) * px)
			job["row"] = j + 1
			if (Time.get_ticks_usec() - t0) / 1000.0 > budget_ms:
				job["h"] = hs
				return false
		_m18_map_tex[key] = ImageTexture.create_from_image(_m18_island_image(isl, hs, px))
		_m18_map_jobs.erase(key)
	return true

## Colour one island texture from its height samples (row j = world +z = down on the chart).
func _m18_island_image(isl, hs: PackedFloat32Array, px: float) -> Image:
	var S := M18_MAP_S
	var img := Image.create(S, S, false, Image.FORMAT_RGBA8)
	var b: String = isl.biome
	var shore := Color(0.92, 0.84, 0.62); var low := Color(0.58, 0.68, 0.38); var high := Color(0.45, 0.58, 0.3)
	match b:
		"jungle": low = Color(0.3, 0.52, 0.24); high = Color(0.2, 0.4, 0.17)
		"rocky": low = Color(0.62, 0.63, 0.48); high = Color(0.6, 0.56, 0.5)
		"volcanic": shore = Color(0.45, 0.42, 0.39); low = Color(0.42, 0.46, 0.32); high = Color(0.34, 0.31, 0.3)
		"mangrove": shore = Color(0.6, 0.53, 0.38); low = Color(0.38, 0.5, 0.27); high = Color(0.32, 0.45, 0.24)
		"sandbar": shore = Color(0.96, 0.9, 0.72); low = shore; high = shore
	var pk: float = maxf(float(isl.peak), 2.0)
	var shallow := Color(0.42, 0.76, 0.78)
	for j in S:
		for i in S:
			var h := hs[j * S + i]
			var hl := hs[j * S + maxi(i - 1, 0)]; var hr := hs[j * S + mini(i + 1, S - 1)]
			var hu := hs[maxi(j - 1, 0) * S + i]; var hd := hs[mini(j + 1, S - 1) * S + i]
			var c := Color(0, 0, 0, 0)
			if h > 0.0:
				var e := clampf(h / pk, 0.0, 1.0)
				c = shore if h < 1.3 else low.lerp(high, smoothstep(0.15, 0.85, e))
				if b == "volcanic" and h > pk * 0.35: c = c.lerp(Color(0.3, 0.27, 0.26), 0.6)
				# hill shading, light from the north-west (upper left)
				var sh := clampf(((hl - hr) + (hu - hd)) / (2.0 * px) * 0.35, -0.3, 0.3)
				c = c.lightened(sh) if sh > 0.0 else c.darkened(-sh)
				# faint 4 m contours
				if h > 1.3 and floori(h / 4.0) != floori(minf(minf(hl, hr), minf(hu, hd)) / 4.0) and minf(minf(hl, hr), minf(hu, hd)) > 1.3:
					c = c.darkened(0.16)
				# dark ink coastline
				if minf(minf(hl, hr), minf(hu, hd)) <= 0.0: c = M18_INK
				c.a = 1.0
			elif h > -7.0:
				var dpt := -h / 7.0
				c = shallow.lerp(Color(0.5, 0.66, 0.74), dpt)
				c.a = pow(1.0 - dpt, 1.2) * 0.85
				# dotted 5 m depth line
				if h <= -5.0 and maxf(maxf(hl, hr), maxf(hu, hd)) > -5.0 and (i + j) % 3 == 0:
					c = Color(0.2, 0.35, 0.5, 0.75)
			img.set_pixel(i, j, c)
	# the crater glows on volcanic islands
	if b == "volcanic":
		var cc := S / 2
		for dj in range(-1, 2):
			for di in range(-1, 2):
				if absi(di) + absi(dj) < 2: img.set_pixel(cc + di, cc + dj, Color(0.85, 0.28, 0.08))
	return img

func _m18_arrow(c: Control, p: Vector2, f: Vector2, size: float, fill: Color) -> void:
	var r := Vector2(-f.y, f.x)
	var pts := PackedVector2Array([p + f * size, p - f * size * 0.6 + r * size * 0.55, p - f * size * 0.25, p - f * size * 0.6 - r * size * 0.55])
	c.draw_colored_polygon(pts, fill)
	pts.append(pts[0])
	c.draw_polyline(pts, M18_INK, 1.5, true)

func _m18_boat(c: Control, p: Vector2, f: Vector2, canoe: bool) -> void:
	var r := Vector2(-f.y, f.x)
	var L := 9.0 if canoe else 7.0
	var W := 2.4 if canoe else 5.0
	var pts := PackedVector2Array()
	if canoe:
		pts = PackedVector2Array([p + f * L, p + r * W, p - f * L, p - r * W])
	else:
		pts = PackedVector2Array([p + f * L + r * W * 0.7, p + f * (L - 2.0) + r * W, p - f * L + r * W, p - f * L - r * W, p + f * (L - 2.0) - r * W, p + f * L - r * W * 0.7])
	c.draw_colored_polygon(pts, Color(0.62, 0.42, 0.22))
	pts.append(pts[0])
	c.draw_polyline(pts, M18_INK, 1.3, true)

func _m18_house(c: Control, p: Vector2) -> void:
	c.draw_rect(Rect2(p + Vector2(-5, -2), Vector2(10, 7)), Color(0.78, 0.6, 0.36))
	c.draw_rect(Rect2(p + Vector2(-5, -2), Vector2(10, 7)), M18_INK, false, 1.2)
	c.draw_colored_polygon(PackedVector2Array([p + Vector2(-7, -2), p + Vector2(0, -8), p + Vector2(7, -2)]), Color(0.55, 0.3, 0.18))
	c.draw_polyline(PackedVector2Array([p + Vector2(-7, -2), p + Vector2(0, -8), p + Vector2(7, -2)]), M18_INK, 1.2, true)

func _m18_wreck(c: Control, p: Vector2) -> void:
	# chart symbol for a wreck: a hull line crossed by three masts
	var col := Color(0.55, 0.12, 0.1)
	c.draw_line(p + Vector2(-8, 0), p + Vector2(8, 0), col, 2.0, true)
	for k in 3:
		var x := -5.0 + k * 5.0
		c.draw_line(p + Vector2(x, -4), p + Vector2(x, 4), col, 1.6, true)
	c.draw_arc(p + Vector2(0, -1), 8.0, 0.25, PI - 0.25, 10, col, 1.2, true)

func _m18_lighthouse(c: Control, p: Vector2) -> void:
	# a light star with its magenta flare, as on real charts
	c.draw_colored_polygon(PackedVector2Array([p, p + Vector2(10, -14), p + Vector2(16, -9)]), Color(0.78, 0.18, 0.55, 0.85))
	for k in 8:
		var a := k * TAU / 8.0
		c.draw_line(p + Vector2(cos(a), sin(a)) * 4.0, p + Vector2(cos(a), sin(a)) * 8.0, M18_INK, 1.2, true)
	c.draw_circle(p, 4.0, Color(1.0, 0.85, 0.3))
	c.draw_arc(p, 4.0, 0.0, TAU, 16, M18_INK, 1.2, true)

func _m18_compass(c: Control, ctr: Vector2, R: float, font: Font) -> void:
	c.draw_circle(ctr, R * 1.06, Color(M18_PAPER, 0.75))
	c.draw_arc(ctr, R, 0.0, TAU, 48, M18_INK, 1.4, true)
	c.draw_arc(ctr, R * 0.86, 0.0, TAU, 48, M18_INK, 0.8, true)
	for k in 32:
		var a := k * TAU / 32.0
		var d := Vector2(cos(a), sin(a))
		c.draw_line(ctr + d * R * (0.86 if k % 4 == 0 else 0.92), ctr + d * R, M18_INK, 1.0, true)
	for k in 8:
		var a := -PI / 2.0 + k * TAU / 8.0
		var d := Vector2(cos(a), sin(a)); var r := Vector2(-d.y, d.x)
		var L := R * (0.95 if k % 2 == 0 else 0.6)
		var wdt := R * (0.16 if k % 2 == 0 else 0.11)
		var tip := ctr + d * L
		var dark := Color(0.62, 0.16, 0.12) if k == 0 else M18_INK
		c.draw_colored_polygon(PackedVector2Array([ctr, tip, ctr + r * wdt]), dark)
		c.draw_colored_polygon(PackedVector2Array([ctr, tip, ctr - r * wdt]), Color(0.97, 0.93, 0.82))
		c.draw_polyline(PackedVector2Array([ctr + r * wdt, tip, ctr - r * wdt]), M18_INK, 1.0, true)
	c.draw_circle(ctr, 2.5, M18_INK)
	var lab := {"С": Vector2(0, -1), "В": Vector2(1, 0), "Ю": Vector2(0, 1), "З": Vector2(-1, 0)}
	for t in lab:
		var d: Vector2 = lab[t]
		var q := ctr + d * (R + 11.0) + Vector2(-5, 6)
		c.draw_string_outline(font, q, t, HORIZONTAL_ALIGNMENT_LEFT, -1, 15, 3, Color(M18_PAPER, 0.9))
		c.draw_string(font, q, t, HORIZONTAL_ALIGNMENT_LEFT, -1, 15, Color(0.62, 0.16, 0.12) if t == "С" else M18_INK)

func _m18_text(c: Control, font: Font, p: Vector2, t: String, sz: int, col := M18_INK, w := -1.0, align := HORIZONTAL_ALIGNMENT_LEFT) -> void:
	c.draw_string_outline(font, p, t, align, w, sz, 4, Color(M18_PAPER, 0.85))
	c.draw_string(font, p, t, align, w, sz, col)

func _draw_map() -> void:
	var c := map_canvas
	var sz := c.size
	var font := ThemeDB.fallback_font
	var M := 24.0                                   # margin band for the grid labels
	var chart := Rect2(Vector2(M, M), sz - Vector2(M, M) * 2.0)
	var paper := _m18_paper_tex()
	c.draw_texture_rect(paper, Rect2(Vector2.ZERO, sz), false)
	c.draw_rect(chart, Color(0.42, 0.62, 0.72, 0.28))   # sea wash
	var me: Vector3 = player.global_position
	var pts := [Vector2(me.x, me.z)]
	var shown: Array = []
	var occ: Array = []                             # chart positions of what the legend should not cover
	for isl in world.islands:
		if player.discovered.has(str(isl.idx)):
			pts.append(Vector2(isl.position.x, isl.position.z))
			shown.append(isl)
	var mn: Vector2 = pts[0]; var mx: Vector2 = pts[0]
	for p in pts:
		mn = Vector2(minf(mn.x, p.x), minf(mn.y, p.y)); mx = Vector2(maxf(mx.x, p.x), maxf(mx.y, p.y))
	var span := maxf(maxf(mx.x - mn.x, mx.y - mn.y), 400.0) * 1.25
	var ctr := (mn + mx) / 2.0
	var scale := minf(chart.size.x, chart.size.y) / span * m18_map_zoom
	if m18_map_zoom > 1.01: ctr = ctr.lerp(Vector2(me.x, me.z), clampf((m18_map_zoom - 1.0) / 1.5, 0.0, 1.0))
	var mid := chart.position + chart.size / 2.0
	var to_map := func(w: Vector2) -> Vector2: return mid + (w - ctr) * scale
	# graticule: squares of a round number of metres, about 80+ px wide
	var step := 1000.0
	for s in [50.0, 100.0, 200.0, 250.0, 500.0, 1000.0, 2000.0]:
		if s * scale >= 80.0: step = s; break
	var w0 := ctr - (chart.size / 2.0) / scale
	var w1 := ctr + (chart.size / 2.0) / scale
	var gx0 := floori(w0.x / step); var gx1 := ceili(w1.x / step)
	var gz0 := floori(w0.y / step); var gz1 := ceili(w1.y / step)
	var grid_col := Color(M18_INK, 0.22)
	for gx in range(gx0, gx1 + 1):
		var x: float = to_map.call(Vector2(gx * step, 0)).x
		if x > chart.position.x and x < chart.end.x: c.draw_line(Vector2(x, chart.position.y), Vector2(x, chart.end.y), grid_col, 1.0)
	for gz in range(gz0, gz1 + 1):
		var y: float = to_map.call(Vector2(0, gz * step)).y
		if y > chart.position.y and y < chart.end.y: c.draw_line(Vector2(chart.position.x, y), Vector2(chart.end.x, y), grid_col, 1.0)
	# islands (textures built a few rows per frame; until then a plain disc)
	var done := _m18_map_work(shown, 6.0 if m18_map_stats.has("drawn") else 12.0)
	var built := 0
	for isl in shown:
		var p: Vector2 = to_map.call(Vector2(isl.position.x, isl.position.z))
		var R: float = isl.radius * M18_MAP_REACH * scale
		var key: int = isl.get_instance_id()
		if _m18_map_tex.has(key):
			c.draw_texture_rect(_m18_map_tex[key], Rect2(p - Vector2(R, R), Vector2(R, R) * 2.0), false)
			built += 1
		else:
			c.draw_circle(p, maxf(isl.radius * scale, 3.0), Color(0.62, 0.66, 0.45))
			c.draw_arc(p, maxf(isl.radius * scale, 3.0), 0.0, TAU, 24, M18_INK, 1.2, true)
	if not done: c.queue_redraw.call_deferred()
	for isl in shown:
		var p: Vector2 = to_map.call(Vector2(isl.position.x, isl.position.z))
		var rr: float = maxf(isl.radius * scale * 1.15, 6.0)
		_m18_text(c, font, p + Vector2(-50, rr + 14.0), M18_BIOME_RU.get(isl.biome, ""), 13, M18_INK, 100.0, HORIZONTAL_ALIGNMENT_CENTER)
		occ.append(p); occ.append(p + Vector2(0, rr + 10.0))
	# wrecks and the lighthouse: only once discovered
	var nw := 0
	for wi in world.wrecks.size():
		if not player.discovered.has("w%d" % wi): continue
		var wn: Node3D = world.wrecks[wi]["node"]
		if wn == null or not is_instance_valid(wn): continue
		var wp: Vector2 = to_map.call(Vector2(wn.global_position.x, wn.global_position.z))
		_m18_wreck(c, wp)
		occ.append(wp)
		nw += 1
	var lh := false
	if world.lighthouse != null and is_instance_valid(world.lighthouse) and player.discovered.has(str(world.lighthouse_island)):
		var lp: Vector3 = world.lighthouse.global_position
		var q: Vector2 = to_map.call(Vector2(lp.x, lp.z))
		_m18_lighthouse(c, q)
		# label to the left of the light (the flare points up-right, the island's name sits below its centre)
		_m18_text(c, font, q + Vector2(-52, -4), "маяк", 12, M18_INK, 44.0, HORIZONTAL_ALIGNMENT_RIGHT)
		occ.append(q)
		lh = true
	# rafts / canoes (non-land structures) and bases
	var nboats := 0; var nbases := 0
	for s in world.structures.values():
		if not is_instance_valid(s): continue
		var p: Vector2 = to_map.call(Vector2(s.global_position.x, s.global_position.z))
		if s.is_land:
			_m18_house(c, p); nbases += 1
		else:
			var ry: float = s.global_rotation.y
			_m18_boat(c, p, Vector2(-sin(ry), -cos(ry)), s.get("_m18_canoe") == true)
			nboats += 1
	# players: arrows in their colours, names for the others
	var npl := 0
	for pl in world.players_node.get_children():
		var p: Vector2 = to_map.call(Vector2(pl.global_position.x, pl.global_position.z))
		var f := Vector2(-sin(pl.rotation.y), -cos(pl.rotation.y))
		var col: Color = Game.player_color(pl.peer_id)
		occ.append(p)
		if pl == player:
			_m18_arrow(c, p, f, 11.0, col)
		else:
			_m18_arrow(c, p, f, 8.0, col)
			var nm: String = str((Game.players.get(pl.peer_id, {}) as Dictionary).get("name", ""))
			if nm != "": _m18_text(c, font, p + Vector2(9, -6), nm, 12)
		npl += 1
	# margin bands (paper over anything drawn past the chart), the frame and the square labels
	for r in [Rect2(0, 0, sz.x, M), Rect2(0, sz.y - M, sz.x, M), Rect2(0, M, M, sz.y - 2.0 * M), Rect2(sz.x - M, M, M, sz.y - 2.0 * M)]:
		c.draw_texture_rect_region(paper, r, Rect2(r.position / sz * Vector2(paper.get_size()), r.size / sz * Vector2(paper.get_size())))
	c.draw_rect(chart, M18_INK, false, 2.0)
	c.draw_rect(chart.grow(4.0), Color(M18_INK, 0.6), false, 1.0)
	var col_i := 0
	for gx in range(gx0, gx1):
		var a: float = maxf(to_map.call(Vector2(gx * step, 0)).x, chart.position.x)
		var b: float = minf(to_map.call(Vector2((gx + 1) * step, 0)).x, chart.end.x)
		if b - a < 14.0: continue
		var t := M18_MAP_LETTERS[col_i % M18_MAP_LETTERS.length()]
		c.draw_string(font, Vector2((a + b) / 2.0 - 5.0, M - 7.0), t, HORIZONTAL_ALIGNMENT_LEFT, -1, 13, M18_INK)
		c.draw_string(font, Vector2((a + b) / 2.0 - 5.0, sz.y - 7.0), t, HORIZONTAL_ALIGNMENT_LEFT, -1, 13, M18_INK)
		col_i += 1
	var row_i := 0
	for gz in range(gz0, gz1):
		var a: float = maxf(to_map.call(Vector2(0, gz * step)).y, chart.position.y)
		var b: float = minf(to_map.call(Vector2(0, (gz + 1) * step)).y, chart.end.y)
		if b - a < 14.0: continue
		var t := str(row_i + 1)
		c.draw_string(font, Vector2(2.0, (a + b) / 2.0 + 5.0), t, HORIZONTAL_ALIGNMENT_CENTER, M - 4.0, 13, M18_INK)
		c.draw_string(font, Vector2(sz.x - M + 2.0, (a + b) / 2.0 + 5.0), t, HORIZONTAL_ALIGNMENT_CENTER, M - 4.0, 13, M18_INK)
		row_i += 1
	# compass rose (top right) and scale bar (bottom left)
	var cr := clampf(minf(chart.size.x, chart.size.y) * 0.075, 30.0, 52.0)
	_m18_compass(c, Vector2(chart.end.x - cr - 26.0, chart.position.y + cr + 26.0), cr, font)
	var bar := 50.0
	for s in [50.0, 100.0, 200.0, 250.0, 500.0, 1000.0, 2000.0]:
		if s * scale <= 150.0: bar = s
	var bl := bar * scale
	var b0 := Vector2(chart.position.x + 18.0, chart.end.y - 22.0)
	c.draw_rect(Rect2(b0 - Vector2(6, 22), Vector2(bl + 40.0, 34)), Color(M18_PAPER, 0.75))
	for k in 4:
		c.draw_rect(Rect2(b0 + Vector2(bl * k / 4.0, 0), Vector2(bl / 4.0, 6)), M18_INK if k % 2 == 0 else Color(0.97, 0.93, 0.82))
	c.draw_rect(Rect2(b0, Vector2(bl, 6)), M18_INK, false, 1.0)
	c.draw_string(font, b0 + Vector2(-3, -5), "0", HORIZONTAL_ALIGNMENT_LEFT, -1, 12, M18_INK)
	c.draw_string(font, b0 + Vector2(bl - 10.0, -5), "%d м" % int(bar), HORIZONTAL_ALIGNMENT_LEFT, -1, 12, M18_INK)
	# legend: bottom right, or top left when that covers fewer islands, wrecks and players
	var lg := Rect2(chart.end - Vector2(196, 176), Vector2(184, 164))
	var lg2 := Rect2(chart.position + Vector2(12, 12), Vector2(184, 164))
	var hits := [0, 0]
	for oq in occ:
		if lg.grow(10.0).has_point(oq): hits[0] += 1
		if lg2.grow(10.0).has_point(oq): hits[1] += 1
	if hits[1] < hits[0]: lg = lg2
	c.draw_rect(lg, Color(M18_PAPER, 0.92))
	c.draw_rect(lg, M18_INK, false, 1.2)
	var y := lg.position.y + 18.0
	var lx := lg.position.x + 12.0
	_m18_arrow(c, Vector2(lx + 6, y - 4), Vector2(0, -1), 8.0, Game.player_color(player.peer_id))
	c.draw_string(font, Vector2(lx + 22, y), "Вы", HORIZONTAL_ALIGNMENT_LEFT, -1, 13, M18_INK); y += 20.0
	_m18_arrow(c, Vector2(lx + 6, y - 4), Vector2(1, 0), 6.0, Color(0.3, 0.55, 0.9))
	c.draw_string(font, Vector2(lx + 22, y), "Другие игроки", HORIZONTAL_ALIGNMENT_LEFT, -1, 13, M18_INK); y += 20.0
	_m18_boat(c, Vector2(lx + 6, y - 4), Vector2(1, 0), false)
	c.draw_string(font, Vector2(lx + 22, y), "Плот, лодка", HORIZONTAL_ALIGNMENT_LEFT, -1, 13, M18_INK); y += 20.0
	_m18_house(c, Vector2(lx + 6, y - 2))
	c.draw_string(font, Vector2(lx + 22, y), "База", HORIZONTAL_ALIGNMENT_LEFT, -1, 13, M18_INK); y += 20.0
	_m18_wreck(c, Vector2(lx + 6, y - 4))
	c.draw_string(font, Vector2(lx + 22, y), "Затонувший корабль", HORIZONTAL_ALIGNMENT_LEFT, -1, 13, M18_INK); y += 20.0
	_m18_lighthouse(c, Vector2(lx + 6, y - 4))
	c.draw_string(font, Vector2(lx + 22, y), "Маяк", HORIZONTAL_ALIGNMENT_LEFT, -1, 13, M18_INK); y += 20.0
	c.draw_rect(Rect2(Vector2(lx, y - 11), Vector2(13, 10)), Color(0.42, 0.76, 0.78))
	c.draw_rect(Rect2(Vector2(lx, y - 11), Vector2(13, 10)), M18_INK, false, 1.0)
	c.draw_string(font, Vector2(lx + 22, y), "Мелководье", HORIZONTAL_ALIGNMENT_LEFT, -1, 13, M18_INK); y += 18.0
	c.draw_string(font, Vector2(lx, y), "Колесо мыши — масштаб", HORIZONTAL_ALIGNMENT_LEFT, -1, 11, Color(M18_INK, 0.8))
	m18_map_stats = {"drawn": shown.size(), "textured": built, "wrecks": nw, "lighthouse": lh, "boats": nboats,
		"bases": nbases, "players": npl, "step": step, "scale": scale, "pending": _m18_map_jobs.size(), "legend": lg,
		"legend_cover": mini(int(hits[0]), int(hits[1])), "legend_cover_br": int(hits[0])}

func show_sleep(v: bool) -> void:
	sleep_rect.visible = v

# ------------------------------------------------------------------ M17 status effects
## Status effect icons (Russian name, tooltip with the cure) just above the stat bars, the energy and
## warmth bars (shown only when they matter) and a full-screen post effect drawn under the HUD: a red
## heartbeat at the screen edges while bleeding, a cold tint with frosty edges, a slow waver when
## poisoned, and blinks with a blur when exhausted. Everything is read from the local player.
const M17_FX_INFO := {
	"bleed": ["Кровотечение", "Здоровье медленно убывает. Лечение: бинт.", Color(0.95, 0.22, 0.2)],
	"food_poison": ["Отравление", "Еда и вода расходуются быстрее, здоровье убывает. Лечение: травяной отвар.", Color(0.6, 0.85, 0.3)],
	"venom": ["Яд змеи", "Здоровье убывает. Лечение: травяной отвар или бинт.", Color(0.72, 0.45, 0.95)],
	"fracture": ["Перелом", "Нельзя бегать и прыгать. Лечение: шина (2 палки и ткань).", Color(0.95, 0.9, 0.78)],
	"cold": ["Холод", "Здоровье убывает. Согрейтесь у костра или факела, укройтесь под крышей.", Color(0.55, 0.82, 1.0)],
	"wet": ["Промок", "Ночью мокрая одежда остужает тело: нужен огонь или крыша над головой.", Color(0.4, 0.65, 1.0)],
	"tired": ["Усталость", "Бег медленнее, в глазах темнеет. Отдохните в кровати.", Color(0.95, 0.8, 0.35)],
	# --- M19 hazards
	"jelly": ["Ожог медузы", "Кожа горит, здоровье медленно убывает (около минуты). Лечение: промойте пресной водой — кружка пресной воды в руке, ПКМ.", Color(1.0, 0.45, 0.62)],
	"spines": ["Иглы ежа", "Ходьба и плавание медленнее, на ходу может открыться рана. Лечение: вытащите иглы ножом — нож в руке, ПКМ.", Color(0.62, 0.5, 0.95)],
	"lion": ["Яд крылатки", "Здоровье убывает, мутит (слабее змеиного яда). Лечение: травяной отвар или бинт.", Color(0.98, 0.55, 0.25)],
	# --- end M19 hazards
}
const M17_FX_SHADER := """
shader_type canvas_item;
uniform sampler2D screen_tex : hint_screen_texture, filter_linear_mipmap;
uniform float bleed = 0.0;
uniform float cold = 0.0;
uniform float sick = 0.0;
uniform float blur = 0.0;
uniform float blink = 0.0;
uniform float tm = 0.0;
uniform float aspect = 1.78;
uniform float sting = 0.0;   // --- M19 hazards: jellyfish burn
void fragment() {
	vec2 uv = SCREEN_UV;
	uv += vec2(sin(uv.y * 8.0 + tm * 1.6), cos(uv.x * 6.0 + tm * 1.2)) * 0.0035 * sick;
	float lod = blur * 2.5;
	vec3 col = textureLod(screen_tex, uv, lod).rgb;
	if (blur > 0.01) {
		vec2 px = vec2(0.004, 0.004 * aspect) * blur;
		col = (col * 2.0 + textureLod(screen_tex, uv + vec2(px.x, 0.0), lod).rgb + textureLod(screen_tex, uv - vec2(px.x, 0.0), lod).rgb
			+ textureLod(screen_tex, uv + vec2(0.0, px.y), lod).rgb + textureLod(screen_tex, uv - vec2(0.0, px.y), lod).rgb) / 6.0;
	}
	vec2 d = (SCREEN_UV - 0.5) * 2.0;
	float vig = smoothstep(0.6, 1.35, length(d));
	// poisoned: a faint sickly cast
	col = mix(col, col * vec3(0.94, 1.03, 0.84), 0.4 * sick);
	// cold: drained bluish colours and a frosty rim
	float lum = dot(col, vec3(0.299, 0.587, 0.114));
	col = mix(col, vec3(lum) * vec3(0.85, 0.97, 1.2), 0.42 * cold);
	col = mix(col, vec3(0.82, 0.92, 1.0), cold * vig * 0.32);
	// bleeding: dark red at the edges, pulsing like a heartbeat
	float beat = pow(0.5 + 0.5 * sin(tm * 4.4), 3.0);
	col = mix(col, vec3(0.42, 0.02, 0.02), bleed * clamp(vig * (0.35 + 0.65 * beat) * 1.2, 0.0, 0.62));
	// --- M19 hazards: jellyfish burn: a prickling pink-red flush creeping in from the edges
	float prick = 0.6 + 0.4 * sin(tm * 9.0 + d.x * 23.0 + d.y * 7.0) * sin(tm * 6.3 - d.y * 19.0 + d.x * 5.0);
	col = mix(col, vec3(0.98, 0.3, 0.42), sting * clamp(smoothstep(0.45, 1.3, length(d)) * prick, 0.0, 0.55));
	// exhausted: the eyelids close for a moment
	if (blink > 0.001) {
		float op = 1.0 - blink;
		col *= 1.0 - smoothstep(op * 0.5 - 0.05, op * 0.5 + 0.03, abs(SCREEN_UV.y - 0.5));
	}
	COLOR = vec4(col, 1.0);
}
"""
var _m17_box: HFlowContainer
var _m17_items := {}          # effect id -> its icon + name row
var _m17_list: Array = []
var _m17_rect: ColorRect
var _m17_mat: ShaderMaterial
var _m17_kb := 0.0            # smoothed screen effect strengths: bleeding, cold, sickness
var _m17_kc := 0.0
var _m17_ks := 0.0
var _m17_t := 0.0
var _m17_sleep_txt := ""
var _m19_kj := 0.0            # --- M19 hazards: smoothed jellyfish burn tint (+ a flash on every new sting)
var _m19_sting_n := 0

func _m17_make_status() -> void:
	var sb: Control = bars["health"][0].get_parent()
	sb.grow_vertical = Control.GROW_DIRECTION_BEGIN   # extra rows push the column up, not off screen
	for k in [["energy", "Бодрость", Color(0.95, 0.82, 0.3)], ["warmth", "Тепло", Color(1.0, 0.55, 0.3)]]:
		var row := HBoxContainer.new()
		var l := Label.new(); l.text = k[1]; l.custom_minimum_size = Vector2(90, 0)
		l.add_theme_font_size_override("font_size", 15)
		l.add_theme_color_override("font_outline_color", Color.BLACK); l.add_theme_constant_override("outline_size", 4)
		var pb := ProgressBar.new(); pb.custom_minimum_size = Vector2(130, 16); pb.show_percentage = false
		var st := StyleBoxFlat.new(); st.bg_color = k[2]; st.set_corner_radius_all(3)
		pb.add_theme_stylebox_override("fill", st)
		var bg := StyleBoxFlat.new(); bg.bg_color = Color(0, 0, 0, 0.45); bg.set_corner_radius_all(3)
		pb.add_theme_stylebox_override("background", bg)
		row.add_child(l); row.add_child(pb)
		row.visible = false
		sb.add_child(row)
		bars[k[0]] = [row, pb]
	_m17_box = HFlowContainer.new()
	_m17_box.add_theme_constant_override("h_separation", 10)
	_m17_box.add_theme_constant_override("v_separation", 4)
	_m17_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_place(_m17_box, 0.0, 1.0, 20, -180, 320, 26)
	_m17_box.grow_vertical = Control.GROW_DIRECTION_BEGIN
	root.add_child(_m17_box)
	# the post effect is the first child of the HUD root: every HUD element draws on top of it
	_m17_rect = ColorRect.new()
	_m17_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	_m17_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var sh := Shader.new(); sh.code = M17_FX_SHADER
	_m17_mat = ShaderMaterial.new(); _m17_mat.shader = sh
	_m17_rect.material = _m17_mat
	_m17_rect.visible = false
	root.add_child(_m17_rect)
	root.move_child(_m17_rect, 0)

func _m17_item(id: String) -> Control:
	var info: Array = M17_FX_INFO.get(id, [id, "", Color.WHITE])
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 4)
	h.tooltip_text = "%s. %s" % [info[0], info[1]]
	h.mouse_filter = Control.MOUSE_FILTER_PASS
	var ic := M17Icon.new()
	ic.kind = id
	ic.col = info[2]
	ic.custom_minimum_size = Vector2(24, 24)
	ic.mouse_filter = Control.MOUSE_FILTER_IGNORE
	h.add_child(ic)
	var l := Label.new(); l.text = info[0]
	l.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	l.add_theme_font_size_override("font_size", 14)
	l.add_theme_color_override("font_color", (info[2] as Color).lerp(Color.WHITE, 0.35))
	l.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.9)); l.add_theme_constant_override("outline_size", 4)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	h.add_child(l)
	return h

func m17_has_icon(id: String) -> bool:
	return _m17_items.has(id)

func _m17_update_status(dt: float) -> void:
	if _m17_box == null: return
	var fx: Array = player.m17_effects()
	if fx != _m17_list:
		_m17_list = fx.duplicate()
		for id in _m17_items.keys():
			if not id in fx:
				var old: Control = _m17_items[id]
				_m17_box.remove_child(old); old.queue_free()
				_m17_items.erase(id)
		for i in fx.size():
			var id: String = fx[i]
			if not _m17_items.has(id):
				_m17_items[id] = _m17_item(id)
				_m17_box.add_child(_m17_items[id])
			_m17_box.move_child(_m17_items[id], i)
	_m17_t += dt
	if _m17_items.has("bleed"): _m17_items["bleed"].modulate.a = 0.65 + 0.35 * sin(_m17_t * 4.4)
	bars["energy"][1].value = player.energy
	bars["energy"][0].visible = player.energy < 50.0
	bars["warmth"][1].value = player.warmth
	bars["warmth"][0].visible = player.warmth < 70.0
	# keep the icons just above the stat column (it grows upward when more bars show)
	var sb: Control = bars["health"][0].get_parent()
	var top: float = minf(sb.offset_top, sb.offset_bottom - sb.get_combined_minimum_size().y)
	_m17_box.offset_bottom = top - 6.0
	_m17_box.offset_top = _m17_box.offset_bottom - 26.0
	# screen effects, eased in and out
	var k := minf(dt * 1.5, 1.0)
	_m17_kb = lerpf(_m17_kb, 1.0 if player.fx_bleed > 0.0 else 0.0, k)
	_m17_kc = lerpf(_m17_kc, clampf((50.0 - player.warmth) / 50.0, 0.0, 1.0), k)
	_m17_ks = lerpf(_m17_ks, 1.0 if player.fx_food_poison > 0.0 else (0.45 if player.poison > 0.0 or player.fx_lion > 0.0 else 0.0), k * 0.5)   # --- M19 hazards: + lionfish venom
	# --- M19 hazards: the burn glows at the edges, flaring up on each new sting
	if int(player.m19_sting_n) != _m19_sting_n:
		_m19_sting_n = int(player.m19_sting_n)
		_m19_kj = maxf(_m19_kj, 1.0)
	_m19_kj = lerpf(_m19_kj, 0.55 if player.fx_jelly > 0.0 else 0.0, k * 0.6)
	var blur: float = player.m17_blur
	var blink: float = player.m17_blink
	var on: bool = not player.dead and (_m17_kb > 0.01 or _m17_kc > 0.01 or _m17_ks > 0.01 or blur > 0.01 or blink > 0.01 or _m19_kj > 0.01)   # --- M19 hazards: + burn
	_m17_rect.visible = on
	if on:
		_m17_mat.set_shader_parameter("bleed", _m17_kb)
		_m17_mat.set_shader_parameter("cold", _m17_kc)
		_m17_mat.set_shader_parameter("sick", _m17_ks)
		_m17_mat.set_shader_parameter("blur", blur)
		_m17_mat.set_shader_parameter("blink", blink)
		_m17_mat.set_shader_parameter("tm", _m17_t)
		_m17_mat.set_shader_parameter("aspect", root.size.x / maxf(root.size.y, 1.0))
		_m17_mat.set_shader_parameter("sting", _m19_kj)   # --- M19 hazards

## The sleep overlay for a short daytime rest in a bed (its own text, restored afterwards).
func m17_show_rest(v: bool) -> void:
	var sl: Label = null
	for c in sleep_rect.get_children():
		if c is Label: sl = c; break
	if sl:
		if v:
			if _m17_sleep_txt == "": _m17_sleep_txt = sl.text
			sl.text = "Вы отдыхаете…\nE — встать"
		elif _m17_sleep_txt != "":
			sl.text = _m17_sleep_txt
			_m17_sleep_txt = ""
	sleep_rect.visible = v

## Small round status icon drawn with lines (no textures needed).
class M17Icon extends Control:
	var kind := ""
	var col := Color.WHITE

	func _draw() -> void:
		var c := size * 0.5
		var r := minf(size.x, size.y) * 0.5
		var bg := Color(0.05, 0.07, 0.09, 0.75)
		draw_circle(c, r, bg)
		draw_arc(c, r - 1.0, 0.0, TAU, 32, col, 1.5, true)
		var s := r * 0.58
		match kind:
			"bleed", "wet":   # a drop
				draw_circle(c + Vector2(0, s * 0.3), s * 0.58, col)
				draw_colored_polygon(PackedVector2Array([c + Vector2(0, -s * 1.05), c + Vector2(-s * 0.55, s * 0.2), c + Vector2(s * 0.55, s * 0.2)]), col)
			"food_poison":   # queasy waves
				for j in 3:
					var pts := PackedVector2Array()
					var y := c.y + (j - 1) * s * 0.62
					for i in 9:
						pts.append(Vector2(c.x - s + 2.0 * s * i / 8.0, y + sin(i * 1.4 + j) * s * 0.2))
					draw_polyline(pts, col, 1.6, true)
			"venom":   # two fangs and a drop
				for sx in [-1.0, 1.0]:
					var bx: float = c.x + sx * s * 0.42
					draw_colored_polygon(PackedVector2Array([Vector2(bx - s * 0.3, c.y - s * 0.75), Vector2(bx + s * 0.3, c.y - s * 0.75), Vector2(bx, c.y + s * 0.5)]), col)
				draw_circle(c + Vector2(0, s * 0.85), s * 0.17, col)
			"fracture":   # a bone with a crack
				var a := c + Vector2(-s * 0.72, s * 0.72)
				var b := c + Vector2(s * 0.72, -s * 0.72)
				draw_line(a, b, col, s * 0.36, true)
				var n := (b - a).normalized().orthogonal() * s * 0.2
				for e in [a, b]:
					draw_circle(e + n, s * 0.24, col)
					draw_circle(e - n, s * 0.24, col)
				draw_polyline(PackedVector2Array([c + Vector2(-s * 0.3, -s * 0.3), c + Vector2(0.0, -s * 0.05), c + Vector2(-s * 0.1, s * 0.1), c + Vector2(s * 0.3, s * 0.3)]), bg.lightened(0.1), 1.8, true)
			"cold":   # a snowflake
				for i in 3:
					var d := Vector2.from_angle(PI / 2.0 + PI / 3.0 * i) * s
					draw_line(c - d, c + d, col, 1.6, true)
					for e in [d, -d]:
						var tip: Vector2 = c + e * 0.6
						draw_line(tip, tip + (e as Vector2).rotated(0.75) * 0.35, col, 1.3, true)
						draw_line(tip, tip + (e as Vector2).rotated(-0.75) * 0.35, col, 1.3, true)
			"tired":   # Zz
				for z in [[Vector2(-0.75, -0.6), 0.75], [Vector2(0.15, 0.05), 0.5]]:
					var o: Vector2 = c + (z[0] as Vector2) * s
					var w: float = float(z[1]) * s * 1.1
					draw_polyline(PackedVector2Array([o, o + Vector2(w, 0), o + Vector2(0, w), o + Vector2(w, w)]), col, 1.8, true)
			# --- M19 hazards
			"jelly":   # a bell with hanging tentacles
				draw_arc(c + Vector2(0, -s * 0.05), s * 0.62, PI, TAU, 14, col, 1.8, true)
				draw_line(c + Vector2(-s * 0.62, -s * 0.05), c + Vector2(s * 0.62, -s * 0.05), col, 1.6, true)
				for i in 4:
					var x0: float = c.x + (i - 1.5) * s * 0.34
					var pts := PackedVector2Array()
					for j in 5:
						pts.append(Vector2(x0 + sin(j * 1.6 + i) * s * 0.1, c.y + s * (0.05 + 0.2 * j)))
					draw_polyline(pts, col, 1.3, true)
			"spines":   # an urchin: a ball with spines
				var uc := c + Vector2(0, s * 0.25)
				draw_circle(uc, s * 0.38, col)
				for i in 9:
					var d := Vector2.from_angle(PI + PI * (i + 0.5) / 9.0)
					draw_line(uc + d * s * 0.3, uc + d * s * 1.05, col, 1.3, true)
			"lion":   # a fan of spines over a small fish
				var fc := c + Vector2(-s * 0.1, s * 0.15)
				for i in 5:
					draw_line(fc, fc + Vector2.from_angle(-PI * 0.85 + i * PI * 0.17) * s * 0.95, col, 1.4, true)
				draw_colored_polygon(PackedVector2Array([c + Vector2(-s * 0.75, s * 0.3), c + Vector2(s * 0.35, s * 0.05), c + Vector2(s * 0.35, s * 0.55)]), col)
				draw_colored_polygon(PackedVector2Array([c + Vector2(s * 0.35, s * 0.3), c + Vector2(s * 0.85, s * 0.0), c + Vector2(s * 0.85, s * 0.6)]), col)
			# --- end M19 hazards
			_:
				draw_circle(c, s * 0.4, col)

# ------------------------------------------------------------------ M18 skills
# --- M18 skills
## The skills window (K, or the "Навыки" buttons in the journal and the inventory): a card per skill with its
## icon, level, a bar of the experience towards the next level and the bonus it gives now in plain Russian (the
## next level's bonus in the card's tooltip). Built once; the values are refreshed when it opens and twice a second
## while it is open. Esc or K closes it like every other window.
const Skills := preload("res://scripts/skills.gd")
var skills_panel: Control = null
var _m18_rows := {}            # skill id -> {"card", "lvl", "bar", "xp", "bonus"}
var _m18_total: Label

func _m18_make_skills() -> void:
	skills_panel = _window("Навыки (K)", Vector2(1010, 640))
	var v: VBoxContainer = skills_panel.get_node("V")
	v.add_theme_constant_override("separation", 10)
	var tip := Label.new()
	tip.text = "Навыки растут от дела. У каждого 10 уровней, и каждый уровень даёт небольшой бонус. После гибели навыки остаются с вами."
	tip.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART; tip.custom_minimum_size = Vector2(970, 0)
	tip.add_theme_font_size_override("font_size", 13)
	tip.add_theme_color_override("font_color", Color(0.85, 0.88, 0.9))
	v.add_child(tip)
	var g := GridContainer.new(); g.columns = 2
	g.add_theme_constant_override("h_separation", 12); g.add_theme_constant_override("v_separation", 10)
	v.add_child(g)
	for id in Skills.ORDER:
		g.add_child(_m18_skill_card(id))
	var foot := HBoxContainer.new(); foot.add_theme_constant_override("separation", 14)
	v.add_child(foot)
	_m18_total = Label.new(); _m18_total.add_theme_font_size_override("font_size", 15)
	_m18_total.add_theme_color_override("font_color", Color(1.0, 0.88, 0.6))
	_m18_total.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_m18_total.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	foot.add_child(_m18_total)
	var hint := Label.new(); hint.text = "K или Esc — закрыть"
	hint.add_theme_font_size_override("font_size", 13); hint.add_theme_color_override("font_color", Color(0.7, 0.74, 0.78))
	hint.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	foot.add_child(hint)
	var jb := Button.new(); jb.text = "Журнал (J)"
	jb.pressed.connect(open_journal)
	foot.add_child(jb)
	var tm := Timer.new(); tm.wait_time = 0.5; tm.autostart = true
	tm.timeout.connect(_m18_skills_timer)
	skills_panel.add_child(tm)
	# the way in from the journal and the inventory
	var lq: Control = journal_quests.get_parent()
	var sp := Control.new(); sp.size_flags_vertical = Control.SIZE_EXPAND_FILL
	lq.add_child(sp)
	lq.add_child(_m18_skills_button())
	players_label.get_parent().add_child(_m18_skills_button())

func _m18_skills_timer() -> void:
	if skills_panel.visible: m18_refresh_skills()
	if skills_panel.visible: _m19_skills_tips()   # --- M19 UI: compact cards keep their "experience from" line in the tooltip

func _m18_skills_button() -> Button:
	var b := Button.new(); b.text = "Навыки (K)"
	b.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	b.custom_minimum_size = Vector2(150, 0)
	b.pressed.connect(m18_open_skills)
	return b

func _m18_skill_card(id: String) -> Control:
	var info: Dictionary = Skills.INFO[id]
	var col: Color = info["col"]
	var card := PanelContainer.new()
	var st := StyleBoxFlat.new()
	st.bg_color = Color(1, 1, 1, 0.045)
	st.border_color = Color(col.r, col.g, col.b, 0.35)
	st.border_width_left = 3
	st.set_corner_radius_all(6)
	st.content_margin_left = 10; st.content_margin_right = 12; st.content_margin_top = 8; st.content_margin_bottom = 8
	card.add_theme_stylebox_override("panel", st)
	card.custom_minimum_size = Vector2(486, 116)
	card.mouse_filter = Control.MOUSE_FILTER_PASS
	var h := HBoxContainer.new(); h.add_theme_constant_override("separation", 12)
	card.add_child(h)
	var ic := M18SkillIcon.new()
	ic.kind = id; ic.col = col
	ic.custom_minimum_size = Vector2(44, 44)
	ic.size_flags_vertical = Control.SIZE_SHRINK_BEGIN
	ic.mouse_filter = Control.MOUSE_FILTER_IGNORE
	h.add_child(ic)
	var v := VBoxContainer.new(); v.add_theme_constant_override("separation", 3)
	v.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	h.add_child(v)
	var top := HBoxContainer.new()
	v.add_child(top)
	var nm := Label.new(); nm.text = str(info["name"])
	nm.add_theme_font_size_override("font_size", 19)
	nm.add_theme_color_override("font_color", col.lerp(Color.WHITE, 0.45))
	nm.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	top.add_child(nm)
	var lv := Label.new(); lv.add_theme_font_size_override("font_size", 16)
	lv.add_theme_color_override("font_color", Color(1.0, 0.88, 0.6))
	top.add_child(lv)
	var row := HBoxContainer.new(); row.add_theme_constant_override("separation", 10)
	v.add_child(row)
	var pb := ProgressBar.new(); pb.show_percentage = false
	pb.custom_minimum_size = Vector2(0, 12); pb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	pb.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	var fill := StyleBoxFlat.new(); fill.bg_color = col; fill.set_corner_radius_all(3)
	pb.add_theme_stylebox_override("fill", fill)
	var bg := StyleBoxFlat.new(); bg.bg_color = Color(0, 0, 0, 0.45); bg.set_corner_radius_all(3)
	pb.add_theme_stylebox_override("background", bg)
	row.add_child(pb)
	var xl := Label.new(); xl.add_theme_font_size_override("font_size", 13)
	xl.add_theme_color_override("font_color", Color(0.8, 0.84, 0.88))
	xl.custom_minimum_size = Vector2(118, 0); xl.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	row.add_child(xl)
	var bl := Label.new(); bl.add_theme_font_size_override("font_size", 14)
	bl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	bl.custom_minimum_size = Vector2(400, 0)
	v.add_child(bl)
	var sl := Label.new(); sl.text = str(info["src"])
	sl.add_theme_font_size_override("font_size", 12)
	sl.add_theme_color_override("font_color", Color(0.62, 0.66, 0.7))
	sl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	sl.custom_minimum_size = Vector2(400, 0)
	v.add_child(sl)
	_m18_rows[id] = {"card": card, "lvl": lv, "bar": pb, "xp": xl, "bonus": bl}
	return card

func m18_refresh_skills() -> void:
	if player == null or skills_panel == null: return
	var total := 0
	for id in Skills.ORDER:
		var r: Dictionary = _m18_rows[id]
		var xp := float(player.skill_xp.get(id, 0.0))
		var l := Skills.level_for(xp)
		total += l
		var pr: Array = Skills.progress(xp)
		var pb: ProgressBar = r["bar"]
		if l >= Skills.MAX_LEVEL:
			(r["lvl"] as Label).text = "Уровень %d (макс.)" % l
			pb.max_value = 1.0; pb.value = 1.0
			(r["xp"] as Label).text = "%d опыта" % int(xp)
		else:
			(r["lvl"] as Label).text = "Уровень %d" % l
			pb.max_value = float(pr[1]); pb.value = float(pr[0])
			(r["xp"] as Label).text = "%d / %d опыта" % [int(pr[0]), int(pr[1])]
		var bt := Skills.bonus_text(id, l)
		var bl: Label = r["bonus"]
		bl.text = ("Бонус: " + bt) if bt != "" else "Бонусов пока нет: они появятся со 2-го уровня"
		bl.add_theme_color_override("font_color", Color(0.75, 0.95, 0.7) if bt != "" else Color(0.75, 0.75, 0.75))
		var nx := Skills.bonus_text(id, l + 1) if l < Skills.MAX_LEVEL else ""
		(r["card"] as Control).tooltip_text = ("На уровне %d: %s" % [l + 1, nx.substr(0, 1).to_lower() + nx.substr(1)]) if nx != "" else "Навык освоен полностью"
	_m18_total.text = "Сумма уровней: %d из %d" % [total, Skills.MAX_LEVEL * Skills.ORDER.size()]

func m18_open_skills() -> void:
	m18_refresh_skills()
	_set_menu(skills_panel, true)
	var h := skills_panel.get_combined_minimum_size().y   # centred on its real height (the bonus lines may wrap)
	skills_panel.offset_top = -h / 2.0; skills_panel.offset_bottom = h / 2.0
	m19_fit_skills()   # --- M19 UI: between the top line and the hotbar (compact cards on a 720 px high screen)
	m19_fit_skills.call_deferred()   # again once the wrapped lines have their real width

## The last HUD notice in the skill colour (level-ups stand out a little from item gains).
func m18_tint_last_note() -> void:
	if notes.get_child_count() == 0: return
	var l := notes.get_child(notes.get_child_count() - 1) as Label
	if l: l.add_theme_color_override("font_color", Color(1.0, 0.88, 0.6))

func m18_toggle_skills() -> void:
	if skills_panel.visible: _set_menu(skills_panel, false)
	else: m18_open_skills()

## Small round skill icon drawn with lines and shapes (no textures), in the style of the status icons.
class M18SkillIcon extends Control:
	var kind := ""
	var col := Color.WHITE

	func _draw() -> void:
		var c := size * 0.5
		var r := minf(size.x, size.y) * 0.5
		var bg := Color(0.05, 0.07, 0.09, 0.85)
		draw_circle(c, r, bg)
		draw_arc(c, r - 1.0, 0.0, TAU, 40, col, 1.6, true)
		var s := r * 0.56
		match kind:
			"fitness":   # a heart with a pulse line
				draw_circle(c + Vector2(-s * 0.4, -s * 0.22), s * 0.44, col)
				draw_circle(c + Vector2(s * 0.4, -s * 0.22), s * 0.44, col)
				draw_colored_polygon(PackedVector2Array([c + Vector2(-s * 0.82, -s * 0.05), c + Vector2(s * 0.82, -s * 0.05), c + Vector2(0, s * 0.85)]), col)
				draw_polyline(PackedVector2Array([c + Vector2(-s * 1.05, s * 0.05), c + Vector2(-s * 0.4, s * 0.05), c + Vector2(-s * 0.2, -s * 0.38),
					c + Vector2(s * 0.08, s * 0.4), c + Vector2(s * 0.3, s * 0.05), c + Vector2(s * 1.05, s * 0.05)]), bg, 2.0, true)
			"swimming":   # a swimmer's head above two waves
				draw_circle(c + Vector2(s * 0.25, -s * 0.55), s * 0.24, col)
				for j in 2:
					var pts := PackedVector2Array()
					var y := c.y + s * (0.05 + 0.5 * j)
					for i in 13:
						var f := i / 12.0
						pts.append(Vector2(c.x - s + 2.0 * s * f, y + sin(f * TAU * 1.5) * s * 0.16))
					draw_polyline(pts, col, 2.0, true)
			"hunting":   # a spear
				var a := c + Vector2(-s * 0.85, s * 0.85)
				var tip := c + Vector2(s * 0.95, -s * 0.95)
				var d := (tip - a).normalized()
				var n := d.orthogonal()
				draw_line(a, tip - d * s * 0.5, col, 2.2, true)
				draw_colored_polygon(PackedVector2Array([tip, tip - d * s * 0.62 + n * s * 0.24, tip - d * s * 0.5, tip - d * s * 0.62 - n * s * 0.24]), col)
				draw_line(a + d * s * 0.12 + n * s * 0.2, a + d * s * 0.12 - n * s * 0.2, col, 1.6, true)
			"fishing":   # a hook
				var x := c.x + s * 0.32
				draw_arc(Vector2(x, c.y - s * 0.82), s * 0.14, 0.0, TAU, 12, col, 1.6, true)
				draw_line(Vector2(x, c.y - s * 0.68), Vector2(x, c.y + s * 0.3), col, 2.2, true)
				draw_arc(Vector2(c.x - s * 0.05, c.y + s * 0.3), s * 0.37, 0.0, PI, 16, col, 2.2, true)
				var bx := c.x - s * 0.42
				draw_line(Vector2(bx, c.y + s * 0.3), Vector2(bx, c.y - s * 0.12), col, 2.2, true)
				draw_line(Vector2(bx, c.y - s * 0.12), Vector2(bx + s * 0.22, c.y + s * 0.08), col, 1.8, true)
			"foraging":   # a leaf with its midrib and stem
				var a := c + Vector2(-s * 0.7, s * 0.7)
				var b := c + Vector2(s * 0.85, -s * 0.85)
				var n := (b - a).normalized().orthogonal()
				var pts := PackedVector2Array()
				for i in 17: pts.append(a.lerp(b, i / 16.0) + n * sin(i / 16.0 * PI) * s * 0.5)
				for i in range(15, 0, -1): pts.append(a.lerp(b, i / 16.0) - n * sin(i / 16.0 * PI) * s * 0.5)
				draw_colored_polygon(pts, col)
				draw_line(a, b - (b - a) * 0.12, bg, 1.6, true)
				draw_line(a, a + Vector2(-s * 0.3, s * 0.3), col, 2.0, true)
			"crafting":   # a hammer
				var h0 := c + Vector2(-s * 0.75, s * 0.85)
				var h1 := c + Vector2(s * 0.3, -s * 0.2)
				draw_line(h0, h1, col, 3.0, true)
				var d := (h1 - h0).normalized()
				var n := d.orthogonal()
				var hc := h1 + d * s * 0.12
				draw_colored_polygon(PackedVector2Array([hc + n * s * 0.6 + d * s * 0.2, hc - n * s * 0.45 + d * s * 0.2,
					hc - n * s * 0.45 - d * s * 0.2, hc + n * s * 0.6 - d * s * 0.2]), col)
			"cooking":   # a flame
				var base := c + Vector2(0, s * 0.35)
				draw_circle(base, s * 0.55, col)
				draw_colored_polygon(PackedVector2Array([c + Vector2(s * 0.08, -s * 1.0), base + Vector2(-s * 0.53, -s * 0.12), base + Vector2(s * 0.53, -s * 0.12)]), col)
				draw_circle(base + Vector2(0, s * 0.12), s * 0.26, bg)
				draw_colored_polygon(PackedVector2Array([base + Vector2(0, -s * 0.5), base + Vector2(-s * 0.25, s * 0.06), base + Vector2(s * 0.25, s * 0.06)]), bg)
			_:
				draw_circle(c, s * 0.4, col)
# --- end M18 skills

# ================================================================== M19 spyglass: the eyepiece
# --- M19 spyglass
## While the local player looks through the spyglass (player.m19s_mask()): black closes in from the screen edges to a
## round field of view with a thin brass rim lit from the upper left, a slight colour fringe and darkening towards the
## rim (the screen is read through a back buffer copy placed after the status effect pass, so those stay visible), the
## crosshair hidden; under the centre a small arc fills while the view rests on something not yet on the chart, with a
## one-line caption. Built the first time the spyglass is raised (no HUD exists on the dedicated server).
const M19S_SHADER := """
shader_type canvas_item;
uniform sampler2D screen_tex : hint_screen_texture, filter_linear;
uniform float amt = 0.0;
uniform float rad = 0.45;
uniform float aspect = 1.78;
uniform vec2 ctr = vec2(0.5, 0.5);
void fragment() {
	vec2 p = (SCREEN_UV - ctr) * vec2(aspect, 1.0);
	float l = length(p);
	float r = l / rad;
	vec2 dir = l > 0.00001 ? p / l : vec2(0.0, 1.0);
	float aa = max(fwidth(r), 0.0005) * 1.2;
	// the lens: a faint colour fringe right at the edge, a soft darkening towards the rim; the optics lift the
	// contrast of the hazy distance a little; old glass a touch warm
	float fr = smoothstep(0.72, 1.0, r);
	vec2 off = dir / vec2(aspect, 1.0) * fr * fr * 0.0028 * amt;
	vec3 col = vec3(texture(screen_tex, SCREEN_UV + off).r, texture(screen_tex, SCREEN_UV).g, texture(screen_tex, SCREEN_UV - off).b);
	float lum = dot(col, vec3(0.299, 0.587, 0.114));
	vec3 crisp = clamp((col - vec3(0.55)) * 1.22 + vec3(0.55), 0.0, 1.0);
	crisp = mix(vec3(dot(crisp, vec3(0.299, 0.587, 0.114))), crisp, 1.12);
	col = mix(col, crisp, 0.85 * amt * (1.0 - smoothstep(0.25, 0.95, lum - 0.2)));
	col *= 1.0 - 0.45 * smoothstep(0.55, 1.0, r) * amt;
	col = mix(col, col * vec3(1.03, 1.0, 0.94), 0.6 * amt);
	// the aged brass rim (rounded, lit from the upper left), then the dark inside of the tube
	float w = 0.022;
	float inner = smoothstep(1.0 - aa, 1.0 + aa, r);
	float outer = smoothstep(1.0 + w - aa, 1.0 + w + aa, r);
	float lit = 0.5 + 0.5 * dot(dir, normalize(vec2(-0.55, -0.85)));
	float t = clamp((r - 1.0) / w, 0.0, 1.0);
	float bevel = sin(t * 3.14159);
	vec3 brass = mix(vec3(0.09, 0.06, 0.03), vec3(0.6, 0.46, 0.24), (0.15 + 0.85 * lit) * bevel);
	brass += vec3(0.22, 0.18, 0.1) * pow(lit, 14.0) * bevel;
	vec3 tube = vec3(0.018, 0.015, 0.012) * (1.0 + 1.2 * lit * exp(-max(r - 1.0 - w, 0.0) * 16.0));
	vec3 res = mix(col, brass, inner);
	res = mix(res, tube, outer);
	COLOR = vec4(res, 1.0);
}
"""
const M19S_RAD := 0.43           # the field of view's radius, in screen heights
var _m19s_rect: ColorRect = null
var _m19s_bbc: BackBufferCopy
var _m19s_mat: ShaderMaterial
var _m19s_cap: Label
var _m19s_arc: M19SpyArc
var _m19s_cross: Control
var m19s_shown := 0.0             # mask strength drawn this frame (tests)

func _m19s_make() -> void:
	_m19s_bbc = BackBufferCopy.new()
	_m19s_bbc.copy_mode = BackBufferCopy.COPY_MODE_VIEWPORT
	_m19s_bbc.visible = false
	root.add_child(_m19s_bbc)
	_m19s_rect = ColorRect.new()
	_m19s_rect.name = "M19Eyepiece"
	_m19s_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	_m19s_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var sh := Shader.new(); sh.code = M19S_SHADER
	_m19s_mat = ShaderMaterial.new(); _m19s_mat.shader = sh
	_m19s_rect.material = _m19s_mat
	_m19s_rect.visible = false
	root.add_child(_m19s_rect)
	# above the status effect pass, below every other HUD element
	var at := _m17_rect.get_index() + 1 if _m17_rect != null else 0
	root.move_child(_m19s_bbc, at)
	root.move_child(_m19s_rect, at + 1)
	_m19s_arc = M19SpyArc.new()
	_m19s_arc.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_m19s_arc.visible = false
	root.add_child(_m19s_arc)
	_m19s_cap = _label("", 16, Control.PRESET_CENTER)
	_m19s_cap.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_m19s_cap.add_theme_color_override("font_color", Color(0.96, 0.9, 0.74))
	_m19s_cap.visible = false
	for c in root.get_children():
		if c is ColorRect and (c as ColorRect).size == Vector2(4, 4): _m19s_cross = c

## Per frame (from _process).
func _m19s_hud(_dt: float) -> void:
	var m: float = player.m19s_mask() if player.has_method("m19s_mask") else 0.0
	if player.dead: m = 0.0
	if _m19s_rect == null:
		if m <= 0.0: return
		_m19s_make()
	var on := m > 0.0
	_m19s_rect.visible = on
	_m19s_bbc.visible = on
	if _m19s_cross: _m19s_cross.visible = m < 0.3
	m19s_shown = m
	var vs := root.size
	var aspect := vs.x / maxf(vs.y, 1.0)
	var big := sqrt(aspect * aspect + 1.0) * 0.5 + 0.06   # at 0 the rim is outside the screen
	var e := 1.0 - (1.0 - m) * (1.0 - m)
	var rad := lerpf(big, M19S_RAD, e)
	if on:
		_m19s_mat.set_shader_parameter("amt", m)
		_m19s_mat.set_shader_parameter("rad", rad)
		_m19s_mat.set_shader_parameter("aspect", aspect)
	var full := m > 0.95
	var prog: float = player.m19s_prog
	var info: String = player.m19s_info
	_m19s_arc.visible = full and prog >= 0.0
	_m19s_cap.visible = full and info != ""
	var cy := vs.y * (0.5 + M19S_RAD * 0.72)
	if _m19s_arc.visible:
		_m19s_arc.prog = prog
		_m19s_arc.position = Vector2(vs.x * 0.5 - 13.0, cy - 13.0)
		_m19s_arc.size = Vector2(26, 26)
		_m19s_arc.queue_redraw()
	if _m19s_cap.visible:
		_m19s_cap.text = info
		_place(_m19s_cap, 0.5, 0.0, -300.0, cy + 16.0, 600.0, 26.0)

## A small ring that fills while the view rests on something new.
class M19SpyArc extends Control:
	var prog := 0.0
	func _draw() -> void:
		var c := size * 0.5
		var r := minf(size.x, size.y) * 0.5 - 2.0
		draw_arc(c, r, 0.0, TAU, 40, Color(0.0, 0.0, 0.0, 0.45), 4.0, true)
		draw_arc(c, r, 0.0, TAU, 40, Color(0.96, 0.9, 0.74, 0.25), 1.5, true)
		if prog > 0.0: draw_arc(c, r, -PI / 2.0, -PI / 2.0 + TAU * clampf(prog, 0.0, 1.0), 40, Color(0.98, 0.84, 0.5, 0.95), 2.5, true)
# --- end M19 spyglass

# ================================================================== M19 UI: windows between the top line and the hotbar
# --- M19 UI
## The skills window and the chart keep clear of the hotbar (and of the quest line and compass along the top) at any
## window size from 1280x720 up: m19_free_rect() is the room between them. The skills window centres in it and, when
## its cards do not fit (720 px high screens), goes compact: the "experience from" line of each card moves into the
## card's tooltip and the tip line under the title is hidden.
const M19_TOP := 58.0               # below the quest line and the compass
const M19_HOTBAR_GAP := 6.0         # kept free above the item name over the hotbar
var m19_skills_compact := false     # the skills window is in its compact layout (tests)

func m19_free_rect() -> Rect2:
	var vs := root.get_viewport_rect().size if root.is_inside_tree() else Vector2(1600, 900)
	var bottom := vs.y - SLOT - 46.0 - M19_HOTBAR_GAP   # the selected item's name sits just over the hotbar
	return Rect2(0.0, M19_TOP, vs.x, bottom - M19_TOP)

## The chart in the free room, centred in it (as tall as M18 made it, or what fits).
func m19_fit_map(w: float, h: float) -> void:
	var fr := m19_free_rect()
	if fr.size.y < 300.0: return   # a tiny window (the headless tests): M18's centred minimum size stays
	h = minf(h, fr.size.y)
	_place(map_panel, 0.5, 0.0, -w / 2.0, fr.position.y + maxf((fr.size.y - h) / 2.0, 0.0), w, h)

## The hotbar's top edge on screen (tests).
func m19_hotbar_top() -> float:
	return hotbar.get_global_rect().position.y

func _m19_skills_layout(compact: bool) -> void:
	m19_skills_compact = compact
	var v: VBoxContainer = skills_panel.get_node("V")
	if v.get_child_count() > 1: v.get_child(1).visible = not compact   # the tip line
	v.add_theme_constant_override("separation", 6 if compact else 10)
	for id in _m18_rows:
		var card: Control = _m18_rows[id]["card"]
		var cv: Node = card.get_child(0).get_child(1)
		var src: Label = cv.get_child(cv.get_child_count() - 1) as Label
		if src: src.visible = not compact
		card.custom_minimum_size.y = 92.0 if compact else 116.0

## Compact cards: the experience sources stay one hover away (refreshes rewrite the tooltip, so this follows them).
func _m19_skills_tips() -> void:
	if not m19_skills_compact: return
	for id in _m18_rows:
		var card: Control = _m18_rows[id]["card"]
		var tt := str(card.tooltip_text)
		var src := str(Skills.INFO[id]["src"])
		if not tt.contains(src): card.tooltip_text = (tt + "\n" + src) if tt != "" else src

func m19_fit_skills() -> void:
	if skills_panel == null or not skills_panel.visible: return
	var fr := m19_free_rect()
	_m19_skills_layout(false)
	var h := skills_panel.get_combined_minimum_size().y
	if h > fr.size.y:
		_m19_skills_layout(true)
		h = skills_panel.get_combined_minimum_size().y
	_m19_skills_tips()
	var w := maxf(skills_panel.offset_right - skills_panel.offset_left, skills_panel.get_combined_minimum_size().x)
	var vs := root.get_viewport_rect().size
	var top := clampf((vs.y - h) / 2.0, fr.position.y, maxf(fr.end.y - h, fr.position.y))
	if h > fr.size.y: top = maxf((vs.y - h) / 2.0, 4.0)   # nothing fits: centred, whatever it covers
	_place(skills_panel, 0.5, 0.0, -w / 2.0, top, w, h)
# --- end M19 UI
