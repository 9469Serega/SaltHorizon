"""T76: Serhii's axe becomes the main axe. Re-imports Item_axe in place (tools/blender/ue/axe_user.py: his mesh,
textures after his photo) so DA_ItemVisuals, recipes and icons keep pointing at the same asset.

  /Game/SaltHorizon/Items/Item_axe/SM_Item_axe, MI_Item_axe, T_Item_axe_BC/N/ORM (4096; UE may stream lower)

Same tool convention as before: origin = middle of the grip (10 cm from the butt), X forward to the head, blade +Z.
The new axe is a 40 cm hatchet with a thick driftwood grip (~4.7 cm), so check the grip in PIE
(pie_mh_fp.py / like pie_knife_grip.py) and nudge the axe HandOffset in DA_ItemVisuals if the fingers clip; then
re-render the axe icon (render_t64_item_icons.py).

Run (editor closed):
  UnrealEditor-Cmd.exe SaltHorizon.uproject -unattended -nullrhi -run=pythonscript -script="C:/SaltHorizon/tools/ue/import_t76_axe.py"
"""
import sys
import unreal

sys.path.append("C:/SaltHorizon/tools/ue")
import import_source_art  # noqa: E402

sys.argv = ["import_source_art.py", "Items", "--only", "Item_axe"]
import_source_art.main()
eal = unreal.EditorAssetLibrary
sm = eal.load_asset("/Game/SaltHorizon/Items/Item_axe/SM_Item_axe")
if sm:
    b = sm.get_bounding_box()
    unreal.log_warning(f"T76: SM_Item_axe re-imported, bounds {b.min} .. {b.max}")
else:
    unreal.log_error("T76: SM_Item_axe missing after import")
