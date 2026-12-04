"""T15: Import dark-wood & sailcloth UI kit and build styled UMG WBP_HUD (/Game/SaltHorizon/UI/WBP_HUD)."""
import os
import unreal

asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
eal = unreal.EditorAssetLibrary

def ensure_dir(path: str):
    if not eal.does_directory_exist(path):
        eal.make_directory(path)

ensure_dir("/Game/SaltHorizon/UI")
ensure_dir("/Game/SaltHorizon/UI/Textures")

# ---------------------------------------------------------------------------
# 1. Import 11 UI Textures (crisp UI group, no mipmaps)
# ---------------------------------------------------------------------------
TEX_DIR = "C:/SaltHorizon/logs/ui_gen"
TEX_NAMES = [
    "T_UI_PanelWood",
    "T_UI_SlotBg",
    "T_UI_SlotSelected",
    "T_UI_PromptPill",
    "T_Icon_Health",
    "T_Icon_Food",
    "T_Icon_Water",
    "T_Icon_Air",
    "T_Icon_Energy",
    "T_Icon_Poison",
    "T_Icon_Crosshair",
]

tex = {}
for name in TEX_NAMES:
    dest = f"/Game/SaltHorizon/UI/Textures/{name}"
    task = unreal.AssetImportTask()
    task.filename = f"{TEX_DIR}/{name}.png"
    task.destination_path = "/Game/SaltHorizon/UI/Textures"
    task.destination_name = name
    task.replace_existing = True
    task.automated = True
    task.save = False
    asset_tools.import_asset_tasks([task])
    t = eal.load_asset(dest)
    if t:
        t.set_editor_property("srgb", True)
        t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_EDITOR_ICON)
        t.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_UI)
        t.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
        eal.save_asset(dest, only_if_is_dirty=False)
        tex[name] = t
        print(f"IMPORTED UI TEX {name}")
    else:
        unreal.log_error(f"Failed to import UI texture {name}")

# ---------------------------------------------------------------------------
# 2. Create /Game/SaltHorizon/UI/WBP_HUD
# ---------------------------------------------------------------------------
wb_path = "/Game/SaltHorizon/UI/WBP_HUD"
if eal.does_asset_exist(wb_path):
    eal.delete_asset(wb_path)

# Duplicate clean template WidgetBlueprint so RootWidget (Overlay_26) is wired in C++, then reparent to UserWidget
eal.duplicate_asset("/Game/Variant_Shooter/UI/UI_Shooter", wb_path)
wb = eal.load_asset(wb_path)
unreal.BlueprintEditorLibrary.reparent_blueprint(wb, unreal.UserWidget)
# Remove old template EventGraph (Team1Score/Team2Score nodes) so WBP_HUD compiles with 0 warnings & 0 errors!
ev_graph = unreal.find_object(wb, "EventGraph")
if ev_graph:
    try:
        unreal.BlueprintEditorLibrary.remove_graph(wb, ev_graph)
        print("REMOVED legacy template EventGraph cleanly")
    except Exception as e:
        unreal.log_warning(f"remove_graph note: {e}")
wt = unreal.find_object(wb, "WidgetTree")
if not wt:
    raise RuntimeError("Could not find WidgetTree subobject on WBP_HUD")
root_overlay = unreal.find_object(wt, "Overlay_26")
if not root_overlay:
    raise RuntimeError("Could not find root Overlay_26 on duplicated WidgetTree")
root_overlay.clear_children()

# Helper builders
def mk(cls, name: str, is_var: bool = True):
    w = unreal.new_object(cls, outer=wt, name=name)
    try:
        w.set_editor_property("is_variable", is_var)
    except Exception:
        pass
    return w

def make_brush(t, draw_as=unreal.SlateBrushDrawType.BOX, margin=0.25, size_xy=(64.0, 64.0), tint=(1.0, 1.0, 1.0, 1.0)):
    b = unreal.SlateBrush()
    b.set_editor_property("resource_object", t)
    b.set_editor_property("draw_as", draw_as)
    sz = unreal.DeprecateSlateVector2D()
    sz.set_editor_property("x", float(size_xy[0]))
    sz.set_editor_property("y", float(size_xy[1]))
    b.set_editor_property("image_size", sz)
    b.set_editor_property("margin", unreal.Margin(margin, margin, margin, margin))
    b.set_editor_property("tint_color", unreal.SlateColor(unreal.LinearColor(*tint)))
    return b

