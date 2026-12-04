extends CanvasLayer
## In-game HUD and menus (inventory/crafting, build menu, chest, stations, pause, death).
## --- M20 UI: Classic survival HUD in unified "Dark Wood & Sailcloth" theme (UiTheme).

const UiTheme := preload("res://scripts/ui_theme.gd")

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

# --- M20 UI: new HUD widgets
var stat_panel: PanelContainer
var hotbar_tray: PanelContainer
var compass_pill: PanelContainer
var quest_card: PanelContainer
var build_info_pill: PanelContainer
var crosshair: UiTheme.Crosshair
var hint_pill: PanelContainer
var hint_key_badge: Label
var hint_icon: UiTheme.ActionIcon
var drop_zone: M20DropZone
var station_panel: Control
var station_ref := {}
var station_body: VBoxContainer
var station_title_lbl: Label
var _m20_station_acc := 0.0
var _m20_craft_cat := "Все"
var _m20_craft_search := ""
var _m20_craft_search_edit: LineEdit
var _m20_craft_cat_bar: HFlowContainer
var _m20_build_cat := "Все"
var _m20_build_cat_bar: HFlowContainer
var _m20_build_grid: GridContainer
var _m20_build_preview_icon: TextureRect
var _m20_build_preview_title: Label
var _m20_build_preview_info: Label
var _m20_build_hover := ""
var _m20_pause_tabs: TabContainer
var _m20_pause_help: Label
var _m20_chest_grid: GridContainer
var _m20_chest_inv_grid: GridContainer
var _m20_chest_inv_slots := []
var _m20_last_vp := Vector2.ZERO
var _m20_last_hint := "__init__"
# --- end M20 UI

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
	root.theme = UiTheme.get_theme()   # --- M20 UI: single unified theme for all HUD & windows
	add_child(root)
	under_rect = _rect(Color(0.0, 0.25, 0.35, 0.45)); under_rect.visible = false
	damage_rect = _rect(Color(0.8, 0.0, 0.0, 0.0))

	# --- M20 UI: contextual crosshair
	crosshair = UiTheme.Crosshair.new()
	crosshair.size = Vector2(28, 28)
	_place(crosshair, 0.5, 0.5, -14, -14, 28, 28)
	crosshair.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(crosshair)

	# --- M20 UI: action prompt pill with icon and key badge
	hint_pill = PanelContainer.new()
	hint_pill.add_theme_stylebox_override("panel", UiTheme.make_hud_pill(0.82))
	hint_pill.mouse_filter = Control.MOUSE_FILTER_IGNORE
	hint_pill.visible = false
	_place(hint_pill, 0.5, 0.5, -360, 26, 720, 34)
	hint_pill.grow_horizontal = Control.GROW_DIRECTION_BOTH
	root.add_child(hint_pill)
	var hh := HBoxContainer.new()
	hh.alignment = BoxContainer.ALIGNMENT_CENTER
	hh.add_theme_constant_override("separation", 8)
	hh.mouse_filter = Control.MOUSE_FILTER_IGNORE
	hint_pill.add_child(hh)
	hint_icon = UiTheme.ActionIcon.new()
	hint_icon.custom_minimum_size = Vector2(20, 20)
	hint_icon.mouse_filter = Control.MOUSE_FILTER_IGNORE
	hh.add_child(hint_icon)
	hint_key_badge = Label.new()
	hint_key_badge.add_theme_font_size_override("font_size", 13)
	hint_key_badge.add_theme_color_override("font_color", UiTheme.BG_DEEP)
	hint_key_badge.add_theme_stylebox_override("normal", UiTheme._flat(UiTheme.TEXT_GOLD, UiTheme.BORDER_BRIGHT, 1, 4, 7, 1, 0))
	hint_key_badge.visible = false
	hint_key_badge.mouse_filter = Control.MOUSE_FILTER_IGNORE
	hh.add_child(hint_key_badge)
	hint = Label.new()
	hint.add_theme_font_size_override("font_size", 16)
	hint.add_theme_color_override("font_color", UiTheme.TEXT_CREAM)
	hint.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	hint.mouse_filter = Control.MOUSE_FILTER_IGNORE
	hh.add_child(hint)

	charge = ProgressBar.new(); charge.show_percentage = false
	_place(charge, 0.5, 0.5, -70, 68, 140, 10)
	charge.max_value = 1.0; charge.visible = false
	root.add_child(charge)

	# --- M20 UI: dark-wood translucent stat card with vector icons
	stat_panel = PanelContainer.new()
	stat_panel.add_theme_stylebox_override("panel", UiTheme.make_hud_pill(0.76))
	stat_panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_place(stat_panel, 0.0, 1.0, 16, -148, 250, 132)
	stat_panel.grow_vertical = Control.GROW_DIRECTION_BEGIN
	root.add_child(stat_panel)
	var sb := VBoxContainer.new()
	sb.add_theme_constant_override("separation", 6)
	sb.mouse_filter = Control.MOUSE_FILTER_IGNORE
	stat_panel.add_child(sb)
	for k in [
		["health", "Здоровье", Color(0.86, 0.24, 0.22)],
		["food", "Сытость", Color(0.94, 0.60, 0.18)],
		["water", "Вода", Color(0.24, 0.64, 0.96)],
		["energy", "Бодрость", Color(0.95, 0.82, 0.30)],
		["oxygen", "Воздух", Color(0.62, 0.92, 1.0)],
		["warmth", "Тепло", Color(1.0, 0.54, 0.26)],
	]:
		var row := _m20_stat_row(k[0], k[1], k[2])
		if k[0] == "oxygen" or k[0] == "warmth":
			row.visible = false
		sb.add_child(row)

	# --- M20 UI: hotbar inside dark-wood tray
	var hb_w := (SLOT + 5) * 9 + 12
	hotbar_tray = PanelContainer.new()
	hotbar_tray.add_theme_stylebox_override("panel", UiTheme._flat(Color(UiTheme.BG_DEEP.r, UiTheme.BG_DEEP.g, UiTheme.BG_DEEP.b, 0.80), UiTheme.BORDER_GOLD, 1, 9, 8, 6, 6))
	hotbar_tray.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_place(hotbar_tray, 0.5, 1.0, -hb_w / 2.0, -SLOT - 22, hb_w, SLOT + 12)
	root.add_child(hotbar_tray)
	hotbar = HBoxContainer.new()
	hotbar.add_theme_constant_override("separation", 5)
	hotbar.alignment = BoxContainer.ALIGNMENT_CENTER
	hotbar_tray.add_child(hotbar)
	for i in 9:
		var p := _slot_panel(i, true, "hotbar")
		hotbar.add_child(p); hot_slots.append(p)

	sel_label = _label("", 16, Control.PRESET_CENTER_BOTTOM)
	_place(sel_label, 0.5, 1.0, -450, -SLOT - 48, 900, 24)
	sel_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	sel_label.add_theme_color_override("font_color", UiTheme.TEXT_CREAM)

	build_info_pill = PanelContainer.new()
	build_info_pill.add_theme_stylebox_override("panel", UiTheme.make_hud_pill(0.80))
	build_info_pill.mouse_filter = Control.MOUSE_FILTER_IGNORE
	build_info_pill.visible = false
	_place(build_info_pill, 0.5, 1.0, -340, -SLOT - 106, 680, 50)
	root.add_child(build_info_pill)
	build_info = Label.new()
	build_info.add_theme_font_size_override("font_size", 15)
	build_info.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	build_info.mouse_filter = Control.MOUSE_FILTER_IGNORE
	build_info_pill.add_child(build_info)

	# --- M20 UI: notification stack (children remain styled Labels for M18 autotests)
	notes = VBoxContainer.new()
	notes.add_theme_constant_override("separation", 5)
	_place(notes, 1.0, 0.0, -436, 52, 420, 320)
	notes.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(notes)

	# --- M20 UI: top compass ribbon
	compass_pill = PanelContainer.new()
	compass_pill.add_theme_stylebox_override("panel", UiTheme.make_hud_pill(0.76))
	compass_pill.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_place(compass_pill, 0.5, 0.0, -240, 10, 480, 34)
	root.add_child(compass_pill)
	compass = Label.new()
	compass.add_theme_font_size_override("font_size", 16)
	compass.add_theme_color_override("font_color", UiTheme.TEXT_CREAM)
	compass.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	compass.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	compass.mouse_filter = Control.MOUSE_FILTER_IGNORE
	compass_pill.add_child(compass)

	# --- M20 UI: outside-window drop zone for dragging items out to drop them
	drop_zone = M20DropZone.new()
	drop_zone.hud_ref = self
	drop_zone.set_anchors_preset(Control.PRESET_FULL_RECT)
	drop_zone.visible = false
	drop_zone.mouse_filter = Control.MOUSE_FILTER_STOP
	root.add_child(drop_zone)

	_make_inventory(); _make_build_menu(); _make_chest(); _m20_make_station(); _make_pause(); _make_death()
	_make_research(); _make_map(); _make_story_ui(); _make_chat()
	sleep_rect = _rect(Color(0.0, 0.0, 0.05, 0.85)); sleep_rect.visible = false
	var sl := Label.new(); sl.text = "Вы спите… Ночь пройдёт, когда уснут все игроки.\n%s — встать" % Game.key_name("interact")
	sl.add_theme_font_size_override("font_size", 26)
	sl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_place(sl, 0.5, 0.5, -400, -40, 800, 90)
	sleep_rect.add_child(sl)
	_m17_make_status()   # --- M17 status effects: icons, screen effects
	_m18_make_skills()   # --- M18 skills: the skills window (K)

func _m20_stat_row(id: String, title: String, col: Color) -> HBoxContainer:
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 7)
	row.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var ic := UiTheme.StatIcon.new()
	ic.kind = id; ic.col = col
	ic.custom_minimum_size = Vector2(20, 20)
	ic.mouse_filter = Control.MOUSE_FILTER_IGNORE
	row.add_child(ic)
	var pb := ProgressBar.new()
	pb.custom_minimum_size = Vector2(158, 16)
	pb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	pb.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	pb.show_percentage = false
	pb.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var st := StyleBoxFlat.new(); st.bg_color = col; st.set_corner_radius_all(4)
	pb.add_theme_stylebox_override("fill", st)
	var bg := StyleBoxFlat.new(); bg.bg_color = Color(0.04, 0.03, 0.02, 0.72); bg.set_corner_radius_all(4)
	bg.border_color = Color(UiTheme.BORDER_DIM.r, UiTheme.BORDER_DIM.g, UiTheme.BORDER_DIM.b, 0.45); bg.set_border_width_all(1)
	pb.add_theme_stylebox_override("background", bg)
	row.add_child(pb)
	var vl := Label.new()
	vl.name = "Val"
	vl.text = "100"
	vl.custom_minimum_size = Vector2(32, 0)
	vl.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	vl.add_theme_font_size_override("font_size", 13)
	vl.add_theme_color_override("font_color", UiTheme.TEXT_MUTED)
	vl.mouse_filter = Control.MOUSE_FILTER_IGNORE
	row.add_child(vl)
	row.tooltip_text = title
	bars[id] = [row, pb, vl]
	return row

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
	l.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.88))
	l.add_theme_constant_override("outline_size", 4)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(l)
	return l

func _panel_style(alpha := 0.92) -> StyleBoxFlat:
	return UiTheme.make_window_style(alpha)

