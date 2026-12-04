"""T33: Import parchment/journal/pin textures and build WBP_Map, WBP_Journal, and WBP_Skills in UE 5.8."""
import os
import unreal

eal = unreal.EditorAssetLibrary
atools = unreal.AssetToolsHelpers.get_asset_tools()

TEX_SRC = r"C:\SaltHorizon\Intermediate\T33_UI_Tex"
TEX_DEST = "/Game/SaltHorizon/UI/Textures"
UI_DEST = "/Game/SaltHorizon/UI"


def import_ui_textures():
    tasks = []
    for fn in ["T_UI_ParchmentMap.png", "T_UI_JournalPage.png", "T_UI_PlayerPin.png", "T_UI_IslandPin.png"]:
        t = unreal.AssetImportTask()
        t.filename = os.path.join(TEX_SRC, fn)
        t.destination_path = TEX_DEST
        t.replace_existing = True
        t.automated = True
        t.save = True
        tasks.append(t)
    atools.import_asset_tasks(tasks)
    for name in ["T_UI_ParchmentMap", "T_UI_JournalPage", "T_UI_PlayerPin", "T_UI_IslandPin"]:
        tex = eal.load_asset(f"{TEX_DEST}/{name}")
        tex.set_editor_property("srgb", True)
        tex.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_UI)
        eal.save_asset(f"{TEX_DEST}/{name}", only_if_is_dirty=False)
    print("IMPORTED T33 UI TEXTURES OK")


def load_tex():
    return {
        "panel": eal.load_asset(f"{TEX_DEST}/T_UI_PanelWood"),
        "slot": eal.load_asset(f"{TEX_DEST}/T_UI_SlotBg"),
        "slot_sel": eal.load_asset(f"{TEX_DEST}/T_UI_SlotSelected"),
        "map": eal.load_asset(f"{TEX_DEST}/T_UI_ParchmentMap"),
        "page": eal.load_asset(f"{TEX_DEST}/T_UI_JournalPage"),
        "pin_player": eal.load_asset(f"{TEX_DEST}/T_UI_PlayerPin"),
        "pin_island": eal.load_asset(f"{TEX_DEST}/T_UI_IslandPin"),
    }


def make_brush(t, draw_as=unreal.SlateBrushDrawType.BOX, margin=0.20, size_xy=(64.0, 64.0), tint=(1.0, 1.0, 1.0, 1.0)):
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


def set_font(tb, size: int, color=(0.95, 0.91, 0.83, 1.0), shadow=(1.2, 1.2), dark_ink=False):
    f = tb.get_editor_property("font")
    f.set_editor_property("size", int(size))
    tb.set_editor_property("font", f)
    tb.set_editor_property("color_and_opacity", unreal.SlateColor(unreal.LinearColor(*color)))
    if dark_ink:
        tb.set_editor_property("shadow_offset", unreal.Vector2D(0.0, 0.0))
        tb.set_editor_property("shadow_color_and_opacity", unreal.LinearColor(0.0, 0.0, 0.0, 0.0))
    else:
        tb.set_editor_property("shadow_offset", unreal.Vector2D(shadow[0], shadow[1]))
        tb.set_editor_property("shadow_color_and_opacity", unreal.LinearColor(0.02, 0.015, 0.01, 0.88))


def set_canvas_slot(slot, anchor_min, anchor_max, pos, size, align=(0.0, 0.0), auto_size=False):
    anc = unreal.Anchors()
    anc.minimum = unreal.Vector2D(*anchor_min)
    anc.maximum = unreal.Vector2D(*anchor_max)
    slot.set_anchors(anc)
    slot.set_alignment(unreal.Vector2D(*align))
    slot.set_position(unreal.Vector2D(*pos))
    slot.set_size(unreal.Vector2D(*size))
    slot.set_auto_size(auto_size)