def make_solid_brush(col):
    b = unreal.SlateBrush()
    b.set_editor_property("draw_as", unreal.SlateBrushDrawType.IMAGE)
    b.set_editor_property("tint_color", unreal.SlateColor(unreal.LinearColor(*col)))
    return b

def set_font(tb, size: int, color=(0.96, 0.92, 0.84, 1.0), shadow=(1.5, 1.5)):
    f = tb.get_editor_property("font")
    f.set_editor_property("size", int(size))
    tb.set_editor_property("font", f)
    tb.set_editor_property("color_and_opacity", unreal.SlateColor(unreal.LinearColor(*color)))
    tb.set_editor_property("shadow_offset", unreal.Vector2D(shadow[0], shadow[1]))
    tb.set_editor_property("shadow_color_and_opacity", unreal.LinearColor(0.02, 0.015, 0.01, 0.85))

def set_canvas_slot(slot, anchor_min, anchor_max, pos, size, align=(0.0, 0.0), auto_size=False):
    anc = unreal.Anchors()
    anc.minimum = unreal.Vector2D(*anchor_min)
    anc.maximum = unreal.Vector2D(*anchor_max)
    slot.set_anchors(anc)
    slot.set_alignment(unreal.Vector2D(*align))
    slot.set_position(unreal.Vector2D(*pos))
    slot.set_size(unreal.Vector2D(*size))
    slot.set_auto_size(auto_size)

# Root CanvasPanel filling full viewport inside root_overlay
root = mk(unreal.CanvasPanel, "RootCanvas", is_var=False)
s_root = root_overlay.add_child_to_overlay(root)
s_root.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_FILL)
s_root.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_FILL)

# ---------------------------------------------------------------------------
# A. Bottom-Left Survival Vitals Panel (Dark Wood & Sailcloth)
# ---------------------------------------------------------------------------
panel_vitals = mk(unreal.Border, "Panel_Vitals", is_var=True)
panel_vitals.set_editor_property("background", make_brush(tex["T_UI_PanelWood"], unreal.SlateBrushDrawType.BOX, 0.22, (256.0, 256.0)))
panel_vitals.set_editor_property("padding", unreal.Margin(14.0, 12.0, 16.0, 12.0))
s_pv = root.add_child_to_canvas(panel_vitals)
set_canvas_slot(s_pv, (0.0, 1.0), (0.0, 1.0), (28.0, -28.0), (310.0, 168.0), align=(0.0, 1.0), auto_size=True)

vbox_vitals = mk(unreal.VerticalBox, "VBox_Vitals", is_var=False)
panel_vitals.set_content(vbox_vitals)

# Poison warning row (hidden by default; shown when PoisonSeconds > 0)
box_poison = mk(unreal.HorizontalBox, "Box_Poison", is_var=True)
box_poison.set_visibility(unreal.SlateVisibility.COLLAPSED)
sp_p = vbox_vitals.add_child_to_vertical_box(box_poison)
sp_p.set_padding(unreal.Margin(0.0, 0.0, 0.0, 6.0))

img_poison = mk(unreal.Image, "Img_Poison", is_var=False)
img_poison.set_editor_property("brush", make_brush(tex["T_Icon_Poison"], unreal.SlateBrushDrawType.IMAGE, 0.0, (22.0, 22.0)))
sp_ip = box_poison.add_child_to_horizontal_box(img_poison)
sp_ip.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_CENTER)
sp_ip.set_padding(unreal.Margin(0.0, 0.0, 8.0, 0.0))

txt_poison = mk(unreal.TextBlock, "Txt_Poison", is_var=True)
txt_poison.set_text("Отравление — выпей травяной чай")
set_font(txt_poison, 13, (0.48, 0.96, 0.38, 1.0))
sp_tp = box_poison.add_child_to_horizontal_box(txt_poison)
sp_tp.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_CENTER)

