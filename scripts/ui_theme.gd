extends RefCounted
## --- M20 UI: Unified "Dark Wood & Sailcloth" theme, vector HUD icons, tooltips and shared settings tabs.

const BG_DEEP := Color(0.09, 0.072, 0.055, 0.94)
const BG_PANEL := Color(0.135, 0.105, 0.08, 0.91)
const BG_CARD := Color(0.185, 0.145, 0.11, 0.88)
const BG_SLOT := Color(0.085, 0.068, 0.052, 0.84)
const BG_SLOT_HOT := Color(0.115, 0.09, 0.068, 0.88)

const BORDER_GOLD := Color(0.78, 0.65, 0.41, 0.68)
const BORDER_BRIGHT := Color(0.96, 0.82, 0.48, 0.98)
const BORDER_DIM := Color(0.46, 0.37, 0.25, 0.50)

const TEXT_CREAM := Color(0.96, 0.92, 0.83)
const TEXT_MUTED := Color(0.74, 0.68, 0.58)
const TEXT_GOLD := Color(0.98, 0.85, 0.52)
const TEXT_SHADOW := Color(0.03, 0.02, 0.01, 0.85)

const ACCENT_TEAL := Color(0.13, 0.43, 0.48, 0.95)
const ACCENT_TEAL_HI := Color(0.18, 0.55, 0.61, 0.98)
const ACCENT_TEAL_DN := Color(0.09, 0.32, 0.36, 0.98)

const OK_GREEN := Color(0.54, 0.90, 0.54)
const WARN_AMBER := Color(0.98, 0.77, 0.33)
const ERR_RED := Color(0.95, 0.42, 0.36)

const LOADING_TIPS := [
	"Держите ЛКМ с крюком, чтобы бросить его дальше и подтянуть обломки.",
	"Пресную воду можно получить из опреснителя, дождесборника или вскипятив морскую воду на костре.",
	"Ночью мокрая одежда быстро остужает тело — разведите костёр или укройтесь под крышей.",
	"Сырую рыбу и мясо лучше не есть: можно получить отравление. Лечится травяным отваром.",
	"Удерживайте ПКМ с подзорной трубой, чтобы отмечать далёкие острова и затонувшие корабли на карте.",
	"Кровотечение останавливает бинт, а перелом после падения лечится шиной (2 палки и ткань).",
	"Изучайте найденные предметы за столом исследований — это открывает новые постройки и снаряжение.",
	"Навыки растут сами от дел и не пропадают после гибели. Посмотреть их можно клавишей K.",
	"Ожог медузы снимает промывание пресной водой (кружка в руке, ПКМ), а иглы ежа — нож (ПКМ).",
	"Вертел и коптильня позволяют готовить сразу несколько кусков еды, но следите, чтобы не подгорело!",
]

static var _cached_theme: Theme = null
static var _cached_font: Font = null

static func get_font() -> Font:
	if _cached_font != null: return _cached_font
	var sf := SystemFont.new()
	sf.font_names = PackedStringArray(["Segoe UI", "Trebuchet MS", "Noto Sans", "DejaVu Sans", "Liberation Sans"])
	sf.antialiasing = TextServer.FONT_ANTIALIASING_GRAY
	sf.subpixel_positioning = TextServer.SUBPIXEL_POSITIONING_AUTO
	_cached_font = sf
	return _cached_font

static func _flat(bg: Color, border := Color(0, 0, 0, 0), bw := 0, rad := 6, pad_h := 10, pad_v := 6, shadow := 0) -> StyleBoxFlat:
	var s := StyleBoxFlat.new()
	s.bg_color = bg
	if bw > 0:
		s.border_color = border
		s.set_border_width_all(bw)
	s.set_corner_radius_all(rad)
	s.content_margin_left = pad_h; s.content_margin_right = pad_h
	s.content_margin_top = pad_v; s.content_margin_bottom = pad_v
	if shadow > 0:
		s.shadow_color = Color(0.0, 0.0, 0.0, 0.42)
		s.shadow_size = shadow
		s.shadow_offset = Vector2(0, 3)
	return s

static func make_window_style(alpha := 0.92) -> StyleBoxFlat:
	var bg := Color(BG_PANEL.r, BG_PANEL.g, BG_PANEL.b, alpha)
	return _flat(bg, BORDER_GOLD, 2, 10, 16, 14, 12)

static func make_card_style(accent_left := Color(0, 0, 0, 0)) -> StyleBoxFlat:
	var s := _flat(BG_CARD, BORDER_DIM, 1, 7, 10, 8, 0)
	if accent_left.a > 0.01:
		s.border_width_left = 3
		s.border_color = accent_left
	return s