func _slot_panel(i: int, hot: bool, kind := "inv") -> M20Slot:
	var p := M20Slot.new()
	p.hud_ref = self
	p.slot_index = i
	p.slot_kind = kind
	p.is_hot = hot
	p.custom_minimum_size = Vector2(SLOT, SLOT)
	p.add_theme_stylebox_override("panel", UiTheme.make_slot_style(false, false, hot))
	var icon := TextureRect.new(); icon.name = "Icon"; icon.position = Vector2(4, 4); icon.size = Vector2(SLOT - 8, SLOT - 8)
	icon.expand_mode = TextureRect.EXPAND_IGNORE_SIZE; icon.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	icon.mouse_filter = Control.MOUSE_FILTER_IGNORE
	p.add_child(icon)
	var ab := Label.new(); ab.name = "Abbr"; ab.position = Vector2(4, 14); ab.size = Vector2(SLOT - 8, 24)
	ab.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	ab.add_theme_font_size_override("font_size", 12)
	ab.add_theme_color_override("font_outline_color", Color.BLACK); ab.add_theme_constant_override("outline_size", 3)
	ab.mouse_filter = Control.MOUSE_FILTER_IGNORE
	p.add_child(ab)
	var n := Label.new(); n.name = "Num"; n.position = Vector2(0, SLOT - 22); n.size = Vector2(SLOT - 5, 20)
	n.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	n.add_theme_font_size_override("font_size", 14)
	n.add_theme_color_override("font_color", UiTheme.TEXT_CREAM)
	n.add_theme_color_override("font_outline_color", Color.BLACK); n.add_theme_constant_override("outline_size", 4)
	n.mouse_filter = Control.MOUSE_FILTER_IGNORE
	p.add_child(n)
	# --- M22 farm: thin freshness strip along bottom of perishable food slots
	var sb := ColorRect.new(); sb.name = "SpoilBar"
	sb.anchor_top = 1.0; sb.anchor_bottom = 1.0; sb.anchor_left = 0.0; sb.anchor_right = 1.0
	sb.offset_left = 4; sb.offset_right = -4; sb.offset_top = -5; sb.offset_bottom = -2
	sb.mouse_filter = Control.MOUSE_FILTER_IGNORE; sb.visible = false
	p.add_child(sb)
	if hot:
		var k := Label.new(); k.name = "KeyNum"; k.text = str(i + 1); k.position = Vector2(5, 2)
		k.add_theme_font_size_override("font_size", 11)
		k.add_theme_color_override("font_color", UiTheme.TEXT_GOLD)
		k.modulate = Color(1, 1, 1, 0.72)
		k.mouse_filter = Control.MOUSE_FILTER_IGNORE
		p.add_child(k)
	return p

func _fill_slot(p: Control, s, show_controls := false) -> void:
	var icon: TextureRect = p.get_node("Icon")
	var ab: Label = p.get_node("Abbr")
	var n: Label = p.get_node("Num")
	var sb: ColorRect = p.get_node_or_null("SpoilBar")
	if p is M20Slot:
		(p as M20Slot).item_id = "" if s == null else str(s["id"])
		(p as M20Slot).item_n = 0 if s == null else int(s["n"])
	if s == null:
		icon.visible = false; ab.text = ""; n.text = ""
		if sb: sb.visible = false
		p.tooltip_text = ""
		return
	icon.visible = true
	var sid_s: String = str(s["id"])
	icon.texture = Items.icon(sid_s)
	var nm: String = Items.item_name(sid_s)
	ab.text = "" if icon.texture else nm.substr(0, 6)
	n.text = str(s["n"]) if int(s["n"]) > 1 else ""
	var dur := Items.spoil_duration(sid_s)
	var sp := float(s.get("spoil", 0.0))
	if sb:
		if dur > 0.0:
			sb.visible = true
			var fresh := clampf(1.0 - sp, 0.05, 1.0)
			sb.anchor_right = lerpf(0.08, 0.92, fresh)
			sb.color = Color(0.32, 0.78, 0.36, 0.9) if sp < 0.45 else (Color(0.92, 0.74, 0.24, 0.95) if sp < 0.78 else Color(0.88, 0.28, 0.22, 0.95))
		else:
			sb.visible = false
	p.tooltip_text = UiTheme.item_tooltip(sid_s, int(s["n"]), show_controls, sp if dur > 0.0 else -1.0)

# ------------------------------------------------------------------ updates
func _process(dt: float) -> void:
	_update_online(dt)
	var vs := root.get_viewport_rect().size if root.is_inside_tree() else Vector2(1600, 900)
	if vs != _m20_last_vp and vs.x > 100.0:
		_m20_last_vp = vs
		_m20_fit_open_window()
	if fps_label:
		fps_label.visible = Game.show_fps
		if Game.show_fps: fps_label.text = "FPS %d" % Engine.get_frames_per_second()
	if player == null or not is_instance_valid(player): return
	_m20_set_bar("health", player.health)
	_m20_set_bar("food", player.food)
	_m20_set_bar("water", player.water)
	_m20_set_bar("energy", player.energy)
	_m20_set_bar("oxygen", player.oxygen)
	bars["oxygen"][0].visible = player.under or player.oxygen < 99.0   # --- M20 UI: oxygen appears only underwater
	_m20_set_bar("warmth", player.warmth)
	bars["warmth"][0].visible = player.warmth < 70.0
	under_rect.visible = player.under
	if quest_label:
		var cq: Dictionary = player.current_quest()
		var jk := Game.key_name("journal")
		quest_label.text = ("Задание: " + cq["title"] + "  (%s — журнал)" % jk) if not cq.is_empty() else "Все задания выполнены (%s — журнал)" % jk
	damage_rect.color.a = maxf(damage_rect.color.a - dt * 1.5, 0.0)
	var yaw: float = fposmod(-player.rotation.y, TAU)
	var dirs := ["С", "СВ", "В", "ЮВ", "Ю", "ЮЗ", "З", "СЗ"]
	var di := int(round(yaw / (TAU / 8))) % 8
	var w: Vector2 = world.wind_dir()
	var wa := fposmod(atan2(w.x, -w.y), TAU)
	var wi := int(round(wa / (TAU / 8))) % 8
	var day_n := maxi(1, int(floor(maxf(Game.now(), 0.0) / world.DAY_LENGTH)) + 1)
	var wx_s: String = world.m23_weather_label()
	var wx_part := (" · " + wx_s) if wx_s != "Ясно" else ""
	compass.text = "%s · в.%s%s · %s · Д%d %s" % [dirs[di], dirs[wi], wx_part, Waves.m23_tide_label(Game.now()), day_n, world.time_of_day_text()]   # --- M23 compact compass (no overlap at 1280x720)
	for c in notes.get_children():
		c.set_meta("t", c.get_meta("t") - dt)
		if c.get_meta("t") < 1.0: c.modulate.a = maxf(c.get_meta("t"), 0.0)
		if c.get_meta("t") <= 0.0: c.queue_free()
	if player.held != "hammer":
		build_info.text = ""
		build_info_pill.visible = false
	if station_panel != null and station_panel.visible:
		_m20_station_acc += dt
		if _m20_station_acc >= 0.25:
			_m20_station_acc = 0.0
			_m20_refresh_station()
	_m17_update_status(dt)   # --- M17 status effects
	_m19s_hud(dt)   # --- M19 spyglass: the eyepiece mask, the charting arc and caption

func _m20_set_bar(id: String, val: float) -> void:
	if not bars.has(id): return
	var arr: Array = bars[id]
	(arr[1] as ProgressBar).value = val
	if arr.size() > 2 and arr[2] is Label:
		var vl: Label = arr[2]
		vl.text = str(int(round(val)))
		vl.add_theme_color_override("font_color", UiTheme.ERR_RED if val < 22.0 else UiTheme.TEXT_MUTED)

func refresh_hotbar() -> void:
	if player == null: return
	for i in 9:
		_fill_slot(hot_slots[i], player.inv[i], false)
		hot_slots[i].add_theme_stylebox_override("panel", UiTheme.make_slot_style(i == player.sel, false, true))
	var s = player.inv[player.sel]
	sel_label.text = Items.item_name(s["id"]) if s else ""
	if s and s["id"] == "hammer":
		sel_label.text += "   (%s — строительство, %s — поворот, ПКМ — разобрать)" % [Game.key_name("build"), Game.key_name("rotate")]
	if s and s["id"] == "hook": sel_label.text += "   (держите ЛКМ — бросок, ЛКМ — тянуть)"
	if s and s["id"] == "spyglass": sel_label.text += "   (ПКМ — приблизить)"   # --- M19 spyglass
	if player.m18_seat_sid != 0: sel_label.text = "Весло"   # --- M18 boats: both hands on the paddle
	if player.m18_seat_sid != 0 and s and s["id"] == "spyglass": sel_label.text = "Весло · подзорная труба (ПКМ)"   # --- M19 spyglass

func refresh_inventory() -> void:
	refresh_hotbar()
	if inv_panel.visible: _refresh_inv_panel()
	if chest_panel.visible: _refresh_chest()
	if station_panel != null and station_panel.visible: _m20_refresh_station()

func set_hint(t: String) -> void:
	if t == _m20_last_hint: return
	_m20_last_hint = t
	if t == "":
		hint.text = ""
		hint_pill.visible = false
		return
	var ek := Game.key_name("interact")
	if t.begins_with("E — "):
		hint_key_badge.text = ek
		hint_key_badge.visible = true
		hint.text = t.substr(4)
	elif t.begins_with("ЛКМ — "):
		hint_key_badge.text = "ЛКМ"
		hint_key_badge.visible = true
		hint.text = t.substr(6)
	elif t.begins_with("ПКМ — "):
		hint_key_badge.text = "ПКМ"
		hint_key_badge.visible = true
		hint.text = t.substr(6)
	else:
		hint_key_badge.visible = false
		hint.text = t
	hint_pill.visible = true
	var w := clampf(hint_pill.get_combined_minimum_size().x + 12.0, 120.0, 760.0)
	_place(hint_pill, 0.5, 0.5, -w * 0.5, 24.0, w, 34.0)

# --- M20 UI: contextual crosshair & action icon based on player target
func m20_set_target(tgt: Dictionary, hint_txt: String) -> void:
	if crosshair == null: return
	var tp: String = str(tgt.get("type", ""))
	if tp == "":
		crosshair.set_mode("idle")
		hint_icon.set_kind("hand")
		return
	if tp == "creature":
		crosshair.set_mode("attack" if hint_txt != "" else "idle")
		hint_icon.set_kind("attack")
		return
	crosshair.set_mode("interact")
	match tp:
		"note": hint_icon.set_kind("note")
		"lighthouse": hint_icon.set_kind("fire")
		"debris", "m19_clam": hint_icon.set_kind("hand")
		"res":
			var rk: String = str(tgt.get("kind", ""))
			if rk in ["palm", "rock", "ore", "obsidian", "mangrove"]: hint_icon.set_kind("tool")
			elif rk in ["wreck_crate", "cave_crate"]: hint_icon.set_kind("chest")
			else: hint_icon.set_kind("hand")
		"piece":
			var pk: String = str(tgt.get("kind", ""))
			match pk:
				"chest": hint_icon.set_kind("chest")
				"helm": hint_icon.set_kind("helm")
				"anchor": hint_icon.set_kind("anchor")
				"bed": hint_icon.set_kind("bed")
				"campfire", "spit_roast", "smoker", "smelter", "clay_pot": hint_icon.set_kind("fire")
				"desalinator", "rain_catcher": hint_icon.set_kind("water")
				_: hint_icon.set_kind("hand")
		_:
			hint_icon.set_kind("hand")

func set_charge(v: float) -> void:
	charge.visible = v >= 0.0
	charge.value = maxf(v, 0.0)

func set_build_info(kind: String, ok: bool, valid: bool) -> void:
	var def: Dictionary = Items.PIECES[kind]
	var txt: String = "%s — %s" % [def["name"], Items.cost_text(def["cost"])]
	if not valid: txt += "\nСюда нельзя поставить"
	elif not ok: txt += "\nНе хватает материалов"
	build_info.text = txt
	build_info.modulate = UiTheme.OK_GREEN if (ok and valid) else UiTheme.ERR_RED
	build_info_pill.visible = txt != ""

