"""T28: Build WBP_Inventory (36-slot 4x9 grid + crafting panel) and WBP_PauseMenu (settings/save/quit) in dark wood & sailcloth style."""
import unreal

asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
eal = unreal.EditorAssetLibrary

tex = {
    "panel": eal.load_asset("/Game/SaltHorizon/UI/Textures/T_UI_PanelWood"),
    "slot": eal.load_asset("/Game/SaltHorizon/UI/Textures/T_UI_SlotBg"),
    "slot_sel": eal.load_asset("/Game/SaltHorizon/UI/Textures/T_UI_SlotSelected"),
    "pill": eal.load_asset("/Game/SaltHorizon/UI/Textures/T_UI_PromptPill"),
}


def make_brush(t, draw_as=unreal.SlateBrushDrawType.BOX, margin=0.22, size_xy=(64.0, 64.0), tint=(1.0, 1.0, 1.0, 1.0)):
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


def create_clean_wbp(name: str):
    path = f"/Game/SaltHorizon/UI/{name}"
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    eal.duplicate_asset("/Game/Variant_Shooter/UI/UI_Shooter", path)
    wb = eal.load_asset(path)
    unreal.BlueprintEditorLibrary.reparent_blueprint(wb, unreal.UserWidget)
    ev_graph = unreal.find_object(wb, "EventGraph")
    if ev_graph:
        try:
            unreal.BlueprintEditorLibrary.remove_graph(wb, ev_graph)
        except Exception:
            pass
    wt = unreal.find_object(wb, "WidgetTree")
    ov = unreal.find_object(wt, "Overlay_26")
    ov.clear_children()
    root = unreal.new_object(unreal.CanvasPanel, outer=wt, name="RootCanvas")
    sr = ov.add_child_to_overlay(root)
    sr.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_FILL)
    sr.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_FILL)
    return wb, wt, root, path


def style_button(btn, label_text: str, wt, font_size=14, accent=False):
    st = btn.get_editor_property("widget_style")
    base_tex = tex["slot_sel"] if accent else tex["slot"]
    st.set_editor_property("normal", make_brush(base_tex, unreal.SlateBrushDrawType.BOX, 0.22, (128.0, 44.0), (1.0, 1.0, 1.0, 1.0)))
    st.set_editor_property("hovered", make_brush(tex["slot_sel"], unreal.SlateBrushDrawType.BOX, 0.22, (128.0, 44.0), (1.08, 1.04, 0.95, 1.0)))
    st.set_editor_property("pressed", make_brush(tex["slot"], unreal.SlateBrushDrawType.BOX, 0.22, (128.0, 44.0), (0.85, 0.80, 0.72, 1.0)))
    btn.set_editor_property("widget_style", st)
    tb = unreal.new_object(unreal.TextBlock, outer=wt, name=f"Lbl_{btn.get_name()}")
    tb.set_text(label_text)
    set_font(tb, font_size, (1.0, 0.95, 0.80, 1.0) if accent else (0.94, 0.90, 0.82, 1.0))
    btn.set_content(tb)