static func make_hud_pill(alpha := 0.78, accent_left := Color(0, 0, 0, 0)) -> StyleBoxFlat:
	var s := _flat(Color(BG_DEEP.r, BG_DEEP.g, BG_DEEP.b, alpha), Color(BORDER_GOLD.r, BORDER_GOLD.g, BORDER_GOLD.b, 0.45), 1, 7, 10, 5, 4)
	if accent_left.a > 0.01:
		s.border_width_left = 3
		s.border_color = accent_left
	return s

static func make_slot_style(selected := false, hovered := false, hot := false, drag_target := false) -> StyleBoxFlat:
	var bg := BG_SLOT_HOT if hot else BG_SLOT
	var bc := BORDER_DIM
	var bw := 2
	if drag_target:
		bg = Color(0.16, 0.30, 0.24, 0.92)
		bc = OK_GREEN
	elif selected:
		bg = Color(0.24, 0.19, 0.12, 0.94)
		bc = BORDER_BRIGHT
	elif hovered:
		bg = Color(0.20, 0.16, 0.11, 0.90)
		bc = BORDER_GOLD
	return _flat(bg, bc, bw, 7, 2, 2, 0)

static func style_primary_btn(b: Button) -> void:
	b.add_theme_stylebox_override("normal", _flat(ACCENT_TEAL, BORDER_GOLD, 1, 7, 14, 8, 3))
	b.add_theme_stylebox_override("hover", _flat(ACCENT_TEAL_HI, BORDER_BRIGHT, 2, 7, 14, 8, 4))
	b.add_theme_stylebox_override("pressed", _flat(ACCENT_TEAL_DN, BORDER_GOLD, 1, 7, 14, 8, 1))
	b.add_theme_stylebox_override("disabled", _flat(Color(0.14, 0.13, 0.11, 0.65), BORDER_DIM, 1, 7, 14, 8, 0))
	b.add_theme_color_override("font_color", Color(0.99, 0.97, 0.92))
	b.add_theme_color_override("font_hover_color", Color.WHITE)

static func style_danger_btn(b: Button) -> void:
	b.add_theme_stylebox_override("normal", _flat(Color(0.36, 0.14, 0.12, 0.92), Color(0.75, 0.35, 0.30, 0.65), 1, 7, 12, 7, 2))
	b.add_theme_stylebox_override("hover", _flat(Color(0.48, 0.18, 0.15, 0.96), ERR_RED, 2, 7, 12, 7, 3))
	b.add_theme_stylebox_override("pressed", _flat(Color(0.26, 0.10, 0.09, 0.96), ERR_RED, 1, 7, 12, 7, 0))

static func style_tab_btn(b: Button, active: bool) -> void:
	if active:
		var s := _flat(Color(0.25, 0.19, 0.13, 0.96), BORDER_BRIGHT, 1, 6, 10, 5, 0)
		s.border_width_bottom = 2
		b.add_theme_stylebox_override("normal", s)
		b.add_theme_stylebox_override("hover", s)
		b.add_theme_color_override("font_color", TEXT_GOLD)
	else:
		b.add_theme_stylebox_override("normal", _flat(Color(0.13, 0.10, 0.075, 0.78), BORDER_DIM, 1, 6, 10, 5, 0))
		b.add_theme_stylebox_override("hover", _flat(Color(0.20, 0.15, 0.11, 0.90), BORDER_GOLD, 1, 6, 10, 5, 0))
		b.add_theme_color_override("font_color", TEXT_MUTED)

static func fade_in(c: Control) -> void:
	if c == null or not is_instance_valid(c): return
	if DisplayServer.get_name() == "headless":
		c.modulate.a = 1.0
		return
	c.modulate.a = 0.0
	var tw := c.create_tween()
	tw.set_trans(Tween.TRANS_CUBIC).set_ease(Tween.EASE_OUT)
	tw.tween_property(c, "modulate:a", 1.0, 0.14)