func notify(t: String) -> void:
	var l := Label.new(); l.text = t
	l.add_theme_font_size_override("font_size", 15)
	l.add_theme_color_override("font_color", UiTheme.TEXT_CREAM)
	var accent := UiTheme.OK_GREEN if t.begins_with("+") else (UiTheme.TEXT_GOLD if ("Задание" in t or "Навык" in t or "Открыт" in t) else UiTheme.BORDER_GOLD)
	l.add_theme_stylebox_override("normal", UiTheme.make_hud_pill(0.84, accent))
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	l.set_meta("t", 4.2)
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
func _m20_all_windows() -> Array:
	var out: Array = [inv_panel, build_panel, chest_panel, pause_panel, research_panel, map_panel, journal_panel, note_panel, rescue_panel]
	if station_panel != null: out.append(station_panel)
	if skills_panel != null: out.append(skills_panel)
	return out

func is_menu_open() -> bool:
	if chat_edit != null and chat_edit.visible: return true
	for x in _m20_all_windows():
		if x != null and (x as Control).visible: return true
	return false

func _set_menu(p: Control, v: bool) -> void:
	if v and not p.visible: Game.sfx("menu_open", null, -14.0, 0.04)
	for x in _m20_all_windows():
		if x != null: (x as Control).visible = false
	p.visible = v
	if drop_zone != null:
		drop_zone.visible = v and (p == inv_panel or p == chest_panel or p == station_panel)
	if v:
		_m20_fit_window(p)
		UiTheme.fade_in(p)
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE if v else Input.MOUSE_MODE_CAPTURED
	swap_from = -1

func _m20_fit_open_window() -> void:
	for x in _m20_all_windows():
		if x != null and (x as Control).visible:
			_m20_fit_window(x as Control)

func _m20_fit_window(p: Control) -> void:
	if p == null: return
	if p == skills_panel:
		m19_fit_skills()
		return
	if p == build_panel:
		m17_fit_build_menu()
		return
	if p == map_panel:
		var vs := root.get_viewport_rect().size if root.is_inside_tree() else Vector2(1600, 900)
		var mw := clampf(vs.x - 80.0, 560.0, 980.0); var mh := clampf(vs.y - 170.0, 420.0, 860.0)
		m19_fit_map(mw, mh)
		return
	var fr := m19_free_rect()
	if fr.size.y < 240.0: return
	var pref: Vector2 = p.get_meta("pref_size", Vector2(760, 540))
	var w := minf(pref.x, fr.size.x - 32.0)
	var h := minf(pref.y, fr.size.y - 8.0)
	var top := fr.position.y + maxf((fr.size.y - h) * 0.5, 0.0)
	_place(p, 0.5, 0.0, -w * 0.5, top, w, h)

func _unhandled_input(e: InputEvent) -> void:
	if not (e is InputEventKey and e.pressed and not e.echo): return
	if player == null: return
	if Game.matches_key("chat", e.keycode) and Game.mode != "single" and not is_menu_open():
		open_chat()
		get_viewport().set_input_as_handled()
		return
	if e.keycode == KEY_ESCAPE:
		if is_menu_open() and not pause_panel.visible: _set_menu(pause_panel, false)
		else: _set_menu(pause_panel, not pause_panel.visible)
		get_viewport().set_input_as_handled()
		return
	if Game.matches_key("inventory", e.keycode):
		_set_menu(inv_panel, not inv_panel.visible)
		if inv_panel.visible: _refresh_inv_panel()
		get_viewport().set_input_as_handled()
	elif Game.matches_key("build", e.keycode):
		if player.held == "hammer":
			_refresh_build_menu()
			_set_menu(build_panel, not build_panel.visible)
			get_viewport().set_input_as_handled()
	elif Game.matches_key("journal", e.keycode):
		if journal_panel.visible: _set_menu(journal_panel, false)
		else: open_journal()
		get_viewport().set_input_as_handled()
	elif Game.matches_key("map", e.keycode):
		if map_panel.visible:
			_set_menu(map_panel, false)
			get_viewport().set_input_as_handled()
	elif Game.matches_key("skills", e.keycode):   # --- M18 skills
		m18_toggle_skills()
		get_viewport().set_input_as_handled()

func _window(title: String, size: Vector2) -> PanelContainer:
	var pc := PanelContainer.new()
	pc.add_theme_stylebox_override("panel", _panel_style())
	pc.set_meta("pref_size", size)
	_place(pc, 0.5, 0.5, -size.x / 2, -size.y / 2, size.x, size.y)
	pc.visible = false
	root.add_child(pc)
	var v := VBoxContainer.new(); v.name = "V"
	v.add_theme_constant_override("separation", 8)
	pc.add_child(v)
	var hdr := HBoxContainer.new(); hdr.name = "Header"
	v.add_child(hdr)
	var t := Label.new(); t.name = "Title"; t.text = title
	t.add_theme_font_size_override("font_size", 22)
	t.add_theme_color_override("font_color", UiTheme.TEXT_GOLD)
	t.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	hdr.add_child(t)
	var xb := Button.new(); xb.text = "✕"; xb.custom_minimum_size = Vector2(32, 28)
	xb.add_theme_font_size_override("font_size", 14)
	xb.tooltip_text = "Закрыть (Esc)"
	xb.pressed.connect(func(): _set_menu(pc, false))
	hdr.add_child(xb)
	var sep := HSeparator.new()
	v.add_child(sep)
	return pc

# ------------------------------------------------------------------ M20 inventory & crafting
func _make_inventory() -> void:
	inv_panel = _window("Инвентарь и крафт", Vector2(1100, 610))
	var h := HBoxContainer.new(); h.add_theme_constant_override("separation", 18)
	h.size_flags_vertical = Control.SIZE_EXPAND_FILL
	inv_panel.get_node("V").add_child(h)

	# --- Left column: bag + hotbar grid
	var left := VBoxContainer.new()
	left.add_theme_constant_override("separation", 8)
	h.add_child(left)
	var tip := Label.new()
	tip.text = "Перетаскивайте предметы мышью · Shift+ЛКМ — перенос · СКМ/Ctrl+ЛКМ — разделить · ПКМ — использовать · За окно — выбросить"
	tip.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	tip.custom_minimum_size = Vector2(548, 0)
	tip.add_theme_font_size_override("font_size", 12)
	tip.add_theme_color_override("font_color", UiTheme.TEXT_MUTED)
	left.add_child(tip)

	var hot_lbl := Label.new(); hot_lbl.text = "Панель быстрого доступа (1–9)"
	hot_lbl.add_theme_font_size_override("font_size", 13)
	hot_lbl.add_theme_color_override("font_color", UiTheme.TEXT_GOLD)
	left.add_child(hot_lbl)

	inv_grid = GridContainer.new(); inv_grid.columns = 9
	inv_grid.add_theme_constant_override("h_separation", 4); inv_grid.add_theme_constant_override("v_separation", 6)
	left.add_child(inv_grid)
	for i in 36:
		var p := _slot_panel(i, i < 9, "inv")
		p.mouse_filter = Control.MOUSE_FILTER_STOP
		p.gui_input.connect(_on_inv_slot_input.bind(i))
		inv_grid.add_child(p)
		inv_buttons.append(p)

	var sp := Control.new(); sp.size_flags_vertical = Control.SIZE_EXPAND_FILL
	left.add_child(sp)
	players_label = Label.new()
	players_label.add_theme_font_size_override("font_size", 13)
	players_label.add_theme_color_override("font_color", UiTheme.TEXT_MUTED)
	players_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	left.add_child(players_label)

	# --- Right column: categorized + searchable crafting
	var right := VBoxContainer.new()
	right.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	right.size_flags_vertical = Control.SIZE_EXPAND_FILL
	right.add_theme_constant_override("separation", 8)
	h.add_child(right)

	var top_bar := HBoxContainer.new(); top_bar.add_theme_constant_override("separation", 8)
	right.add_child(top_bar)
	var cr_lbl := Label.new(); cr_lbl.text = "Рецепты"
	cr_lbl.add_theme_font_size_override("font_size", 17)
	cr_lbl.add_theme_color_override("font_color", UiTheme.TEXT_GOLD)
	top_bar.add_child(cr_lbl)
	_m20_craft_search_edit = LineEdit.new()
	_m20_craft_search_edit.placeholder_text = "Поиск рецепта или материала…"
	_m20_craft_search_edit.clear_button_enabled = true
	_m20_craft_search_edit.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_m20_craft_search_edit.text_changed.connect(func(txt: String):
		_m20_craft_search = txt.strip_edges().to_lower()
		_refresh_inv_panel())
	top_bar.add_child(_m20_craft_search_edit)

	_m20_craft_cat_bar = HFlowContainer.new()
	_m20_craft_cat_bar.add_theme_constant_override("h_separation", 4)
	_m20_craft_cat_bar.add_theme_constant_override("v_separation", 4)
	right.add_child(_m20_craft_cat_bar)
	var cats := ["Все"]
	for r in Items.RECIPES:
		if not r["cat"] in cats: cats.append(r["cat"])
	for c in cats:
		var tb := Button.new(); tb.text = c
		tb.add_theme_font_size_override("font_size", 12)
		tb.pressed.connect(func():
			_m20_craft_cat = c
			_refresh_inv_panel())
		_m20_craft_cat_bar.add_child(tb)

	var sc := ScrollContainer.new()
	sc.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	sc.size_flags_vertical = Control.SIZE_EXPAND_FILL
	sc.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	right.add_child(sc)
	craft_list = VBoxContainer.new()
	craft_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	craft_list.add_theme_constant_override("separation", 6)
	sc.add_child(craft_list)

func _on_inv_slot_input(e: InputEvent, i: int) -> void:
	if not (e is InputEventMouseButton and e.pressed): return
	if e.button_index == MOUSE_BUTTON_RIGHT:
		if chest_panel.visible: _put_in_chest(i)
		else: m20_use_slot(i)
		return
	if e.button_index == MOUSE_BUTTON_MIDDLE:
		m20_split_slot(i)
		return
	if e.button_index != MOUSE_BUTTON_LEFT: return
	if e.ctrl_pressed:
		m20_split_slot(i)
		return
	if e.shift_pressed:
		m20_quick_move(i)
		return
	# fallback click-to-swap (in addition to full mouse drag-and-drop)
	if swap_from < 0:
		if player.inv[i] != null: swap_from = i
	else:
		m20_drag_slot(swap_from, i)
		swap_from = -1
	_refresh_inv_panel()

# --- M20 UI: drag-and-drop, quick-move, split, use and drop-outside operations (also called by autotests)
func m20_drag_slot(from_i: int, to_i: int) -> bool:
	if player == null or from_i < 0 or to_i < 0 or from_i >= player.inv.size() or to_i >= player.inv.size(): return false
	if from_i == to_i: return false
	var a = player.inv[from_i]; var b = player.inv[to_i]
	if a == null: return false
	if b != null and a["id"] == b["id"]:
		var st := Items.stack_of(a["id"])
		var mv := mini(int(a["n"]), st - int(b["n"]))
		if mv > 0:
			b["n"] = int(b["n"]) + mv
			a["n"] = int(a["n"]) - mv
			if int(a["n"]) <= 0: player.inv[from_i] = null
		else:
			player.inv[from_i] = b; player.inv[to_i] = a
	else:
		player.inv[from_i] = b; player.inv[to_i] = a
	player._on_inv_changed()
	refresh_inventory()
	return true

func m20_split_slot(i: int) -> bool:
	if player == null or i < 0 or i >= player.inv.size(): return false
	var s = player.inv[i]
	if s == null or int(s["n"]) < 2: return false
	var empty := -1
	for j in player.inv.size():
		if player.inv[j] == null: empty = j; break
	if empty < 0:
		notify("Нет свободной ячейки для разделения")
		return false
	var half := int(s["n"]) / 2
	s["n"] = int(s["n"]) - half
	player.inv[empty] = {"id": s["id"], "n": half}
	player._on_inv_changed()
	refresh_inventory()
	return true