def style_btn(btn, label, wt, tex, font_size=13, accent=False):
    st = btn.get_editor_property("widget_style")
    st.set_editor_property("normal", make_brush(tex["slot_sel"] if accent else tex["slot"], unreal.SlateBrushDrawType.BOX, 0.22, (100.0, 36.0)))
    st.set_editor_property("hovered", make_brush(tex["slot_sel"], unreal.SlateBrushDrawType.BOX, 0.22, (100.0, 36.0), (1.08, 1.04, 0.96, 1.0)))
    st.set_editor_property("pressed", make_brush(tex["slot"], unreal.SlateBrushDrawType.BOX, 0.22, (100.0, 36.0), (0.85, 0.80, 0.72, 1.0)))
    btn.set_editor_property("widget_style", st)
    tb = unreal.new_object(unreal.TextBlock, outer=wt, name=f"Lbl_{btn.get_name()}")
    tb.set_text(label)
    set_font(tb, font_size, (1.0, 0.95, 0.80, 1.0) if accent else (0.94, 0.90, 0.82, 1.0))
    btn.set_content(tb)


def create_clean_wbp(name: str):
    path = f"{UI_DEST}/{name}"
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    eal.duplicate_asset("/Game/Variant_Shooter/UI/UI_Shooter", path)
    wb = eal.load_asset(path)
    unreal.BlueprintEditorLibrary.reparent_blueprint(wb, unreal.UserWidget)
    ev = unreal.find_object(wb, "EventGraph")
    if ev:
        try:
            unreal.BlueprintEditorLibrary.remove_graph(wb, ev)
        except Exception:
            pass
    wt = unreal.find_object(wb, "WidgetTree")
    ov = unreal.find_object(wt, "Overlay_26")
    ov.clear_children()

    def mk(cls, wname, is_var=True):
        w = unreal.new_object(cls, outer=wt, name=wname)
        try:
            w.set_editor_property("is_variable", is_var)
        except Exception:
            pass
        return w

    root = mk(unreal.CanvasPanel, "RootCanvas", False)
    sr = ov.add_child_to_overlay(root)
    sr.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_FILL)
    sr.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_FILL)
    return wb, wt, root, mk, path