static func get_theme() -> Theme:
	if _cached_theme != null: return _cached_theme
	var t := Theme.new()
	var f := get_font()
	t.default_font = f
	t.default_font_size = 15

	# Labels
	t.set_color("font_color", "Label", TEXT_CREAM)
	t.set_color("font_shadow_color", "Label", Color(0, 0, 0, 0.45))
	t.set_constant("shadow_offset_x", "Label", 1)
	t.set_constant("shadow_offset_y", "Label", 1)

	# Panels
	t.set_stylebox("panel", "PanelContainer", make_window_style())
	t.set_stylebox("panel", "Panel", _flat(BG_CARD, BORDER_DIM, 1, 7, 6, 6, 0))

	# Buttons
	var btn_n := _flat(Color(0.22, 0.17, 0.125, 0.94), BORDER_GOLD, 1, 7, 12, 7, 2)
	var btn_h := _flat(Color(0.30, 0.23, 0.165, 0.98), BORDER_BRIGHT, 2, 7, 12, 7, 3)
	var btn_p := _flat(Color(0.15, 0.115, 0.085, 0.98), BORDER_GOLD, 1, 7, 12, 7, 0)
	var btn_d := _flat(Color(0.13, 0.105, 0.085, 0.62), BORDER_DIM, 1, 7, 12, 7, 0)
	var btn_f := _flat(Color(0, 0, 0, 0), Color(BORDER_BRIGHT.r, BORDER_BRIGHT.g, BORDER_BRIGHT.b, 0.55), 1, 7, 12, 7, 0)
	for cls in ["Button", "OptionButton"]:
		t.set_stylebox("normal", cls, btn_n)
		t.set_stylebox("hover", cls, btn_h)
		t.set_stylebox("pressed", cls, btn_p)
		t.set_stylebox("disabled", cls, btn_d)
		t.set_stylebox("focus", cls, btn_f)
		t.set_color("font_color", cls, TEXT_CREAM)
		t.set_color("font_hover_color", cls, Color.WHITE)
		t.set_color("font_pressed_color", cls, TEXT_GOLD)
		t.set_color("font_disabled_color", cls, Color(0.70, 0.65, 0.57, 0.86))

	# CheckBox (crisp custom timber/gold checkboxes so unchecked boxes are clearly visible)
	t.set_icon("unchecked", "CheckBox", _make_check_icon(false))
	t.set_icon("checked", "CheckBox", _make_check_icon(true))
	t.set_color("font_color", "CheckBox", TEXT_CREAM)
	t.set_color("font_hover_color", "CheckBox", Color.WHITE)
	t.set_color("font_pressed_color", "CheckBox", TEXT_GOLD)
	t.set_stylebox("normal", "CheckBox", _flat(Color(0, 0, 0, 0), Color(0, 0, 0, 0), 0, 4, 4, 4, 0))
	t.set_stylebox("hover", "CheckBox", _flat(Color(1, 1, 1, 0.05), Color(0, 0, 0, 0), 0, 4, 4, 4, 0))
	t.set_stylebox("pressed", "CheckBox", _flat(Color(0, 0, 0, 0), Color(0, 0, 0, 0), 0, 4, 4, 4, 0))
	t.set_stylebox("focus", "CheckBox", btn_f)

	# LineEdit
	t.set_stylebox("normal", "LineEdit", _flat(Color(0.085, 0.068, 0.052, 0.95), BORDER_DIM, 1, 6, 10, 6, 0))
	t.set_stylebox("focus", "LineEdit", _flat(Color(0.11, 0.088, 0.068, 0.98), BORDER_BRIGHT, 2, 6, 10, 6, 0))
	t.set_stylebox("read_only", "LineEdit", _flat(Color(0.10, 0.08, 0.06, 0.7), BORDER_DIM, 1, 6, 10, 6, 0))
	t.set_color("font_color", "LineEdit", TEXT_CREAM)
	t.set_color("font_placeholder_color", "LineEdit", Color(0.60, 0.55, 0.47, 0.75))
	t.set_color("caret_color", "LineEdit", TEXT_GOLD)
	t.set_color("selection_color", "LineEdit", Color(0.22, 0.50, 0.54, 0.55))

	# HSlider
	var sl_tr := _flat(Color(0.08, 0.065, 0.05, 0.95), BORDER_DIM, 1, 4, 0, 4, 0)
	var sl_fill := _flat(Color(0.86, 0.69, 0.36, 0.95), Color(0, 0, 0, 0), 0, 4, 0, 4, 0)
	t.set_stylebox("slider", "HSlider", sl_tr)
	t.set_stylebox("grabber_area", "HSlider", sl_fill)
	t.set_stylebox("grabber_area_highlight", "HSlider", _flat(TEXT_GOLD, Color(0, 0, 0, 0), 0, 4, 0, 4, 0))

	# ProgressBar
	t.set_stylebox("background", "ProgressBar", _flat(Color(0.06, 0.05, 0.04, 0.85), Color(BORDER_DIM.r, BORDER_DIM.g, BORDER_DIM.b, 0.4), 1, 4, 0, 0, 0))
	t.set_stylebox("fill", "ProgressBar", _flat(Color(0.85, 0.68, 0.35, 0.95), Color(0, 0, 0, 0), 0, 4, 0, 0, 0))

	# TabContainer & TabBar
	var tab_panel := _flat(Color(0.115, 0.09, 0.068, 0.85), BORDER_DIM, 1, 8, 12, 10, 0)
	var tab_sel := _flat(Color(0.23, 0.175, 0.125, 0.98), BORDER_GOLD, 1, 6, 14, 7, 0)
	tab_sel.border_width_top = 3; tab_sel.border_color = BORDER_BRIGHT
	var tab_unsel := _flat(Color(0.12, 0.095, 0.072, 0.80), BORDER_DIM, 1, 6, 14, 7, 0)
	var tab_hov := _flat(Color(0.19, 0.145, 0.108, 0.92), BORDER_GOLD, 1, 6, 14, 7, 0)
	t.set_stylebox("panel", "TabContainer", tab_panel)
	for cls in ["TabContainer", "TabBar"]:
		t.set_stylebox("tab_selected", cls, tab_sel)
		t.set_stylebox("tab_unselected", cls, tab_unsel)
		t.set_stylebox("tab_hovered", cls, tab_hov)
		t.set_stylebox("tab_focus", cls, tab_sel)
		t.set_color("font_selected_color", cls, TEXT_GOLD)
		t.set_color("font_unselected_color", cls, TEXT_MUTED)
		t.set_color("font_hovered_color", cls, TEXT_CREAM)

	# PopupMenu (for OptionButton)
	t.set_stylebox("panel", "PopupMenu", _flat(BG_DEEP, BORDER_GOLD, 2, 8, 6, 6, 8))
	t.set_stylebox("hover", "PopupMenu", _flat(Color(0.26, 0.20, 0.14, 0.96), BORDER_GOLD, 1, 5, 8, 4, 0))
	t.set_color("font_color", "PopupMenu", TEXT_CREAM)
	t.set_color("font_hover_color", "PopupMenu", TEXT_GOLD)

	# Scrollbars
	var sb_bg := _flat(Color(0.07, 0.055, 0.04, 0.7), Color(0, 0, 0, 0), 0, 4, 3, 3, 0)
	var sb_gr := _flat(Color(0.50, 0.40, 0.27, 0.85), Color(0, 0, 0, 0), 0, 4, 3, 3, 0)
	var sb_gr_h := _flat(Color(0.75, 0.62, 0.39, 0.95), Color(0, 0, 0, 0), 0, 4, 3, 3, 0)
	for cls in ["VScrollBar", "HScrollBar"]:
		t.set_stylebox("scroll", cls, sb_bg)
		t.set_stylebox("grabber", cls, sb_gr)
		t.set_stylebox("grabber_highlight", cls, sb_gr_h)
		t.set_stylebox("grabber_pressed", cls, sb_gr_h)

	# Tooltip
	t.set_stylebox("panel", "TooltipPanel", _flat(Color(0.08, 0.065, 0.05, 0.97), BORDER_GOLD, 2, 8, 12, 9, 8))
	t.set_color("font_color", "TooltipLabel", TEXT_CREAM)
	t.set_font_size("font_size", "TooltipLabel", 14)

	# HSeparator
	var sep := StyleBoxFlat.new()
	sep.bg_color = Color(BORDER_GOLD.r, BORDER_GOLD.g, BORDER_GOLD.b, 0.32)
	sep.content_margin_top = 1; sep.content_margin_bottom = 1
	t.set_stylebox("separator", "HSeparator", sep)

	_cached_theme = t
	return _cached_theme