def add_vital_row(row_name, icon_key, bar_name, txt_name, fill_rgba, default_pct, height_px, collapsed=False):
    row = mk(unreal.HorizontalBox, row_name, is_var=True)
    if collapsed:
        row.set_visibility(unreal.SlateVisibility.COLLAPSED)
    sr = vbox_vitals.add_child_to_vertical_box(row)
    sr.set_padding(unreal.Margin(0.0, 3.0, 0.0, 3.0))

    ic = mk(unreal.Image, f"Img_{bar_name}", is_var=False)
    ic.set_editor_property("brush", make_brush(tex[icon_key], unreal.SlateBrushDrawType.IMAGE, 0.0, (22.0, 22.0)))
    sic = row.add_child_to_horizontal_box(ic)
    sic.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_CENTER)
    sic.set_padding(unreal.Margin(0.0, 0.0, 10.0, 0.0))

    sb = mk(unreal.SizeBox, f"Size_{bar_name}", is_var=False)
    sb.set_width_override(220.0)
    sb.set_height_override(float(height_px))
    ssb = row.add_child_to_horizontal_box(sb)
    ssb.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_CENTER)

    pb = mk(unreal.ProgressBar, bar_name, is_var=True)
    pb.set_percent(default_pct)
    pb.set_fill_color_and_opacity(unreal.LinearColor(*fill_rgba))
    st = pb.get_editor_property("widget_style")
    st.set_editor_property("background_image", make_solid_brush((0.04, 0.032, 0.025, 0.90)))
    st.set_editor_property("fill_image", make_solid_brush((1.0, 1.0, 1.0, 1.0)))
    pb.set_editor_property("widget_style", st)
    sb.set_content(pb)

    tb = mk(unreal.TextBlock, txt_name, is_var=True)
    tb.set_text(f"{int(round(default_pct * 100))}")
    set_font(tb, 13, (0.95, 0.90, 0.80, 1.0))
    stb = row.add_child_to_horizontal_box(tb)
    stb.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_CENTER)
    stb.set_padding(unreal.Margin(10.0, 0.0, 0.0, 0.0))
    return row, pb, tb

# Underwater-only Oxygen row (collapsed above water; appears smoothly when head underwater)
add_vital_row("Box_Oxygen", "T_Icon_Air", "Bar_Oxygen", "Txt_Oxygen", (0.32, 0.88, 1.0, 1.0), 1.0, 14, collapsed=True)
add_vital_row("Row_Health", "T_Icon_Health", "Bar_Health", "Txt_Health", (0.86, 0.22, 0.22, 1.0), 1.0, 17, collapsed=False)
add_vital_row("Row_Food", "T_Icon_Food", "Bar_Food", "Txt_Food", (0.90, 0.58, 0.16, 1.0), 0.92, 15, collapsed=False)
add_vital_row("Row_Water", "T_Icon_Water", "Bar_Water", "Txt_Water", (0.16, 0.72, 0.92, 1.0), 0.88, 15, collapsed=False)
add_vital_row("Row_Energy", "T_Icon_Energy", "Bar_Energy", "Txt_Energy", (0.88, 0.76, 0.24, 1.0), 1.0, 13, collapsed=False)

# ---------------------------------------------------------------------------
# B. Bottom-Center 9-Slot Sailcloth Hotbar + Active Item Title
# ---------------------------------------------------------------------------
vbox_hb = mk(unreal.VerticalBox, "VBox_HotbarWrap", is_var=False)
s_hb = root.add_child_to_canvas(vbox_hb)
set_canvas_slot(s_hb, (0.5, 1.0), (0.5, 1.0), (0.0, -24.0), (680.0, 108.0), align=(0.5, 1.0), auto_size=True)

txt_held = mk(unreal.TextBlock, "Txt_HeldItem", is_var=True)
txt_held.set_text("Каменный нож")
set_font(txt_held, 16, (0.98, 0.92, 0.76, 1.0))
s_th = vbox_hb.add_child_to_vertical_box(txt_held)
s_th.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_CENTER)
s_th.set_padding(unreal.Margin(0.0, 0.0, 0.0, 8.0))

panel_hb = mk(unreal.Border, "Panel_Hotbar", is_var=False)
panel_hb.set_editor_property("background", make_brush(tex["T_UI_PanelWood"], unreal.SlateBrushDrawType.BOX, 0.20, (256.0, 256.0)))
panel_hb.set_editor_property("padding", unreal.Margin(8.0, 8.0, 8.0, 8.0))
s_phb = vbox_hb.add_child_to_vertical_box(panel_hb)
s_phb.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_CENTER)

box_hotbar = mk(unreal.HorizontalBox, "Box_Hotbar", is_var=True)
panel_hb.set_content(box_hotbar)

PREVIEW_SLOTS = [
    ("Нож", "1"),
    ("Копьё", "1"),
    ("Крюк", "1"),
    ("Кокос", "3"),
    ("Дерево", "20"),
    ("Верёвка", "10"),
    ("Пластик", "10"),
    ("", ""),
    ("", ""),
]