def build_wbp_map(tex):
    wb, wt, root, mk, path = create_clean_wbp("WBP_Map")

    # Outer weathered dark-wood frame centered on screen
    frame = mk(unreal.Border, "Panel_MapFrame", False)
    frame.set_editor_property("background", make_brush(tex["panel"], unreal.SlateBrushDrawType.BOX, 0.18, (256.0, 256.0)))
    frame.set_editor_property("padding", unreal.Margin(22.0, 18.0, 22.0, 18.0))
    sf = root.add_child_to_canvas(frame)
    set_canvas_slot(sf, (0.5, 0.5), (0.5, 0.5), (0.0, 0.0), (1040.0, 790.0), align=(0.5, 0.5), auto_size=True)

    vb = mk(unreal.VerticalBox, "VBox_Map", False)
    frame.set_content(vb)

    # Top header row (Title + Coords + Close button)
    hb_top = mk(unreal.HorizontalBox, "HBox_MapHeader", False)
    vb.add_child_to_vertical_box(hb_top).set_padding(unreal.Margin(0.0, 0.0, 0.0, 10.0))

    t_title = mk(unreal.TextBlock, "Txt_MapTitle", False)
    t_title.set_text("КАРТА АРХИПЕЛАГА  «СОЛЁНЫЙ ГОРИЗОНТ»")
    set_font(t_title, 20, (1.0, 0.90, 0.64, 1.0))
    st1 = hb_top.add_child_to_horizontal_box(t_title)
    st1.set_size(unreal.SlateChildSize(value=1.0, size_rule=unreal.SlateSizeRule.FILL))
    st1.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_CENTER)

    t_coords = mk(unreal.TextBlock, "Txt_MapCoords", True)
    t_coords.set_text("14°22' С.Ш.  •  171°08' З.Д.  •  Биом: Тропический пляж")
    set_font(t_coords, 13, (0.86, 0.82, 0.72, 1.0))
    stc = hb_top.add_child_to_horizontal_box(t_coords)
    stc.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_CENTER)
    stc.set_padding(unreal.Margin(0.0, 0.0, 16.0, 0.0))

    sb_cl = mk(unreal.SizeBox, "Sz_MapClose", False)
    sb_cl.set_width_override(112.0)
    sb_cl.set_height_override(34.0)
    hb_top.add_child_to_horizontal_box(sb_cl)
    btn_cl = mk(unreal.Button, "Btn_MapClose", True)
    style_btn(btn_cl, "ЗАКРЫТЬ [M]", wt, tex, 12)
    sb_cl.set_content(btn_cl)

    # Parchment map viewport (960 x 660) with overlay Canvas_MapMarkers
    sb_map = mk(unreal.SizeBox, "Sz_MapArea", False)
    sb_map.set_width_override(960.0)
    sb_map.set_height_override(650.0)
    vb.add_child_to_vertical_box(sb_map)

    ov_map = mk(unreal.Overlay, "Overlay_MapArea", False)
    sb_map.set_content(ov_map)

    img_parch = mk(unreal.Image, "Img_MapParchment", True)
    img_parch.set_editor_property("brush", make_brush(tex["map"], unreal.SlateBrushDrawType.IMAGE, 0.0, (960.0, 650.0)))
    s_im = ov_map.add_child_to_overlay(img_parch)
    s_im.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_FILL)
    s_im.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_FILL)

    cvs_marks = mk(unreal.CanvasPanel, "Canvas_MapMarkers", True)
    s_cm = ov_map.add_child_to_overlay(cvs_marks)
    s_cm.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_FILL)
    s_cm.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_FILL)

    # Sample discovered island stamps (C++ replaces/updates dynamically via Canvas_MapMarkers)
    sample_islands = [
        ("Остров Прибоя", 0.48, 0.52),
        ("Атолл Рифов", 0.28, 0.34),
        ("Скалы Буревестника", 0.69, 0.30),
        ("Вулкан Пепла", 0.24, 0.72),
        ("Маяк «Альбатрос»", 0.74, 0.66),
    ]
    for idx, (iname, nx, ny) in enumerate(sample_islands):
        vb_p = mk(unreal.VerticalBox, f"PinIsland_{idx}", False)
        sp = cvs_marks.add_child_to_canvas(vb_p)
        set_canvas_slot(sp, (nx, ny), (nx, ny), (0.0, 0.0), (140.0, 60.0), align=(0.5, 0.5), auto_size=True)
        im_i = mk(unreal.Image, f"Img_Island_{idx}", False)
        im_i.set_editor_property("brush", make_brush(tex["pin_island"], unreal.SlateBrushDrawType.IMAGE, 0.0, (36.0, 36.0)))
        vb_p.add_child_to_vertical_box(im_i).set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_CENTER)
        tb_i = mk(unreal.TextBlock, f"Txt_Island_{idx}", False)
        tb_i.set_text(iname)
        set_font(tb_i, 12, (0.20, 0.13, 0.08, 1.0), dark_ink=True)
        vb_p.add_child_to_vertical_box(tb_i).set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_CENTER)

    # Player arrow marker (C++ moves via CanvasPanelSlot & rotates via SetRenderTransformAngle!)
    img_pl = mk(unreal.Image, "Img_PlayerPin", True)
    img_pl.set_editor_property("brush", make_brush(tex["pin_player"], unreal.SlateBrushDrawType.IMAGE, 0.0, (28.0, 28.0)))
    spl = cvs_marks.add_child_to_canvas(img_pl)
    set_canvas_slot(spl, (0.48, 0.50), (0.48, 0.50), (0.0, 0.0), (28.0, 28.0), align=(0.5, 0.5))

    # Footer legend
    t_leg = mk(unreal.TextBlock, "Txt_MapLegend", True)
    t_leg.set_text("Подзорная труба отмечает новые острова на карте  •  Красная стрелка — ваша позиция и курс")
    set_font(t_leg, 12, (0.78, 0.74, 0.66, 0.95))
    slg = vb.add_child_to_vertical_box(t_leg)
    slg.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_CENTER)
    slg.set_padding(unreal.Margin(0.0, 8.0, 0.0, 0.0))

    unreal.BlueprintEditorLibrary.compile_blueprint(wb)
    eal.save_asset(path, only_if_is_dirty=False)
    print("BUILT & COMPILED WBP_Map OK")