static func _make_check_icon(checked: bool) -> ImageTexture:
	var s := 18
	var img := Image.create(s, s, false, Image.FORMAT_RGBA8)
	var bg := Color(0.10, 0.08, 0.06, 0.96)
	var rim := BORDER_BRIGHT if checked else BORDER_GOLD
	var fill := ACCENT_TEAL_HI if checked else bg
	for y in s:
		for x in s:
			var edge := x < 2 or x >= s - 2 or y < 2 or y >= s - 2
			img.set_pixel(x, y, rim if edge else fill)
	if checked:
		var pts := [Vector2i(4, 9), Vector2i(5, 10), Vector2i(6, 11), Vector2i(7, 12), Vector2i(8, 11), Vector2i(9, 10), Vector2i(10, 9), Vector2i(11, 8), Vector2i(12, 7), Vector2i(13, 6)]
		for p in pts:
			img.set_pixel(p.x, p.y, TEXT_CREAM)
			img.set_pixel(p.x, p.y + 1, TEXT_CREAM)
	return ImageTexture.create_from_image(img)

static func item_tooltip(id: String, count_n := 1, show_controls := true, spoil := -1.0) -> String:
	var it: Dictionary = Items.ITEMS.get(id, {})
	var nm: String = Items.item_name(id)
	var lines := PackedStringArray()
	lines.append(nm + (" (×%d)" % count_n if count_n > 1 else ""))
	var kind: String = str(it.get("kind", ""))
	var kind_map := {"res": "Материал", "food": "Еда", "drink": "Напиток", "tool": "Инструмент / оружие",
		"heal": "Медицина", "gear": "Снаряжение", "trophy": "Трофей", "boat": "Лодка", "cup": "Посуда", "map": "Навигация"}
	var kind_ru: String = str(kind_map.get(kind, ""))
	if kind_ru != "": lines.append(kind_ru)
	var ds: String = str(it.get("desc", ""))
	if ds != "": lines.append(ds)
	var stats := PackedStringArray()
	if it.has("food") and int(it["food"]) != 0:
		var fv := int(it["food"])
		stats.append("Сытость: %s%d" % ["+" if fv > 0 else "", fv])
	if it.has("water") and int(it["water"]) != 0:
		var wv := int(it["water"])
		stats.append("Вода: %s%d" % ["+" if wv > 0 else "", wv])
	if it.has("energy") and int(it["energy"]) != 0:   # --- M22 farm
		var ev := int(it["energy"])
		stats.append("Бодрость: %s%d" % ["+" if ev > 0 else "", ev])
	if it.has("hp") and int(it["hp"]) != 0:
		var hv := int(it["hp"])
		stats.append("Здоровье: %s%d" % ["+" if hv > 0 else "", hv])
	if it.get("cure", false): stats.append("Снимает яд и отравление")
	if str(it.get("treats", "")) == "fracture": stats.append("Лечит перелом")
	if id == "bandage": stats.append("Останавливает кровотечение")
	if it.has("dmg"): stats.append("Урон: %d" % int(it["dmg"]))
	if it.has("poison_chance"): stats.append("Риск отравления!")
	if stats.size() > 0:
		lines.append(" • ".join(stats))
	if spoil >= 0.0 and Items.spoil_duration(id) > 0.0:   # --- M22 farm: freshness readout
		var fresh := int(round((1.0 - clampf(spoil, 0.0, 1.0)) * 100.0))
		lines.append("Свежесть: %s (%d%%)" % [Items.spoil_label(spoil), fresh])
	if show_controls:
		var ctrl := "ЛКМ — перетащить · Shift+ЛКМ — быстро перенести · СКМ/Ctrl+ЛКМ — разделить"
		if kind in ["food", "drink", "heal"]: ctrl += "\nПКМ — использовать"
		lines.append(ctrl)
	return "\n".join(lines)

