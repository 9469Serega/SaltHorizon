"""T29: Build WBP_MainMenu (Singleplayer, Host, Join IP + PlayerName, Settings, Quit) and scenic L_MainMenu map."""
import unreal

eal = unreal.EditorAssetLibrary
lvl_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)

tex = {
    "panel": eal.load_asset("/Game/SaltHorizon/UI/Textures/T_UI_PanelWood"),
    "slot": eal.load_asset("/Game/SaltHorizon/UI/Textures/T_UI_SlotBg"),
    "slot_sel": eal.load_asset("/Game/SaltHorizon/UI/Textures/T_UI_SlotSelected"),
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


def set_font(tb, size: int, color=(0.96, 0.92, 0.84, 1.0), shadow=(1.5, 1.5)):
    f = tb.get_editor_property("font")
    f.set_editor_property("size", int(size))
    tb.set_editor_property("font", f)
    tb.set_editor_property("color_and_opacity", unreal.SlateColor(unreal.LinearColor(*color)))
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


def style_button(btn, label_text: str, wt, font_size=15, accent=False):
    st = btn.get_editor_property("widget_style")
    base_tex = tex["slot_sel"] if accent else tex["slot"]
    st.set_editor_property("normal", make_brush(base_tex, unreal.SlateBrushDrawType.BOX, 0.22, (128.0, 44.0)))
    st.set_editor_property("hovered", make_brush(tex["slot_sel"], unreal.SlateBrushDrawType.BOX, 0.22, (128.0, 44.0), (1.08, 1.04, 0.96, 1.0)))
    st.set_editor_property("pressed", make_brush(tex["slot"], unreal.SlateBrushDrawType.BOX, 0.22, (128.0, 44.0), (0.85, 0.80, 0.72, 1.0)))
    btn.set_editor_property("widget_style", st)
    tb = unreal.new_object(unreal.TextBlock, outer=wt, name=f"Lbl_{btn.get_name()}")
    tb.set_text(label_text)
    set_font(tb, font_size, (1.0, 0.96, 0.82, 1.0) if accent else (0.94, 0.90, 0.82, 1.0))
    btn.set_content(tb)


def build_main_menu_widget():
    path = "/Game/SaltHorizon/UI/WBP_MainMenu"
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

    def mk(cls, name, is_var=True):
        w = unreal.new_object(cls, outer=wt, name=name)
        try:
            w.set_editor_property("is_variable", is_var)
        except Exception:
            pass
        return w

    root = mk(unreal.CanvasPanel, "RootCanvas", False)
    sr = ov.add_child_to_overlay(root)
    sr.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_FILL)
    sr.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_FILL)

    # Left-docked sleek weathered dark-wood menu panel (leaves 65% of live sunset bay unobstructed!)
    panel = mk(unreal.Border, "Panel_MainMenu", False)
    panel.set_editor_property("background", make_brush(tex["panel"], unreal.SlateBrushDrawType.BOX, 0.20, (256.0, 256.0)))
    panel.set_editor_property("padding", unreal.Margin(30.0, 28.0, 30.0, 24.0))
    sp = root.add_child_to_canvas(panel)
    set_canvas_slot(sp, (0.0, 0.5), (0.0, 0.5), (56.0, 0.0), (420.0, 620.0), align=(0.0, 0.5), auto_size=True)

    sb_w = mk(unreal.SizeBox, "Size_MenuWidth", False)
    sb_w.set_width_override(384.0)
    panel.set_content(sb_w)

    vb = mk(unreal.VerticalBox, "VBox_MainMenu", False)
    sb_w.set_content(vb)

    # Game Title & Tagline
    t_title = mk(unreal.TextBlock, "Txt_Title", False)
    t_title.set_text("СОЛЁНЫЙ ГОРИЗОНТ")
    set_font(t_title, 24, (1.0, 0.91, 0.66, 1.0), shadow=(2.0, 2.0))
    s_t1 = vb.add_child_to_vertical_box(t_title)
    s_t1.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_CENTER)

    t_sub = mk(unreal.TextBlock, "Txt_Subtitle", False)
    t_sub.set_text("Выживание в тропическом океане")
    set_font(t_sub, 13, (0.84, 0.78, 0.66, 1.0))
    s_t2 = vb.add_child_to_vertical_box(t_sub)
    s_t2.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_CENTER)
    s_t2.set_padding(unreal.Margin(0.0, 2.0, 0.0, 22.0))

    def add_btn(bname, lbl, accent=False, h=44.0, pad_b=8.0):
        sb = mk(unreal.SizeBox, f"Sz_{bname}", False)
        sb.set_height_override(h)
        s = vb.add_child_to_vertical_box(sb)
        s.set_padding(unreal.Margin(0.0, 0.0, 0.0, pad_b))
        b = mk(unreal.Button, bname, True)
        style_button(b, lbl, wt, 15, accent=accent)
        sb.set_content(b)

    add_btn("Btn_Singleplayer", "ОДИНОЧНАЯ ИГРА", accent=True, h=48.0, pad_b=10.0)
    add_btn("Btn_Host", "СОЗДАТЬ СЕРВЕР (ХОСТ)", accent=False, h=42.0, pad_b=14.0)

    # Multiplayer Join Section Card
    mp_card = mk(unreal.Border, "Panel_Multiplayer", False)
    mp_card.set_editor_property("background", make_brush(tex["slot"], unreal.SlateBrushDrawType.BOX, 0.22, (128.0, 128.0)))
    mp_card.set_editor_property("padding", unreal.Margin(14.0, 12.0, 14.0, 12.0))
    smp = vb.add_child_to_vertical_box(mp_card)
    smp.set_padding(unreal.Margin(0.0, 0.0, 0.0, 14.0))

    vb_mp = mk(unreal.VerticalBox, "VBox_MP", False)
    mp_card.set_content(vb_mp)

    t_mp = mk(unreal.TextBlock, "Txt_MPHeader", False)
    t_mp.set_text("СЕТЕВАЯ ИГРА")
    set_font(t_mp, 12, (0.86, 0.78, 0.58, 1.0))
    sm_h = vb_mp.add_child_to_vertical_box(t_mp)
    sm_h.set_padding(unreal.Margin(0.0, 0.0, 0.0, 8.0))

    def add_input(lbl_text, inp_name, default_val, hint_val):
        tl = mk(unreal.TextBlock, f"Lbl_{inp_name}", False)
        tl.set_text(lbl_text)
        set_font(tl, 11, (0.82, 0.78, 0.70, 1.0))
        stl = vb_mp.add_child_to_vertical_box(tl)
        stl.set_padding(unreal.Margin(2.0, 0.0, 0.0, 3.0))

        inp = mk(unreal.EditableTextBox, inp_name, True)
        inp.set_text(default_val)
        inp.set_hint_text(hint_val)
        wst = inp.get_editor_property("widget_style")
        f = wst.get_editor_property("text_style").get_editor_property("font")
        f.set_editor_property("size", 13)
        ts = wst.get_editor_property("text_style")
        ts.set_editor_property("font", f)
        ts.set_editor_property("color_and_opacity", unreal.SlateColor(unreal.LinearColor(0.96, 0.94, 0.88, 1.0)))
        wst.set_editor_property("text_style", ts)
        wst.set_editor_property("background_image_normal", make_brush(tex["slot"], unreal.SlateBrushDrawType.BOX, 0.22, (64.0, 34.0), (0.65, 0.60, 0.52, 0.95)))
        wst.set_editor_property("background_image_hovered", make_brush(tex["slot_sel"], unreal.SlateBrushDrawType.BOX, 0.22, (64.0, 34.0), (0.85, 0.80, 0.70, 1.0)))
        wst.set_editor_property("background_image_focused", make_brush(tex["slot_sel"], unreal.SlateBrushDrawType.BOX, 0.22, (64.0, 34.0)))
        inp.set_editor_property("widget_style", wst)
        si = vb_mp.add_child_to_vertical_box(inp)
        si.set_padding(unreal.Margin(0.0, 0.0, 0.0, 8.0))

    add_input("Имя выжившего", "Input_PlayerName", "Робинзон", "Введите имя...")
    add_input("Адрес сервера (IP:порт)", "Input_ServerIP", "127.0.0.1:7777", "127.0.0.1:7777")

    sb_join = mk(unreal.SizeBox, "Sz_Btn_Join", False)
    sb_join.set_height_override(38.0)
    vb_mp.add_child_to_vertical_box(sb_join)
    btn_join = mk(unreal.Button, "Btn_Join", True)
    style_button(btn_join, "ПОДКЛЮЧИТЬСЯ", wt, 14, accent=False)
    sb_join.set_content(btn_join)

    add_btn("Btn_Settings", "НАСТРОЙКИ", accent=False, h=40.0, pad_b=8.0)
    add_btn("Btn_Quit", "ВЫХОД ИЗ ИГРЫ", accent=False, h=40.0, pad_b=10.0)

    # Status & Version line
    t_stat = mk(unreal.TextBlock, "Txt_Status", True)
    t_stat.set_text("")
    set_font(t_stat, 12, (0.95, 0.62, 0.36, 1.0))
    vb.add_child_to_vertical_box(t_stat)

    t_ver = mk(unreal.TextBlock, "Txt_Version", True)
    t_ver.set_text("Salt Horizon  •  UE 5.8  •  Этап U2")
    set_font(t_ver, 11, (0.64, 0.60, 0.52, 0.90))
    sv = vb.add_child_to_vertical_box(t_ver)
    sv.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_CENTER)
    sv.set_padding(unreal.Margin(0.0, 4.0, 0.0, 0.0))

    unreal.BlueprintEditorLibrary.compile_blueprint(wb)
    eal.save_asset(path, only_if_is_dirty=False)
    print("CREATED & COMPILED WBP_MainMenu OK")