# ===========================================================================
# 1. WBP_Inventory (/Game/SaltHorizon/UI/WBP_Inventory)
# ===========================================================================
def build_inventory():
    wb, wt, root, path = create_clean_wbp("WBP_Inventory")

    def mk(cls, name, is_var=True):
        w = unreal.new_object(cls, outer=wt, name=name)
        try:
            w.set_editor_property("is_variable", is_var)
        except Exception:
            pass
        return w

    # Soft dark backdrop
    bg = mk(unreal.Border, "Backdrop_Inv", False)
    bg.set_editor_property("background", make_solid_brush((0.02, 0.03, 0.04, 0.62)))
    bg.set_editor_property("horizontal_alignment", unreal.HorizontalAlignment.H_ALIGN_CENTER)
    bg.set_editor_property("vertical_alignment", unreal.VerticalAlignment.V_ALIGN_CENTER)
    s_bg = root.add_child_to_canvas(bg)
    set_canvas_slot(s_bg, (0.0, 0.0), (1.0, 1.0), (0.0, 0.0), (0.0, 0.0))

    # Main 2-column dark wood window
    win = mk(unreal.Border, "Panel_InvWindow", False)
    win.set_editor_property("background", make_brush(tex["panel"], unreal.SlateBrushDrawType.BOX, 0.20, (256.0, 256.0)))
    win.set_editor_property("padding", unreal.Margin(22.0, 18.0, 22.0, 18.0))
    bg.set_content(win)

    hbox_main = mk(unreal.HorizontalBox, "HBox_Main", False)
    win.set_content(hbox_main)

    # --- LEFT COLUMN: Inventory 4x9 grid + selected item card ---
    vb_left = mk(unreal.VerticalBox, "VBox_Left", False)
    sl = hbox_main.add_child_to_horizontal_box(vb_left)
    sl.set_padding(unreal.Margin(0.0, 0.0, 20.0, 0.0))

    hdr_inv = mk(unreal.TextBlock, "Txt_InvHeader", False)
    hdr_inv.set_text("ИНВЕНТАРЬ  •  Пояс (1–9) и рюкзак")
    set_font(hdr_inv, 18, (0.98, 0.90, 0.70, 1.0))
    sh = vb_left.add_child_to_vertical_box(hdr_inv)
    sh.set_padding(unreal.Margin(2.0, 0.0, 0.0, 10.0))

    grid = mk(unreal.UniformGridPanel, "Grid_Slots", True)
    grid.set_slot_padding(unreal.Margin(3.0, 3.0, 3.0, 3.0))
    sg = vb_left.add_child_to_vertical_box(grid)
    sg.set_padding(unreal.Margin(0.0, 0.0, 0.0, 12.0))

    PREVIEW = {
        0: ("Нож", ""),
        1: ("Копьё", ""),
        2: ("Крюк", ""),
        3: ("Кокос", "3"),
        4: ("Дерево", "20"),
        5: ("Верёвка", "10"),
        6: ("Пластик", "10"),
        9: ("Листья", "8"),
        10: ("Камень", "6"),
        11: ("Рыба", "2"),
    }
    for idx in range(36):
        row_i = idx // 9
        col_i = idx % 9
        sb = mk(unreal.SizeBox, f"Size_InvSlot_{idx}", False)
        sb.set_width_override(64.0)
        sb.set_height_override(64.0)
        grid.add_child_to_uniform_grid(sb, row_i, col_i)

        btn = mk(unreal.Button, f"Btn_InvSlot_{idx}", True)
        st = btn.get_editor_property("widget_style")
        base_t = tex["slot_sel"] if idx == 0 else tex["slot"]
        st.set_editor_property("normal", make_brush(base_t, unreal.SlateBrushDrawType.BOX, 0.22, (64.0, 64.0)))
        st.set_editor_property("hovered", make_brush(tex["slot_sel"], unreal.SlateBrushDrawType.BOX, 0.22, (64.0, 64.0)))
        st.set_editor_property("pressed", make_brush(tex["slot"], unreal.SlateBrushDrawType.BOX, 0.22, (64.0, 64.0)))
        btn.set_editor_property("widget_style", st)
        sb.set_content(btn)

        ov = mk(unreal.Overlay, f"Ov_InvSlot_{idx}", False)
        btn.set_content(ov)

        if idx < 9:
            tk = mk(unreal.TextBlock, f"Txt_InvKey_{idx}", False)
            tk.set_text(str(idx + 1))
            set_font(tk, 9, (0.78, 0.68, 0.48, 0.90), shadow=(1.0, 1.0))
            sk = ov.add_child_to_overlay(tk)
            sk.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_LEFT)
            sk.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_TOP)

        pname, pcnt = PREVIEW.get(idx, ("", ""))
        tn = mk(unreal.TextBlock, f"Txt_InvName_{idx}", True)
        tn.set_text(pname)
        set_font(tn, 10, (0.96, 0.93, 0.86, 1.0), shadow=(1.0, 1.0))
        sn = ov.add_child_to_overlay(tn)
        sn.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_CENTER)
        sn.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_CENTER)

        tc = mk(unreal.TextBlock, f"Txt_InvCount_{idx}", True)
        tc.set_text(pcnt)
        set_font(tc, 11, (1.0, 0.90, 0.55, 1.0), shadow=(1.0, 1.0))
        sc = ov.add_child_to_overlay(tc)
        sc.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_RIGHT)
        sc.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_BOTTOM)

    # Selected item details card
    info_bdr = mk(unreal.Border, "Panel_ItemInfo", True)
    info_bdr.set_editor_property("background", make_brush(tex["slot"], unreal.SlateBrushDrawType.BOX, 0.20, (128.0, 96.0)))
    info_bdr.set_editor_property("padding", unreal.Margin(14.0, 10.0, 14.0, 10.0))
    vb_left.add_child_to_vertical_box(info_bdr)

    vb_info = mk(unreal.VerticalBox, "VBox_Info", False)
    info_bdr.set_content(vb_info)

    t_title = mk(unreal.TextBlock, "Txt_SelItemTitle", True)
    t_title.set_text("Каменный нож")
    set_font(t_title, 16, (0.98, 0.90, 0.68, 1.0))
    vb_info.add_child_to_vertical_box(t_title)

    t_desc = mk(unreal.TextBlock, "Txt_SelItemDesc", True)
    t_desc.set_text("Острый прибрежный кремень на рукояти. Вскрывает кокосы, помогает в охоте и разделке.")
    set_font(t_desc, 12, (0.86, 0.82, 0.74, 1.0))
    s_td = vb_info.add_child_to_vertical_box(t_desc)
    s_td.set_padding(unreal.Margin(0.0, 4.0, 0.0, 10.0))

    hb_acts = mk(unreal.HorizontalBox, "HBox_ItemActions", False)
    vb_info.add_child_to_vertical_box(hb_acts)
    for bname, blbl, acc in (("Btn_ItemUse", "Использовать", True), ("Btn_ItemSplit", "Разделить", False), ("Btn_ItemDrop", "Выбросить (G)", False)):
        sb_b = mk(unreal.SizeBox, f"Sz_{bname}", False)
        sb_b.set_width_override(152.0)
        sb_b.set_height_override(34.0)
        shb = hb_acts.add_child_to_horizontal_box(sb_b)
        shb.set_padding(unreal.Margin(0.0, 0.0, 8.0, 0.0))
        b = mk(unreal.Button, bname, True)
        style_button(b, blbl, wt, 12, accent=acc)
        sb_b.set_content(b)

    # --- RIGHT COLUMN: Crafting Panel ---
    sb_right = mk(unreal.SizeBox, "Size_CraftCol", False)
    sb_right.set_width_override(370.0)
    hbox_main.add_child_to_horizontal_box(sb_right)

    vb_right = mk(unreal.VerticalBox, "VBox_Craft", False)
    sb_right.set_content(vb_right)

    hdr_cr = mk(unreal.TextBlock, "Txt_CraftHeader", False)
    hdr_cr.set_text("РЕМЕСЛО И КРАФТ")
    set_font(hdr_cr, 18, (0.98, 0.90, 0.70, 1.0))
    sc_h = vb_right.add_child_to_vertical_box(hdr_cr)
    sc_h.set_padding(unreal.Margin(2.0, 0.0, 0.0, 10.0))

    # Category tabs
    hb_tabs = mk(unreal.HorizontalBox, "HBox_CraftTabs", False)
    st_hb = vb_right.add_child_to_vertical_box(hb_tabs)
    st_hb.set_padding(unreal.Margin(0.0, 0.0, 0.0, 8.0))
    for tname, tlbl, acc in (("Btn_Cat_All", "Всё", True), ("Btn_Cat_Tools", "Инстр.", False), ("Btn_Cat_Surv", "Выжив.", False), ("Btn_Cat_Build", "Плот", False)):
        sb_t = mk(unreal.SizeBox, f"Sz_{tname}", False)
        sb_t.set_width_override(86.0)
        sb_t.set_height_override(30.0)
        s_t = hb_tabs.add_child_to_horizontal_box(sb_t)
        s_t.set_padding(unreal.Margin(0.0, 0.0, 6.0, 0.0))
        bt = mk(unreal.Button, tname, True)
        style_button(bt, tlbl, wt, 11, accent=acc)
        sb_t.set_content(bt)

    # Scrollable recipe list
    sb_scr = mk(unreal.SizeBox, "Size_RecipeScroll", False)
    sb_scr.set_height_override(318.0)
    s_sc = vb_right.add_child_to_vertical_box(sb_scr)
    s_sc.set_padding(unreal.Margin(0.0, 0.0, 0.0, 10.0))

    scr = mk(unreal.ScrollBox, "Scroll_Recipes", True)
    sb_scr.set_content(scr)

    vb_rec = mk(unreal.VerticalBox, "VBox_Recipes", True)
    scr.add_child(vb_rec)

    SAMPLE_RECIPES = [
        ("Верёвка", "Листья пальмы ×2", True),
        ("Каменный топор", "Дерево ×2, Камень ×2, Верёвка ×1", True),
        ("Копьё для рыбалки", "Дерево ×3, Верёвка ×1", True),
        ("Крюк на верёвке", "Дерево ×2, Верёвка ×2, Пластик ×1", True),
        ("Костёр", "Дерево ×4, Камень ×4", True),
        ("Травяной чай", "Листья ×2, Кокос ×1", False),
    ]
    for r_i, (rname, rcost, can_c) in enumerate(SAMPLE_RECIPES):
        rb = mk(unreal.Border, f"Row_Recipe_{r_i}", False)
        rb.set_editor_property("background", make_brush(tex["slot_sel"] if r_i == 0 else tex["slot"], unreal.SlateBrushDrawType.BOX, 0.22, (128.0, 48.0)))
        rb.set_editor_property("padding", unreal.Margin(12.0, 7.0, 12.0, 7.0))
        srb = vb_rec.add_child_to_vertical_box(rb)
        srb.set_padding(unreal.Margin(0.0, 0.0, 0.0, 5.0))
        vbr = mk(unreal.VerticalBox, f"VB_Rec_{r_i}", False)
        rb.set_content(vbr)
        t1 = mk(unreal.TextBlock, f"Txt_RecName_{r_i}", False)
        t1.set_text(rname)
        set_font(t1, 13, (0.98, 0.94, 0.84, 1.0) if can_c else (0.58, 0.54, 0.48, 0.85))
        vbr.add_child_to_vertical_box(t1)
        t2 = mk(unreal.TextBlock, f"Txt_RecCost_{r_i}", False)
        t2.set_text(rcost)
        set_font(t2, 11, (0.76, 0.86, 0.66, 1.0) if can_c else (0.86, 0.46, 0.42, 0.90))
        vbr.add_child_to_vertical_box(t2)

    txt_cr_stat = mk(unreal.TextBlock, "Txt_CraftStatus", True)
    txt_cr_stat.set_text("Выбрано: Верёвка  •  Ресурсов хватает")
    set_font(txt_cr_stat, 12, (0.72, 0.92, 0.62, 1.0))
    scs = vb_right.add_child_to_vertical_box(txt_cr_stat)
    scs.set_padding(unreal.Margin(2.0, 0.0, 0.0, 8.0))

    sb_craft = mk(unreal.SizeBox, "Sz_BtnCraft", False)
    sb_craft.set_height_override(42.0)
    vb_right.add_child_to_vertical_box(sb_craft)
    btn_craft = mk(unreal.Button, "Btn_Craft", True)
    style_button(btn_craft, "СОЗДАТЬ ПРЕДМЕТ", wt, 15, accent=True)
    sb_craft.set_content(btn_craft)

    unreal.BlueprintEditorLibrary.compile_blueprint(wb)
    eal.save_asset(path, only_if_is_dirty=False)
    print("CREATED & COMPILED WBP_Inventory OK")