## Crisp vector stat icons (health, food, water, energy, oxygen, warmth).
class StatIcon extends Control:
	var kind := "health"
	var col := Color.WHITE

	func _draw() -> void:
		var c := size * 0.5
		var s := minf(size.x, size.y) * 0.42
		match kind:
			"health":   # heart
				draw_circle(c + Vector2(-s * 0.42, -s * 0.25), s * 0.46, col)
				draw_circle(c + Vector2(s * 0.42, -s * 0.25), s * 0.46, col)
				draw_colored_polygon(PackedVector2Array([
					c + Vector2(-s * 0.86, -s * 0.08), c + Vector2(s * 0.86, -s * 0.08), c + Vector2(0, s * 0.92)]), col)
			"food":     # roast leg / berry leaf
				draw_circle(c + Vector2(-s * 0.22, -s * 0.15), s * 0.58, col)
				draw_line(c + Vector2(s * 0.12, s * 0.18), c + Vector2(s * 0.72, s * 0.72), Color(0.95, 0.9, 0.78), s * 0.26, true)
				draw_circle(c + Vector2(s * 0.78, s * 0.62), s * 0.16, Color(0.95, 0.9, 0.78))
				draw_circle(c + Vector2(s * 0.62, s * 0.78), s * 0.16, Color(0.95, 0.9, 0.78))
			"water":    # droplet
				draw_circle(c + Vector2(0, s * 0.30), s * 0.58, col)
				draw_colored_polygon(PackedVector2Array([
					c + Vector2(0, -s * 0.95), c + Vector2(-s * 0.56, s * 0.22), c + Vector2(s * 0.56, s * 0.22)]), col)
				draw_circle(c + Vector2(-s * 0.18, s * 0.22), s * 0.14, Color(1, 1, 1, 0.55))
			"energy":   # lightning bolt
				draw_colored_polygon(PackedVector2Array([
					c + Vector2(s * 0.18, -s * 0.98), c + Vector2(-s * 0.58, s * 0.08),
					c + Vector2(s * 0.02, s * 0.08), c + Vector2(-s * 0.22, s * 0.98),
					c + Vector2(s * 0.60, -s * 0.12), c + Vector2(0.0, -s * 0.12)]), col)
			"oxygen":   # air bubbles
				draw_arc(c + Vector2(-s * 0.28, s * 0.25), s * 0.44, 0, TAU, 20, col, 1.8, true)
				draw_arc(c + Vector2(s * 0.38, -s * 0.30), s * 0.32, 0, TAU, 16, col, 1.6, true)
				draw_circle(c + Vector2(-s * 0.38, s * 0.14), s * 0.10, Color(1, 1, 1, 0.75))
				draw_circle(c + Vector2(s * 0.30, -s * 0.38), s * 0.08, Color(1, 1, 1, 0.75))
			"warmth":   # flame
				var base := c + Vector2(0, s * 0.32)
				draw_circle(base, s * 0.54, col)
				draw_colored_polygon(PackedVector2Array([
					c + Vector2(s * 0.06, -s * 0.95), base + Vector2(-s * 0.52, -s * 0.10), base + Vector2(s * 0.52, -s * 0.10)]), col)
				draw_circle(base + Vector2(0, s * 0.10), s * 0.24, Color(1.0, 0.92, 0.55))
			_:
				draw_circle(c, s * 0.5, col)