func m20_quick_move(i: int) -> bool:
	if player == null or i < 0 or i >= player.inv.size() or player.inv[i] == null: return false
	if chest_panel.visible:
		_put_in_chest(i)
		return true
	if station_panel != null and station_panel.visible:
		return _m20_station_quick_put(i)
	var lo: int = 9 if i < 9 else 0
	var hi: int = int(player.inv.size()) if i < 9 else 9
	var s: Dictionary = player.inv[i]
	var id: String = str(s["id"])
	var st := Items.stack_of(id)
	# first merge into matching stacks in target range
	for j in range(lo, hi):
		if player.inv[j] != null and player.inv[j]["id"] == id and int(player.inv[j]["n"]) < st:
			var mv := mini(int(s["n"]), st - int(player.inv[j]["n"]))
			player.inv[j]["n"] = int(player.inv[j]["n"]) + mv
			s["n"] = int(s["n"]) - mv
			if int(s["n"]) <= 0:
				player.inv[i] = null
				player._on_inv_changed()
				refresh_inventory()
				return true
	# then place in first empty slot in target range
	for j in range(lo, hi):
		if player.inv[j] == null:
			player.inv[j] = s
			player.inv[i] = null
			player._on_inv_changed()
			refresh_inventory()
			return true
	return false

func m20_use_slot(i: int) -> bool:
	if player == null: return false
	var ok: bool = player.m20_use_inv_slot(i)
	if ok: refresh_inventory()
	return ok

func m20_drop_outside(i: int) -> bool:
	if player == null or i < 0 or i >= player.inv.size() or player.inv[i] == null: return false
	var s: Dictionary = player.inv[i]
	var nm := Items.item_name(str(s["id"]))
	var cnt := int(s["n"])
	player.inv[i] = null
	player._on_inv_changed()
	notify("Выброшено: %s ×%d" % [nm, cnt] if cnt > 1 else "Выброшено: %s" % nm)
	refresh_inventory()
	return true

func m20_handle_drop(data: Dictionary, target_kind: String, target_idx: int) -> void:
	var src: String = str(data.get("src", ""))
	if src == "inv":
		var fi := int(data.get("idx", -1))
		if target_kind == "inv" or target_kind == "hotbar":
			m20_drag_slot(fi, target_idx)
		elif target_kind == "chest":
			_put_in_chest(fi)
		elif target_kind == "station_food" or target_kind == "station_fuel":
			_m20_station_put_from_slot(fi, target_kind == "station_fuel")
	elif src == "chest":
		var cid: String = str(data.get("id", ""))
		var cn := int(data.get("n", 0))
		if cid != "" and cn > 0 and not chest_ref.is_empty():
			world.rq_interact.rpc_id(1, chest_ref["sid"], chest_ref["key"], "chest_take", [cid, cn])

func _m20_recipe_card(r: Dictionary) -> PanelContainer:
	var station: String = r.get("station", "")
	var rs: String = r.get("research", "")
	var unlocked: bool = world.is_unlocked(rs)
	var tool_ok: bool = not r.has("tool") or Items.has_tool(player, r["tool"])   # --- M18 boats
	var st_ok: bool = station == "" or _near_station(station)
	var mat_ok: bool = player.has_cost(r["cost"])
	var can: bool = unlocked and tool_ok and st_ok and mat_ok

	var card := PanelContainer.new()
	card.add_theme_stylebox_override("panel", UiTheme.make_card_style(UiTheme.OK_GREEN if can else UiTheme.BORDER_DIM))
	var h := HBoxContainer.new(); h.add_theme_constant_override("separation", 10)
	card.add_child(h)

	var ic := TextureRect.new(); ic.texture = Items.icon(r["out"])
	ic.custom_minimum_size = Vector2(44, 44)
	ic.expand_mode = TextureRect.EXPAND_IGNORE_SIZE; ic.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	ic.tooltip_text = UiTheme.item_tooltip(r["out"], int(r["n"]), false)
	h.add_child(ic)

	var mid := VBoxContainer.new(); mid.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	mid.add_theme_constant_override("separation", 3)
	h.add_child(mid)

	var title := Label.new()
	title.text = "%s%s" % [Items.item_name(r["out"]), " ×%d" % int(r["n"]) if int(r["n"]) > 1 else ""]
	title.add_theme_font_size_override("font_size", 15)
	title.add_theme_color_override("font_color", UiTheme.TEXT_CREAM if can else Color(0.65, 0.62, 0.56))
	mid.add_child(title)

	# ingredients "have / need"
	var ing_row := HFlowContainer.new()
	ing_row.add_theme_constant_override("h_separation", 8); ing_row.add_theme_constant_override("v_separation", 2)
	mid.add_child(ing_row)
	var cost: Dictionary = r["cost"]
	for k in cost:
		var have: int = player.count(k)
		var need: int = int(cost[k])
		var il := Label.new()
		il.text = "%s %d/%d" % [Items.item_name(k), have, need]
		il.add_theme_font_size_override("font_size", 12)
		il.add_theme_color_override("font_color", UiTheme.OK_GREEN if have >= need else UiTheme.ERR_RED)
		ing_row.add_child(il)

	# requirement / block reason line
	var reasons := PackedStringArray()
	if not unlocked: reasons.append("Нужно исследование: %s" % Items.research_name(rs))
	if r.has("tool"):
		reasons.append(("Инструмент: %s ✓" if tool_ok else "Нужен инструмент: %s") % Items.item_name(r["tool"]))
	if station != "":
		var st_names := {"campfire": "Костёр", "smelter": "Плавильня", "clay_pot": "Котелок"}
		var sname: String = str(st_names.get(station, station))
		reasons.append(("Станция: %s ✓" if st_ok else "Нужна станция рядом: %s") % sname)
	elif not mat_ok and unlocked and tool_ok:
		reasons.append("Не хватает материалов")
	if reasons.size() > 0:
		var rl := Label.new(); rl.text = " · ".join(reasons)
		rl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		rl.add_theme_font_size_override("font_size", 11)
		rl.add_theme_color_override("font_color", UiTheme.TEXT_MUTED if can else UiTheme.WARN_AMBER)
		mid.add_child(rl)

	# Craft & x5 buttons
	var btns := VBoxContainer.new(); btns.add_theme_constant_override("separation", 4)
	btns.alignment = BoxContainer.ALIGNMENT_CENTER
	h.add_child(btns)
	var b1 := Button.new(); b1.text = "Создать"; b1.disabled = not can
	b1.custom_minimum_size = Vector2(92, 28)
	b1.add_theme_font_size_override("font_size", 13)
	if can: UiTheme.style_primary_btn(b1)
	b1.pressed.connect(_craft.bind(r))
	btns.add_child(b1)

	var max_n := _m20_max_craftable(r)
	var b5 := Button.new(); b5.text = "×5"; b5.disabled = (not can) or max_n < 2
	b5.custom_minimum_size = Vector2(92, 24)
	b5.add_theme_font_size_override("font_size", 12)
	b5.tooltip_text = "Создать сразу до 5 шт."
	b5.pressed.connect(_m20_craft_many.bind(r, 5))
	btns.add_child(b5)

	if not can:
		card.modulate = Color(0.86, 0.84, 0.80, 0.82)
	return card

func _m20_max_craftable(r: Dictionary) -> int:
	var cost: Dictionary = r["cost"]
	var best := 999
	for k in cost:
		var need := int(cost[k])
		if need > 0: best = mini(best, int(player.count(k)) / need)
	return 0 if best == 999 else best

func _m20_craft_many(r: Dictionary, times: int) -> void:
	var made := 0
	for _i in times:
		if not player.has_cost(r["cost"]): break
		if r.get("station", "") != "" and not _near_station(r["station"]): break
		if r.has("tool") and not Items.has_tool(player, r["tool"]): break
		if not world.is_unlocked(r.get("research", "")): break
		_craft(r)
		made += 1
	if made > 1:
		notify("Создано ×%d: %s" % [made * int(r["n"]), Items.item_name(r["out"])])

func _refresh_inv_panel() -> void:
	for i in 36:
		_fill_slot(inv_buttons[i], player.inv[i], true)
		inv_buttons[i].add_theme_stylebox_override("panel", UiTheme.make_slot_style(i == swap_from, false, i < 9))
	if _m20_craft_cat_bar:
		for b in _m20_craft_cat_bar.get_children():
			if b is Button: UiTheme.style_tab_btn(b as Button, (b as Button).text == _m20_craft_cat)
	for c in craft_list.get_children():
		craft_list.remove_child(c); c.queue_free()
	var shown := 0
	for r in Items.RECIPES:
		if _m20_craft_cat != "Все" and str(r["cat"]) != _m20_craft_cat: continue
		if _m20_craft_search != "":
			var hay := Items.item_name(r["out"]).to_lower() + " " + str(r["cat"]).to_lower()
			for k in r["cost"]: hay += " " + Items.item_name(k).to_lower()
			if not hay.contains(_m20_craft_search): continue
		craft_list.add_child(_m20_recipe_card(r))
		shown += 1
	if shown == 0:
		var empty_l := Label.new(); empty_l.text = "Ничего не найдено"
		empty_l.add_theme_color_override("font_color", UiTheme.TEXT_MUTED)
		craft_list.add_child(empty_l)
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
	if not world.is_unlocked(r.get("research", "")): return
	if not player.pay(r["cost"]): return
	Game.sfx("craft", null, -6.0)
	var left: int = player.add_item(r["out"], r["n"])
	player.on_crafted(r)
	# the water is used up, the cup stays (unless the dish keeps it until drunk or recipe already returned it)
	if r["cost"].has("cup_fresh") and r["out"] != "cup_fresh" and not Items.ITEMS[r["out"]].has("returns") and not r.has("returns"):
		player.add_item("cup", int(r["cost"]["cup_fresh"]))
	notify("Создано: %s" % Items.item_name(r["out"]))
	if left > 0: notify("Инвентарь полон!")
	refresh_inventory()

# ------------------------------------------------------------------ M20 build menu (categories + preview)
const M20_BUILD_CATS := {
	"Плот и корпус": ["foundation", "plank_hull", "hull_bow", "hull_stern", "outrigger", "sail", "big_sail", "helm", "anchor", "motor", "net", "shark_net"],
	"Постройки": ["floor", "wall", "wall_window", "wall_door", "door", "railing", "stairs", "roof", "torch", "lantern", "bed", "trophy_mount"],
	"Станции": ["campfire", "spit_roast", "smoker", "clay_pot", "drying_rack", "desalinator", "rain_catcher", "smelter", "research_table", "chest", "storage_shelf", "crop_plot", "fish_trap", "crab_trap"],
	"Уют и защита": ["wood_table", "wood_chair", "storage_shelf", "canopy", "wall_lamp", "boat_dock", "shark_net"],
	"Камень": ["stone_floor", "stone_wall", "stone_wall_window", "stone_wall_door"],
}

var build_buttons := {}
func _refresh_build_menu() -> void:
	if _m20_build_cat_bar:
		for b in _m20_build_cat_bar.get_children():
			if b is Button: UiTheme.style_tab_btn(b as Button, (b as Button).text == _m20_build_cat)
	var allowed: Array = M20_BUILD_CATS.get(_m20_build_cat, [])
	for kind in build_buttons:
		var def: Dictionary = Items.PIECES[kind]
		var rs: String = def.get("research", "")
		var b: Button = build_buttons[kind]
		var show_cat: bool = _m20_build_cat == "Все" or kind in allowed
		b.visible = show_cat
		var ok: bool = world.is_unlocked(rs)
		var afford: bool = ok and player != null and player.has_cost(def["cost"])
		b.disabled = not ok
		b.text = "%s\n%s" % [def["name"], Items.cost_text(def["cost"]) if ok else "Исследование: " + Items.research_name(rs)]
		if not ok:
			b.modulate = Color(0.7, 0.68, 0.65, 0.72)
		elif afford:
			b.modulate = Color(1.0, 1.0, 1.0, 1.0)
			b.add_theme_stylebox_override("normal", UiTheme._flat(Color(0.18, 0.24, 0.16, 0.92), UiTheme.OK_GREEN, 1, 7, 10, 6, 1))
		else:
			b.modulate = Color(0.92, 0.86, 0.80, 0.92)
			b.remove_theme_stylebox_override("normal")
	_m20_update_build_preview(_m20_build_hover if _m20_build_hover != "" else (player.build_kind if player else "foundation"))
	m17_fit_build_menu()   # --- M17 review