for idx in range(9):
    sb = mk(unreal.SizeBox, f"Size_Slot_{idx}", is_var=False)
    sb.set_width_override(70.0)
    sb.set_height_override(70.0)
    ss = box_hotbar.add_child_to_horizontal_box(sb)
    ss.set_padding(unreal.Margin(3.0, 0.0, 3.0, 0.0))

    bdr = mk(unreal.Border, f"Border_Slot_{idx}", is_var=True)
    slot_tex = tex["T_UI_SlotSelected"] if idx == 0 else tex["T_UI_SlotBg"]
    bdr.set_editor_property("background", make_brush(slot_tex, unreal.SlateBrushDrawType.BOX, 0.22, (128.0, 128.0)))
    bdr.set_editor_property("padding", unreal.Margin(4.0, 3.0, 4.0, 3.0))
    sb.set_content(bdr)

    ov = mk(unreal.Overlay, f"Overlay_Slot_{idx}", is_var=False)
    bdr.set_content(ov)

    # Key number top-left (1..9)
    tk = mk(unreal.TextBlock, f"Txt_SlotKey_{idx}", is_var=False)
    tk.set_text(str(idx + 1))
    set_font(tk, 10, (0.76, 0.68, 0.52, 0.90), shadow=(1.0, 1.0))
    sk = ov.add_child_to_overlay(tk)
    sk.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_LEFT)
    sk.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_TOP)

    # Short Russian item name centered
    pname, pcnt = PREVIEW_SLOTS[idx]
    tn = mk(unreal.TextBlock, f"Txt_SlotName_{idx}", is_var=True)
    tn.set_text(pname)
    set_font(tn, 11, (0.96, 0.93, 0.86, 1.0), shadow=(1.0, 1.0))
    sn = ov.add_child_to_overlay(tn)
    sn.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_CENTER)
    sn.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_CENTER)

    # Stack count bottom-right
    tc = mk(unreal.TextBlock, f"Txt_SlotCount_{idx}", is_var=True)
    tc.set_text(pcnt if pcnt not in ("", "1") else "")
    set_font(tc, 12, (1.0, 0.92, 0.60, 1.0), shadow=(1.0, 1.0))
    sc = ov.add_child_to_overlay(tc)
    sc.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_RIGHT)
    sc.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_BOTTOM)

# ---------------------------------------------------------------------------
# C. Center Crosshair + Context Action Prompt ("E — ...") + Hook Throw Charge Bar
# ---------------------------------------------------------------------------
img_xhair = mk(unreal.Image, "Img_Crosshair", is_var=True)
img_xhair.set_editor_property("brush", make_brush(tex["T_Icon_Crosshair"], unreal.SlateBrushDrawType.IMAGE, 0.0, (24.0, 24.0), tint=(1.0, 0.98, 0.92, 0.85)))
s_xh = root.add_child_to_canvas(img_xhair)
set_canvas_slot(s_xh, (0.5, 0.5), (0.5, 0.5), (0.0, 0.0), (24.0, 24.0), align=(0.5, 0.5), auto_size=False)

box_prompt = mk(unreal.Border, "Box_Prompt", is_var=True)
box_prompt.set_editor_property("background", make_brush(tex["T_UI_PromptPill"], unreal.SlateBrushDrawType.BOX, 0.25, (256.0, 64.0)))
box_prompt.set_editor_property("padding", unreal.Margin(18.0, 7.0, 18.0, 7.0))
s_pr = root.add_child_to_canvas(box_prompt)
set_canvas_slot(s_pr, (0.5, 0.5), (0.5, 0.5), (0.0, 48.0), (260.0, 38.0), align=(0.5, 0.5), auto_size=True)

txt_prompt = mk(unreal.TextBlock, "Txt_Prompt", is_var=True)
txt_prompt.set_text("E — Подобрать кокос")
set_font(txt_prompt, 15, (0.98, 0.94, 0.84, 1.0))
box_prompt.set_content(txt_prompt)

# Hook charge bar (hidden when not charging hook throw)
box_hook = mk(unreal.SizeBox, "Box_HookCharge", is_var=True)
box_hook.set_width_override(160.0)
box_hook.set_height_override(10.0)
box_hook.set_visibility(unreal.SlateVisibility.COLLAPSED)
s_hk = root.add_child_to_canvas(box_hook)
set_canvas_slot(s_hk, (0.5, 0.5), (0.5, 0.5), (0.0, 86.0), (148.0, 9.0), align=(0.5, 0.5), auto_size=False)

bar_hook = mk(unreal.ProgressBar, "Bar_HookCharge", is_var=True)
bar_hook.set_percent(0.0)
bar_hook.set_fill_color_and_opacity(unreal.LinearColor(0.95, 0.76, 0.25, 1.0))
hst = bar_hook.get_editor_property("widget_style")
hst.set_editor_property("background_image", make_solid_brush((0.04, 0.03, 0.02, 0.85)))
hst.set_editor_property("fill_image", make_solid_brush((1.0, 1.0, 1.0, 1.0)))
bar_hook.set_editor_property("widget_style", hst)
box_hook.set_content(bar_hook)