## Contextual crosshair: subtle dot when idle, golden brass brackets on interactables, crimson reticle on combat targets.
class Crosshair extends Control:
	var mode := "idle"   # idle | interact | attack
	var _t := 0.0

	func set_mode(m: String) -> void:
		if m != mode:
			mode = m
			queue_redraw()

	func _draw() -> void:
		var c := size * 0.5
		if mode == "interact":
			var r := 9.0
			draw_arc(c, r, 0.0, TAU, 28, Color(0, 0, 0, 0.65), 3.2, true)
			draw_arc(c, r, 0.0, TAU, 28, Color(0.98, 0.85, 0.48, 0.95), 1.8, true)
			draw_circle(c, 2.4, Color(0, 0, 0, 0.7))
			draw_circle(c, 1.8, Color(1.0, 0.95, 0.78, 0.95))
		elif mode == "attack":
			var r := 10.0
			var col := Color(0.98, 0.38, 0.32, 0.95)
			for d in [Vector2(1, 0), Vector2(-1, 0), Vector2(0, 1), Vector2(0, -1)]:
				draw_line(c + d * 4.5, c + d * r, Color(0, 0, 0, 0.7), 3.4, true)
				draw_line(c + d * 4.5, c + d * r, col, 1.8, true)
			draw_circle(c, 1.8, col)
		else:
			draw_circle(c, 3.0, Color(0, 0, 0, 0.55))
			draw_circle(c, 1.9, Color(1, 1, 1, 0.88))

## Action icon drawn inside the contextual "E — ..." prompt pill.
class ActionIcon extends Control:
	var kind := "hand"

	func set_kind(k: String) -> void:
		if k != kind:
			kind = k
			queue_redraw()

	func _draw() -> void:
		var c := size * 0.5
		var s := minf(size.x, size.y) * 0.42
		var col := Color(0.98, 0.86, 0.54)
		match kind:
			"chest":
				draw_rect(Rect2(c - Vector2(s, s * 0.65), Vector2(s * 2.0, s * 1.4)), col, false, 1.8)
				draw_line(c + Vector2(-s, -s * 0.1), c + Vector2(s, -s * 0.1), col, 1.6)
				draw_rect(Rect2(c + Vector2(-s * 0.22, -s * 0.25), Vector2(s * 0.44, s * 0.45)), col)
			"fire":
				draw_circle(c + Vector2(0, s * 0.25), s * 0.52, Color(1.0, 0.58, 0.22))
				draw_colored_polygon(PackedVector2Array([c + Vector2(0, -s * 0.9), c + Vector2(-s * 0.48, s * 0.2), c + Vector2(s * 0.48, s * 0.2)]), Color(1.0, 0.78, 0.3))
			"helm":
				draw_arc(c, s * 0.68, 0, TAU, 20, col, 1.8, true)
				for i in 4:
					var d := Vector2.from_angle(i * PI * 0.25)
					draw_line(c - d * s, c + d * s, col, 1.6, true)
			"anchor":
				draw_line(c + Vector2(0, -s * 0.85), c + Vector2(0, s * 0.75), col, 1.8, true)
				draw_line(c + Vector2(-s * 0.55, -s * 0.4), c + Vector2(s * 0.55, -s * 0.4), col, 1.8, true)
				draw_arc(c + Vector2(0, s * 0.25), s * 0.65, 0.15, PI - 0.15, 14, col, 1.8, true)
			"note":
				draw_rect(Rect2(c - Vector2(s * 0.7, s * 0.85), Vector2(s * 1.4, s * 1.7)), col, false, 1.6)
				for j in 3:
					var y := c.y - s * 0.4 + j * s * 0.4
					draw_line(Vector2(c.x - s * 0.4, y), Vector2(c.x + s * 0.4, y), col, 1.4)
			"attack":
				var col_r := Color(0.98, 0.42, 0.36)
				draw_line(c + Vector2(-s * 0.8, s * 0.8), c + Vector2(s * 0.8, -s * 0.8), col_r, 2.2, true)
				draw_line(c + Vector2(-s * 0.45, s * 0.15), c + Vector2(-s * 0.15, s * 0.45), col_r, 2.0, true)
			"tool":
				draw_line(c + Vector2(-s * 0.7, s * 0.7), c + Vector2(s * 0.4, -s * 0.4), col, 2.2, true)
				draw_line(c + Vector2(s * 0.05, -s * 0.75), c + Vector2(s * 0.75, -s * 0.05), col, 2.6, true)
			"water":
				var col_w := Color(0.45, 0.82, 1.0)
				draw_circle(c + Vector2(0, s * 0.28), s * 0.54, col_w)
				draw_colored_polygon(PackedVector2Array([c + Vector2(0, -s * 0.88), c + Vector2(-s * 0.52, s * 0.2), c + Vector2(s * 0.52, s * 0.2)]), col_w)
			"bed":
				draw_rect(Rect2(c + Vector2(-s * 0.9, -s * 0.1), Vector2(s * 1.8, s * 0.65)), col, false, 1.8)
				draw_line(c + Vector2(-s * 0.9, -s * 0.6), c + Vector2(-s * 0.9, s * 0.75), col, 2.0)
				draw_line(c + Vector2(s * 0.9, -s * 0.2), c + Vector2(s * 0.9, s * 0.75), col, 2.0)
			_:  # hand / interact diamond
				draw_colored_polygon(PackedVector2Array([
					c + Vector2(0, -s * 0.8), c + Vector2(s * 0.65, 0), c + Vector2(0, s * 0.8), c + Vector2(-s * 0.65, 0)]), col)

