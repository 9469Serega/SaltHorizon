"""T69: the mesh's root bone carries the armature scale (x100) but the clips key the root at scale 1, so in game
every bone collapsed onto the root and the shark vanished (bone offsets are in metres: spine 1.08). Keys the
root's scale to 100 in every clip; rotations and offsets stay as authored. Safe to run again (skips fixed clips).
Run headless: UnrealEditor-Cmd -run=pythonscript -script=C:/SaltHorizon/tools/ue/fix_t69_shark_clips.py"""
import unreal

DEST = "/Game/SaltHorizon/Fauna/Shark_Hammerhead"
CLIPS = ("Swim", "SwimFast", "TurnL", "TurnR", "Bite", "Hit", "Death")


def _v3f(x, y, z):
    v = unreal.Vector3f()
    v.x, v.y, v.z = x, y, z
    return v


def _q4f(q):
    r = unreal.Quat4f()
    r.import_text("(X=%.9f,Y=%.9f,Z=%.9f,W=%.9f)" % (q.x, q.y, q.z, q.w))
    return r


def fix_root_scale(anim):
    al = unreal.AnimationLibrary
    if al.get_bone_pose_for_frame(anim, "root", 0, False).scale3d.x > 50.0:
        return "already"
    if al.get_bone_pose_for_frame(anim, "spine_01", 0, False).translation.length() > 5.0:
        return "not needed"
    frames = al.get_num_frames(anim) + 1
    pos, rot, scl = [], [], []
    for f in range(frames):
        t = al.get_bone_pose_for_frame(anim, "root", f, False)
        pos.append(unreal.Vector(t.translation.x, t.translation.y, t.translation.z))
        rot.append(unreal.Quat(t.rotation.x, t.rotation.y, t.rotation.z, t.rotation.w))
        scl.append(unreal.Vector(100.0, 100.0, 100.0))
    anim.controller.set_bone_track_keys("root", pos, rot, scl)
    unreal.EditorAssetLibrary.save_asset(anim.get_path_name(), only_if_is_dirty=False)
    return "fixed (%d keys)" % frames


for clip in CLIPS:
    a = unreal.EditorAssetLibrary.load_asset(f"{DEST}/A_Shark_Hammerhead_{clip}")
    print(f"T69: root scale {clip}:", fix_root_scale(a))