func _m20_update_build_preview(kind: String) -> void:
	if not Items.PIECES.has(kind) or _m20_build_preview_title == null: return
	var def: Dictionary = Items.PIECES[kind]
	_m20_build_preview_icon.texture = Items.icon("piece_" + kind)
	var rs: String = def.get("research", "")
	var ok: bool = world == null or world.is_unlocked(rs)
	_m20_build_preview_title.text = "%s   (прочность %d)" % [def["name"], int(def.get("hp", 80))]
	var parts := PackedStringArray()
	var cost: Dictionary = def["cost"]
	for k in cost:
		var have: int = player.count(k) if player else 0
		parts.append("%s %d/%d" % [Items.item_name(k), have, int(cost[k])])
	var info := "Материалы: " + ", ".join(parts)
	if not ok: info += "  •  Нужно исследование: " + Items.research_name(rs)
	elif def.get("raft_only", false): info += "  •  Только на плоту"
	elif def.get("free", false): info += "  •  Можно ставить на земле/дне"
	_m20_build_preview_info.text = info

# --- M17 review / M20 UI: the build grid scrolls on short windows while keeping preview & categories visible
var _m17_build_scroll: ScrollContainer = null
func m17_fit_build_menu(view_h := -1.0) -> void:
	if _m17_build_scroll == null or _m17_build_scroll.get_child_count() == 0: return
	var vh: float = view_h if view_h > 0.0 else get_viewport().get_visible_rect().size.y
	var vw: float = get_viewport().get_visible_rect().size.x if root.is_inside_tree() else 1600.0
	var g: Control = _m17_build_scroll.get_child(0)
	var need: float = g.get_combined_minimum_size().y
	var fr := m19_free_rect()
	var max_scroll_h: float = (vh - 225.0) if view_h > 0.0 else (fr.size.y - 220.0)
	_m17_build_scroll.custom_minimum_size = Vector2(0.0, clampf(max_scroll_h, minf(160.0, need), need))
	var ms: Vector2 = build_panel.get_combined_minimum_size()
	var w: float = minf(maxf(ms.x, 1020.0), vw - 32.0)
	var h: float = minf(ms.y, fr.size.y if view_h <= 0.0 and fr.size.y >= 260.0 else vh - 20.0)
	var top := clampf((vh - h) * 0.5, fr.position.y, maxf(fr.end.y - h, fr.position.y)) if view_h <= 0.0 and fr.size.y >= 260.0 else (vh - h) * 0.5
	_place(build_panel, 0.5, 0.0, -w / 2.0, maxf(top, 8.0), w, h)

func _make_build_menu() -> void:
	build_panel = _window("Строительство (молоток)", Vector2(1040, 760))
	var v: VBoxContainer = build_panel.get_node("V")
	_m20_build_cat_bar = HFlowContainer.new()
	_m20_build_cat_bar.add_theme_constant_override("h_separation", 6)
	v.add_child(_m20_build_cat_bar)
	for c in ["Все", "Плот и корпус", "Постройки", "Станции", "Уют и защита", "Камень"]:
		var cb := Button.new(); cb.text = c
		cb.add_theme_font_size_override("font_size", 13)
		cb.pressed.connect(func():
			_m20_build_cat = c
			_refresh_build_menu())
		_m20_build_cat_bar.add_child(cb)

	_m20_build_grid = GridContainer.new(); _m20_build_grid.columns = 4
	_m20_build_grid.add_theme_constant_override("h_separation", 8); _m20_build_grid.add_theme_constant_override("v_separation", 8)
	_m17_build_scroll = ScrollContainer.new()
	_m17_build_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	_m17_build_scroll.add_child(_m20_build_grid)
	v.add_child(_m17_build_scroll)
	build_panel.grow_vertical = Control.GROW_DIRECTION_BOTH
	for kind in Items.BUILD_ORDER:
		var def: Dictionary = Items.PIECES[kind]
		var b := Button.new()
		b.text = "%s\n%s" % [def["name"], Items.cost_text(def["cost"])]
		b.icon = Items.icon("piece_" + kind)
		b.expand_icon = false
		b.add_theme_constant_override("icon_max_width", 46)
		b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		b.autowrap_mode = TextServer.AUTOWRAP_WORD
		b.custom_minimum_size = Vector2(232, 60)
		b.add_theme_font_size_override("font_size", 12)
		build_buttons[kind] = b
		b.mouse_entered.connect(func():
			_m20_build_hover = kind
			_m20_update_build_preview(kind))
		b.pressed.connect(func():
			player.build_kind = kind
			_set_menu(build_panel, false))
		_m20_build_grid.add_child(b)

	# --- M20 UI: preview footer card
	var prev := PanelContainer.new()
	prev.add_theme_stylebox_override("panel", UiTheme.make_card_style(UiTheme.BORDER_GOLD))
	v.add_child(prev)
	var ph := HBoxContainer.new(); ph.add_theme_constant_override("separation", 12)
	prev.add_child(ph)
	_m20_build_preview_icon = TextureRect.new()
	_m20_build_preview_icon.custom_minimum_size = Vector2(48, 48)
	_m20_build_preview_icon.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	_m20_build_preview_icon.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	ph.add_child(_m20_build_preview_icon)
	var pv := VBoxContainer.new(); pv.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	ph.add_child(pv)
	_m20_build_preview_title = Label.new()
	_m20_build_preview_title.add_theme_font_size_override("font_size", 15)
	_m20_build_preview_title.add_theme_color_override("font_color", UiTheme.TEXT_GOLD)
	pv.add_child(_m20_build_preview_title)
	_m20_build_preview_info = Label.new()
	_m20_build_preview_info.add_theme_font_size_override("font_size", 12)
	_m20_build_preview_info.add_theme_color_override("font_color", UiTheme.TEXT_MUTED)
	_m20_build_preview_info.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	pv.add_child(_m20_build_preview_info)

# ------------------------------------------------------------------ M20 chest window (grid + drag & drop)
func _make_chest() -> void:
	chest_panel = _window("Сундук", Vector2(940, 400))
	var h := HBoxContainer.new(); h.add_theme_constant_override("separation", 18)
	h.size_flags_vertical = Control.SIZE_EXPAND_FILL
	chest_panel.get_node("V").add_child(h)

	var a := VBoxContainer.new(); a.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	a.add_theme_constant_override("separation", 6)
	var b := VBoxContainer.new(); b.add_theme_constant_override("separation", 6)
	h.add_child(a); h.add_child(b)

	var ah := HBoxContainer.new()
	var la := Label.new(); la.text = "В сундуке (нажмите или перетащите)"; la.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	la.add_theme_color_override("font_color", UiTheme.TEXT_GOLD)
	ah.add_child(la)
	var take_all := Button.new(); take_all.text = "Забрать всё"; take_all.add_theme_font_size_override("font_size", 12)
	UiTheme.style_primary_btn(take_all)
	take_all.pressed.connect(_m20_chest_take_all)
	ah.add_child(take_all)
	a.add_child(ah)

	var sa := ScrollContainer.new(); sa.size_flags_vertical = Control.SIZE_EXPAND_FILL
	sa.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	a.add_child(sa)
	_m20_chest_grid = GridContainer.new(); _m20_chest_grid.columns = 5
	_m20_chest_grid.add_theme_constant_override("h_separation", 5); _m20_chest_grid.add_theme_constant_override("v_separation", 5)
	sa.add_child(_m20_chest_grid)
	chest_list = VBoxContainer.new(); chest_list.visible = false; a.add_child(chest_list)   # legacy ref kept

	var lb := Label.new(); lb.text = "Ваш инвентарь (Shift+клик / ПКМ / перетащить)"
	lb.add_theme_color_override("font_color", UiTheme.TEXT_GOLD)
	b.add_child(lb)
	_m20_chest_inv_grid = GridContainer.new(); _m20_chest_inv_grid.columns = 9
	_m20_chest_inv_grid.add_theme_constant_override("h_separation", 4); _m20_chest_inv_grid.add_theme_constant_override("v_separation", 4)
	b.add_child(_m20_chest_inv_grid)
	for i in 36:
		var sl := _slot_panel(i, i < 9, "inv")
		sl.mouse_filter = Control.MOUSE_FILTER_STOP
		sl.gui_input.connect(func(ev: InputEvent):
			if ev is InputEventMouseButton and ev.pressed:
				if ev.button_index == MOUSE_BUTTON_RIGHT or (ev.button_index == MOUSE_BUTTON_LEFT and ev.shift_pressed):
					_put_in_chest(i))
		_m20_chest_inv_grid.add_child(sl)
		_m20_chest_inv_slots.append(sl)
	chest_inv = VBoxContainer.new(); chest_inv.visible = false; b.add_child(chest_inv)

func open_chest(sid: int, k: String) -> void:
	chest_ref = {"sid": sid, "key": k}
	_set_menu(chest_panel, true)
	_refresh_chest()

func _chest_items() -> Dictionary:
	var s = world.structures.get(chest_ref.get("sid", -1))
	if s == null or not s.pieces.has(chest_ref["key"]): return {}
	return s.pieces[chest_ref["key"]]["data"].get("items", {})

func _m20_chest_take_all() -> void:
	if chest_ref.is_empty(): return
	var items := _chest_items().duplicate()
	for id in items:
		var cnt := int(items[id])
		if cnt > 0: world.rq_interact.rpc_id(1, chest_ref["sid"], chest_ref["key"], "chest_take", [id, cnt])

func _refresh_chest() -> void:
	for c in _m20_chest_grid.get_children(): c.queue_free()
	var items := _chest_items()
	var idx := 0
	for id in items:
		var cnt := int(items[id])
		if cnt <= 0: continue
		var sl := _slot_panel(idx, false, "chest")
		_fill_slot(sl, {"id": id, "n": cnt}, false)
		sl.mouse_filter = Control.MOUSE_FILTER_STOP
		var take_id := str(id)
		sl.gui_input.connect(func(ev: InputEvent):
			if ev is InputEventMouseButton and ev.pressed and (ev.button_index == MOUSE_BUTTON_LEFT or ev.button_index == MOUSE_BUTTON_RIGHT):
				world.rq_interact.rpc_id(1, chest_ref["sid"], chest_ref["key"], "chest_take", [take_id, cnt]))
		_m20_chest_grid.add_child(sl)
		idx += 1
	# add empty drop-target slots so dragging from inventory into chest always has targets
	var pad := maxi(15 - idx, 3)
	for _k in pad:
		var es := _slot_panel(idx, false, "chest")
		_fill_slot(es, null, false)
		es.mouse_filter = Control.MOUSE_FILTER_STOP
		_m20_chest_grid.add_child(es)
		idx += 1
	for i in 36:
		_fill_slot(_m20_chest_inv_slots[i], player.inv[i], true)

func _put_in_chest(i: int) -> void:
	var s = player.inv[i]
	if s == null or chest_ref.is_empty(): return
	world.rq_interact.rpc_id(1, chest_ref["sid"], chest_ref["key"], "chest_put", [s["id"], s["n"]])
	player.inv[i] = null
	player._on_inv_changed()
	_refresh_chest()

# ------------------------------------------------------------------ M20 station windows (campfire, spit, smoker, smelter, etc.)
func _m20_make_station() -> void:
	station_panel = _window("Станция", Vector2(760, 520))
	station_title_lbl = station_panel.get_node("V/Header/Title")
	station_body = VBoxContainer.new()
	station_body.size_flags_vertical = Control.SIZE_EXPAND_FILL
	station_body.add_theme_constant_override("separation", 10)
	station_panel.get_node("V").add_child(station_body)

func m20_open_station(sid: int, k: String) -> void:
	var s: Structure = world.structures.get(sid)
	if s == null or not s.pieces.has(k): return
	station_ref = {"sid": sid, "key": k}
	var kind: String = str(s.pieces[k]["kind"])
	station_title_lbl.text = str(Items.PIECES.get(kind, {}).get("name", kind))
	_m20_station_acc = 0.0
	_set_menu(station_panel, true)
	_m20_refresh_station()