def build_wbp_journal(tex):
    wb, wt, root, mk, path = create_clean_wbp("WBP_Journal")

    frame = mk(unreal.Border, "Panel_JournalFrame", False)
    frame.set_editor_property("background", make_brush(tex["panel"], unreal.SlateBrushDrawType.BOX, 0.18, (256.0, 256.0)))
    frame.set_editor_property("padding", unreal.Margin(24.0, 20.0, 24.0, 20.0))
    sf = root.add_child_to_canvas(frame)
    set_canvas_slot(sf, (0.5, 0.5), (0.5, 0.5), (0.0, 0.0), (1020.0, 720.0), align=(0.5, 0.5), auto_size=True)

    vb = mk(unreal.VerticalBox, "VBox_Journal", False)
    frame.set_content(vb)

    # Header
    hb_top = mk(unreal.HorizontalBox, "HBox_JournalHeader", False)
    vb.add_child_to_vertical_box(hb_top).set_padding(unreal.Margin(0.0, 0.0, 0.0, 14.0))

    t_title = mk(unreal.TextBlock, "Txt_JournalTitle", False)
    t_title.set_text("ЖУРНАЛ ЭКСПЕДИЦИИ  «АЛЬБАТРОС»")
    set_font(t_title, 20, (1.0, 0.90, 0.64, 1.0))
    st1 = hb_top.add_child_to_horizontal_box(t_title)
    st1.set_size(unreal.SlateChildSize(value=1.0, size_rule=unreal.SlateSizeRule.FILL))
    st1.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_CENTER)

    t_cnt = mk(unreal.TextBlock, "Txt_NotesCounter", True)
    t_cnt.set_text("Записки: 1 / 16   •   Трофеи: 0 / 3")
    set_font(t_cnt, 13, (0.86, 0.80, 0.68, 1.0))
    scnt = hb_top.add_child_to_horizontal_box(t_cnt)
    scnt.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_CENTER)
    scnt.set_padding(unreal.Margin(0.0, 0.0, 16.0, 0.0))

    sb_cl = mk(unreal.SizeBox, "Sz_JournalClose", False)
    sb_cl.set_width_override(112.0)
    sb_cl.set_height_override(34.0)
    hb_top.add_child_to_horizontal_box(sb_cl)
    btn_cl = mk(unreal.Button, "Btn_JournalClose", True)
    style_btn(btn_cl, "ЗАКРЫТЬ [J]", wt, tex, 12)
    sb_cl.set_content(btn_cl)

    # 2-column body
    hb_body = mk(unreal.HorizontalBox, "HBox_JournalBody", False)
    vb.add_child_to_vertical_box(hb_body)

    # LEFT COLUMN (420px): Current Quest + Trophies + Scrollable Notes List
    sb_left = mk(unreal.SizeBox, "Sz_JournalLeft", False)
    sb_left.set_width_override(420.0)
    sb_left.set_height_override(610.0)
    hb_body.add_child_to_horizontal_box(sb_left).set_padding(unreal.Margin(0.0, 0.0, 18.0, 0.0))

    vb_l = mk(unreal.VerticalBox, "VBox_JournalLeft", False)
    sb_left.set_content(vb_l)

    # Current Quest card
    q_card = mk(unreal.Border, "Panel_CurrentQuest", False)
    q_card.set_editor_property("background", make_brush(tex["slot_sel"], unreal.SlateBrushDrawType.BOX, 0.22, (128.0, 96.0)))
    q_card.set_editor_property("padding", unreal.Margin(14.0, 10.0, 14.0, 12.0))
    vb_l.add_child_to_vertical_box(q_card).set_padding(unreal.Margin(0.0, 0.0, 0.0, 12.0))

    vb_q = mk(unreal.VerticalBox, "VBox_Quest", False)
    q_card.set_content(vb_q)
    t_qh = mk(unreal.TextBlock, "Txt_QuestTag", False)
    t_qh.set_text("ТЕКУЩАЯ ЦЕЛЬ")
    set_font(t_qh, 11, (0.98, 0.82, 0.44, 1.0))
    vb_q.add_child_to_vertical_box(t_qh)

    t_qt = mk(unreal.TextBlock, "Txt_CurrentQuestTitle", True)
    t_qt.set_text("Построить плот и найти следы «Альбатроса»")
    set_font(t_qt, 14, (0.98, 0.95, 0.88, 1.0))
    t_qt.set_editor_property("auto_wrap_text", True)
    vb_q.add_child_to_vertical_box(t_qt).set_padding(unreal.Margin(0.0, 3.0, 0.0, 3.0))

    t_qd = mk(unreal.TextBlock, "Txt_CurrentQuestDesc", True)
    t_qd.set_text("Соберите брёвна и верёвки, соберите первый плот и осмотрите соседние острова с помощью подзорной трубы.")
    set_font(t_qd, 12, (0.82, 0.78, 0.70, 1.0))
    t_qd.set_editor_property("auto_wrap_text", True)
    vb_q.add_child_to_vertical_box(t_qd)

    # Trophies card
    tr_card = mk(unreal.Border, "Panel_Trophies", False)
    tr_card.set_editor_property("background", make_brush(tex["slot"], unreal.SlateBrushDrawType.BOX, 0.22, (128.0, 96.0)))
    tr_card.set_editor_property("padding", unreal.Margin(14.0, 10.0, 14.0, 10.0))
    vb_l.add_child_to_vertical_box(tr_card).set_padding(unreal.Margin(0.0, 0.0, 0.0, 12.0))

    vb_tr = mk(unreal.VerticalBox, "VBox_Trophies", True)
    tr_card.set_content(vb_tr)
    t_th = mk(unreal.TextBlock, "Txt_TrophyHeader", False)
    t_th.set_text("ОХОТА НА ХИЩНИКОВ (ТРОФЕИ)")
    set_font(t_th, 11, (0.92, 0.72, 0.44, 1.0))
    vb_tr.add_child_to_vertical_box(t_th).set_padding(unreal.Margin(0.0, 0.0, 0.0, 5.0))

    for tidx, tname in enumerate(["[ ]  Солёный крокодил — мангровое логово", "[ ]  Каменный групер — глубокий риф", "[ ]  Гигантский осьминог — затонувший трюм"]):
        tt = mk(unreal.TextBlock, f"Txt_Trophy_{tidx}", True)
        tt.set_text(tname)
        set_font(tt, 12, (0.84, 0.80, 0.72, 1.0))
        vb_tr.add_child_to_vertical_box(tt).set_padding(unreal.Margin(0.0, 2.0, 0.0, 2.0))

    # Notes list header + ScrollBox
    t_nh = mk(unreal.TextBlock, "Txt_NotesListHeader", False)
    t_nh.set_text("НАЙДЕННЫЕ ЗАПИСКИ")
    set_font(t_nh, 12, (0.88, 0.80, 0.62, 1.0))
    vb_l.add_child_to_vertical_box(t_nh).set_padding(unreal.Margin(2.0, 0.0, 0.0, 6.0))

    scr_n = mk(unreal.ScrollBox, "Scroll_NotesList", True)
    s_sn = vb_l.add_child_to_vertical_box(scr_n)
    s_sn.set_size(unreal.SlateChildSize(value=1.0, size_rule=unreal.SlateSizeRule.FILL))

    sample_notes = [
        ("№1  Вера Ланская — После шторма", True),
        ("№2  [Не найдено]", False),
        ("№3  [Не найдено]", False),
        ("№4  [Не найдено]", False),
    ]
    for nidx, (nlabel, found) in enumerate(sample_notes):
        sb_n = mk(unreal.SizeBox, f"Sz_NoteRow_{nidx}", False)
        sb_n.set_height_override(36.0)
        scr_n.add_child(sb_n).set_padding(unreal.Margin(0.0, 0.0, 0.0, 6.0))
        bn = mk(unreal.Button, f"Btn_Note_{nidx}", False)
        style_btn(bn, nlabel, wt, tex, 12, accent=found)
        sb_n.set_content(bn)

    # RIGHT COLUMN (540px): Parchment Note Reader
    page_b = mk(unreal.Border, "Panel_NoteReader", False)
    page_b.set_editor_property("background", make_brush(tex["page"], unreal.SlateBrushDrawType.IMAGE, 0.0, (520.0, 610.0)))
    page_b.set_editor_property("padding", unreal.Margin(36.0, 32.0, 36.0, 32.0))
    sb_r = mk(unreal.SizeBox, "Sz_JournalRight", False)
    sb_r.set_width_override(520.0)
    sb_r.set_height_override(610.0)
    hb_body.add_child_to_horizontal_box(sb_r)
    sb_r.set_content(page_b)

    vb_r = mk(unreal.VerticalBox, "VBox_NoteReader", False)
    page_b.set_content(vb_r)

    t_nt = mk(unreal.TextBlock, "Txt_NoteTitle", True)
    t_nt.set_text("Записка №1 — После шторма")
    set_font(t_nt, 19, (0.18, 0.11, 0.06, 1.0), dark_ink=True)
    vb_r.add_child_to_vertical_box(t_nt)

    t_na = mk(unreal.TextBlock, "Txt_NoteAuthor", True)
    t_na.set_text("Океанолог Вера Ланская  •  Судно «Альбатрос»")
    set_font(t_na, 12, (0.40, 0.27, 0.16, 1.0), dark_ink=True)
    vb_r.add_child_to_vertical_box(t_na).set_padding(unreal.Margin(0.0, 4.0, 0.0, 18.0))

    t_nb = mk(unreal.TextBlock, "Txt_NoteBody", True)
    t_nb.set_text(
        "Шквал налетел на закате, когда мы уже видели огоньки старого маяка к востоку от рифа. "
        "Капитан Орлов успел спустить шлюпку, но волна разбросала припасы по всему архипелагу.\n\n"
        "Если кто-то найдёт этот листок — держите курс на дым вулкана и восточный маяк. "
        "Механик Гусев забрал с собой сигнальную горелку: зажгите маяк, и проходящие суда увидят нас за двадцать миль."
    )
    set_font(t_nb, 14, (0.20, 0.14, 0.09, 1.0), dark_ink=True)
    t_nb.set_editor_property("auto_wrap_text", True)
    vb_r.add_child_to_vertical_box(t_nb)

    unreal.BlueprintEditorLibrary.compile_blueprint(wb)
    eal.save_asset(path, only_if_is_dirty=False)
    print("BUILT & COMPILED WBP_Journal OK")


