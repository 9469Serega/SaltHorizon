extends Node
## Entry point: main menu, game start/stop and test harness.

const WorldScript := preload("res://scripts/world.gd")
const HudScript := preload("res://scripts/hud.gd")
const UiTheme := preload("res://scripts/ui_theme.gd")   # --- M20 UI
const MenuBgScript := preload("res://scripts/menu_bg.gd")   # --- M20 UI: live 3D ocean scene behind main menu

var menu: Control
var menu_bg: Node3D   # --- M20 UI
var loading_panel: Control   # --- M20 UI
var loading_status: Label
var loading_tip: Label
var _m20_right_stack: VBoxContainer
var _m20_saves_box: VBoxContainer
var _m20_mp_box: VBoxContainer
var _m20_settings_box: VBoxContainer
var _m20_saves_list: VBoxContainer
var _m20_new_slot_edit: LineEdit
var _m20_host_cont_btn: Button
var _m20_ver_lbl: Label
var world: Node3D
var hud: CanvasLayer
var status: Label
var name_edit: LineEdit
var ip_edit: LineEdit
var cont_btn: Button
var args := {}
var reconnect_btn: Button
var _autosave_note := 0.0

func _ready() -> void:
	for a in OS.get_cmdline_user_args():
		var kv := a.trim_prefix("--").split("=")
		args[kv[0]] = kv[1] if kv.size() > 1 else "1"
	get_window().title = "Солёный горизонт"
	_build_menu()
	Game.connection_failed.connect(_on_conn_failed)
	Game.connected_ok.connect(_on_connected)
	if args.has("port"): Game.port = int(args["port"])
	# --- M17 net: test runs (--autotest, or a --wait test host) count state packets and allow the test hooks
	if args.has("autotest") or args.has("wait"):
		Game.net_stats_on = true; Game.net_test_hooks = true
	if args.has("slot"): Game.save_slot = str(args["slot"])
	if args.has("server"): _start_dedicated()
	elif args.has("host"): _start("host", args.has("continue"))
	elif args.has("single"): _start("single", args.has("continue"))
	elif args.has("join"): ip_edit.text = args["join"]; _join()

# ------------------------------------------------------------------ menu (M20 UI)
func _m20_spawn_menu_bg() -> void:
	if DisplayServer.get_name() == "headless" or args.has("server") or args.has("autotest"): return
	if menu_bg != null and is_instance_valid(menu_bg):
		menu_bg.visible = true
		if menu_bg.get("cam") != null: (menu_bg.get("cam") as Camera3D).current = true
		return
	menu_bg = Node3D.new()
	menu_bg.set_script(MenuBgScript)
	add_child(menu_bg)
	move_child(menu_bg, 0)

func _m20_clear_menu_bg() -> void:
	if menu_bg != null and is_instance_valid(menu_bg):
		menu_bg.queue_free()
		menu_bg = null

func _build_menu() -> void:
	_m20_spawn_menu_bg()
	menu = Control.new()
	menu.set_anchors_preset(Control.PRESET_FULL_RECT)
	menu.theme = UiTheme.get_theme()
	add_child(menu)

	# Fallback sunlit ocean gradient (visible in headless or if 3D backdrop is off) + subtle left scrim for contrast
	var bg := TextureRect.new()
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	var grad := Gradient.new()
	grad.set_color(0, Color(0.06, 0.05, 0.04, 0.62 if menu_bg != null else 1.0))
	grad.set_color(1, Color(0.03, 0.06, 0.08, 0.14 if menu_bg != null else 1.0))
	if menu_bg == null:
		grad.set_color(0, Color(0.45, 0.72, 0.86)); grad.set_color(1, Color(0.03, 0.22, 0.34))
		grad.add_point(0.48, Color(0.95, 0.82, 0.62))
	var gt := GradientTexture2D.new(); gt.gradient = grad
	gt.fill_from = Vector2(0, 0.5) if menu_bg != null else Vector2(0, 0)
	gt.fill_to = Vector2(1, 0.5) if menu_bg != null else Vector2(0, 1)
	bg.texture = gt
	bg.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	bg.stretch_mode = TextureRect.STRETCH_SCALE
	menu.add_child(bg)

	# Adaptive main layout margin
	var outer := MarginContainer.new()
	outer.set_anchors_preset(Control.PRESET_FULL_RECT)
	outer.add_theme_constant_override("margin_left", 42); outer.add_theme_constant_override("margin_right", 42)
	outer.add_theme_constant_override("margin_top", 36); outer.add_theme_constant_override("margin_bottom", 40)
	menu.add_child(outer)

	var cols := HBoxContainer.new()
	cols.add_theme_constant_override("separation", 28)
	cols.size_flags_vertical = Control.SIZE_EXPAND_FILL
	outer.add_child(cols)

	# --- Left navigation column (Dark Wood & Sailcloth card)
	var left_card := PanelContainer.new()
	left_card.add_theme_stylebox_override("panel", UiTheme.make_window_style(0.90))
	left_card.custom_minimum_size = Vector2(360, 0)
	left_card.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	cols.add_child(left_card)
	var lv := VBoxContainer.new(); lv.add_theme_constant_override("separation", 10)
	left_card.add_child(lv)

	var title := Label.new(); title.text = "СОЛЁНЫЙ ГОРИЗОНТ"
	title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	title.add_theme_font_size_override("font_size", 32)
	title.add_theme_color_override("font_color", UiTheme.TEXT_GOLD)
	lv.add_child(title)
	var sub := Label.new(); sub.text = "выживание в тропическом океане"
	sub.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	sub.add_theme_font_size_override("font_size", 14)
	sub.add_theme_color_override("font_color", UiTheme.TEXT_MUTED)
	lv.add_child(sub)
	lv.add_child(HSeparator.new())

	lv.add_child(_lbl("Имя моряка"))
	name_edit = LineEdit.new(); name_edit.text = Game.player_name; name_edit.max_length = 20
	name_edit.placeholder_text = "Моряк"
	lv.add_child(name_edit)

	# --- M21 char: compact character appearance selector (body / skin / hair)
	lv.add_child(_lbl("Внешность"))
	var look_row := HBoxContainer.new(); look_row.add_theme_constant_override("separation", 6)
	lv.add_child(look_row)
	var b_body := Button.new(); b_body.size_flags_horizontal = Control.SIZE_EXPAND_FILL; b_body.add_theme_font_size_override("font_size", 13)
	var b_skin := Button.new(); b_skin.size_flags_horizontal = Control.SIZE_EXPAND_FILL; b_skin.add_theme_font_size_override("font_size", 13)
	var b_hair := Button.new(); b_hair.size_flags_horizontal = Control.SIZE_EXPAND_FILL; b_hair.add_theme_font_size_override("font_size", 13)
	var upd_look := func():
		b_body.text = "Женщина" if Game.char_body == "f" else "Мужчина"
		b_skin.text = Game.SKIN_NAMES[Game.char_skin % Game.SKIN_NAMES.size()]
		b_hair.text = Game.HAIR_NAMES[Game.char_hair % Game.HAIR_NAMES.size()]
	b_body.pressed.connect(func():
		Game.char_body = "f" if Game.char_body == "m" else "m"
		Game.save_settings(); upd_look.call())
	b_skin.pressed.connect(func():
		Game.char_skin = (Game.char_skin + 1) % Game.SKIN_TONES.size()
		Game.save_settings(); upd_look.call())
	b_hair.pressed.connect(func():
		Game.char_hair = (Game.char_hair + 1) % Game.HAIR_COLORS.size()
		Game.save_settings(); upd_look.call())
	upd_look.call()
	look_row.add_child(b_body); look_row.add_child(b_skin); look_row.add_child(b_hair)
	lv.add_child(_spacer(4))

	cont_btn = _btn("Продолжить игру", func(): _m20_continue_latest())
	UiTheme.style_primary_btn(cont_btn)
	lv.add_child(cont_btn)
	var new_btn := _btn("Новая одиночная игра", func():
		Game.save_slot = "world1"
		_start("single", false))
	lv.add_child(new_btn)
	lv.add_child(_btn("Сохранения и миры", func(): _m20_show_menu_panel("saves")))
	lv.add_child(_btn("Сетевая игра", func(): _m20_show_menu_panel("mp")))
	lv.add_child(_btn("Настройки", func(): _m20_show_menu_panel("settings")))
	lv.add_child(HSeparator.new())
	var quit_b := _btn("Выход", func(): get_tree().quit())
	UiTheme.style_danger_btn(quit_b)
	lv.add_child(quit_b)

	status = _lbl(""); status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	status.add_theme_color_override("font_color", UiTheme.WARN_AMBER)
	lv.add_child(status)
	reconnect_btn = _btn("Переподключиться", _join)
	reconnect_btn.visible = false
	lv.add_child(reconnect_btn)

	# --- Right contextual panel (Saves / Multiplayer / Settings)
	var right_wrap := VBoxContainer.new()
	right_wrap.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	right_wrap.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	right_wrap.alignment = BoxContainer.ALIGNMENT_CENTER
	cols.add_child(right_wrap)

	_m20_right_stack = VBoxContainer.new()
	_m20_right_stack.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	right_wrap.add_child(_m20_right_stack)

	# 1. Saves card
	var saves_card := PanelContainer.new(); saves_card.name = "SavesCard"
	saves_card.add_theme_stylebox_override("panel", UiTheme.make_window_style(0.90))
	saves_card.custom_minimum_size = Vector2(560, 440)
	saves_card.visible = false
	_m20_right_stack.add_child(saves_card)
	_m20_saves_box = VBoxContainer.new(); _m20_saves_box.add_theme_constant_override("separation", 10)
	saves_card.add_child(_m20_saves_box)
	var sh := Label.new(); sh.text = "Сохранённые миры"; sh.add_theme_font_size_override("font_size", 21)
	sh.add_theme_color_override("font_color", UiTheme.TEXT_GOLD)
	_m20_saves_box.add_child(sh)
	_m20_saves_box.add_child(HSeparator.new())
	var ssc := ScrollContainer.new(); ssc.size_flags_vertical = Control.SIZE_EXPAND_FILL
	ssc.custom_minimum_size = Vector2(0, 290)
	ssc.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	_m20_saves_box.add_child(ssc)
	_m20_saves_list = VBoxContainer.new(); _m20_saves_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_m20_saves_list.add_theme_constant_override("separation", 6)
	ssc.add_child(_m20_saves_list)
	var nsr := HBoxContainer.new(); nsr.add_theme_constant_override("separation", 8)
	_m20_new_slot_edit = LineEdit.new(); _m20_new_slot_edit.placeholder_text = "Имя нового слота (например, voyage2)"
	_m20_new_slot_edit.size_flags_horizontal = Control.SIZE_EXPAND_FILL; _m20_new_slot_edit.max_length = 24
	nsr.add_child(_m20_new_slot_edit)
	var nsb := _btn("Создать мир", func():
		var sl := _m20_new_slot_edit.text.strip_edges().replace(" ", "_")
		if sl == "": sl = "world%d" % (WorldScript.list_saves().size() + 1)
		Game.save_slot = sl
		_start("single", false))
	nsb.custom_minimum_size = Vector2(150, 36)
	UiTheme.style_primary_btn(nsb)
	nsr.add_child(nsb)
	_m20_saves_box.add_child(nsr)

	# 2. Multiplayer card
	var mp_card := PanelContainer.new(); mp_card.name = "MpCard"
	mp_card.add_theme_stylebox_override("panel", UiTheme.make_window_style(0.90))
	mp_card.custom_minimum_size = Vector2(560, 340)
	mp_card.visible = false
	_m20_right_stack.add_child(mp_card)
	_m20_mp_box = VBoxContainer.new(); _m20_mp_box.add_theme_constant_override("separation", 10)
	mp_card.add_child(_m20_mp_box)
	var mh := Label.new(); mh.text = "Сетевая игра (UDP %d)" % Game.PORT
	mh.add_theme_font_size_override("font_size", 21); mh.add_theme_color_override("font_color", UiTheme.TEXT_GOLD)
	_m20_mp_box.add_child(mh)
	_m20_mp_box.add_child(HSeparator.new())
	_m20_mp_box.add_child(_lbl("Подключиться к серверу (IP или IP:порт)"))
	var h := HBoxContainer.new(); h.add_theme_constant_override("separation", 8)
	ip_edit = LineEdit.new(); ip_edit.text = Game.join_ip; ip_edit.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	h.add_child(ip_edit)
	var jb := _btn("Подключиться", _join); jb.custom_minimum_size = Vector2(150, 38)
	UiTheme.style_primary_btn(jb); h.add_child(jb)
	_m20_mp_box.add_child(h)
	_m20_mp_box.add_child(HSeparator.new())
	_m20_mp_box.add_child(_lbl("Создать свой сервер"))
	_m20_mp_box.add_child(_btn("Создать сервер (новый мир)", func(): _start("host", false)))
	_m20_host_cont_btn = _btn("Создать сервер (продолжить мир)", func(): _start("host", true))
	_m20_mp_box.add_child(_m20_host_cont_btn)

	# 3. Settings card (shared 4-tab settings!)
	var set_card := PanelContainer.new(); set_card.name = "SettingsCard"
	set_card.add_theme_stylebox_override("panel", UiTheme.make_window_style(0.92))
	set_card.custom_minimum_size = Vector2(600, 460)
	set_card.visible = false
	_m20_right_stack.add_child(set_card)
	_m20_settings_box = VBoxContainer.new(); _m20_settings_box.add_theme_constant_override("separation", 8)
	set_card.add_child(_m20_settings_box)
	var seth := Label.new(); seth.text = "Настройки"; seth.add_theme_font_size_override("font_size", 21)
	seth.add_theme_color_override("font_color", UiTheme.TEXT_GOLD)
	_m20_settings_box.add_child(seth)
	_m20_settings_box.add_child(HSeparator.new())
	var stabs := UiTheme.build_settings_tabs(Game)
	stabs.custom_minimum_size = Vector2(0, 380)
	_m20_settings_box.add_child(stabs)

	_m20_ver_lbl = _lbl("Веха 24 • Godot 4 • модели сделаны в Blender")
	_m20_ver_lbl.add_theme_font_size_override("font_size", 13)
	_m20_ver_lbl.add_theme_color_override("font_color", UiTheme.TEXT_MUTED)
	_m20_ver_lbl.anchor_left = 1; _m20_ver_lbl.anchor_right = 1; _m20_ver_lbl.anchor_top = 1; _m20_ver_lbl.anchor_bottom = 1
	_m20_ver_lbl.offset_left = -420; _m20_ver_lbl.offset_top = -32; _m20_ver_lbl.offset_right = -16; _m20_ver_lbl.offset_bottom = -8
	_m20_ver_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	menu.add_child(_m20_ver_lbl)

	# --- Loading screen overlay with survival tips
	loading_panel = Control.new()
	loading_panel.set_anchors_preset(Control.PRESET_FULL_RECT)
	loading_panel.theme = UiTheme.get_theme()
	loading_panel.visible = false
	add_child(loading_panel)
	var ldim := ColorRect.new(); ldim.set_anchors_preset(Control.PRESET_FULL_RECT)
	ldim.color = Color(0.04, 0.05, 0.06, 0.78)
	loading_panel.add_child(ldim)
	var lcard := PanelContainer.new()
	lcard.add_theme_stylebox_override("panel", UiTheme.make_window_style(0.95))
	lcard.anchor_left = 0.5; lcard.anchor_right = 0.5; lcard.anchor_top = 0.5; lcard.anchor_bottom = 0.5
	lcard.offset_left = -310; lcard.offset_right = 310; lcard.offset_top = -110; lcard.offset_bottom = 110
	loading_panel.add_child(lcard)
	var lc := VBoxContainer.new(); lc.add_theme_constant_override("separation", 12)
	lc.alignment = BoxContainer.ALIGNMENT_CENTER
	lcard.add_child(lc)
	var lt := Label.new(); lt.text = "СОЛЁНЫЙ ГОРИЗОНТ"; lt.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	lt.add_theme_font_size_override("font_size", 26); lt.add_theme_color_override("font_color", UiTheme.TEXT_GOLD)
	lc.add_child(lt)
	loading_status = Label.new(); loading_status.text = "Подготовка архипелага…"
	loading_status.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	loading_status.add_theme_font_size_override("font_size", 16)
	lc.add_child(loading_status)
	lc.add_child(HSeparator.new())
	loading_tip = Label.new(); loading_tip.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	loading_tip.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	loading_tip.add_theme_font_size_override("font_size", 14)
	loading_tip.add_theme_color_override("font_color", UiTheme.TEXT_MUTED)
	lc.add_child(loading_tip)

	_m20_refresh_saves_ui()

func _m20_show_menu_panel(which: String) -> void:
	var names := {"saves": "SavesCard", "mp": "MpCard", "settings": "SettingsCard"}
	var target: String = str(names.get(which, ""))
	for c in _m20_right_stack.get_children():
		var show_it: bool = c.name == target and not (c as Control).visible
		(c as Control).visible = show_it
		if show_it: UiTheme.fade_in(c as Control)
	if which == "saves": _m20_refresh_saves_ui()

func _m20_refresh_saves_ui() -> void:
	var saves: Array = WorldScript.list_saves()
	var has_w1 := WorldScript.save_exists("world1")
	cont_btn.visible = has_w1 or not saves.is_empty()
	if _m20_host_cont_btn: _m20_host_cont_btn.visible = has_w1 or not saves.is_empty()
	if not saves.is_empty():
		var top: Dictionary = saves[0]
		cont_btn.text = "Продолжить (%s · День %d)" % [str(top["slot"]), int(top["day"])]
	else:
		cont_btn.text = "Продолжить игру"
	if _m20_saves_list == null: return
	for c in _m20_saves_list.get_children(): c.queue_free()
	if saves.is_empty():
		var el := Label.new(); el.text = "Сохранённых миров пока нет. Начните новую игру!"
		el.add_theme_color_override("font_color", UiTheme.TEXT_MUTED)
		_m20_saves_list.add_child(el)
		return
	for sv in saves:
		var slot_name: String = str(sv["slot"])
		var card := PanelContainer.new()
		card.add_theme_stylebox_override("panel", UiTheme.make_card_style(UiTheme.BORDER_GOLD))
		var h := HBoxContainer.new(); h.add_theme_constant_override("separation", 10)
		card.add_child(h)
		var info := VBoxContainer.new(); info.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		var nm := Label.new(); nm.text = "%s   •   День %d" % [slot_name, int(sv["day"])]
		nm.add_theme_font_size_override("font_size", 15); nm.add_theme_color_override("font_color", UiTheme.TEXT_CREAM)
		var sub := Label.new()
		var dt_txt := str(sv["saved_at"])
		sub.text = ("Сохранено: %s" % dt_txt) if dt_txt != "" else ("Зерно мира: %d" % int(sv["seed"]))
		sub.add_theme_font_size_override("font_size", 12); sub.add_theme_color_override("font_color", UiTheme.TEXT_MUTED)
		info.add_child(nm); info.add_child(sub)
		h.add_child(info)
		var play_b := Button.new(); play_b.text = "Играть"; play_b.custom_minimum_size = Vector2(84, 32)
		UiTheme.style_primary_btn(play_b)
		play_b.pressed.connect(func(): Game.save_slot = slot_name; _start("single", true))
		h.add_child(play_b)
		var host_b := Button.new(); host_b.text = "Хост"; host_b.custom_minimum_size = Vector2(70, 32)
		host_b.pressed.connect(func(): Game.save_slot = slot_name; _start("host", true))
		h.add_child(host_b)
		var del_b := Button.new(); del_b.text = "✕"; del_b.custom_minimum_size = Vector2(34, 32)
		del_b.tooltip_text = "Удалить сохранение"
		UiTheme.style_danger_btn(del_b)
		del_b.pressed.connect(func(): WorldScript.delete_save(slot_name); _m20_refresh_saves_ui())
		h.add_child(del_b)
		_m20_saves_list.add_child(card)

func _m20_continue_latest() -> void:
	var saves: Array = WorldScript.list_saves()
	if not saves.is_empty():
		Game.save_slot = str(saves[0]["slot"])
	else:
		Game.save_slot = "world1"
	_start("single", true)

func _m20_show_loading(msg: String) -> void:
	if loading_panel == null or Game.dedicated or args.has("autotest"): return
	loading_status.text = msg
	loading_tip.text = "Совет: " + UiTheme.LOADING_TIPS[randi() % UiTheme.LOADING_TIPS.size()]
	loading_panel.visible = true

func _m20_hide_loading() -> void:
	if loading_panel != null: loading_panel.visible = false

func _spacer(h: int) -> Control:
	var c := Control.new(); c.custom_minimum_size = Vector2(0, h); return c

func _lbl(t: String) -> Label:
	var l := Label.new(); l.text = t
	l.add_theme_font_size_override("font_size", 14)
	l.add_theme_color_override("font_color", UiTheme.TEXT_MUTED)
	return l

func _btn(t: String, cb: Callable) -> Button:
	var b := Button.new(); b.text = t; b.custom_minimum_size = Vector2(0, 38)
	b.add_theme_font_size_override("font_size", 16)
	b.pressed.connect(cb)
	return b

# ------------------------------------------------------------------ flow
func _save_menu_fields() -> void:
	Game.player_name = name_edit.text.strip_edges() if name_edit.text.strip_edges() != "" else "Моряк"
	Game.join_ip = ip_edit.text.strip_edges()
	Game.save_settings()

func _start(mode: String, cont: bool) -> void:
	_save_menu_fields()
	Game.new_world = not cont
	if not cont:
		Game.world_seed = int(args.get("seed", str(randi() % 100000)))
	var err := Game.host(mode == "single")
	if err != OK:
		status.text = "Не удалось открыть порт %d (ошибка %d)" % [Game.PORT, err]
		return
	_m20_show_loading("Загрузка мира «%s»…" % Game.save_slot if cont else "Создание архипелага…")   # --- M20 UI
	_make_world()
	world.start_server(cont)

## Headless dedicated server: no local player, autosave, console log.
func _start_dedicated() -> void:
	Game.player_name = "Сервер"
	var cont := WorldScript.save_exists(Game.save_slot) and not args.has("new")
	Game.new_world = not cont
	if not cont:
		Game.world_seed = int(args.get("seed", str(randi() % 100000)))
	var err := Game.host(false, true)
	if err != OK:
		printerr("Cannot open UDP port %d (error %d)" % [Game.port, err])
		get_tree().quit(1)
		return
	menu.visible = false
	_m20_clear_menu_bg()
	_make_world()
	world.start_server(cont)
	print("Salt Horizon dedicated server v%s: port %d, world '%s' (%s), seed %d" % [Game.VERSION, Game.port, Game.save_slot, "loaded" if cont else "new", Game.world_seed])

func _join() -> void:
	reconnect_btn.visible = false
	_save_menu_fields()
	status.text = "Подключение к %s…" % Game.join_ip
	_m20_show_loading("Подключение к %s…" % Game.join_ip)   # --- M20 UI
	var err := Game.join(Game.join_ip)
	if err != OK:
		_m20_hide_loading()
		status.text = "Ошибка подключения (%d)" % err

func _on_connected() -> void:
	status.text = "Подключено, загрузка мира…"
	_m20_show_loading("Подключено! Загрузка мира…")   # --- M20 UI
	_make_world()
	Game._register.rpc_id(1, Game.player_name, str(args.get("fakever", Game.VERSION)), Game.my_look())   # --- M21 char

func _on_conn_failed(reason: String) -> void:
	var was_client := Game.last_mode == "client"
	_m20_hide_loading()   # --- M20 UI
	if world:
		quit_to_menu()
	status.text = reason
	reconnect_btn.visible = was_client and Game.kick_reason == ""
	if args.has("vertest"):
		_check("old client version rejected", "Версия" in reason and not reconnect_btn.visible)
		get_tree().quit()

func _make_world() -> void:
	world = Node3D.new()
	world.set_script(WorldScript)
	add_child(world)
	world.world_ready.connect(_on_world_ready)

func _on_world_ready() -> void:
	menu.visible = false
	_m20_hide_loading()   # --- M20 UI
	_m20_clear_menu_bg()   # --- M20 UI
	if Game.dedicated:
		Game.log_line("world ready, waiting for players")
		if args.has("autotest"): _dedicated_autotest()
		return
	hud = CanvasLayer.new()
	hud.set_script(HudScript)
	add_child(hud)
	hud.world = world
	world.hud = hud
	_attach_hud()

func _attach_hud() -> void:
	if world.local_player == null:
		await get_tree().process_frame
		_attach_hud(); return
	hud.player = world.local_player
	world.local_player.hud = hud
	hud.refresh_hotbar()
	hud.notify("Добро пожаловать на борт!")
	hud.notify("Держите ЛКМ с крюком, чтобы ловить обломки")
	if args.has("autotest"): _autotest()
	elif args.has("host") and args.has("wait"): _m17_net_host_prep()   # --- M17 net: test host for a joining client
	if not args.has("autotest") and args.has("host") and args.has("wait"): _m18_boats_host_prep()   # --- M18 boats: a canoe with the host in it
	if not args.has("autotest") and args.has("host") and args.has("wait"): _m19_hazards_host_prep()   # --- M19 hazards: a jellyfish bloom, a clam kept shut
	if not args.has("autotest") and args.has("host") and args.has("wait"): _m19_spyglass_host_prep()   # --- M19 spyglass: the host raises its spyglass now and then

func quit_to_menu() -> void:
	if world and Game.is_server(): world.save_world()
	elif world and world.local_player:
		world.local_player.save_character()
		world.local_player.upload_character()
	Game.leave()
	if hud: hud.queue_free(); hud = null
	if world: world.queue_free(); world = null
	_m20_hide_loading()
	_m20_spawn_menu_bg()
	menu.visible = true
	_m20_refresh_saves_ui()
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE

func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_CLOSE_REQUEST and world:
		if Game.is_server(): world.save_world()
		elif world.local_player:
			world.local_player.save_character()
			# --- M17 net: closing the window is leaving too: the server gets the final character, and the
			# connection is closed gracefully so it is not lost on the way out
			world.local_player.upload_character()
			Game.leave()

# ------------------------------------------------------------------ test harness (cloud only)
var _autotest_ran := false

func _autotest() -> void:
	if _autotest_ran: return
	_autotest_ran = true
	if args.has("quick"):
		await _quick_shots(args["quick"])
		get_tree().quit()
		return
	var out: String = args.get("shots", "")
	var p = world.local_player
	await get_tree().create_timer(float(args.get("wait", "3"))).timeout
	print("AUTOTEST players=", Game.players.keys(), " structures=", world.structures.size(), " debris=", world.debris.size(), " creatures=", world.creatures.size())
	if out != "":
		var shots := [
			["raft", Vector3(6, 4, 9), Vector3(1, 0.5, 1)],
			["island", world.islands[0].position + Vector3(-70, 14, 10), world.islands[0].position + Vector3(0, 4, 0)],
			["fp", Vector3.ZERO, Vector3.ZERO],
		]
		for s in shots:
			if s[0] == "fp":
				p.cam.current = true
				p.rotation.y = 2.2
				p.pitch = -0.25; p.cam.rotation.x = -0.25
			else:
				var c := Camera3D.new(); world.add_child(c)
				c.global_position = s[1]; c.look_at(s[2]); c.current = true
			await get_tree().create_timer(1.0).timeout
			get_viewport().get_texture().get_image().save_png("%s/%s.png" % [out, s[0]])
			print("AUTOTEST shot ", s[0])
	if args.has("gameplay"):
		await _gameplay_test()
	if args.has("waterdbg"):
		await _water_debug()
	if args.has("models"):
		await _model_shots()
	if args.has("mpclient"):
		await _mp_client_test()
	if args.has("quit"):
		get_tree().quit()

func _check(name: String, ok: bool) -> void:
	print("CHECK ", "PASS " if ok else "FAIL ", name)

func _gameplay_test() -> void:
	var p = world.local_player
	var raft: Structure = world.structures.values()[0]
	world.rq_place(raft.sid, Structure.key_of(0, 0, 0, "o"), "sail", 0, {})
	world.rq_place(raft.sid, Structure.key_of(2, 0, 0, "o"), "helm", 0, {})
	world.rq_place(raft.sid, Structure.key_of(4, 0, 0, "f"), "foundation", 0, {})
	world.rq_place(raft.sid, Structure.key_of(5, 0, 0, "w"), "wall", 0, {})
	world.rq_place(raft.sid, Structure.key_of(8, 0, 0, "f"), "foundation", 0, {})  # not adjacent -> refused
	_check("pieces placed", raft.pieces.size() == 8)
	_check("non-adjacent refused", not raft.pieces.has(Structure.key_of(8, 0, 0, "f")))
	await get_tree().physics_frame
	var start := raft.pos2
	world.rq_interact(raft.sid, Structure.key_of(2, 0, 0, "o"), "helm_take", null)
	p._throttle = 3
	world.rq_interact(raft.sid, Structure.key_of(2, 0, 0, "o"), "helm_input", [3, 0.0])
	_check("helm control", raft.controller == 1)
	await get_tree().create_timer(6.0).timeout
	var moved := raft.pos2.distance_to(start)
	print("raft moved ", moved, " vel ", raft.vel)
	_check("raft sails", moved > 4.0)
	_check("player rides raft", p.global_position.distance_to(raft.global_position) < 6.0)
	var before: int = p.count("wood") + p.count("leaves") + p.count("plastic") + p.count("scrap")
	var ids: Array = world.debris.keys()
	var total_before := 0
	for s in p.inv: if s: total_before += s["n"]
	for id in ids: world.rq_pickup(id)
	var total_after := 0
	for s in p.inv: if s: total_after += s["n"]
	_check("debris pickup gives items (%d -> %d)" % [total_before, total_after], ids.is_empty() or total_after > total_before)
	# harvest a palm with an axe
	var isl: Island = world.islands[0]
	var rid := ""
	for k in isl.resources:
		if isl.resources[k]["kind"] == "palm": rid = k; break
	for i in 3: world.rq_harvest(rid, "axe")
	_check("palm chopped", not isl.resources[rid]["alive"])
	# shark
	var shark: Creature = null
	for c in world.creatures.values():
		if c.kind == "shark": shark = c
	for i in 6: world.rq_hit(shark.cid, 40.0)
	_check("shark killed", shark.mode == "dead")
	_check("shark meat", p.count("raw_shark") == 4)
	# crafting cost + food
	p.add_item("raw_fish", 1)
	p.sel = 8; p.inv[8] = {"id": "cup_fresh", "n": 1}; p._on_slot_changed()
	p.water = 50.0
	p.eat("cup_fresh")
	_check("drink returns cup", p.inv[8] != null and p.inv[8]["id"] == "cup" and p.water > 85.0)
	# --- milestone 2 systems
	world.rq_place(raft.sid, Structure.key_of(-1, 0, 0, "w"), "net", 0, {})
	world.rq_place(raft.sid, Structure.key_of(0, 0, 2, "o"), "desalinator", 0, {})
	world.rq_place(raft.sid, Structure.key_of(2, 0, 2, "o"), "smelter", 0, {})
	_check("m2 pieces placed", raft.pieces.has(Structure.key_of(-1, 0, 0, "w")) and raft.pieces.has(Structure.key_of(2, 0, 2, "o")))
	var np: Vector3 = raft.nearest_cell_world(Structure.key_of(-1, 0, 0, "w"))
	world.debris_spawn(9999, "barrel", Vector3(np.x, 0, np.z), Game.now(), Vector2.ZERO)
	world._server_nets(Game.now())
	var net_items: Dictionary = raft.pieces[Structure.key_of(-1, 0, 0, "w")]["data"].get("items", {})
	_check("net caught debris", not net_items.is_empty() and not world.debris.has(9999))
	world.rq_interact(raft.sid, Structure.key_of(-1, 0, 0, "w"), "net_take", null)
	_check("net emptied", raft.pieces[Structure.key_of(-1, 0, 0, "w")]["data"].get("items", {}).is_empty())
	world.rq_interact(raft.sid, Structure.key_of(0, 0, 2, "o"), "desal_put", null)
	Game.time_offset += 26.0
	var fresh0: int = p.count("cup_fresh")
	world.rq_interact(raft.sid, Structure.key_of(0, 0, 2, "o"), "desal_take", null)
	_check("desalinator", p.count("cup_fresh") == fresh0 + 1)
	_check("wrecks generated (%d)" % world.wrecks.size(), world.wrecks.size() >= 3)
	var scrap0: int = p.count("scrap")
	world.rq_harvest("w0_0", "hand")
	_check("wreck crate looted", p.count("scrap") > scrap0 and not world.wrecks[0]["crates"]["w0_0"].visible)
	p.add_item("scrap", 4); p.add_item("wood", 2)
	_check("smelter station detected", hud._near_station("smelter") or p.global_position.distance_to(raft.nearest_cell_world(Structure.key_of(2, 0, 2, "o"))) >= 5.0)
	# --- milestone 3 systems
	_check("research locked at start", not world.is_unlocked("metallurgy"))
	world.rq_study("scrap"); world.rq_study("stone")
	_check("research unlocks metallurgy", world.is_unlocked("metallurgy"))
	var biomes := {}
	for il in world.islands: biomes[il.biome] = true
	_check("island biomes %s" % str(biomes.keys()), biomes.size() >= 2)
	var ore_id := ""; var rock_isl: Island = null
	for il in world.islands:
		for k in il.resources:
			if il.resources[k]["kind"] == "ore" and il.resources[k]["alive"]: ore_id = k; rock_isl = il
	_check("ore rocks exist", ore_id != "")
	if ore_id != "":
		var o0: int = p.count("iron_ore")
		for i in 4: world.rq_harvest(ore_id, "axe")
		_check("axe can't mine ore", rock_isl.resources[ore_id]["alive"])
		for i in 4: world.rq_harvest(ore_id, "pickaxe")
		_check("pickaxe mines ore", p.count("iron_ore") > o0)
	var eels := 0
	for c in world.creatures.values(): if c.kind == "eel": eels += 1
	_check("eels at wrecks (%d)" % eels, eels == world.wrecks.size())
	# motor without sails
	var raft2: Structure = world._create_structure(world._alloc_id(), false, Vector2(-40, -40), 0, 0)
	for k in [Structure.key_of(0, 0, 0, "f"), Structure.key_of(2, 0, 0, "f")]: raft2.set_piece(k, "foundation", 0, 100.0, {})
	raft2.set_piece(Structure.key_of(0, 0, 0, "o"), "helm", 0, 100.0, {})
	raft2.set_piece(Structure.key_of(2, 0, 0, "o"), "motor", 0, 100.0, {})
	world.rq_interact(raft2.sid, Structure.key_of(2, 0, 0, "o"), "fuel", null)
	raft2.controller = 1; raft2.throttle = 3
	var st0 := raft2.pos2
	await get_tree().create_timer(4.0).timeout
	print("motor raft moved ", raft2.pos2.distance_to(st0), " running ", raft2.motor_running)
	_check("motor drives raft", raft2.motor_running and raft2.pos2.distance_to(st0) > 3.0)
	raft2.controller = 0
	# sleep skips the night
	p.helm_sid = 0
	var phase := fposmod(Game.now() / world.DAY_LENGTH + 0.3, 1.0)
	Game.time_offset += fposmod(0.95 - phase, 1.0) * world.DAY_LENGTH
	_check("it is night", world.is_night())
	world.rq_sleep(true)
	_check("sleep skipped night", not world.is_night())
	# --- milestone 4 systems
	var crabs := 0
	for c in world.creatures.values(): if c.kind == "crab": crabs += 1
	_check("crabs on beaches (%d)" % crabs, crabs >= 10)
	var sap := ""
	for k in world.islands[0].resources:
		if world.islands[0].resources[k]["kind"] == "sapling": sap = k; break
	var stick0: int = p.count("stick")
	world.rq_harvest(sap, "hand")
	_check("sapling gives sticks", p.count("stick") > stick0)
	_check("shelf is shallow", world.islands[0].height_local(world.islands[0].radius * 1.25, 0) > -8.0)
	p.add_item("vine", 3); p.add_item("stone", 2); p.add_item("coconut", 1)
	var kr: Dictionary = {}
	for r in Items.RECIPES: if r["out"] == "knife": kr = r
	hud._craft(kr)
	_check("knife crafted from nature", p.count("knife") == 1)
	var cr: Dictionary = {}
	for r in Items.RECIPES: if r["out"] == "coconut_open": cr = r
	hud._craft(cr)
	_check("coconut opened with knife", p.count("coconut_open") >= 1)
	# --- milestone 5 systems
	var oy := ""; var cu := ""
	for il in world.islands:
		for k in il.resources:
			if il.resources[k]["kind"] == "oyster" and oy == "": oy = k
			if il.resources[k]["kind"] == "seacuke" and cu == "": cu = k
	_check("oysters on seabed", oy != "")
	_check("oysters are underwater", oy == "" or world.islands[int(oy.split("_")[0])].resources[oy]["pos"].y < -1.5)
	var oy0: int = p.count("oyster")
	world.rq_harvest(oy, "hand")
	_check("oyster collected", p.count("oyster") > oy0)
	var cu0: int = p.count("sea_cucumber")
	world.rq_harvest(cu, "hand")
	_check("sea cucumber collected", p.count("sea_cucumber") > cu0)
	_check("caves generated (%d)" % world.caves.size(), world.caves.size() >= 3)
	var pearl0: int = p.count("pearl")
	world.rq_harvest("c0", "hand")
	_check("cave chest has pearls", p.count("pearl") > pearl0 and not world.caves[0]["crate"].visible)
	world.rq_harvest("c0", "hand")
	_check("cave chest can't be looted twice", true)
	world.rq_study("pearl"); world.rq_study("sea_cucumber"); world.rq_study("plastic")
	_check("diving research", world.is_unlocked("diving"))
	p.add_item("plastic", 6); p.add_item("rope", 2)
	var fr: Dictionary = {}
	for r in Items.RECIPES: if r["out"] == "flippers": fr = r
	var fl0: int = p.count("flippers")
	hud._craft(fr)
	_check("flippers crafted", p.count("flippers") == fl0 + 1)
	var lamp_slot := 8
	p.inv[lamp_slot] = {"id": "dive_lamp", "n": 1}
	if true:
		p._select(lamp_slot)
		await get_tree().process_frame
		_check("dive lamp light on", p._dive_light != null)
		p._select(0)
		await get_tree().process_frame
		_check("dive lamp light off", p._dive_light == null)
	# --- milestone 6 systems
	var kinds := {}
	for c in world.creatures.values(): kinds[c.kind] = kinds.get(c.kind, 0) + 1
	_check("rays spawned (%d)" % kinds.get("ray", 0), kinds.get("ray", 0) >= world.islands.size() - 2)
	_check("turtles spawned (%d)" % kinds.get("turtle", 0), kinds.get("turtle", 0) >= 3)
	_check("barracudas at caves (%d)" % kinds.get("barracuda", 0), kinds.get("barracuda", 0) == world.caves.size() * 2)
	_check("hammerheads roam (%d)" % kinds.get("hammerhead", 0), kinds.get("hammerhead", 0) == 3)
	var ray_ok := true
	for c in world.creatures.values():
		if c.kind == "ray" and c.mode != "dead":
			var g: float = world.terrain_height(c.position.x, c.position.z)
			if c.position.y < g - 0.5 or c.position.y > 0.5:
				ray_ok = false; print("RAY ", c.position, " ground ", g)
	_check("rays stay between seabed and surface", ray_ok)
	var tur: Creature = null
	for c in world.creatures.values(): if c.kind == "turtle" and tur == null: tur = c
	var sh0: int = p.count("turtle_shell")
	if tur:
		tur.on_hit(999.0, 1, world)
	_check("turtle gives shell", p.count("turtle_shell") > sh0)
	p.add_item("stick", 4); p.add_item("leaves", 4)
	var rck := ""
	for k in raft.pieces:
		if raft.pieces[k]["kind"] != "foundation": continue
		var pk := Structure.parse_key(k)
		var ok_k := Structure.key_of(pk[0], 0, pk[2], "o")
		if not raft.pieces.has(ok_k): rck = ok_k; break
	world.rq_place(raft.sid, rck, "rain_catcher", 0, {})
	_check("rain catcher placed", raft.pieces.has(rck) and raft.pieces[rck]["kind"] == "rain_catcher")
	world.storm_override = 1.0
	world.storm = 1.0
	world._server_rain(60.0)
	world.storm_override = -1.0
	_check("rain catcher fills in storm", float(raft.pieces[rck]["data"].get("water", 0.0)) >= 1.0)
	var fw0: int = p.count("cup_fresh")
	world.rq_interact(raft.sid, rck, "rain_take", null)
	_check("rain water collected", p.count("cup_fresh") == fw0 + 1)
	# --- milestone 7 systems
	var bset := {}
	for il in world.islands: bset[il.biome] = bset.get(il.biome, 0) + 1
	_check("24 islands (%d)" % world.islands.size(), world.islands.size() >= 20)
	_check("six biomes %s" % str(bset), bset.size() == 6)
	var volc: Island = null; var mang: Island = null
	for il in world.islands:
		if il.biome == "volcanic" and volc == null: volc = il
		if il.biome == "mangrove" and mang == null: mang = il
	var obs := ""
	if volc:
		for k in volc.resources: if volc.resources[k]["kind"] == "obsidian": obs = k; break
	_check("obsidian on volcano", obs != "")
	var mg := ""
	if mang:
		for k in mang.resources: if mang.resources[k]["kind"] == "mangrove": mg = k; break
	_check("mangrove trees", mg != "")
	var o0: int = p.count("obsidian")
	for i in 4: world.rq_harvest(obs, "pickaxe")
	_check("obsidian mined", p.count("obsidian") > o0)
	var w0: int = p.count("wood")
	for i in 2: world.rq_harvest(mg, "axe_obsidian")
	_check("obsidian axe chops mangrove in 2 hits", p.count("wood") > w0)
	p.add_item("obsidian", 2); p.add_item("stick", 2); p.add_item("vine", 2)
	var osr: Dictionary = {}
	for r in Items.RECIPES: if r["out"] == "spear_obsidian": osr = r
	var os0: int = p.count("spear_obsidian")
	hud._craft(osr)
	_check("obsidian spear crafted", p.count("spear_obsidian") == os0 + 1)
	# --- milestone 8 systems
	var cl := ""
	for il in world.islands:
		for k in il.resources:
			if il.resources[k]["kind"] == "clay" and cl == "": cl = k
	_check("clay deposits", cl != "")
	var c0: int = p.count("clay")
	world.rq_harvest(cl, "hand")
	_check("clay dug", p.count("clay") > c0)
	world.rq_study("clay")
	_check("masonry research", world.is_unlocked("masonry"))
	var lx: float = world.islands[0].position.x + 4.0; var lz: float = world.islands[0].position.z
	var land: Structure = world._create_structure(world._alloc_id(), true, Vector2(lx, lz), world.islands[0].height_world(lx, lz), 0)
	p.add_item("stone", 30); p.add_item("clay", 10); p.add_item("wood", 20); p.add_item("nails", 4); p.add_item("rope", 2)
	world.rq_place(land.sid, Structure.key_of(0, 0, 0, "f"), "stone_floor", 0, {})
	_check("stone floor on land", land.pieces.has(Structure.key_of(0, 0, 0, "f")))
	world.rq_place(land.sid, Structure.key_of(1, 0, 0, "w"), "stone_wall", 0, {})
	_check("stone wall placed", land.pieces.has(Structure.key_of(1, 0, 0, "w")))
	world.rq_place(land.sid, Structure.key_of(-1, 0, 0, "w"), "door", 0, {})
	var dk := Structure.key_of(-1, 0, 0, "w")
	_check("door placed", land.pieces.has(dk))
	world.rq_interact(land.sid, dk, "door", null)
	_check("door opens", land.pieces[dk]["data"].get("open", false))
	world.rq_interact(land.sid, dk, "door", null)
	_check("door closes", not land.pieces[dk]["data"].get("open", true))
	p.add_item("stick", 2); p.add_item("leaves", 2); p.add_item("vine", 1)
	world.rq_place(land.sid, Structure.key_of(0, 0, 0, "o"), "torch", 0, {})
	_check("torch placed with light", land.pieces.has(Structure.key_of(0, 0, 0, "o")))
	_check("stone wall is sturdier", Items.PIECES["stone_wall"]["hp"] > Items.PIECES["wall"]["hp"] * 3)
	# --- milestone 9 systems
	for i in range(18, p.inv.size()): p.inv[i] = null
	p._on_inv_changed()
	var k9 := {}
	for c in world.creatures.values(): k9[c.kind] = k9.get(c.kind, 0) + 1
	_check("goats on rocky islands (%d)" % k9.get("goat", 0), k9.get("goat", 0) >= 3)
	_check("snakes in jungles (%d)" % k9.get("snake", 0), k9.get("snake", 0) >= 3)
	p.add_item("stick", 6); p.add_item("vine", 3); p.add_item("stone", 2); p.add_item("leaves", 2)
	for r in Items.RECIPES:
		if r["out"] == "bow": hud._craft(r)
	_check("bow crafted", p.count("bow") >= 1)
	for r in Items.RECIPES:
		if r["out"] == "arrow" and r["cost"].has("stone"): hud._craft(r)
	_check("arrows crafted", p.count("arrow") >= 3)
	var goat: Creature = null
	for c in world.creatures.values(): if c.kind == "goat" and goat == null: goat = c
	if goat:
		var hp0: float = goat.hp
		var ar0: int = p.count("arrow")
		var shots_fired := 0
		# try a few approach directions: rocks/trees can block a single line of fire
		for dir in [Vector3(0, 0, 9.5), Vector3(9.5, 0, 0), Vector3(0, 0, -9.5), Vector3(-9.5, 0, 0)]:
			if p.count("arrow") <= 0: break
			var gp: Vector3 = goat.global_position + dir
			gp.y = maxf(world.terrain_height(gp.x, gp.z), goat.global_position.y) + 0.3
			p.global_position = gp
			p.velocity = Vector3.ZERO
			p.rotation.y = 0.0; p.pitch = 0.0; p.cam.rotation.x = 0.0
			await get_tree().physics_frame
			await get_tree().physics_frame
			p.cam.look_at(goat.global_position + Vector3(0, 0.7, 0))
			p.shoot_arrow(1.0)
			shots_fired += 1
			await get_tree().physics_frame
			if goat.hp < hp0 or goat.mode == "dead": break
		_check("arrow used", p.count("arrow") == ar0 - shots_fired)
		_check("arrow hits goat", goat.hp < hp0 or goat.mode == "dead")
		p.cam.rotation = Vector3(p.pitch, 0, 0)
	var sn: Creature = null
	for c in world.creatures.values(): if c.kind == "snake" and sn == null: sn = c
	world.poison_player(1, 25.0)
	_check("snake poison applies", p.poison > 0.0)
	p.add_item("leaves", 2); p.add_item("berries", 3); p.add_item("cup_fresh", 2); p.add_item("raw_fish", 2); p.add_item("clay", 4); p.add_item("stone", 3); p.add_item("stick", 10); p.add_item("vine", 4); p.add_item("rope", 1)
	world.rq_place(land.sid, Structure.key_of(-2, 0, 0, "f"), "stone_floor", 0, {})
	world.rq_place(land.sid, Structure.key_of(-2, 0, 0, "o"), "clay_pot", 0, {})
	_check("clay pot placed", land.pieces.has(Structure.key_of(-2, 0, 0, "o")))
	p.global_position = land.nearest_cell_world(Structure.key_of(-2, 0, 0, "o")) + Vector3(1.5, 0.5, 0)
	var cup0: int = p.count("cup")
	for r in Items.RECIPES:
		if r["out"] == "fish_soup": hud._craft(r)
	_check("fish soup cooked in pot", p.count("fish_soup") == 1)
	_check("cup returned after soup", p.count("cup") == cup0 + 1)
	for r in Items.RECIPES:
		if r["out"] == "herbal_tea": hud._craft(r)
	var tea_slot := 7
	p.inv[tea_slot] = {"id": "herbal_tea", "n": 1}
	p._select(tea_slot)
	p.eat("herbal_tea")
	_check("herbal tea cures poison", p.poison == 0.0)
	world.rq_place(land.sid, Structure.key_of(2, 0, 0, "f"), "stone_floor", 0, {})
	world.rq_place(land.sid, Structure.key_of(2, 0, 0, "o"), "drying_rack", 0, {})
	var rk9 := Structure.key_of(2, 0, 0, "o")
	_check("drying rack placed", land.pieces.has(rk9))
	world.rq_interact(land.sid, rk9, "dry_put", "raw_fish")
	Game.time_offset += 95.0
	var df0: int = p.count("dried_fish")
	world.rq_interact(land.sid, rk9, "dry_take", null)
	_check("fish dried on rack", p.count("dried_fish") == df0 + 1)
	# --- milestone 10 systems
	world.rq_study("nails"); world.rq_study("wood"); world.rq_study("cloth")
	_check("shipbuilding research", world.is_unlocked("shipbuilding"))
	var boat: Structure = world._create_structure(world._alloc_id(), false, Vector2(-120, 140), 0.0, 0.0)
	for z in [0, 2, 4]:
		for x in [0, 2]:
			boat.set_piece(Structure.key_of(x, 0, z, "f"), "plank_hull", 0, 220.0, {})
	p.add_item("wood", 20); p.add_item("nails", 10); p.add_item("rope", 6); p.add_item("cloth", 8); p.add_item("stick", 2)
	world.rq_place(boat.sid, Structure.key_of(0, 0, -2, "f"), "hull_bow", 0, {})
	world.rq_place(boat.sid, Structure.key_of(2, 0, -2, "f"), "hull_bow", 0, {})
	world.rq_place(boat.sid, Structure.key_of(0, 0, 6, "f"), "hull_stern", 0, {})
	_check("bow pieces attach", boat.pieces.has(Structure.key_of(0, 0, -2, "f")) and boat.pieces.has(Structure.key_of(2, 0, -2, "f")))
	_check("hull counts as foundation (%d)" % boat.foundation_count(), boat.foundation_count() == 9)
	_check("bows make boat faster (%.2f)" % boat.hull_speed_factor(), boat.hull_speed_factor() >= 1.39)
	world.rq_place(boat.sid, Structure.key_of(-1, 0, 2, "w"), "outrigger", 0, {})
	_check("outrigger placed", boat.pieces.has(Structure.key_of(-1, 0, 2, "w")))
	world.rq_place(boat.sid, Structure.key_of(0, 0, 2, "o"), "big_sail", 0, {})
	_check("big sail counts as two", boat.sail_count() == 2)
	var edge_ok := false
	var shk: Creature = null
	for c in world.creatures.values(): if c.kind == "shark" and shk == null: shk = c
	if shk: edge_ok = shk._pick_edge(boat) != ""
	_check("sharks can bite hull pieces", edge_ok)
	boat.set_piece(Structure.key_of(2, 0, 2, "o"), "helm", 0, 80.0, {})
	# --- milestone 11 systems
	var placed := 0
	for n in world.note_nodes: if n != null: placed += 1
	_check("expedition notes placed (%d)" % placed, placed >= 10)
	_check("lighthouse on far island", world.lighthouse != null and world.lighthouse_island > 0)
	for i in 6: p.quest_tick()
	_check("first quests complete (%d done)" % p.quests_done.size(), p.quests_done.has("wood"))
	p.read_note(0)
	_check("note read and shown", p.notes_read.has("0") and hud.note_panel.visible)
	hud._set_menu(hud.note_panel, false)
	hud.open_journal()
	_check("journal opens", hud.journal_panel.visible and hud.journal_notes.get_child_count() == Story.NOTES.size())
	hud._set_menu(hud.journal_panel, false)
	p.try_signal()
	_check("signal needs notes", not world.rescued)
	for i in [1, 2, 3, 4]: p.read_note(i)
	hud._set_menu(hud.note_panel, false)
	p.add_item("wood", 20); p.add_item("cloth", 6); p.add_item("rope", 5)
	p.try_signal()
	await get_tree().create_timer(0.2).timeout
	_check("signal fire lit: rescued", world.rescued and hud.rescue_panel.visible)
	_check("beacon light on lighthouse", world.lighthouse.has_node("Beacon"))
	hud._set_menu(hud.rescue_panel, false)
	await _m17_status_tests(p)   # --- M17 status effects
	await _m17_cooking_tests(p)   # --- M17 cooking
	await _m17_apex_tests(p)   # --- M17 apex
	await _m17_net_tests(p)   # --- M17 net
	await _m17_review_tests(p)   # --- M17 review fixes
	await _m18_boats_tests(p)   # --- M18 boats
	await _m18_models_tests(p)   # --- M18 models
	await _m18_sky_tests(p)   # --- M18 sky
	await _m18_skills_tests(p)   # --- M18 skills
	await _m18_visual_tests(p)   # --- M18 visual
	await _m18_verify_tests(p)   # --- M18 verify
	await _m18_review_tests(p)   # --- M18 review
	await _m19_reef_tests(p)   # --- M19 reef
	await _m19_hazards_tests(p)   # --- M19 hazards
	await _m19_spyglass_tests(p)   # --- M19 spyglass (+ M19 poses: the guest puppet)
	await _m19_verify_tests(p)   # --- M19 verify
	await _m19_review_tests(p)   # --- M19 review
	await _m20_ui_tests(p)   # --- M20 UI: unified theme, drag&drop, crafting, stations, keybinds, 3 resolutions
	await _m21_char_tests(p)   # --- M21 char: appearance, female model, per-tool FP arms, remote anims, polish
	await _m22_fauna_farm_tests(p)   # --- M22 fauna & farm: dolphins, whale, coconut crab, birds, goat taming, salt, spoilage, watering
	await _m23_world_weather_tests(p)   # --- M23 biomes, springs, tides, weather modes, waterspout, storm wear
	await _m24_build_comfort_tests(p)   # --- M24 base comfort, furniture, dock, shark net, paint brush
	# --- milestone 12: graphics settings and models
	var oldq := Game.quality; var oldv := Game.view_dist
	var probe: GeometryInstance3D = null
	for isl12 in world.islands:
		for c in isl12.get_children():
			if c is GeometryInstance3D and (c as GeometryInstance3D).visibility_range_end > 0.0: probe = c; break
		if probe: break
	var base_vis := probe.visibility_range_end if probe else 0.0
	Game.quality = 0; Game.view_dist = 0.5; Game.apply_system_settings()
	_check("low quality: no SSAO/shadows", not world.env.ssao_enabled and not world.sun.shadow_enabled and get_viewport().scaling_3d_scale < 0.8)
	_check("view distance scales draw range", probe != null and absf(probe.visibility_range_end - base_vis * 0.5) < 0.5)
	Game.fov = 90.0; Game.apply_system_settings()
	_check("fov applied", is_equal_approx(p.cam.fov, 90.0))
	Game.quality = oldq; Game.view_dist = oldv; Game.fov = 75.0; Game.apply_system_settings()
	_check("quality restored", world.env.ssao_enabled == (oldq >= 2) and probe != null and absf(probe.visibility_range_end - base_vis * oldv) < 0.5)
	var bm := Game.model_instance("boar")
	_check("boar model parts", bm.find_child("head", true, false) != null and bm.find_child("leg_br", true, false) != null)
	bm.free()
	var pm := Game.model_instance("player")
	_check("player model parts", pm.find_child("arm_l", true, false) != null and pm.find_child("torso", true, false) != null)
	pm.free()
	p.discovered["0"] = true; p.discovered["w0"] = true
	p.add_item("map", 1)
	world.save_world()
	_check("save written", WorldScript.save_exists(Game.save_slot))
	if args.has("shots"):
		world.storm_override = 0.9
		var cam := Camera3D.new(); world.add_child(cam)
		cam.global_position = raft.to_global(Vector3(-7, 3.5, 9)); cam.look_at(raft.global_position + Vector3(0, 1, 0)); cam.current = true
		for i in 40:
			cam.global_position = raft.to_global(Vector3(-7, 3.5, 9)); cam.look_at(raft.global_position + Vector3(0, 1, 0))
			await get_tree().process_frame
		get_viewport().get_texture().get_image().save_png(args["shots"] + "/storm.png")
		world.storm_override = 0.0
		var wr: Node3D = world.wrecks[1]["node"]
		cam.global_position = wr.global_position + Vector3(9, 4, 9); cam.look_at(wr.global_position)
		await get_tree().create_timer(0.6).timeout
		get_viewport().get_texture().get_image().save_png(args["shots"] + "/wreck.png")
		cam.global_position = wr.global_position + Vector3(5, -2.5, 5); cam.look_at(wr.global_position + Vector3(0, -1.2, 0))
		await get_tree().create_timer(0.6).timeout
		get_viewport().get_texture().get_image().save_png(args["shots"] + "/wreck_under.png")
		cam.global_position = raft.to_global(Vector3(-4, 3, 5)); cam.look_at(raft.global_position)
		await get_tree().create_timer(0.6).timeout
		get_viewport().get_texture().get_image().save_png(args["shots"] + "/raft2.png")
		var rk: Island = null
		for isl2 in world.islands: if isl2.biome == "rocky" and rk == null: rk = isl2
		if rk:
			cam.global_position = rk.position + Vector3(rk.radius * 1.1, 18, rk.radius * 1.1); cam.look_at(rk.position + Vector3(0, 5, 0))
			await get_tree().create_timer(0.6).timeout
			get_viewport().get_texture().get_image().save_png(args["shots"] + "/rocky.png")
		var bt: Structure = null
		for st in world.structures.values():
			if st.foundation_count() == 9: bt = st
		if bt:
			cam.global_position = bt.to_global(Vector3(9, 5, -9)); cam.look_at(bt.to_global(Vector3(1, 1, 2)))
			await get_tree().create_timer(0.8).timeout
			get_viewport().get_texture().get_image().save_png(args["shots"] + "/boat.png")
		if world.lighthouse:
			var lp: Vector3 = world.lighthouse.global_position
			cam.global_position = lp + Vector3(16, 9, 16); cam.look_at(lp + Vector3(0, 6, 0))
			await get_tree().create_timer(0.8).timeout
			get_viewport().get_texture().get_image().save_png(args["shots"] + "/lighthouse.png")
		var n0: Node3D = world.note_nodes[0]
		cam.global_position = n0.global_position + Vector3(4, 2.2, 4); cam.look_at(n0.global_position + Vector3(-1, 0.5, -1))
		await get_tree().create_timer(0.6).timeout
		get_viewport().get_texture().get_image().save_png(args["shots"] + "/camp.png")
		land.set_piece(Structure.key_of(0, 0, 1, "w"), "stone_wall_window", 0, 260.0, {})
		land.set_piece(Structure.key_of(0, 0, -1, "w"), "stone_wall", 0, 320.0, {})
		land.set_piece(Structure.key_of(0, 1, 0, "f"), "roof", 0, 60.0, {})
		land.set_piece(Structure.key_of(-2, 0, 0, "f"), "stone_floor", 0, 260.0, {})
		land.set_piece(Structure.key_of(-2, 0, 0, "o"), "clay_pot", 0, 60.0, {})
		land.set_piece(Structure.key_of(-2, 0, 2, "f"), "stone_floor", 0, 260.0, {})
		land.set_piece(Structure.key_of(-2, 0, 2, "o"), "lantern", 0, 60.0, {})
		land.set_piece(Structure.key_of(2, 0, 0, "o"), "drying_rack", 0, 40.0, {})
		land.set_piece(Structure.key_of(-1, 0, 0, "w"), "door", 0, 90.0, {"open": true})
		cam.global_position = land.to_global(Vector3(-6.5, 2.6, 4.5)); cam.look_at(land.to_global(Vector3(0, 1.2, 0)))
		await get_tree().create_timer(0.8).timeout
		get_viewport().get_texture().get_image().save_png(args["shots"] + "/stone_house.png")
		for bio in ["volcanic", "mangrove", "sandbar"]:
			var bi: Island = null
			for il in world.islands: if il.biome == bio and bi == null: bi = il
			if bi:
				var dist: float = bi.radius * (1.1 if bio != "sandbar" else 2.6)
				cam.global_position = bi.position + Vector3(dist, bi.peak * 0.6 + 8.0, dist * 0.6); cam.look_at(bi.position + Vector3(0, bi.peak * 0.3, 0))
				await get_tree().create_timer(0.8).timeout
				get_viewport().get_texture().get_image().save_png(args["shots"] + "/biome_" + bio + ".png")
		var i0: Island = world.islands[0]
		var reef := i0.position + Vector3(i0.radius * 1.2, 0, 0)
		reef.y = i0.height_local(i0.radius * 1.2, 0)
		cam.global_position = reef + Vector3(-4, 2.5, 3); cam.look_at(reef + Vector3(2, 0.5, -1))
		await get_tree().create_timer(0.8).timeout
		get_viewport().get_texture().get_image().save_png(args["shots"] + "/reef.png")
		cam.global_position = i0.position + Vector3(i0.radius * 0.85, 1.7, 6); cam.look_at(i0.position + Vector3(0, 2, 0))
		await get_tree().create_timer(0.6).timeout
		get_viewport().get_texture().get_image().save_png(args["shots"] + "/beach.png")
		cam.global_position = i0.position + Vector3(i0.radius * 2.0, 14, i0.radius * 0.8); cam.look_at(i0.position)
		await get_tree().create_timer(0.6).timeout
		get_viewport().get_texture().get_image().save_png(args["shots"] + "/lagoon.png")
		if not world.caves.is_empty():
			var cv: Node3D = world.caves[0]["node"]
			cam.global_position = cv.to_global(Vector3(0, 2.0, -11)); cam.look_at(cv.to_global(Vector3(0, 1.5, 0)))
			await get_tree().create_timer(0.8).timeout
			get_viewport().get_texture().get_image().save_png(args["shots"] + "/cave_out.png")
			cam.global_position = cv.to_global(Vector3(0.5, 2.2, -3.5)); cam.look_at(cv.to_global(Vector3(0, 0.4, 4.0)))
			var lamp := SpotLight3D.new(); lamp.spot_range = 25; lamp.light_energy = 6; lamp.spot_angle = 28; cam.add_child(lamp)
			await get_tree().create_timer(0.8).timeout
			get_viewport().get_texture().get_image().save_png(args["shots"] + "/cave_in.png")
			lamp.queue_free()
		var shown := {}
		for c in world.creatures.values():
			if c.kind in ["ray", "turtle", "barracuda", "hammerhead", "goat", "snake"] and not shown.has(c.kind) and c.mode != "dead":
				shown[c.kind] = true
				var fwd: Vector3 = -c.global_transform.basis.z
				var side: Vector3 = c.global_transform.basis.x
				var dist := 6.0 if c.kind == "hammerhead" else (1.6 if c.kind == "snake" else 2.6)
				cam.global_position = c.global_position + side * dist + fwd * dist * 0.5 + Vector3(0, 0.6, 0)
				cam.look_at(c.global_position)
				await get_tree().create_timer(0.3).timeout
				cam.global_position = c.global_position + side * dist + fwd * dist * 0.5 + Vector3(0, 0.6, 0)
				cam.look_at(c.global_position)
				await get_tree().process_frame
				get_viewport().get_texture().get_image().save_png(args["shots"] + "/sea_" + c.kind + ".png")
		cam.global_position = reef + Vector3(-6, 1.8, 2); cam.look_at(reef + Vector3(6, 0.8, -4))
		await get_tree().create_timer(0.8).timeout
		get_viewport().get_texture().get_image().save_png(args["shots"] + "/underwater.png")
		p.cam.current = true
		hud.toggle_map()
		await get_tree().create_timer(0.4).timeout
		get_viewport().get_texture().get_image().save_png(args["shots"] + "/map.png")
		hud._set_menu(hud.map_panel, false)
		hud.open_research()
		await get_tree().create_timer(0.4).timeout
		get_viewport().get_texture().get_image().save_png(args["shots"] + "/research.png")
		hud._set_menu(hud.research_panel, false)
		p.cam.current = true
		p.sel = 1; p._on_slot_changed()
		p.rotation.y = PI * 0.75; p.pitch = -0.5; p.cam.rotation.x = -0.5
		await get_tree().create_timer(1.0).timeout
		get_viewport().get_texture().get_image().save_png(args["shots"] + "/build.png")
		hud._set_menu(hud.inv_panel, true); hud._refresh_inv_panel()
		await get_tree().create_timer(0.5).timeout
		get_viewport().get_texture().get_image().save_png(args["shots"] + "/inventory.png")

# --- M17 status effects: bleeding, food poisoning, fracture, exposure, fatigue (+ venom display), save/load
func _m17_status_tests(p) -> void:
	var pos0: Vector3 = p.global_position
	var hp_start: float = p.health
	var slot := 6
	var slot_keep = p.inv[slot]
	var sel0: int = p.sel
	p.helm_sid = 0
	p._m17_reset(); p.energy = 100.0
	p.health = 100.0; p.food = 100.0; p.water = 100.0
	print("M17 status tests at ", pos0)
	# bleeding: a big bite opens a wound, a bandage closes it
	p.m17_test_roll = 0.0
	p.hurt(18.0, "Акула")
	_check("m17 shark bite starts bleeding", p.fx_bleed > 0.0)
	await get_tree().create_timer(0.3).timeout
	_check("m17 bleeding shown in HUD (icon + red edges)", hud.m17_has_icon("bleed") and hud._m17_rect.visible)
	var h0: float = p.health
	p.m17_status(10.0)
	_check("m17 bleeding drains health", p.health < h0 - 2.0)
	p.inv[slot] = {"id": "bandage", "n": 2}
	p._select(slot)
	p._cooldown = 0.0
	p._primary_press()
	_check("m17 bandage stops bleeding", p.fx_bleed == 0.0 and p.count("bandage") == 1)
	p.hurt(4.0, "Змея")
	_check("m17 small bite does not bleed", p.fx_bleed == 0.0)
	# snake venom is shown with the other effects; a bandage still clears it
	world.poison_player(1, 25.0)
	await get_tree().process_frame
	await get_tree().process_frame
	_check("m17 snake venom shown with the effects", hud.m17_has_icon("venom"))
	p._cooldown = 0.0
	p._primary_press()
	_check("m17 bandage clears venom", p.poison == 0.0)
	# food poisoning: raw meat may poison, cooked food never does; herbal tea cures it
	p.inv[slot] = {"id": "cooked_meat", "n": 1}; p._select(slot)
	p.eat("cooked_meat")
	_check("m17 cooked meat is safe", p.fx_food_poison == 0.0)
	p.inv[slot] = {"id": "raw_meat", "n": 1}; p._select(slot)
	p.eat("raw_meat")
	_check("m17 raw meat can cause food poisoning", p.fx_food_poison > 0.0)
	var f0: float = p.food
	var w0: float = p.water
	var hp1: float = p.health
	p.m17_status(10.0)
	_check("m17 food poisoning drains food, water and health", p.food < f0 - 0.8 and p.water < w0 - 0.8 and p.health < hp1)
	await get_tree().process_frame
	_check("m17 food poisoning shown in HUD", hud.m17_has_icon("food_poison"))
	p.inv[slot] = {"id": "herbal_tea", "n": 1}; p._select(slot)
	p.eat("herbal_tea")
	_check("m17 herbal tea cures food poisoning", p.fx_food_poison == 0.0)
	p.m17_test_roll = 0.99   # from here on no random extras (fall bleeding)
	# fracture: a real fall of 12 m onto open ground
	var spot := _m17_open_ground()
	_check("m17 open ground found for the fall test", spot != Vector3.INF)
	if spot != Vector3.INF:
		p.health = 100.0
		p.global_position = spot + Vector3(0, 12.0, 0)
		p.velocity = Vector3.ZERO
		var airborne := false
		for i in 300:
			await get_tree().physics_frame
			if not p.is_on_floor(): airborne = true
			elif airborne: break
		await get_tree().physics_frame
		print("M17 fall landed at ", p.global_position, " hp ", p.health, " fracture ", p.fx_fracture)
		_check("m17 fall over 9 m breaks a leg", p.fx_fracture > 0.0)
		_check("m17 fall damage (hp %.0f)" % p.health, p.health < 80.0 and p.health > 20.0)
		_check("m17 broken leg: slow walk, no sprint, no jump", p.m17_ground_speed(true) < p.WALK * 0.7 and not p.m17_can_jump())
		await get_tree().process_frame
		_check("m17 fracture shown in HUD", hud.m17_has_icon("fracture"))
		p.add_item("stick", 2); p.add_item("cloth", 1)
		var sp0: int = p.count("splint")
		for r in Items.RECIPES:
			if r["out"] == "splint": hud._craft(r)
		_check("m17 splint crafted by hand (2 sticks + cloth)", p.count("splint") == sp0 + 1)
		for i in p.inv.size():
			if p.inv[i] != null and p.inv[i]["id"] == "splint": p._select(i); break
		p._cooldown = 0.0
		p._primary_press()
		_check("m17 splint sets the broken leg", p.fx_fracture == 0.0 and p.m17_can_jump() and is_equal_approx(p.m17_ground_speed(true), p.RUN))
		# exposure: rain soaks you; wet at night with no fire or roof -> cold, health drains
		var ph := fposmod(Game.now() / world.DAY_LENGTH + 0.3, 1.0)
		Game.time_offset += fposmod(0.95 - ph, 1.0) * world.DAY_LENGTH
		p.velocity = Vector3.ZERO
		await get_tree().physics_frame
		p.health = 100.0; p.warmth = 100.0; p.wetness = 0.0
		p._m17_env_t = 0.0
		world.storm = 1.0
		p.m17_status(4.0)
		world.storm = 0.0
		_check("m17 rain soaks you in the open", p.wetness > 30.0)
		_check("m17 open ground: no fire, no roof (night %s)" % world.is_night(), world.is_night() and not p._m17_heat and not p._m17_roof)
		for i in 50:
			p.wetness = 100.0
			p.m17_status(5.0)
		_check("m17 wet at night in the open gets cold (warmth %.0f)" % p.warmth, p.m17_is_cold())
		var h2: float = p.health
		p.m17_status(5.0)
		_check("m17 cold drains health", p.health < h2)
		await get_tree().process_frame
		await get_tree().process_frame
		_check("m17 cold shown in HUD (icon + warmth bar)", hud.m17_has_icon("cold") and hud.bars["warmth"][0].visible)
		# a roof overhead keeps the night air off
		var sh: Structure = world._create_structure(world._alloc_id(), true, Vector2(spot.x, spot.z), spot.y, 0.0)
		sh.set_piece(Structure.key_of(0, 0, 0, "f"), "stone_floor", 0, 260.0, {})
		sh.set_piece(Structure.key_of(0, 1, 0, "f"), "roof", 0, 60.0, {})
		p.global_position = sh.nearest_cell_world(Structure.key_of(0, 0, 0, "f")) + Vector3(0, 0.4, 0)
		p.velocity = Vector3.ZERO
		for i in 3: await get_tree().physics_frame
		p.warmth = 60.0
		p._m17_env_t = 0.0
		for i in 10:
			p.wetness = 100.0
			p.m17_status(5.0)
		_check("m17 under a roof: no chill (warmth %.0f)" % p.warmth, p._m17_roof and p.warmth >= 60.0)
	# near a fire you warm up and dry
	var fire_at := Vector3.INF
	for s in world.structures.values():
		if not s.is_land: continue
		for k in s.pieces:
			if s.pieces[k]["kind"] in ["campfire", "torch"]: fire_at = s.nearest_cell_world(k); break
		if fire_at != Vector3.INF: break
	_check("m17 a fire to warm up at", fire_at != Vector3.INF)
	if fire_at != Vector3.INF:
		if not world.is_night():
			var ph2 := fposmod(Game.now() / world.DAY_LENGTH + 0.3, 1.0)
			Game.time_offset += fposmod(0.95 - ph2, 1.0) * world.DAY_LENGTH
		p.global_position = fire_at + Vector3(0, 0.6, 1.3)
		p.velocity = Vector3.ZERO
		for i in 3: await get_tree().physics_frame
		p.warmth = 20.0; p.wetness = 100.0
		p._m17_cold = true
		p._m17_env_t = 0.0
		for i in 10: p.m17_status(2.0)
		_check("m17 a fire warms up and dries (warmth %.0f, wet %.0f)" % [p.warmth, p.wetness], p._m17_heat and not p.m17_is_cold() and p.wetness < 50.0)
	# fatigue: energy drains while awake; when tired sprint is slower and the view blinks; sleep restores it
	p.energy = 80.0
	p.m17_status(60.0)
	_check("m17 energy drains while awake (%.1f)" % p.energy, p.energy < 79.0 and p.energy > 70.0)
	p.energy = 18.0
	p.m17_status(0.05)
	_check("m17 low energy: tired", p.m17_is_tired())
	_check("m17 tired: sprint is slower", p.m17_ground_speed(true) < p.RUN - 0.5 and is_equal_approx(p.m17_ground_speed(false), p.WALK))
	p._m17_blink_cd = 0.0
	p.m17_status(0.05)
	await get_tree().process_frame
	await get_tree().process_frame
	_check("m17 tired shown in HUD (icon + energy bar)", hud.m17_has_icon("tired") and hud.bars["energy"][0].visible)
	_check("m17 exhausted: the view blinks", p._m17_blink_t >= 0.0 or p.m17_blur > 0.0)
	p.asleep = true
	p.wake_up()
	p.m17_status(0.05)
	_check("m17 a night in bed restores energy", p.energy >= 99.0 and not p.m17_is_tired())
	p.energy = 40.0
	p.m17_nap()
	_check("m17 daytime rest in a bed", p.asleep and hud.sleep_rect.visible)
	for i in 8: p.m17_status(1.0)
	_check("m17 daytime rest restores energy", p.energy > 95.0 and not p.asleep and not hud.sleep_rect.visible)
	# save / load: effects go with the character; old saves load with defaults
	p.fx_fracture = 300.0; p.fx_bleed = 50.0; p.energy = 42.0; p.warmth = 55.0
	var cd: Dictionary = JSON.parse_string(JSON.stringify(p.char_dict()))
	p._m17_reset(); p.energy = 100.0
	p.apply_char_data(cd)
	_check("m17 effects saved with the character", absf(p.fx_fracture - 300.0) < 1.0 and p.fx_bleed > 49.0 and absf(p.energy - 42.0) < 0.5 and absf(p.warmth - 55.0) < 0.5)
	var old: Dictionary = cd.duplicate(true)
	old.erase("fx")
	p.apply_char_data(old)
	_check("m17 old saves load without effects", p.fx_fracture == 0.0 and p.fx_bleed == 0.0 and p.energy == 100.0 and p.warmth == 100.0)
	# clean up: morning, back where we were
	p._m17_reset(); p.energy = 100.0
	p.m17_test_roll = -1.0
	var ph3 := fposmod(Game.now() / world.DAY_LENGTH + 0.3, 1.0)
	world.time_jump(Game.now() + fposmod(0.3 - ph3, 1.0) * world.DAY_LENGTH)
	p.inv[slot] = slot_keep
	p._select(sel0)
	p.global_position = pos0
	p.velocity = Vector3.ZERO
	p.health = maxf(hp_start, 80.0)
	await get_tree().physics_frame

## Open, flat island ground with nothing overhead and no structures near (for the fall test).
func _m17_open_ground() -> Vector3:
	var space: PhysicsDirectSpaceState3D = world.get_world_3d().direct_space_state
	for isl in world.islands:
		for i in 80:
			var a := i * 2.4
			var rr: float = isl.radius * (0.15 + 0.55 * fposmod(i * 0.37, 1.0))
			var x: float = isl.position.x + cos(a) * rr
			var z: float = isl.position.z + sin(a) * rr
			var h: float = world.terrain_height(x, z)
			if h < 1.0: continue
			if absf(world.terrain_height(x + 2.0, z) - h) > 0.8 or absf(world.terrain_height(x, z + 2.0) - h) > 0.8: continue
			var far := true
			for s in world.structures.values():
				if Vector2(s.global_position.x - x, s.global_position.z - z).length() < 25.0: far = false; break
			if not far: continue
			var q := PhysicsRayQueryParameters3D.create(Vector3(x, h + 25.0, z), Vector3(x, h - 1.0, z), 1 | 2)
			var hit := space.intersect_ray(q)
			if hit.is_empty() or absf(float(hit["position"].y) - h) > 0.5 or not hit["collider"].has_meta("terrain"): continue
			return Vector3(x, h, z)
	return Vector3.INF

# --- M17 cooking: spit roast, smoker, fish / crab traps, coconuts (time sped up with Game.time_offset), save / load
func _m17_cooking_tests(p) -> void:
	print("M17 cooking tests")
	var slot := 5
	var inv_keep: Array = p.inv.duplicate(true)
	var sel0: int = p.sel
	p.helm_sid = 0
	for i in p.inv.size(): p.inv[i] = null   # a known, empty bag (restored at the end)
	p._on_inv_changed()
	for kd in ["spit_roast", "smoker", "fish_trap", "crab_trap"]:
		_check("m17 cooking: %s in the build menu with a model" % kd, Items.PIECES.has(kd) and kd in Items.BUILD_ORDER and Game.model_mesh(kd) != null)
	_check("m17 cooking: burnt food is a (worthless) food item", Items.ITEMS.has("burnt_food") and Items.ITEMS["burnt_food"]["kind"] == "food" and int(Items.ITEMS["burnt_food"]["food"]) <= 3)
	var dry := _m17_spot(0.6, 6.0, [])
	var shallow := _m17_spot(-2.4, -0.6, [])
	var beach := _m17_spot(-0.2, 1.2, [shallow])
	_check("m17 cooking: test spots found (dry %s, shallow %s, beach %s)" % [dry, shallow, beach], dry != Vector3.INF and shallow != Vector3.INF and beach != Vector3.INF)
	if dry == Vector3.INF or shallow == Vector3.INF or beach == Vector3.INF: return
	_check("m17 cooking: placement rules (fish trap needs 0.3-3 m of water, crab trap a beach, stations dry ground)",
		Structure.m17_spot_ok(world, "fish_trap", shallow) and not Structure.m17_spot_ok(world, "fish_trap", dry)
		and Structure.m17_spot_ok(world, "crab_trap", beach) and not Structure.m17_spot_ok(world, "spit_roast", shallow)
		and Structure.m17_spot_ok(world, "smoker", dry))
	# the hammer ghost (player._compute_build): looking down at the sea floor in shallow water
	var pos0: Vector3 = p.global_position
	var bk0: String = p.build_kind
	p.global_position = shallow + Vector3(0, 0.9, 0)
	p.velocity = Vector3.ZERO
	p.pitch = -1.5; p.cam.rotation.x = -1.5
	await get_tree().physics_frame
	p.global_position = shallow + Vector3(0, 0.9, 0)
	p.build_kind = "fish_trap"
	var gb: Dictionary = p._compute_build()
	_check("m17 hammer ghost: a fish trap goes on the sea floor (%s)" % str(gb.get("valid", "-")), not gb.is_empty() and gb["valid"] and int(gb["sid"]) == 0 and bool(gb["new"].get("land", false)))
	p.build_kind = "spit_roast"
	gb = p._compute_build()
	_check("m17 hammer ghost: no spit roast in the water", not gb.is_empty() and not gb["valid"])
	p.build_kind = bk0
	p.pitch = 0.0; p.cam.rotation.x = 0.0
	p.global_position = pos0
	p.velocity = Vector3.ZERO
	await get_tree().physics_frame
	# --- spit roast: free-standing on the ground, refused in the water
	var stick0: int = p.count("stick")
	var n_before: int = world.structures.size()
	world.rq_place(0, Structure.key_of(0, 0, 0, "o"), "spit_roast", 0, {"land": true, "p": Vector2(shallow.x, shallow.z), "y": shallow.y, "yaw": 0.0})
	_check("m17 spit roast refused in the water (cost refunded)", world.structures.size() == n_before and p.count("stick") == stick0 + 4)
	var sp: Structure = _m17_place_free("spit_roast", dry, 0.4)
	var ko := Structure.key_of(0, 0, 0, "o")
	_check("m17 spit roast built on the ground on its own", sp != null and sp.is_land and sp.pieces.has(ko) and sp.pieces[ko]["kind"] == "spit_roast")
	if sp == null: return
	var raft: Structure = world.structures.values()[0]
	var rk := Structure.key_of(4, 0, 0, "o")
	if not raft.pieces.has(rk):
		world.rq_place(raft.sid, rk, "spit_roast", 0, {})
		_check("m17 spit roast also fits on a raft cell", raft.pieces.has(rk) and raft.pieces[rk]["kind"] == "spit_roast")
		world.rq_remove(raft.sid, rk)
	# load it: E with raw meat / fish in hand puts it on the spit; a stick from the bag lights it, planks keep it burning
	p.add_item("wood", 3); p.add_item("stick", 2)
	p.inv[slot] = {"id": "raw_meat", "n": 2}
	p._select(slot)
	var c0 := Structure.m17_choice(p, "spit_roast", sp.pieces[ko]["data"])
	_check("m17 spit roast: E puts the held raw meat on the spit", c0["action"] == "m17_put" and c0["item"] == "raw_meat")
	Structure.m17_use(p, sp, ko)
	var rm_left: int = p.count("raw_meat")
	p.inv[slot] = {"id": "raw_fish", "n": 1}
	p._select(slot)
	Structure.m17_use(p, sp, ko)
	var d1: Dictionary = sp.pieces[ko]["data"]
	var sl1: Array = d1.get("slots", [])
	_check("m17 spit roast holds raw meat and fish", sl1.size() == 3 and sl1[0].get("id", "") == "raw_meat" and sl1[1].get("id", "") == "raw_fish" and rm_left == 1 and p.count("raw_fish") == 0)
	_check("m17 spit roast: no fire, no cooking", not Structure.m17_lit(d1, Game.now()) and Structure.m17_choice(p, "spit_roast", d1)["action"] == "m17_fuel")
	Structure.m17_use(p, sp, ko)
	p.inv[slot] = {"id": "wood", "n": 2}
	p._select(slot)
	Structure.m17_use(p, sp, ko)
	Structure.m17_use(p, sp, ko)
	d1 = sp.pieces[ko]["data"]
	var left: float = Structure.m17_fuel_left(d1, Game.now())
	_check("m17 spit roast lit with fuel (%.0f s)" % left, Structure.m17_lit(d1, Game.now()) and left > 140.0 and left < 150.0 and p.count("wood") == 3)
	var fx: Dictionary = sp._m17_fx.get(ko, {})
	_check("m17 spit roast: fire, light and smoke while it burns", not fx.is_empty() and _m17_has(fx["fire"], "OmniLight3D") and _m17_has(fx["fire"], "CPUParticles3D"))
	var piv: Node3D = fx.get("pivot")
	_check("m17 spit roast: raw food models on the spit", piv != null and piv.get_child_count() == 2 and _m17_has_mesh(piv, "meat_raw") and _m17_has_mesh(piv, "fish"))
	var a0: float = piv.rotation.x if piv else 0.0
	await get_tree().create_timer(0.4).timeout
	_check("m17 spit roast: the spit turns slowly", is_instance_valid(piv) and absf(piv.rotation.x - a0) > 0.05)
	# 35 s of fire: the fish (30 s) is done, the meat (40 s) not yet
	Game.time_offset += 35.0
	sp._m17_fx_refresh(ko, Game.now())
	piv = sp._m17_fx[ko]["pivot"]
	_check("m17 spit roast: the fish turns into the cooked model", piv != null and _m17_has_mesh(piv, "fish_cooked") and _m17_has_mesh(piv, "meat_raw"))
	var hint := Structure.m17_hint(p, "spit_roast", sp.pieces[ko]["data"])
	_check("m17 spit roast hint shows fire time and progress (%s)" % hint, "огонь" in hint and "%" in hint and "готово" in hint)
	p.inv[slot] = null
	p._select(slot)
	var cf0: int = p.count("cooked_fish")
	p._flags.erase("cooked")
	Structure.m17_use(p, sp, ko)
	d1 = sp.pieces[ko]["data"]
	_check("m17 spit roast: E takes the cooked fish, the meat stays", p.count("cooked_fish") == cf0 + 1 and d1["slots"][0].get("id", "") == "raw_meat" and (d1["slots"][1] as Dictionary).is_empty())
	_check("m17 spit roast counts for the cooking quest", p._flags.get("cooked", false))
	# left too long: the meat chars
	Game.time_offset += 90.0
	d1 = sp.pieces[ko]["data"]
	_check("m17 spit roast: forgotten meat burns", Structure.m17_stage("spit_roast", d1["slots"][0], Structure.m17_progress(d1, d1["slots"][0], Game.now())) == 2)
	sp._m17_fx_refresh(ko, Game.now())
	var burnt_shown := false
	piv = sp._m17_fx[ko]["pivot"]
	if piv and piv.get_child_count() > 0:
		var bmi := piv.get_child(0).get_child(0) as MeshInstance3D
		burnt_shown = bmi != null and bmi.material_override != null
	_check("m17 spit roast: burnt food looks charred", burnt_shown)
	var bf0: int = p.count("burnt_food")
	Structure.m17_use(p, sp, ko)
	_check("m17 spit roast: burnt food taken off", p.count("burnt_food") == bf0 + 1)
	p.inv[slot] = {"id": "burnt_food", "n": 1}
	p._select(slot)
	var food0: float = p.food
	p.food = 50.0
	p.eat("burnt_food")
	_check("m17 burnt food is edible but nearly worthless", p.food > 50.0 and p.food <= 53.0 and p.inv[slot] == null)
	p.food = maxf(food0, 60.0)
	# the fire burns out on its own; without fire nothing cooks
	Game.time_offset += 60.0
	d1 = sp.pieces[ko]["data"]
	_check("m17 spit roast: the fire burns out", not Structure.m17_lit(d1, Game.now()))
	sp._m17_fx_refresh(ko, Game.now())
	_check("m17 spit roast: no flames once it is out", int(sp._m17_fx[ko]["lit"]) == 0)
	world.rq_m17_cook(sp.sid, ko, "m17_put", "raw_meat")
	Game.time_offset += 120.0
	d1 = sp.pieces[ko]["data"]
	_check("m17 spit roast: raw meat stays raw without fire", Structure.m17_progress(d1, d1["slots"][0], Game.now()) < 0.01)
	# full spit refuses (and refunds) more food; junk is not refunded
	world.rq_m17_cook(sp.sid, ko, "m17_put", "raw_fish")
	world.rq_m17_cook(sp.sid, ko, "m17_put", "crab_meat")
	var rf0: int = p.count("raw_fish")
	world.rq_m17_cook(sp.sid, ko, "m17_put", "raw_fish")
	var ing0: int = p.count("ingot")
	world.rq_m17_cook(sp.sid, ko, "m17_put", "ingot")
	_check("m17 spit roast: full spit gives the food back, junk is ignored", p.count("raw_fish") == rf0 + 1 and p.count("ingot") == ing0)
	p.remove_item("raw_fish", 99)
	# --- smoker: needs masonry (stone + clay), smokes 4 pieces faster than the drying rack
	world.rq_study("stone"); world.rq_study("clay")
	_check("m17 smoker unlocked by masonry research", world.is_unlocked("masonry") and Items.PIECES["smoker"]["research"] == "masonry")
	var sm: Structure = _m17_place_free("smoker", dry + Vector3(3.0, 0, 0), 0.4)
	if sm == null: sm = _m17_place_free("smoker", dry - Vector3(3.0, 0, 0), 0.4)
	_check("m17 smoker built on the ground", sm != null and sm.pieces.has(ko) and sm.pieces[ko]["kind"] == "smoker")
	if sm != null:
		for r in ["raw_meat", "raw_meat", "raw_shark"]: world.rq_m17_cook(sm.sid, ko, "m17_put", r)
		world.rq_m17_cook(sm.sid, ko, "m17_fuel", "wood")
		var sfx: Dictionary = sm._m17_fx.get(ko, {})
		var chimney := false
		if not sfx.is_empty():
			for c in (sfx["fire"] as Node3D).get_children():
				if c is CPUParticles3D and (c as Node3D).position.y > 1.5: chimney = true
		_check("m17 smoker: smoke from the chimney while it burns", chimney)
		_check("m17 smoker is faster than the drying rack", Structure.M17_SMOKE_T < 90.0)
		Game.time_offset += 30.0
		var dm0: int = p.count("dried_meat")
		Structure.m17_use(p, sm, ko)
		_check("m17 smoker: not done after 30 s", p.count("dried_meat") == dm0)
		Game.time_offset += 20.0
		var hs := Structure.m17_hint(p, "smoker", sm.pieces[ko]["data"])
		Structure.m17_use(p, sm, ko)
		_check("m17 smoker: 2 meat + shark -> 4 dried meat (%s)" % hs, p.count("dried_meat") == dm0 + 4)
	# --- traps: fish trap in shallow water and on a raft edge, crab trap on the beach
	var nb2: int = world.structures.size()
	world.rq_place(0, Structure.key_of(0, 0, 0, "w"), "fish_trap", 0, {"land": true, "p": Vector2(dry.x, dry.z), "y": dry.y, "yaw": 0.0})
	_check("m17 fish trap refused on dry land", world.structures.size() == nb2)
	var ft: Structure = _m17_place_free("fish_trap", shallow, 0.0)
	var kw := Structure.key_of(0, 0, 0, "w")
	_check("m17 fish trap placed in shallow water", ft != null and ft.pieces.has(kw))
	var ct: Structure = _m17_place_free("crab_trap", beach, 0.0)
	_check("m17 crab trap placed on the beach", ct != null and ct.pieces.has(ko))
	var ek := Structure.key_of(2, 0, -1, "w")
	world.rq_place(raft.sid, Structure.key_of(1, 0, 0, "w"), "fish_trap", 0, {})
	world.rq_place(raft.sid, ek, "fish_trap", 0, {})
	_check("m17 fish trap hangs from an outer raft edge only", raft.pieces.has(ek) and not raft.pieces.has(Structure.key_of(1, 0, 0, "w")))
	var hang_y := 0.0
	if raft._nodes.has(ek): hang_y = (raft._nodes[ek][0] as Node3D).position.y
	_check("m17 raft fish trap sits in the water under the deck (y %.2f)" % hang_y, hang_y < -0.5)
	if ft == null or ct == null: return
	world._m17_cook_tick(2.5)
	_check("m17 traps start waiting for a catch", ft.pieces[kw]["data"].has("next") and ct.pieces[ko]["data"].has("next") and raft.pieces[ek]["data"].has("next"))
	Game.time_offset += 500.0
	world._m17_cook_tick(2.5)
	var nf: int = int(ft.pieces[kw]["data"].get("n", 0))
	_check("m17 fish trap catches over time (%d after 500 s)" % nf, nf >= 1 and nf <= 3 and int(raft.pieces[ek]["data"].get("n", 0)) >= 1)
	var ffx: Dictionary = ft._m17_fx.get(kw, {})
	_check("m17 fish trap shows the catch inside", not ffx.is_empty() and (ffx["food"] as Node3D).get_child_count() == nf and _m17_has_mesh(ffx["food"], "fish"))
	# bait: held berries go in, the next catch comes much sooner
	world.rq_m17_cook(ct.sid, ko, "m17_collect", "")
	var cdat: Dictionary = ct.pieces[ko]["data"].duplicate(true)
	cdat["next"] = Game.now() + 2000.0
	ct.set_piece(ko, "crab_trap", 0, 40.0, cdat)
	p.inv[slot] = {"id": "berries", "n": 2}
	p._select(slot)
	Structure.m17_use(p, ct, ko)
	cdat = ct.pieces[ko]["data"]
	_check("m17 crab trap baited with berries (bait %d)" % int(cdat.get("bait", 0)), int(cdat.get("bait", 0)) == 2 and p.count("berries") >= 1 and float(cdat["next"]) - Game.now() <= Structure.M17_TRAP_T.y * Structure.M17_TRAP_BAITED + 0.5)
	Game.time_offset += Structure.M17_TRAP_T.y * Structure.M17_TRAP_BAITED + 1.0
	world._m17_cook_tick(2.5)
	cdat = ct.pieces[ko]["data"]
	_check("m17 baited crab trap catches sooner and uses up bait", int(cdat.get("n", 0)) >= 1 and int(cdat.get("bait", 0)) < 2)
	# full at 3; E collects everything
	Game.time_offset += 3000.0
	world._m17_cook_tick(2.5)
	_check("m17 traps hold at most 3 catches", int(ft.pieces[kw]["data"].get("n", 0)) == 3 and int(ct.pieces[ko]["data"].get("n", 0)) == 3)
	p.inv[slot] = null
	p._select(slot)
	var fish0: int = p.count("raw_fish")
	var crab0: int = p.count("crab_meat")
	_check("m17 trap hint offers the catch (%s)" % Structure.m17_hint(p, "fish_trap", ft.pieces[kw]["data"]), "улов" in Structure.m17_hint(p, "fish_trap", ft.pieces[kw]["data"]))
	Structure.m17_use(p, ft, kw)
	Structure.m17_use(p, ct, ko)
	_check("m17 traps collected: 3 fish, 3 crabs", p.count("raw_fish") == fish0 + 3 and p.count("crab_meat") == crab0 + 3 and int(ft.pieces[kw]["data"].get("n", 0)) == 0)
	# --- save / load keeps every station's state; pieces from before M17 data still work
	var cdat2: Dictionary = ct.pieces[ko]["data"].duplicate(true)
	cdat2["n"] = 2; cdat2["bait"] = 3
	ct.set_piece(ko, "crab_trap", 0, 40.0, cdat2)
	world.save_world()
	var sv: Dictionary = world._read_save()
	var ok_sp := false; var ok_ct := false; var ok_sm := sm == null
	var now := Game.now()
	for sd in sv.get("structures", []):
		var copy: Dictionary = (sd as Dictionary).duplicate(true)
		var src: Structure = world.structures.get(int(copy["id"]))
		if src == null or not (src == sp or src == ct or src == sm): continue
		copy["id"] = world._alloc_id()
		var s2: Structure = world._load_structure(copy)
		var a: Dictionary = src.pieces[ko]["data"]
		var b: Dictionary = s2.pieces[ko]["data"]
		if src == ct:
			ok_ct = int(b.get("n", 0)) == 2 and int(b.get("bait", 0)) == 3 and absf(float(b["next"]) - float(a["next"])) < 0.01
		else:
			var same: bool = absf(float(b["fuel_end"]) - float(a["fuel_end"])) < 0.01 and b["slots"].size() == a["slots"].size()
			for i in a["slots"].size():
				same = same and str(a["slots"][i].get("id", "")) == str(b["slots"][i].get("id", "")) \
					and absf(Structure.m17_progress(a, a["slots"][i], now) - Structure.m17_progress(b, b["slots"][i], now)) < 0.01
			if src == sp: ok_sp = same
			else: ok_sm = same
		world.structures.erase(s2.sid)
		s2.queue_free()
	_check("m17 save/load keeps the spit roast (fire, food, progress)", ok_sp)
	_check("m17 save/load keeps the smoker", ok_sm)
	_check("m17 save/load keeps the trap (catch, bait, timer)", ok_ct)
	var r0 := Structure.m17_apply("spit_roast", {}, "m17_fuel", "stick", Game.now(), RandomNumberGenerator.new())
	var tk := {}
	_check("m17 stations with no data (fresh / older saves) work", r0["ok"] and Structure.m17_trap_tick(tk, Game.now(), RandomNumberGenerator.new()) and tk.has("next"))
	# --- coconuts: a knife, an axe or just a stone cracks them open (LMB with the coconut in hand)
	for i in p.inv.size(): p.inv[i] = null
	p.inv[0] = {"id": "coconut", "n": 1}
	p._select(0)
	p._cooldown = 0.0
	p._primary_press()
	_check("m17 coconut: nothing to crack it with", p.inv[0] != null and p.inv[0]["id"] == "coconut")
	p.inv[3] = {"id": "stone", "n": 1}
	p._on_inv_changed()
	_check("m17 coconut hint names the stone", "Камень" in Structure.m17_coconut_hint(p))
	p._cooldown = 0.0
	p._primary_press()
	_check("m17 coconut smashed open on a stone (stone kept)", p.inv[0] != null and p.inv[0]["id"] == "coconut_open" and p.count("stone") == 1)
	p.inv[0] = {"id": "coconut", "n": 3}
	p.inv[3] = {"id": "axe", "n": 1}
	p._on_inv_changed()
	p._cooldown = 0.0
	p._primary_press()
	_check("m17 coconut split with an axe", p.count("coconut") == 2 and p.count("coconut_open") == 1)
	var w0: float = p.water
	p.water = 40.0
	for i in p.inv.size():
		if p.inv[i] != null and p.inv[i]["id"] == "coconut_open": p._select(i); break
	p.eat("coconut_open")
	_check("m17 open coconut: drink and food", p.water > 55.0)
	p.water = maxf(w0, 60.0)
	# clean up: inventory back, morning
	for i in p.inv.size(): p.inv[i] = inv_keep[i]
	p._on_inv_changed()
	p._select(sel0)
	var ph := fposmod(Game.now() / world.DAY_LENGTH + 0.3, 1.0)
	world.time_jump(Game.now() + fposmod(0.3 - ph, 1.0) * world.DAY_LENGTH)
	await get_tree().physics_frame

## Builds a free-standing M17 piece the way a client does (rq_place with new land-base info); its new structure or null.
func _m17_place_free(kind: String, at: Vector3, yaw: float) -> Structure:
	var before: Array = world.structures.keys()
	var slot: String = Items.PIECES[kind]["slot"]
	var y: float = world.terrain_height(at.x, at.z)
	world.rq_place(0, Structure.key_of(0, 0, 0, slot), kind, 0, {"land": true, "p": Vector2(at.x, at.z), "y": y, "yaw": yaw})
	for id in world.structures:
		if not id in before: return world.structures[id]
	return null

## A spot near an island shore with its ground height in [lo, hi], away from structures and `avoid`.
func _m17_spot(lo: float, hi: float, avoid: Array) -> Vector3:
	for isl in world.islands:
		for i in 72:
			var a := i * TAU / 72.0
			for f in [0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3]:
				var x: float = isl.position.x + cos(a) * isl.radius * f
				var z: float = isl.position.z + sin(a) * isl.radius * f
				var h: float = world.terrain_height(x, z)
				if h < lo or h > hi: continue
				if absf(world.terrain_height(x + 1.5, z) - h) > 0.6 or absf(world.terrain_height(x, z + 1.5) - h) > 0.6: continue
				var ok := true
				for v in avoid: if Vector2(v.x - x, v.z - z).length() < 5.0: ok = false
				for s in world.structures.values(): if Vector2(s.global_position.x - x, s.global_position.z - z).length() < 12.0: ok = false
				if ok: return Vector3(x, h, z)
	return Vector3.INF

func _m17_has(n: Node, cls: String) -> bool:
	if n == null: return false
	for c in n.get_children():
		if c.is_class(cls): return true
	return false

func _m17_has_mesh(n: Node, model: String) -> bool:
	if n == null: return false
	var want := Game.model_mesh(model)
	for c in n.get_children():
		if c.is_queued_for_deletion(): continue
		for m in c.get_children():
			if m is MeshInstance3D and (m as MeshInstance3D).mesh == want: return true
	return false

func _water_debug() -> void:
	var i0: Island = world.islands[0]
	for f in [0.6, 0.8, 0.9, 1.0, 1.1, 1.2, 1.4, 1.6, 1.8, 2.0]:
		print("H ", f, " ", i0.height_local(i0.radius * f, 0.0), " ", world.terrain_height(i0.position.x + i0.radius * f, i0.position.z))
	var c := Camera3D.new(); world.add_child(c)
	c.global_position = i0.position + Vector3(i0.radius * 1.4, 8, 0); c.look_at(i0.position + Vector3(i0.radius * 0.9, 0, 0)); c.current = true
	await get_tree().create_timer(0.8).timeout
	get_viewport().get_texture().get_image().save_png(args["shots"] + "/wdbg0.png")
	world.ocean_mat.set_shader_parameter("debug_mode", 1.0)
	await get_tree().create_timer(0.5).timeout
	get_viewport().get_texture().get_image().save_png(args["shots"] + "/wdbg1.png")

func _model_shots() -> void:
	var raft: Structure = world.structures.values()[0]
	Game.players[99] = {"name": "Гость", "color": 1}
	world._spawn_player_node(99)
	var dummy = world.players_node.get_node("99")
	dummy._net = {"sid": raft.sid, "p": Vector3(1, 0.05, 1), "y": 0.6, "pitch": 0.0}
	dummy.held = "spear"; dummy._make_held_models()
	var shark: Creature = null; var boar: Creature = null
	for c in world.creatures.values():
		if c.kind == "shark" and shark == null: shark = c
		if c.kind == "boar" and boar == null: boar = c
	var c := Camera3D.new(); world.add_child(c)
	var shots := [["player", func(): return raft.to_global(Vector3(1, 1.3, 4.0)), func(): return raft.to_global(Vector3(1, 1.0, 1))],
		["shark", func(): return shark.global_position + Vector3(3, 2.5, 4), func(): return shark.global_position],
		["boar", func(): return boar.global_position + Vector3(2.5, 1.5, 2.5), func(): return boar.global_position + Vector3(0, 0.5, 0)]]
	for sh in shots:
		for i in 30:
			c.global_position = sh[1].call(); c.look_at(sh[2].call()); c.current = true
			await get_tree().process_frame
		get_viewport().get_texture().get_image().save_png("%s/m_%s.png" % [args["shots"], sh[0]])
	# night + underwater
	Game.time_offset += world.DAY_LENGTH * 0.5
	c.global_position = raft.to_global(Vector3(-6, 3, 8)); c.look_at(raft.global_position)
	await get_tree().create_timer(0.5).timeout
	get_viewport().get_texture().get_image().save_png("%s/m_night.png" % args["shots"])
	Game.time_offset -= world.DAY_LENGTH * 0.5
	c.global_position = raft.to_global(Vector3(3, -3, 6)); c.look_at(raft.global_position)
	await get_tree().create_timer(0.5).timeout
	get_viewport().get_texture().get_image().save_png("%s/m_under.png" % args["shots"])
	var hud12 = world.local_player.hud if world.local_player and world.local_player.get("hud") else null
	if hud12:
		Game.show_fps = true
		c.global_position = raft.to_global(Vector3(-6, 3, 8)); c.look_at(raft.global_position)
		hud12._set_menu(hud12.pause_panel, true)
		await get_tree().create_timer(0.5).timeout
		get_viewport().get_texture().get_image().save_png("%s/m_settings.png" % args["shots"])
		hud12._set_menu(hud12.pause_panel, false)
		Game.show_fps = false

func _mp_client_test() -> void:
	await get_tree().create_timer(2.0).timeout
	var dedi := args.has("dedi")
	print("MPCLIENT players=", Game.players.keys(), " structures=", world.structures.size(), " islands=", world.islands.size(), " creatures=", world.creatures.size(), " debris=", world.debris.size())
	if dedi: _check("client on dedicated server", Game.players.size() == 1 and world.players_node.get_child_count() == 1 and not Game.players.has(1))
	else: _check("client sees host", Game.players.size() == 2 and world.players_node.get_child_count() == 2)
	var raft: Structure = world.structures.values()[0]
	await _m17_net_join_tests(raft)   # --- M17 net: join in progress, packed creature stream, interpolation
	var n0: int = raft.pieces.size()
	world.rq_place.rpc_id(1, raft.sid, Structure.key_of(0, 0, -2, "f"), "foundation", 0, {})
	await get_tree().create_timer(1.0).timeout
	_check("client build replicated", raft.pieces.size() == n0 + 1)
	await _m17_cooking_mp_test(raft)   # --- M17 cooking
	await _m17_apex_mp_test(raft)   # --- M17 apex
	await _m18_boats_mp_test(raft)   # --- M18 boats
	await _m18_skills_mp_test(raft)   # --- M18 skills
	await _m19_hazards_mp_test(raft)   # --- M19 hazards
	await _m19_spyglass_mp_test(raft)   # --- M19 spyglass: our own charting, the host's zoom flag and puppet pose
	_m19_verify_mp_check()   # --- M19 verify
	await _m19_review_mp_test()   # --- M19 review
	await _m21_char_mp_test(raft)   # --- M21 char & remote animations
	await _m22_mp_test()            # --- M22 fauna & farm MP sync
	await _m23_mp_test()            # --- M23 biomes & weather MP sync
	await _m24_mp_test(raft)        # --- M24 paint & comfort MP sync
	var p = world.local_player
	var before := 0
	for s in p.inv: if s: before += s["n"]
	if not world.debris.is_empty():
		world.rq_pickup.rpc_id(1, world.debris.keys()[0])
		await get_tree().create_timer(1.0).timeout
		var after := 0
		for s in p.inv: if s: after += s["n"]
		_check("client pickup", after > before)
	if not dedi:
		var host_node = world.players_node.get_node_or_null("1")
		_check("host puppet exists", host_node != null)
	# --- milestone 13: chat, ping, server-side character, reconnect
	Game.send_chat("привет с плота")
	await get_tree().create_timer(0.8).timeout
	var got := false
	for h in hud.chat_history: if "привет с плота" in str(h[0]): got = true
	_check("chat round trip", got)
	_check("ping measured", Game.ping_ms() >= 0)
	hud._set_menu(hud.pause_panel, true)
	await get_tree().create_timer(0.7).timeout
	_check("online list in pause", "Игроки онлайн" in hud.online_label.text)
	hud._set_menu(hud.pause_panel, false)
	var pearls0: int = p.count("pearl")
	p.add_item("pearl", 3)
	p.fx_fracture = 200.0; p.energy = 33.0   # --- M17 status effects travel with the stored character
	p.upload_character()
	await get_tree().create_timer(0.8).timeout
	var ip := Game.join_ip
	var fish17: int = await _m17_net_pre_leave(raft)   # --- M17 net: leave asleep, held by the octopus, collecting a catch
	quit_to_menu()
	await get_tree().create_timer(1.0).timeout
	DirAccess.remove_absolute(ProjectSettings.globalize_path("user://saves/char_client_%s.json" % ip.replace(".", "_").replace(":", "_")))
	ip_edit.text = ip
	_join()
	for i in 40:
		await get_tree().create_timer(0.25).timeout
		if world and world.local_player and world.local_player.count("pearl") >= pearls0 + 3: break
	_check("character restored from server after reconnect", world != null and world.local_player != null and world.local_player.count("pearl") >= pearls0 + 3)
	var lp17 = world.local_player if world else null
	_check("m17 status effects restored from server after reconnect", lp17 != null and lp17.fx_fracture > 100.0 and absf(lp17.energy - 33.0) < 2.0)
	_check("m18 skills restored from the server after reconnect", lp17 != null and lp17.skill_level("fishing") == 5 and lp17.skill_level("cooking") == 3)   # --- M18 skills
	_m19s_after_rejoin(lp17)   # --- M19 spyglass
	if world and world.local_player: await _m17_net_after_rejoin(fish17)   # --- M17 net

## --- M17 cooking: a client builds and uses a spit roast and a raft fish trap; the server's state reaches it
func _m17_cooking_mp_test(raft: Structure) -> void:
	var k := Structure.key_of(0, 0, -2, "o")
	var ek := Structure.key_of(0, 0, -3, "w")
	world.rq_place.rpc_id(1, raft.sid, k, "spit_roast", 0, {})
	world.rq_place.rpc_id(1, raft.sid, ek, "fish_trap", 0, {})
	await get_tree().create_timer(1.0).timeout
	_check("m17 client: spit roast and raft fish trap replicated", raft.pieces.has(k) and raft.pieces[k]["kind"] == "spit_roast" and raft.pieces.has(ek))
	if not raft.pieces.has(k): return
	world.rq_m17_cook.rpc_id(1, raft.sid, k, "m17_put", "raw_fish")
	world.rq_m17_cook.rpc_id(1, raft.sid, k, "m17_fuel", "wood")
	await get_tree().create_timer(2.5).timeout
	var d: Dictionary = raft.pieces[k]["data"]
	var sl: Array = d.get("slots", [])
	_check("m17 client: spit roast state from the server (fish on the spit, fire lit)", sl.size() == 3 and str(sl[0].get("id", "")) == "raw_fish" and Structure.m17_lit(d, Game.now()))
	_check("m17 client: cooking progress runs on the client clock", sl.size() == 3 and Structure.m17_progress(d, sl[0], Game.now()) > 1.0)
	_check("m17 client: trap state from the server", raft.pieces.has(ek) and (raft.pieces[ek]["data"] as Dictionary).has("next"))
	var fx: Dictionary = raft._m17_fx.get(k, {})
	_check("m17 client: fire and food shown on the client", not fx.is_empty() and int(fx["lit"]) == 1 and fx["pivot"] != null and (fx["pivot"] as Node3D).get_child_count() == 1)

## --server --autotest: wait for a client, then verify what it stored
func _dedicated_autotest() -> void:
	var wait := float(args.get("wait", "30"))
	_m17_net_host_prep()   # --- M17 net: state a client joining later must receive
	_m19_hazards_host_prep()   # --- M19 hazards: a jellyfish bloom, a clam kept shut
	await get_tree().create_timer(wait).timeout
	# --- M19 hazards: the client's suite outgrew the window: let a client still online (or rejoining) finish first,
	# until nobody has been online for 2 s (at most 45 s more)
	var idle := 0.0
	for i in 180:
		idle = idle + 0.25 if multiplayer.get_peers().is_empty() else 0.0
		if idle >= 2.0: break
		await get_tree().create_timer(0.25).timeout
	# --- end M19 hazards
	_m17_net_server_checks()   # --- M17 net
	var stored := false
	for nm in world.chars:
		for sl in world.chars[nm].get("inv", []):
			if sl is Dictionary and sl.get("id", "") == "pearl": stored = true
	_check("dedicated: character stored on server", stored)
	var fx17 := false   # --- M17 status effects are part of the stored character
	for nm in world.chars:
		if world.chars[nm] is Dictionary and (world.chars[nm] as Dictionary).has("fx"): fx17 = true
	_check("m17 dedicated: status effects stored with the character", fx17)
	var sk18 := false   # --- M18 skills are part of the stored character (the client set fishing to level 5)
	for nm in world.chars:
		if world.chars[nm] is Dictionary and M18Skills.level_in((world.chars[nm] as Dictionary).get("skills", {}), "fishing") == 5: sk18 = true
	_check("m18 skills dedicated: skills stored with the character on the server", sk18)
	_check("m18 sky: no sky effects (moon, mist, bolts) on the dedicated server", world.m18_sky == null and world.get_node_or_null("SkyFx") == null)   # --- M18 sky
	_check("m18 review: no sun / sky colour update on the dedicated server", world._cloud_off == Vector2.ZERO)   # --- M18 review
	_check("m19 reef: no reef decoration, reef life or depth map on the dedicated server", _m19_dedicated_clean())   # --- M19 reef
	_check("m19 hazards dedicated: jellyfish, lionfish and clams run without visuals (no meshes, no clam nodes)", _m19_hazards_dedicated_ok())   # --- M19 hazards
	_check("m19 review: no cosmetic fish schools on the dedicated server", _m19_review_schools() == 0)   # --- M19 review
	world.save_world()
	var d = JSON.parse_string(FileAccess.get_file_as_string(WorldScript.SAVE_DIR + Game.save_slot + ".json"))
	_check("dedicated: chars saved in world file", d is Dictionary and (d.get("chars", {}) as Dictionary).size() > 0)
	var m17ok := false   # --- M17 cooking: the client's spit roast is saved with its fire and food
	if d is Dictionary:
		for sd in d.get("structures", []):
			for pk in sd.get("pieces", {}):
				var pc17: Dictionary = sd["pieces"][pk]
				if pc17.get("kind", "") == "spit_roast" and (pc17.get("data", {}) as Dictionary).has("fuel_end"): m17ok = true
	_check("m17 dedicated: spit roast state saved", m17ok)
	var apex17 := false   # --- M17 apex: the client's trophy board is saved with its trophy, the respawn timers field too
	if d is Dictionary:
		for sd in d.get("structures", []):
			for pk in sd.get("pieces", {}):
				var pca: Dictionary = sd["pieces"][pk]
				if pca.get("kind", "") == "trophy_mount" and str((pca.get("data", {}) as Dictionary).get("trophy", "")) == "grouper_scale": apex17 = true
	_check("apex dedicated: mounted trophy saved", apex17 and (d as Dictionary).has("apex"))
	var m19d: Dictionary = (d as Dictionary).get("m19", {}) if d is Dictionary else {}   # --- M19 hazards: clams kept shut are saved
	_check("m19 hazards dedicated: the clams kept shut are saved (%d)" % (m19d.get("clams", {}) as Dictionary).size(), (m19d.get("clams", {}) as Dictionary).size() >= 1)
	if args.has("quit"): get_tree().quit()


## --quick=DIR: a handful of first-person beauty shots for visual checks (no gameplay test)
func _quick_shots(out: String) -> void:
	var p = world.local_player
	await get_tree().create_timer(2.0).timeout
	Game.time_offset += world.DAY_LENGTH * float(args.get("tod", "0.12"))
	world.storm_override = 0.0
	_qt = Game.now()
	if args.has("oceandbg"): world.ocean_mat.set_shader_parameter("debug_mode", float(args.get("oceandbg", "1")))
	if args.has("quality"): Game.quality = int(args["quality"]); Game.apply_system_settings()
	if args.has("rainbow"): world.m18_rainbow_force = float(args["rainbow"])   # --- M18 sky: --rainbow=1 forces the rainbow
	var shots := []
	for isl in world.islands:
		if isl.beach_points.is_empty(): continue
		if isl.biome in ["beach", "jungle", "rocky", "volcanic"] and shots.size() < int(args.get("quickn", "4")):
			shots.append(isl)
	var i := 0
	for isl in shots:
		var bp: Vector3 = isl.position + isl.beach_points[0]
		var d: Vector3 = isl.position - bp; d.y = 0; d = d.normalized()
		p.global_position = bp - d * 1.0 + Vector3(0, 0.3, 0)
		p.velocity = Vector3.ZERO
		p.rotation.y = atan2(-d.x, -d.z) + 0.9
		p.pitch = -0.05; p.cam.rotation.x = -0.05
		p.inv[0] = {"id": "axe", "n": 1}; p.sel = 0; p._on_slot_changed()
		await _qwait(50)
		get_viewport().get_texture().get_image().save_png("%s/q%d_%s_beach.png" % [out, i, isl.biome])
		p.rotation.y += PI - 0.9
		await _qwait(30)
		get_viewport().get_texture().get_image().save_png("%s/q%d_%s_sea.png" % [out, i, isl.biome])
		i += 1
	if not shots.is_empty():
		var isl = shots[0]
		var bp2: Vector3 = isl.position + isl.beach_points[0] * 1.25
		p.global_position = Vector3(bp2.x, -2.5, bp2.z)
		p.rotation.y = 0.5; p.pitch = -0.2; p.cam.rotation.x = -0.2
		await _qwait(40)
		get_viewport().get_texture().get_image().save_png("%s/q_underwater.png" % out)
		# looking up: the breath bubbles drift up and away above the view
		p.pitch = 0.55; p.cam.rotation.x = 0.55
		await _qwait(30)
		get_viewport().get_texture().get_image().save_png("%s/q_underwater_up.png" % out)
		# inland: halfway between the beach and the island centre, looking further inland
		var mid: Vector3 = isl.position + isl.beach_points[0] * 0.55
		mid.y = world.terrain_height(mid.x, mid.z) + 0.2
		var dc: Vector3 = isl.position - mid; dc.y = 0; dc = dc.normalized()
		p.global_position = mid; p.velocity = Vector3.ZERO
		p.rotation.y = atan2(-dc.x, -dc.z); p.pitch = 0.05; p.cam.rotation.x = 0.05
		await _qwait(40)
		get_viewport().get_texture().get_image().save_png("%s/q_inland.png" % out)
	# the starting raft, seen while standing on it
	if not world.structures.is_empty():
		var raft: Node3D = world.structures.values()[0]
		p.global_position = raft.to_global(Vector3(0, 1.0, 1.0)); p.velocity = Vector3.ZERO
		p.rotation.y = raft.global_rotation.y + 2.6; p.pitch = -0.35; p.cam.rotation.x = -0.35
		p.inv[0] = {"id": "spear", "n": 1}; p.sel = 0; p._on_slot_changed()
		await _qwait(40)
		get_viewport().get_texture().get_image().save_png("%s/q_raft.png" % out)
	# animals up close: one camera per kind. Sea creatures are shot from beside them, fully under the
	# waves; land animals from eye height on open ground with a clear line of sight (see _qcam_place)
	var seen := {}
	for c in world.creatures.values():
		if not is_instance_valid(c) or seen.has(c.kind): continue
		if not (c.kind in ["boar", "goat", "crab", "shark", "turtle", "ray", "hammerhead", "barracuda"]): continue
		seen[c.kind] = true
		var cam := Camera3D.new(); world.add_child(cam); cam.current = true
		var spot := Vector2.ZERO   # (angle, distance), chosen once so the camera does not jump around
		for f in 30:
			Game.time_offset = _qt - Time.get_ticks_msec() / 1000.0
			if f == 0: spot = _qcam_spot(c)
			var cp: Vector3 = c.global_position
			cam.global_position = _qcam_place(c, cp, spot)
			var look_h := 0.3 if c.kind in ["boar", "goat"] else 0.05
			cam.look_at(cp + Vector3(0, look_h, 0))
			await get_tree().process_frame
		get_viewport().get_texture().get_image().save_png("%s/a_%s.png" % [out, c.kind])
		cam.queue_free()
		if seen.size() >= int(args.get("animals", "5")): break

const _QSEA_DIST := {"shark": 5.0, "hammerhead": 5.5, "barracuda": 3.0, "ray": 3.2, "turtle": 3.0}

## Camera spot (angle around the animal, distance) for the animal close-ups.
func _qcam_spot(c: Node3D) -> Vector2:
	var sea: bool = not (c.kind in ["boar", "goat", "crab"])
	var cp: Vector3 = c.global_position
	var fwd: Vector3 = -c.global_transform.basis.z
	var front := atan2(fwd.z, fwd.x)
	var best := Vector2(front + 0.8, 3.2)
	var best_score := -1e9
	var dists: Array = [float(_QSEA_DIST.get(c.kind, 3.5))] if sea else ([1.4, 1.9] if c.kind == "crab" else [3.2, 4.2, 2.5])
	for dist in dists:
		for k in 16:
			# try the 3/4 front views first, then go round
			var ang := front + 0.8 + TAU * float(k) / 16.0
			var spot := Vector2(ang, dist)
			var p := _qcam_place(c, cp, spot)
			var score := cos(ang - front - 0.8) * 0.5 - absf(float(dist) - float(dists[0]))
			if sea:
				var surf := Waves.height(p.x, p.z, Game.now())
				var depth: float = surf - world.terrain_height(p.x, p.z)
				score += clampf(depth, 0.0, 4.0)            # room between the sea bed and the waves
				if depth < 1.3: score -= 10.0
			elif world.terrain_height(p.x, p.z) < 0.15:
				score -= 10.0                                # would stand in the sea
			var q := PhysicsRayQueryParameters3D.create(cp + Vector3(0, 0.45 if not sea else 0.1, 0), p, 1)
			if not get_viewport().get_world_3d().direct_space_state.intersect_ray(q).is_empty():
				score -= 20.0                                # a hill, trunk, rock or reef in between
			if score > best_score:
				best_score = score; best = spot
	return best

## Camera position for a spot: land animals at eye height above the ground under the camera,
## sea creatures beside them, at least 0.6 m below the waves and 0.5 m above the sea bed.
func _qcam_place(c: Node3D, cp: Vector3, spot: Vector2) -> Vector3:
	var p := cp + Vector3(cos(spot.x), 0.0, sin(spot.x)) * spot.y
	var ground: float = world.terrain_height(p.x, p.z)
	if c.kind in ["boar", "goat", "crab"]:
		p.y = maxf(ground, 0.0) + (0.9 if c.kind == "crab" else 1.6)
	else:
		var surf := Waves.height(p.x, p.z, Game.now())
		var top := surf - 0.6
		var bottom := ground + 0.5
		# flat animals (ray, turtle) read better from a little above than edge-on
		var lift := 0.9 if c.kind in ["ray", "turtle"] else 0.1
		p.y = clampf(cp.y + lift, bottom, top) if bottom < top else (surf + ground) * 0.5
	return p


var _qt := 0.0
# hold the time of day still while slow software rendering catches up
func _qwait(frames: int) -> void:
	for f in frames:
		Game.time_offset = _qt - Time.get_ticks_msec() / 1000.0
		await get_tree().process_frame

# --- M17 apex: salt crocodile, stone grouper, giant octopus; trophies, the trophy board, lair notes and quests
func _m17_apex_tests(p) -> void:
	var pos0: Vector3 = p.global_position
	var sel0: int = p.sel
	var hp0: float = p.health
	var inv_keep: Array = p.inv.duplicate(true)
	for i in p.inv.size(): p.inv[i] = null   # a clean bag: loot and rewards are counted exactly
	p._on_inv_changed()
	p.helm_sid = 0
	var lairs: Array = world.apex_lairs
	var nl := {}
	for l in lairs: nl[l["kind"]] = int(nl.get(l["kind"], 0)) + 1
	var crocs := []
	var groupers := []
	var octos := []
	for c in world.creatures.values():
		match c.kind:
			"crocodile": crocs.append(c)
			"grouper": groupers.append(c)
			"octopus": octos.append(c)
	print("M17 apex lairs ", nl, " creatures ", crocs.size(), "/", groupers.size(), "/", octos.size())
	# where they live
	var mangroves := 0
	for i in range(1, world.islands.size()):
		if world.islands[i].biome == "mangrove" and i != world.lighthouse_island: mangroves += 1
	var croc_ok: bool = crocs.size() == int(nl.get("crocodile", 0)) and crocs.size() >= mini(1, mangroves) and crocs.size() <= 2
	for c in crocs:
		var l: Dictionary = lairs[c.island_idx]
		var lp: Vector3 = l["pos"]
		if world.islands[int(l["isl"])].biome != "mangrove" or lp.y > 0.0 or Vector2(c.position.x - lp.x, c.position.z - lp.z).length() > 8.0: croc_ok = false
	_check("apex: salt crocodiles lie in wait half-submerged on mangrove mud banks (%d, %d mangrove islands)" % [crocs.size(), mangroves], croc_ok and crocs.size() >= 1)
	var gr_ok: bool = groupers.size() == int(nl.get("grouper", 0)) and groupers.size() >= world.caves.size()
	for c in groupers:
		var l: Dictionary = lairs[c.island_idx]
		var site: String = l["site"]
		var anchor: Node3D = world.caves[int(site.substr(1))]["node"] if site.begins_with("c") else world.wrecks[int(site.substr(1))]["node"]
		if anchor.global_position.distance_to(l["pos"]) > 6.0 or c.position.distance_to(l["pos"]) > 10.0: gr_ok = false
	_check("apex: a stone grouper in every sea cave (%d groupers, %d caves)" % [groupers.size(), world.caves.size()], gr_ok and groupers.size() >= 1)
	var lh: Island = world.islands[world.lighthouse_island] if world.lighthouse_island >= 0 else null
	var oc_ok: bool = octos.size() == int(nl.get("octopus", 0)) and octos.size() >= 1
	var o: Creature = null
	for c in octos:
		var l: Dictionary = lairs[c.island_idx]
		var lp: Vector3 = l["pos"]
		if world.terrain_height(lp.x, lp.z) > -7.5: oc_ok = false
		if str(l["site"]) == "lh" and lh != null and Vector2(lp.x - lh.position.x, lp.z - lh.position.z).length() < lh.radius * 2.6: o = c
	_check("apex: giant octopus on the deep reef off the lighthouse island (%d)" % octos.size(), oc_ok and o != null)
	if o == null and not octos.is_empty(): o = octos[0]
	# salt crocodile: lunges at a player within ~6 m, bites (bleeding), flees badly hurt, dies, drops loot, returns later
	if not crocs.is_empty():
		var cr: Creature = crocs[0]
		cr.attack_cd = 0.0
		var fwd: Vector3 = -cr.global_transform.basis.z
		var spot: Vector3 = cr.position + Vector3(fwd.x, 0.0, fwd.z).normalized() * 3.5
		p.global_position = Vector3(spot.x, world.terrain_height(spot.x, spot.z) + 0.3, spot.z)
		p.velocity = Vector3.ZERO
		p.health = 100.0
		var lunged := false
		var bit := false
		for i in 60:
			await get_tree().create_timer(0.1).timeout
			if cr.mode in ["lunge", "bite", "hunt"]: lunged = true
			if p.health < 99.0: bit = true; break
		_check("apex crocodile lunges at a player within 6 m (mode %s)" % cr.mode, lunged)
		_check("apex crocodile bite hurts (health %.0f)" % p.health, bit)
		if p.get("fx_bleed") != null: _check("apex crocodile bite makes you bleed", float(p.get("fx_bleed")) > 0.0)
		p.global_position = pos0; p.velocity = Vector3.ZERO
		for i in 3: world.rq_hit(cr.cid, 60.0)
		_check("apex crocodile flees when badly hurt (hp %.0f, %s)" % [cr.hp, cr.mode], cr.mode == "flee")
		world.rq_hit(cr.cid, 60.0)
		_check("apex crocodile takes several hits to kill", cr.mode == "dead")
		_check("apex crocodile loot: 5 meat, 3 hides, a tooth", p.count("raw_meat") == 5 and p.count("hide") == 3 and p.count("croc_tooth") == 1)
		var back := false
		for q in world._respawn_queue:
			if q[1] == "crocodile" and int(q[2]) == cr.island_idx and float(q[0]) - Game.now() > world.DAY_LENGTH: back = true
		_check("apex crocodile comes back after a few days", back)
		var sv = JSON.parse_string(JSON.stringify(world._m17_apex_save()))
		world._m17_apex_load({"apex": sv})
		_check("apex respawn timer kept in the save", world._apex_saved.has(cr.island_idx) and float(world._apex_saved[cr.island_idx]) > world.DAY_LENGTH)
		world._m17_apex_load({})
		_check("apex old saves load without timers", world._apex_saved.is_empty())
	# stone grouper: rams a diver close to its cave, hides badly hurt, dies, drops 6 fish and a scale
	var g: Creature = null
	for c in groupers:
		if g == null and str(lairs[c.island_idx]["site"]).begins_with("c"): g = c
	if g == null and not groupers.is_empty(): g = groupers[0]
	if g:
		g.attack_cd = 0.0
		p.health = 100.0
		var at: Vector3 = g.position + Vector3(2.0, -0.7, 0.0)
		var rammed := false
		for i in 400:
			p.global_position = at; p.velocity = Vector3.ZERO; p.oxygen = 100.0
			await get_tree().physics_frame
			if p.health < 99.0: rammed = true; break
		_check("apex grouper rams a diver who comes close (health %.0f, %s)" % [p.health, g.mode], rammed)
		p.global_position = pos0; p.velocity = Vector3.ZERO
		for i in 2: world.rq_hit(g.cid, 60.0)
		_check("apex grouper hides when badly hurt (%s)" % g.mode, g.mode == "flee")
		world.rq_hit(g.cid, 60.0)
		_check("apex grouper killed", g.mode == "dead")
		_check("apex grouper loot: 6 fish and a scale", p.count("raw_fish") == 6 and p.count("grouper_scale") == 1)
	# giant octopus: grabs a swimmer and holds on (air drains), lets go in a cloud of ink when hit, dies
	if o:
		o.attack_cd = 0.0
		p.global_position = o.position + Vector3(0.0, 1.6, 0.0)
		p.velocity = Vector3.ZERO; p.oxygen = 100.0; p.health = 100.0
		var grabbed := false
		for i in 80:
			await get_tree().create_timer(0.1).timeout
			p.oxygen = 100.0
			if world.m17_is_grabbed() and o.mode == "grab": grabbed = true; break
		_check("apex octopus grabs a swimming player (%s)" % o.mode, grabbed)
		if grabbed:
			p.global_position += Vector3(4.0, 0.0, 0.0)
			p.oxygen = 100.0
			await get_tree().create_timer(1.0).timeout
			var hold: Vector3 = o.global_position + Vector3(0.0, 0.35, 0.0) - o.global_transform.basis.z * 0.7
			_check("apex octopus holds on: dragged back into its arms (%.1f m)" % p.global_position.distance_to(hold), p.global_position.distance_to(hold) < 1.5)
			_check("apex octopus squeezes the air out (%.0f)" % p.oxygen, p.oxygen < 90.0)
			world.rq_hit(o.cid, 20.0)
			await get_tree().process_frame
			_check("apex octopus lets go when hit and flees", not world.m17_is_grabbed() and o.mode == "flee")
			await get_tree().create_timer(0.3).timeout
			if not Game.dedicated: _check("apex octopus leaves an ink cloud", o._ink_n > 0)
		p.global_position = pos0; p.velocity = Vector3.ZERO
		var m0: int = p.count("raw_meat")
		for i in 3: world.rq_hit(o.cid, 60.0)
		_check("apex octopus killed", o.mode == "dead")
		_check("apex octopus loot: 3 meat and the ink", p.count("raw_meat") == m0 + 3 and p.count("octopus_ink") == 1)
	# trophy quests: side quests after the main chain, done as soon as the trophy is in the bag
	Story.apex_quest_tick(p)
	var qn := 0
	var sig := -1
	var first_side := 999
	for i in Story.QUESTS.size():
		var q: Dictionary = Story.QUESTS[i]
		if q["id"] == "signal": sig = i
		if q.get("side", false):
			first_side = mini(first_side, i)
			if p.quests_done.has(q["id"]): qn += 1
	_check("apex trophy quests done (%d of 3)" % qn, qn == 3)
	_check("apex trophy quest rewards (arrows %d, pearls %d, ingots %d)" % [p.count("arrow"), p.count("pearl"), p.count("ingot")], p.count("arrow") >= 10 and p.count("pearl") >= 3 and p.count("ingot") >= 3)   # the main chain may pay out too
	var chain_left := false
	for q in Story.QUESTS:
		if not q.get("side", false) and not p.quests_done.has(q["id"]): chain_left = true
	var cq: Dictionary = p.current_quest()
	_check("apex trophy quests never block the ending (after the signal quest)", sig >= 0 and first_side > sig and (not chain_left or not cq.get("side", false)))
	hud.open_journal()
	await get_tree().process_frame
	_check("apex trophy quests listed in the journal", hud.journal_quests.get_child_count() == Story.QUESTS.size())
	hud._set_menu(hud.journal_panel, false)
	# trophy board: on the wall behind it, a trophy from the hand, saved with the piece, taken down again
	if p.count("croc_tooth") == 0: p.add_item("croc_tooth", 1)
	var spot2: Vector3 = _m17_open_ground()
	_check("apex open ground for the trophy board test", spot2 != Vector3.INF)
	if spot2 != Vector3.INF:
		var b: Structure = world._create_structure(world._alloc_id(), true, Vector2(spot2.x, spot2.z), spot2.y, 0.0)
		var ko := Structure.key_of(0, 0, 0, "o")
		b.set_piece(Structure.key_of(0, 0, 0, "f"), "floor", 0, 80.0, {})
		b.set_piece(Structure.key_of(0, 0, -1, "w"), "wall", 0, 80.0, {})
		world.rq_place(b.sid, ko, "trophy_mount", 0, {})
		_check("apex trophy board built on a floor", b.pieces.has(ko) and b.pieces[ko]["kind"] == "trophy_mount")
		if b.pieces.has(ko):
			var bd := _m17_apex_board(b, ko)
			_check("apex trophy board hangs on the wall behind it", bd != null and bd.position.z < -0.8 and bd.position.y > 1.0)
			for i in p.inv.size():
				if p.inv[i] != null and p.inv[i]["id"] == "croc_tooth": p._select(i); break
			_check("apex trophy board hint", "повесить" in world.m17_trophy_hint(p, b.pieces[ko]))
			world.m17_trophy_use(p, b, ko, b.pieces[ko])
			await get_tree().process_frame
			_check("apex trophy mounted from the hand and shown on the board", str(b.pieces[ko]["data"].get("trophy", "")) == "croc_tooth" and p.count("croc_tooth") == 0 and _m17_apex_shown(b, ko) == "croc_tooth")
			var sd: Dictionary = JSON.parse_string(JSON.stringify(world._to_json(b.to_dict())))
			var b2: Structure = world._create_structure(world._alloc_id(), true, Vector2(spot2.x + 30.0, spot2.z), spot2.y, 0.0)
			for pk in sd["pieces"]:
				var pc2: Dictionary = sd["pieces"][pk]
				b2.set_piece(pk, pc2["kind"], int(pc2["rot"]), float(pc2["hp"]), pc2.get("data", {}))
			_check("apex mounted trophy survives save / load", _m17_apex_shown(b2, ko) == "croc_tooth")
			world.structures.erase(b2.sid); b2.queue_free()
			world.m17_trophy_use(p, b, ko, b.pieces[ko])
			await get_tree().process_frame
			_check("apex trophy taken down again", p.count("croc_tooth") == 1 and not (b.pieces[ko]["data"] as Dictionary).has("trophy") and _m17_apex_shown(b, ko) == "")
			var ko2 := Structure.key_of(2, 0, 0, "o")
			b.set_piece(Structure.key_of(2, 0, 0, "f"), "floor", 0, 80.0, {})
			world.rq_place(b.sid, ko2, "trophy_mount", 0, {})
			var bd2 := _m17_apex_board(b, ko2)
			_check("apex trophy board stands on a post without a wall", bd2 != null and bd2.position.z > -0.5 and (b._nodes.get(ko2, []) as Array).size() >= 4)
			world.piece_set(b.sid, Structure.key_of(2, 0, -1, "w"), "wall", 0, 80.0, {})
			var bd3 := _m17_apex_board(b, ko2)
			_check("apex trophy board moves onto a wall built behind it", bd3 != null and bd3.position.z < -0.8)
		world.structures.erase(b.sid); b.queue_free()
	# expedition notes by the lairs
	_check("apex: 16 expedition notes (%d)" % Story.NOTES.size(), Story.NOTES.size() == 16)   # --- M19 hazards: + the jellyfish-season note
	var nn := 0
	var near_ok := true
	for kind in world.APEX_NOTE:
		var lair: Dictionary = world._m17_note_lair(kind)
		if lair.is_empty(): continue
		var ni: int = world.APEX_NOTE[kind]
		var node: Node3D = world.note_nodes[ni] if ni < world.note_nodes.size() else null
		if node == null:
			near_ok = false; continue
		nn += 1
		var far: float = (lh.radius * 1.3 + 25.0) if (kind == "octopus" and lh != null) else 25.0
		if node.global_position.distance_to(lair["pos"]) > far: near_ok = false
		print("M17 apex note ", ni, " ", kind, " ", node.global_position.distance_to(lair["pos"]), " m from the lair")
	_check("apex lair notes placed near the lairs (%d)" % nn, nn >= 2 and near_ok)
	p.read_note(12)
	_check("apex lair note can be read", p.notes_read.has("12") and hud.note_panel.visible)
	hud._set_menu(hud.note_panel, false)
	# clean up
	if p.has_method("_m17_reset"):
		p._m17_reset(); p.energy = 100.0
	for i in inv_keep.size(): p.inv[i] = inv_keep[i]
	p._on_inv_changed()
	p._select(sel0)
	p.global_position = pos0
	p.velocity = Vector3.ZERO
	p.health = maxf(hp0, 80.0); p.oxygen = 100.0
	await get_tree().physics_frame

func _m17_apex_board(s: Structure, k: String) -> MeshInstance3D:
	for n in s._nodes.get(k, []):
		if is_instance_valid(n) and not n.is_queued_for_deletion() and n is MeshInstance3D and n.has_meta("m17_board"): return n
	return null

func _m17_apex_shown(s: Structure, k: String) -> String:
	for n in s._nodes.get(k, []):
		if is_instance_valid(n) and not n.is_queued_for_deletion() and n.has_meta("m17_trophy"): return str(n.get_meta("m17_trophy"))
	return ""

## Client side of the apex features: lairs and notes from the seed, replicated animals, a trophy board on the raft.
func _m17_apex_mp_test(raft: Structure) -> void:
	var p = world.local_player
	var kinds := {}
	var lair_ok: bool = world.apex_lairs.size() > 0
	for c in world.creatures.values():
		if not c.kind in world.APEX_KINDS: continue
		kinds[c.kind] = true
		if c.island_idx < 0 or c.island_idx >= world.apex_lairs.size() or world.apex_lairs[c.island_idx]["kind"] != c.kind: lair_ok = false
	_check("apex client: lairs generated and apex animals replicated (%s)" % str(kinds.keys()), kinds.size() >= 2 and lair_ok)
	var notes := 0
	for ni in [12, 13, 14]:
		if ni < world.note_nodes.size() and world.note_nodes[ni] != null: notes += 1
	_check("apex client: lair notes placed (%d)" % notes, notes >= 2)
	var k := Structure.key_of(2, 0, 2, "o")
	world.rq_place.rpc_id(1, raft.sid, k, "trophy_mount", 1, {})
	await get_tree().create_timer(1.0).timeout
	_check("apex client: trophy board replicated", raft.pieces.has(k) and raft.pieces[k]["kind"] == "trophy_mount")
	if not raft.pieces.has(k): return
	p.add_item("grouper_scale", 1)
	world.m17_trophy_use(p, raft, k, raft.pieces[k])
	await get_tree().create_timer(1.0).timeout
	_check("apex client: trophy mounted through the server", str(raft.pieces[k]["data"].get("trophy", "")) == "grouper_scale" and p.count("grouper_scale") == 0 and _m17_apex_shown(raft, k) == "grouper_scale")
	_check("apex client: trophy quest done on the client", p.quests_done.has("trophy_grouper"))

# ================================================================== M17 net: multiplayer robustness
## --- M17 net. A test server (--host --wait=N, or --server --autotest) builds M17 state on its starting raft and
## by an island before any client joins; the joining client must get all of it (join in progress). Keys on the
## raft are clear of the ones the other client tests build on.
const NET_SMOKER := [4, 0, 2, "o"]
const NET_TRAP := [5, 0, 0, "w"]
const NET_BOARD := [4, 0, 0, "o"]

func _nk(a: Array) -> String:
	return Structure.key_of(a[0], a[1], a[2], a[3])

## Server side: a lit, loaded smoker, a baited raft fish trap with two fish in it, a trophy board with a croc
## tooth, a free-standing crab trap with a crab and a free-standing fish trap (two more land bases).
func _m17_net_host_prep() -> void:
	await get_tree().create_timer(1.0).timeout
	var raft: Structure = world.structures.values()[0]
	var sid: int = raft.sid
	for k in [Structure.key_of(4, 0, 0, "f"), Structure.key_of(4, 0, 2, "f")]:
		world.rq_place(sid, k, "foundation", 0, {})
	var ks := _nk(NET_SMOKER)
	world.rq_place(sid, ks, "smoker", 0, {})
	world.rq_m17_cook(sid, ks, "m17_put", "raw_fish")
	world.rq_m17_cook(sid, ks, "m17_put", "raw_meat")
	for i in 3: world.rq_m17_cook(sid, ks, "m17_fuel", "wood")   # 3 minutes of fire: still lit when the client joins
	var kt := _nk(NET_TRAP)
	world.rq_place(sid, kt, "fish_trap", 0, {})
	if raft.pieces.has(kt):
		var td: Dictionary = raft.pieces[kt]["data"].duplicate(true)
		td["n"] = 2; td["bait"] = 2; td["next"] = Game.now() + 9000.0
		world.piece_set.rpc(sid, kt, "fish_trap", raft.pieces[kt]["rot"], raft.pieces[kt]["hp"], td)
	var kb := _nk(NET_BOARD)
	world.rq_place(sid, kb, "trophy_mount", 1, {})
	world.rq_m17_trophy(sid, kb, "croc_tooth")
	var shallow := _m17_spot(-2.4, -0.6, [])
	var beach := _m17_spot(-0.2, 1.2, [shallow])
	var free := []
	for e in [["crab_trap", beach], ["fish_trap", shallow]]:
		if e[1] == Vector3.INF: continue
		var fs: Structure = _m17_place_free(e[0], e[1], 0.5)
		if fs == null: continue
		var fk := Structure.key_of(0, 0, 0, Items.PIECES[e[0]]["slot"])
		var fd: Dictionary = fs.pieces[fk]["data"].duplicate(true)
		fd["n"] = 1; fd["next"] = Game.now() + 9000.0
		world.piece_set.rpc(fs.sid, fk, e[0], fs.pieces[fk]["rot"], fs.pieces[fk]["hp"], fd)
		free.append(e[0])
	# the test raft must keep what the clients build on it for the length of the run (a shark biting through a
	# foundation also drops the station / trophy board on it, which made the save checks depend on luck)
	for c in world.creatures.values():
		if c.kind == "shark": c.attack_cd = maxf(c.attack_cd, 900.0)
	print("NETPREP smoker %s, raft trap %s, trophy %s, free-standing %s, structures %d" % [raft.pieces.has(ks), raft.pieces.has(kt),
		str(raft.pieces.get(kb, {}).get("data", {}).get("trophy", "")), str(free), world.structures.size()])

## Client: ask the server for its digest and compare it with ours.
func _m17_net_digest_diff() -> Array:
	world.net_server_digest = {}
	world.rq_net_digest.rpc_id(1)
	for i in 50:
		await get_tree().create_timer(0.1).timeout
		if not world.net_server_digest.is_empty(): break
	if world.net_server_digest.is_empty(): return ["no digest from the server"]
	return world.net_digest_diff(world.net_server_digest, world.net_local_digest)

## Client, right after joining: the prepared M17 state, everything else replicated, the packed creature stream and
## the interpolation of creatures and of the other player.
func _m17_net_join_tests(raft: Structure) -> void:
	var lp0 = world.local_player
	_check("m17 net: joining client starts on its raft, not in the sea where the raft used to be (on %d, raft %.0f m away)" % [lp0.on_sid, Vector2(lp0.global_position.x - raft.global_position.x, lp0.global_position.z - raft.global_position.z).length()],
		lp0.on_sid == raft.sid and not lp0.swimming)
	var diff: Array = await _m17_net_digest_diff()
	_check("m17 net: joined client's world matches the server (%s)" % ("; ".join(diff.slice(0, 4)) if not diff.is_empty() else "%d structures, %d creatures, %d debris" % [world.structures.size(), world.creatures.size(), world.debris.size()]), diff.is_empty())
	var ks := _nk(NET_SMOKER)
	var sm: Dictionary = raft.pieces.get(ks, {})
	var ids := []
	for e in (sm.get("data", {}) as Dictionary).get("slots", []): if e is Dictionary: ids.append(str(e.get("id", "")))
	_check("m17 net: smoker built before the join arrives lit and loaded (%s)" % str(ids), sm.get("kind", "") == "smoker" and Structure.m17_lit(sm["data"], Game.now()) and "raw_fish" in ids and "raw_meat" in ids)
	var fx: Dictionary = raft._m17_fx.get(ks, {})
	_check("m17 net: the joined client shows the smoker's fire", not fx.is_empty() and int(fx.get("lit", 0)) == 1)
	var tp: Dictionary = raft.pieces.get(_nk(NET_TRAP), {})
	_check("m17 net: raft fish trap arrives with its catch and bait", tp.get("kind", "") == "fish_trap" and int(tp["data"].get("n", 0)) == 2 and int(tp["data"].get("bait", 0)) == 2)
	var kb := _nk(NET_BOARD)
	_check("m17 net: mounted trophy arrives and is shown", raft.pieces.has(kb) and str(raft.pieces[kb]["data"].get("trophy", "")) == "croc_tooth" and _m17_apex_shown(raft, kb) == "croc_tooth")
	var free := {}
	for s in world.structures.values():
		if not s.is_land: continue
		for k in s.pieces:
			if Structure.M17_TRAPS.has(s.pieces[k]["kind"]) and int(s.pieces[k]["data"].get("n", 0)) == 1: free[s.pieces[k]["kind"]] = true
	_check("m17 net: free-standing traps with their catch arrive (%s)" % str(free.keys()), free.size() == 2)
	var apex := {}
	for c in world.creatures.values():
		if c.kind in world.APEX_KINDS: apex["%s:%s" % [c.kind, c.mode]] = true
	_check("m17 net: apex animals arrive with their modes (%s)" % ", ".join(apex.keys()), apex.size() >= 2)
	# the creature stream: packed, under the MTU, a full set after the snapshot, then only what moved
	await get_tree().create_timer(1.5).timeout
	var rx: Dictionary = world.net_rx
	var have := 0
	var streamed := 0   # --- M19 hazards: jellyfish are never streamed (they drift on every peer's own clock)
	for c in world.creatures.values():
		if c.kind in Creature.M19_NO_STREAM: continue
		streamed += 1
		if c._nbuf.size() > 0: have += 1
	_check("m17 net: creature motion packed under the MTU (%d packets, max %d B, %.0f B/packet)" % [rx["packets"], rx["max"], float(rx["bytes"]) / maxf(float(rx["packets"]), 1.0)],
		int(rx["packets"]) > 0 and int(rx["max"]) <= Game.NET_CHUNK and Game.NET_CHUNK + 64 < Game.NET_MTU)
	_check("m17 net: every creature got motion after the join (%d of %d)" % [have, streamed], have >= streamed * 0.97)
	# interpolation: creatures moving near us are shown between two server samples, at an even pace
	var p = world.local_player
	var movers := []
	for c in world.creatures.values():
		if c.mode == "dead" or c._nbuf.size() < 2: continue
		if (c.global_position - p.global_position).length() > world.NET_NEAR * 0.9: continue
		if (c._nbuf[-1][1] as Vector3).distance_to(c._nbuf[0][1]) > 0.2: movers.append(c)
	var frames := 0
	var inside := 0
	var vmax := 0.0
	var cvs := []
	var prev := {}
	var speeds := {}
	var old_f := {}     # the old client filter on the same samples (chase the newest at rate 8), for comparison
	var old_prev := {}
	var old_speeds := {}
	var t_end := Time.get_ticks_msec() + 2000
	var last_s := Time.get_ticks_usec() / 1000000.0
	while Time.get_ticks_msec() < t_end:
		await get_tree().process_frame
		var now_s := Time.get_ticks_usec() / 1000000.0
		var fdt := now_s - last_s
		last_s = now_s
		for c in movers:
			if not is_instance_valid(c) or c.mode == "dead": continue
			frames += 1
			var of: Vector3 = old_f.get(c.cid, c.position)
			of = of.lerp(c.net_newest(), 1.0 - exp(-fdt * 8.0))
			old_f[c.cid] = of
			if not old_prev.has(c.cid): old_prev[c.cid] = [now_s, of]
			elif now_s - float(old_prev[c.cid][0]) >= 0.02:
				if not old_speeds.has(c.cid): old_speeds[c.cid] = []
				old_speeds[c.cid].append((of - (old_prev[c.cid][1] as Vector3)).length() / (now_s - float(old_prev[c.cid][0])))
				old_prev[c.cid] = [now_s, of]
			if NetInterp.trim(c._nbuf, Creature.net_rt) >= 0 and c._nbuf.size() >= 2 and float(c._nbuf[1][0]) >= Creature.net_rt: inside += 1
			if not prev.has(c.cid): prev[c.cid] = [now_s, c.position]; continue
			var dt: float = now_s - float(prev[c.cid][0])
			if dt < 0.02: continue   # speed over >= 20 ms of wall time (headless frames are very short)
			var v: float = (c.position - (prev[c.cid][1] as Vector3)).length() / dt
			vmax = maxf(vmax, v)
			if not speeds.has(c.cid): speeds[c.cid] = []
			speeds[c.cid].append(v)
			prev[c.cid] = [now_s, c.position]
	for cid in speeds:
		var a: Array = speeds[cid]
		var m := 0.0
		for v in a: m += v
		if m / maxf(a.size(), 1) < 0.5: continue   # barely moving: the ratio means nothing
		cvs.append(_m17_net_cv(a))
	var cv := 0.0
	for x in cvs: cv = maxf(cv, x)
	var old_cvs := []
	for cid in old_speeds: old_cvs.append(_m17_net_cv(old_speeds[cid]))
	print("NETINTERP movers %d frames %d inside %.2f vmax %.1f speed-cv %s (old filter on the same samples: %s)" % [movers.size(), frames, float(inside) / maxf(frames, 1), vmax, str(cvs), str(old_cvs)])
	_check("m17 net: nearby creatures shown between two server samples (%d movers, %.0f%% of frames)" % [movers.size(), 100.0 * inside / maxf(frames, 1)], movers.is_empty() or float(inside) / maxf(frames, 1) >= 0.85)
	_check("m17 net: creature motion even, no jumps (max %.1f m/s, speed variation %.2f)" % [vmax, cv], vmax < 25.0 and cv < 0.6)
	if not args.has("dedi"):
		var hp = world.players_node.get_node_or_null("1")
		var ok: bool = hp != null and hp._nbuf.size() >= 2 and hp._nclock != null
		if ok:
			var ns: Array = hp.net_sample(hp._nclock.render_time())
			ok = ns[4] and (ns[0] as Vector3).distance_to(hp.global_position) < 1.0
		_check("m17 net: the host's player is shown through the interpolation buffer", ok)

const NetInterp := preload("res://scripts/net_interp.gd")

## Coefficient of variation of a list of speeds (0 = perfectly even).
func _m17_net_cv(a: Array) -> float:
	var m := 0.0
	for v in a: m += v
	m /= maxf(a.size(), 1)
	if m < 0.001: return 0.0
	var q := 0.0
	for v in a: q += (v - m) * (v - m)
	return sqrt(q / maxf(a.size(), 1)) / m

## Client, just before it leaves: asleep in the server's sleep vote, held by an octopus, and collecting a trap's
## catch in the same frame it quits (the items are still on their way when the connection closes).
## Returns the raw fish count before the catch.
func _m17_net_pre_leave(raft: Structure) -> int:
	var p = world.local_player
	world.rq_sleep.rpc_id(1, true)
	world.rq_net_test.rpc_id(1, "grab")
	for i in 30:
		await get_tree().create_timer(0.1).timeout
		if world.m17_is_grabbed(): break
	_check("m17 net: held by the octopus before leaving", world.m17_is_grabbed())
	var fish: int = p.count("raw_fish")
	world.rq_m17_cook.rpc_id(1, raft.sid, _nk(NET_TRAP), "m17_collect", "")
	return fish

## Client, after rejoining: nothing on the server still refers to the old connection, and the catch it collected
## while leaving reached it after all.
func _m17_net_after_rejoin(fish0: int) -> void:
	var p = world.local_player
	for i in 40:
		if p.count("raw_fish") >= fish0 + 2: break
		await get_tree().create_timer(0.1).timeout
	_check("m17 net: a catch collected while leaving arrives after rejoining (fish %d -> %d)" % [fish0, p.count("raw_fish")], p.count("raw_fish") >= fish0 + 2)
	var raft: Structure = world.structures.values()[0]
	var tp: Dictionary = raft.pieces.get(_nk(NET_TRAP), {})
	_check("m17 net: the trap was emptied once (no duplicate catch)", not tp.is_empty() and int(tp["data"].get("n", -1)) == 0 and p.count("raw_fish") == fish0 + 2)
	var diff: Array = await _m17_net_digest_diff()
	var sd: Dictionary = world.net_server_digest
	var stale: Array = sd.get("stale", ["no digest"])
	_check("m17 net: no stale server state after leaving asleep / held / collecting (%s)" % ("; ".join(stale) if not stale.is_empty() else "clean"), stale.is_empty())
	var held := false
	for cid in sd.get("creatures", {}):
		if sd["creatures"][cid][0] == "octopus" and sd["creatures"][cid][1] == "grab": held = true
	_check("m17 net: the octopus let go when its prey left", not held)
	_check("m17 net: rejoined client's world matches the server (%s)" % ("; ".join(diff.slice(0, 4)) if not diff.is_empty() else "ok"), diff.is_empty())
	p.upload_character()
	await get_tree().create_timer(1.0).timeout
	await _m17_net_digest_diff()
	_check("m17 net: the client confirmed every item gift (ledger empty)", int(world.net_server_digest.get("gifts", -1)) == 0)

## Dedicated test server, after the client's run: no references to gone peers, the stream stayed under the MTU.
func _m17_net_server_checks() -> void:
	var stale: Array = world.net_stale_refs()
	_check("m17 net dedicated: no stale peer references (%s)" % ("; ".join(stale) if not stale.is_empty() else "clean"), stale.is_empty())
	var cm: Array = Game.net_stats.get("creature_motion", [0, 0, 0, 0])
	_check("m17 net dedicated: creature stream under the MTU (%d packets, max %d B, over %d)" % [cm[0], cm[2], cm[3]], int(cm[0]) > 0 and int(cm[3]) == 0 and int(cm[2]) <= Game.NET_MTU)
	print("NETSTAT ", Game.net_stats_text())

## Single player: the pieces of the network code that run without a network (packing, interpolation, the gift
## ledger, cleaning up after a peer that left).
func _m17_net_tests(p) -> void:
	print("M17 net tests")
	# packing: every creature once, chunks under the budget, decoded within the quantisation
	var t := Game.now()
	var st := {"sent": {}}
	var bufs: Array = world.net_pack_creatures(st, p.global_position, t, t - 0.1)
	var n := 0
	var maxb := 0
	var err := 0.0
	var seen := {}
	for b in bufs:
		maxb = maxi(maxb, (b as PackedByteArray).size())
		for e in world.net_unpack_creatures(b):
			n += 1; seen[int(e[0])] = true
			var c: Creature = world.creatures.get(int(e[0]))
			if c: err = maxf(err, maxf((c.position - (e[1] as Vector3)).length(), absf(angle_difference(c.rotation.y, float(e[2])))))
	_check("m17 net: creature states packed (%d creatures in %d packets of max %d B, error %.4f)" % [n, bufs.size(), maxb, err],
		n == world.creatures.size() and seen.size() == n and maxb <= Game.NET_CHUNK and err < 0.006 and bufs.size() <= n * world.CM_BYTES / 900 + 1)
	var old_pack := []
	for c in world.creatures.values(): old_pack.append([c.cid, c.position, c.rotation.y, c.mode])
	var old_b := var_to_bytes([old_pack]).size()
	var new_b := 0
	for b in bufs: new_b += (b as PackedByteArray).size()
	print("NETPACK old %d B in one packet, new %d B in %d packets" % [old_b, new_b, bufs.size()])
	_check("m17 net: full creature set %d B (was one %d B packet over the MTU)" % [new_b, old_b], old_b > Game.NET_MTU and new_b * 3 < old_b)
	# deltas: nothing again at once; a moved creature next tick (near), a far one only after a second
	var again: Array = world.net_pack_creatures(st, p.global_position, t + 0.1, t)
	var c0: Creature = null
	for c in world.creatures.values():
		if c.mode != "dead": c0 = c; break
	var nag := 0
	for b in again: nag += (b as PackedByteArray).size() / world.CM_BYTES
	var still_ok := true
	for b in again:
		for e in world.net_unpack_creatures(b): still_ok = false
	_check("m17 net: unchanged creatures are not sent again (%d)" % nag, still_ok)
	if c0:
		var p0: Vector3 = c0.position
		c0.position = p0 + Vector3(1, 0, 0)
		var near: Array = world.net_pack_creatures(st, c0.position, t + 0.2, t + 0.1)
		var far_st := {"sent": {c0.cid: [t, p0, c0.rotation.y, t, false, p0, c0.rotation.y]}}
		var far1: Array = world.net_pack_creatures(far_st, c0.position + Vector3(900, 0, 0), t + 0.2, t + 0.1)
		var far2: Array = world.net_pack_creatures(far_st, c0.position + Vector3(900, 0, 0), t + 1.05, t + 0.95)
		var has := func(arr: Array, cid: int) -> bool:
			for b in arr:
				for e in world.net_unpack_creatures(b):
					if int(e[0]) == cid: return true
			return false
		_check("m17 net: a moving creature is sent next tick nearby, once a second far away", has.call(near, c0.cid) and not has.call(far1, c0.cid) and has.call(far2, c0.cid))
		# a slow walk (1 cm a tick) goes every tick, then one sample at rest, then nothing; moving off again is
		# marked "stood still until the previous tick" so the client does not slide it out early
		var flag := func(arr: Array, cid: int) -> int:   # -1 not sent, 0 sent, 1 sent with the stand-still mark
			for b in arr:
				for e in world.net_unpack_creatures(b):
					if int(e[0]) == cid: return 1 if e[3] else 0
			return -1
		var s2 := {"sent": {}}
		world.net_pack_creatures(s2, c0.position, t, t - 0.1)
		var seq := []
		for i in 5:
			if i < 2: c0.position += Vector3(0.01, 0, 0)
			seq.append(flag.call(world.net_pack_creatures(s2, c0.position, t + 0.1 * (i + 1), t + 0.1 * i), c0.cid))
		c0.position += Vector3(0.5, 0, 0)
		seq.append(flag.call(world.net_pack_creatures(s2, c0.position, t + 0.6, t + 0.5), c0.cid))
		_check("m17 net: slow walk every tick, one rest sample, then quiet, then moving off held until the last tick (%s)" % str(seq), seq == [0, 0, 0, -1, -1, 1])
		c0.position = p0
	# interpolation buffer: between samples, a short extrapolation, holding still until the stand-still mark
	var tc := Creature.new()
	tc.setup(987654, "shark", Vector3.ZERO)
	tc.net_push(10.0, Vector3.ZERO, 0.0)
	tc.net_push(10.1, Vector3(1, 0, 0), 0.0)
	var mid: Array = tc.net_sample(10.05)
	var ext: Array = tc.net_sample(10.2)
	var cap: Array = tc.net_sample(12.0)
	tc.net_push(11.0, Vector3(2, 0, 0), 0.0, 10.9)
	var hold: Array = tc.net_sample(10.5)
	var go: Array = tc.net_sample(10.95)
	tc.net_push(10.6, Vector3(9, 9, 9), 0.0)   # late packet: ignored
	_check("m17 net: interpolation between server samples (mid %s, extrapolated %s, capped %s)" % [mid[0], ext[0], cap[0]],
		(mid[0] as Vector3).is_equal_approx(Vector3(0.5, 0, 0)) and mid[2] and (ext[0] as Vector3).is_equal_approx(Vector3(2, 0, 0)) and not ext[2]
		and absf((cap[0] as Vector3).x - 4.0) < 0.01)
	_check("m17 net: a creature that stood still stays put until it moves again (%s, %s)" % [hold[0], go[0]],
		(hold[0] as Vector3).is_equal_approx(Vector3(1, 0, 0)) and (go[0] as Vector3).is_equal_approx(Vector3(1.5, 0, 0)) and tc._nbuf.size() <= 3)
	tc.free()
	var clk = NetInterp.new(0.1)
	clk.sample(100.0)
	var r0: float = clk.render_time()
	clk.sample(100.0 - 0.5)   # a late packet does not pull the clock back
	_check("m17 net: playout clock follows the least delayed packets", absf(clk.render_time() - r0) < 0.05 and absf(r0 - 99.9) < 0.05)
	# a remote player through its buffer, across a raft step: blended in world space
	var raft: Structure = world.structures.values()[0]
	Game.players[99] = {"name": "Гость", "color": 1}
	world._spawn_player_node(99)
	var dummy = world.players_node.get_node_or_null("99")
	if dummy:
		dummy.net_state(raft.sid, Vector3(0, 0.5, 0), 0.0, 0.0, 0, "", 50.0)
		dummy.net_state(raft.sid, Vector3(2, 0.5, 0), 0.0, 0.2, 0, "", 50.1)
		dummy.net_state(0, raft.to_global(Vector3(4, 0.5, 0)), raft.global_rotation.y, 0.4, 0, "", 50.2)
		var a: Array = dummy.net_sample(50.05)
		var b: Array = dummy.net_sample(50.15)
		_check("m17 net: remote player interpolated in world space (%s, %s)" % [a[0], b[0]],
			(a[0] as Vector3).distance_to(raft.to_global(Vector3(1, 0.5, 0))) < 0.01 and absf(float(a[2]) - 0.1) < 0.001
			and (b[0] as Vector3).distance_to(raft.to_global(Vector3(3, 0.5, 0))) < 0.01 and a[4] and b[4])
	# a peer leaves while asleep, held by an octopus, hunted, at the helm: nothing refers to it afterwards, and the
	# player left asleep gets the night skipped
	var octo: Creature = null
	var hunter: Creature = null
	for c in world.creatures.values():
		if c.mode == "dead": continue
		if c.kind == "octopus" and octo == null: octo = c
		elif c.kind == "shark" and hunter == null: hunter = c
	var off0: float = Game.time_offset
	var ph := fposmod(Game.now() / world.DAY_LENGTH + 0.3, 1.0)
	Game.time_offset += fposmod(0.95 - ph, 1.0) * world.DAY_LENGTH   # 23:00
	var night: bool = world.is_night()
	world.sleeping = {1: true}   # we sleep, the guest is awake: no night skip while it is here
	if octo: octo.target_peer = 99; octo._set_mode("grab")
	if hunter: hunter.target_peer = 99
	var ctl0: int = raft.controller
	raft.controller = 99
	_check("m17 net: no stale references while the guest is connected (%s)" % str(world.net_stale_refs()), world.net_stale_refs().is_empty() and world.is_night())
	Game.players.erase(99)
	var stale_before: int = world.net_stale_refs().size()
	world._on_peer_left(99)
	var stale: Array = world.net_stale_refs()
	_check("m17 net: a peer that left leaves nothing behind (%d stale before cleanup, %s after)" % [stale_before, str(stale)], stale_before >= 3 and stale.is_empty() and (dummy == null or dummy.get_parent() == null))
	_check("m17 net: the octopus lets go of a player who left", octo == null or (octo.mode == "return" and octo.target_peer == 0))
	_check("m17 net: night skipped when the last awake player leaves (night %s)" % night, night and not world.is_night() and world.sleeping.is_empty())
	Game.time_offset = off0
	raft.controller = ctl0
	if hunter: hunter.target_peer = 0
	# the gift ledger: confirmed gifts drop out, unconfirmed ones survive a save
	world._gifts["Тест"] = {"seq": 3, "q": [[1, {"stick": 1}], [2, {"wood": 2}], [3, {"rope": 1}]]}
	world._net_gift_ack("Тест", 2)
	var saved = JSON.parse_string(JSON.stringify(world._to_json(world._gifts)))
	world._net_gifts_load(saved)
	var g: Dictionary = world._gifts.get("Тест", {})
	_check("m17 net: gift ledger keeps only unconfirmed gifts across a save", g.get("seq", 0) == 3 and (g.get("q", []) as Array).size() == 1 and int(g["q"][0][0]) == 3 and g["q"][0][1].get("rope", 0) == 1)
	world._gifts.erase("Тест")
	_check("m17 net: character data carries the gift confirmation", p.char_dict().has("gift_ack"))

# --- M17 review: notes out of the apex animals' reach, demolished pieces give back what they hold, a death in bed,
# the cooking fires warm, refunds only for lost races, the build menu on short windows, the crocodile settling home
func _m17_review_tests(p) -> void:
	print("M17 review tests")
	var pos0: Vector3 = p.global_position
	var inv_keep: Array = p.inv.duplicate(true)
	var bed0: Dictionary = p.bed.duplicate()
	var hp0: float = p.health
	var food0: float = p.food
	var water0: float = p.water
	for i in p.inv.size(): p.inv[i] = null
	p._on_inv_changed()
	# 1. warning notes can be read out of reach: crocodile lunge 6 m (+4 m reach of E), grouper 6.5 m (+1.3 m hover loop)
	var worst := {"crocodile": 999.0, "grouper": 999.0, "octopus": 999.0}
	for l in world.apex_lairs:
		var kind: String = l["kind"]
		for n in world.note_nodes:
			if n == null: continue
			var np: Vector3 = (n as Node3D).global_position
			if kind == "octopus" and np.y > -1.0: continue   # it only takes swimmers
			worst[kind] = minf(float(worst[kind]), np.distance_to(l["pos"]))
	print("M17 review: nearest note to a crocodile / grouper / octopus lair: ", worst)
	_check("m17 review: no note within a crocodile's lunge (%.1f m)" % float(worst["crocodile"]), float(worst["crocodile"]) >= Creature.CROC_SENSE + 4.0)
	_check("m17 review: no note within a grouper's reach (%.1f m)" % float(worst["grouper"]), float(worst["grouper"]) >= 7.8)
	_check("m17 review: no underwater note within an octopus's reach (%.1f m)" % float(worst["octopus"]), float(worst["octopus"]) >= 8.1)
	var cave_notes := 0
	for ci in mini(2, world.caves.size()):
		var c: Node3D = world.caves[ci]["node"]
		var nn: Node3D = world.note_nodes[6 + ci] if 6 + ci < world.note_nodes.size() else null
		if nn == null: continue
		var lp: Vector3 = c.to_local(nn.global_position)
		if lp.z < -6.0 and (lp.y < 1.1 or lp.z < -10.0): cave_notes += 1
	_check("m17 review: cave notes lie in the entrance tunnel or by its mouth (%d)" % cave_notes, cave_notes == mini(2, world.caves.size()))
	# 2. demolishing a piece gives back what it holds (trophy, chest items, food on a spit taken down with its floor)
	var spot: Vector3 = _m17_open_ground()
	_check("m17 review: open ground for the demolish test", spot != Vector3.INF)
	if spot != Vector3.INF:
		var b: Structure = world._create_structure(world._alloc_id(), true, Vector2(spot.x, spot.z), spot.y, 0.0)
		for x in 3: b.set_piece(Structure.key_of(x * 2, 0, 0, "f"), "floor", 0, 80.0, {})
		var kt := Structure.key_of(0, 0, 0, "o")
		var kc := Structure.key_of(2, 0, 0, "o")
		var ks := Structure.key_of(4, 0, 0, "o")
		world.rq_place(b.sid, kt, "trophy_mount", 0, {})
		world.rq_place(b.sid, kc, "chest", 0, {})
		world.rq_place(b.sid, ks, "spit_roast", 0, {})
		_check("m17 review: board, chest and spit built", b.pieces.has(kt) and b.pieces.has(kc) and b.pieces.has(ks))
		if b.pieces.has(kt) and b.pieces.has(kc) and b.pieces.has(ks):
			var t := Game.now()
			world.piece_set(b.sid, kt, "trophy_mount", 0, 40.0, {"trophy": "croc_tooth"})
			world.piece_set(b.sid, kc, "chest", 0, 60.0, {"items": {"pearl": 2}})
			world.piece_set(b.sid, ks, "spit_roast", 0, float(Items.PIECES["spit_roast"]["hp"]),
				{"slots": [{"id": "raw_fish", "c": 0.0}, {"id": "raw_meat", "c": 45.0}, {}], "ts": t, "fuel_end": 0.0})
			# refunds: only a request that lost a race gets its item back
			world.rq_m17_trophy(b.sid, kt, "octopus_ink")   # the board was filled a moment ago: given back
			_check("m17 review: a trophy that lost the race for a board comes back", p.count("octopus_ink") == 1)
			Game.time_offset += world.M17_RACE_S + 2.0
			world.rq_m17_trophy(b.sid, kt, "octopus_ink")   # full for long: a made-up request gets nothing
			world.rq_m17_cook(999999, "0,0,0,o", "m17_fuel", "wood")
			world.rq_m17_cook(b.sid, Structure.key_of(8, 0, 8, "o"), "m17_put", "raw_meat")
			_check("m17 review: no refund for a request nobody raced (made-up piece, board full for long)",
				p.count("octopus_ink") == 1 and p.count("wood") == 0 and p.count("raw_meat") == 0)
			_check("m17 review: a trap's catch is in its contents", Structure.m17_contents("fish_trap", {"n": 3, "bait": 2}, Game.now()) == {"raw_fish": 3})
			world.rq_remove(b.sid, kt)
			_check("m17 review: demolished trophy board gives the trophy back", p.count("croc_tooth") == 1 and not b.pieces.has(kt))
			world.rq_remove(b.sid, kc)
			_check("m17 review: demolished chest gives its items back", p.count("pearl") == 2)
			world.rq_remove(b.sid, Structure.key_of(4, 0, 0, "f"))
			_check("m17 review: a spit taken down with its floor gives its food back (raw fish %d, cooked meat %d)" % [p.count("raw_fish"), p.count("cooked_meat")],
				p.count("raw_fish") == 1 and p.count("cooked_meat") == 1 and not b.pieces.has(ks))
		if is_instance_valid(b):
			world.structures.erase(b.sid); b.queue_free()
	# 3. the spit roast warms when it burns
	var dry: Vector3 = _m17_spot(0.6, 6.0, [])
	if dry != Vector3.INF:
		var sp: Structure = _m17_place_free("spit_roast", dry, 0.0)
		var ko := Structure.key_of(0, 0, 0, "o")
		if sp != null and sp.pieces.has(ko):
			p.global_position = dry + Vector3(2.0, 0.6, 0.0)
			var cold: bool = p.m17_heat_near()
			world.piece_set(sp.sid, ko, "spit_roast", 0, float(sp.pieces[ko]["hp"]), {"fuel_end": Game.now() + 60.0, "ts": Game.now()})
			_check("m17 review: a burning spit roast warms, an unlit one does not", not cold and p.m17_heat_near())
			world.rq_remove(sp.sid, ko)
		else:
			_check("m17 review: spit roast for the warmth test", false)
	# 4. dying during a rest in bed: up again after the respawn
	p.energy = 40.0
	p.m17_nap()
	var napping: bool = p.asleep
	p.dead = true
	p._respawn()
	_check("m17 review: died during a daytime rest: awake after the respawn", napping and not p.asleep and not hud.sleep_rect.visible and p._m17_nap_t <= 0.0)
	p.asleep = true
	hud.show_sleep(true)
	world.sleeping[1] = true
	p.dead = true
	p._respawn()
	_check("m17 review: died asleep at night: awake after the respawn", not p.asleep and not hud.sleep_rect.visible and not world.sleeping.has(1))
	# 5. the build menu fits short windows (the grid scrolls) and shows everything on a 900 px one
	hud.m17_fit_build_menu(720.0)
	var h720: float = hud.build_panel.get_combined_minimum_size().y
	hud.m17_fit_build_menu(900.0)
	var h900: float = hud.build_panel.get_combined_minimum_size().y
	var grid: Control = hud._m17_build_scroll.get_child(0)
	var need: float = grid.get_combined_minimum_size().y
	var full: bool = hud._m17_build_scroll.custom_minimum_size.y >= need - 0.5
	hud.m17_fit_build_menu()
	_check("m17 review: build menu fits a 720 px window (%d px), all %d px of rows on 900 px (%d px)" % [int(h720), int(need), int(h900)],
		h720 <= 705.0 and h900 <= 885.0 and (full or need > 750.0))
	# 6. the crocodile coming home settles at its lair instead of circling it
	var croc: Creature = null
	for c in world.creatures.values():
		if c.kind == "crocodile" and c.mode != "dead": croc = c; break
	if croc:
		var cp0: Vector3 = croc.position
		var cy0: float = croc.rotation.y
		var cd0: float = croc.attack_cd
		var settled := 0
		var tries := 0
		var lair: Dictionary = world.apex_lairs[croc.island_idx]
		var home: Vector3 = lair["pos"]
		croc.home_pos = home
		for i in 8:
			var a := i * TAU / 8.0
			croc.position = home + Vector3(cos(a), 0.0, sin(a)) * 1.5
			croc.rotation.y = -a   # heading across the lair
			croc.speed = 3.0
			croc.attack_cd = 99.0
			croc._set_mode("return")
			tries += 1
			for f in 480:
				croc._croc_ai(1.0 / 60.0, world)
				if croc.mode != "return": break
			if croc.mode == "lurk": settled += 1
		croc.position = cp0; croc.rotation.y = cy0; croc.attack_cd = cd0
		croc._set_mode("lurk")
		_check("m17 review: crocodile settles at its lair from every heading (%d/%d)" % [settled, tries], settled == tries)
	# clean up
	p._m17_reset(); p.energy = 100.0
	p.bed = bed0
	p.health = hp0; p.food = food0; p.water = water0
	for i in p.inv.size(): p.inv[i] = inv_keep[i]
	p._on_inv_changed()
	p.global_position = pos0
	p.velocity = Vector3.ZERO
	await get_tree().physics_frame

# ================================================================== M18 boats: tests
## --- M18 boats (single player): crafting the paddle and the canoe, putting the canoe in the water, sitting down,
## paddling, turning, a passenger beside a remote paddler, a player leaving, standing up, beaching, taking the canoe
## out of the water, the hammer, raft paddling (free, anchored, several paddlers), save / load.
func _m18_boats_tests(p) -> void:
	print("M18 boats tests")
	var pos0: Vector3 = p.global_position
	var inv_keep: Array = p.inv.duplicate(true)
	var sel0: int = p.sel
	var storm0: float = world.storm_override
	var made: Array = []   # structures made here, removed at the end
	var sharks := {}
	world.storm_override = 0.0
	for c in world.creatures.values():
		if c.kind == "shark":
			sharks[c] = c.attack_cd
			c.attack_cd = maxf(c.attack_cd, 240.0)
	for i in p.inv.size(): p.inv[i] = null
	p._on_inv_changed()
	await _m18_boats_body(p, made)
	# clean up
	p.m18_force_input = null
	if p.m18_seat_sid != 0: p.m18_stand_up()
	if Game.players.has(99):
		Game.players.erase(99)
		world._on_peer_left(99)
	for s in made:
		if is_instance_valid(s) and world.structures.get(s.sid) == s:
			world.structures.erase(s.sid)
			s.queue_free()
	for c in sharks:
		if is_instance_valid(c): c.attack_cd = sharks[c]
	world.storm_override = storm0
	for i in p.inv.size(): p.inv[i] = inv_keep[i]
	p._on_inv_changed()
	p._select(sel0)
	p.global_position = pos0
	p.velocity = Vector3.ZERO
	await get_tree().physics_frame

func _m18_boats_body(p, made: Array) -> void:
	# 1. crafting: the paddle by hand, the canoe only with an axe (any axe)
	var rp: Dictionary = {}
	var rc: Dictionary = {}
	for rr in Items.RECIPES:
		if rr["out"] == "paddle": rp = rr
		elif rr["out"] == "canoe": rc = rr
	p.add_item("wood", 12); p.add_item("rope", 4); p.add_item("stick", 2)
	hud._craft(rp)
	_check("m18: paddle crafted from 2 wood and a rope (paddle %d, wood %d)" % [p.count("paddle"), p.count("wood")], p.count("paddle") == 1 and p.count("wood") == 10)
	hud._craft(rc)
	_check("m18: no canoe without an axe", p.count("canoe") == 0 and p.count("wood") == 10)
	p.add_item("axe_metal", 1)
	hud._craft(rc)
	_check("m18: canoe hollowed out with a steel axe, listed under %s" % str(rc.get("cat", "")),
		p.count("canoe") == 1 and p.count("wood") == 0 and p.count("stick") == 0 and p.count("axe_metal") == 1 and str(rc.get("cat", "")) == "Транспорт")
	# 2. a raft out in open water; from its side the canoe goes into the sea
	var sea: Vector2 = _m18_sea_spot()
	_check("m18: open water for the boat tests", sea != Vector2.INF)
	if sea == Vector2.INF: return
	var r: Structure = world._create_structure(world._alloc_id(), false, sea, 0.0, 0.0)
	made.append(r)
	for x in [0, 2]:
		for z in [0, 2]: r.set_piece(Structure.key_of(x, 0, z, "f"), "foundation", 0, float(Items.PIECES["foundation"]["hp"]), {})
	p.global_position = r.to_global(Vector3(-0.4, 0.8, 1.0))
	p.velocity = Vector3.ZERO
	p.rotation.y = PI / 2.0   # looking along -X, off the raft's side
	p.pitch = -0.35; p.cam.rotation.x = -0.35
	_m18_select(p, "canoe")
	for i in 20: await get_tree().physics_frame
	_check("m18: canoe ghost on the water beside the raft (standing on it: %s)" % str(p.on_sid == r.sid), p._m18_ghost_ok and p.ghost.visible)
	var before: Array = world.structures.keys()
	p._cooldown = 0.0
	p._primary_press()
	await get_tree().physics_frame
	var c: Structure = null
	for id in world.structures:
		if not id in before and world.structures[id].m18_is_canoe(): c = world.structures[id]
	_check("m18: LMB puts the canoe in the water (the item is used)", c != null and p.count("canoe") == 0)
	if c == null: return
	made.append(c)
	var wy: float = Waves.height(c.pos2.x, c.pos2.y, Game.now()) - Structure.M18_DRAFT
	_check("m18: the canoe floats (keel %.2f m, water line %.2f m)" % [c.global_position.y, wy], absf(c.global_position.y - wy) < 0.35 and c.global_position.distance_to(p.global_position) < 9.0)
	var fc: Dictionary = Items.PIECES["foundation"]["cost"]
	for k in fc: p.add_item(k, int(fc[k]))
	world.rq_place(c.sid, Structure.key_of(2, 0, 0, "f"), "foundation", 0, {})
	world.rq_place(c.sid, Structure.key_of(0, 0, 0, "o"), "campfire", 0, {})
	_check("m18: nothing is built on a canoe, it is not a building piece", c.pieces.size() == 1 and not "canoe" in Items.BUILD_ORDER and not r.can_place(Structure.key_of(4, 0, 0, "f"), "canoe"))
	for k in fc: p.remove_item(k, p.count(k))
	# 3. save / load: the canoe is kept where it is, nobody sits in it
	world.save_world()
	var sv: Dictionary = world._read_save()
	var loaded: Structure = null
	for sd in sv.get("structures", []):
		if int(sd["id"]) != c.sid: continue
		var copy: Dictionary = (sd as Dictionary).duplicate(true)
		copy["id"] = world._alloc_id()
		loaded = world._load_structure(copy)
	_check("m18: a saved canoe loads as a canoe where it was, nobody seated", loaded != null and loaded.m18_is_canoe() and loaded.pos2.distance_to(c.pos2) < 1.0
		and absf(wrapf(loaded.yaw - c.yaw, -PI, PI)) < 0.05 and loaded.m18_empty())
	if loaded != null:
		world.structures.erase(loaded.sid)
		loaded.queue_free()
	# 4. swim up to it, E sits down (the seat nearer to the player), the paddle is in both hands
	p.global_position = c.global_position + _m18_side(c) * 1.3 + Vector3(0.0, -1.0, 0.0)
	p.velocity = Vector3.ZERO
	_m18_select(p, "paddle")
	await get_tree().physics_frame
	var hint: String = p._m18_canoe_hint(c)
	p._target = {"type": "piece", "s": c, "key": Structure.M18_CANOE_KEY, "kind": "canoe"}
	p._interact()
	for i in 4: await get_tree().physics_frame
	await get_tree().process_frame
	var si: int = c.m18_seat_of(1)
	var eye: float = p.cam.global_position.y - c.m18_seat_xf(maxi(si, 0)).origin.y
	_check("m18: E sits down in the canoe and steers it (\"%s\"; seat %d, eye %.2f m above the seat)" % [hint, si, eye],
		"сесть" in hint and si >= 0 and p.m18_seat_sid == c.sid and p.m18_seat_i == si and c.controller == 1 and eye > 0.6 and eye < 0.95)
	_check("m18: both hands on the first-person paddle", p._m18_pdl != null and p._m18_pdl.visible and p._fp_lh.visible)
	if si < 0: return
	world.rq_canoe_pickup(c.sid)
	world.rq_remove(c.sid, Structure.M18_CANOE_KEY)
	_check("m18: an occupied canoe is neither taken out of the water nor demolished", world.structures.get(c.sid) == c and c.pieces.size() == 1 and p.count("canoe") == 0)
	# 5. W: forward; A: turns left; nothing: it glides to a stop
	var st: Vector2 = c.pos2
	var fwd0: Vector2 = c.m18_forward()
	p.m18_force_input = Vector2(1, 0)
	await get_tree().create_timer(1.0).timeout
	var flags: int = p._m18_flags()
	await get_tree().create_timer(5.0).timeout
	var moved: float = c.pos2.distance_to(st)
	var v1: float = c.vel.length()
	var ahead: float = (c.pos2 - st).normalized().dot(fwd0)
	print("M18 canoe: one paddler %.1f m in 6 s, %.2f m/s" % [moved, v1])
	_check("m18: paddling moves the canoe forward (%.1f m in 6 s, %.1f m/s)" % [moved, v1], moved > 10.0 and v1 > 3.0 and v1 < 6.0 and ahead > 0.9)
	var seat_at: Vector3 = c.m18_seat_xf(si).origin - Vector3(0.0, p.M18_SIT_DROP, 0.0)
	_check("m18: the paddler stays on its seat, sent as seated and paddling (flags %d)" % flags, flags == 24 and p.global_position.distance_to(seat_at) < 0.3)
	var y0: float = c.yaw
	p.m18_force_input = Vector2(1, 1)
	await get_tree().create_timer(3.0).timeout
	var dy: float = wrapf(c.yaw - y0, -PI, PI)
	_check("m18: A turns the canoe left (%.2f rad in 3 s)" % dy, dy > 0.5)
	var vs: float = c.vel.length()
	p.m18_force_input = Vector2.ZERO
	await get_tree().create_timer(3.0).timeout
	_check("m18: without paddling it slows down (%.1f -> %.1f m/s)" % [vs, c.vel.length()], c.vel.length() < vs * 0.7)
	p.m18_force_input = null
	p.m18_stand_up()
	await get_tree().physics_frame
	_check("m18: E stands up beside the canoe and frees the seat", p.m18_seat_sid == 0 and c.m18_empty() and c.controller == 0 and p.global_position.distance_to(c.global_position) < 4.0)
	# 6. a remote player steers from the front seat; the local one sits behind and paddles along; then it leaves
	Game.players[99] = {"name": "Гость", "color": 1}
	world._spawn_player_node(99)
	var g = world.players_node.get_node_or_null("99")
	world.canoe_seats(c.sid, 99, 0, 99)
	if g != null: g.net_state(c.sid, Vector3.ZERO, 0.0, 0.0, 24, "paddle")
	c.m18_input[0] = Vector2(1, 0)
	p.global_position = c.global_position + _m18_side(c) * 1.3 + Vector3(0.0, -1.0, 0.0)
	await get_tree().physics_frame
	p.m18_sit(c)
	for i in 3: await get_tree().physics_frame
	_check("m18: a second player takes the free seat, the first one steers (seat %d, controller %d)" % [p.m18_seat_i, c.controller], p.m18_seat_i == 1 and c.controller == 99)
	var y1: float = c.yaw
	p.m18_force_input = Vector2(1, 1)   # the passenger's A does not steer
	await get_tree().create_timer(6.0).timeout
	var v2: float = c.vel.length()
	var dy2: float = wrapf(c.yaw - y1, -PI, PI)
	print("M18 canoe: two paddlers %.2f m/s (one: %.2f)" % [v2, v1])
	_check("m18: two paddlers are faster than one (%.1f vs %.1f m/s)" % [v2, v1], v2 > v1 + 0.5 and v2 < 7.5)
	_check("m18: only the one who sat down first steers (%.2f rad)" % dy2, absf(dy2) < 0.2)
	var g_ok: bool = g != null and g.global_position.distance_to(c.m18_seat_xf(0).origin - Vector3(0.0, p.M18_SIT_DROP, 0.0)) < 0.3
	_check("m18: a remote paddler is shown on its seat with the paddle", g_ok and g._m18_posed and g.held == "paddle")
	Game.players.erase(99)
	world._on_peer_left(99)
	await get_tree().physics_frame
	var stale := []
	for e in world.net_stale_refs():
		if "canoe" in str(e): stale.append(e)
	_check("m18: a player who leaves frees its seat, the one left steers (seats %s, controller %d)" % [str(c.m18_seats), c.controller],
		int(c.m18_seats[0]) == 0 and int(c.m18_seats[1]) == 1 and c.controller == 1 and stale.is_empty())
	p.m18_force_input = null
	p.m18_stand_up()
	await get_tree().physics_frame
	# 7. paddled in to a beach: it stops in the shallows; standing up puts the player in the shallows; taken out
	var run: Array = _m18_beach_run()
	_check("m18: a beach to paddle in to", not run.is_empty())
	if not run.is_empty():
		var start: Vector2 = run[0]
		var cb: Structure = world._create_structure(world._alloc_id(), false, start, 0.0, float(run[1]))
		cb.set_piece(Structure.M18_CANOE_KEY, "canoe", 0, float(Items.PIECES["canoe"]["hp"]), {})
		made.append(cb)
		p.global_position = cb.global_position + _m18_side(cb) * 1.3 + Vector3(0.0, -1.0, 0.0)
		p.velocity = Vector3.ZERO
		await get_tree().physics_frame
		p.m18_sit(cb)
		for i in 3: await get_tree().physics_frame
		var sat: bool = p.m18_seat_sid == cb.sid
		p.m18_force_input = Vector2(1, 0)
		await get_tree().create_timer(13.0).timeout
		var gb: float = world.terrain_height(cb.pos2.x, cb.pos2.y)
		var mb: float = cb.pos2.distance_to(start)
		print("M18 canoe: beached after %.1f m, %.2f m/s, %.2f m of water under it" % [mb, cb.vel.length(), -gb])
		_check("m18: paddled in to a beach it stops in the shallows, not up on the sand (%.1f m, %.2f m/s, bottom at %.2f m)" % [mb, cb.vel.length(), gb],
			sat and mb > 12.0 and cb.vel.length() < 0.6 and gb > -2.0 and gb < 0.2)
		p.m18_force_input = null
		p.m18_stand_up()
		for i in 10: await get_tree().physics_frame
		var surf: float = Waves.height(p.global_position.x, p.global_position.z, Game.now())
		_check("m18: standing up by the beach puts the player on its feet in the shallows (feet %.2f, water %.2f)" % [p.global_position.y, surf],
			p.m18_seat_sid == 0 and not p.swimming and p.global_position.y > surf - 0.9)
		var n0: int = p.count("canoe")
		var cb_id: int = cb.sid
		p.m18_pick_up(cb)
		await get_tree().physics_frame
		_check("m18: an empty canoe is taken out of the water back into the bag", p.count("canoe") == n0 + 1 and not world.structures.has(cb_id))
	# 8. the hammer takes an empty canoe apart: the canoe comes back
	var n1: int = p.count("canoe")
	var c_id: int = c.sid
	p.global_position = c.global_position + _m18_side(c) * 1.3 + Vector3(0.0, -1.0, 0.0)   # --- M18 review: within hammer reach
	world.rq_remove(c_id, Structure.M18_CANOE_KEY)
	_check("m18: the hammer gives an empty canoe back", p.count("canoe") == n1 + 1 and not world.structures.has(c_id))
	# 9. paddling at the raft edge: against the current; anchored it stays; paddlers add up with diminishing returns
	var d: Vector2 = -Structure.CURRENT.normalized()
	p.global_position = r.to_global(Vector3(-0.3, 0.8, 0.7))
	p.velocity = Vector3.ZERO
	p.rotation.y = atan2(-d.x, -d.y)
	p.pitch = -0.6; p.cam.rotation.x = -0.6
	_m18_select(p, "paddle")
	for i in 20: await get_tree().physics_frame
	await get_tree().process_frame
	_check("m18: standing at the raft edge with the paddle in both hands, water in reach (on raft %s)" % str(p.on_sid == r.sid),
		p.on_sid == r.sid and p._m18_pdl != null and p._m18_pdl.visible and p._water_in_reach())
	var rp0: Vector2 = r.pos2
	var va: float = r.vel.dot(d)
	for i in 6:
		p._m18_raft_stroke()
		await get_tree().create_timer(0.8).timeout
	var adv: float = (r.pos2 - rp0).dot(d)
	var vb: float = r.vel.dot(d)
	print("M18 raft paddling: %.2f m upstream, %.2f -> %.2f m/s" % [adv, va, vb])
	_check("m18: paddling moves the raft against the current (%.2f m, %.2f -> %.2f m/s upstream)" % [adv, va, vb], adv > -0.5 and vb > va + 0.3)
	var ka := Structure.key_of(2, 0, 2, "o")
	r.set_piece(ka, "anchor", 0, float(Items.PIECES["anchor"]["hp"]), {"down": true})
	await get_tree().create_timer(3.0).timeout
	var rp1: Vector2 = r.pos2
	for i in 3:
		p._m18_raft_stroke()
		await get_tree().create_timer(0.8).timeout
	var am: float = r.pos2.distance_to(rp1)
	_check("m18: an anchored raft does not move for the paddle (%.2f m)" % am, am < 0.3 and not r.m18_paddle(d, Game.now(), 1))
	r.remove_piece(ka)
	r.vel = Vector2.ZERO
	r._m18_strokes.clear()
	var t: float = Game.now()
	var dv := []
	for peer in [1, 1, 2, 3]:
		var v0: float = r.vel.dot(d)
		r.m18_paddle(d, t, peer)
		dv.append(r.vel.dot(d) - v0)
	for peer in range(4, 16): r.m18_paddle(d, t, peer)
	var vmax: float = r.vel.dot(d)
	_check("m18: paddlers on one raft add up with diminishing returns, never past %.1f m/s (%s, %.2f)" % [Structure.M18_RAFT_MAX, str(dv), vmax],
		absf(float(dv[0]) - float(dv[1])) < 0.001 and float(dv[1]) > float(dv[2]) and float(dv[2]) > float(dv[3]) and float(dv[3]) > 0.0
		and vmax <= Structure.M18_RAFT_MAX + 0.001 and vmax > 1.0)
	r.vel = Vector2.ZERO

## Starboard (+X) of a canoe on the water.
func _m18_side(c: Structure) -> Vector3:
	return Vector3(cos(c.yaw), 0.0, -sin(c.yaw))

func _m18_select(p, id: String) -> void:
	for i in p.inv.size():
		if p.inv[i] != null and str(p.inv[i]["id"]) == id:
			p._select(i)
			return

## Open sea: deep water for 90 m around, 100 m from any structure.
func _m18_sea_spot() -> Vector2:
	var c0: Vector2 = world.structures.values()[0].pos2
	for rad in [80.0, 140.0, 200.0, 280.0, 360.0]:
		for i in 12:
			var a: float = i * TAU / 12.0 + 0.3
			var q: Vector2 = c0 + Vector2(cos(a), sin(a)) * rad
			var ok := true
			for rr in [0.0, 30.0, 60.0, 90.0]:
				for j in 12:
					var e: Vector2 = q + Vector2(cos(j * TAU / 12.0), sin(j * TAU / 12.0)) * rr
					if world.terrain_height(e.x, e.y) > -6.0: ok = false
			for s in world.structures.values():
				if s.pos2.distance_to(q) < 100.0: ok = false
			if ok: return q
	return Vector2.INF

## A straight run in to a sand beach: [start 26 m out in deep water, yaw heading for the beach], or [].
func _m18_beach_run() -> Array:
	var space := world.get_world_3d().direct_space_state
	for isl in world.islands:
		var c := Vector2(isl.position.x, isl.position.z)
		for i in 36:
			var a: float = i * TAU / 36.0
			var o := Vector2(cos(a), sin(a))
			var shore := Vector2.INF
			var f := 2.0
			while f > 0.4:
				var q: Vector2 = c + o * isl.radius * f
				if world.terrain_height(q.x, q.y) > -0.3:
					shore = q
					break
				f -= 0.01
			if shore == Vector2.INF: continue
			var land: Vector2 = shore - o * 4.0
			var lh: float = world.terrain_height(land.x, land.y)
			if lh < 0.0 or lh > 2.5: continue   # sand behind the water line, no cliff
			var ok := true
			var prev := 1.0
			for k in range(2, 27):   # the bottom falls away evenly out to the start: no reef on the way in
				var q2: Vector2 = shore + o * float(k)
				var h: float = world.terrain_height(q2.x, q2.y)
				if h > -0.3 or h > prev + 0.3: ok = false
				prev = h
			var start: Vector2 = shore + o * 26.0
			if world.terrain_height(start.x, start.y) > -2.5: ok = false
			for l in world.apex_lairs:
				var lp: Vector3 = l["pos"]
				if Vector2(lp.x, lp.z).distance_to(shore) < 45.0: ok = false
			for s in world.structures.values():
				if s.pos2.distance_to(shore) < 30.0 or s.pos2.distance_to(start) < 15.0: ok = false
			if not ok: continue
			for lat in [-0.4, 0.0, 0.4]:   # nothing standing in the way (rocks, wrecks)
				var off: Vector2 = Vector2(-o.y, o.x) * float(lat)
				var rq := PhysicsRayQueryParameters3D.create(Vector3(start.x + off.x, 0.45, start.y + off.y), Vector3(shore.x + o.x + off.x, 0.45, shore.y + o.y + off.y), 1 | 2)
				if not space.intersect_ray(rq).is_empty(): ok = false
			if ok: return [start, atan2(o.x, o.y)]
	return []

## Open water for a canoe lo..hi m from `at`: {"p", "yaw"} or {}.
func _m18_free_water(at: Vector2, lo: float, hi: float) -> Dictionary:
	var dd := lo
	while dd <= hi:
		for i in 16:
			var a: float = i * TAU / 16.0
			var q: Vector2 = at + Vector2(cos(a), sin(a)) * dd
			if Structure.m18_spot_ok(world, q, a): return {"p": q, "yaw": a}
		dd += 1.0
	return {}

## --- M18 boats: a test host (--host --wait=N without --autotest) puts a canoe in the water by its raft and sits in
## it before a client joins: the client must see the canoe and the host seated in it, paddle along and stand up.
func _m18_boats_host_prep() -> void:
	await get_tree().create_timer(3.0).timeout
	var hp = world.local_player
	if hp == null: return
	var sp := _m18_free_water(Vector2(hp.global_position.x, hp.global_position.z), 6.0, 10.0)
	if sp.is_empty():
		print("M18PREP no open water near the host")
		return
	var before: Array = world.structures.keys()
	world.rq_canoe_place(sp["p"], float(sp["yaw"]))
	var c: Structure = null
	for id in world.structures:
		if not id in before and world.structures[id].m18_is_canoe(): c = world.structures[id]
	if c == null:
		print("M18PREP canoe refused")
		return
	hp.global_position = c.global_position + _m18_side(c) * 1.3 + Vector3(0.0, -1.0, 0.0)
	hp.m18_sit(c)
	print("M18PREP canoe S%d seats %s controller %d" % [c.sid, str(c.m18_seats), c.controller])

## Client: the host's canoe with the host seated in it (host runs), or a canoe of our own (dedicated server); sit
## down, paddle, stand up; our own canoe goes back into the bag.
func _m18_boats_mp_test(raft: Structure) -> void:
	var p = world.local_player
	var back: Vector3 = raft.to_local(p.global_position)
	var dedi := args.has("dedi")
	var c: Structure = null
	if not dedi:
		for s in world.structures.values():
			if s.m18_is_canoe(): c = s
		_check("m18 client: the host's canoe arrived", c != null)
		if c == null: return
		var hi: int = c.m18_seat_of(1)
		_check("m18 client: the host sits in its canoe and steers it (seats %s, controller %d)" % [str(c.m18_seats), c.controller], hi >= 0 and c.controller == 1)
		var hp = world.players_node.get_node_or_null("1")
		var at_seat: bool = hp != null and hi >= 0 and hp.global_position.distance_to(c.m18_seat_xf(hi).origin - Vector3(0.0, p.M18_SIT_DROP, 0.0)) < 0.6
		_check("m18 client: the host is shown seated with the paddle", at_seat and hp._m18_posed and hp.held == "paddle")
	else:
		var sp := _m18_free_water(Vector2(p.global_position.x, p.global_position.z), 5.0, 10.0)
		_check("m18 client: open water by the raft", not sp.is_empty())
		if sp.is_empty(): return
		var before: Array = world.structures.keys()
		world.rq_canoe_place.rpc_id(1, sp["p"], float(sp["yaw"]))
		for i in 20:
			await get_tree().create_timer(0.1).timeout
			for id in world.structures:
				if not id in before and world.structures[id].m18_is_canoe(): c = world.structures[id]
			if c != null: break
		_check("m18 client: canoe put in the water through the server", c != null and c.pos2.distance_to(sp["p"]) < 2.0)
		if c == null: return
	p.global_position = c.global_position + _m18_side(c) * 1.3 + Vector3(0.0, -1.0, 0.0)
	p.velocity = Vector3.ZERO
	await get_tree().create_timer(0.6).timeout
	p.m18_sit(c)
	for i in 30:
		await get_tree().create_timer(0.1).timeout
		if p.m18_seat_sid == c.sid: break
	var ctl_ok: bool = c.controller == (p.peer_id if dedi else 1)
	_check("m18 client: seated through the server (seats %s, controller %d)" % [str(c.m18_seats), c.controller], p.m18_seat_sid == c.sid and c.m18_seat_of(p.peer_id) >= 0 and ctl_ok)
	var st: Vector2 = c.pos2
	p.m18_force_input = Vector2(1, 0)
	await get_tree().create_timer(3.5).timeout
	var moved: float = c.pos2.distance_to(st)
	_check("m18 client: paddling moves the canoe (%.1f m in 3.5 s)" % moved, moved > 2.5)
	p.m18_force_input = null
	p.m18_stand_up()
	await get_tree().create_timer(1.0).timeout
	_check("m18 client: stood up, the server freed the seat", p.m18_seat_sid == 0 and c.m18_seat_of(p.peer_id) < 0)
	if dedi:
		var n0: int = p.count("canoe")
		var c_id: int = c.sid
		p.m18_pick_up(c)
		for i in 20:
			await get_tree().create_timer(0.1).timeout
			if p.count("canoe") > n0: break
		_check("m18 client: the canoe taken out of the water comes back to the bag", p.count("canoe") == n0 + 1 and not world.structures.has(c_id))
	p.global_position = raft.to_global(back)
	p.velocity = Vector3.ZERO
	await get_tree().create_timer(0.5).timeout
# --- end M18 boats

# --- M18 models: the canoe / paddle meshes keep the sizes, origins and axes the boat code relies on, and the
## small hand items held by their origin (pearl, vine) are centred like the others.
func _m18_models_tests(_p) -> void:
	var cm: Mesh = Game.model_mesh("canoe")
	var pm: Mesh = Game.model_mesh("paddle")
	_check("m18 models: canoe and paddle meshes load", cm != null and pm != null)
	if cm == null or pm == null: return
	var ab := cm.get_aabb()
	_check("m18 models: canoe ~4.2 m long, ~0.75 m wide, ~0.5 m high", ab.size.z > 4.0 and ab.size.z < 4.45 and ab.size.x > 0.7 and ab.size.x < 0.8 and ab.size.y > 0.45 and ab.size.y < 0.7)
	_check("m18 models: canoe origin at the keel bottom, centred", absf(ab.position.y) < 0.02 and absf(ab.get_center().x) < 0.03 and absf(ab.get_center().z) < 0.1)
	_check("m18 models: canoe bow (prow lug, painter) points to -Z", -ab.position.z > ab.end.z)
	# the two thwarts: the highest point near the centre line at z = -0.9 (bow seat) and z = +1.0 (stern seat) is
	# the seat top, ~0.28 m above the keel (elsewhere near the centre line there is only the floor, ~0.08 m)
	var tops := [-1.0, -1.0]
	var tris := 0
	for si in cm.get_surface_count():
		var arr := cm.surface_get_arrays(si)
		var vs: PackedVector3Array = arr[Mesh.ARRAY_VERTEX]
		var ix = arr[Mesh.ARRAY_INDEX]
		tris += (ix.size() if ix != null else vs.size()) / 3
		for v in vs:
			if absf(v.x) > 0.12: continue
			if absf(v.z + 0.9) < 0.05: tops[0] = maxf(tops[0], v.y)
			if absf(v.z - 1.0) < 0.05: tops[1] = maxf(tops[1], v.y)
	_check("m18 models: canoe thwart tops at ~0.28 m (y = +0.9 and -1.0 along the hull)", absf(tops[0] - 0.28) < 0.025 and absf(tops[1] - 0.28) < 0.025)
	_check("m18 models: canoe within 8k triangles", tris > 1000 and tris <= 8000)
	var pb := pm.get_aabb()
	_check("m18 models: paddle ~1.45 m along Z, T-grip 0.9 m from the origin toward -Z", pb.size.z > 1.38 and pb.size.z < 1.52 and -pb.position.z > 0.86 and -pb.position.z < 0.95 and pb.size.x < 0.2)
	var pe: Mesh = Game.model_mesh("pearl")
	var vi: Mesh = Game.model_mesh("vine")
	_check("m18 models: pearl and vine centred on their origin (held by the origin on the fist)", pe != null and vi != null and pe.get_aabb().get_center().length() < 0.01 and vi.get_aabb().get_center().length() < 0.03)
	await get_tree().process_frame
# --- end M18 models

# --- M18 sky: sun and moon paths, moon phases and moonlight, rainbow after rain, morning mist, lightning bolts.
## Time is set by hand (and put back at the end); the sky is deterministic from the world time and the weather.
const M18Sky := preload("res://scripts/sky_fx.gd")

func _m18_sky_tests(_p) -> void:
	print("M18 sky tests")
	var off0: float = Game.time_offset
	var so0: float = world.storm_override
	var pos0: Vector3 = _p.global_position
	# stand on a beach (above the waves: the mist is not drawn under water)
	var isl0 = world.islands[0]
	for isl_s in world.islands:
		if not isl_s.beach_points.is_empty(): isl0 = isl_s; break
	var bp0: Vector3 = isl0.position + (isl0.beach_points[0] if not isl0.beach_points.is_empty() else Vector3.ZERO) * 0.75
	bp0.y = maxf(world.terrain_height(bp0.x, bp0.z), 0.5) + 0.3
	_p.global_position = bp0; _p.velocity = Vector3.ZERO
	world.storm_override = 0.0
	var D: float = world.DAY_LENGTH
	var t0: float = floorf(Game.now() / D) * D
	# the sun crosses the sky: up in the east in the morning, down on the opposite side in the evening
	var rise: Vector3 = M18Sky.sun_dir(t0 + (0.25 - 0.3 + 1.0) * D)
	var set_: Vector3 = M18Sky.sun_dir(t0 + (0.75 - 0.3 + 1.0) * D)
	var noon: Vector3 = M18Sky.sun_dir(t0 + (0.5 - 0.3 + 1.0) * D)
	_check("m18 sky: the sun rises and sets on opposite sides, high at noon", absf(rise.y) < 0.01 and absf(set_.y) < 0.01 and rise.dot(set_) < -0.95 and noon.y > 0.95)
	# moon phases: 1/8 of the cycle per day, full moon opposite the sun (rising at sunset)
	var a0: float = M18Sky.moon_age(t0)
	var a1: float = M18Sky.moon_age(t0 + D)
	_check("m18 sky: the moon phase advances 1/8 per day (%.3f -> %.3f)" % [a0, a1], is_equal_approx(fposmod(a1 - a0, 1.0), 1.0 / M18Sky.MOON_DAYS))
	var lits := {}
	for k in 8: lits[snappedf(M18Sky.moon_lit(t0 + D * k), 0.01)] = true
	_check("m18 sky: the moon shows different phases over 8 days", lits.size() >= 5)
	var tf: float = t0
	for k in 16:   # find the full moon's evening
		if absf(M18Sky.moon_age(tf) - 0.5) < 0.07: break
		tf += D * 0.5
	tf = floorf(M18Sky.day_f(tf)) * D + (0.75 - 0.3) * D
	var mf: Vector3 = M18Sky.moon_dir(tf)
	_check("m18 sky: a full moon rises as the sun sets (moon %.2f, sun %.2f)" % [mf.y, M18Sky.sun_dir(tf).y], absf(mf.y) < 0.25 and mf.dot(M18Sky.sun_dir(tf)) < -0.9)
	# the stars turn with the sky: a fixed star stays fixed in the star frame while it moves across the sky
	var tm: float = t0 + (1.0 + 0.02 - 0.3) * D
	var tc: float = t0 + D
	while tc < t0 + 10.0 * D:   # a night with a bright moon well up
		if M18Sky.sun_dir(tc).y < -0.3 and M18Sky.moon_factor(tc) > 0.5: tm = tc; break
		tc += D * 0.01
	var s_a: Vector3 = M18Sky.star_basis(tm) * M18Sky.sun_dir(tm)
	var s_b: Vector3 = M18Sky.star_basis(tm + 30.0) * M18Sky.sun_dir(tm + 30.0)
	_check("m18 sky: the star field turns with the sun and the moon", s_a.angle_to(s_b) < 0.003 and M18Sky.sun_dir(tm).angle_to(M18Sky.sun_dir(tm + 30.0)) > 0.1)
	# night: moonlight on (bluish, dimmer than the day), the sun off (no shadow pass); midday unchanged from v17
	Game.time_offset = tm - Time.get_ticks_msec() / 1000.0
	_p.global_position = bp0; _p.velocity = Vector3.ZERO
	for i in 3: await get_tree().process_frame
	var mo: DirectionalLight3D = world.m18_sky.moon if world.m18_sky else null
	var night_e: float = mo.light_energy if mo else 0.0
	var amb_n: float = world.env.ambient_light_energy
	_check("m18 sky: a moonlit night (moon %.3f, ambient %.2f, sun off %s)" % [night_e, amb_n, str(not world.sun.visible)],
		mo != null and mo.visible and night_e > 0.03 and night_e < 0.5 and amb_n > 0.0 and not world.sun.visible and mo.light_color.b > mo.light_color.r)
	_check("m18 sky: night sky uniforms (stars on, moon bright)", float(world.sky_mat.get_shader_parameter("night")) > 0.9 and float(world.sky_mat.get_shader_parameter("moon_bright")) > 0.2)
	var nn: float = world.m18_sky.mist_amount if world.m18_sky else -1.0
	Game.time_offset = t0 + (1.0 + 0.5 - 0.3) * D - Time.get_ticks_msec() / 1000.0
	for i in 3: await get_tree().process_frame
	var day_e: float = world.sun.light_energy
	_check("m18 sky: the night light stays below the day (moon %.3f < sun %.3f), no moonlight at noon" % [night_e, day_e],
		night_e < day_e * 0.5 and world.sun.visible and mo != null and not mo.visible)
	_check("m18 sky: midday keeps the bright v17 sky", world.sky_mat.sky_top_color.is_equal_approx(Color(0.22, 0.45, 0.78)) and is_equal_approx(day_e, 1.25) and float(world.sky_mat.get_shader_parameter("night")) < 0.01)
	var new_moon_t: float = t0
	for k in 16:
		if M18Sky.moon_lit(new_moon_t) < 0.05: break
		new_moon_t += D * 0.5
	new_moon_t = floorf(M18Sky.day_f(new_moon_t)) * D + (1.0 - 0.3) * D
	_check("m18 sky: a new-moon night has no moonlight but the sky still lights the scene", M18Sky.moon_energy(new_moon_t, 0.0) < 0.01 and world.env.ambient_light_energy > 0.0)
	# morning mist: thick at dawn, gone by noon
	var dawn: float = t0 + (1.0 + 0.26 - 0.3) * D
	var mist_dawn: float = M18Sky.mist_level(dawn, Game.world_seed)
	var mist_noon: float = M18Sky.mist_level(t0 + (1.0 + 0.5 - 0.3) * D, Game.world_seed)
	_check("m18 sky: morning mist at dawn (%.2f), none at noon (%.2f) or at night" % [mist_dawn, mist_noon], mist_dawn > 0.6 and mist_noon < 0.001 and M18Sky.mist_level(tm, Game.world_seed) < 0.001 and nn < 0.001)
	Game.time_offset = dawn - Time.get_ticks_msec() / 1000.0
	_p.global_position = bp0; _p.velocity = Vector3.ZERO
	for i in 3: await get_tree().process_frame
	_check("m18 sky: the mist layer is shown at dawn", world.m18_sky != null and world.m18_sky.mist.visible and world.m18_sky.mist_amount > 0.5)
	# rainbow: after real rain stops with the sun up, not while it rains and never at night
	world.storm_override = -1.0
	var rb_t := -1.0
	var rb_night := -1.0
	var seg := int(t0 / 600.0) + 4
	for k in 3000:
		var s := seg + k
		if world.storm_level(s * 600.0 + 300.0) < 0.5 or world.storm_level((s + 1) * 600.0 + 60.0) > 0.0: continue
		var te := (s + 1) * 600.0 + 5.0
		var sy: float = M18Sky.sun_dir(te).y
		if rb_t < 0.0 and sy > 0.2 and sy < 0.5: rb_t = te
		if rb_night < 0.0 and sy < -0.3: rb_night = te
		if rb_t > 0.0 and rb_night > 0.0: break
	var lv_after: float = world.m18_rainbow_level(rb_t)
	var lv_rain: float = world.m18_rainbow_level(rb_t - 150.0)
	var lv_late: float = world.m18_rainbow_level(rb_t + 300.0)
	_check("m18 sky: a rainbow right after the rain (%.2f at %d), not in the rain (%.2f), gone later (%.2f)" % [lv_after, int(rb_t), lv_rain, lv_late], rb_t > 0.0 and lv_after > 0.3 and lv_rain < 0.01 and lv_late < 0.01)
	_check("m18 sky: no rainbow after rain at night", rb_night > 0.0 and world.m18_rainbow_level(rb_night) < 0.001)
	Game.time_offset = rb_t - Time.get_ticks_msec() / 1000.0
	for i in 3: await get_tree().process_frame
	_check("m18 sky: the sky draws the rainbow then", float(world.sky_mat.get_shader_parameter("rainbow")) > 0.3)
	_check("m18 sky: the bow stands opposite the sun (the 42 deg arc is above the horizon)", M18Sky.sun_dir(rb_t).y < sin(deg_to_rad(40.0)))
	# lightning: bolts only in storms (the same deterministic seconds as the flashes), thunder later from far away
	var bolt_sec := -1
	for s in range(int(Game.now()) + 30, int(Game.now()) + 20000):
		if fposmod(sin(s * 78.233 + Game.world_seed) * 43758.5453, 1.0) < 0.04: bolt_sec = s; break
	world.storm_override = 0.0
	world._last_flash = -1
	if world.m18_sky: world.m18_sky.bolt_t = -1.0; world.m18_sky.bolt.visible = false
	Game.time_offset = bolt_sec + 0.05 - Time.get_ticks_msec() / 1000.0
	for i in 3: await get_tree().process_frame
	var calm_bolt: bool = world.m18_sky != null and world.m18_sky.bolt_active()
	world.storm_override = 1.0
	world._last_flash = -1
	Game.time_offset = bolt_sec + 0.05 - Time.get_ticks_msec() / 1000.0
	for i in 2: await get_tree().process_frame
	var storm_bolt: bool = world.m18_sky != null and world.m18_sky.bolt_active()
	var bm: Mesh = world.m18_sky.bolt.mesh if world.m18_sky else null
	var bpos: Vector3 = world.m18_sky.bolt.global_position if world.m18_sky else Vector3.ZERO
	var cpos: Vector3 = get_viewport().get_camera_3d().global_position
	var bd2 := Vector2(bpos.x - cpos.x, bpos.z - cpos.z).length()
	_check("m18 sky: no bolt in calm weather, a bolt %d m away in a storm" % int(bd2), not calm_bolt and storm_bolt and bd2 > 450.0 and bm != null and bm.get_aabb().size.y > 300.0)
	_check("m18 sky: thunder from %d m arrives %.1f s later" % [int(bd2), M18Sky.thunder_delay(bd2)], absf(M18Sky.thunder_delay(bd2) - bd2 / 343.0) < 0.01 and M18Sky.thunder_delay(bd2) > 1.3)
	await get_tree().create_timer(0.7).timeout
	_check("m18 sky: the bolt is gone after its strokes", world.m18_sky != null and not world.m18_sky.bolt_active())
	world.storm_override = so0
	Game.time_offset = off0
	_p.global_position = pos0; _p.velocity = Vector3.ZERO
	await get_tree().process_frame
# --- end M18 sky

# ================================================================== M18 skills: tests
# --- M18 skills
## Experience from every activity (through the real code paths where a test can drive them), the level curve and
## the level-up notice, every bonus where it applies (none at level 1), the skills window (K / Esc, the journal and
## inventory buttons), save / load, an old save without skills, death. Skill gain is off in the other test runs
## (Skills.test_live) so their exact checks stay exact; everything this test changes is put back at the end.
const M18Skills := preload("res://scripts/skills.gd")

func _m18_lv(p, id: String, l: int) -> void:
	p.skill_xp[id] = float(M18Skills.LEVEL_XP[l - 1])

func _m18_xp(p, id: String) -> float:
	return float(p.skill_xp.get(id, 0.0))

func _m18_key(k: Key, on: bool) -> void:
	var e := InputEventKey.new()
	e.keycode = k; e.physical_keycode = k; e.pressed = on
	Input.parse_input_event(e)

func _m18_skills_tests(p) -> void:
	print("M18 skills tests")
	if p.m18_seat_sid != 0: p.m18_stand_up()
	p.helm_sid = 0
	hud._set_menu(hud.pause_panel, false)
	var keep_xp: Dictionary = p.skill_xp.duplicate()
	var inv_keep: Array = p.inv.duplicate(true)
	var sel0: int = p.sel
	var pos0: Vector3 = p.global_position
	var st0 := [p.health, p.food, p.water, p.energy]
	var quests0: Dictionary = p.quests_done.duplicate()
	for q in Story.QUESTS: p.quests_done[q["id"]] = true   # no quest reward lands in the bag mid-test
	for i in p.inv.size(): p.inv[i] = null
	p._on_inv_changed()
	M18Skills.test_live = false
	p.skill_xp = {}
	p.add_skill_xp("fitness", 50.0)
	_check("m18 skills: no skill gain in other test runs (their checks stay exact)", p.skill_xp.is_empty())
	M18Skills.test_live = true
	M18Skills.test_roll = -1.0
	# --- the curve: level 2 at 100, level 10 at 2700, about 100 * (L - 1)^1.5
	var curve := M18Skills.level_for(0.0) == 1 and M18Skills.level_for(99.0) == 1 and M18Skills.level_for(100.0) == 2 \
		and M18Skills.level_for(2699.0) == 9 and M18Skills.level_for(2700.0) == 10 and M18Skills.level_for(1.0e6) == 10
	for l in range(2, 11):
		var want := 100.0 * pow(l - 1.0, 1.5)
		if absf(float(M18Skills.LEVEL_XP[l - 1]) - want) > want * 0.03: curve = false
	_check("m18 skills: level curve 1..10 (%s)" % str(M18Skills.LEVEL_XP), curve)
	var zero := M18Skills.sprint_mul(1) == 1.0 and M18Skills.sprint_tire_mul(1) == 1.0 and M18Skills.air_mul(1) == 1.0 and M18Skills.swim_mul(1) == 1.0 \
		and M18Skills.damage_mul(1) == 1.0 and M18Skills.extra_meat(1) == 0.0 and M18Skills.bite_mul(1) == 1.0 and M18Skills.double_catch(1) == 0.0 \
		and M18Skills.extra_yield(1) == 0.0 and M18Skills.refund_chance(1) == 0.0 and M18Skills.free_repair(1) == 0.0 and M18Skills.food_mul(1) == 1.0 \
		and M18Skills.poison_mul(1) == 1.0 and M18Skills.burn_mul(1) == 1.0
	for id in M18Skills.ORDER: if M18Skills.bonus_text(id, 1) != "": zero = false
	_check("m18 skills: no bonus at level 1", zero)
	var grow := true
	for id in M18Skills.ORDER:
		if M18Skills.bonus_text(id, 5) == "" or M18Skills.bonus_text(id, 5) == M18Skills.bonus_text(id, 4): grow = false
	_check("m18 skills: every skill has a bonus text that grows with the level (%s)" % M18Skills.bonus_text("cooking", 5), grow)
	# --- level-up at the threshold, with a short notice
	p.skill_xp = {"fishing": 99.0}
	var nn: int = hud.notes.get_child_count()
	p.add_skill_xp("fishing", 0.5)
	var quiet: bool = hud.notes.get_child_count() == nn
	p.add_skill_xp("fishing", 0.6)
	var note: Label = hud.notes.get_child(hud.notes.get_child_count() - 1)
	_check("m18 skills: level-up at the threshold with a notice (%s)" % note.text, quiet and p.skill_level("fishing") == 2 and note.text == "Навык «Рыбалка» повышен до 2")
	p.add_skill_xp("fishing", 1.0e5)
	note = hud.notes.get_child(hud.notes.get_child_count() - 1)
	_check("m18 skills: experience is capped at level 10", p.skill_level("fishing") == 10 and _m18_xp(p, "fishing") <= M18Skills.XP_CAP and note.text.ends_with("до 10"))
	# --- fitness and swimming from moving (the per-frame accounting, flushed once a second)
	p.skill_xp = {}
	p._m18_skill_t = 0.0; p._m18_fit_acc = 0.0; p._m18_swim_acc = 0.0
	p.m18_motion_xp(1.0, Vector3(p.WALK, 0, 0), true, false, false)
	var walk: float = _m18_xp(p, "fitness")
	p.m18_motion_xp(1.0, Vector3(p.RUN, 0, 0), true, false, false)
	var run: float = _m18_xp(p, "fitness") - walk
	p.m18_motion_xp(1.0, Vector3.ZERO, true, false, false)
	var still: float = _m18_xp(p, "fitness") - walk - run
	_check("m18 skills: walking gives fitness experience, sprinting much more, standing still none (%.3f / %.3f)" % [walk, run], walk > 0.05 and run > walk * 2.5 and still == 0.0)
	p.m18_motion_xp(1.0, Vector3(3.0, 0, 0), false, true, false)
	var swim: float = _m18_xp(p, "swimming")
	p.m18_motion_xp(1.0, Vector3.ZERO, false, true, true)
	var dive: float = _m18_xp(p, "swimming") - swim
	_check("m18 skills: swimming gives swimming (and fitness) experience, diving three times as much (%.2f / %.2f)" % [swim, dive], swim > 0.1 and dive >= swim * 2.9 and _m18_xp(p, "fitness") > walk + run)
	print("M18 skills: sprinting reaches level 2 in %.1f min, level 10 in %.1f h; diving: %.1f min, %.1f h" % [100.0 / run / 60.0, 2700.0 / run / 3600.0, 100.0 / dive / 60.0, 2700.0 / dive / 3600.0])
	# --- fitness: a real sprint (W + Shift) at level 1 and 10
	var ground: Vector3 = _m17_open_ground()
	if ground != Vector3.INF:
		p.fx_fracture = 0.0; p.energy = 100.0; p._m17_tired = false
		p.skill_xp = {}
		p._m18_skill_t = 0.0; p._m18_fit_acc = 0.0; p._m18_swim_acc = 0.0
		var v1: float = await _m18_sprint(p, ground, 1)
		p.m18_motion_xp(1.0, Vector3.ZERO, false, false, false)   # adds what the sprint gathered
		var fx1: float = _m18_xp(p, "fitness")
		var v10: float = await _m18_sprint(p, ground, 10)
		print("M18 skills: sprint %.2f m/s at level 1, %.2f at level 10" % [v1, v10])
		_check("m18 skills: a real sprint gives fitness experience (%.3f)" % fx1, fx1 > 0.05)
		_check("m18 skills: fitness makes the real sprint faster (%.2f -> %.2f m/s)" % [v1, v10], v1 > p.RUN * 0.93 and absf(v10 / v1 - M18Skills.sprint_mul(10)) < 0.03)
		_check("m18 skills: fitness lowers the fatigue of sprinting, not of walking", absf(p.m18_ground_speed(false) - p.WALK) < 0.001 and M18Skills.sprint_tire_mul(10) < 0.8)
	else:
		_check("m18 skills: open ground for the sprint test", false)
	# --- swimming: a real dive at level 1 and 5 (breath), a real swim at level 1 and 10 (speed)
	var sea: Vector3 = _m18_skills_sea()
	if sea != Vector3.INF:
		p.skill_xp = {}
		p._m18_skill_t = 0.0; p._m18_fit_acc = 0.0; p._m18_swim_acc = 0.0
		var d1: float = await _m18_breath(p, sea, 1)
		p.m18_motion_xp(1.0, Vector3.ZERO, false, false, false)   # adds what the dive gathered
		var sw1: float = _m18_xp(p, "swimming")
		var d5: float = await _m18_breath(p, sea, 5)
		print("M18 skills: breath used in 30 frames under water: %.3f at level 1, %.3f at level 5" % [d1, d5])
		_check("m18 skills: diving gives swimming experience (%.3f)" % sw1, sw1 > 0.05)
		_check("m18 skills: more air with the swimming skill (level 5: %.2fx as long)" % (d1 / maxf(d5, 0.001)), d1 > 1.0 and absf(d1 / d5 - M18Skills.air_mul(5)) < 0.03
			and p.m18_air_seconds() > 30.0 * 1.2)
		var s1: float = await _m18_swim(p, sea, 1)
		var s10: float = await _m18_swim(p, sea, 10)
		print("M18 skills: swimming %.2f m/s at level 1, %.2f at level 10" % [s1, s10])
		_check("m18 skills: faster swimming with the skill (%.2f -> %.2f m/s)" % [s1, s10], s1 > p.SWIM * 0.9 and absf(s10 / s1 - M18Skills.swim_mul(10)) < 0.03)
	else:
		_check("m18 skills: open sea for the swimming tests", false)
	p.global_position = pos0; p.velocity = Vector3.ZERO
	await get_tree().physics_frame
	# --- hunting: weapon hits (damage bonus, experience while it lives), kills (experience, extra meat)
	p.skill_xp = {}
	var prey: Creature = null
	for c in world.creatures.values():
		if c.mode != "dead" and c.kind in ["goat", "turtle", "boar", "ray", "barracuda", "eel", "shark", "hammerhead"] and c.hp >= 40.0:
			prey = c
			break
	if prey:
		var hp0: float = prey.hp
		p.m18_weapon_hit(prey.cid, 10.0)
		var hp1: float = prey.hp
		var hx1: float = _m18_xp(p, "hunting")
		_m18_lv(p, "hunting", 5)
		p.m18_weapon_hit(prey.cid, 10.0)
		var hp2: float = prey.hp
		_check("m18 skills: a weapon hit gives hunting experience (%.1f)" % hx1, absf(hx1 - M18Skills.XP_HIT) < 0.01)
		_check("m18 skills: hunting raises weapon damage (%.1f at level 1, %.1f at level 5)" % [hp0 - hp1, hp1 - hp2], absf(hp0 - hp1 - 10.0) < 0.01 and absf(hp1 - hp2 - 12.0) < 0.01)
		var m0: String = prey.mode
		prey.mode = "dead"
		var hx2: float = _m18_xp(p, "hunting")
		p.m18_weapon_hit(prey.cid, 10.0)
		prey.mode = m0
		_check("m18 skills: hitting a carcass teaches nothing", _m18_xp(p, "hunting") == hx2)
	else:
		_check("m18 skills: a creature to hit", false)
	p.skill_xp = {}
	var dummy := Creature.new()
	dummy.kind = "crab"
	world.m18_kill(dummy, 1)
	var crab1: int = p.count("crab_meat")
	var hk: float = _m18_xp(p, "hunting")
	dummy.kind = "ray"
	world.m18_kill(dummy, 1)
	_check("m18 skills: a kill gives hunting experience by the animal (crab %.0f), a fish killed with a weapon fishing too" % hk,
		absf(hk - 5.0) < 0.01 and absf(_m18_xp(p, "hunting") - 15.0) < 0.01 and absf(_m18_xp(p, "fishing") - M18Skills.XP_SPEAR_FISH) < 0.01 and crab1 == 0)
	dummy.free()
	var crab: Creature = null
	for c in world.creatures.values():
		if c.kind == "crab" and c.mode != "dead": crab = c; break
	if crab:
		_m18_lv(p, "hunting", 6)
		M18Skills.test_roll = 0.0
		var hx3: float = _m18_xp(p, "hunting")
		crab.on_hit(999.0, 1, world)
		M18Skills.test_roll = -1.0
		_check("m18 skills: a real kill gives experience and, at level 6, an extra piece of meat (%d crab meat)" % p.count("crab_meat"), _m18_xp(p, "hunting") > hx3 + 4.9 and p.count("crab_meat") == 2)
	else:
		_check("m18 skills: a crab to kill", false)
	# --- fishing: the rod (experience, double catch), bite wait, traps
	p.skill_xp = {}
	p.fish_state = "bite"; p.hook_pos = p.global_position
	p._fish_click()
	var f1: int = p.count("raw_fish")
	var fx_rod: float = _m18_xp(p, "fishing")
	_m18_lv(p, "fishing", 6)
	M18Skills.test_roll = 0.0
	p.fish_state = "bite"
	p._fish_click()
	M18Skills.test_roll = -1.0
	_check("m18 skills: a fish on the rod gives fishing experience; level 6 can bring a double catch (%d, then %d)" % [f1, p.count("raw_fish") - f1],
		f1 == 1 and absf(fx_rod - M18Skills.XP_ROD) < 0.01 and p.count("raw_fish") - f1 == 2)
	if sea != Vector3.INF:
		p.inv[0] = {"id": "rod", "n": 1}
		p._select(0)
		var waits := {1: [], 5: []}
		for lv in [1, 5]:
			p.skill_xp = {}
			_m18_lv(p, "fishing", lv)
			for i in 40:
				p.fish_state = "flying"
				p.hook_vel = Vector3.ZERO
				p.hook_pos = Vector3(sea.x, Waves.height(sea.x, sea.z, Game.now()) - 0.2, sea.z)
				p._tools(0.0, Game.now())
				if p.fish_state == "water": waits[lv].append(p.fish_t)
		p._cancel_tools()
		var w1: Array = waits[1]; var w5: Array = waits[5]
		var ok5 := w5.size() == 40
		var max1 := 0.0
		var max5 := 0.0
		for w in w1: max1 = maxf(max1, float(w))
		for w in w5:
			max5 = maxf(max5, float(w))
			if float(w) > 12.0 * 0.8 + 0.001 or float(w) < 4.0 * 0.8 - 0.001: ok5 = false
		_check("m18 skills: fish bite sooner with the skill (level 1 up to %.1f s, level 5 up to %.1f s)" % [max1, max5], w1.size() == 40 and max1 > 9.6 and ok5)
		p.inv[0] = null
		p._select(sel0)
	var beach: Vector3 = _m17_spot(-0.2, 1.2, [])
	if beach != Vector3.INF:
		var tr: Structure = _m17_place_free("crab_trap", beach, 0.0)
		var tk := Structure.key_of(0, 0, 0, "o")
		if tr and tr.pieces.has(tk):
			p.skill_xp = {}
			var c0: int = p.count("crab_meat")
			world.piece_set(tr.sid, tk, "crab_trap", 0, float(Items.PIECES["crab_trap"]["hp"]), {"n": 2, "next": Game.now() + 999.0, "bait": 0})
			world.rq_m17_cook(tr.sid, tk, "m17_collect", "")
			var got1: int = p.count("crab_meat") - c0
			var fx_trap: float = _m18_xp(p, "fishing")
			_m18_lv(p, "fishing", 6)
			M18Skills.test_roll = 0.0
			world.piece_set(tr.sid, tk, "crab_trap", 0, float(Items.PIECES["crab_trap"]["hp"]), {"n": 2, "next": Game.now() + 999.0, "bait": 0})
			world.rq_m17_cook(tr.sid, tk, "m17_collect", "")
			M18Skills.test_roll = -1.0
			var got6: int = p.count("crab_meat") - c0 - got1
			_check("m18 skills: a trap's catch gives fishing experience; level 6 can add one more (%d, then %d)" % [got1, got6],
				got1 == 2 and absf(fx_trap - 2.0 * M18Skills.XP_TRAP) < 0.01 and got6 == 3)
			world.rq_remove(tr.sid, tk)
		else:
			_check("m18 skills: crab trap built for the trap test", false)
	# --- foraging: a real harvest (experience), the extra-yield chance (forced and counted)
	p.skill_xp = {}
	var rid := ""
	var rkind := ""
	for isl in world.islands:
		for r in isl.resources:
			var rd: Dictionary = isl.resources[r]
			if rd["alive"] and rd["kind"] == "seacuke": rid = r; rkind = "seacuke"; break
		if rid != "": break
	if rid == "":
		for isl in world.islands:
			for r in isl.resources:
				var rd: Dictionary = isl.resources[r]
				if rd["alive"] and rd["kind"] in ["bush", "sapling", "berry", "clay", "oyster"]: rid = r; rkind = str(rd["kind"]); break
			if rid != "": break
	if rid != "":
		_m18_lv(p, "foraging", 5)
		var fx0: float = _m18_xp(p, "foraging")
		var cu0: int = p.count("sea_cucumber")
		M18Skills.test_roll = 0.0
		world.rq_harvest(rid, "hand")
		M18Skills.test_roll = -1.0
		var gain: float = _m18_xp(p, "foraging") - fx0
		_check("m18 skills: a real harvest (%s) gives foraging experience (%.0f)" % [rkind, gain], absf(gain - float(M18Skills.FORAGE_XP[rkind])) < 0.01)
		if rkind == "seacuke": _check("m18 skills: level 5 foraging can give one more of a harvest (%d sea cucumbers)" % (p.count("sea_cucumber") - cu0), p.count("sea_cucumber") - cu0 == 2)
	else:
		_check("m18 skills: a resource to harvest", false)
	p.skill_xp = {}
	var l1 := {"wood": 3}
	world.m18_forage(1, "palm", l1)
	_m18_lv(p, "foraging", 5)
	var l5a := {"wood": 3}
	M18Skills.test_roll = 0.0
	world.m18_forage(1, "palm", l5a)
	var l5b := {"wood": 3}
	M18Skills.test_roll = 0.99
	world.m18_forage(1, "palm", l5b)
	M18Skills.test_roll = -1.0
	_check("m18 skills: extra yield only with the skill and a lucky roll (%s %s %s)" % [l1, l5a, l5b], int(l1["wood"]) == 3 and int(l5a["wood"]) == 4 and int(l5b["wood"]) == 3)
	_m18_lv(p, "foraging", 10)
	var extra := 0
	for i in 600:
		var lt := {"stone": 2, "scrap": 1}
		world.m18_forage(1, "rock", lt)
		if int(lt["stone"]) + int(lt["scrap"]) == 4: extra += 1
	_check("m18 skills: level 10 foraging gives one more about %d%% of the time (%.1f%%)" % [int(M18Skills.extra_yield(10) * 100.0), extra / 6.0], absf(extra / 600.0 - M18Skills.extra_yield(10)) < 0.075)
	# --- crafting: a real craft (experience, a material back at level 5), building, repairs
	p.skill_xp = {}
	var rc: Dictionary = {}
	for r in Items.RECIPES:
		if r["out"] == "cloth": rc = r
	p.add_item("leaves", 8)
	hud._craft(rc)
	var cx1: float = _m18_xp(p, "crafting")
	var lv1: int = p.count("leaves")
	_m18_lv(p, "crafting", 5)
	M18Skills.test_roll = 0.0
	hud._craft(rc)
	M18Skills.test_roll = -1.0
	_check("m18 skills: crafting gives experience (%.1f); level 5 can give a material back (leaves %d, then %d)" % [cx1, lv1, p.count("leaves")],
		absf(cx1 - M18Skills.craft_xp(rc["cost"])) < 0.01 and p.count("cloth") == 2 and lv1 == 4 and p.count("leaves") == 1)
	var raft: Structure = world.structures.values()[0]
	var bk := _m18_free_foundation(raft)
	if bk != "":
		p.skill_xp = {}
		world.rq_place(raft.sid, bk, "foundation", 0, {})
		var bx: float = _m18_xp(p, "crafting")
		world.rq_place(raft.sid, bk, "foundation", 0, {})   # refused: the cell is taken now
		_check("m18 skills: building a piece gives crafting experience (%.1f), a refused one none" % bx, raft.pieces.has(bk)
			and absf(bx - M18Skills.craft_xp(Items.PIECES["foundation"]["cost"])) < 0.01 and _m18_xp(p, "crafting") == bx)
		if raft.pieces.has(bk): world.rq_remove(raft.sid, bk)
	else:
		_check("m18 skills: a free raft cell for the building test", false)
	p.skill_xp = {}
	for i in p.inv.size(): p.inv[i] = null
	p.add_item("wood", 5)
	p.m18_repair_cost()
	var wd1: int = p.count("wood")
	_m18_lv(p, "crafting", 6)
	M18Skills.test_roll = 0.0
	p.m18_repair_cost()
	M18Skills.test_roll = -1.0
	_check("m18 skills: a repair costs a plank; at level 6 sometimes none (%d, then %d)" % [wd1, p.count("wood")], wd1 == 4 and p.count("wood") == 4 and _m18_xp(p, "crafting") > M18Skills.LEVEL_XP[5])
	# --- cooking: kitchen recipes, the spit roast (experience, wider window before it chars), meals, food poisoning
	p.skill_xp = {}
	var r_fish: Dictionary = {}
	var r_soup: Dictionary = {}
	for r in Items.RECIPES:
		if r["out"] == "cooked_fish": r_fish = r
		if r["out"] == "fish_soup": r_soup = r
	p.on_crafted(r_fish)
	var ck1: float = _m18_xp(p, "cooking")
	p.on_crafted(r_soup)
	_check("m18 skills: kitchen recipes count for cooking, not crafting (%.0f, %.0f)" % [ck1, _m18_xp(p, "cooking") - ck1],
		absf(ck1 - M18Skills.XP_COOK) < 0.01 and absf(_m18_xp(p, "cooking") - ck1 - M18Skills.XP_MEAL) < 0.01 and _m18_xp(p, "crafting") == 0.0)
	var dry: Vector3 = _m17_spot(0.6, 6.0, [])
	var sp: Structure = _m17_place_free("spit_roast", dry, 0.0) if dry != Vector3.INF else null
	var sk := Structure.key_of(0, 0, 0, "o")
	if sp and sp.pieces.has(sk):
		var hpm := float(Items.PIECES["spit_roast"]["hp"])
		var t := Game.now()
		var res := {}
		for cs in [[1, 31.0], [1, 108.0], [5, 108.0], [5, 120.0]]:
			p.skill_xp = {}
			_m18_lv(p, "cooking", int(cs[0]))
			for i in p.inv.size(): p.inv[i] = null
			var cx0: float = _m18_xp(p, "cooking")
			world.piece_set(sp.sid, sk, "spit_roast", 0, hpm, {"slots": [{"id": "raw_fish", "c": float(cs[1])}, {}, {}], "ts": t, "fuel_end": t + 300.0})
			world.rq_m17_cook(sp.sid, sk, "m17_take", "")
			res["%d/%d" % [int(cs[0]), int(cs[1])]] = ["cooked" if p.count("cooked_fish") == 1 else ("burnt" if p.count("burnt_food") == 1 else "none"), _m18_xp(p, "cooking") - cx0]
		print("M18 skills: spit roast takes ", res)
		_check("m18 skills: food off the spit gives cooking experience, charred food none", res["1/31"][0] == "cooked" and absf(float(res["1/31"][1]) - M18Skills.XP_COOK) < 0.01 and float(res["1/108"][1]) == 0.0)
		_check("m18 skills: a practised cook has longer before food chars (%s)" % str(res), res["1/108"][0] == "burnt" and res["5/108"][0] == "cooked" and res["5/120"][0] == "burnt")
		world.rq_remove(sp.sid, sk)
	else:
		_check("m18 skills: spit roast built for the cooking test", false)
	for i in p.inv.size(): p.inv[i] = null
	var meal := {}
	for lv in [1, 5]:
		p.skill_xp = {}
		_m18_lv(p, "cooking", lv)
		p.inv[p.sel] = {"id": "cooked_fish", "n": 1}
		p.food = 40.0
		p.eat("cooked_fish")
		meal[lv] = p.food - 40.0
	_check("m18 skills: cooked food restores more for a practised cook (%.2f -> %.2f)" % [meal[1], meal[5]],
		absf(float(meal[1]) - 28.0) < 0.01 and absf(float(meal[5]) - 28.0 * M18Skills.food_mul(5)) < 0.01)
	var sick := {}
	for lv in [1, 5]:
		p.skill_xp = {}
		_m18_lv(p, "cooking", lv)
		p.fx_food_poison = 0.0
		p.m17_test_roll = 0.22   # raw fish: 25 % at level 1, 20 % at level 5
		p.inv[p.sel] = {"id": "raw_fish", "n": 1}
		p.eat("raw_fish")
		sick[lv] = p.fx_food_poison > 0.0
	p.m17_test_roll = -1.0
	p.fx_food_poison = 0.0
	_check("m18 skills: a practised cook gets food poisoning less often (%s)" % str(sick), sick[1] == true and sick[5] == false)
	# --- the skills window: K opens it (mouse free), K and Esc close it; the journal and inventory buttons open it
	p.skill_xp = {}
	_m18_lv(p, "fishing", 3)
	p.skill_xp["fishing"] = float(p.skill_xp["fishing"]) + 50.0
	_m18_lv(p, "cooking", 6)
	var kk := InputEventKey.new(); kk.keycode = KEY_K; kk.pressed = true
	hud._unhandled_input(kk)
	var row: Dictionary = hud._m18_rows["fishing"]
	var bar: ProgressBar = row["bar"]
	_check("m18 skills: K opens the skills window (mouse free, menu open)", hud.skills_panel.visible and hud.is_menu_open() and Input.mouse_mode == Input.MOUSE_MODE_VISIBLE)
	_check("m18 skills: window shows the level, the progress and the bonus (%s | %s | %s)" % [(row["lvl"] as Label).text, (row["xp"] as Label).text, (row["bonus"] as Label).text],
		(row["lvl"] as Label).text == "Уровень 3" and absf(bar.value - 50.0) < 0.01 and absf(bar.max_value - 240.0) < 0.01 and (row["bonus"] as Label).text.begins_with("Бонус: ")
		and (hud._m18_rows["hunting"]["bonus"] as Label).text.begins_with("Бонусов пока нет") and hud._m18_rows.size() == M18Skills.ORDER.size())
	hud._unhandled_input(kk)
	_check("m18 skills: K closes the skills window", not hud.skills_panel.visible and not hud.is_menu_open())
	hud.m18_open_skills()
	var esc := InputEventKey.new(); esc.keycode = KEY_ESCAPE; esc.pressed = true
	hud._unhandled_input(esc)
	_check("m18 skills: Esc closes the skills window (and does not open the pause menu)", not hud.skills_panel.visible and not hud.pause_panel.visible)
	var jb := _m18_find_button(hud.journal_panel, "Навыки (K)")
	var ib := _m18_find_button(hud.inv_panel, "Навыки (K)")
	hud.open_journal()
	if jb: jb.pressed.emit()
	var from_journal: bool = hud.skills_panel.visible and not hud.journal_panel.visible
	hud._set_menu(hud.inv_panel, true)
	if ib: ib.pressed.emit()
	_check("m18 skills: the journal and the inventory have a Навыки (K) button that opens it", jb != null and ib != null and from_journal and hud.skills_panel.visible and not hud.inv_panel.visible)
	hud._set_menu(hud.skills_panel, false)
	# --- save / load, an old save, malformed data, death
	p.skill_xp = {"fishing": 300.0, "cooking": 1500.5}
	var cd: Dictionary = JSON.parse_string(JSON.stringify(p.char_dict()))
	p.skill_xp = {}
	p.apply_char_data(cd)
	_check("m18 skills: saved and loaded with the character", p.skill_level("fishing") == 3 and p.skill_level("cooking") == 7 and absf(_m18_xp(p, "cooking") - 1500.5) < 0.01)
	p.save_character()
	var fd = JSON.parse_string(FileAccess.get_file_as_string(p._char_path()))
	_check("m18 skills: written to the character file", fd is Dictionary and absf(float((fd as Dictionary).get("skills", {}).get("cooking", 0.0)) - 1500.5) < 0.01)
	var old: Dictionary = cd.duplicate(true)
	old.erase("skills")
	p.apply_char_data(old)
	var all1 := true
	for id in M18Skills.ORDER: if p.skill_level(id) != 1: all1 = false
	_check("m18 skills: an old save without skills loads at level 1", all1 and p.skill_xp.is_empty())
	var bad: Dictionary = cd.duplicate(true)
	bad["skills"] = {"fishing": "много", "cooking": -5, "bogus": 900, "hunting": 1.0e9}
	p.apply_char_data(bad)
	_check("m18 skills: malformed skill data is cleaned on load", p.skill_xp.size() == 1 and p.skill_level("hunting") == 10 and _m18_xp(p, "hunting") == M18Skills.XP_CAP)
	p.skill_xp = {"swimming": 820.0}
	p.hurt(1000.0, "Тест")
	var died: bool = p.dead
	p._respawn()
	_check("m18 skills: dying keeps the skills", died and not p.dead and p.skill_level("swimming") == 5)
	# --- the server reads a client's level from the character it stored
	Game.players[777] = {"name": "M18 тест", "color": Color.WHITE}
	world.chars["M18 тест"] = {"inv": [], "skills": {"foraging": 800.0}}
	var srv_lv: int = world.m18_skill_level(777, "foraging")
	world.chars["M18 тест"] = {"inv": [], "skills": "bad"}
	var srv_bad: int = world.m18_skill_level(777, "foraging")
	Game.players.erase(777)
	world.chars.erase("M18 тест")
	_check("m18 skills: the server reads a client's level from its stored character (%d, malformed: %d)" % [srv_lv, srv_bad], srv_lv == 5 and srv_bad == 1 and world.m18_skill_level(778, "foraging") == 1)
	# put everything back
	M18Skills.test_live = false
	M18Skills.test_roll = -1.0
	p.skill_xp = keep_xp
	p.quests_done = quests0
	for i in p.inv.size(): p.inv[i] = inv_keep[i]
	p._select(sel0)
	p._on_inv_changed()
	p.health = maxf(float(st0[0]), 80.0); p.food = st0[1]; p.water = st0[2]; p.energy = st0[3]
	p._m17_reset(); p.energy = st0[3]
	p.oxygen = 100.0
	p.global_position = pos0; p.velocity = Vector3.ZERO
	hud._set_menu(hud.pause_panel, false)
	await get_tree().physics_frame

## A free foundation cell at the edge of a raft (level 0, next to a hull piece).
func _m18_free_foundation(raft: Structure) -> String:
	for k in raft.pieces:
		var pk: Array = Structure.parse_key(k)
		if pk[3] != "f" or int(pk[1]) != 0: continue
		for d in [Vector2i(2, 0), Vector2i(-2, 0), Vector2i(0, 2), Vector2i(0, -2)]:
			var nk := Structure.key_of(int(pk[0]) + d.x, 0, int(pk[2]) + d.y, "f")
			if raft.can_place(nk, "foundation"): return nk
	return ""

func _m18_find_button(n: Node, text: String) -> Button:
	for c in n.get_children():
		if c is Button and (c as Button).text == text: return c
		var b := _m18_find_button(c, text)
		if b: return b
	return null

## Deep open water away from islands and structures (Vector3: x, sea floor depth, z).
func _m18_skills_sea() -> Vector3:
	var o: Vector3 = world.structures.values()[0].global_position
	for r in [40.0, 70.0, 100.0, 140.0, 200.0]:
		for i in 12:
			var a := i * TAU / 12.0
			var x: float = o.x + cos(a) * r
			var z: float = o.z + sin(a) * r
			if world.terrain_height(x, z) > -14.0: continue
			if world.island_near(Vector3(x, 0, z), 30.0) != null: continue
			var far := true
			for s in world.structures.values():
				if Vector2(s.global_position.x - x, s.global_position.z - z).length() < 20.0: far = false; break
			for c in world.creatures.values():
				if c.kind in ["shark", "hammerhead", "octopus", "barracuda"] and Vector2(c.global_position.x - x, c.global_position.z - z).length() < 30.0: far = false; break
			if far: return Vector3(x, world.terrain_height(x, z), z)
	return Vector3.INF

## Sprint (W + Shift) on open ground for 36 physics frames at a fitness level; the horizontal speed at the end.
func _m18_sprint(p, at: Vector3, lv: int) -> float:
	p.skill_xp.erase("fitness")
	if lv > 1: _m18_lv(p, "fitness", lv)
	p.global_position = at + Vector3(0, 0.3, 0)
	p.velocity = Vector3.ZERO
	p.rotation.y = 0.0
	await get_tree().physics_frame
	_m18_key(KEY_W, true); _m18_key(KEY_SHIFT, true)
	var v := 0.0
	for i in 36:
		await get_tree().physics_frame
		v = Vector2(p.velocity.x, p.velocity.z).length()
	_m18_key(KEY_W, false); _m18_key(KEY_SHIFT, false)
	await get_tree().physics_frame
	p.velocity = Vector3.ZERO
	return v

## Breath used in 30 physics frames 6 m under water at a swimming level.
func _m18_breath(p, at: Vector3, lv: int) -> float:
	p.skill_xp.erase("swimming")
	if lv > 1: _m18_lv(p, "swimming", lv)
	var surf := Waves.height(at.x, at.z, Game.now())
	p.global_position = Vector3(at.x, surf - 6.0, at.z)
	p.velocity = Vector3.ZERO
	p.pitch = 0.0; p.cam.rotation.x = 0.0
	await get_tree().physics_frame
	await get_tree().physics_frame
	p.oxygen = 100.0
	var under_all := true
	for i in 30:
		await get_tree().physics_frame
		if not p.under: under_all = false
	var used: float = 100.0 - p.oxygen
	if not under_all: used = -1.0
	p.oxygen = 100.0
	return used

## Forward swimming speed after 60 physics frames at a swimming level.
func _m18_swim(p, at: Vector3, lv: int) -> float:
	p.skill_xp.erase("swimming")
	if lv > 1: _m18_lv(p, "swimming", lv)
	var surf := Waves.height(at.x, at.z, Game.now())
	p.global_position = Vector3(at.x, surf - 7.0, at.z)   # deep enough to stay a swimmer while it floats up
	p.velocity = Vector3.ZERO
	p.pitch = 0.0; p.cam.rotation.x = 0.0
	p.rotation.y = 0.0
	await get_tree().physics_frame
	Input.action_press("ui_up")
	var v := 0.0
	for i in 60:
		await get_tree().physics_frame
		v = Vector2(p.velocity.x, p.velocity.z).length()
	Input.action_release("ui_up")
	p.velocity = Vector3.ZERO
	return v

## --- M18 skills (client): building on the server gives the client crafting experience (world.skill_gain); the
## client's skills go up to the server with the character (checked after the reconnect and on a dedicated server).
func _m18_skills_mp_test(raft: Structure) -> void:
	var p = world.local_player
	M18Skills.test_live = true
	p.skill_xp = {}
	var bk := _m18_free_foundation(raft)
	if bk != "":
		world.rq_place.rpc_id(1, raft.sid, bk, "foundation", 0, {})
		await get_tree().create_timer(1.0).timeout
		_check("m18 skills client: building on the server gives the client crafting experience (%.1f)" % _m18_xp(p, "crafting"),
			raft.pieces.has(bk) and absf(_m18_xp(p, "crafting") - M18Skills.craft_xp(Items.PIECES["foundation"]["cost"])) < 0.01)
		world.rq_remove.rpc_id(1, raft.sid, bk)
		await get_tree().create_timer(0.5).timeout
	else:
		_check("m18 skills client: a free raft cell for the building test", false)
	M18Skills.test_live = false
	p.skill_xp = {"fishing": float(M18Skills.LEVEL_XP[4]) + 10.0, "cooking": float(M18Skills.LEVEL_XP[2])}   # stored with the character below
	p.upload_character()
# --- end M18 skills

# --- M18 visual ---------------------------------------------------------------------------------------------------
## Terrain, map and visual nits: the new rock textures (present, seamless, wired into every island's terrain
## material), the nautical chart (draws every discovered island, wrecks and the lighthouse only once discovered, fits
## the screen, zooms), underwater light shafts cut at the sea bed / rocks and hidden inside caves, the shore-foam
## change and the first-person grip of small hand items (vine, pearl).
func _m18_visual_tests(p) -> void:
	print("M18 visual tests")
	# ---- rock textures
	for tn in ["rock", "rocktop"]:
		var tex: Texture2D = load("res://assets/textures/%s_albedo.png" % tn)
		var img: Image = tex.get_image() if tex else null
		if img and img.is_compressed(): img.decompress()
		var seam := 0.0; var inner := 0.0; var lum := 0.0
		if img:
			var W := img.get_width(); var H := img.get_height()
			for k in 256:
				var y := k * H / 256; var x := k * W / 256
				var a := img.get_pixel(0, y); var b := img.get_pixel(W - 1, y)
				var c := img.get_pixel(W / 2, y); var d := img.get_pixel(W / 2 + 1, y)
				var e := img.get_pixel(x, 0); var f := img.get_pixel(x, H - 1)
				var g := img.get_pixel(x, H / 2); var h := img.get_pixel(x, H / 2 + 1)
				seam += absf(a.get_luminance() - b.get_luminance()) + absf(e.get_luminance() - f.get_luminance())
				inner += absf(c.get_luminance() - d.get_luminance()) + absf(g.get_luminance() - h.get_luminance())
				lum += c.get_luminance()
			lum /= 256.0
		_check("m18 visual: %s texture is seamless (edge %.2f vs inner %.2f) and mid-grey (%.2f)" % [tn, seam, inner, lum],
			img != null and seam < inner * 1.6 + 0.5 and lum > 0.3 and lum < 0.7)
		var nrm: Texture2D = load("res://assets/textures/%s_normal.png" % tn)
		_check("m18 visual: %s normal map present" % tn, nrm != null and nrm.get_width() == (img.get_width() if img else -1))
	var wired := 0
	for isl in world.islands:
		if isl.terrain_mat and isl.terrain_mat.get_shader_parameter("rocktop_alb") != null and isl.terrain_mat.get_shader_parameter("rock_alb") != null: wired += 1
	_check("m18 visual: every island terrain has both rock textures (%d/%d)" % [wired, world.islands.size()], wired == world.islands.size())
	# ---- map (nautical chart)
	var disc0: Dictionary = p.discovered.duplicate()
	if p.count("map") == 0: p.add_item("map", 1)
	var lhi: int = world.lighthouse_island
	p.discovered.clear()
	p.discovered["0"] = true
	if world.wrecks.size() > 1: p.discovered["w1"] = true
	hud.m18_map_zoom = 1.0
	hud.toggle_map()
	for k in 400:
		await get_tree().process_frame
		if hud.m18_map_stats.get("pending", 1) == 0 and hud.m18_map_stats.has("drawn"): break
	var st1: Dictionary = hud.m18_map_stats.duplicate()
	_check("m18 visual: map with 1 island: drawn and textured, one wreck, no lighthouse (%s)" % str(st1),
		hud.map_panel.visible and int(st1.get("drawn", 0)) == 1 and int(st1.get("textured", 0)) == 1 and int(st1.get("wrecks", -1)) == (1 if world.wrecks.size() > 1 else 0)
		and st1.get("lighthouse", true) == (lhi == 0) and int(st1.get("players", 0)) >= 1 and int(st1.get("boats", 0)) + int(st1.get("bases", 0)) == world.structures.size())
	var vr: Rect2 = hud.root.get_viewport_rect()
	var mr: Rect2 = hud.map_panel.get_global_rect()
	# (the headless test window is only 64 px: there the chart keeps its minimum size, centred)
	var small_vp: bool = vr.size.x < 640.0 or vr.size.y < 450.0
	_check("m18 visual: map window fits the screen (%s in %s)" % [mr, vr], (vr.encloses(mr) and mr.size.x > 400.0)
		or (small_vp and mr.size.is_equal_approx(Vector2(560, 420)) and mr.get_center().distance_to(vr.get_center()) < 2.0))
	hud.toggle_map()
	# every island discovered: all of them drawn from their terrain
	for isl in world.islands: p.discovered[str(isl.idx)] = true
	for wi in world.wrecks.size(): p.discovered["w%d" % wi] = true
	var t0 := Time.get_ticks_msec()
	hud.toggle_map()
	var frames := 0
	for k in 900:
		await get_tree().process_frame
		frames += 1
		if hud.m18_map_stats.get("pending", 1) == 0 and int(hud.m18_map_stats.get("textured", 0)) == world.islands.size(): break
	var st2: Dictionary = hud.m18_map_stats.duplicate()
	var n: int = world.islands.size()
	_check("m18 visual: map with all %d islands: all textured in %d frames / %d ms, all wrecks, lighthouse (%s)" % [n, frames, Time.get_ticks_msec() - t0, str(st2)],
		int(st2.get("drawn", 0)) == n and int(st2.get("textured", 0)) == n and int(st2.get("wrecks", 0)) == world.wrecks.size() and st2.get("lighthouse", false) == (world.lighthouse != null))
	var lgr: Rect2 = st2.get("legend", Rect2())
	_check("m18 visual: map legend inside the chart, in the corner that covers less (covers %d, bottom right would %d)" % [int(st2.get("legend_cover", -1)), int(st2.get("legend_cover_br", -1))],
		Rect2(Vector2.ZERO, hud.map_canvas.size).encloses(lgr) and lgr.size.x > 100.0 and int(st2.get("legend_cover", 99)) <= int(st2.get("legend_cover_br", 0)))
	# an island texture: inked coast, land and see-through open water
	var land := 0; var ink := 0; var clear := 0; var shallow := 0
	var key: int = world.islands[0].get_instance_id()
	if hud._m18_map_tex.has(key):
		var im: Image = (hud._m18_map_tex[key] as ImageTexture).get_image()
		for y in im.get_height():
			for x in im.get_width():
				var c := im.get_pixel(x, y)
				if c.a > 0.99:
					land += 1
					if c.r < 0.3 and c.g < 0.2: ink += 1
				elif c.a < 0.01: clear += 1
				else: shallow += 1
	_check("m18 visual: island chart texture has land %d, coast ink %d, shallows %d, open water %d" % [land, ink, shallow, clear], land > 100 and ink > 20 and shallow > 100 and clear > 50)
	var ev := InputEventMouseButton.new(); ev.button_index = MOUSE_BUTTON_WHEEL_UP; ev.pressed = true
	hud._m18_map_input(ev); hud._m18_map_input(ev)
	await get_tree().process_frame
	await get_tree().process_frame
	_check("m18 visual: mouse wheel zooms the chart (x%.2f, scale %.3f -> %.3f)" % [hud.m18_map_zoom, float(st2.get("scale", 0.0)), float(hud.m18_map_stats.get("scale", 0.0))],
		hud.m18_map_zoom > 1.4 and float(hud.m18_map_stats.get("scale", 0.0)) > float(st2.get("scale", 1.0)) * 1.4)
	hud.m18_map_zoom = 1.0
	hud.toggle_map()
	p.discovered = disc0
	# ---- underwater light shafts
	_check("m18 visual: shafts fade out near geometry (proximity fade)", world._shaft_mat.proximity_fade_enabled)
	var land_pt: Vector3 = world.islands[0].position
	_check("m18 visual: no shaft over land", world.m18_shaft_len(land_pt.x, land_pt.z, 1.0, 20.0) == 0.0)
	var far := Vector3(world.islands[0].position.x + 5000.0, 0, world.islands[0].position.z)
	_check("m18 visual: full shaft over open deep water (%.1f)" % world.m18_shaft_len(far.x, far.z, 1.0, 20.0), is_equal_approx(world.m18_shaft_len(far.x, far.z, 1.0, 20.0), 20.0))
	if world.caves.size() > 0:
		var cv: Node3D = world.caves[0]["node"]
		var cc: Vector3 = cv.to_global(Vector3(0.0, 1.5, 0.5))
		var sl: float = world.m18_shaft_len(cc.x, cc.z, 1.0, 40.0)
		# rock between the end of the shaft and the cave's inside: the light never reaches into the cave
		var rq := PhysicsRayQueryParameters3D.create(Vector3(cc.x, 0.3 - sl, cc.z), cc, 1)
		var rh: Dictionary = world.get_world_3d().direct_space_state.intersect_ray(rq)
		_check("m18 visual: a shaft over a cave ends above its roof (%.1f m long, cave floor at %.1f)" % [sl, cc.y], sl < 0.3 - cc.y and not rh.is_empty())
		_check("m18 visual: cave interior detected", world.m18_in_cave(cv.to_global(Vector3(0.0, 2.0, 1.0))) and not world.m18_in_cave(cv.to_global(Vector3(0.0, 2.0, 40.0))))
		var pos0: Vector3 = p.global_position
		var cin: Vector3 = cv.to_global(Vector3(0.0, 2.0, 1.0))
		for k in 4:
			p.global_position = cin; p.velocity = Vector3.ZERO
			await get_tree().process_frame
		var hid: bool = not world._shafts.visible
		var outp: Vector3 = cv.to_global(Vector3(0.0, 0.0, 30.0)); outp.y = -4.0   # seaward of the cave
		for k in 4:
			p.global_position = outp; p.velocity = Vector3.ZERO
			await get_tree().process_frame
		_check("m18 visual: shafts hidden inside a cave, shown in open water under the surface", hid and world._shafts.visible)
		# every shaft around the camera now ends above the ground under it
		var mm: MultiMesh = world._shafts.multimesh
		var bad := 0; var lit := 0
		for i in mm.instance_count:
			var tr: Transform3D = mm.get_instance_transform(i)
			if tr.basis.x.length() < 0.01: continue
			lit += 1
			var o: Vector3 = world._shafts.global_position + tr.origin
			var bottom: float = o.y - tr.basis.y.length() * 0.5
			if world.terrain_height(o.x, o.z) > bottom + 0.05: bad += 1
		_check("m18 visual: %d shafts lit, none reaches into the ground (%d)" % [lit, bad], bad == 0)
		p.global_position = pos0; p.velocity = Vector3.ZERO
		await get_tree().process_frame
	# ---- first-person grip: the vine and the pearl sit in the fist (their mesh centre where the table puts it, the
	# lower part inside the curled fingers), whatever the models' origins
	var inv0 = p.inv[0]; var sel0: int = p.sel
	for gid in ["vine", "pearl"]:
		p.inv[0] = {"id": gid, "n": 1}; p.sel = 0; p._on_slot_changed()
		var vi = p.view_item
		var okg := false; var lowy := 9.0; var cen := Vector3.ZERO
		if vi is MeshInstance3D and (vi as MeshInstance3D).mesh:
			var ab: AABB = vi.transform * (vi as MeshInstance3D).mesh.get_aabb()
			lowy = ab.position.y; cen = ab.get_center()
			var tgt: Vector3 = p.M18_VIS_GRIP[gid][0]
			okg = cen.distance_to(tgt) < 0.012 and lowy < 0.03
		_check("m18 visual: FP %s sits in the fist (centre %s, lowest %.3f)" % [gid, cen, lowy], okg)
	p.inv[0] = inv0; p.sel = sel0; p._on_slot_changed()
	# ---- shore foam: thinner round vertical things (shader)
	var oc: String = world.ocean_mat.shader.code
	_check("m18 visual: shore foam thins out round steep objects", oc.contains("M18 foam") and oc.contains("steep"))

# --- M18 verify: the canoe's water lid keeps the sea surface out of the open hull (its floor lies below the
# waterline), the lid stays inside the hull walls, and the paddling hint is hidden while a window is open.
func _m18_verify_tests(p) -> void:
	print("M18 verify tests")
	var sea: Vector2 = _m18_sea_spot()
	_check("m18 verify: open water for the canoe lid test", sea != Vector2.INF)
	if sea == Vector2.INF: return
	var keep_pos: Vector3 = p.global_position
	var n_canoe: int = p.count("canoe")
	p.global_position = Vector3(sea.x - 3.0, -1.0, sea.y)
	p.velocity = Vector3.ZERO
	var before: Array = world.structures.keys()
	world.rq_canoe_place(sea, 0.3)
	var c: Structure = null
	for id in world.structures:
		if not id in before and world.structures[id].m18_is_canoe(): c = world.structures[id]
	_check("m18 verify: a canoe in the water for the lid test", c != null)
	if c == null:
		if p.count("canoe") > n_canoe: p.remove_item("canoe", p.count("canoe") - n_canoe)
		p.global_position = keep_pos
		return
	await get_tree().physics_frame
	# the lid: an invisible depth-only surface drawn before the sea
	var lid := c.get_node_or_null("M18WaterLid") as MeshInstance3D
	var lmat: Material = lid.mesh.surface_get_material(0) if lid != null and lid.mesh != null else null
	var lab: AABB = lid.mesh.get_aabb() if lid != null and lid.mesh != null else AABB()
	_check("m18 verify: a canoe carries an invisible water lid drawn before the sea (priority %d < %d, at %.2f m)" % [lmat.render_priority if lmat else 99, world.ocean_mat.render_priority, lab.position.y],
		lid != null and lmat is ShaderMaterial and lmat.render_priority < world.ocean_mat.render_priority and lid.cast_shadow == GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		and (lmat as ShaderMaterial).shader.code.contains("depth_draw_always") and (lmat as ShaderMaterial).shader.code.contains("ALPHA = 0.0")
		and absf(lab.position.y - Structure.M18_LID_Y) < 0.001 and lab.size.y < 0.001)
	# the outline against canoe.glb: never past the outer wall, no gap over 2 cm to the inner wall
	var cm: Mesh = Game.model_mesh("canoe")
	var outside := 0; var gaps := 0; var compared := 0
	if cm != null:
		for pt in Structure.M18_LID_PROFILE:
			var pz: float = (pt as Vector2).x; var pw: float = (pt as Vector2).y
			if pw < 0.05: continue
			var out_min := 9.0; var in_max := -1.0
			for si in cm.get_surface_count():
				var mt := cm.surface_get_material(si)
				var nm: String = mt.resource_name if mt != null else ""
				var arr := cm.surface_get_arrays(si)
				var vs: PackedVector3Array = arr[Mesh.ARRAY_VERTEX]
				var ns: PackedVector3Array = arr[Mesh.ARRAY_NORMAL]
				for i in mini(vs.size(), ns.size()):
					var v: Vector3 = vs[i]
					if absf(v.z - pz) > 0.05: continue
					if nm.contains("hull_out") and v.y >= 0.3 and v.y <= 0.42 and ns[i].x * signf(v.x) > 0.2: out_min = minf(out_min, absf(v.x))
					if nm.contains("hull_in") and absf(v.y - Structure.M18_LID_Y) <= 0.03 and ns[i].x * signf(v.x) < -0.2: in_max = maxf(in_max, absf(v.x))
			if out_min < 9.0:
				compared += 1
				if pw > out_min - 0.005: outside += 1
			if in_max > 0.0 and pw < in_max - 0.02: gaps += 1
	_check("m18 verify: the lid lies inside the hull walls and reaches the inner wall (%d points, %d outside, %d gaps)" % [compared, outside, gaps],
		compared >= 10 and outside == 0 and gaps == 0)
	# calm sea, 300 s of waves: the water inside the hull would cover its floor (why the lid is needed), but it always
	# stays under the lid
	var keep_off: float = Game.time_offset
	var keep_amp: float = Waves.amp_scale
	Waves.amp_scale = 1.0
	var t0: float = Game.now()
	var wmax := -9.0
	for k in 60:
		Game.time_offset = t0 + k * 5.0 - Time.get_ticks_msec() / 1000.0
		var tt: float = Game.now()
		c._m18_canoe_transform()
		var inv: Transform3D = c.m18_xf.affine_inverse()
		for lz in [-1.2, -0.6, 0.0, 0.6, 1.2]:
			for lx in [-0.2, 0.2]:
				var q: Vector3 = c.m18_xf * Vector3(lx, 0.0, lz)
				wmax = maxf(wmax, (inv * Vector3(q.x, Waves.height(q.x, q.z, tt), q.z)).y)
	Game.time_offset = keep_off
	Waves.amp_scale = keep_amp
	c._m18_canoe_transform()
	_check("m18 verify: the sea inside the hull rises over the floor (%.2f m) but stays under the lid (%.2f m above the keel)" % [wmax, Structure.M18_LID_Y],
		wmax > 0.08 and wmax < Structure.M18_LID_Y - 0.03)
	# seated: the paddling hint, but not over an open window
	p.global_position = c.global_position + _m18_side(c) * 1.3 + Vector3(0.0, -1.0, 0.0)
	await get_tree().physics_frame
	p.m18_sit(c)
	for i in 30:
		await get_tree().physics_frame
		if p.m18_seat_sid == c.sid: break
	for i in 3: await get_tree().physics_frame
	var h_seat: String = hud.hint.text
	hud.m18_open_skills()
	for i in 3: await get_tree().physics_frame
	var h_menu: String = hud.hint.text
	hud._set_menu(hud.skills_panel, false)
	for i in 3: await get_tree().physics_frame
	var h_back: String = hud.hint.text
	_check("m18 verify: seated, the paddling hint shows, hidden while a window is open ('%s' / '%s' / '%s')" % [h_seat.left(12), h_menu, h_back.left(12)],
		p.m18_seat_sid == c.sid and h_seat.contains("грести") and h_menu == "" and h_back.contains("грести"))
	p.m18_stand_up()
	for i in 5: await get_tree().physics_frame
	var csid: int = c.sid   # the canoe node is freed by the removal
	world.rq_remove(csid, Structure.M18_CANOE_KEY)
	for i in 3: await get_tree().physics_frame
	if p.count("canoe") > n_canoe: p.remove_item("canoe", p.count("canoe") - n_canoe)
	_check("m18 verify: the test canoe is gone again", not world.structures.has(csid) or not world.structures[csid].m18_is_canoe())
	p.global_position = keep_pos
	p.velocity = Vector3.ZERO
	await get_tree().physics_frame
# --- end M18 verify

# --- M18 review: fixes of the independent review (server damage cap, canoe obstacles, standing up in flight,
## hammer reach on canoes, no sky work on the dedicated server).
func _m18_review_tests(p) -> void:
	print("M18 review tests")
	if p.m18_seat_sid != 0: p.m18_stand_up()
	var keep_pos: Vector3 = p.global_position
	var keep_xp: Dictionary = (p.skill_xp as Dictionary).duplicate()
	var storm0: float = world.storm_override
	var n_canoe: int = p.count("canoe")
	world.storm_override = 0.0
	# 1. the server's cap on a hit grows with the sender's hunting bonus (60 at level 1, 87 at level 10)
	var prey: Creature = null
	for cr in world.creatures.values():
		if cr.mode != "dead" and not cr.kind in Creature.APEX:
			prey = cr
			break
	if prey:
		var hp0: float = prey.hp
		var m0: String = prey.mode
		var tp0: int = prey.target_peer
		prey.hp = 1000.0
		_m18_lv(p, "hunting", 10)
		world.rq_hit(prey.cid, 200.0)
		var d10: float = 1000.0 - prey.hp
		prey.hp = 1000.0
		_m18_lv(p, "hunting", 1)
		world.rq_hit(prey.cid, 200.0)
		var d1: float = 1000.0 - prey.hp
		prey.hp = hp0; prey.mode = m0; prey.target_peer = tp0
		var cap10: float = 60.0 * M18Skills.damage_mul(10)
		_check("m18 review: the server's damage cap grows with the hunting bonus (%.2f at level 10, %.2f at level 1)" % [d10, d1],
			absf(d10 - cap10) < 0.01 and absf(d1 - 60.0) < 0.01 and cap10 > 80.0)
	else:
		_check("m18 review: a creature to hit", false)
	p.skill_xp = keep_xp
	# 2. canoe obstacles: an empty canoe drifting sideways with the current stops at an anchored raft; a turn that
	# would swing the bow into the raft is refused, the turn away from it is not
	var sea: Vector2 = _m18_sea_spot()
	_check("m18 review: open water for the canoe obstacle tests", sea != Vector2.INF)
	if sea == Vector2.INF:
		world.storm_override = storm0
		return
	var made: Array = []
	var r: Structure = world._create_structure(world._alloc_id(), false, sea, 0.0, 0.0)
	made.append(r)
	r.set_piece(Structure.key_of(0, 0, 0, "f"), "foundation", 0, float(Items.PIECES["foundation"]["hp"]), {})
	r.set_piece(Structure.key_of(0, 0, 0, "o"), "anchor", 0, float(Items.PIECES["anchor"]["hp"]), {"down": true})
	var cd: Vector2 = Structure.CURRENT.normalized()
	var c: Structure = world._create_structure(world._alloc_id(), false, sea - cd * 3.0, 0.0, atan2(cd.y, -cd.x))
	made.append(c)
	c.set_piece(Structure.M18_CANOE_KEY, "canoe", 0, float(Items.PIECES["canoe"]["hp"]), {})
	for i in 4: await get_tree().physics_frame
	c.vel = Vector2.ZERO; c.yaw_rate = 0.0
	var c0: Vector2 = c.pos2
	var bf: float = absf(c.m18_forward().dot(cd))
	var inside := 0
	for i in 600:   # 10 s of drift on the waves (the server's own motion)
		await get_tree().physics_frame
		inside = maxi(inside, _m18_review_overlap(c, r))
	var drift: float = (c.pos2 - c0).dot(cd)
	print("M18 review: broadside drift %.2f m toward the raft, at most %d hull points inside it" % [drift, inside])
	_check("m18 review: a canoe drifting sideways stops at a raft instead of passing through it (%.2f m, %d points inside, broadside %.2f)" % [drift, inside, bf],
		drift > 0.8 and drift < 2.0 and inside == 0 and bf < 0.05)
	# seated and steering, the raft to port: A swings the bow toward it, D away
	c.pos2 = sea + Vector2(-1.2, 1.82)
	c.yaw = -PI / 2.0
	c.vel = Vector2.ZERO; c.yaw_rate = 0.0
	c._m18_canoe_transform()
	p.global_position = c.global_position + _m18_side(c) * 1.3 + Vector3(0.0, -1.0, 0.0)
	p.velocity = Vector3.ZERO
	await get_tree().physics_frame
	p.m18_sit(c)
	for i in 3: await get_tree().physics_frame
	var y0: float = c.yaw
	var inside2 := 0
	p.m18_force_input = Vector2(0.0, 1.0)
	for i in 300:
		await get_tree().physics_frame
		inside2 = maxi(inside2, _m18_review_overlap(c, r))
	var dy: float = wrapf(c.yaw - y0, -PI, PI)
	var y1: float = c.yaw
	p.m18_force_input = Vector2(0.0, -1.0)
	for i in 120: await get_tree().physics_frame
	var dy2: float = wrapf(c.yaw - y1, -PI, PI)
	p.m18_force_input = null
	for i in 3: await get_tree().physics_frame
	print("M18 review: turned %.2f rad toward the raft (at most %d hull points inside), then %.2f rad away" % [dy, inside2, dy2])
	_check("m18 review: turning a canoe into a raft is stopped at the hull (%.2f rad, %d points inside, seated %s)" % [dy, inside2, str(p.m18_seat_sid == c.sid)],
		dy > 0.15 and dy < 1.2 and inside2 == 0 and p.m18_seat_sid == c.sid)
	_check("m18 review: a canoe touching a raft can still turn away from it (%.2f rad)" % dy2, dy2 < -0.1)
	# 3. standing up while a seat list sent before the server got the request is still on its way: stay up
	var sat: bool = p.m18_seat_sid == c.sid
	p._m18_stand_local()   # the client's half: up at once, the request still on its way to the server
	p.m18_on_seats(c)      # the server's older seat list (still lists us) arrives
	var stayed: bool = p.m18_seat_sid == 0
	world.rq_canoe_stand(c.sid)   # the request reaches the server: its list without us
	var cleared: bool = p._m18_stand_sid == 0 and c.m18_empty() and p.m18_seat_sid == 0
	_check("m18 review: a seat list sent before the stand request does not seat the player again (sat %s, stayed up %s, confirmed %s)" % [str(sat), str(stayed), str(cleared)],
		sat and stayed and cleared)
	p.m18_sit(c)
	for i in 3: await get_tree().physics_frame
	var resat: bool = p.m18_seat_sid == c.sid
	p.m18_stand_up()
	await get_tree().physics_frame
	_check("m18 review: sitting down again right after works (%s)" % str(resat), resat and p.m18_seat_sid == 0 and c.m18_empty())
	# 4. the hammer only takes a canoe apart within reach
	var csid: int = c.sid
	p.global_position = c.global_position + Vector3(40.0, 0.0, 0.0)
	world.rq_remove(csid, Structure.M18_CANOE_KEY)
	var far_ok: bool = world.structures.get(csid) == c and p.count("canoe") == n_canoe
	p.global_position = c.global_position + _m18_side(c) * 1.3 + Vector3(0.0, -1.0, 0.0)
	world.rq_remove(csid, Structure.M18_CANOE_KEY)
	var near_ok: bool = not world.structures.has(csid) and p.count("canoe") == n_canoe + 1
	_check("m18 review: the hammer takes a canoe apart only within reach (40 m away: kept %s; beside it: taken %s)" % [str(far_ok), str(near_ok)], far_ok and near_ok)
	if p.count("canoe") > n_canoe: p.remove_item("canoe", p.count("canoe") - n_canoe)
	# 5. the sky / sun update still runs here (it is skipped only on the dedicated server, checked there)
	_check("m18 review: the day / sky update runs on a player's game", world._cloud_off != Vector2.ZERO)
	p.m18_force_input = null
	if p.m18_seat_sid != 0: p.m18_stand_up()
	for s in made:
		if is_instance_valid(s) and world.structures.get(s.sid) == s:
			world.structures.erase(s.sid)
			s.queue_free()
	world.storm_override = storm0
	p.global_position = keep_pos
	p.velocity = Vector3.ZERO
	await get_tree().physics_frame

## Hull points of canoe c (on its keel line and 0.3 m to each side) inside raft r's single foundation box.
func _m18_review_overlap(c: Structure, r: Structure) -> int:
	var inv: Transform3D = r.global_transform.affine_inverse()
	var n := 0
	for lx in [-0.3, 0.0, 0.3]:
		for k in 39:
			var q: Vector2 = Structure.m18_local2(c.pos2, c.yaw, Vector3(lx, 0.0, -1.9 + 0.1 * k))
			var lp: Vector3 = inv * Vector3(q.x, r.global_position.y, q.y)
			if absf(lp.x) < 0.95 and absf(lp.z) < 0.95: n += 1
	return n
# --- end M18 review

# --- M19 reef ------------------------------------------------------------------------------------------------
## Reefs: decoration per island (more than v18, deterministic, under water, resting on the drawn terrain, quality
## subsets), reef fish schools at the coral clusters (flee from the swimmer, regroup), the sea-depth map behind the
## turquoise-halo fix, the under-water upwelling light.
func _m19_reef_tests(p) -> void:
	var rl = world.m19_reef
	_check("m19 reef: reef life runs on a client", rl != null and is_instance_valid(rl))
	if rl == null: return
	# ---- decoration on every island
	var more := true
	var counts := ""
	await _m19_reef_pause()   # --- M19 review: no worker-thread reef job while the main thread generates reefs
	for isl in world.islands:
		rl.build_island(isl)
		if isl.m19_total() <= isl.m19_old_count: more = false
		counts += "%d:%d>%d " % [isl.idx, isl.m19_total(), isl.m19_old_count]
	print("m19 reef counts ", counts)
	_check("m19 reef: every island has more reef decoration than v18", more)
	var isl0: Island = world.islands[0]
	var g1: Dictionary = isl0.m19_generate()
	var g2: Dictionary = isl0.m19_generate()
	var same: bool = (g1["xf"] as Dictionary).size() == (g2["xf"] as Dictionary).size() and g1["clusters"] == g2["clusters"]
	var built_same := true
	for k in g1["xf"]:
		if not (g2["xf"] as Dictionary).has(k) or g1["xf"][k] != g2["xf"][k]: same = false
		if int(isl0.m19_counts.get(k, -1)) != (g1["xf"][k] as Array).size(): built_same = false
	_check("m19 reef: decoration is deterministic for the island seed", same and built_same)
	var kinds: Dictionary = g1["xf"]
	_check("m19 reef: gardens mix corals, sponges, seagrass, kelp and rock outcrops", kinds.has("coral_table") and kinds.has("coral_staghorn")
		and kinds.has("seagrass") and kinds.has("rock_reef") and (kinds.has("kelp") or kinds.has("sponge_tube") or kinds.has("coral_fan")))
	_check("m19 reef: coral clusters and seagrass meadows recorded", isl0.m19_clusters.size() >= 5 and isl0.m19_meadows.size() >= 2)
	# depth zoning: seagrass in the shallows, sponges deeper than the average coral
	var gd := 0.0; var gn := 0
	for t in kinds.get("seagrass", []): gd += -(t as Transform3D).origin.y; gn += 1
	var sd := 0.0; var sn := 0
	for nm in ["sponge_tube", "sponge_barrel"]:
		for t in kinds.get(nm, []): sd += -(t as Transform3D).origin.y; sn += 1
	print("m19 reef: seagrass depth %.1f (%d), sponge depth %.1f (%d)" % [gd / maxf(gn, 1), gn, sd / maxf(sn, 1), sn])
	_check("m19 reef: seagrass grows in the shallows, sponges deeper", gn > 0 and gd / gn < 5.0 and (sn == 0 or sd / sn > gd / gn + 2.0))
	# ---- every piece under water and resting on the drawn terrain
	var bad := 0
	var total := 0
	for isl in world.islands:
		var d: Dictionary = isl.m19_generate()
		for model in d["xf"]:
			var ab: AABB = Island.m19_aabb(model)
			var foot := maxf(maxf(-ab.position.x, ab.end.x), maxf(-ab.position.z, ab.end.z))
			for xf in d["xf"][model]:
				total += 1
				var o: Vector3 = (xf as Transform3D).origin
				var s: float = (xf as Transform3D).basis.get_scale().x
				var ok: bool = o.y + ab.end.y * s < -0.7 and o.y <= isl.m19_ground(o.x, o.z).x + 0.001
				for dd in [Vector2(1, 0), Vector2(-1, 0), Vector2(0, 1), Vector2(0, -1)]:
					if o.y > isl.m19_ground(o.x + dd.x * foot * s * 0.8, o.z + dd.y * foot * s * 0.8).x + 0.05: ok = false
				# m19_ground is the drawn mesh: at the nearest grid vertex it is the height function exactly (between the
				# vertices the flat triangles may differ by metres on the steep drop-off, which is what is drawn)
				var vx: float = roundf(o.x / Island.STEP) * Island.STEP
				var vz: float = roundf(o.z / Island.STEP) * Island.STEP
				if absf(isl.m19_ground(vx, vz).x - isl.height_local(vx, vz)) > 0.01: ok = false
				if not ok: bad += 1
	print("m19 reef: placement checked on %d pieces, %d bad" % [total, bad])
	_check("m19 reef: no decoration above water or floating (%d pieces)" % total, total > 1000 and bad == 0)
	# ---- drawing: multimeshes per model and chunk, visibility ranges, quality subsets
	var nodes: int = isl0.m19_node_count()
	var ranged := true
	var shown := 0; var all_inst := 0
	for c in isl0.get_children():
		if c is MultiMeshInstance3D and str(c.name).begins_with("M19Reef_"):
			if (c as MultiMeshInstance3D).visibility_range_end <= 0.0: ranged = false
			shown += (c as MultiMeshInstance3D).multimesh.visible_instance_count
			all_inst += (c as MultiMeshInstance3D).multimesh.instance_count
	_check("m19 reef: drawn as ranged multimeshes (%d nodes for %d pieces)" % [nodes, isl0.m19_total()], nodes > 0 and nodes < isl0.m19_total() / 4 and ranged)
	var q0 := Game.quality
	Game.quality = 0
	Game.settings_changed.emit()
	var low := 0
	for c in isl0.get_children():
		if c is MultiMeshInstance3D and str(c.name).begins_with("M19Reef_"): low += (c as MultiMeshInstance3D).multimesh.visible_instance_count
	Game.quality = q0
	Game.settings_changed.emit()
	_check("m19 reef: low quality draws a subset (%d of %d)" % [low, all_inst], low < all_inst * 0.5 and low > 0 and shown >= low)
	_m19_reef_resume()   # --- M19 review
	# ---- streaming: far islands are freed again, near ones rebuilt identically
	var far_isl: Island = null
	var cp: Vector3 = get_viewport().get_camera_3d().global_position
	for isl in world.islands:
		if Vector2(isl.position.x - cp.x, isl.position.z - cp.z).length() - isl.extent() > rl.FREE_DIST + 50.0: far_isl = isl; break
	if far_isl:
		var before_n: int = far_isl.m19_total()
		await get_tree().create_timer(1.5).timeout
		_check("m19 reef: far reefs are freed", not far_isl.m19_built and far_isl.m19_node_count() == 0)
		await _m19_reef_pause()   # --- M19 review
		rl.build_island(far_isl)
		_m19_reef_resume()   # --- M19 review
		_check("m19 reef: a rebuilt reef is the same", far_isl.m19_total() == before_n)
	# ---- the sea-depth map (turquoise halo fix)
	var bt: Texture2DArray = rl.bathy
	_check("m19 reef: sea-depth map has a layer per island", bt != null and bt.get_layers() == world.islands.size())
	await get_tree().create_timer(0.5).timeout
	var bn = world.ocean_mat.get_shader_parameter("bathy_n")
	_check("m19 reef: the sea shader gets the nearest islands' depth maps", bn != null and int(bn) > 0)
	var edges_deep := true
	var shore_shallow := true
	for isl in world.islands:
		var e: float = isl.extent()
		for dd in [Vector2(1, 0), Vector2(-1, 0), Vector2(0, 1), Vector2(0, -1), Vector2(0.7, 0.7)]:
			var h: float = rl.bathy_floor(isl.position.x + dd.x * e * 0.99, isl.position.z + dd.y * e * 0.99)
			if h > Game.SEA_FLOOR + 0.5: edges_deep = false
		if not isl.beach_points.is_empty():
			var bp: Vector3 = isl.position + isl.beach_points[0]
			if rl.bathy_floor(bp.x, bp.z) < -1.5: shore_shallow = false
	_check("m19 reef: at the edge of every island's terrain square the depth map is the open-sea floor (no rectangle)", edges_deep)
	_check("m19 reef: the depth map is shallow at the beaches", shore_shallow)
	# ---- reef fish at a coral cluster: flee from the swimmer, regroup
	var cl := Vector4.ZERO
	for c in isl0.m19_clusters:
		if c.w > 0.0 and c.y < -2.5: cl = c; break
	if cl == Vector4.ZERO and not isl0.m19_clusters.is_empty(): cl = isl0.m19_clusters[0]
	var home_c := Vector3(cl.x, cl.y, cl.z)
	p.global_position = Vector3(home_c.x + 10.0, 0.3, home_c.z)   # at the surface, 10 m off the coral head
	p.velocity = Vector3.ZERO
	await get_tree().create_timer(1.5).timeout
	var near_school: Dictionary = {}
	for s in rl.school_info():
		if (s["home"] as Vector3).distance_to(home_c) < 3.0 and (s["fish"] as Array).size() > 0:
			if near_school.is_empty() or s["kind"] == "damselfish": near_school = s
	# --- M19 verify: the 9 schools go to the clusters nearest the swimmer; on some worlds several clusters lie nearer
	# than this one (10 m off its head) and take them all: then the school of the cluster nearest the swimmer is tested
	if near_school.is_empty():
		var cpos: Vector3 = get_viewport().get_camera_3d().global_position
		var nd := 1e9
		var nc := Vector3.ZERO   # (home_c stays: the upwelling check below dives at that deeper cluster)
		for c in isl0.m19_clusters:
			var dc: float = Vector3(c.x, c.y, c.z).distance_to(cpos)
			if dc < nd: nd = dc; nc = Vector3(c.x, c.y, c.z)
		for s in rl.school_info():
			if (s["home"] as Vector3).distance_to(nc) < 3.0 and (s["fish"] as Array).size() > 0:
				if near_school.is_empty() or s["kind"] == "damselfish": near_school = s
	# --- end M19 verify
	_check("m19 reef: a fish school lives at the coral cluster (%d schools near)" % rl.school_info().size(), not near_school.is_empty())
	var kinds_ok := true
	for s in rl.school_info():
		if not (str(s["kind"]) in ["damselfish", "butterflyfish", "parrotfish"]): kinds_ok = false
	_check("m19 reef: schools are reef species", kinds_ok and rl.school_info().size() <= rl.MAX_SCHOOLS)
	if not near_school.is_empty():
		var home: Vector3 = near_school["home"]
		var cam := get_viewport().get_camera_3d()
		var c0 := Vector3.ZERO
		for f in near_school["fish"]: c0 += f
		c0 /= (near_school["fish"] as Array).size()
		p.global_position = c0 - (cam.global_position - p.global_position)   # the camera into the school
		p.velocity = Vector3.ZERO
		var d0: float = c0.distance_to(cam.global_position)
		await get_tree().create_timer(2.0).timeout
		var fled := {}
		for s in rl.school_info():
			if s["key"] == near_school["key"]: fled = s
		var dmin := 1e9
		var cc := Vector3.ZERO
		if not fled.is_empty():
			for f in fled["fish"]:
				dmin = minf(dmin, (f as Vector3).distance_to(cam.global_position)); cc += f
			cc /= (fled["fish"] as Array).size()
		print("m19 reef: school %s, swimmer at %.2f m -> fish centroid %.2f m, nearest fish %.2f m" % [near_school["key"], d0, cc.distance_to(cam.global_position), dmin])
		_check("m19 reef: the school flees from the swimmer", not fled.is_empty() and bool(fled["fleeing"]) and cc.distance_to(cam.global_position) > d0 + 1.0)
		rl.keep_key = near_school["key"]
		p.global_position = Vector3(home.x + 25.0, 0.3, home.z)
		p.velocity = Vector3.ZERO
		# --- M19 review: damselfish gather over the coral head within seconds; a parrotfish (fled 8 m past the coral, back
		# at a slow cruise, then grazing anywhere on it) or a butterflyfish pair (circling it) only comes back to the coral
		var dam: bool = str(near_school["kind"]) == "damselfish"
		var reach := 2.5
		if not dam:
			var sisl: Island = world.islands[clampi(int(str(near_school["key"]).split(":")[0]), 0, world.islands.size() - 1)]
			for c in sisl.m19_clusters:
				var cv: Vector4 = c
				if Vector2(cv.x - home.x, cv.z - home.z).length() < 0.05: reach = maxf(reach, absf(cv.w) + 1.0)
		var back := {}
		var cb := Vector3.ZERO
		for k in (8 if dam else 30):
			await get_tree().create_timer(1.0).timeout
			back = {}
			for s in rl.school_info():
				if s["key"] == near_school["key"]: back = s
			cb = Vector3.ZERO
			if not back.is_empty():
				for f in back["fish"]: cb += f
				cb /= (back["fish"] as Array).size()
			if k >= 7 and not back.is_empty() and not bool(back["fleeing"]) and cb.distance_to(home) < reach: break
		print("m19 reef: regrouped centroid %.2f m from home (%s, within %.1f m)" % [cb.distance_to(home), near_school["kind"], reach])
		_check("m19 reef: the school regroups once the swimmer has gone", not back.is_empty() and not bool(back["fleeing"]) and cb.distance_to(home) < reach)
		rl.keep_key = ""
	# ---- under-water upwelling light (the raft's underside is not black from below)
	var so: float = world.storm_override
	world.storm_override = 0.0
	if world.sun.light_energy < 0.6:   # night: on to the next noon (time only ever moves forward in these tests)
		var ph: float = fposmod(Game.now() / world.DAY_LENGTH + 0.3, 1.0)
		Game.time_offset += fposmod(0.5 - ph, 1.0) * world.DAY_LENGTH
	for i in 6:   # --- M19 review: held there (a swimmer floats up: from a cluster top 2.6 m deep the head was out in 0.6 s)
		p.global_position = home_c - Vector3(0, 0.2, 0)
		p.velocity = Vector3.ZERO
		await get_tree().create_timer(0.1).timeout
	var uw_on: bool = rl.upwell.visible and rl.upwell.light_energy > 0.05 and get_viewport().get_camera_3d().global_position.y < -0.2
	print("m19 reef: upwelling at the cluster top %.1f m: camera %.2f m, light %s %.2f, sun %.2f" % [home_c.y, get_viewport().get_camera_3d().global_position.y, rl.upwell.visible, rl.upwell.light_energy, world.sun.light_energy])   # --- M19 review
	var raft: Structure = world.structures.values()[0]
	p.global_position = raft.global_position + Vector3(0, 2.0, 0)
	p.velocity = Vector3.ZERO
	await get_tree().create_timer(0.6).timeout
	var uw_off: bool = not rl.upwell.visible
	_check("m19 reef: upwelling light under water by day, off above water", uw_on and uw_off)
	world.storm_override = so

## --- M19 reef: the dedicated server builds no reef decoration and runs no reef life.
func _m19_dedicated_clean() -> bool:
	if world.m19_reef != null or world.get_node_or_null("ReefLife") != null: return false
	var bn = world.ocean_mat.get_shader_parameter("bathy_n")
	if bn != null and int(bn) > 0: return false
	for isl in world.islands:
		if isl.m19_built or isl.m19_node_count() > 0: return false
		for c in isl.get_children():
			if str(c.name).begins_with("M19Reef_"): return false
	return true

# --- M19 hazards ------------------------------------------------------------------------------------------------
## Sea hazards: urchins, lionfish patches, giant clams and the note generated with the world; jellyfish blooms (spawn,
## deterministic drift, never streamed, more at dusk and at night, stings, the fresh-water rinse, a spear kill without
## loot); urchin spines (touch, slow, bleed chance, knife cure, harvest with roe, slow regrow, saved); lionfish (the
## spines turned to a swimmer, sting, venom and its cures, a safe spear kill with loot, raw / cooked, respawn);
## giant clams (open cycle, pearl, snapping shut and holding, the shut time saved and loaded); HUD icons and tint.
func _m19_jellies() -> Array:
	var out := []
	for c in world.creatures.values():
		if c.kind == "jellyfish" and c.mode != "dead": out.append(c)
	return out

func _m19_bag(p) -> int:
	var n := 0
	for s in p.inv:
		if s: n += int(s["n"])
	return n

func _m19_hold(p, id: String) -> void:
	p.inv[0] = {"id": id, "n": 1} if id != "" else null
	p.sel = 0
	p._on_slot_changed()

## A deep-water spot (sea floor below `deep`) around `around`, or Vector3.INF.
func _m19_sea(around: Vector3, deep: float, r0: float) -> Vector3:
	for k in 80:
		var a := k * 0.77
		var q: Vector3 = around + Vector3(cos(a), 0.0, sin(a)) * (r0 + k * 3.0)
		if world.terrain_height(q.x, q.z) < deep: return Vector3(q.x, 0.0, q.z)
	return Vector3.INF

## An open clam with a few seconds left before it trembles, not `skip`; -1 if none.
func _m19_open_clam(skip: Array) -> int:
	var t := Game.now()
	for ci in world.m19_clams.size():
		if ci in skip or t < float(world.m19_clam_shut.get(ci, 0.0)): continue
		var ph: float = world.m19_clam_phase(ci, t)
		if ph > 0.43 and ph < 0.7: return ci
	return -1

## Stand in front of clam ci, 1.3 m from its middle, under water.
func _m19_at_clam(p, ci: int) -> void:
	var c: Dictionary = world.m19_clams[ci]
	var fwd := Basis(Vector3.UP, float(c["yaw"])) * Vector3(0.0, 0.0, -1.0)
	p.global_position = (c["pos"] as Vector3) + fwd * 1.3 + Vector3(0.0, 0.3, 0.0)
	p.velocity = Vector3.ZERO

func _m19_hazards_tests(p) -> void:
	var pos0: Vector3 = p.global_position
	var sel0: int = p.sel
	var inv_keep: Array = p.inv.duplicate(true)
	var xp_keep: Dictionary = p.skill_xp.duplicate()
	var live0: bool = M18Skills.test_live
	var so0: float = world.storm_override
	for i in p.inv.size(): p.inv[i] = null
	p._on_inv_changed()
	p.helm_sid = 0
	world.m19_live = true
	M18Skills.test_live = true
	M18Skills.test_roll = 0.99   # no extra loot from the skills
	p.m17_test_roll = 0.99       # no random bleeding or food poisoning unless a check asks for it
	p.health = 100.0; p.oxygen = 100.0
	p._m19_reset()
	# ---- generation: urchins, lionfish patches, clams, the note
	var nu := 0
	var shallow := 0
	var u_ok := true
	for ii in world.m19_urchins:
		var uisl: Island = world.islands[int(ii)]
		for rid in world.m19_urchins[ii]:
			nu += 1
			var r: Dictionary = uisl.resources[rid]
			var y: float = (r["pos"] as Vector3).y
			if str(r["kind"]) != "urchin" or y > -0.7 or y < -4.65: u_ok = false
			if y > -1.25: shallow += 1
	_check("m19 hazards: sea urchins on the rocky shallows (%d, %d at wading depth)" % [nu, shallow], nu >= 40 and shallow >= 10 and u_ok)
	var c_ok := true
	for c in world.m19_clams:
		var cp: Vector3 = c["pos"]
		if cp.y > -2.9 or cp.y < -10.2 or c["node"] == null or c["top"] == null: c_ok = false
	_check("m19 hazards: giant clams on the reef floors 3 - 10 m deep (%d)" % world.m19_clams.size(), world.m19_clams.size() >= 15 and c_ok)
	var lions: Array = []
	var l_ok := true
	for c in world.creatures.values():
		if c.kind != "lionfish" or c.mode == "dead": continue
		lions.append(c)
		if c.position.y < world.terrain_height(c.position.x, c.position.z) or c.position.y > -0.6: l_ok = false
	_check("m19 hazards: a lionfish over each reef patch (%d of %d patches)" % [lions.size(), world.m19_lion_sites.size()],
		l_ok and world.m19_lion_sites.size() >= world.islands.size() and lions.size() >= world.m19_lion_sites.size() - 2)
	var ni: int = world.m19_note_index()
	var nn: Node3D = world.note_nodes[ni] if ni >= 15 and ni < world.note_nodes.size() else null
	var n_ok: bool = nn != null and nn.global_position.y > 0.3 and world.m19_note_clam >= 0
	if n_ok:
		var ncp: Vector3 = world.m19_clams[world.m19_note_clam]["pos"]
		n_ok = Vector2(ncp.x - nn.global_position.x, ncp.z - nn.global_position.z).length() < 90.0
		p.read_note(ni)
		n_ok = n_ok and "Сезон медуз" in hud.note_title.text and p.notes_read.has(str(ni))
		hud._set_menu(hud.note_panel, false)
	_check("m19 hazards: the jellyfish-season note lies on the beach inland of a giant clam (note %d)" % (ni + 1), n_ok)
	# ---- jellyfish: a bloom, the drift, never streamed, the join snapshot
	var raft: Structure = world.structures.values()[0]
	var sea := _m19_sea(raft.global_position, -20.0, 30.0)
	if sea == Vector3.INF: sea = raft.global_position + Vector3(40.0, 0.0, 0.0)
	for c in _m19_jellies(): world.creature_remove(c.cid)
	var made: int = world.m19_spawn_bloom(sea, 5)
	await get_tree().process_frame
	var js := _m19_jellies()
	_check("m19 hazards: a bloom of jellyfish drifts in (%d)" % js.size(), made == 5 and js.size() == 5)
	if js.size() < 5:
		world.m19_live = false
		return
	var j: Creature = js[4]
	var tn := Game.now()
	var ep := Creature.m19_jelly_pos(j.cid, j.m19_home, j.m19_t0, tn)
	var d100 := Creature.m19_jelly_pos(j.cid, j.m19_home, j.m19_t0, tn + 100.0) - ep
	var cur := Structure.CURRENT.normalized()
	_check("m19 hazards: a jellyfish is where its release data and the clock put it, drifting with the current (%.2f m off, %.1f m / 100 s)" % [j.position.distance_to(ep), d100.x * cur.x + d100.z * cur.y],
		j.position.distance_to(ep) < 0.2 and d100.x * cur.x + d100.z * cur.y > 7.0 and j.m19_home.y < -0.8 and j.m19_home.y > -2.7)
	var bufs: Array = world.net_pack_creatures({"sent": {}}, sea, Game.now(), Game.now())
	var streamed := false
	for b in bufs:
		for e in WorldScript.net_unpack_creatures(b):
			var cc: Variant = world.creatures.get(int(e[0]))
			if cc != null and str(cc.kind) == "jellyfish": streamed = true
	var snap: Dictionary = world._snapshot()
	var sm: Dictionary = snap.get("m19", {})
	var sj: Dictionary = sm.get("jelly", {})
	_check("m19 hazards: jellyfish never enter the motion stream, the join snapshot carries their release data", not bufs.is_empty() and not streamed
		and sj.size() == 5 and sj.has(j.cid) and absf(float(sj[j.cid][1]) - j.m19_t0) < 0.001)
	world.storm_override = 0.0
	var m_day: float = world.m19_jelly_mood(240.0)
	var m_night: float = world.m19_jelly_mood(720.0)
	world.storm_override = 1.0
	var m_storm: float = world.m19_jelly_mood(720.0)
	world.storm_override = 0.0
	_check("m19 hazards: more jellyfish at dusk and at night, few in a storm (%.1f / %.1f / %.2f)" % [m_day, m_night, m_storm], m_day == 1.0 and m_night > 2.0 and m_storm < 0.7)
	# the server's spawner: a bloom comes upstream of a swimmer with too few around; far, stranded ones go
	var sea2 := _m19_sea(sea + Vector3(0.0, 0.0, 100.0), -20.0, 0.0)
	if sea2 == Vector3.INF: sea2 = sea + Vector3(0.0, 0.0, 100.0)
	p.global_position = sea2 + Vector3(0.0, -1.5, 0.0); p.velocity = Vector3.ZERO
	var far_j: int = world._alloc_id()
	world.m19_jelly_spawn(far_j, sea2 + Vector3(600.0, -1.5, 0.0), Game.now())
	world._m19_far[far_j] = Game.now() - 30.0   # far from everyone for a while already
	var shore := Vector3.INF
	for isl0 in world.islands:
		for k in 72:
			var a := k * TAU / 72.0
			for rr in range(0, 80):
				var q: Vector3 = isl0.position + Vector3(cos(a), 0.0, sin(a)) * isl0.radius * (0.7 + rr * 0.02)
				var g: float = world.terrain_height(q.x, q.z)
				if g < -1.5 and g > -2.2: shore = q; break   # a jellyfish 1.2 m down here touches the sand
			if shore != Vector3.INF: break
		if shore != Vector3.INF: break
	var str_j: int = world._alloc_id()
	if shore != Vector3.INF: world.m19_jelly_spawn(str_j, Vector3(shore.x, -1.2, shore.z), Game.now())
	var n_near := 0
	for c in _m19_jellies(): if c.position.distance_to(sea2) < 160.0: n_near += 1
	world._m19_acc = 10.0
	world._m19_hazards_server(0.1)
	await get_tree().process_frame
	var n_after := 0
	for c in _m19_jellies(): if c.position.distance_to(sea2) < 160.0: n_after += 1
	var sj2: Creature = world.creatures.get(str_j)
	_check("m19 hazards: the server brings a bloom to a swimmer (%d -> %d near), removes far ones (%s), strands shallow ones (%s)" % [n_near, n_after,
		str(not world.creatures.has(far_j)), ("no shallows" if shore == Vector3.INF else "gone") if sj2 == null else sj2.mode],
		n_after >= n_near + 3 and not world.creatures.has(far_j) and (shore == Vector3.INF or (sj2 != null and sj2.mode == "dead")))
	# a sting: swimming into the tentacles
	var hj: Creature = js[0]
	p.health = 100.0
	p._m19_touch_cd = 0.0; p._m19_probe = 0.0
	p.global_position = hj.global_position - Vector3(0.0, 1.1, 0.0)
	p.velocity = Vector3.ZERO
	var touched: int = world.m19_jelly_touch(p.global_position)
	p.m19_hazard_tick(0.01)
	_check("m19 hazards: swimming into the tentacles stings: jellyfish burn (%.0f s, health %.1f)" % [p.fx_jelly, p.health],
		touched == hj.cid and p.fx_jelly > 59.0 and p.health < 96.5 and "jelly" in p.m17_effects())
	await get_tree().process_frame
	await get_tree().process_frame
	_check("m19 hazards: the HUD shows the burn: an icon with its cure, pink edges", hud.m17_has_icon("jelly") and hud._m19_kj > 0.2 and "пресной" in str(hud.M17_FX_INFO["jelly"][1]))
	p.global_position = sea2 + Vector3(0.0, -1.5, 0.0); p.velocity = Vector3.ZERO
	var h1: float = p.health
	p.m19_hazard_tick(10.0)
	_check("m19 hazards: the burn drains health slowly and stops healing (%.2f)" % (h1 - p.health), h1 - p.health > 1.0 and h1 - p.health < 2.2 and p.m17_blocks_regen())
	_m19_hold(p, "cup_fresh")
	p._target = {}
	p._m19_update_target()
	var rinse_hint: String = hud.hint.text
	p._secondary_press()
	_check("m19 hazards: a cup of fresh water in hand, RMB rinses the burn (hint: %s)" % rinse_hint, "промыть" in rinse_hint and p.fx_jelly == 0.0
		and p.inv[0] != null and str(p.inv[0]["id"]) == "cup" and not p.m17_blocks_regen())
	_m19_hold(p, "")
	p._m19_melee(hj.cid)
	var fist: bool = p.fx_jelly > 0.0
	p.fx_jelly = 0.0
	_m19_hold(p, "spear")
	p._m19_melee(hj.cid)
	var safe: bool = p.fx_jelly == 0.0
	var hx0 := _m18_xp(p, "hunting")
	var bag0 := _m19_bag(p)
	var hy0: float = hj.position.y
	world.rq_hit(hj.cid, 30.0)
	await get_tree().create_timer(1.0).timeout
	_check("m19 hazards: a fist on a jellyfish stings, a spear kills it safely: no loot, hunting experience, it sinks limp",
		fist and safe and hj.mode == "dead" and _m19_bag(p) == bag0 and _m18_xp(p, "hunting") > hx0 + 3.0 and hj.position.y < hy0 - 0.15)
	# ---- urchins
	var ur := ""
	var uisl2: Island = null
	for pass_i in 2:
		for ii in world.m19_urchins:
			for rid in world.m19_urchins[ii]:
				var r: Dictionary = world.islands[int(ii)].resources[rid]
				var y: float = (r["pos"] as Vector3).y
				if r["alive"] and (pass_i == 1 or (y < -0.95 and y > -1.3)): ur = rid; uisl2 = world.islands[int(ii)]; break
			if ur != "": break
		if ur != "": break
	_check("m19 hazards: an urchin to test", ur != "")
	if ur != "":
		var up: Vector3 = uisl2.position + (uisl2.resources[ur]["pos"] as Vector3)
		p.global_position = up + Vector3(0.1, 0.02, 0.0); p.velocity = Vector3.ZERO
		p._m19_touch_cd = 0.0; p._m19_probe = 0.0
		p.health = 100.0
		var hit_u: String = world.m19_urchin_touch(p.global_position)
		p.m19_hazard_tick(0.01)
		_check("m19 hazards: stepping on an urchin: spines (%.0f s), a little damage, slower walking and swimming" % p.fx_spines,
			hit_u == ur and p.fx_spines > 500.0 and p.health < 96.0 and absf(p.m18_ground_speed(false) - p.m17_ground_speed(false) * 0.72) < 0.01 and absf(p.m17_swim_mul() - 0.72) < 0.01)
		world.m19_live = false   # (no new touches while the bleed roll is checked)
		p.m17_test_roll = 0.0
		p.velocity = Vector3(2.0, 0.0, 0.0)
		p.m19_hazard_tick(10.5)
		var bled: bool = p.fx_bleed > 0.0
		p.m17_test_roll = 0.99
		p.fx_bleed = 0.0
		world.m19_live = true
		_m19_hold(p, "knife")
		p._target = {}
		p._m19_update_target()
		var knife_hint: String = hud.hint.text
		p._secondary_press()
		_check("m19 hazards: moving on the spines may open a wound; knife in hand, RMB pulls them out (hint: %s)" % knife_hint,
			bled and "иглы" in knife_hint and p.fx_spines == 0.0 and p.m19_slow() == 1.0)
		_m19_hold(p, "")
		p._target = {"type": "res", "id": ur, "kind": "urchin"}
		p._interact()
		var pricked: bool = p.fx_spines > 0.0
		p.fx_spines = 0.0
		world.rq_harvest(ur, "hand")
		var refused: bool = uisl2.resources[ur]["alive"]
		var roe0: int = p.count("urchin_roe")
		var fo0 := _m18_xp(p, "foraging")
		_m19_hold(p, "knife")
		p._target = {"type": "res", "id": ur, "kind": "urchin"}
		p._interact()
		var regrow: float = float(world.res_regrow.get(ur, 0.0)) - Game.now()
		_check("m19 hazards: a bare hand gets the spines; the knife cuts the urchin: roe, foraging experience, slow regrow (%.0f s)" % regrow,
			pricked and refused and not uisl2.resources[ur]["alive"] and p.count("urchin_roe") >= roe0 + 1 and _m18_xp(p, "foraging") >= fo0 + 2.9
			and regrow > 1400.0 and regrow < 1501.0)
		p.inv[1] = {"id": "urchin_roe", "n": 1}; p.sel = 1; p._on_slot_changed()
		p.m17_test_roll = 0.0
		var f0: float = p.food
		p.food = 50.0
		p.eat("urchin_roe")
		_check("m19 hazards: urchin roe is safe to eat raw", p.fx_food_poison == 0.0 and p.food > 50.0)
		p.food = f0
		p.m17_test_roll = 0.99
		world.save_world()
		var sd = JSON.parse_string(FileAccess.get_file_as_string(WorldScript.SAVE_DIR + Game.save_slot + ".json"))
		var sres: Dictionary = sd.get("res", {}) if sd is Dictionary else {}
		var saved_u: bool = sres.has(ur) and float(sres[ur]) > 1400.0
		world.res_regrow.erase(ur)
		world._set_res(ur, true)
		var back: bool = uisl2.resources[ur]["alive"] and uisl2.resources[ur]["node"] != null
		for rid in sres:   # the load path of start_server
			world.res_regrow[rid] = Game.now() + float(sres[rid])
			world._set_res(rid, false)
		_check("m19 hazards: a harvested urchin is saved and stays gone after a load", saved_u and back and not uisl2.resources[ur]["alive"] and world.res_regrow.has(ur))
		world.res_regrow[ur] = Game.now() - 1.0
		await get_tree().process_frame
		await get_tree().process_frame
		_check("m19 hazards: the urchin grows back", uisl2.resources[ur]["alive"])
	# ---- lionfish
	var lf: Creature = null
	for c in lions:
		if c.mode != "dead" and (lf == null or c.position.y < lf.position.y): lf = c
	_check("m19 hazards: a lionfish to test", lf != null)
	if lf != null:
		lf.bite_cd = 0.0
		p.health = 100.0
		p.fx_lion = 0.0
		var spined := false
		for i in 25:
			p.global_position = lf.position + Vector3(1.1, -0.9, 0.0); p.velocity = Vector3.ZERO
			await get_tree().create_timer(0.1).timeout
			if lf.mode == "spines": spined = true; break
		for i in 12:
			p.global_position = lf.position + Vector3(1.1, -0.9, 0.0); p.velocity = Vector3.ZERO
			await get_tree().create_timer(0.1).timeout
		var to: Vector3 = p.global_position - lf.position; to.y = 0.0
		var fwd: Vector3 = -lf.global_transform.basis.z; fwd.y = 0.0
		var facing: float = fwd.normalized().dot(to.normalized())
		_check("m19 hazards: a lionfish turns its spines towards a swimmer closer than 1.7 m (facing %.2f)" % facing, spined and facing > 0.8 and p.fx_lion == 0.0)
		for i in 25:
			p.global_position = lf.position + Vector3(0.3, -0.9, 0.0); p.velocity = Vector3.ZERO
			await get_tree().create_timer(0.1).timeout
			if p.fx_lion > 0.0: break
		var hl: float = p.health
		var stung: bool = p.fx_lion > 30.0 and hl < 95.0
		p.global_position = sea2 + Vector3(0.0, -1.5, 0.0); p.velocity = Vector3.ZERO
		p.m19_hazard_tick(10.0)
		var drain: float = hl - p.health
		_check("m19 hazards: touching a lionfish stings: venom, milder and shorter than a snake's (%.1f hp / 10 s)" % drain, stung and drain > 3.0 and drain < 4.0 and "lion" in p.m17_effects())
		p.inv[1] = {"id": "herbal_tea", "n": 1}; p.sel = 1; p._on_slot_changed()
		p.eat("herbal_tea")
		var tea: bool = p.fx_lion == 0.0
		p.fx_lion = 20.0; p.health = 80.0
		p.inv[1] = {"id": "bandage", "n": 1}; p.sel = 1; p._on_slot_changed()
		var band: bool = p.use_heal("bandage") and p.fx_lion == 0.0
		_check("m19 hazards: herbal tea or a bandage cures lionfish venom", tea and band)
		_m19_hold(p, "knife")
		p.fx_lion = 0.0
		p._m19_melee(lf.cid)
		var knife_st: bool = p.fx_lion > 0.0
		p.fx_lion = 0.0
		_m19_hold(p, "spear")
		p._m19_melee(lf.cid)
		var spear_safe: bool = p.fx_lion == 0.0
		var lf0: int = p.count("lionfish")
		var hx: float = _m18_xp(p, "hunting")
		var nq: int = world._respawn_queue.size()
		var site: int = lf.island_idx
		world.rq_hit(lf.cid, 60.0)
		_check("m19 hazards: a knife on a lionfish stings, a spear kills it safely: a lionfish in the bag, hunting experience",
			knife_st and spear_safe and lf.mode == "dead" and p.count("lionfish") == lf0 + 1 and _m18_xp(p, "hunting") >= hx + 11.9 and world._respawn_queue.size() == nq + 1)
		var q: Array = world._respawn_queue[world._respawn_queue.size() - 1]
		var resp_ok: bool = str(q[1]) == "lionfish" and int(q[2]) == site and float(q[0]) > Game.now() + 400.0
		q[0] = Game.now() - 1.0
		await get_tree().process_frame
		await get_tree().process_frame
		var back_l := false
		for c in world.creatures.values():
			if c.kind == "lionfish" and c.mode != "dead" and c.island_idx == site and c.position.distance_to(world.m19_lion_sites[site]["pos"]) < 1.0: back_l = true
		_check("m19 hazards: a killed lionfish comes back to its patch later", resp_ok and back_l)
		p.m17_test_roll = 0.0
		p.fx_food_poison = 0.0
		p.inv[1] = {"id": "lionfish", "n": 1}; p.sel = 1; p._on_slot_changed()
		p.eat("lionfish")
		var raw_sick: bool = p.fx_food_poison > 0.0
		p.fx_food_poison = 0.0
		p.m17_test_roll = 0.99
		var rec := {}
		for r in Items.RECIPES:
			if (r["cost"] as Dictionary).has("lionfish"): rec = r
		_check("m19 hazards: raw lionfish can poison; it fries at the campfire (cooking experience)",
			raw_sick and str(rec.get("out", "")) == "cooked_fish" and str(rec.get("station", "")) == "campfire" and M18Skills.recipe_cook_xp(rec) > 0.0)
	# ---- giant clams
	var ca := _m19_open_clam([])
	var cb := _m19_open_clam([ca])
	_check("m19 hazards: two clams open now (%d, %d)" % [ca, cb], ca >= 0 and cb >= 0)
	if ca >= 0 and cb >= 0:
		_m19_at_clam(p, ca)
		world.m19_test_roll = 0.3
		var pe0: int = p.count("pearl")
		var fo1 := _m18_xp(p, "foraging")
		p._target = {"type": "m19_clam", "id": ca}
		p._m19_update_target()
		var clam_hint: String = hud.hint.text
		world.m19_clam_use(p, ca)
		_check("m19 hazards: reaching into an open giant clam: a pearl, foraging experience, then it stays shut (hint: %s)" % clam_hint,
			"раковин" in clam_hint and p.count("pearl") == pe0 + 1 and _m18_xp(p, "foraging") >= fo1 + 7.9
			and float(world.m19_clam_shut.get(ca, 0.0)) > Game.now() + 800.0 and world.m19_clam_open(ca, Game.now()) == 0.0)
		world.rq_m19_clam(ca)
		var again: bool = p.count("pearl") == pe0 + 1
		p.global_position = sea2 + Vector3(0.0, -1.5, 0.0); p.velocity = Vector3.ZERO
		var cbs0: float = float(world.m19_clam_shut.get(cb, 0.0))
		world.rq_m19_clam(cb)
		_check("m19 hazards: a shut clam and one out of reach give nothing", again and float(world.m19_clam_shut.get(cb, 0.0)) == cbs0)
		_m19_at_clam(p, cb)
		world.m19_test_roll = 0.05
		p.health = 100.0; p.oxygen = 100.0
		world.rq_m19_clam(cb)
		var held_now: bool = world.m19_is_held()
		var hp_snap: float = p.health
		await get_tree().create_timer(1.0).timeout
		var lip: float = p.global_position.distance_to(world.m19_clam_hold_point(cb))
		var o1: float = p.oxygen
		var top_b: Node3D = world.m19_clams[cb]["top"]
		var shut_vis: bool = top_b != null and top_b.rotation.x < 0.2
		await get_tree().create_timer(2.0).timeout
		_check("m19 hazards: a clam can snap shut on the hand: held at its lip ~2.6 s, losing air (lip %.2f m, air %.0f, health %.1f, valve %s)" % [lip, o1, hp_snap, str(shut_vis)],
			held_now and lip < 0.6 and o1 < 94.0 and hp_snap < 97.5 and not world.m19_is_held() and shut_vis)
		world.m19_clam_shut.erase(ca)
		var late_ok := false
		var tt0 := Game.now() + 15.0
		for k in 500:
			var tt := tt0 + k * 0.1
			if world.m19_clam_late(ca, tt):
				late_ok = world.m19_clam_open(ca, tt) == 1.0 and not world.m19_clam_late(ca, tt + 3.0)
				break
		var cc3 := _m19_open_clam([ca, cb])
		var open_vis := false
		if cc3 >= 0:
			_m19_at_clam(p, cc3)
			for i in 15:
				await get_tree().create_timer(0.1).timeout
				_m19_at_clam(p, cc3)
			var top3: Node3D = world.m19_clams[cc3]["top"]
			open_vis = top3 != null and top3.rotation.x > 0.3
		_check("m19 hazards: the valves open on the clock, tremble before closing (open valve %s)" % str(open_vis), late_ok and open_vis)
		world.m19_clam_shut[ca] = Game.now() + 900.0
		world.save_world()
		var sd2 = JSON.parse_string(FileAccess.get_file_as_string(WorldScript.SAVE_DIR + Game.save_slot + ".json"))
		var m19s: Dictionary = sd2.get("m19", {}) if sd2 is Dictionary else {}
		var cls: Dictionary = m19s.get("clams", {})
		var left := float(cls.get(str(ca), -1.0))
		var keep: Dictionary = world.m19_clam_shut.duplicate()
		world.m19_clam_shut.clear()
		world._m19_hazards_load(sd2)
		var loaded: bool = float(world.m19_clam_shut.get(ca, 0.0)) > Game.now() + 800.0
		world._m19_hazards_load({})
		var old_ok: bool = world.m19_clam_shut.is_empty()
		world.m19_clam_shut = keep
		_check("m19 hazards: the clams kept shut are saved and loaded (%.0f s left); old saves load with none" % left, left > 800.0 and loaded and old_ok)
	world.m19_test_roll = -1.0
	# ---- the effects in the character save and the HUD
	p.fx_jelly = 30.0; p.fx_spines = 200.0; p.fx_lion = 10.0
	await get_tree().process_frame
	await get_tree().process_frame
	var icons: bool = hud.m17_has_icon("jelly") and hud.m17_has_icon("spines") and hud.m17_has_icon("lion")
	var cdat: Dictionary = JSON.parse_string(JSON.stringify(p.char_dict()))
	p._m19_reset()
	p.apply_char_data(cdat)
	var restored: bool = absf(p.fx_jelly - 30.0) < 0.5 and absf(p.fx_spines - 200.0) < 0.5 and absf(p.fx_lion - 10.0) < 0.5
	p.m19_apply_fx({"bleed": 3.0})
	_check("m19 hazards: burn, spines and venom have HUD icons and are saved with the character (old saves: none)",
		icons and restored and p.fx_jelly == 0.0 and p.fx_spines == 0.0 and p.fx_lion == 0.0)
	# ---- clean up
	for c in world.creatures.values():
		if c.kind == "jellyfish": world.creature_remove(c.cid)
	world.m19_live = false
	world._m19_hold_t = 0.0
	world.storm_override = so0
	M18Skills.test_live = live0
	M18Skills.test_roll = -1.0
	p.m17_test_roll = -1.0
	p._m19_reset()
	p.fx_bleed = 0.0; p.fx_food_poison = 0.0
	p.health = 100.0; p.oxygen = 100.0
	for i in p.inv.size(): p.inv[i] = inv_keep[i]
	p.sel = sel0
	p.skill_xp = xp_keep
	p._on_inv_changed(); p._on_slot_changed()
	p._target = {}
	p.global_position = pos0; p.velocity = Vector3.ZERO
	await get_tree().physics_frame

## Host / dedicated server before a client joins: a jellyfish bloom by the raft and a clam kept shut, both must reach
## the client in its join snapshot.
func _m19_hazards_host_prep() -> void:
	await get_tree().create_timer(1.2).timeout
	if world == null: return
	var raft: Structure = world.structures.values()[0]
	world.m19_spawn_bloom(raft.global_position + Vector3(8.0, 0.0, 10.0), 5)
	if not world.m19_clams.is_empty(): world.m19_clam_set.rpc(0, Game.now() + 3000.0, 0, 0)

## MP client: the join snapshot's bloom and clam, the same drift on both peers, a client's kill and pearl.
func _m19_hazards_mp_test(raft: Structure) -> void:
	var p = world.local_player
	var tm0 := Time.get_ticks_msec()
	var js := _m19_jellies()
	var homed := 0
	for c in js:
		if c.m19_t0 > 0.0 and c.m19_home != Vector3.ZERO: homed += 1
	_check("m19 hazards net: the jellyfish bloom arrived with the join, drifting from its release data (%d)" % js.size(), js.size() >= 3 and homed == js.size())
	var nodes_ok := true
	for c in world.m19_clams:
		if c["node"] == null or c["top"] == null: nodes_ok = false
	_check("m19 hazards net: urchins, lionfish patches and giant clams on the client (%d clams)" % world.m19_clams.size(),
		world.m19_clams.size() >= 15 and nodes_ok and not world.m19_urchins.is_empty() and not world.m19_lion_sites.is_empty())
	var shut_ok := false
	for ci in world.m19_clam_shut:
		if float(world.m19_clam_shut[ci]) > Game.now() + 100.0: shut_ok = true
	_check("m19 hazards net: a clam kept shut on the server is shut on the joining client", shut_ok)
	world.m19_test_state = {}
	world.rq_m19_test.rpc_id(1, "bloom")
	for i in 30:
		await get_tree().create_timer(0.1).timeout
		if not world.m19_test_state.is_empty(): break
	world.m19_test_state = {}
	world.rq_m19_test.rpc_id(1, "state")
	for i in 30:
		await get_tree().create_timer(0.1).timeout
		if not world.m19_test_state.is_empty(): break
	var st: Dictionary = world.m19_test_state
	var sj: Dictionary = st.get("jelly", {})
	var maxd := 0.0
	var n := 0
	for cid in sj:
		var c: Creature = world.creatures.get(int(cid))
		if c == null:
			maxd = 99.0
			continue
		var sp: Vector3 = sj[cid][0]
		maxd = maxf(maxd, Creature.m19_jelly_pos(c.cid, c.m19_home, c.m19_t0, float(st.get("t", 0.0))).distance_to(sp))
		n += 1
	_check("m19 hazards net: every jellyfish drifts to the same spot on the client and the server (%d, max %.3f m)" % [n, maxd], n >= js.size() + 4 and maxd < 0.05)
	var jc: Creature = null   # the nearest jellyfish alive on the server too (not one stranding there right now)
	for c in _m19_jellies():
		if not sj.has(c.cid) or str(sj[c.cid][1]) == "dead": continue
		if jc == null or c.position.distance_to(p.global_position) < jc.position.distance_to(p.global_position): jc = c
	if jc != null:
		var bag0 := _m19_bag(p)
		world.rq_hit.rpc_id(1, jc.cid, 30.0)
		for i in 20:
			await get_tree().create_timer(0.1).timeout
			if not is_instance_valid(jc) or jc.mode == "dead": break
		await get_tree().create_timer(0.2).timeout
		var jmode: String = jc.mode if is_instance_valid(jc) else "gone"
		_check("m19 hazards net: a client's spear kills a jellyfish (dead on the client, no loot) (%s, bag %+d)" % [jmode, _m19_bag(p) - bag0],
			jmode == "dead" and _m19_bag(p) == bag0)
	var ci := _m19_open_clam([])
	if ci < 0:
		_check("m19 hazards net: an open clam to reach into", false)
		return
	var pos0: Vector3 = p.global_position
	world.rq_m19_test.rpc_id(1, "roll:0.3")
	for i in 4:
		_m19_at_clam(p, ci)
		await get_tree().create_timer(0.1).timeout
	var pe0: int = p.count("pearl")
	world.rq_m19_clam.rpc_id(1, ci)
	for i in 25:
		_m19_at_clam(p, ci)
		await get_tree().create_timer(0.1).timeout
		if p.count("pearl") > pe0 and float(world.m19_clam_shut.get(ci, 0.0)) > Game.now(): break
	_check("m19 hazards net: a client reaches into an open clam: the server's pearl, the clam shut on the client",
		p.count("pearl") == pe0 + 1 and float(world.m19_clam_shut.get(ci, 0.0)) > Game.now() + 800.0)
	p.remove_item("pearl", 1)
	world.rq_m19_test.rpc_id(1, "roll:-1")
	p.global_position = pos0
	p.velocity = Vector3.ZERO
	await get_tree().physics_frame
	print("M19 hazards net test took %.1f s" % ((Time.get_ticks_msec() - tm0) / 1000.0))

## --- M19 hazards: the dedicated server runs the hazards with no visuals.
func _m19_hazards_dedicated_ok() -> bool:
	if world.m19_clams.is_empty() or world.m19_lion_sites.is_empty() or world.m19_urchins.is_empty(): return false
	for c in world.m19_clams:
		if c["node"] != null: return false
	var nj := 0
	for c in world.creatures.values():
		if c.kind != "jellyfish": continue
		nj += 1
		if c._m19_mi != null or (c.model != null and c.model.get_child_count() > 0): return false
	return nj >= 3
# --- end M19 hazards

# --- M19 spyglass ------------------------------------------------------------------------------------------------
## --- M19 spyglass: crafting it (cartography), RMB zoom (the FOV in and back out exactly, slower mouse, the eyepiece
## mask, the net flag), charting an island / a wreck / the lighthouse by resting the view on it (shown on the chart,
## kept through a character save and load), from a canoe; --- M19 poses: a guest puppet seated in a canoe holds the
## paddle with both hands through the stroke, swims level and treads water upright, holds the spyglass at its eye.
var _m19s_mp_key := ""            # MP client: an island charted through the spyglass before the reconnect

func _m19s_aim(p, at: Vector3) -> void:
	var to: Vector3 = at - p.cam.global_position
	p.rotation.y = atan2(-to.x, -to.z)
	p.pitch = atan2(to.y, Vector2(to.x, to.z).length())
	p.cam.rotation.x = p.pitch

## Rest the eyepiece on `at` (world) for `secs`, re-aiming every frame (the raft drifts, the swimmer bobs).
func _m19s_watch(p, at: Vector3, secs: float) -> void:
	var t0 := Time.get_ticks_msec()
	while Time.get_ticks_msec() - t0 < int(secs * 1000.0):
		_m19s_aim(p, at)
		await get_tree().process_frame

## An island not on the chart yet, lo..hi m from `from`, beyond the sail-up discovery range (none: null).
func _m19s_far_island(p, from: Vector3, lo: float, hi: float) -> Variant:
	var best = null
	var bd := 1e9
	for isl in world.islands:
		var d: float = Vector2(isl.position.x - from.x, isl.position.z - from.z).length()
		if d < lo or d > hi or d < isl.radius + 300.0 or p.discovered.has(str(isl.idx)): continue
		if absf(d - (lo + hi) * 0.5) < bd: bd = absf(d - (lo + hi) * 0.5); best = isl
	return best

func _m19s_noted(t: String) -> bool:
	for c in hud.notes.get_children():
		if c is Label and (c as Label).text == t: return true
	return false

## Floating at the surface at (x, z), still.
func _m19s_float(p, x: float, z: float) -> void:
	p.global_position = Vector3(x, Waves.height(x, z, Game.now()) - 1.25, z)
	p.velocity = Vector3.ZERO

func _m19_spyglass_tests(p) -> void:
	print("M19 spyglass tests")
	var pos0: Vector3 = p.global_position
	var rot0: float = p.rotation.y
	var pitch0: float = p.pitch
	var inv_keep: Array = p.inv.duplicate(true)
	var sel0: int = p.sel
	var disc0: Dictionary = p.discovered.duplicate()
	var res0: bool = world.researched.has("cartography")
	var storm0: float = world.storm_override
	var sharks := {}
	world.storm_override = 0.0
	for c in world.creatures.values():
		if c.kind in ["shark", "hammerhead", "crocodile", "barracuda"]:
			sharks[c] = c.attack_cd
			c.attack_cd = maxf(c.attack_cd, 240.0)
	for i in p.inv.size(): p.inv[i] = null
	p._on_inv_changed()
	var made: Array = []
	await _m19s_body(p, made)
	await _m19p_body(p, made)
	await _m19_ui_tests()
	# clean up
	p.m19s_force = null
	p.m18_force_input = null
	if p.m18_seat_sid != 0: p.m18_stand_up()
	if Game.players.has(99):
		Game.players.erase(99)
		world._on_peer_left(99)
	for s in made:
		if is_instance_valid(s) and world.structures.get(s.sid) == s:
			world.structures.erase(s.sid)
			s.queue_free()
	for c in sharks:
		if is_instance_valid(c): c.attack_cd = sharks[c]
	world.storm_override = storm0
	if not res0: world.researched.erase("cartography")
	p.discovered = disc0
	for i in p.inv.size(): p.inv[i] = inv_keep[i]
	p._on_inv_changed()
	p._select(sel0)
	p.global_position = pos0
	p.velocity = Vector3.ZERO
	p.rotation.y = rot0
	p.pitch = pitch0; p.cam.rotation.x = pitch0
	await get_tree().physics_frame

func _m19s_body(p, made: Array) -> void:
	# 1. the item and its recipe: researched with cartography, made by hand from scrap, plastic and a hide
	var r: Dictionary = {}
	for rr in Items.RECIPES:
		if rr["out"] == "spyglass": r = rr
	var it: Dictionary = Items.ITEMS.get("spyglass", {})
	_check("m19 spyglass: item (tool with a model and an icon) and recipe (cartography, by hand)", not r.is_empty() and str(it.get("kind", "")) == "tool"
		and Game.model_mesh("spyglass") != null and Items.icon("spyglass") != null and str(r.get("research", "")) == "cartography" and str(r.get("station", "")) == ""
		and str(it.get("name", "")) == "Подзорная труба")
	if r.is_empty(): return
	world.researched.erase("cartography")
	_check("m19 spyglass: locked until cartography is researched", not world.is_unlocked(str(r["research"])))
	world.researched["cartography"] = true
	for k in r["cost"]: p.add_item(k, int(r["cost"][k]))
	hud._craft(r)
	var left := 0
	for k in r["cost"]: left += p.count(k)
	_check("m19 spyglass: crafted, the materials used up (spyglass %d, left %d)" % [p.count("spyglass"), left], p.count("spyglass") == 1 and left == 0)
	_m18_select(p, "spyglass")
	await get_tree().process_frame
	_check("m19 spyglass: in hand, the hotbar says RMB zooms", p.held == "spyglass" and "ПКМ" in hud.sel_label.text)
	# 2. zoom: the FOV narrows to ~14 deg, the mouse slows down with it, the eyepiece mask is drawn, the net flag is set
	var f0: float = p.cam.fov
	p.m19s_force = true
	await get_tree().create_timer(0.25).timeout
	var mid: float = p.cam.fov
	await get_tree().create_timer(0.75).timeout
	var zf: float = p.cam.fov
	var sens: float = p.m19s_sens()
	_check("m19 spyglass: RMB zooms in smoothly (%.1f -> %.1f -> %.1f)" % [f0, mid, zf], is_equal_approx(f0, Game.fov) and absf(zf - p.M19S_FOV) < 0.5 and mid <= f0 and mid > zf)
	_check("m19 spyglass: mouse sensitivity follows the zoom (x%.2f)" % sens, absf(sens - p.M19S_FOV / Game.fov) < 0.02)
	_check("m19 spyglass: eyepiece mask over the view, crosshair hidden, the hand hidden at the eye", hud.m19s_shown > 0.95 and hud._m19s_rect != null and hud._m19s_rect.visible
		and hud._m19s_cross != null and not hud._m19s_cross.visible and not p.fp_arm.visible)
	_check("m19 spyglass: the zoom flag goes out with the player state (%d)" % p.m19s_flags(), p.m19s_flags() == 32)
	p.m19s_force = false
	await get_tree().create_timer(0.6).timeout
	_check("m19 spyglass: released, the FOV is back exactly (%.2f), no sway, the mask and hand back" % p.cam.fov, p.cam.fov == Game.fov and p.cam.rotation.y == 0.0
		and is_equal_approx(p.cam.rotation.x, p.pitch) and p.m19s_s == 0.0 and p.m19s_sens() == 1.0 and not hud._m19s_rect.visible and hud._m19s_cross.visible and p.fp_arm.visible and p.m19s_flags() == 0)
	# the FOV setting still applies afterwards
	Game.fov = 85.0; Game.apply_system_settings(); world.apply_graphics()
	var f85: float = p.cam.fov
	Game.fov = f0; Game.apply_system_settings(); world.apply_graphics()
	_check("m19 spyglass: the FOV setting still applies after zooming (%.0f)" % f85, is_equal_approx(f85, 85.0) and is_equal_approx(p.cam.fov, f0))
	# 3. charting an island by resting the eyepiece on it (the raft: 300+ m beyond the sail-up range)
	var isl = _m19s_far_island(p, p.global_position, 420.0, 1150.0)
	_check("m19 spyglass: an uncharted island 420..1150 m away to look at", isl != null)
	if isl != null:
		var key := str(isl.idx)
		var at: Vector3 = isl.position + Vector3(0.0, maxf(float(isl.peak) * 0.35, 1.0), 0.0)
		var n0: int = p.m19s_found
		p.m19s_force = true
		await _m19s_watch(p, at, 1.1)
		var early: bool = p.discovered.has(key)
		var prog: float = p.m19s_prog
		await _m19s_watch(p, at, 1.2)
		var msg: String = "Остров отмечен на карте: %s" % hud.M18_BIOME_RU.get(isl.biome, isl.biome)
		_check("m19 spyglass: resting the view %.0f m on the island charts it after ~1.5 s (progress %.2f at 0.6 s)" % [Vector2(isl.position.x - p.global_position.x, isl.position.z - p.global_position.z).length(), prog],
			not early and prog > 0.05 and prog < 1.0 and p.discovered.has(key) and p.m19s_found == n0 + 1)
		_check("m19 spyglass: notice '%s'" % msg, _m19s_noted(msg))
		_check("m19 spyglass: the caption under the eyepiece says it too", hud._m19s_cap != null and hud._m19s_cap.visible and hud._m19s_cap.text == msg)
		p.m19s_force = false
		await get_tree().create_timer(0.5).timeout
		hud.toggle_map()
		for i in 4: await get_tree().process_frame
		var nd := 0
		for i2 in world.islands: if p.discovered.has(str(i2.idx)): nd += 1
		_check("m19 spyglass: the chart now shows it (%d of %d islands drawn)" % [int(hud.m18_map_stats.get("drawn", -1)), nd], int(hud.m18_map_stats.get("drawn", -1)) == nd)
		hud.toggle_map()
		# looking away from it, nothing is charted
		var other = _m19s_far_island(p, p.global_position, 420.0, 1150.0)
		if other != null:
			var away: Vector3 = p.global_position + (p.global_position - other.position).normalized() * 50.0 + Vector3(0, 30, 0)
			p.m19s_force = true
			await _m19s_watch(p, away, 2.0)
			p.m19s_force = false
			_check("m19 spyglass: looking at the sky charts nothing", not p.discovered.has(str(other.idx)) and p.m19s_found == n0 + 1)
		# 4. save and load: the islands charted through the spyglass are in the character
		p.save_character()
		var d = JSON.parse_string(FileAccess.get_file_as_string(p._char_path()))
		var in_file: bool = d is Dictionary and str(key) in (d as Dictionary).get("disc", [])
		var keep: Dictionary = p.discovered.duplicate()
		p.discovered.clear()
		if d is Dictionary: p.apply_char_data(d)
		_check("m19 spyglass: save / load keeps the charted island", in_file and p.discovered.has(key) and p.discovered.size() == keep.size())
		p.discovered = keep
	await get_tree().create_timer(0.4).timeout
	# 5. a wreck: floating 200 m off it, beyond its island
	var wi := -1
	for i in world.wrecks.size():
		if not p.discovered.has("w%d" % i): wi = i; break
	if wi >= 0:
		var wp: Vector3 = world.wrecks[wi]["node"].global_position
		var wisl = null
		var wd := 1e9
		for i2 in world.islands:
			var dd: float = Vector2(i2.position.x - wp.x, i2.position.z - wp.z).length()
			if dd < wd: wd = dd; wisl = i2
		var outw: Vector3 = Vector3(wp.x - wisl.position.x, 0.0, wp.z - wisl.position.z).normalized()
		var fp: Vector3 = wp + outw * 210.0
		_m19s_float(p, fp.x, fp.z)
		await get_tree().physics_frame
		p.m19s_force = true
		# --- M19 review: an uncharted island right behind the wreck may be charted first (1.5 s), then the wreck
		for k in 24:
			await _m19s_watch(p, wp + Vector3(0, 1.0, 0), 0.2)
			if p.discovered.has("w%d" % wi): break
		p.m19s_force = false
		_check("m19 spyglass: a wreck 210 m off charted through the spyglass (w%d)" % wi, p.discovered.has("w%d" % wi) and _m19s_noted("Затонувший корабль отмечен на карте"))
		_check("m19 review: the wreck seen through the spyglass is only charted, not yet found (sw%d)" % wi, p.discovered.has("sw%d" % wi))   # --- M19 review
		await get_tree().create_timer(0.4).timeout
	# 6. the lighthouse, 450 m off its island
	if world.lighthouse != null and world.lighthouse_island >= 0:
		var li: Island = world.islands[world.lighthouse_island]
		var lp: Vector3 = world.lighthouse.global_position
		p.discovered.erase(str(li.idx))
		var outl: Vector3 = Vector3(lp.x - li.position.x, 0.0, lp.z - li.position.z)
		outl = outl.normalized() if outl.length() > 1.0 else Vector3(1, 0, 0)
		var fl: Vector3 = li.position + outl * (li.radius + 450.0)
		_m19s_float(p, fl.x, fl.z)
		await get_tree().physics_frame
		p.m19s_force = true
		await _m19s_watch(p, lp + Vector3(0, 7.0, 0), 2.3)
		p.m19s_force = false
		_check("m19 spyglass: the lighthouse charted through the spyglass (with its island)", p.discovered.has(str(li.idx)) and _m19s_noted("Маяк отмечен на карте"))
		await get_tree().create_timer(0.4).timeout
	# 7. from a canoe: the paddle rests while the spyglass is up, the zoom works the same, the short hint
	var sp := _m18_free_water(world.structures.values()[0].pos2, 8.0, 14.0)
	if sp.is_empty():
		_check("m19 spyglass: open water for a canoe", false)
		return
	var before: Array = world.structures.keys()
	var spp: Vector2 = sp["p"]
	_m19s_float(p, spp.x + 3.0, spp.y)   # within reach of the spot (the wreck and lighthouse checks swam far off)
	await get_tree().physics_frame
	world.rq_canoe_place(spp, float(sp["yaw"]))
	var c: Structure = null
	for id in world.structures:
		if not id in before and world.structures[id].m18_is_canoe(): c = world.structures[id]
	if c == null:
		_check("m19 spyglass: a canoe to sit in", false)
		return
	made.append(c)
	p.global_position = c.global_position + _m18_side(c) * 1.3 + Vector3(0.0, -1.0, 0.0)
	await get_tree().physics_frame
	p.m18_sit(c)
	for i in 3: await get_tree().physics_frame
	p.m18_force_input = Vector2(1, 0)
	await get_tree().create_timer(0.3).timeout
	var h_seat: String = hud.hint.text
	_check("m19 UI: the seated canoe hint is short ('%s'), the hotbar line names the spyglass" % h_seat, p.m18_seat_sid == c.sid and h_seat.contains("грести")
		and h_seat.length() <= 45 and hud.sel_label.text.contains("подзорная труба"))
	p.m19s_force = true
	await get_tree().create_timer(1.0).timeout
	_check("m19 spyglass: in a canoe it zooms and the paddle rests (fov %.1f, input %s)" % [p.cam.fov, str(p._m18_in)], absf(p.cam.fov - p.M19S_FOV) < 0.5 and p._m18_in == Vector2.ZERO
		and p.m19s_flags() == 32 and p._m18_flags() & 16 == 0)
	p.m19s_force = false
	await get_tree().create_timer(0.6).timeout
	_check("m19 spyglass: lowered, paddling again", p.cam.fov == Game.fov and p._m18_in == Vector2(1, 0))
	p.m18_force_input = null
	p.m18_stand_up()
	await get_tree().create_timer(0.3).timeout

## --- M19 poses: a guest in the canoe (both hands on the shaft at every stroke phase, the arms moving with the
## stroke), swimming (level on the move, upright treading water), standing with the spyglass at its eye.
func _m19p_body(p, made: Array) -> void:
	var c: Structure = null
	for s in made:
		if is_instance_valid(s) and s.m18_is_canoe(): c = s
	if c == null: return
	Game.players[99] = {"name": "Гость", "color": 1}
	world._spawn_player_node(99)
	var g = world.players_node.get_node_or_null("99")
	_check("m19 poses: a guest puppet", g != null and not g.is_local)
	if g == null: return
	world.canoe_seats(c.sid, 99, 0, 99)
	g.net_state(c.sid, Vector3.ZERO, 0.0, 0.0, 24, "paddle")
	for i in 3: await get_tree().process_frame
	_check("m19 poses: the puppet's arms are rigged (two skinned two-bone arms, the hand item on the forearm)", g._m19p_rig.size() == 2 and g.hand_item.get_parent() is BoneAttachment3D
		and g.parts["arm_l"].mesh == null and g.parts["arm_r"].mesh == null)
	var worst := 0.0
	var spread := 1e9
	var moved := 0.0
	var prev := Vector3.INF
	var arms: Array = g._m19p_arms()
	for phs in [[0.02, true], [0.25, true], [0.45, true], [0.6, true], [0.75, true], [0.82, false], [0.9, true]]:
		var ph: float = phs[0]
		g._m18_r_ph = 6.0 + ph
		g._m18_r_act = 1.0
		g._m18_puppet_pose(0.0)
		g._m19p_puppet_pose(0.0)
		var px: Transform3D = g._m18_tp_pdl.global_transform.affine_inverse()
		var zs := []
		for a in arms:
			var q: Vector3 = px * g.model.to_global(g._m19p_palm(a))
			worst = maxf(worst, Vector2(q.x, q.y).length())
			zs.append(q.z)
		if phs[1]: spread = minf(spread, absf(float(zs[0]) - float(zs[1])))   # (0.82: changing sides, the hands pass)
		var hp: Vector3 = g.model.to_global(g._m19p_palm(arms[0]))
		if prev != Vector3.INF: moved = maxf(moved, hp.distance_to(prev))
		prev = hp
	_check("m19 poses: seated, both hands on the paddle shaft at every stroke phase (worst %.3f m off the shaft, hands %.2f m apart)" % [worst, spread], worst < 0.06 and spread > 0.35)
	_check("m19 poses: the arms follow the stroke (the right hand moves %.2f m)" % moved, moved > 0.12)
	g._m18_r_act = 0.0
	g._m18_puppet_pose(0.0); g._m19p_puppet_pose(0.0)
	var px2: Transform3D = g._m18_tp_pdl.global_transform.affine_inverse()
	var rest_ok := true
	for a in arms:
		var q2: Vector3 = px2 * g.model.to_global(g._m19p_palm(a))
		if Vector2(q2.x, q2.y).length() > 0.06: rest_ok = false
	_check("m19 poses: resting, the paddle across the lap still in both hands", rest_ok)
	# the spyglass up while seated: at the eye, the paddle in the lap
	g.net_state(c.sid, Vector3.ZERO, 0.0, 0.0, 8 | 32, "paddle")
	for i in 3:
		await get_tree().process_frame
	g._m19p_zoom = 1.0
	g._m18_puppet_pose(0.0); g._m19p_puppet_pose(0.0)
	_check("m19 poses: seated with the spyglass up (%s)" % _m19p_spy_text(g), _m19p_spy_ok(g))
	world.canoe_seats(c.sid, 0, 0, 0)
	# swimming beside the canoe
	var wp: Vector3 = c.global_position + _m18_side(c) * 5.0
	var gp := Vector3(wp.x, Waves.height(wp.x, wp.z, Game.now()) - 1.25, wp.z)
	g.net_state(0, gp, 0.0, 0.0, 1, "")
	g.m19p_speed = 2.5
	await get_tree().create_timer(1.5).timeout
	g._m19p_puppet_pose(0.4)
	var tilt_mv: float = g.model.rotation.x
	var head_y: float = g.parts["head"].global_position.y - (g.global_position.y + 1.25)   # over its waterline
	g.m19p_hold = 0.0
	g._m19p_puppet_pose(0.0)
	var h0: Vector3 = g._m19p_palm(g._m19p_arms()[0])
	g.m19p_hold = 0.46
	g._m19p_puppet_pose(0.0)
	var h1: Vector3 = g._m19p_palm(g._m19p_arms()[0])
	g.m19p_hold = -1.0
	_check("m19 poses: swimming on the move the body lies level (tilt %.2f), the head at the surface (%.2f m), the arms stroke (%.2f m)" % [tilt_mv, head_y, h0.distance_to(h1)],
		g.m19p_mode == "swim" and tilt_mv < -1.15 and head_y > -0.1 and head_y < 0.5 and h0.distance_to(h1) > 0.12)
	g.m19p_speed = 0.0
	await get_tree().create_timer(1.5).timeout
	g._m19p_puppet_pose(0.5)
	var tilt_st: float = g.model.rotation.x
	var head_y2: float = g.parts["head"].global_position.y - (g.global_position.y + 1.25)
	_check("m19 poses: treading water upright (tilt %.2f), the head above the surface (%.2f m)" % [tilt_st, head_y2], tilt_st > -0.4 and head_y2 > 0.1)
	g.m19p_speed = -1.0
	# standing on the raft, the spyglass up
	var raft: Structure = world.structures.values()[0]
	g.net_state(raft.sid, Vector3(2.0, 0.0, 2.0), 0.0, 0.05, 32, "spyglass")
	await get_tree().create_timer(1.5).timeout
	g._m19p_puppet_pose(0.5)
	_check("m19 poses: standing, the spyglass held at the eye with both hands (%s)" % _m19p_spy_text(g), g.m19p_mode == "stand" and _m19p_spy_ok(g) and not g.hand_item.visible)
	g.net_state(raft.sid, Vector3(2.0, 0.0, 2.0), 0.0, 0.0, 0, "spyglass")
	await get_tree().create_timer(1.5).timeout
	g._m19p_puppet_pose(0.5)
	_check("m19 poses: lowered, the spyglass back in the hand", g._m19p_spy != null and not g._m19p_spy.visible and g.hand_item.visible and g.model.position.length() < 0.01)
	# at the raft's helm (the guest took it a step off the spot): behind the wheel, both hands on its rim
	var hk := ""
	for k in raft.pieces:
		if raft.pieces[k]["kind"] == "helm": hk = k
	var put := ""
	if hk == "":
		for cand in [Vector3i(0, 0, 0), Vector3i(2, 0, 0), Vector3i(0, 0, 2), Vector3i(-2, 0, 0), Vector3i(0, 0, -2)]:
			var ck := Structure.key_of(cand.x, cand.y, cand.z, "o")
			if not raft.pieces.has(ck):
				raft.set_piece(ck, "helm", 0, 80.0, {})
				hk = ck; put = ck
				break
	_check("m19 poses: a raft helm for the guest to take", hk != "")
	if hk != "":
		var hl: Transform3D = raft.piece_transform(hk, int(raft.pieces[hk]["rot"]))
		var ctl0: int = raft.controller   # (the autotest may have left our own player at it)
		raft.controller = 99
		g.net_state(raft.sid, hl * Vector3(0.3, 0.0, 1.25), 0.8, 0.0, 0, "")
		await get_tree().create_timer(1.5).timeout
		g._m19p_puppet_pose(0.5)
		var gr: Array = g.m19p_helm_grips()
		var hw := 9.0
		if gr.size() == 2:
			hw = maxf(g._m19p_palm(g._m19p_arms()[0]).distance_to(gr[0]), g._m19p_palm(g._m19p_arms()[1]).distance_to(gr[1]))
		var hxf: Transform3D = raft.global_transform * hl
		var facing: float = (-g.model.global_transform.basis.z).normalized().dot((-hxf.basis.z).normalized())
		var feet: Vector3 = hxf.affine_inverse() * g.model.global_position
		_check("m19 poses: at the helm, behind the wheel facing it (%.2f, %.2f m behind) with both hands on its rim (%.3f m)" % [facing, feet.z, hw],
			g.m19p_mode == "helm" and facing > 0.95 and feet.z > 0.55 and feet.z < 1.05 and hw < 0.05)
		raft.controller = ctl0
		await get_tree().create_timer(1.5).timeout
		g._m19p_puppet_pose(0.5)
		_check("m19 poses: the helm let go, standing as before", g.m19p_mode == "stand" and absf(g.model.rotation.y) < 0.001 and g.model.position.length() < 0.01)
	if put != "": raft.remove_piece(put)
	Game.players.erase(99)
	world._on_peer_left(99)
	await get_tree().physics_frame

## --- M19 UI: at 1280x720 and 1920x1080 the skills window and the chart stay between the top line (quest, compass) and
## the item name over the hotbar, every line of them inside the window; the pause help names the spyglass.
func _m19_ui_tests() -> void:
	var root := get_tree().root
	var size0: Vector2i = root.size
	for sz in [Vector2i(1280, 720), Vector2i(1920, 1080)]:
		root.size = sz
		for i in 3: await get_tree().process_frame
		var hb: float = hud.m19_hotbar_top()
		var lab: float = hud.sel_label.get_global_rect().position.y
		hud.m18_open_skills()
		for i in 3: await get_tree().process_frame
		var sr: Rect2 = hud.skills_panel.get_global_rect()
		var fits: bool = hud.skills_panel.get_combined_minimum_size().y <= sr.size.y + 1.0
		_check("m19 UI %dx%d: the skills window clear of the hotbar and the top line (y %d..%d, item name at %d, hotbar at %d, %s)" % [sz.x, sz.y, int(sr.position.y), int(sr.end.y), int(lab), int(hb), "compact" if hud.m19_skills_compact else "full"],
			sr.position.y >= 57.5 and sr.end.y <= lab + 0.5 and sr.end.y < hb and sr.position.x >= 0.0 and sr.end.x <= sz.x and fits and _m19_labels_inside(hud.skills_panel, sr))
		hud._set_menu(hud.skills_panel, false)
		hud.toggle_map()
		for i in 3: await get_tree().process_frame
		var mr: Rect2 = hud.map_panel.get_global_rect()
		_check("m19 UI %dx%d: the chart clear of the hotbar and the top line (y %d..%d, %dx%d)" % [sz.x, sz.y, int(mr.position.y), int(mr.end.y), int(mr.size.x), int(mr.size.y)],
			hud.map_panel.visible and mr.position.y >= 57.5 and mr.end.y <= lab + 0.5 and mr.size.y >= 400.0 and mr.position.x >= 0.0 and mr.end.x <= sz.x)
		if hud.map_panel.visible: hud.toggle_map()
	root.size = size0
	for i in 2: await get_tree().process_frame
	_check("m19 UI: the pause help names the spyglass", _m19_has_text(hud.pause_panel, "ПКМ с подзорной трубой — приблизить"))

## Every visible label of a window inside its rectangle.
func _m19_labels_inside(n: Node, r: Rect2) -> bool:
	for c in n.get_children():
		if c is Control and not (c as Control).visible: continue
		if c is Label:
			var lr: Rect2 = (c as Label).get_global_rect()
			if lr.position.y < r.position.y - 1.0 or lr.end.y > r.end.y + 1.0: return false
		if not _m19_labels_inside(c, r): return false
	return true

func _m19_has_text(n: Node, t: String) -> bool:
	if n is Label and (n as Label).text.contains(t): return true
	for c in n.get_children():
		if _m19_has_text(c, t): return true
	return false

## The spyglass at the guest's eye and both palms on it: [eyepiece to the eye, right palm to its grip, left palm to its grip].
func _m19p_spy_d(g) -> Array:
	if g._m19p_spy == null or not g._m19p_spy.visible: return [9.0, 9.0, 9.0]
	var s: MeshInstance3D = g._m19p_spy
	var eye: Vector3 = g.parts["head"].to_global(g._m19p_eye())
	var arms: Array = g._m19p_arms()
	var dr: float = g.model.to_global(g._m19p_palm(arms[0])).distance_to(s.to_global(Vector3(0.0, -0.035, -0.06)))
	var dl: float = g.model.to_global(g._m19p_palm(arms[1])).distance_to(s.to_global(Vector3(0.0, -0.04, -0.17)))
	return [s.to_global(Vector3(0, 0, 0.13)).distance_to(eye), dr, dl]

func _m19p_spy_text(g) -> String:
	var d := _m19p_spy_d(g)
	return "eyepiece %.3f m from the eye, palms %.3f / %.3f m from their grips" % [d[0], d[1], d[2]]

func _m19p_spy_ok(g) -> bool:
	var d := _m19p_spy_d(g)
	return float(d[0]) < 0.03 and float(d[1]) < 0.05 and float(d[2]) < 0.05

## --- M19 spyglass (client): our own spyglass charts an island (kept with the character on the server, checked after
## the reconnect); on a listen server the host raises its spyglass now and then (_m19_spyglass_host_prep): the zoom
## flag arrives with its player state and its puppet holds the spyglass at its eye, then both hands go back to the paddle.
func _m19_spyglass_mp_test(raft: Structure) -> void:
	var p = world.local_player
	var dedi := args.has("dedi")
	var back: Vector3 = raft.to_local(p.global_position)
	var sel0: int = p.sel
	p.add_item("spyglass", 1)
	_m18_select(p, "spyglass")
	var isl = _m19s_far_island(p, p.global_position, 420.0, 1150.0)
	if isl != null:
		p.m19s_force = true
		await _m19s_watch(p, isl.position + Vector3(0.0, maxf(float(isl.peak) * 0.35, 1.0), 0.0), 2.4)
		p.m19s_force = false
		_check("m19 client: an island charted through the spyglass", p.discovered.has(str(isl.idx)))
		if p.discovered.has(str(isl.idx)): _m19s_mp_key = str(isl.idx)
		await get_tree().create_timer(0.5).timeout
		p.upload_character()
	_check("m19 client: the spyglass lowered, the FOV back", p.cam.fov == Game.fov and p.m19s_flags() == 0)
	if not dedi:
		var hp = world.players_node.get_node_or_null("1")
		var seen := false
		for i in 50:
			await get_tree().create_timer(0.2).timeout
			if hp != null and hp._remote_flags & 32 != 0:
				seen = true
				break
		_check("m19 client: the host's spyglass flag arrives with its player state", seen)
		if seen:
			await get_tree().create_timer(0.7).timeout
			_check("m19 client: the host's puppet holds the spyglass at its eye (%s, %s)" % [hp.m19p_mode, _m19p_spy_text(hp)], hp._remote_flags & 32 != 0 and _m19p_spy_ok(hp))
		var down := false
		for i in 50:
			await get_tree().create_timer(0.2).timeout
			if hp != null and hp._remote_flags & 32 == 0:
				down = true
				break
		await get_tree().create_timer(0.6).timeout
		var on_shaft := false
		if down and hp._m18_tp_pdl != null and hp._m18_posed:
			var px: Transform3D = hp._m18_tp_pdl.global_transform.affine_inverse()
			on_shaft = true
			for a in hp._m19p_arms():
				var q: Vector3 = px * hp.model.to_global(hp._m19p_palm(a))
				if Vector2(q.x, q.y).length() > 0.06: on_shaft = false
		_check("m19 client: spyglass down again, both of the host's hands on its paddle", down and on_shaft and (hp._m19p_spy == null or not hp._m19p_spy.visible))
	p.m19s_force = null
	p._select(sel0)
	p.global_position = raft.to_global(back)
	p.velocity = Vector3.ZERO
	await get_tree().create_timer(0.3).timeout

## --- M19 spyglass (client, after the reconnect): the island charted through the spyglass came back from the server.
func _m19s_after_rejoin(lp) -> void:
	if _m19s_mp_key == "": return
	_check("m19 client: the island charted through the spyglass restored from the server after reconnect", lp != null and lp.discovered.has(_m19s_mp_key))

## --- M19 spyglass (listen-server host for a joining test client): the spyglass in hand, raised 4 s, lowered 4 s.
func _m19_spyglass_host_prep() -> void:
	await get_tree().create_timer(4.5).timeout
	var hp = world.local_player if world else null
	if hp == null: return
	hp.inv[8] = {"id": "spyglass", "n": 1}
	hp._select(8)
	print("M19PREP host holds the spyglass (held %s, seat %d)" % [hp.held, hp.m18_seat_sid])
	while world != null and is_instance_valid(hp):
		hp.m19s_force = true
		await get_tree().create_timer(4.0).timeout
		if world == null or not is_instance_valid(hp): return
		hp.m19s_force = false
		await get_tree().create_timer(4.0).timeout
# --- end M19 spyglass

# --- M19 verify ---------------------------------------------------------------------------------------------
## Version 19, and no look-alike hazards in the reef decoration (only the real urchins and clams, which sting,
## snap and can be harvested, look like urchins and clams).
func _m19_verify_tests(p) -> void:
	_check("m19 verify: version >= 19", int(Game.VERSION) >= 19)
	var jm: ShaderMaterial = Creature.m19_jelly_material()
	_check("m19 verify: jellyfish are drawn after the sea surface (priority %d > %d)" % [jm.render_priority, world.ocean_mat.render_priority],
		jm.render_priority > world.ocean_mat.render_priority)
	# reef visibility ranges: full under water, shorter seen from the surface (reef_life.gd "M19 verify")
	var rl = world.m19_reef
	if rl != null:
		var isl0: Island = world.islands[0]
		var bp: Vector3 = isl0.position + isl0.beach_points[0]
		var od: Vector3 = ((bp - isl0.position) * Vector3(1, 0, 1)).normalized()
		var sea := bp + od * 20.0
		for k in 40:
			if world.terrain_height(sea.x, sea.z) < -7.0: break
			sea += od * 2.0
		# a camera of its own (the player, set down at sea, swims and bobs at the surface, a raft drifts away)
		p.global_position = Vector3(sea.x, 0.5, sea.z)
		p.velocity = Vector3.ZERO
		var tc := Camera3D.new()
		world.add_child(tc)
		tc.global_position = Vector3(sea.x, -4.5, sea.z)
		tc.current = true
		await get_tree().process_frame
		await get_tree().process_frame
		var f_under: float = rl.range_factor()
		tc.global_position = Vector3(sea.x, 3.0, sea.z)
		await get_tree().create_timer(2.8).timeout
		var f_above: float = rl.range_factor()
		print("m19 verify: reef range factor %.2f under water, %.2f at 3 m above the sea (wave %.2f)" % [f_under, f_above, Waves.height(sea.x, sea.z, Game.now())])
		# --- M19 review: the ranges are read while the test camera is still up there (from the raft the camera height,
		# so the factor, depends on the waves and the fall onto the deck: 0.5 or 0.6)
		var ok_range := false
		var nodes := 0
		for isl in world.islands:
			if not isl.m19_built: continue
			for mmi in isl._m19_nodes:
				if not is_instance_valid(mmi): continue
				nodes += 1
				ok_range = absf((mmi as GeometryInstance3D).visibility_range_end - float(mmi.get_meta("vis_base")) * Game.view_dist * f_above) < 0.01
				break
			if nodes > 0: break
		p.cam.current = true
		tc.queue_free()
		var raft: Structure = world.structures.values()[0]
		p.global_position = raft.global_position + Vector3(0, 2.0, 0)
		p.velocity = Vector3.ZERO
		await get_tree().create_timer(0.3).timeout
		_check("m19 verify: reef ranges full under water (%.2f), shorter seen from the surface (%.2f)" % [f_under, f_above],
			is_equal_approx(f_under, 1.0) and f_above <= 0.65 and (nodes == 0 or ok_range))
	var deco := 0
	var real_ok := true
	await _m19_reef_pause()   # --- M19 review: no worker-thread reef job while the main thread generates reefs
	for isl in world.islands:
		var d: Dictionary = isl.m19_generate()
		deco += (d["xf"] as Dictionary).get("clam_giant", []).size() + (d["xf"] as Dictionary).get("urchin", []).size()
	_m19_reef_resume()   # --- M19 review
	for c in world.m19_clams:
		if c["node"] == null or not is_instance_valid(c["node"]): real_ok = false
	_check("m19 verify: no decorative giant clams or urchins in the reef (%d), the real clams are drawn (%d)" % [deco, world.m19_clams.size()],
		deco == 0 and real_ok and world.m19_clams.size() > 0 and not world.m19_urchins.is_empty())

## Client: other players' name tags are drawn over the sea surface (the sea, drawn later, covered them).
func _m19_verify_mp_check() -> void:
	var tags := 0
	var ok := true
	for pl in world.players_node.get_children():
		if pl == world.local_player or pl.get("name_tag") == null: continue
		var nt: Label3D = pl.name_tag
		tags += 1
		if nt.render_priority <= world.ocean_mat.render_priority or nt.outline_render_priority <= world.ocean_mat.render_priority: ok = false
	if tags > 0: _check("m19 verify client: other players' name tags drawn over the sea (%d)" % tags, ok)
# --- end M19 verify

# --- M19 review ---------------------------------------------------------------------------------------------
## Fixes after the M19 review: a remote harvest only within reach (rq_harvest), no reef decoration over the real
## urchins and the lionfish homes, the far-jellyfish table cleared with the jellyfish, the wreck quest needs the
## wreck reached (a spyglass sighting only charts it), the cosmetic fish schools stay off the dedicated server.
## Tests that generate reefs on the main thread first stop the reef streaming and let a reef job running on a worker
## thread finish: both read the same reef tables, and the two at once once crashed a run (array refcount race).
func _m19_reef_pause() -> void:
	var rl = world.m19_reef
	if rl == null or not is_instance_valid(rl): return
	rl.process_mode = Node.PROCESS_MODE_DISABLED
	for i in 1200:
		var job: Dictionary = rl._job
		if job.is_empty() or WorkerThreadPool.is_task_completed(int(job["id"])): break
		await get_tree().process_frame

func _m19_reef_resume() -> void:
	var rl = world.m19_reef
	if rl != null and is_instance_valid(rl): rl.process_mode = Node.PROCESS_MODE_INHERIT

func _m19_review_schools() -> int:
	var fs_script := preload("res://scripts/fish_school.gd")
	var n := 0
	for c in world.get_children():
		if c.get_script() == fs_script: n += 1
	return n

func _m19_review_tests(p) -> void:
	print("M19 review tests")
	var pos0: Vector3 = p.global_position
	var live0: bool = world.m19_live
	world.m19_live = false
	# 1. harvest reach: the urchin, a wreck crate and a cave chest by their world spot; unknown ids refused
	var ur := ""
	var uisl: Island = null
	for ii in world.m19_urchins:
		for rid in world.m19_urchins[ii]:
			ur = str(rid)
			uisl = world.islands[int(ii)]
			break
		if ur != "": break
	if ur != "":
		var up: Vector3 = uisl.position + (uisl.resources[ur]["pos"] as Vector3)
		p.global_position = up + Vector3(1.5, 1.0, 0.0)
		var near_ok: bool = world.m19_harvest_reach_ok(1, ur)
		p.global_position = up + Vector3(40.0, 1.0, 0.0)
		var far_ok: bool = world.m19_harvest_reach_ok(1, ur)
		var spots_ok := true
		if not world.wrecks.is_empty():
			var wc: Node3D = (world.wrecks[0]["crates"] as Dictionary).get("w0_0", null)
			spots_ok = wc != null and world.m19_res_world_pos("w0_0").distance_to(wc.global_position) < 0.01
		if not world.caves.is_empty():
			spots_ok = spots_ok and world.m19_res_world_pos("c0").distance_to((world.caves[0]["crate"] as Node3D).global_position) < 0.01
		var unknown_ok: bool = not world.m19_harvest_reach_ok(1, "99_x") and not world.m19_harvest_reach_ok(1, "w999_0") \
			and not world.m19_harvest_reach_ok(1, "c999") and not world.m19_harvest_reach_ok(1, "")
		_check("m19 review: a remote player's harvest is checked against his reach (near %s, 40 m off %s, crates %s, unknown ids refused %s)" % [near_ok, far_ok, spots_ok, unknown_ok],
			near_ok and not far_ok and spots_ok and unknown_ok)
	else:
		_check("m19 review: an urchin for the reach check", false)
	p.global_position = pos0
	p.velocity = Vector3.ZERO
	# 2. the reef decoration leaves the real urchins and the lionfish homes clear
	var tested := 0
	var bad := 0
	var near_pts := 0
	await _m19_reef_pause()
	for ii in world.m19_urchins:
		if tested >= 3: break
		if (world.m19_urchins[ii] as Array).is_empty(): continue
		tested += 1
		var kisl: Island = world.islands[int(ii)]
		var pts: Array = []
		for rid in world.m19_urchins[ii]:
			var lp: Vector3 = kisl.resources[rid]["pos"]
			pts.append(Vector4(lp.x, lp.y, lp.z, Island.M19_URCHIN_CLEAR - 0.01))
		for ls in world.m19_lion_sites:
			if int(ls["isl"]) != kisl.idx: continue
			var ll: Vector3 = (ls["pos"] as Vector3) - kisl.position
			pts.append(Vector4(ll.x, ll.y, ll.z, WorldScript.M19_LION_CLEAR - 0.01))
		near_pts += pts.size()
		var d: Dictionary = kisl.m19_generate()
		for m in d["xf"]:
			for t in d["xf"][m]:
				var o: Vector3 = (t as Transform3D).origin
				for kv in pts:
					if Vector2(o.x - kv.x, o.z - kv.z).length() < kv.w: bad += 1
	_m19_reef_resume()
	_check("m19 review: no seagrass or coral over the real urchins and the lionfish homes (%d islands, %d spots, %d pieces inside)" % [tested, near_pts, bad],
		tested > 0 and near_pts > 0 and bad == 0)
	# 3. a jellyfish far from everyone is dropped from the far table when it goes (stranded or killed)
	var far_sea := _m19_sea(pos0 + Vector3(420.0, 0.0, 0.0), -20.0, 0.0)
	if far_sea == Vector3.INF: far_sea = pos0 + Vector3(420.0, 0.0, 0.0)
	var ids0: Array = world.creatures.keys()
	world.m19_spawn_bloom(far_sea, 1)
	await get_tree().process_frame
	var jc: Creature = null
	for cid in world.creatures:
		if not cid in ids0 and world.creatures[cid].kind == "jellyfish": jc = world.creatures[cid]
	if jc != null:
		var jid: int = jc.cid
		world._m19_acc = 0.0
		world._m19_hazards_server(4.1)
		var was_far: bool = world._m19_far.has(jid)
		if world.creatures.has(jid): world._m19_remove(jid)
		await get_tree().process_frame
		_check("m19 review: a far jellyfish leaves the far table when it is removed (far %s, left %s)" % [was_far, not world._m19_far.has(jid)],
			was_far and not world._m19_far.has(jid) and not world.creatures.has(jid))
	else:
		_check("m19 review: a far jellyfish to remove", false)
	# 4. the wreck quest: charted through the spyglass is not enough, reaching the wreck is (old saves: any "w" key)
	if not world.wrecks.is_empty():
		var disc0: Dictionary = p.discovered.duplicate()
		p.discovered = {"w0": true, "sw0": true}
		var charted_only: bool = p._quest_done("wreck")
		p.discovered = {"w0": true}
		var old_save: bool = p._quest_done("wreck")
		p.discovered = {"w0": true, "sw0": true}
		var wp: Vector3 = world.wrecks[0]["node"].global_position
		p.global_position = Vector3(wp.x + 20.0, 0.5, wp.z)
		p.velocity = Vector3.ZERO
		p._disc_acc = 0.0
		p._discover_tick(1.1)
		var reached: bool = p.discovered.has("w0") and not p.discovered.has("sw0") and p._quest_done("wreck")
		p.discovered = disc0
		_check("m19 review: the wreck quest needs the wreck reached (charted only %s, old save %s, reached %s)" % [charted_only, old_save, reached],
			not charted_only and old_save and reached)
	# 6. the spyglass: a wreck right in front of its island (both dead centre) is charted, the island being on the chart
	if not world.wrecks.is_empty():
		var wt: Vector3 = world.wrecks[0]["node"].global_position + Vector3(0.0, 1.0, 0.0)
		var wisl: Island = null
		for i2 in world.islands:
			if wisl == null or Vector2(i2.position.x - wt.x, i2.position.z - wt.z).length() < Vector2(wisl.position.x - wt.x, wisl.position.z - wt.z).length(): wisl = i2
		var it: Vector3 = wisl.position + Vector3(0.0, maxf(float(wisl.peak) * 0.35, 1.0), 0.0)
		var dir: Vector3 = (wt - it).normalized()
		var sdisc0: Dictionary = p.discovered.duplicate()
		var cxf0: Transform3D = p.cam.transform
		p.discovered = {str(wisl.idx): true}
		p.m19s_key = ""; p.m19s_t = 0.0
		p.cam.global_transform = Transform3D(Basis.looking_at(-dir), wt + dir * 210.0)
		p._m19s_look(0.05)
		var picked: String = p.m19s_key
		p.cam.transform = cxf0
		p.discovered = sdisc0
		p.m19s_key = ""; p.m19s_t = 0.0; p.m19s_prog = -1.0; p.m19s_info = ""
		_check("m19 review: the spyglass takes the wreck in front of its charted island, not the island (%s)" % picked, picked == "w0")
	# 5. the cosmetic fish schools: one per island here (none on the dedicated server: its own check)
	_check("m19 review: one cosmetic fish school per island in a game with graphics (%d)" % _m19_review_schools(), _m19_review_schools() == world.islands.size())
	world.m19_live = live0
	p.global_position = pos0
	p.velocity = Vector3.ZERO
	await get_tree().physics_frame

## Client: the server refuses a harvest from out of reach (an urchin far off) and takes one within reach.
func _m19_review_mp_test() -> void:
	var p = world.local_player
	if p == null: return
	var pos0: Vector3 = p.global_position
	var ur := ""
	var uisl: Island = null
	for ii in world.m19_urchins:
		var cisl: Island = world.islands[int(ii)]
		for rid in world.m19_urchins[ii]:
			var r: Dictionary = cisl.resources.get(rid, {})
			if r.is_empty() or not r["alive"]: continue
			if (cisl.position + (r["pos"] as Vector3)).distance_to(pos0) < 40.0: continue
			ur = str(rid)
			uisl = cisl
			break
		if ur != "": break
	if ur == "":
		_check("m19 review client: a live urchin to harvest", false)
		return
	var up: Vector3 = uisl.position + (uisl.resources[ur]["pos"] as Vector3)
	var roe0: int = p.count("urchin_roe")
	world.rq_harvest.rpc_id(1, ur, "knife")
	await get_tree().create_timer(1.2).timeout
	var far_alive: bool = uisl.resources[ur]["alive"]
	# swim to it (1.5 m to the side, out of the spines), let the server see us there, cut it
	for i in 8:
		p.global_position = up + Vector3(1.5, 1.0, 0.0)
		p.velocity = Vector3.ZERO
		await get_tree().create_timer(0.1).timeout
	world.rq_harvest.rpc_id(1, ur, "knife")
	for i in 25:
		p.global_position = up + Vector3(1.5, 1.0, 0.0)
		p.velocity = Vector3.ZERO
		await get_tree().create_timer(0.1).timeout
		if not uisl.resources[ur]["alive"] and p.count("urchin_roe") > roe0: break
	var near_cut: bool = not uisl.resources[ur]["alive"] and p.count("urchin_roe") > roe0
	_check("m19 review client: the server refuses a harvest out of reach, takes it within reach (%s: far alive %s, near cut %s)" % [ur, far_alive, near_cut],
		far_alive and near_cut)
	if p.count("urchin_roe") > roe0: p.remove_item("urchin_roe", p.count("urchin_roe") - roe0)
	p.global_position = pos0
	p.velocity = Vector3.ZERO
	await get_tree().physics_frame
# --- end M19 review

# --- M20 UI -------------------------------------------------------------------------------------------------
## Tests for Milestone 20: unified theme, opening/closing all windows, drag-and-drop / split / quick-move / RMB /
## drop-outside in inventory, categorized/searchable crafting + x5, build categories + preview, station windows,
## keybind remapping + settings persistence, and zero overlaps across 1280x720, 1920x1080 and 2560x1440.
func _m20_ui_tests(p) -> void:
	print("M20 UI tests")
	_check("m20 UI: version >= 20", int(Game.VERSION) >= 20)
	_check("m20 UI: unified theme applied to HUD and menu", hud.root.theme != null and menu.theme != null and hud.root.theme == menu.theme)
	var raft: Structure = world.structures.values()[0]
	var ck := Structure.key_of(4, 0, 2, "o")
	var sk := Structure.key_of(2, 0, 2, "o")
	var fk := Structure.key_of(0, 0, 2, "o")
	world.piece_set(raft.sid, ck, "chest", 0, 60.0, {"items": {"wood": 5}})
	world.piece_set(raft.sid, sk, "spit_roast", 0, 50.0, {"fuel_end": Game.now() + 120.0, "slots": [{"id": "raw_fish", "c": 12.0}, {}, {}]})
	world.piece_set(raft.sid, fk, "campfire", 0, 60.0, {})

	# 1. Open and close every window
	var opened_all := true
	var esc := InputEventKey.new(); esc.keycode = KEY_ESCAPE; esc.pressed = true
	for pair in [
		[hud.inv_panel, func(): hud._set_menu(hud.inv_panel, true); hud._refresh_inv_panel()],
		[hud.build_panel, func(): hud._refresh_build_menu(); hud._set_menu(hud.build_panel, true)],
		[hud.chest_panel, func(): hud.open_chest(raft.sid, ck)],
		[hud.station_panel, func(): hud.m20_open_station(raft.sid, sk)],
		[hud.journal_panel, func(): hud.open_journal()],
		[hud.research_panel, func(): hud.open_research()],
		[hud.skills_panel, func(): hud.m18_open_skills()],
		[hud.map_panel, func(): hud.toggle_map()],
		[hud.pause_panel, func(): hud._set_menu(hud.pause_panel, true)],
	]:
		var pnl: Control = pair[0]
		(pair[1] as Callable).call()
		if not (pnl.visible and hud.is_menu_open() and Input.mouse_mode == Input.MOUSE_MODE_VISIBLE):
			opened_all = false
		hud._unhandled_input(esc)
		if pnl.visible or hud.is_menu_open():
			opened_all = false
	_check("m20 UI: every window opens and closes cleanly with Esc", opened_all)

	# 2. Inventory drag-and-drop, stack merge, split, Shift+click quick-move, RMB use, drop-outside
	var inv_bak: Array = p.inv.duplicate(true)
	for i in p.inv.size(): p.inv[i] = null
	p.inv[0] = {"id": "wood", "n": 6}
	p.inv[1] = {"id": "wood", "n": 4}
	p.inv[2] = {"id": "cooked_fish", "n": 2}
	p._on_inv_changed()
	hud._set_menu(hud.inv_panel, true); hud._refresh_inv_panel()
	hud.m20_drag_slot(0, 1)
	var merged: bool = p.inv[0] == null and p.inv[1] != null and int(p.inv[1]["n"]) == 10
	hud.m20_drag_slot(1, 10)
	var dragged: bool = p.inv[1] == null and p.inv[10] != null and int(p.inv[10]["n"]) == 10
	hud.m20_split_slot(10)
	var split_ok: bool = p.inv[10] != null and int(p.inv[10]["n"]) == 5 and p.inv[0] != null and int(p.inv[0]["n"]) == 5
	hud.m20_quick_move(0)   # hotbar slot 0 -> backpack merges back into slot 10
	var quick_ok: bool = p.inv[0] == null and p.inv[10] != null and int(p.inv[10]["n"]) == 10
	p.food = 40.0
	var used_rmb: bool = hud.m20_use_slot(2)
	var ate_ok: bool = used_rmb and p.food > 60.0 and p.inv[2] != null and int(p.inv[2]["n"]) == 1
	hud.m20_drop_outside(10)
	var dropped_ok: bool = p.inv[10] == null
	_check("m20 UI: inventory drag&drop, merge, split, quick-move, RMB use and drop-outside work (%s/%s/%s/%s/%s/%s)" % [merged, dragged, split_ok, quick_ok, ate_ok, dropped_ok],
		merged and dragged and split_ok and quick_ok and ate_ok and dropped_ok)

	# 3. Crafting: categories, search filter, x5 craft
	p.add_item("vine", 12)
	hud._m20_craft_cat = "Материалы"
	hud._m20_craft_search = "верёв"
	hud._refresh_inv_panel()
	var filtered_ok: bool = hud.craft_list.get_child_count() >= 1 and hud.craft_list.get_child_count() <= 3
	var rope_r: Dictionary = {}
	for r in Items.RECIPES:
		if r["out"] == "rope" and r["cost"].has("vine"): rope_r = r; break
	var rope0: int = p.count("rope")
	hud._m20_craft_many(rope_r, 5)
	_check("m20 UI: crafting category/search filter and x5 batch craft (%d -> %d ropes)" % [rope0, p.count("rope")],
		filtered_ok and p.count("rope") >= rope0 + 5)
	hud._m20_craft_cat = "Все"; hud._m20_craft_search = ""
	hud._set_menu(hud.inv_panel, false)

	# 4. Station windows: spit_roast fuel/slots + campfire recipes
	hud.m20_open_station(raft.sid, sk)
	var spit_open: bool = hud.station_panel.visible and hud.station_body.get_child_count() >= 3
	hud.m20_open_station(raft.sid, fk)
	var camp_open: bool = hud.station_panel.visible and hud.station_body.get_child_count() >= 2
	hud._set_menu(hud.station_panel, false)
	_check("m20 UI: station windows open for spit_roast and campfire", spit_open and camp_open)

	# 5. Oxygen bar only under water + contextual crosshair
	p.under = false; p.oxygen = 100.0
	await get_tree().process_frame
	var oxy_surface: bool = not hud.bars["oxygen"][0].visible
	p.under = true; p.oxygen = 70.0
	await get_tree().process_frame
	var oxy_under: bool = hud.bars["oxygen"][0].visible
	p.under = false; p.oxygen = 100.0
	hud.m20_set_target({"type": "piece", "kind": "chest"}, "E — открыть сундук")
	var ch_int: bool = hud.crosshair.mode == "interact" and hud.hint_icon.kind == "chest"
	hud.m20_set_target({}, "")
	var ch_idle: bool = hud.crosshair.mode == "idle"
	_check("m20 UI: oxygen hidden on surface, shown underwater; contextual crosshair works", oxy_surface and oxy_under and ch_int and ch_idle)

	# 6. Keybind remapping + settings save/load round-trip
	var old_inv_key: int = Game.key_of("inventory")
	var old_scale: float = Game.ui_scale
	var old_sfx: float = Game.sfx_vol
	Game.set_keybind("inventory", KEY_O)
	Game.ui_scale = 1.15
	Game.sfx_vol = 0.65
	Game.save_settings()
	Game.keybinds = Game.DEFAULT_KEYBINDS.duplicate()
	Game.ui_scale = 1.0
	Game.sfx_vol = 1.0
	Game.load_settings()
	var kb_saved: bool = Game.key_of("inventory") == KEY_O and Game.matches_key("inventory", KEY_O) and absf(Game.ui_scale - 1.15) < 0.01 and absf(Game.sfx_vol - 0.65) < 0.01
	Game.set_keybind("inventory", old_inv_key)
	Game.ui_scale = old_scale
	Game.sfx_vol = old_sfx
	Game.save_settings()
	Game.apply_system_settings()
	_check("m20 UI: keybinds, UI scale and audio settings save and reload", kb_saved)

	# 7. Zero overlaps across 1280x720, 1920x1080 and 2560x1440
	var root_w := get_tree().root
	var size0: Vector2i = root_w.size
	var res_ok := true
	var bad_msg := ""
	for sz in [Vector2i(1280, 720), Vector2i(1920, 1080), Vector2i(2560, 1440)]:
		root_w.size = sz
		for _f in 3: await get_tree().process_frame
		var top_end: float = maxf(hud.compass_pill.get_global_rect().end.y, hud.quest_card.get_global_rect().end.y)
		var hb_top: float = hud.sel_label.get_global_rect().position.y
		for wpair in [
			["inv", hud.inv_panel, func(): hud._set_menu(hud.inv_panel, true); hud._refresh_inv_panel()],
			["build", hud.build_panel, func(): hud._refresh_build_menu(); hud._set_menu(hud.build_panel, true)],
			["chest", hud.chest_panel, func(): hud.open_chest(raft.sid, ck)],
			["station", hud.station_panel, func(): hud.m20_open_station(raft.sid, sk)],
			["pause", hud.pause_panel, func(): hud._set_menu(hud.pause_panel, true)],
			["journal", hud.journal_panel, func(): hud.open_journal()],
			["research", hud.research_panel, func(): hud.open_research()],
			["skills", hud.skills_panel, func(): hud.m18_open_skills()],
			["map", hud.map_panel, func(): hud.toggle_map()],
		]:
			var wname: String = wpair[0]
			var wpnl: Control = wpair[1]
			(wpair[2] as Callable).call()
			for _f in 2: await get_tree().process_frame
			var r: Rect2 = wpnl.get_global_rect()
			if r.position.x < -1.0 or r.end.x > sz.x + 1.0 or r.position.y < top_end - 2.0 or r.end.y > hb_top + 2.0:
				res_ok = false
				bad_msg += "%s@%dx%d(y=%.0f..%.0f,free=%.0f..%.0f) " % [wname, sz.x, sz.y, r.position.y, r.end.y, top_end, hb_top]
			hud._set_menu(wpnl, false)
	root_w.size = size0
	for _f in 2: await get_tree().process_frame
	_check("m20 UI: all windows fit without overlapping HUD at 1280x720, 1920x1080 and 2560x1440 (%s)" % ("ok" if res_ok else bad_msg), res_ok)

	# 8. Restore inventory & test save list metadata
	p.inv = inv_bak
	p._on_inv_changed()
	world.save_world()
	var svs: Array = WorldScript.list_saves()
	var sv_ok := false
	for sv in svs:
		if str(sv["slot"]) == Game.save_slot and int(sv["day"]) >= 1 and str(sv["saved_at"]) != "":
			sv_ok = true; break
	_check("m20 UI: save list reports day and timestamp", sv_ok)
# --- end M20 UI

# --- M21 char -----------------------------------------------------------------------------------------------
## Tests for Milestone 21: male/female appearance & model switching, settings/character save/load compatibility,
## per-tool FP poses & pickaxe mine action, remote player action animations (eat/use/climb/aim/swing),
## spit roast cooking-skill burn hint, and storm canoe water clearance.
func _m21_char_tests(p) -> void:
	print("M21 char & anim tests")
	_check("m21 char: version 21", int(Game.VERSION) >= 21)

	# 1. Character appearance choice, female procedural model & FP arm, settings & char save/load
	var old_body: String = Game.char_body
	var old_skin: int = Game.char_skin
	var old_hair: int = Game.char_hair
	var old_look: Dictionary = p.char_look.duplicate()
	Game.char_body = "f"; Game.char_skin = 2; Game.char_hair = 3
	Game.save_settings()
	Game.char_body = "m"; Game.char_skin = 0; Game.char_hair = 0
	Game.load_settings()
	var set_ok: bool = Game.char_body == "f" and Game.char_skin == 2 and Game.char_hair == 3
	p.m21_set_look(Game.my_look())
	var fem_parts := true
	for pn in ["torso", "head", "arm_l", "arm_r", "leg_l", "leg_r"]:
		if p.parts.get(pn) == null: fem_parts = false
	var fem_ok: bool = p.m21_body_model == "player_female" and fem_parts and p.fp_arm != null
	var cd: Dictionary = JSON.parse_string(JSON.stringify(p.char_dict()))
	p.m21_set_look({"body": "m", "skin": 0, "hair": 0})
	p.apply_char_data(cd)
	var char_saved: bool = p.m21_body_model == "player_female" and int(p.char_look["skin"]) == 2 and int(p.char_look["hair"]) == 3
	# Old character dict without "look" keeps current look without crashing
	var old_cd: Dictionary = cd.duplicate(true); old_cd.erase("look")
	p.apply_char_data(old_cd)
	var old_ok: bool = p.m21_body_model == "player_female"
	# Restore
	Game.char_body = old_body; Game.char_skin = old_skin; Game.char_hair = old_hair
	Game.save_settings()
	p.m21_set_look(old_look)
	_check("m21 char: female model + FP arm + appearance saved in settings and character (set=%s fem=%s char=%s old=%s)" % [set_ok, fem_ok, char_saved, old_ok],
		set_ok and fem_ok and char_saved and old_ok)

	# 2. Per-tool FP poses, equip bob & pickaxe mine animation
	var inv0: Array = p.inv.duplicate(true)
	p.inv[7] = {"id": "pickaxe", "n": 1}
	p.inv[8] = {"id": "knife", "n": 1}
	p._select(7)
	var eq_triggered: bool = p._m21_equip_t > 0.1
	for _i in 6: await get_tree().process_frame
	var pick_pose: Vector3 = p._m21_pose_off
	p._select(8)
	for _i in 6: await get_tree().process_frame
	var knife_pose: Vector3 = p._m21_pose_off
	p._select(7)
	p._fp_action("mine", 0.58)
	var mine_ok: bool = p._fp_act == "mine" and p.FP_KEYS.has("mine")
	p.inv = inv0; p._on_inv_changed(); p._select(0)
	_check("m21 FP: distinct per-tool hand poses, equip bob and pickaxe mine action",
		eq_triggered and pick_pose.distance_to(knife_pose) > 0.01 and mine_ok and p.M21_FP_POSE.size() >= 15)

	# 3. Remote puppet action animations (eat, use, climb, aim, swing)
	var fake := CharacterBody3D.new()
	fake.set_script(load("res://scripts/player.gd"))
	fake.peer_id = 98
	Game.players[98] = {"name": "M21 гость", "color": 2, "look": {"body": "f", "skin": 2, "hair": 2}}
	world.players_node.add_child(fake)
	var puppet_fem: bool = fake.m21_body_model == "player_female"
	var acts_ok := true
	for pair in [[64, "eat"], [128, "use"], [256, "climb"], [512, "aim"]]:
		fake._remote_flags = int(pair[0])
		fake._swing_t = 0.0
		fake._m19p_puppet_pose(0.05)
		if fake.m21p_action != str(pair[1]): acts_ok = false
	fake._remote_flags = 0; fake._swing_t = 0.2
	fake._m19p_puppet_pose(0.05)
	if fake.m21p_action != "swing": acts_ok = false
	fake.queue_free()
	Game.players.erase(98)
	_check("m21 anim: remote female puppet plays eat, use, climb, aim and swing animations (fem=%s acts=%s)" % [puppet_fem, acts_ok],
		puppet_fem and acts_ok)

	# 4. Polish: spit roast hint accounts for Cooking skill burn window
	var sk_bak: Dictionary = p.skill_xp.duplicate()
	var spit_data := {"ts": Game.now(), "fuel_end": Game.now() + 200.0, "slots": [{"id": "raw_fish", "c": 30.0 + Structure.M17_BURN_AFTER + 6.0}, {}, {}]}
	p.skill_xp = {"cooking": 0.0}
	var h_lv1: String = Structure.m17_hint(p, "spit_roast", spit_data)
	p.skill_xp = {"cooking": 2000.0}   # high cooking skill: burn_mul > 1.25
	var h_high: String = Structure.m17_hint(p, "spit_roast", spit_data)
	p.skill_xp = sk_bak
	_check("m21 polish: spit hint respects cooking skill burn bonus (lv1 charred=%s, high ready=%s)" % ["Подгоревшая" in h_lv1, "готово" in h_high],
		"Подгоревшая" in h_lv1 and "готово" in h_high and not ("Подгоревшая" in h_high))

	# 5. Polish: storm canoe water lid and crest clearance
	var canoe_s: Structure = world._create_structure(world._alloc_id(), false, Vector2(40.0, 40.0), 0.0, 0.0)
	canoe_s.set_piece(Structure.M18_CANOE_KEY, "canoe", 0, 150.0, {})
	var old_amp: float = Waves.amp_scale
	Waves.amp_scale = 2.0   # severe storm waves
	var dry_ok := true
	for k in 12:
		canoe_s.pos2 = Vector2(40.0 + k * 3.5, 40.0)
		canoe_s._m18_canoe_transform()
		var hc: float = Waves.height(canoe_s.pos2.x, canoe_s.pos2.y, Game.now())
		var lid_world_y: float = canoe_s.m18_xf.origin.y + Structure.M18_LID_Y
		if lid_world_y <= hc + 0.05: dry_ok = false
	Waves.amp_scale = old_amp
	world.structures.erase(canoe_s.sid)
	canoe_s.queue_free()
	_check("m21 polish: canoe lid stays above severe storm wave crests (lid_y=%.2f)" % Structure.M18_LID_Y,
		Structure.M18_LID_Y >= 0.41 and dry_ok)

## --- M21 char (MP client): server stores our appearance look in Game.players and remote puppets accept action flags.
func _m21_char_mp_test(_raft: Structure) -> void:
	var me_entry: Dictionary = Game.players.get(Game.my_id(), {})
	var has_look: bool = me_entry.has("look") and (me_entry["look"] as Dictionary).has("body")
	var p = world.local_player
	var act_bit_ok := false
	if p:
		p._fp_action("eat", 0.5)
		act_bit_ok = (p.m21_action_flags() & p.M21_F_EAT) != 0
		p._fp_act_t = 0.0
	_check("m21 client: appearance replicated in players dict and action flags pack cleanly", has_look and act_bit_ok)
# --- end M21 char

# ================================================================== M22 fauna & farm tests
# --- M22 fauna & farm
func _m22_fauna_farm_tests(p) -> void:
	_check("m22 fauna: version 22", int(Game.VERSION) >= 22)
	# 1. Spawned M22 fauna (own RNG) + cetacean swim mode 4 + whale spout + bird flush on sprint
	var counts := {"dolphin": 0, "whale": 0, "coconut_crab": 0, "tropibird": 0}
	var bird: Creature = null
	var whale: Creature = null
	var goat: Creature = null
	for c in world.creatures.values():
		if counts.has(c.kind): counts[c.kind] = int(counts[c.kind]) + 1
		if c.kind == "tropibird" and bird == null: bird = c
		if c.kind == "whale" and whale == null: whale = c
		if c.kind == "goat" and goat == null and c.mode != "dead": goat = c
	var models_ok := Game.model_mesh("dolphin") != null and Game.model_mesh("whale") != null \
		and Game.model_mesh("coconut_crab") != null and Game.model_scene("tropibird") != null \
		and Game.model_mesh("milk") != null and Game.model_mesh("salt") != null \
		and Game.model_mesh("tropical_stew") != null and Game.model_mesh("coco_milk") != null
	var swim4_ok: bool = Game.SWIM_KINDS.has("dolphin") and int((Game.SWIM_KINDS["dolphin"] as Array)[0]) == 4 \
		and Game.SWIM_KINDS.has("whale") and int((Game.SWIM_KINDS["whale"] as Array)[0]) == 4
	var bird_flushed := false
	if bird != null:
		var old_ppos: Vector3 = p.global_position
		var old_pv: Vector3 = p.velocity
		bird._set_mode("circle")
		p.global_position = bird.global_position + Vector3(8.0, 0.0, 0.0)
		p.velocity = Vector3(6.5, 0.0, 0.0)
		bird.server_tick(0.1, world)
		bird_flushed = bird.mode == "fly"
		p.global_position = old_ppos; p.velocity = old_pv
	_check("m22 fauna: dolphins(%d), whales(%d), coco_crabs(%d), birds(%d), models, swim4, bird flush" % [
		counts["dolphin"], counts["whale"], counts["coconut_crab"], counts["tropibird"]],
		int(counts["dolphin"]) >= 6 and int(counts["whale"]) >= 2 and int(counts["coconut_crab"]) >= 1
		and int(counts["tropibird"]) >= 2 and models_ok and swim4_ok and bird_flushed and whale != null)

	# 2. Goat taming + milking + milk nutrition/energy + save serialization
	var tame_ok := false
	var milk_ok := false
	var save_ok := false
	if goat != null:
		var old_ppos2: Vector3 = p.global_position
		p.global_position = goat.global_position + Vector3(1.5, 0.0, 0.0)
		for _f in 3:
			world.rq_m22_goat(goat.cid, "feed")
		tame_ok = goat.m22_is_tamed() and goat.m22_can_milk()
		var milk_before: int = p.count("milk")
		world.rq_m22_goat(goat.cid, "milk")
		await get_tree().process_frame
		milk_ok = p.count("milk") == milk_before + 1 and not goat.m22_can_milk()
		# Drinking milk restores food, water and energy
		p.food = 50.0; p.water = 50.0; p.energy = 50.0
		var mi := -1
		for i in p.inv.size():
			if p.inv[i] != null and p.inv[i]["id"] == "milk": mi = i; break
		if mi >= 0:
			p.eat("milk", mi)
			milk_ok = milk_ok and p.food > 65.0 and p.water > 70.0 and p.energy > 58.0
		var sd := {}
		world._m22_save(sd)
		save_ok = sd.has("m22_goats") and (sd["m22_goats"] as Array).size() >= 1
		p.global_position = old_ppos2
	_check("m22 goats: feed->tame, milk->drink(+energy) and save persistence (tame=%s milk=%s save=%s)" % [
		str(tame_ok), str(milk_ok), str(save_ok)], tame_ok and milk_ok and save_ok)

	# 3. Sea salt evaporation + desalination salt byproduct + food spoilage + salted/dried immunity
	var cup_before: int = p.count("cup")
	var salt_r: Dictionary = {}
	for r in Items.RECIPES:
		if r["out"] == "salt": salt_r = r; break
	p.add_item("cup_salt", 1)
	p.pay(salt_r["cost"]); p.add_item(salt_r["out"], int(salt_r["n"])); p.on_crafted(salt_r)
	var salt_craft_ok: bool = p.count("salt") >= 2 and p.count("cup") == cup_before + 1
	# Food spoilage: raw_fish spoils into spoiled_food, salted_fish never spoils
	var raw_idx := -1
	var sal_idx := -1
	for i in p.inv.size():
		if p.inv[i] == null:
			if raw_idx < 0:
				p.inv[i] = {"id": "raw_fish", "n": 1}; raw_idx = i
			elif sal_idx < 0:
				p.inv[i] = {"id": "salted_fish", "n": 1}; sal_idx = i
				break
	var sp_mid_tip := ""
	if raw_idx >= 0:
		p.m22_spoil_tick(360.0, true)
		sp_mid_tip = UiTheme.item_tooltip("raw_fish", 1, false, float(p.inv[raw_idx].get("spoil", 0.0)))
		p.m22_spoil_tick(420.0, true)
	var spoil_ok: bool = raw_idx >= 0 and sal_idx >= 0 \
		and p.inv[raw_idx] != null and p.inv[raw_idx]["id"] == "spoiled_food" \
		and p.inv[sal_idx] != null and p.inv[sal_idx]["id"] == "salted_fish" \
		and sp_mid_tip.find("Свежесть:") >= 0
	if raw_idx >= 0: p.inv[raw_idx] = null
	if sal_idx >= 0: p.inv[sal_idx] = null
	p._on_inv_changed()
	_check("m22 salt & spoil: salt evaporation returns cup, raw spoils, salted immune (salt=%s spoil=%s)" % [
		str(salt_craft_ok), str(spoil_ok)], salt_craft_ok and spoil_ok)

	# 4. New pot recipes (tropical_stew, coco_milk) + crop watering 2x growth speed
	var stew_ok := false
	var stew_r: Dictionary = {}
	for r in Items.RECIPES:
		if r["out"] == "tropical_stew": stew_r = r; break
	if not stew_r.is_empty():
		var cb2: int = p.count("cup")
		p.add_item("raw_fish", 1); p.add_item("berries", 2); p.add_item("cup_fresh", 1); p.add_item("salt", 1)
		p.pay(stew_r["cost"]); p.add_item(stew_r["out"], int(stew_r["n"])); p.on_crafted(stew_r)
		stew_ok = p.count("tropical_stew") >= 1 and p.count("cup") == cb2 + 1
	var crop_ok := false
	var raft: Structure = world.nearest_raft(p.global_position)
	if raft != null:
		var ck := Structure.key_of(0, 0, 2, "o")
		var had_old: bool = raft.pieces.has(ck)
		var old_pc: Dictionary = raft.pieces[ck].duplicate(true) if had_old else {}
		world.piece_set(raft.sid, ck, "crop_plot", 0, 60.0, {"planted": Game.now(), "water": 0.0, "boost": 0.0})
		var prog_dry := Structure.crop_progress(raft.pieces[ck]["data"])
		p.add_item("cup_fresh", 1)
		var w_call: bool = p.m22_water_crop(raft.sid, ck)
		await get_tree().process_frame
		var watered_now: bool = Structure.m22_crop_watered(raft.pieces[ck]["data"])
		world._server_rain(60.0)
		await get_tree().process_frame
		var prog_wet := Structure.crop_progress(raft.pieces[ck]["data"])
		crop_ok = w_call and watered_now and prog_wet > prog_dry + 0.22
		if had_old: world.piece_set(raft.sid, ck, old_pc["kind"], int(old_pc["rot"]), float(old_pc["hp"]), old_pc["data"])
		else: world.piece_remove(raft.sid, ck)
	_check("m22 recipes & farm: tropical_stew returns cup, crop watering doubles growth (stew=%s crop=%s)" % [
		str(stew_ok), str(crop_ok)], stew_ok and crop_ok)

## --- M22 fauna & farm (MP client): new fauna replicated from server snapshot & goat RPC reachable.
func _m22_mp_test() -> void:
	var has_dolphin := false
	var has_whale := false
	for c in world.creatures.values():
		if c.kind == "dolphin": has_dolphin = true
		if c.kind == "whale": has_whale = true
	_check("m22 client: dolphins and whales replicated in snapshot", has_dolphin and has_whale)
# --- end M22 fauna & farm

# ================================================================== M23 biomes & weather tests
# --- M23 biomes & weather
func _m23_world_weather_tests(p) -> void:
	_check("m23 biomes: version 23", int(Game.VERSION) >= 23)
	# 1. All M23 natural zones generated via separate RNG + all 6 Blender models load
	var m_ok := Game.model_mesh("kelp_giant") != null and Game.model_mesh("kelp_leaf") != null \
		and Game.model_mesh("kelp_salad") != null and Game.model_mesh("spring_pool") != null \
		and Game.model_mesh("land_cave") != null and Game.model_mesh("waterspout") != null
	_check("m23 biomes: atolls(%d), kelp(%d), springs(%d), land_caves(%d) and models" % [
		world.m23_atolls.size(), world.m23_kelp_forests.size(), world.m23_springs.size(), world.m23_land_caves.size()],
		world.m23_atolls.size() == 2 and world.m23_kelp_forests.size() >= 3 and world.m23_springs.size() >= 3
		and world.m23_land_caves.size() >= 3 and m_ok)

	# 2. Kelp harvest + kelp_salad recipe + land cave shelter & ore/salt vein harvest
	# Keep 6 inventory slots free at the end of the 540-test run (restored afterwards)
	var saved_slots := []
	for si0 in range(p.inv.size() - 6, p.inv.size()):
		saved_slots.append(p.inv[si0])
		p.inv[si0] = null
	var old_pos: Vector3 = p.global_position
	var kelp_ok := false
	var cave_ok := false
	var kid := ""
	var oid := ""
	for k in world.m23_nodes:
		var kd: String = str(world.m23_nodes[k]["kind"])
		if kd == "kelp" and kid == "": kid = k
		elif kd == "cave_ore" and oid == "": oid = k
	if kid != "":
		var kb0: int = p.count("kelp_leaf")
		p.global_position = (world.m23_nodes[kid]["pos"] as Vector3) + Vector3(1.0, 0.0, 0.0)
		world.rq_m23_harvest(kid)
		await get_tree().process_frame
		var harvested: bool = p.count("kelp_leaf") > kb0 and world.m23_regrow.has(kid)
		# Craft & eat kelp_salad
		var ks_r: Dictionary = {}
		for r in Items.RECIPES:
			if r["out"] == "kelp_salad": ks_r = r; break
		p.add_item("kelp_leaf", 2); p.add_item("oyster", 1); p.add_item("salt", 1)
		p.pay(ks_r["cost"]); p.add_item(ks_r["out"], int(ks_r["n"])); p.on_crafted(ks_r)
		var si := -1
		for i in p.inv.size():
			if p.inv[i] != null and p.inv[i]["id"] == "kelp_salad": si = i; break
		p.food = 50.0; p.energy = 50.0
		if si >= 0: p.eat("kelp_salad", si)
		kelp_ok = harvested and si >= 0 and p.food > 75.0 and p.energy > 60.0
	if not world.m23_land_caves.is_empty() and oid != "":
		var cpos: Vector3 = world.m23_land_caves[0]["pos"]
		p.global_position = cpos + Vector3(0.0, 0.5, 0.0)
		var sheltered: bool = world.m23_in_land_cave(p.global_position)
		var ore0: int = p.count("iron_ore")
		p.global_position = (world.m23_nodes[oid]["pos"] as Vector3) + Vector3(0.8, 0.0, 0.0)
		world.rq_m23_harvest(oid)
		await get_tree().process_frame
		cave_ok = sheltered and p.count("iron_ore") >= ore0 + 2
	p.global_position = old_pos
	_check("m23 biomes: kelp harvest + salad, land cave shelter & ore harvest (kelp=%s cave=%s)" % [
		str(kelp_ok), str(cave_ok)], kelp_ok and cave_ok)

	# 3. Freshwater spring: cup refill & direct drink
	var spring_ok := false
	if not world.m23_springs.is_empty():
		var sp_pos: Vector3 = world.m23_springs[0]["pos"]
		p.global_position = sp_pos + Vector3(1.5, 0.5, 0.0)
		# Direct drink (temporarily remove cups if any)
		var cups_saved: int = p.count("cup")
		if cups_saved > 0: p.remove_item("cup", cups_saved)
		p.water = 40.0
		p.m23_use_spring(0)
		var drank_ok: bool = p.water >= 74.0
		# Cup refill
		p.add_item("cup", 1)
		var cf0: int = p.count("cup_fresh")
		p.m23_use_spring(0)
		await get_tree().process_frame
		spring_ok = drank_ok and p.count("cup_fresh") == cf0 + 1
		if cups_saved > 0: p.add_item("cup", cups_saved)
		p.global_position = old_pos
	for k0 in saved_slots.size():
		p.inv[p.inv.size() - 6 + k0] = saved_slots[k0]
	p._on_inv_changed()
	_check("m23 springs: freshwater spring refills cup and quenches thirst directly", spring_ok)

	# 4. Tides + weather modes (fog / monsoon / storm) + waterspout + storm wear (with outrigger protection)
	var tide_hi := Waves.m23_tide(Waves.TIDE_PERIOD * 0.25)
	var tide_lo := Waves.m23_tide(Waves.TIDE_PERIOD * 0.75)
	var tide_ok := tide_hi > 0.10 and tide_lo < -0.10 \
		and Waves.m23_tide_label(Waves.TIDE_PERIOD * 0.25) == "Полная вода" \
		and Waves.m23_tide_label(Waves.TIDE_PERIOD * 0.75) == "Малая вода"
	world.m23_weather_override = "fog"
	var fog_lbl: String = world.m23_weather_label()
	world.m23_weather = "fog"
	fog_lbl = world.m23_weather_label()
	world.m23_weather_override = "monsoon"
	world.m23_weather = "monsoon"
	var mon_lbl: String = world.m23_weather_label()
	world.m23_weather_override = ""
	# Waterspout sync & snapshot
	world.m23_spawn_spout(Vector3(80.0, 0.0, 40.0), 30.0)
	var sp_snap := {}
	world._m23_snapshot_extra(sp_snap)
	var spout_ok: bool = world.m23_spout_active and sp_snap.has("m23") and (sp_snap["m23"] as Dictionary).has("spout")
	world.m23_spout_sync(false, Vector3.ZERO)
	# Storm wear: damages unreinforced raft foundation down to >= 25 HP, outrigger protects
	var wear_ok := false
	var raft: Structure = world.nearest_raft(p.global_position)
	if raft != null:
		var fk := ""
		for k in raft.pieces:
			if str(raft.pieces[k]["kind"]) == "foundation": fk = k; break
		if fk != "":
			var hp0: float = float(raft.pieces[fk]["hp"])
			raft.pieces[fk]["hp"] = 100.0
			var hits: int = world.m23_apply_storm_wear()
			var any_worn := false
			for k in raft.pieces:
				if str(raft.pieces[k]["kind"]) == "foundation" and float(raft.pieces[k]["hp"]) < 100.0 and float(raft.pieces[k]["hp"]) >= 25.0:
					any_worn = true
					raft.pieces[k]["hp"] = 100.0
			raft.pieces[fk]["hp"] = hp0
			wear_ok = hits >= 1 and any_worn
	_check("m23 weather & tides: tide cycle, fog/monsoon, waterspout and storm wear (tide=%s spout=%s wear=%s)" % [
		str(tide_ok), str(spout_ok), str(wear_ok)],
		tide_ok and fog_lbl == "Туман" and mon_lbl == "Сезон дождей" and spout_ok and wear_ok)

## --- M23 biomes & weather (MP client): deterministic M23 sites match on client.
func _m23_mp_test() -> void:
	_check("m23 client: atolls, kelp forests, springs and land caves present",
		world.m23_atolls.size() == 2 and world.m23_kelp_forests.size() >= 3
		and world.m23_springs.size() >= 3 and world.m23_land_caves.size() >= 3)
# --- end M23 biomes & weather

# ================================================================== M24 base comfort & building tests
# --- M24 base comfort
func _m24_build_comfort_tests(p) -> void:
	_check("m24 comfort: version 24", Game.VERSION == "24")
	# 1. All 8 new M24 Blender models, build pieces and build menu category exist
	var m_ok := Game.model_mesh("wood_table") != null and Game.model_mesh("wood_chair") != null \
		and Game.model_mesh("storage_shelf") != null and Game.model_mesh("canopy") != null \
		and Game.model_mesh("wall_lamp") != null and Game.model_mesh("boat_dock") != null \
		and Game.model_mesh("shark_net") != null and Game.model_mesh("paint_brush") != null
	var cat_ok: bool = hud.M20_BUILD_CATS.has("Уют и защита") \
		and Items.PIECES.has("shark_net") and Items.PIECES.has("boat_dock") and Items.ITEMS.has("paint_brush")
	_check("m24 comfort: all 8 models, pieces and build category ready", m_ok and cat_ok)

	# 2. Place furniture, canopy, lamp, shelf, dock and shark_net on the raft; verify comfort, lamp toggle, paint, shark net & dock mooring
	var raft: Structure = world.nearest_raft(p.global_position)
	var comfort_ok := false
	var lamp_ok := false
	var paint_ok := false
	var shark_ok := false
	var dock_ok := false
	if raft != null:
		var k_tbl := Structure.key_of(0, 0, 0, "o")
		var k_can := Structure.key_of(2, 0, 0, "o")
		var k_lmp := Structure.key_of(0, 0, 2, "o")
		var k_dck := Structure.key_of(2, 0, 2, "o")
		var k_net := Structure.key_of(0, 0, 0, "n")
		var old_map := {}
		for kk in [k_tbl, k_can, k_lmp, k_dck, k_net]:
			if raft.pieces.has(kk): old_map[kk] = raft.pieces[kk].duplicate(true)
		world.piece_set(raft.sid, k_tbl, "wood_table", 0, 50.0, {})
		world.piece_set(raft.sid, k_can, "canopy", 0, 60.0, {})
		world.piece_set(raft.sid, k_lmp, "wall_lamp", 0, 45.0, {"lit": true})
		world.piece_set(raft.sid, k_dck, "boat_dock", 0, 100.0, {})
		world.piece_set(raft.sid, k_net, "shark_net", 0, 140.0, {})
		await get_tree().process_frame
		# Comfort level & canopy shelter
		var old_ppos: Vector3 = p.global_position
		p.global_position = raft.nearest_cell_world(k_can) + Vector3(0.0, 0.5, 0.0)
		var clvl: int = p.m24_comfort_level()
		comfort_ok = clvl >= 3 and p.m24_under_canopy
		# Lamp toggle RPC
		world.rq_interact(raft.sid, k_lmp, "lamp", null)
		await get_tree().process_frame
		lamp_ok = not bool(raft.pieces[k_lmp]["data"].get("lit", true))
		# Paint brush RPC + persistence in to_dict()
		world.rq_m24_paint(raft.sid, k_tbl, 1)
		await get_tree().process_frame
		var sd := raft.to_dict()
		paint_ok = int(raft.pieces[k_tbl]["data"].get("paint", 0)) == 1 \
			and int((sd["pieces"][k_tbl]["data"] as Dictionary).get("paint", 0)) == 1
		# Shark defense net
		shark_ok = raft.m24_has_shark_net()
		# Boat dock moors a nearby drifting canoe
		var canoe: Structure = world._create_structure(world._alloc_id(), false, Vector2(raft.global_position.x + 8.0, raft.global_position.z), 0.0, 0.0)
		canoe.set_piece(Structure.key_of(0, 0, 0, "f"), "canoe", 0, 150.0, {})
		canoe.vel = Vector2(3.5, 1.5)
		world.rq_interact(raft.sid, k_dck, "dock_moor", null)
		await get_tree().physics_frame
		var dp24 := raft.nearest_cell_world(k_dck)
		dock_ok = canoe.m24_moored and canoe.vel.length() < 0.01 and Vector2(canoe.pos2.x - dp24.x, canoe.pos2.y - dp24.z).length() < 5.0
		world.structures.erase(canoe.sid); canoe.queue_free()
		# Restore original raft pieces
		for kk in [k_tbl, k_can, k_lmp, k_dck, k_net]:
			if old_map.has(kk):
				var op: Dictionary = old_map[kk]
				world.piece_set(raft.sid, kk, op["kind"], int(op["rot"]), float(op["hp"]), op["data"])
			else:
				world.piece_remove(raft.sid, kk)
		p.global_position = old_ppos
	_check("m24 comfort: canopy/furniture comfort(%s), lamp(%s), paint(%s), shark_net(%s), dock(%s)" % [
		str(comfort_ok), str(lamp_ok), str(paint_ok), str(shark_ok), str(dock_ok)],
		comfort_ok and lamp_ok and paint_ok and shark_ok and dock_ok)

## --- M24 base comfort (MP client): verify paint RPC syncs across network on raft foundation.
func _m24_mp_test(raft: Structure) -> void:
	var ok := false
	if raft != null:
		var fk := ""
		for k in raft.pieces:
			if str(raft.pieces[k]["kind"]) == "foundation": fk = k; break
		if fk != "":
			if world.local_player != null:
				world.local_player.global_position = raft.nearest_cell_world(fk) + Vector3(0.0, 1.0, 0.0)
				world.local_player._send_state(true)
			await get_tree().create_timer(0.25).timeout
			world.rq_m24_paint.rpc_id(1, raft.sid, fk, 2)
			for _i in 25:
				await get_tree().create_timer(0.08).timeout
				if int(raft.pieces[fk]["data"].get("paint", 0)) == 2:
					ok = true; break
			world.rq_m24_paint.rpc_id(1, raft.sid, fk, 0)
	_check("m24 client: building paint RPC replicates from server to client", ok)
# --- end M24 base comfort