func m20_on_piece_updated(sid: int, k: String) -> void:
	if chest_panel != null and chest_panel.visible and int(chest_ref.get("sid", -1)) == sid and str(chest_ref.get("key", "")) == k:
		var s: Structure = world.structures.get(sid)
		if s == null or not s.pieces.has(k): _set_menu(chest_panel, false)
		else: _refresh_chest()
	if station_panel != null and station_panel.visible and int(station_ref.get("sid", -1)) == sid and str(station_ref.get("key", "")) == k:
		var s2: Structure = world.structures.get(sid)
		if s2 == null or not s2.pieces.has(k): _set_menu(station_panel, false)
		else: _m20_refresh_station()

func _m20_station_piece() -> Dictionary:
	if station_ref.is_empty() or world == null: return {}
	var s: Structure = world.structures.get(int(station_ref.get("sid", -1)))
	if s == null or not s.pieces.has(str(station_ref.get("key", ""))): return {}
	return s.pieces[str(station_ref["key"])]

func _m20_station_quick_put(inv_i: int) -> bool:
	var pc := _m20_station_piece()
	if pc.is_empty(): return false
	var kind: String = str(pc["kind"])
	var s = player.inv[inv_i]
	if s == null: return false
	var id: String = str(s["id"])
	if kind in ["spit_roast", "smoker"]:
		if Structure.M17_FUEL.has(id): return _m20_station_put_from_slot(inv_i, true)
		if Structure.m17_accepts(kind, id): return _m20_station_put_from_slot(inv_i, false)
	elif kind == "drying_rack" and id in ["raw_meat", "raw_fish", "raw_shark"]:
		return _m20_station_put_from_slot(inv_i, false)
	elif kind == "desalinator" and id == "cup_salt":
		return _m20_station_put_from_slot(inv_i, false)
	elif kind == "motor" and id == "wood":
		return _m20_station_put_from_slot(inv_i, true)
	elif kind == "crop_plot" and id == "seeds":
		return _m20_station_put_from_slot(inv_i, false)
	return false

func _m20_station_put_from_slot(inv_i: int, as_fuel: bool) -> bool:
	var pc := _m20_station_piece()
	if pc.is_empty() or inv_i < 0 or inv_i >= player.inv.size() or player.inv[inv_i] == null: return false
	var kind: String = str(pc["kind"])
	var sid := int(station_ref["sid"]); var k := str(station_ref["key"])
	var id: String = str(player.inv[inv_i]["id"])
	if kind in ["spit_roast", "smoker"]:
		if as_fuel and Structure.M17_FUEL.has(id):
			if Structure.m17_fuel_left(pc["data"], Game.now()) > Structure.M17_FUEL_MAX - 5.0:
				notify("Огонь уже на максимуме"); return false
			player.remove_item(id, 1)
			world.rq_m17_cook.rpc_id(1, sid, k, "m17_fuel", id)
			return true
		if not as_fuel and Structure.m17_accepts(kind, id):
			player.remove_item(id, 1)
			world.rq_m17_cook.rpc_id(1, sid, k, "m17_put", id)
			return true
	elif kind == "drying_rack" and id in ["raw_meat", "raw_fish", "raw_shark"] and str(pc["data"].get("item", "")) == "":
		player.remove_item(id, 1)
		world.rq_interact.rpc_id(1, sid, k, "dry_put", id)
		return true
	elif kind == "desalinator" and id == "cup_salt" and float(pc["data"].get("t0", -1.0)) < 0.0:
		player.remove_item(id, 1)
		world.rq_interact.rpc_id(1, sid, k, "desal_put", null)
		return true
	elif kind == "motor" and id == "wood" and float(pc["data"].get("fuel", 0.0)) <= 860.0:
		player.remove_item(id, 1)
		world.rq_interact.rpc_id(1, sid, k, "fuel", null)
		return true
	elif kind == "crop_plot" and id == "seeds" and float(pc["data"].get("planted", -1.0)) < 0.0:
		player.remove_item(id, 1)
		world.rq_interact.rpc_id(1, sid, k, "plant", null)
		return true
	return false

func _m20_refresh_station() -> void:
	if station_body == null: return
	for c in station_body.get_children(): c.queue_free()
	var pc := _m20_station_piece()
	if pc.is_empty():
		_set_menu(station_panel, false)
		return
	var kind: String = str(pc["kind"])
	var data: Dictionary = pc["data"]
	var sid := int(station_ref["sid"]); var k := str(station_ref["key"])
	var now_t := Game.now()

	# Craft-based stations (campfire, smelter, clay_pot)
	if kind in ["campfire", "smelter", "clay_pot"]:
		var tip := Label.new()
		tip.text = "Рецепты этой станции (ингредиенты берутся из вашего инвентаря):"
		tip.add_theme_font_size_override("font_size", 13)
		tip.add_theme_color_override("font_color", UiTheme.TEXT_MUTED)
		station_body.add_child(tip)
		var sc := ScrollContainer.new()
		sc.size_flags_vertical = Control.SIZE_EXPAND_FILL
		sc.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
		station_body.add_child(sc)
		var lst := VBoxContainer.new(); lst.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		lst.add_theme_constant_override("separation", 6)
		sc.add_child(lst)
		for r in Items.RECIPES:
			if str(r.get("station", "")) == kind:
				lst.add_child(_m20_recipe_card(r))
		return

	# Spit roast & Smoker: fuel gauge + slots + progress bars + drag targets
	if kind in ["spit_roast", "smoker"]:
		var fuel_left := Structure.m17_fuel_left(data, now_t)
		var fcard := PanelContainer.new(); fcard.add_theme_stylebox_override("panel", UiTheme.make_card_style(Color(1.0, 0.56, 0.22)))
		station_body.add_child(fcard)
		var fv := VBoxContainer.new(); fv.add_theme_constant_override("separation", 6)
		fcard.add_child(fv)
		var fh := HBoxContainer.new()
		var fl := Label.new()
		fl.text = ("Огонь горит: %s" % Structure._m17_clock(fuel_left)) if fuel_left > 0.0 else "Огонь не горит — подбросьте топливо"
		fl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		fl.add_theme_color_override("font_color", UiTheme.WARN_AMBER if fuel_left > 0.0 else UiTheme.TEXT_MUTED)
		fh.add_child(fl)
		for fid in Structure.M17_FUEL_ORDER:
			var cnt: int = player.count(fid)
			var fb := Button.new()
			fb.text = "+ %s (%d)" % [Items.item_name(fid), cnt]
			fb.add_theme_font_size_override("font_size", 12)
			fb.disabled = cnt <= 0 or fuel_left > Structure.M17_FUEL_MAX - 5.0
			var fitem := str(fid)
			fb.pressed.connect(func():
				if player.count(fitem) > 0:
					player.remove_item(fitem, 1)
					world.rq_m17_cook.rpc_id(1, sid, k, "m17_fuel", fitem))
			fh.add_child(fb)
		fv.add_child(fh)
		var fpb := ProgressBar.new(); fpb.max_value = Structure.M17_FUEL_MAX; fpb.value = fuel_left; fpb.show_percentage = false
		fpb.custom_minimum_size = Vector2(0, 12)
		var fst := StyleBoxFlat.new(); fst.bg_color = Color(0.95, 0.48, 0.16); fst.set_corner_radius_all(4)
		fpb.add_theme_stylebox_override("fill", fst)
		fv.add_child(fpb)

		var shdr := HBoxContainer.new()
		var slbl := Label.new(); slbl.text = "Слоты готовки (перетащите сырую еду или нажмите кнопку)"; slbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		slbl.add_theme_color_override("font_color", UiTheme.TEXT_GOLD)
		shdr.add_child(slbl)
		var take_b := Button.new(); take_b.text = "Снять готовое"
		UiTheme.style_primary_btn(take_b)
		var ready_cnt := 0
		var slots_arr: Array = Structure._m17_slots(data)
		var nslots: int = int(Structure.M17_COOKERS[kind])
		var slot_row := HBoxContainer.new(); slot_row.add_theme_constant_override("separation", 10)
		for si in nslots:
			var sl_data: Dictionary = slots_arr[si] if si < slots_arr.size() and slots_arr[si] is Dictionary else {}
			var scard := PanelContainer.new(); scard.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			scard.add_theme_stylebox_override("panel", UiTheme.make_card_style())
			var sv := VBoxContainer.new(); sv.add_theme_constant_override("separation", 4); sv.alignment = BoxContainer.ALIGNMENT_CENTER
			scard.add_child(sv)
			var slot_box := _slot_panel(si, false, "station_food")
			slot_box.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
			slot_box.mouse_filter = Control.MOUSE_FILTER_STOP
			if sl_data.is_empty():
				_fill_slot(slot_box, null, false)
				sv.add_child(slot_box)
				var el := Label.new(); el.text = "Пусто"; el.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
				el.add_theme_font_size_override("font_size", 12); el.add_theme_color_override("font_color", UiTheme.TEXT_MUTED)
				sv.add_child(el)
			else:
				var it_id := str(sl_data.get("id", ""))
				var pr := Structure.m17_progress(data, sl_data, now_t)
				var bmul := Structure.m21_cook_burn_mul(player) if kind == "spit_roast" else 1.0   # --- M21 polish
				var st := Structure.m17_stage(kind, sl_data, pr, bmul)
				var res := Structure.m17_result(kind, it_id, st) if st >= 1 else [it_id, 1]
				_fill_slot(slot_box, {"id": str(res[0]), "n": int(res[1])}, false)
				sv.add_child(slot_box)
				var ck: Array = Structure.M17_COOK.get(it_id, ["", 30.0])
				var need: float = Structure.M17_SMOKE_T if kind == "smoker" else float(ck[1])
				var pb := ProgressBar.new(); pb.show_percentage = false; pb.custom_minimum_size = Vector2(0, 10)
				pb.max_value = 1.0; pb.value = clampf(pr / maxf(need, 1.0), 0.0, 1.0)
				var pbf := StyleBoxFlat.new(); pbf.set_corner_radius_all(3)
				var st_lbl := Label.new(); st_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER; st_lbl.add_theme_font_size_override("font_size", 12)
				if st == 2:
					pbf.bg_color = UiTheme.ERR_RED; st_lbl.text = "Подгорело!"; st_lbl.add_theme_color_override("font_color", UiTheme.ERR_RED); ready_cnt += 1
				elif st == 1:
					pbf.bg_color = UiTheme.OK_GREEN; st_lbl.text = "Готово!"; st_lbl.add_theme_color_override("font_color", UiTheme.OK_GREEN); ready_cnt += 1
				else:
					pbf.bg_color = UiTheme.WARN_AMBER; st_lbl.text = "%d%%" % int(pb.value * 100.0); st_lbl.add_theme_color_override("font_color", UiTheme.TEXT_CREAM)
				pb.add_theme_stylebox_override("fill", pbf)
				sv.add_child(pb); sv.add_child(st_lbl)
			slot_row.add_child(scard)
		take_b.disabled = ready_cnt == 0
		take_b.pressed.connect(func(): world.rq_m17_cook.rpc_id(1, sid, k, "m17_take", ""))
		shdr.add_child(take_b)
		station_body.add_child(shdr)
		station_body.add_child(slot_row)

		# Quick-add raw food buttons + compact inventory drag strip
		var pool: Dictionary = Structure.M17_COOK if kind == "spit_roast" else Structure.M17_SMOKE
		var add_row := HFlowContainer.new(); add_row.add_theme_constant_override("h_separation", 6)
		for rid in pool:
			var rcnt: int = player.count(rid)
			if rcnt <= 0: continue
			var ab := Button.new(); ab.text = "+ %s (%d)" % [Items.item_name(rid), rcnt]
			ab.add_theme_font_size_override("font_size", 12)
			var ritem := str(rid)
			ab.pressed.connect(func():
				if player.count(ritem) > 0:
					player.remove_item(ritem, 1)
					world.rq_m17_cook.rpc_id(1, sid, k, "m17_put", ritem))
			add_row.add_child(ab)
		if add_row.get_child_count() > 0: station_body.add_child(add_row)
		_m20_add_station_inv_strip()
		return

	# Other single-progress stations (drying_rack, desalinator, rain_catcher, crop_plot, motor, traps)
	var card := PanelContainer.new(); card.add_theme_stylebox_override("panel", UiTheme.make_card_style(UiTheme.BORDER_GOLD))
	station_body.add_child(card)
	var cv := VBoxContainer.new(); cv.add_theme_constant_override("separation", 10)
	card.add_child(cv)
	var pb := ProgressBar.new(); pb.show_percentage = false; pb.custom_minimum_size = Vector2(0, 16); pb.max_value = 1.0
	var info_l := Label.new(); info_l.add_theme_font_size_override("font_size", 15)
	var act_row := HBoxContainer.new(); act_row.add_theme_constant_override("separation", 10)
	match kind:
		"drying_rack":
			var dk := str(data.get("item", ""))
			if dk == "":
				info_l.text = "Пусто — повесьте сырое мясо или рыбу"
				pb.value = 0.0
				for r in ["raw_meat", "raw_fish", "raw_shark"]:
					if player.count(r) > 0:
						var b := Button.new(); b.text = "Повесить: %s" % Items.item_name(r)
						UiTheme.style_primary_btn(b)
						var rid := str(r)
						b.pressed.connect(func():
							if player.count(rid) > 0:
								player.remove_item(rid, 1)
								world.rq_interact.rpc_id(1, sid, k, "dry_put", rid))
						act_row.add_child(b)
			else:
				var p01 := clampf((now_t - float(data.get("t0", 0.0))) / 90.0, 0.0, 1.0)
				pb.value = p01
				info_l.text = ("%s: готово!" % Items.item_name(dk)) if p01 >= 1.0 else ("Вялится %s: %d%%" % [Items.item_name(dk), int(p01 * 100.0)])
				var tb := Button.new(); tb.text = "Снять вяленое"; tb.disabled = p01 < 1.0
				if p01 >= 1.0: UiTheme.style_primary_btn(tb)
				tb.pressed.connect(func(): world.rq_interact.rpc_id(1, sid, k, "dry_take", null))
				act_row.add_child(tb)
		"desalinator":
			var t0 := float(data.get("t0", -1.0))
			if t0 < 0.0:
				pb.value = 0.0; info_l.text = "Пусто — залейте кружку солёной воды (есть: %d)" % player.count("cup_salt")
				var b := Button.new(); b.text = "Залить солёную воду"; b.disabled = player.count("cup_salt") <= 0
				if not b.disabled: UiTheme.style_primary_btn(b)
				b.pressed.connect(func():
					if player.count("cup_salt") > 0:
						player.remove_item("cup_salt", 1)
						world.rq_interact.rpc_id(1, sid, k, "desal_put", null))
				act_row.add_child(b)
			else:
				var p01 := clampf((now_t - t0) / 25.0, 0.0, 1.0)
				pb.value = p01
				info_l.text = "Пресная вода готова!" if p01 >= 1.0 else ("Опресняется… %d%%" % int(p01 * 100.0))
				var tb := Button.new(); tb.text = "Забрать пресную воду"; tb.disabled = p01 < 1.0
				if p01 >= 1.0: UiTheme.style_primary_btn(tb)
				tb.pressed.connect(func(): world.rq_interact.rpc_id(1, sid, k, "desal_take", null))
				act_row.add_child(tb)
		"rain_catcher":
			var wl := float(data.get("water", 0.0))
			pb.value = clampf(wl / 4.0, 0.0, 1.0)
			info_l.text = "Собрано дождевой воды: %d / 4 порций" % int(wl)
			var tb := Button.new(); tb.text = "Набрать в кружку (есть кружек: %d)" % player.count("cup")
			tb.disabled = wl < 1.0 or player.count("cup") <= 0
			if not tb.disabled: UiTheme.style_primary_btn(tb)
			tb.pressed.connect(func():
				if player.count("cup") > 0:
					player.remove_item("cup", 1)
					world.rq_interact.rpc_id(1, sid, k, "rain_take", null))
			act_row.add_child(tb)
		"crop_plot":
			var pl := float(data.get("planted", -1.0))
			if pl < 0.0:
				pb.value = 0.0; info_l.text = "Грядка пуста — посадите семена (есть: %d)" % player.count("seeds")
				var b := Button.new(); b.text = "Посадить семена"; b.disabled = player.count("seeds") <= 0
				if not b.disabled: UiTheme.style_primary_btn(b)
				b.pressed.connect(func():
					if player.count("seeds") > 0:
						player.remove_item("seeds", 1)
						world.rq_interact.rpc_id(1, sid, k, "plant", null))
				act_row.add_child(b)
			else:
				var p01 := clampf(Structure.crop_progress(data), 0.0, 1.0)
				pb.value = p01
				var watered := Structure.m22_crop_watered(data)   # --- M22 farm: moisture & watering button
				var w_txt := " • Полито (рост ×2)" if watered else " • Сухая почва"
				info_l.text = "Урожай созрел!" if p01 >= 1.0 else ("Растёт… %d%%%s" % [int(p01 * 100.0), w_txt])
				var tb := Button.new(); tb.text = "Собрать урожай"; tb.disabled = p01 < 1.0
				if p01 >= 1.0: UiTheme.style_primary_btn(tb)
				tb.pressed.connect(func(): world.rq_interact.rpc_id(1, sid, k, "harvest", null))
				act_row.add_child(tb)
				if p01 < 1.0:
					var wb := Button.new()
					wb.text = "Полить (вода: %d, кокос: %d)" % [player.count("cup_fresh"), player.count("coconut_open")]
					wb.disabled = player.count("cup_fresh") <= 0 and player.count("coconut_open") <= 0
					if not wb.disabled and not watered: UiTheme.style_primary_btn(wb)
					wb.pressed.connect(func(): player.m22_water_crop(sid, k))
					act_row.add_child(wb)
		"motor":
			var fl := float(data.get("fuel", 0.0))
			pb.value = clampf(fl / 900.0, 0.0, 1.0)
			info_l.text = "Топливо мотора: %d / 900 с" % int(fl)
			var b := Button.new(); b.text = "Заправить (+1 доска, есть: %d)" % player.count("wood")
			b.disabled = fl > 860.0 or player.count("wood") <= 0
			if not b.disabled: UiTheme.style_primary_btn(b)
			b.pressed.connect(func():
				if player.count("wood") > 0:
					player.remove_item("wood", 1)
					world.rq_interact.rpc_id(1, sid, k, "fuel", null))
			act_row.add_child(b)
		"fish_trap", "crab_trap":
			var n := int(data.get("n", 0))
			var bait := int(data.get("bait", 0))
			pb.value = clampf(float(n) / float(Structure.M17_TRAP_MAX), 0.0, 1.0)
			info_l.text = "Улов: %d / %d  •  Приманка: %d / %d" % [n, Structure.M17_TRAP_MAX, bait, Structure.M17_BAIT_MAX]
			var tb := Button.new(); tb.text = "Забрать улов"; tb.disabled = n <= 0
			if not tb.disabled: UiTheme.style_primary_btn(tb)
			tb.pressed.connect(func(): world.rq_m17_cook.rpc_id(1, sid, k, "m17_collect", ""))
			act_row.add_child(tb)
			for bid in Structure.M17_BAIT:
				if player.count(bid) > 0 and bait < Structure.M17_BAIT_MAX:
					var bb := Button.new(); bb.text = "+ %s" % Items.item_name(bid)
					var bitem := str(bid)
					bb.pressed.connect(func():
						if player.count(bitem) > 0:
							player.remove_item(bitem, 1)
							world.rq_m17_cook.rpc_id(1, sid, k, "m17_bait", bitem))
					act_row.add_child(bb)
	cv.add_child(info_l); cv.add_child(pb); cv.add_child(act_row)