# ---------------------------------------------------------------------------
# D. Top-Center Build Mode Banner (hidden unless B build mode is active)
# ---------------------------------------------------------------------------
box_build = mk(unreal.Border, "Box_BuildMode", is_var=True)
box_build.set_editor_property("background", make_brush(tex["T_UI_PanelWood"], unreal.SlateBrushDrawType.BOX, 0.22, (256.0, 256.0)))
box_build.set_editor_property("padding", unreal.Margin(20.0, 10.0, 20.0, 10.0))
box_build.set_visibility(unreal.SlateVisibility.COLLAPSED)
s_bm = root.add_child_to_canvas(box_build)
set_canvas_slot(s_bm, (0.5, 0.0), (0.5, 0.0), (0.0, 24.0), (540.0, 46.0), align=(0.5, 0.0), auto_size=True)

txt_build = mk(unreal.TextBlock, "Txt_BuildPiece", is_var=True)
txt_build.set_text("Стройка: Фундамент  •  Колесо — деталь  •  R — поворот  •  ЛКМ — поставить  •  G — разобрать")
set_font(txt_build, 14, (0.98, 0.90, 0.68, 1.0))
box_build.set_content(txt_build)

# ---------------------------------------------------------------------------
# E. Full-Screen Death / Respawn Overlay (hidden unless dead)
# ---------------------------------------------------------------------------
ov_death = mk(unreal.Border, "Overlay_Death", is_var=True)
ov_death.set_editor_property("background", make_solid_brush((0.10, 0.015, 0.015, 0.78)))
ov_death.set_editor_property("horizontal_alignment", unreal.HorizontalAlignment.H_ALIGN_CENTER)
ov_death.set_editor_property("vertical_alignment", unreal.VerticalAlignment.V_ALIGN_CENTER)
ov_death.set_visibility(unreal.SlateVisibility.COLLAPSED)
s_dt = root.add_child_to_canvas(ov_death)
set_canvas_slot(s_dt, (0.0, 0.0), (1.0, 1.0), (0.0, 0.0), (0.0, 0.0), align=(0.0, 0.0), auto_size=False)

card_death = mk(unreal.Border, "Card_Death", is_var=False)
card_death.set_editor_property("background", make_brush(tex["T_UI_PanelWood"], unreal.SlateBrushDrawType.BOX, 0.22, (256.0, 256.0)))
card_death.set_editor_property("padding", unreal.Margin(42.0, 30.0, 42.0, 30.0))
ov_death.set_content(card_death)

vb_death = mk(unreal.VerticalBox, "VBox_Death", is_var=False)
card_death.set_content(vb_death)

txt_dtitle = mk(unreal.TextBlock, "Txt_DeathTitle", is_var=False)
txt_dtitle.set_text("ВЫ ПОГИБЛИ")
set_font(txt_dtitle, 34, (0.94, 0.28, 0.24, 1.0), shadow=(2.0, 2.0))
s_d1 = vb_death.add_child_to_vertical_box(txt_dtitle)
s_d1.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_CENTER)
s_d1.set_padding(unreal.Margin(0.0, 0.0, 0.0, 12.0))

txt_dcause = mk(unreal.TextBlock, "Txt_DeathCause", is_var=True)
txt_dcause.set_text("Причина: обезвоживание")
set_font(txt_dcause, 18, (0.95, 0.90, 0.80, 1.0))
s_d2 = vb_death.add_child_to_vertical_box(txt_dcause)
s_d2.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_CENTER)
s_d2.set_padding(unreal.Margin(0.0, 0.0, 0.0, 16.0))

txt_dhint = mk(unreal.TextBlock, "Txt_RespawnHint", is_var=True)
txt_dhint.set_text("Возрождение на берегу через 6 сек...")
set_font(txt_dhint, 14, (0.80, 0.74, 0.62, 1.0))
s_d3 = vb_death.add_child_to_vertical_box(txt_dhint)
s_d3.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_CENTER)

# Compile & Save WBP_HUD
try:
    unreal.BlueprintEditorLibrary.remove_unused_nodes(wb)
except Exception:
    pass
unreal.BlueprintEditorLibrary.compile_blueprint(wb)
eal.save_asset(wb_path, only_if_is_dirty=False)
print("CREATED & COMPILED WBP_HUD OK")
