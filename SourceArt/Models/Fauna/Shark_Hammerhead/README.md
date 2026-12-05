# T69: great hammerhead (Sphyrna mokarran)

Made by `tools/blender/ue/shark_real.py`:

```
python shark_real.py --stage full --vox 0.005 --tex 4096 --tris 42000 --out SourceArt/Models --preview shark.png
```

The model, textures, rig and animations are all procedural. No third-party assets are used. The reference is Serhii's photo.

To import into UE, run `tools/ue/import_t69_shark.py` with the editor closed. It creates the textures, `M_Shark` / `MI_Shark_Hammerhead`, the SK and 7 clips, and 4 automatic LODs.

## Mesh

- **Size and orientation:** length 360 cm, hammer span 92 cm. Nose points to +X, up is +Z, and the origin is at the centre of the body.
- **Geometry:** 42.3k triangles at LOD0, with 26 + 26 teeth on the mouth rim. One material slot.
- **Textures:** 4K `BC` / `N` (DirectX) / `ORM`, where ORM is R = AO, G = roughness, B = metallic (0).
  - **Body colouring:** countershaded, with a bronze-grey back, a white belly and a wavy boundary between them. Fin tips are dusky.
  - **Surface detail:** scars, the lateral line, ampullae pores, eyes, gills, the mouth interior and a denticle grain.

## FBX units (fixed after the first import)

The FBX files are in centimetres and carry no scale on the Armature or mesh nodes. The first export (021c161) had scale ×100 on the Armature node, which Unreal folded into the mesh's root bone while the clips keyed the root at 1, so the shark collapsed. `shark_real.py` now scales the rig data to centimetres before export and checks every file (`check_fbx_rig`: unit, node scale and every bone offset against the rig). The second try (5089cc0) scaled connected bones twice, which made spine_02 onward 100 times too long; fixed in the next commit. Use the same check on future rigs.

## Skeleton (13 bones)

`root` → `spine_01..06` → `caudal_01..02` (tail), plus `head` → `jaw` and `pec_l` / `pec_r` (pectoral fins).

The skeleton is its own, not SK_Mannequin.

## Clips (30 fps, no root motion: the actor moves itself)

| Clip | s | Loop | What happens |
|---|---|---|---|
| Swim | 2.0 | yes | Slow cruise. A tail wave runs from the head to the tail, and the head yaws slightly. |
| SwimFast | 1.0 | yes | Chase. Same wave, faster and with more amplitude. |
| TurnL / TurnR | 2.0 | yes | Swimming while the body arcs to the left or right. Blend toward it by turn rate. |
| Bite | 1.4 | no | The head lifts and the jaw opens over 0–0.30 s. The jaw **snaps shut at 0.42–0.48 s, so apply damage at about 0.45 s**. A head-shake (tearing) follows until 1.2 s. |
| Hit | 0.7 | no | A flinch: the body jerks, then a damped sway. |
| Death | 3.2 | no | The shark thrashes, then **rolls belly-up between 0.8 and 3.2 s** with the jaw slack. Hold the last frame and let the body sink or float. |

## For AI and effects (PC thread)

- **AI:** this can be built like `ASHBarracudaActor`. Suggested settings:
  - CruiseSpeed about 120, ChaseSpeed about 520, TurnRate about 1.6
  - AttackRadius about 260, AttackDamage about 35, Health about 300, so the shark is large and slow to turn
  - Damage cause `Shark` (this already exists in SHSurvivalComponent)
- **Effects:**
  - Bubbles from the gill slits (head area, `head` bone) and the mouth during Bite.
  - A blood cloud on the hit at 0.45 s in Bite, and at the wound on Hit.
  - A wake / surface ripple when the shark is near the surface (dorsal fin in `spine_02`).
  - A sand puff when Death ends on the seabed.