func _m20_add_station_inv_strip() -> void:
	var lbl := Label.new(); lbl.text = "Быстрый доступ (перетащите или Shift+клик в станцию)"
	lbl.add_theme_font_size_override("font_size", 12); lbl.add_theme_color_override("font_color", UiTheme.TEXT_MUTED)
	station_body.add_child(lbl)
	var row := HBoxContainer.new(); row.add_theme_constant_override("separation", 5)
	station_body.add_child(row)
	for i in 9:
		var sl := _slot_panel(i, true, "inv")
		_fill_slot(sl, player.inv[i], true)
		sl.mouse_filter = Control.MOUSE_FILTER_STOP
		sl.gui_input.connect(func(ev: InputEvent):
			if ev is InputEventMouseButton and ev.pressed and ev.button_index == MOUSE_BUTTON_LEFT and ev.shift_pressed:
				_m20_station_quick_put(i))
		row.add_child(sl)

# ------------------------------------------------------------------ M20 pause & tabbed settings
func _make_pause() -> void:
	pause_panel = _window("Пауза", Vector2(640, 610))
	var v: VBoxContainer = pause_panel.get_node("V")
	v.add_theme_constant_override("separation", 8)
	var top_btns := HBoxContainer.new(); top_btns.add_theme_constant_override("separation", 10)
	v.add_child(top_btns)
	var b1 := Button.new(); b1.text = "Продолжить"; b1.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	UiTheme.style_primary_btn(b1)
	b1.pressed.connect(func(): _set_menu(pause_panel, false)); top_btns.add_child(b1)
	var b2 := Button.new(); b2.text = "Сохранить"; b2.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	top_btns.add_child(b2)
	b2.pressed.connect(func():
		if Game.is_server(): world.save_world()
		else: player.save_character()
		notify("Сохранено"))
	var b3 := Button.new(); b3.text = "В главное меню"; b3.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	UiTheme.style_danger_btn(b3)
	b3.pressed.connect(func(): get_tree().root.get_node("Main").quit_to_menu())
	top_btns.add_child(b3)

	_m20_pause_tabs = UiTheme.build_settings_tabs(Game, _m20_on_keys_changed)
	_m20_pause_tabs.custom_minimum_size = Vector2(0, 240)
	v.add_child(_m20_pause_tabs)

	_m20_pause_help = Label.new()
	_m20_pause_help.add_theme_font_size_override("font_size", 12)
	_m20_pause_help.add_theme_color_override("font_color", UiTheme.TEXT_MUTED)
	_m20_pause_help.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	v.add_child(_m20_pause_help)
	_m20_update_pause_help()

	online_label = Label.new(); online_label.add_theme_font_size_override("font_size", 13)
	online_label.add_theme_color_override("font_color", Color(0.75, 0.9, 1.0))
	online_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	v.add_child(online_label)

	fps_label = Label.new()
	_place(fps_label, 1.0, 0.0, -130, 10, 114, 24)
	fps_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	fps_label.add_theme_font_size_override("font_size", 14)
	fps_label.add_theme_color_override("font_color", UiTheme.OK_GREEN)
	fps_label.add_theme_stylebox_override("normal", UiTheme.make_hud_pill(0.70))
	fps_label.visible = Game.show_fps
	root.add_child(fps_label)

func _m20_update_pause_help() -> void:
	if _m20_pause_help == null: return
	_m20_pause_help.text = "%s/%s/%s/%s — ходьба, %s — бег, %s — прыжок/всплыть, %s — нырнуть\n%s — действие, %s — окно станции, %s — инвентарь, %s — выбросить\n%s — журнал, %s — навыки, %s — карта, %s — строительство\nПКМ с подзорной трубой — приблизить" % [
		Game.key_name("move_fwd"), Game.key_name("move_left"), Game.key_name("move_back"), Game.key_name("move_right"),
		Game.key_name("sprint"), Game.key_name("jump"), Game.key_name("dive"),
		Game.key_name("interact"), Game.key_name("station"), Game.key_name("inventory"), Game.key_name("drop"),
		Game.key_name("journal"), Game.key_name("skills"), Game.key_name("map"), Game.key_name("build")]

func _m20_on_keys_changed() -> void:
	_m20_update_pause_help()
	refresh_hotbar()

var fps_label: Label