def build_main_menu_level():
    # Duplicate L_IslandSlice -> L_MainMenu if missing, then tune golden sunset lighting & scenic MenuCamera
    dst = "/Game/SaltHorizon/Maps/L_MainMenu"
    if not eal.does_asset_exist(dst):
        eal.duplicate_asset("/Game/SaltHorizon/Maps/L_IslandSlice", dst)
    lvl_sub.load_level(dst)

    # Disable DayNightSequencer so menu stays in gorgeous warm golden-hour sunset lighting!
    has_cam = False
    for a in list(actor_sub.get_all_level_actors()):
        lbl = a.get_actor_label()
        if lbl in ("DayNightSequencer", "SHDebrisSpawner"):
            actor_sub.destroy_actor(a)
        elif lbl == "MenuCamera":
            has_cam = True
            a.set_actor_location(unreal.Vector(8200.0, 400.0, 260.0), False, False)
            a.set_actor_rotation(unreal.Rotator(pitch=-2.0, yaw=122.0, roll=0.0), False)
        elif lbl in ("SunLight_Day", "SunLight"):
            a.set_actor_rotation(unreal.Rotator(pitch=-7.5, yaw=-112.0, roll=0.0), False)
            a.light_component.set_editor_property("intensity", 5.8)
        elif lbl == "ExponentialHeightFog":
            a.component.set_editor_property("fog_density", 0.0028)
        elif lbl == "PlayerStart":
            # Place PlayerStart at exact scenic bay viewpoint overlooking palms & sunset lagoon!
            a.set_actor_location(unreal.Vector(8200.0, 400.0, 260.0), False, False)
            a.set_actor_rotation(unreal.Rotator(pitch=0.0, yaw=122.0, roll=0.0), False)

    if not has_cam:
        # Add dedicated MenuCamera actor looking across the golden sunset cove
        cam = actor_sub.spawn_actor_from_class(
            unreal.CameraActor,
            unreal.Vector(8200.0, 400.0, 260.0),
            unreal.Rotator(pitch=-2.0, yaw=122.0, roll=0.0),
        )
        cam.set_actor_label("MenuCamera")
        cam.set_folder_path("Menu")

    saved = lvl_sub.save_current_level()
    print(f"CREATED & SAVED L_MainMenu={saved}")


build_main_menu_widget()
build_main_menu_level()