def build_wbp_skills(tex):
    wb, wt, root, mk, path = create_clean_wbp("WBP_Skills")

    frame = mk(unreal.Border, "Panel_SkillsFrame", False)
    frame.set_editor_property("background", make_brush(tex["panel"], unreal.SlateBrushDrawType.BOX, 0.18, (256.0, 256.0)))
    frame.set_editor_property("padding", unreal.Margin(28.0, 22.0, 28.0, 22.0))
    sf = root.add_child_to_canvas(frame)
    set_canvas_slot(sf, (0.5, 0.5), (0.5, 0.5), (0.0, 0.0), (740.0, 620.0), align=(0.5, 0.5), auto_size=True)

    sb_w = mk(unreal.SizeBox, "Sz_SkillsWidth", False)
    sb_w.set_width_override(680.0)
    frame.set_content(sb_w)

    vb = mk(unreal.VerticalBox, "VBox_Skills", False)
    sb_w.set_content(vb)

    # Header
    hb_top = mk(unreal.HorizontalBox, "HBox_SkillsHeader", False)
    vb.add_child_to_vertical_box(hb_top).set_padding(unreal.Margin(0.0, 0.0, 0.0, 16.0))

    t_title = mk(unreal.TextBlock, "Txt_SkillsTitle", False)
    t_title.set_text("НАВЫКИ ВЫЖИВАНИЯ")
    set_font(t_title, 22, (1.0, 0.90, 0.64, 1.0))
    st1 = hb_top.add_child_to_horizontal_box(t_title)
    st1.set_size(unreal.SlateChildSize(value=1.0, size_rule=unreal.SlateSizeRule.FILL))
    st1.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_CENTER)

    sb_cl = mk(unreal.SizeBox, "Sz_SkillsClose", False)
    sb_cl.set_width_override(112.0)
    sb_cl.set_height_override(34.0)
    hb_top.add_child_to_horizontal_box(sb_cl)
    btn_cl = mk(unreal.Button, "Btn_SkillsClose", True)
    style_btn(btn_cl, "ЗАКРЫТЬ [K]", wt, tex, 12)
    sb_cl.set_content(btn_cl)

    skills = [
        ("Выносливость", "Ур. 1", 0.35, "Расход бодрости при беге и гребле −5 % за уровень", (0.92, 0.68, 0.24, 1.0)),
        ("Плавание", "Ур. 1", 0.52, "Запас воздуха под водой и скорость плавания +8 % за уровень", (0.26, 0.78, 0.92, 1.0)),
        ("Охота", "Ур. 1", 0.20, "Урон копьями, луком и шанс крита +7 % за уровень", (0.88, 0.34, 0.26, 1.0)),
        ("Рыбалка", "Ур. 1", 0.45, "Шанс быстрого клёва и редкой рифовой рыбы +8 % за уровень", (0.24, 0.72, 0.66, 1.0)),
        ("Собирательство", "Ур. 1", 0.60, "Дополнительная добыча с пальм, камней и мусора +6 % за уровень", (0.48, 0.78, 0.34, 1.0)),
        ("Ремесло", "Ур. 1", 0.25, "Ускорение крафта и прочность инструментов +8 % за уровень", (0.86, 0.62, 0.36, 1.0)),
        ("Кулинария", "Ур. 1", 0.15, "Сытость от готовой еды и защита от пригорания +7 % за уровень", (0.94, 0.52, 0.22, 1.0)),
    ]

    for idx, (sname, lvl_str, pct, bonus, bar_col) in enumerate(skills):
        card = mk(unreal.Border, f"Panel_Skill_{idx}", False)
        card.set_editor_property("background", make_brush(tex["slot"], unreal.SlateBrushDrawType.BOX, 0.22, (128.0, 64.0)))
        card.set_editor_property("padding", unreal.Margin(14.0, 9.0, 14.0, 9.0))
        vb.add_child_to_vertical_box(card).set_padding(unreal.Margin(0.0, 0.0, 0.0, 8.0))

        vb_s = mk(unreal.VerticalBox, f"VBox_Skill_{idx}", False)
        card.set_content(vb_s)

        hb_r = mk(unreal.HorizontalBox, f"HBox_SkillTop_{idx}", False)
        vb_s.add_child_to_vertical_box(hb_r).set_padding(unreal.Margin(0.0, 0.0, 0.0, 5.0))

        t_sn = mk(unreal.TextBlock, f"Txt_SkillName_{idx}", False)
        t_sn.set_text(sname)
        set_font(t_sn, 14, (0.98, 0.94, 0.86, 1.0))
        s_sn = hb_r.add_child_to_horizontal_box(t_sn)
        s_sn.set_size(unreal.SlateChildSize(value=1.0, size_rule=unreal.SlateSizeRule.FILL))

        t_sl = mk(unreal.TextBlock, f"Txt_SkillLvl_{idx}", True)
        t_sl.set_text(lvl_str)
        set_font(t_sl, 13, (1.0, 0.88, 0.52, 1.0))
        hb_r.add_child_to_horizontal_box(t_sl)

        # XP ProgressBar
        sb_bar = mk(unreal.SizeBox, f"Sz_SkillBar_{idx}", False)
        sb_bar.set_height_override(10.0)
        vb_s.add_child_to_vertical_box(sb_bar).set_padding(unreal.Margin(0.0, 0.0, 0.0, 4.0))

        bar = mk(unreal.ProgressBar, f"Bar_Skill_{idx}", True)
        bar.set_percent(pct)
        bar.set_fill_color_and_opacity(unreal.LinearColor(*bar_col))
        sb_bar.set_content(bar)

        t_sb = mk(unreal.TextBlock, f"Txt_SkillBonus_{idx}", True)
        t_sb.set_text(bonus)
        set_font(t_sb, 11, (0.76, 0.72, 0.64, 1.0))
        vb_s.add_child_to_vertical_box(t_sb)

    unreal.BlueprintEditorLibrary.compile_blueprint(wb)
    eal.save_asset(path, only_if_is_dirty=False)
    print("BUILT & COMPILED WBP_Skills OK")


import_ui_textures()
tex = load_tex()
build_wbp_map(tex)
build_wbp_journal(tex)
build_wbp_skills(tex)
print("ALL T33 EXPLORATION UI WIDGETS BUILT SUCCESSFULLY")