## Shared 4-tab settings control (Графика / Звук / Управление / Интерфейс) used in both Main Menu and Pause.
static func build_settings_tabs(game: Node, on_keys_changed := Callable()) -> TabContainer:
	var tabs := TabContainer.new()
	tabs.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	tabs.size_flags_vertical = Control.SIZE_EXPAND_FILL

	# --- Tab 1: Графика
	var g_tab := VBoxContainer.new(); g_tab.name = "Графика"
	g_tab.add_theme_constant_override("separation", 8)
	tabs.add_child(g_tab)
	var gg := GridContainer.new(); gg.columns = 2
	gg.add_theme_constant_override("h_separation", 14); gg.add_theme_constant_override("v_separation", 8)
	g_tab.add_child(gg)

	var q := OptionButton.new(); q.name = "Quality"
	for t in ["Низкое (слабый ПК)", "Среднее", "Высокое", "Ультра"]: q.add_item(t)
	q.selected = int(game.quality)
	q.item_selected.connect(func(i): game.quality = i; game.save_settings(); game.apply_system_settings())
	_add_row(gg, "Качество графики", q)
	_add_row(gg, "Дальность прорисовки", _slider_row(0.5, 1.6, 0.05, float(game.view_dist), func(x): return "%d%%" % int(round(x * 100.0)), func(x): game.view_dist = x; game.save_settings(); game.apply_system_settings()))
	_add_row(gg, "Поле зрения (FOV)", _slider_row(60.0, 100.0, 1.0, float(game.fov), func(x): return "%d°" % int(round(x)), func(x): game.fov = x; game.save_settings(); game.apply_system_settings()))
	var fs := CheckBox.new(); fs.text = "Включён"; fs.button_pressed = bool(game.fullscreen)
	fs.toggled.connect(func(on): game.fullscreen = on; game.save_settings(); game.apply_system_settings())
	_add_row(gg, "Полный экран", fs)
	var fp := CheckBox.new(); fp.text = "Показывать в углу"; fp.button_pressed = bool(game.show_fps)
	fp.toggled.connect(func(on): game.show_fps = on; game.save_settings(); game.apply_system_settings())
	_add_row(gg, "Счётчик FPS", fp)

	# --- Tab 2: Звук
	var a_tab := VBoxContainer.new(); a_tab.name = "Звук"
	a_tab.add_theme_constant_override("separation", 8)
	tabs.add_child(a_tab)
	var ag := GridContainer.new(); ag.columns = 2
	ag.add_theme_constant_override("h_separation", 14); ag.add_theme_constant_override("v_separation", 10)
	a_tab.add_child(ag)
	_add_row(ag, "Общая громкость", _slider_row(0.0, 1.0, 0.05, float(game.volume), func(x): return "%d%%" % int(round(x * 100.0)), func(x): game.volume = x; game.save_settings(); game.apply_system_settings()))
	_add_row(ag, "Эффекты и мир", _slider_row(0.0, 1.0, 0.05, float(game.sfx_vol), func(x): return "%d%%" % int(round(x * 100.0)), func(x): game.sfx_vol = x; game.save_settings(); game.apply_system_settings()))
	_add_row(ag, "Музыка", _slider_row(0.0, 1.0, 0.05, float(game.music_vol), func(x): return "%d%%" % int(round(x * 100.0)), func(x): game.music_vol = x; game.save_settings(); game.apply_system_settings()))

	# --- Tab 3: Управление
	var c_tab := VBoxContainer.new(); c_tab.name = "Управление"
	c_tab.add_theme_constant_override("separation", 8)
	tabs.add_child(c_tab)
	var cg := GridContainer.new(); cg.columns = 2
	cg.add_theme_constant_override("h_separation", 14); cg.add_theme_constant_override("v_separation", 6)
	c_tab.add_child(cg)
	_add_row(cg, "Чувствительность мыши", _slider_row(0.0005, 0.008, 0.0001, float(game.mouse_sens), func(x): return "%.1f" % (x * 1000.0), func(x): game.mouse_sens = x; game.save_settings(); game.apply_system_settings()))
	var k_tip := Label.new()
	k_tip.text = "Нажмите на кнопку клавиши и выберите новую (Esc — отмена):"
	k_tip.add_theme_font_size_override("font_size", 13)
	k_tip.add_theme_color_override("font_color", TEXT_MUTED)
	c_tab.add_child(k_tip)
	var sc := ScrollContainer.new()
	sc.size_flags_vertical = Control.SIZE_EXPAND_FILL
	sc.custom_minimum_size = Vector2(0, 110)
	sc.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	c_tab.add_child(sc)
	var kg := GridContainer.new(); kg.columns = 2
	kg.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	kg.add_theme_constant_override("h_separation", 12); kg.add_theme_constant_override("v_separation", 5)
	sc.add_child(kg)
	var kb_btns := {}
	var kb_state := {"listening": ""}
	var refresh_kb := func():
		for act in kb_btns:
			var btn: Button = kb_btns[act]
			if kb_state["listening"] == act:
				btn.text = "Нажмите клавишу…"
			else:
				btn.text = game.key_name(act)
	for entry in game.KEYBIND_ORDER:
		var act: String = entry[0]
		var title: String = entry[1]
		var l := Label.new(); l.text = title
		l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		l.add_theme_font_size_override("font_size", 14)
		kg.add_child(l)
		var b := Button.new()
		b.name = "Key_" + act
		b.custom_minimum_size = Vector2(150, 30)
		b.add_theme_font_size_override("font_size", 13)
		b.pressed.connect(func():
			kb_state["listening"] = act
			refresh_kb.call()
			b.grab_focus())
		b.gui_input.connect(func(ev: InputEvent):
			if kb_state["listening"] != act: return
			if ev is InputEventKey and ev.pressed and not ev.echo:
				if ev.keycode == KEY_ESCAPE:
					kb_state["listening"] = ""
					refresh_kb.call()
					b.accept_event()
					return
				game.set_keybind(act, ev.keycode)
				kb_state["listening"] = ""
				refresh_kb.call()
				if on_keys_changed.is_valid(): on_keys_changed.call()
				b.accept_event())
		kg.add_child(b)
		kb_btns[act] = b
	refresh_kb.call()
	var reset_row := HBoxContainer.new()
	var rb := Button.new(); rb.text = "Сбросить клавиши по умолчанию"
	rb.add_theme_font_size_override("font_size", 13)
	rb.pressed.connect(func():
		kb_state["listening"] = ""
		game.reset_keybinds()
		refresh_kb.call()
		if on_keys_changed.is_valid(): on_keys_changed.call())
	reset_row.add_child(rb)
	c_tab.add_child(reset_row)

	# --- Tab 4: Интерфейс
	var u_tab := VBoxContainer.new(); u_tab.name = "Интерфейс"
	u_tab.add_theme_constant_override("separation", 10)
	tabs.add_child(u_tab)
	var ug := GridContainer.new(); ug.columns = 2
	ug.add_theme_constant_override("h_separation", 14); ug.add_theme_constant_override("v_separation", 10)
	u_tab.add_child(ug)
	_add_row(ug, "Масштаб интерфейса", _slider_row(0.8, 1.3, 0.05, float(game.ui_scale), func(x): return "%d%%" % int(round(x * 100.0)), func(x): game.ui_scale = x; game.save_settings(); game.apply_system_settings()))
	var utip := Label.new()
	utip.text = "Интерфейс автоматически подстраивается под разрешения 1280×720, 1920×1080 и 2560×1440."
	utip.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	utip.add_theme_font_size_override("font_size", 13)
	utip.add_theme_color_override("font_color", TEXT_MUTED)
	u_tab.add_child(utip)
	var urst := Button.new(); urst.text = "Сбросить масштаб (100%)"
	urst.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	urst.pressed.connect(func():
		game.ui_scale = 1.0; game.save_settings(); game.apply_system_settings())
	u_tab.add_child(urst)

	tabs.set_meta("kb_btns", kb_btns)
	tabs.set_meta("kb_refresh", refresh_kb)
	return tabs

static func _add_row(g: GridContainer, title: String, c: Control) -> void:
	var l := Label.new(); l.text = title
	l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	l.add_theme_font_size_override("font_size", 14)
	g.add_child(l)
	c.custom_minimum_size.x = 240
	c.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	g.add_child(c)

static func _slider_row(lo: float, hi: float, st: float, val: float, fmt: Callable, setter: Callable) -> HBoxContainer:
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 8)
	var sl := HSlider.new(); sl.min_value = lo; sl.max_value = hi; sl.step = st; sl.value = val
	sl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	sl.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	var vl := Label.new(); vl.text = fmt.call(val)
	vl.custom_minimum_size = Vector2(54, 0)
	vl.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	vl.add_theme_font_size_override("font_size", 13)
	vl.add_theme_color_override("font_color", TEXT_GOLD)
	sl.value_changed.connect(func(x):
		vl.text = fmt.call(x)
		setter.call(x))
	h.add_child(sl); h.add_child(vl)
	return h