# ===========================================================================
# 2. WBP_PauseMenu (/Game/SaltHorizon/UI/WBP_PauseMenu)
# ===========================================================================
def build_pause_menu():
    wb, wt, root, path = create_clean_wbp("WBP_PauseMenu")

    def mk(cls, name, is_var=True):
        w = unreal.new_object(cls, outer=wt, name=name)
        try:
            w.set_editor_property("is_variable", is_var)
        except Exception:
            pass
        return w

    bg = mk(unreal.Border, "Backdrop_Pause", False)
    bg.set_editor_property("background", make_solid_brush((0.02, 0.03, 0.04, 0.68)))
    bg.set_editor_property("horizontal_alignment", unreal.HorizontalAlignment.H_ALIGN_CENTER)
    bg.set_editor_property("vertical_alignment", unreal.VerticalAlignment.V_ALIGN_CENTER)
    s_bg = root.add_child_to_canvas(bg)
    set_canvas_slot(s_bg, (0.0, 0.0), (1.0, 1.0), (0.0, 0.0), (0.0, 0.0))

    sb_card = mk(unreal.SizeBox, "Size_PauseCard", False)
    sb_card.set_width_override(430.0)
    bg.set_content(sb_card)

    card = mk(unreal.Border, "Panel_PauseCard", False)
    card.set_editor_property("background", make_brush(tex["panel"], unreal.SlateBrushDrawType.BOX, 0.20, (256.0, 256.0)))
    card.set_editor_property("padding", unreal.Margin(28.0, 24.0, 28.0, 24.0))
    sb_card.set_content(card)

    vb = mk(unreal.VerticalBox, "VBox_Pause", False)
    card.set_content(vb)

    t_game = mk(unreal.TextBlock, "Txt_GameTitle", False)
    t_game.set_text("СОЛЁНЫЙ ГОРИЗОНТ")
    set_font(t_game, 24, (0.98, 0.90, 0.68, 1.0), shadow=(2.0, 2.0))
    s1 = vb.add_child_to_vertical_box(t_game)
    s1.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_CENTER)

    t_sub = mk(unreal.TextBlock, "Txt_PauseSub", False)
    t_sub.set_text("ПАУЗА И НАСТРОЙКИ")
    set_font(t_sub, 12, (0.76, 0.72, 0.62, 1.0))
    s2 = vb.add_child_to_vertical_box(t_sub)
    s2.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_CENTER)
    s2.set_padding(unreal.Margin(0.0, 2.0, 0.0, 18.0))

    def add_menu_btn(bname, blbl, accent=False):
        sbb = mk(unreal.SizeBox, f"Sz_{bname}", False)
        sbb.set_height_override(42.0)
        sb_slot = vb.add_child_to_vertical_box(sbb)
        sb_slot.set_padding(unreal.Margin(0.0, 0.0, 0.0, 8.0))
        b = mk(unreal.Button, bname, True)
        style_button(b, blbl, wt, 15, accent=accent)
        sbb.set_content(b)

    add_menu_btn("Btn_Resume", "ПРОДОЛЖИТЬ ИГРУ", accent=True)
    add_menu_btn("Btn_Save", "СОХРАНИТЬ МИР", accent=False)

    # Graphics quality row
    t_gfx = mk(unreal.TextBlock, "Txt_GfxLabel", False)
    t_gfx.set_text("Качество графики")
    set_font(t_gfx, 13, (0.92, 0.88, 0.78, 1.0))
    sg_l = vb.add_child_to_vertical_box(t_gfx)
    sg_l.set_padding(unreal.Margin(2.0, 8.0, 0.0, 4.0))

    hb_gfx = mk(unreal.HorizontalBox, "HBox_Gfx", False)
    sg_b = vb.add_child_to_vertical_box(hb_gfx)
    sg_b.set_padding(unreal.Margin(0.0, 0.0, 0.0, 10.0))
    for gname, glbl, acc in (("Btn_Gfx_Low", "Низк.", False), ("Btn_Gfx_Med", "Сред.", False), ("Btn_Gfx_High", "Высок.", False), ("Btn_Gfx_Epic", "Эпик", True)):
        sb_g = mk(unreal.SizeBox, f"Sz_{gname}", False)
        sb_g.set_width_override(88.0)
        sb_g.set_height_override(32.0)
        s_g = hb_gfx.add_child_to_horizontal_box(sb_g)
        s_g.set_padding(unreal.Margin(0.0, 0.0, 6.0, 0.0))
        bg_btn = mk(unreal.Button, gname, True)
        style_button(bg_btn, glbl, wt, 12, accent=acc)
        sb_g.set_content(bg_btn)

    # Volume & FOV Sliders
    def add_slider(lbl_text, slider_name, txt_name, val_norm, val_str):
        hb_s = mk(unreal.HorizontalBox, f"HB_{slider_name}", False)
        ss = vb.add_child_to_vertical_box(hb_s)
        ss.set_padding(unreal.Margin(2.0, 4.0, 2.0, 2.0))
        tl = mk(unreal.TextBlock, f"Lbl_{slider_name}", False)
        tl.set_text(lbl_text)
        set_font(tl, 13, (0.92, 0.88, 0.78, 1.0))
        sl1 = hb_s.add_child_to_horizontal_box(tl)
        sl1.set_size(unreal.SlateChildSize(value=1.0, size_rule=unreal.SlateSizeRule.FILL))
        tv = mk(unreal.TextBlock, txt_name, True)
        tv.set_text(val_str)
        set_font(tv, 13, (0.98, 0.90, 0.65, 1.0))
        hb_s.add_child_to_horizontal_box(tv)

        sl = mk(unreal.Slider, slider_name, True)
        sl.set_value(val_norm)
        sl.set_slider_bar_color(unreal.LinearColor(0.32, 0.25, 0.16, 1.0))
        sl.set_slider_handle_color(unreal.LinearColor(0.95, 0.78, 0.34, 1.0))
        ssl = vb.add_child_to_vertical_box(sl)
        ssl.set_padding(unreal.Margin(0.0, 0.0, 0.0, 8.0))

    add_slider("Громкость звука", "Slider_Volume", "Txt_Volume", 0.85, "85%")
    add_slider("Поле зрения (FOV)", "Slider_FOV", "Txt_FOV", 0.50, "90°")

    add_menu_btn("Btn_MainMenu", "В ГЛАВНОЕ МЕНЮ", accent=False)
    add_menu_btn("Btn_Quit", "ВЫХОД ИЗ ИГРЫ", accent=False)

    unreal.BlueprintEditorLibrary.compile_blueprint(wb)
    eal.save_asset(path, only_if_is_dirty=False)
    print("CREATED & COMPILED WBP_PauseMenu OK")


build_inventory()
build_pause_menu()