func _setting_row(g: GridContainer, title: String, c: Control) -> void:
	var l := Label.new(); l.text = title; g.add_child(l)
	c.custom_minimum_size.x = 230
	g.add_child(c)

func _setting_slider(lo: float, hi: float, st: float, val: float, setter: Callable) -> HSlider:
	var sl := HSlider.new(); sl.min_value = lo; sl.max_value = hi; sl.step = st; sl.value = val
	sl.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	sl.value_changed.connect(func(x):
		setter.call(x)
		Game.save_settings()
		Game.apply_system_settings())
	return sl

func _make_death() -> void:
	death_panel = ColorRect.new()
	(death_panel as ColorRect).color = Color(0.1, 0, 0, 0.65)
	death_panel.set_anchors_preset(Control.PRESET_FULL_RECT)
	death_panel.visible = false
	root.add_child(death_panel)
	death_label = Label.new()
	_place(death_label, 0.5, 0.5, -400, -50, 800, 100)
	death_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	death_label.add_theme_font_size_override("font_size", 32)
	death_panel.add_child(death_label)

# --- M20 UI: interactive drag-and-drop slot and outside-window drop catcher
class M20Slot extends Panel:
	var hud_ref: Node
	var slot_kind := "inv"
	var slot_index := -1
	var item_id := ""
	var item_n := 0
	var is_hot := false

	func _ready() -> void:
		mouse_entered.connect(_on_hover.bind(true))
		mouse_exited.connect(_on_hover.bind(false))

	func _on_hover(on: bool) -> void:
		if slot_kind == "hotbar": return
		var sel: bool = hud_ref != null and slot_kind == "inv" and int(hud_ref.swap_from) == slot_index
		add_theme_stylebox_override("panel", UiTheme.make_slot_style(sel, on, is_hot))

	func _get_drag_data(_at: Vector2) -> Variant:
		if slot_kind == "hotbar" or item_id == "" or item_n <= 0: return null
		var prev := TextureRect.new()
		prev.texture = Items.icon(item_id)
		prev.custom_minimum_size = Vector2(52, 52)
		prev.size = Vector2(52, 52)
		prev.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		prev.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		set_drag_preview(prev)
		return {"src": slot_kind, "idx": slot_index, "id": item_id, "n": item_n}

	func _can_drop_data(_at: Vector2, data: Variant) -> bool:
		if not (data is Dictionary): return false
		var src := str((data as Dictionary).get("src", ""))
		if slot_kind == "inv" or slot_kind == "hotbar": return src == "inv" or src == "chest"
		if slot_kind == "chest" or slot_kind == "station_food" or slot_kind == "station_fuel": return src == "inv"
		return false

	func _drop_data(_at: Vector2, data: Variant) -> void:
		if hud_ref != null and data is Dictionary:
			hud_ref.m20_handle_drop(data as Dictionary, slot_kind, slot_index)

class M20DropZone extends Control:
	var hud_ref: Node

	func _can_drop_data(_at: Vector2, data: Variant) -> bool:
		return data is Dictionary and str((data as Dictionary).get("src", "")) == "inv"

	func _drop_data(_at: Vector2, data: Variant) -> void:
		if hud_ref != null and data is Dictionary:
			hud_ref.m20_drop_outside(int((data as Dictionary).get("idx", -1)))
# --- end M20 UI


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
	journal_panel = _window("Журнал (J)", Vector2(900, 560))
	var h := HBoxContainer.new(); h.add_theme_constant_override("separation", 20)
	h.size_flags_vertical = Control.SIZE_EXPAND_FILL
	journal_panel.get_node("V").add_child(h)
	var lq := VBoxContainer.new(); lq.size_flags_horizontal = Control.SIZE_EXPAND_FILL; lq.size_flags_vertical = Control.SIZE_EXPAND_FILL
	var t1 := Label.new(); t1.text = "Задания"; t1.add_theme_font_size_override("font_size", 17)
	t1.add_theme_color_override("font_color", UiTheme.TEXT_GOLD)
	lq.add_child(t1)
	var sq := ScrollContainer.new(); sq.size_flags_vertical = Control.SIZE_EXPAND_FILL
	sq.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	journal_quests = VBoxContainer.new(); journal_quests.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	sq.add_child(journal_quests); lq.add_child(sq)
	h.add_child(lq)
	var ln := VBoxContainer.new(); ln.size_flags_horizontal = Control.SIZE_EXPAND_FILL; ln.size_flags_vertical = Control.SIZE_EXPAND_FILL
	var t2 := Label.new(); t2.text = "Записки экспедиции «Альбатрос»"; t2.add_theme_font_size_override("font_size", 17)
	t2.add_theme_color_override("font_color", UiTheme.TEXT_GOLD)
	ln.add_child(t2)
	var sc := ScrollContainer.new(); sc.size_flags_vertical = Control.SIZE_EXPAND_FILL
	sc.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	journal_notes = VBoxContainer.new(); journal_notes.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	journal_notes.add_theme_constant_override("separation", 4)
	sc.add_child(journal_notes)
	ln.add_child(sc)
	h.add_child(ln)
	note_panel = _window("Записка", Vector2(720, 440))
	note_title = Label.new(); note_title.add_theme_font_size_override("font_size", 18)
	note_title.add_theme_color_override("font_color", UiTheme.TEXT_GOLD)
	note_panel.get_node("V").add_child(note_title)
	var nsc := ScrollContainer.new(); nsc.size_flags_vertical = Control.SIZE_EXPAND_FILL
	nsc.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	note_text = Label.new(); note_text.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	note_text.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	note_text.add_theme_font_size_override("font_size", 16)
	nsc.add_child(note_text)
	note_panel.get_node("V").add_child(nsc)
	var close := Button.new(); close.text = "Закрыть"
	UiTheme.style_primary_btn(close)
	close.pressed.connect(func(): _set_menu(note_panel, false))
	note_panel.get_node("V").add_child(close)
	rescue_panel = _window("Спасение!", Vector2(700, 360))
	rescue_text = Label.new(); rescue_text.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	rescue_text.size_flags_vertical = Control.SIZE_EXPAND_FILL; rescue_text.add_theme_font_size_override("font_size", 17)
	rescue_panel.get_node("V").add_child(rescue_text)
	var cont := Button.new(); cont.text = "Продолжить игру"
	UiTheme.style_primary_btn(cont)
	cont.pressed.connect(func(): _set_menu(rescue_panel, false))
	rescue_panel.get_node("V").add_child(cont)
	# --- M20 UI: compact quest card top-left
	quest_card = PanelContainer.new()
	quest_card.add_theme_stylebox_override("panel", UiTheme.make_hud_pill(0.76, UiTheme.TEXT_GOLD))
	quest_card.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_place(quest_card, 0.0, 0.0, 16, 10, 440, 34)
	quest_card.grow_horizontal = Control.GROW_DIRECTION_END
	root.add_child(quest_card)
	quest_label = Label.new()
	quest_label.add_theme_font_size_override("font_size", 14)
	quest_label.add_theme_color_override("font_color", UiTheme.TEXT_GOLD)
	quest_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	quest_card.add_child(quest_label)

func open_journal() -> void:
	_set_menu(journal_panel, true)
	for c in journal_quests.get_children():
		journal_quests.remove_child(c); c.queue_free()
	for c in journal_notes.get_children():
		journal_notes.remove_child(c); c.queue_free()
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
	research_panel = _window("Стол исследований", Vector2(780, 560))
	var t := Label.new()
	t.text = "Изучайте предметы, чтобы открывать новые постройки и рецепты. Изученный предмет расходуется. Прогресс общий для всех игроков."
	t.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	t.add_theme_font_size_override("font_size", 13)
	t.add_theme_color_override("font_color", UiTheme.TEXT_MUTED)
	research_panel.get_node("V").add_child(t)
	var sc := ScrollContainer.new(); sc.size_flags_vertical = Control.SIZE_EXPAND_FILL
	sc.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	research_panel.get_node("V").add_child(sc)
	research_list = VBoxContainer.new(); research_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	research_list.add_theme_constant_override("separation", 8)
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
	# --- M23 biomes: ring atolls, freshwater springs (on charted islands) and kelp forests
	for at in world.m23_atolls:
		var ap: Vector2 = to_map.call(Vector2((at["pos"] as Vector3).x, (at["pos"] as Vector3).z))
		if chart.has_point(ap):
			var ar := maxf(float(at["rad"]) * scale, 5.0)
			c.draw_circle(ap, ar * 0.72, Color(0.24, 0.72, 0.72, 0.45))
			c.draw_arc(ap, ar, 0.0, TAU, 24, Color(0.76, 0.65, 0.42), 2.2, true)
			_m18_text(c, font, ap + Vector2(-40, ar + 12.0), "атолл", 11, M18_INK, 80.0, HORIZONTAL_ALIGNMENT_CENTER)
	for sp in world.m23_springs:
		if not player.discovered.has(str(sp["isl"])): continue
		var spp: Vector2 = to_map.call(Vector2((sp["pos"] as Vector3).x, (sp["pos"] as Vector3).z))
		if chart.has_point(spp):
			c.draw_circle(spp, 4.0, Color(0.18, 0.64, 0.88))
			c.draw_arc(spp, 4.0, 0.0, TAU, 12, M18_INK, 1.0, true)
	for kf in world.m23_kelp_forests:
		var kp: Vector2 = to_map.call(Vector2((kf["pos"] as Vector3).x, (kf["pos"] as Vector3).z))
		if chart.has_point(kp):
			c.draw_circle(kp, 4.5, Color(0.16, 0.46, 0.24, 0.72))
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
	# --- M20 UI: energy and warmth bars are already inside stat_panel; here we build status effect badges + screen FX
	_m17_box = HFlowContainer.new()
	_m17_box.add_theme_constant_override("h_separation", 8)
	_m17_box.add_theme_constant_override("v_separation", 5)
	_m17_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_place(_m17_box, 0.0, 1.0, 16, -188, 340, 30)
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
	var col: Color = info[2]
	var pill := PanelContainer.new()
	pill.add_theme_stylebox_override("panel", UiTheme.make_hud_pill(0.84, col))
	pill.tooltip_text = "%s\n%s" % [info[0], info[1]]
	pill.mouse_filter = Control.MOUSE_FILTER_PASS
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 5)
	h.mouse_filter = Control.MOUSE_FILTER_IGNORE
	pill.add_child(h)
	var ic := M17Icon.new()
	ic.kind = id
	ic.col = col
	ic.custom_minimum_size = Vector2(20, 20)
	ic.mouse_filter = Control.MOUSE_FILTER_IGNORE
	h.add_child(ic)
	var l := Label.new(); l.text = info[0]
	l.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	l.add_theme_font_size_override("font_size", 13)
	l.add_theme_color_override("font_color", col.lerp(UiTheme.TEXT_CREAM, 0.45))
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	h.add_child(l)
	return pill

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
	if _m17_items.has("bleed"): _m17_items["bleed"].modulate.a = 0.68 + 0.32 * sin(_m17_t * 4.4)
	# --- M20 UI: keep status badges neatly above stat_panel as it grows upward
	if stat_panel != null:
		var top: float = minf(stat_panel.offset_top, stat_panel.offset_bottom - stat_panel.get_combined_minimum_size().y)
		_m17_box.offset_bottom = top - 6.0
		_m17_box.offset_top = _m17_box.offset_bottom - 30.0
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
	var lq: Control = journal_quests.get_parent().get_parent()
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
	_m19s_cross = crosshair   # --- M20 UI: hide the new contextual crosshair while looking through the spyglass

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
	if v.get_child_count() > 2: v.get_child(2).visible = not compact   # the tip line (after Header + HSeparator)
	v.add_theme_constant_override("separation", 5 if compact else 8)
	for id in _m18_rows:
		var card: Control = _m18_rows[id]["card"]
		var cv: Node = card.get_child(0).get_child(1)
		var src: Label = cv.get_child(cv.get_child_count() - 1) as Label
		if src: src.visible = not compact
		card.custom_minimum_size.y = 84.0 if compact else 112.0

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
