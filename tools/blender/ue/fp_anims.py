"""Salt Horizon — first-person arm animation set for SK_FPArms on SK_Mannequin (T67).

    python tools/blender/ue/fp_anims.py [--out SourceArt/Models] [--only A_FP_Idle ...] [--preview DIR]

Every pose is written in VIEW space: x to the right, d forward (depth), z up, in metres from the
first-person eye (the camera sits on the `head` bone, ~(0, -3.5, 168.5) cm in character space).
At FirstPersonFieldOfView 70 on 16:9 a point is on screen when |x| < 0.70 d and |z| < 0.40 d, so
hands meant to be seen sit at about d 0.35-0.50 with the wrist near z -0.40 d.  Arms follow the view pitch in
game (USHFPArmsAnimInstance rotates them about the eye), so a pose here is what you see at any pitch.

Only the clavicle -> finger chains are keyed; pelvis, spine, neck and head stay at the rest pose,
so the camera (attached to `head`) is not moved by these clips.  Hands are solved with the same
two-bone IK, forearm-twist split and finger curls as T18 (arms_real.py).

Items sit on HandGrip_R.  Knife and axe use the hammer fist of A_FP_Strike (thumb up, knuckles
forward), the spear an underhand fist with the thumb forward, so the shaft runs forward along it.
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import numpy as np  # noqa: E402

import arms_real as A  # noqa: E402

FPS = 30
EYE = np.array([0.0, -0.035, 1.685])

# ---------------------------------------------------------------- view-space helpers


def vp(x, d, z):
    """View point (right, forward, up from the eye) -> character space (right = -X, forward = -Y)."""
    return EYE + np.array([-x, -d, z])


def vd(x, d, z):
    return np.array([-x, -d, z], float)


def mir(v):
    """Mirror a view-space triple to the other hand."""
    return (-v[0], v[1], v[2])


def lerp(a, b, u):
    return np.asarray(a, float) + (np.asarray(b, float) - np.asarray(a, float)) * u


def ease(u):
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u)


def keys(seq, t, loop=False):
    """seq: [(time 0..1, value)], smooth (Catmull-Rom) interpolation."""
    return A.catmull(seq, t, loop)


# finger curls (mcp, pip, dip) and thumbs
RELAX = (0.32, 0.42, 0.28)
RELAX_T = (0.30, 0.22, 0.12)
OPEN = (0.06, 0.08, 0.05)
OPEN_T = (0.15, 0.05, 0.02)
LOOSE_FIST = (0.85, 1.05, 0.65)
FIST = (1.25, 1.45, 0.90)
FIST_T = (0.50, 0.60, 0.50)
CUP = (0.45, 0.55, 0.40)
CUP_T = (0.45, 0.35, 0.25)

# rest poses (view space, right hand; the left one is mirrored)
IDLE_R = dict(p=(0.17, 0.40, -0.118), f=(-0.10, 1.0, 0.18), n=(-0.85, 0.0, -0.45))
HOLD_R = dict(p=(0.16, 0.42, -0.105), f=(-0.15, 1.0, 0.35), n=(-1.0, 0.0, 0.0))        # hammer fist (knife, axe)
SPEAR_R = dict(p=(0.19, 0.38, -0.115), f=(-1.0, 0.25, 0.05), n=(0.0, 0.10, 1.0))       # underhand, thumb forward
POLE = {"r": (-0.7, 0.25, 0.95), "l": (0.7, 0.25, 0.95)}                             # elbows down and out


def P(p, f, n, c=RELAX, th=RELAX_T, sp=0.0):
    return dict(p=np.asarray(p, float), f=np.asarray(f, float), n=np.asarray(n, float), c=np.asarray(c, float),
                th=np.asarray(th, float), sp=sp)


def idle_pose(side, t=0.0, breath=True):
    b = IDLE_R
    p = np.array(b["p"], float)
    if breath:
        p = p + np.array([0.003 * math.sin(2 * math.pi * t + (0 if side == "r" else 1.3)), 0.004 * math.sin(2 * math.pi * t + 0.6),
                          0.007 * math.sin(2 * math.pi * t)])
    if side == "l":
        p = np.array(mir(p)) + np.array([0.0, -0.01, -0.012])
        return P(p, mir(b["f"]), mir(b["n"]), RELAX, RELAX_T)
    return P(p, b["f"], b["n"], RELAX, RELAX_T)


def side_of(pose, side):
    """Mirror a right-hand view pose to the left."""
    if side == "r":
        return pose
    q = dict(pose)
    q["p"], q["f"], q["n"] = np.array(mir(pose["p"])), np.array(mir(pose["f"])), np.array(mir(pose["n"]))
    return q


def blend(a, b, u):
    return {k: (lerp(a[k], b[k], u) if k != "sp" else a[k] + (b[k] - a[k]) * u) for k in a}


def seq_pose(seq, t, loop=False):
    """seq: [(time, pose dict)] -> pose dict (Catmull-Rom per field)."""
    out = {}
    for k in ("p", "f", "n", "c", "th"):
        out[k] = keys([(tt, pp[k]) for tt, pp in seq], t, loop)
    out["sp"] = float(keys([(tt, np.array([pp["sp"]])) for tt, pp in seq], t, loop)[0])
    return out


# ---------------------------------------------------------------- clips
# Each clip: length (s), loop, and fn(side, t 0..1) -> pose dict in view space.


def clip_idle(side, t):
    return idle_pose(side, t)


def clip_walk(side, t):
    """One full stride (two steps): hands bob with each footfall, swing a little against the legs."""
    sgn = 1 if side == "r" else -1
    q = idle_pose(side, t * 0.25)
    sw = math.sin(2 * math.pi * t) * sgn
    bob = -abs(math.sin(2 * math.pi * t)) * 0.016 + 0.008
    q["p"] = q["p"] + np.array([0.006 * sw * (1 if side == "r" else -1), 0.035 * sw, bob + 0.010 * sw])
    q["f"] = q["f"] + np.array([0.0, 0.0, 0.10 * sw])
    q["c"] = q["c"] + 0.08 * (0.5 + 0.5 * sw)
    return q


def clip_run(side, t):
    """Sprint: loose fists pump forward-up into view and back down out of it."""
    sgn = 1 if side == "r" else -1
    s = math.sin(2 * math.pi * t) * sgn
    up = max(s, 0.0)
    base = P((0.18, 0.34, -0.17), (-0.35, 1.0, 0.55), (-0.85, 0.0, -0.45), LOOSE_FIST, (0.45, 0.4, 0.3))
    q = side_of(base, side)
    q["p"] = q["p"] + np.array([-0.035 * up * (1 if side == "r" else -1), 0.10 * s, 0.075 * up - 0.03 * max(-s, 0.0)])
    q["f"] = q["f"] + np.array([0.0, 0.0, 0.35 * s])
    bob = -abs(math.sin(2 * math.pi * t)) * 0.02 + 0.01
    q["p"] = q["p"] + np.array([0, 0, bob])
    return q


FALL_R = P((0.22, 0.34, -0.075), (0.35, 1.0, 0.35), (-0.25, 0.1, -1.0), (0.12, 0.16, 0.10), OPEN_T, 0.10)


def clip_jump(side, t):
    """Take-off: a short dip, then the hands come up and out for balance (ends in the fall pose)."""
    a = idle_pose(side, 0.0, False)
    dip = dict(a)
    dip["p"] = a["p"] + np.array([0, -0.01, -0.035])
    f = side_of(FALL_R, side)
    if t < 0.3:
        return blend(a, dip, ease(t / 0.3))
    return blend(dip, f, ease((t - 0.3) / 0.7))


def clip_fall(side, t):
    sgn = 1 if side == "r" else -1
    q = dict(side_of(FALL_R, side))
    q["p"] = q["p"] + np.array([0.015 * math.sin(2 * math.pi * t + (0 if sgn > 0 else 2.1)) * sgn,
                                0.012 * math.sin(2 * math.pi * t * 2 + 0.7 * sgn), 0.02 * math.sin(2 * math.pi * t + 1.0 * sgn)])
    q["c"] = q["c"] + 0.06 * (0.5 + 0.5 * math.sin(2 * math.pi * t * 2))
    return q


def clip_land(side, t):
    """Impact: hands thrown down by the landing, then they settle back to idle."""
    f = side_of(FALL_R, side)
    low = dict(idle_pose(side, 0.0, False))
    low["p"] = low["p"] + np.array([0.025 if side == "r" else -0.025, 0.02, -0.10])
    low["c"] = np.asarray(LOOSE_FIST, float) * 0.7
    end = idle_pose(side, 0.0, False)
    if t < 0.25:
        return blend(f, low, ease(t / 0.25))
    return blend(low, end, ease((t - 0.25) / 0.75))


def clip_swim_under(side, t):
    """Underwater breaststroke: glide with the hands together in front, sweep out, pull back past the
    chest, tuck in and shoot forward again."""
    glide = P((0.045, 0.52, -0.06), (0.05, 1.0, -0.05), (-0.15, 0.0, -1.0), OPEN, OPEN_T)
    out = P((0.36, 0.42, -0.07), (0.65, 1.0, -0.1), (0.6, -0.35, -0.7), OPEN, OPEN_T, 0.05)
    pull = P((0.30, 0.16, -0.24), (0.25, 0.6, -0.8), (0.15, -1.0, -0.3), (0.12, 0.15, 0.1), OPEN_T)
    tuck = P((0.09, 0.22, -0.15), (-0.30, 1.0, 0.35), (-0.6, 0.0, -0.8), CUP, CUP_T)
    seq = [(0.0, glide), (0.22, glide), (0.42, out), (0.62, pull), (0.80, tuck), (1.0, glide)]
    q = seq_pose(seq, t, True)
    return side_of(q, side)


def clip_swim(side, t):
    """Surface breaststroke: reach forward together, sweep out and round, pull in under the chin, shoot."""
    glide = P((0.05, 0.50, -0.10), (0.05, 1.0, 0.02), (-0.2, 0.0, -1.0), OPEN, OPEN_T)
    out = P((0.33, 0.44, -0.11), (0.6, 1.0, 0.0), (0.65, -0.3, -0.7), OPEN, OPEN_T, 0.05)
    pull = P((0.24, 0.22, -0.20), (0.2, 0.7, -0.5), (0.3, -1.0, -0.3), (0.10, 0.14, 0.08), OPEN_T)
    tuck = P((0.07, 0.24, -0.15), (-0.3, 1.0, 0.45), (-0.6, 0.0, -0.8), CUP, CUP_T)
    seq = [(0.0, glide), (0.12, glide), (0.38, out), (0.58, pull), (0.78, tuck), (1.0, glide)]
    return side_of(seq_pose(seq, t, True), side)


def clip_dive(side, t):
    """Duck dive: both hands meet in front of the face, palms down, and drive forward and down."""
    a = idle_pose(side, 0.0, False)
    meet = side_of(P((0.05, 0.30, -0.05), (0.0, 1.0, 0.1), (-0.2, 0.0, -1.0), OPEN, OPEN_T), side)
    push = side_of(P((0.04, 0.56, -0.20), (0.0, 1.0, -0.45), (-0.2, 0.3, -1.0), OPEN, OPEN_T), side)
    if t < 0.4:
        return blend(a, meet, ease(t / 0.4))
    return blend(meet, push, ease((t - 0.4) / 0.6))


def clip_climb(side, t):
    """Hand over hand: one hand reaches up open, grips, pulls down to the chest while the other reaches."""
    ph = (t + (0.0 if side == "r" else 0.5)) % 1.0
    reach = P((0.14, 0.46, 0.13), (0.0, 0.45, 1.0), (0.0, 1.0, -0.1), OPEN, OPEN_T, 0.06)
    grip = P((0.14, 0.46, 0.10), (0.0, 0.50, 1.0), (0.0, 1.0, -0.1), FIST, FIST_T)
    pulled = P((0.16, 0.36, -0.20), (0.0, 0.9, 0.6), (0.0, 1.0, -0.4), FIST, FIST_T)
    let = P((0.19, 0.32, -0.17), (0.0, 0.8, 0.7), (-0.2, 1.0, -0.2), RELAX, RELAX_T)
    seq = [(0.0, reach), (0.10, grip), (0.50, pulled), (0.62, let), (1.0, reach)]
    return side_of(seq_pose(seq, ph, True), side)


def clip_pickup(side, t):
    """Right hand reaches forward-down with the palm down, closes on the item and draws it in."""
    if side == "l":
        q = idle_pose("l", t * 0.3)
        q["p"] = q["p"] + np.array([0.0, 0.0, -0.02 * math.sin(math.pi * t)])
        return q
    a = idle_pose("r", 0.0, False)
    reach = P((0.07, 0.46, -0.085), (-0.15, 1.0, -0.6), (0.0, 0.2, -1.0), (0.10, 0.14, 0.08), (0.2, 0.05, 0.02), 0.08)
    grab = P((0.07, 0.45, -0.095), (-0.15, 1.0, -0.6), (0.0, 0.2, -1.0), LOOSE_FIST, (0.5, 0.45, 0.35))
    tuck = P((0.17, 0.22, -0.30), (-0.3, 0.6, 0.7), (-0.8, 0.0, -0.5), LOOSE_FIST, (0.5, 0.45, 0.35))
    seq = [(0.0, a), (0.32, reach), (0.45, grab), (0.75, tuck), (1.0, a)]
    return seq_pose(seq, t)


MOUTH = np.array([0.0, 0.07, -0.105])


def clip_eat(side, t):
    """Food to the mouth, two bites (the item rides on HandGrip_R), then the hand drops back."""
    if side == "l":
        return idle_pose("l", t * 0.4)
    a = idle_pose("r", 0.0, False)
    near = P((0.05, 0.22, -0.135), (-0.55, 0.45, 0.70), (-0.6, -0.3, -0.75), LOOSE_FIST, (0.5, 0.45, 0.3))
    bite = dict(near)
    bite["p"] = near["p"] + np.array([-0.01, -0.05, -0.015])
    seq = [(0.0, a), (0.25, near), (0.38, bite), (0.48, near), (0.62, bite), (0.72, near), (1.0, a)]
    return seq_pose(seq, t)


def clip_drink(side, t):
    """Raise the coconut / flask to the lips with the right hand, tip it up, the left hand steadies it."""
    a = idle_pose(side, 0.0, False)
    if side == "r":
        lift = P((0.05, 0.24, -0.13), (-0.75, 0.35, 0.55), (-0.4, -0.2, -0.9), CUP, CUP_T)
        tip = P((0.035, 0.18, -0.12), (-0.6, 0.05, 0.95), (-0.3, -0.75, -0.6), CUP, CUP_T)
    else:
        lift = P((-0.06, 0.24, -0.20), (0.6, 0.6, 0.5), (0.3, 0.0, 1.0), CUP, CUP_T)
        tip = P((-0.05, 0.19, -0.17), (0.6, 0.5, 0.65), (0.3, -0.3, 0.9), CUP, CUP_T)
    seq = [(0.0, a), (0.22, lift), (0.38, tip), (0.70, tip), (0.82, lift), (1.0, a)]
    return seq_pose(seq, t)


def held(pose, side, t, amp=1.0):
    q = dict(pose)
    q["p"] = q["p"] + amp * np.array([0.003 * math.sin(2 * math.pi * t + 0.4), 0.003 * math.sin(2 * math.pi * t + 1.1),
                                      0.006 * math.sin(2 * math.pi * t)])
    return q


def hold_knife_r():
    return P(HOLD_R["p"], HOLD_R["f"], HOLD_R["n"], FIST, FIST_T)


def hold_spear_r():
    return P(SPEAR_R["p"], SPEAR_R["f"], SPEAR_R["n"], FIST, FIST_T)


def left_guard(t):
    """Left hand lower and a bit forward while the right one holds a tool."""
    q = idle_pose("l", t)
    q["p"] = q["p"] + np.array([0.0, -0.02, -0.03])
    return q


def clip_hold_knife(side, t):
    return held(hold_knife_r(), side, t) if side == "r" else left_guard(t)


def clip_hold_spear(side, t):
    return held(hold_spear_r(), side, t) if side == "r" else left_guard(t)


def clip_hold_axe(side, t):
    if side == "l":
        return left_guard(t)
    q = hold_knife_r()
    q["p"] = q["p"] + np.array([0.02, -0.02, -0.02])
    q["f"] = np.array([-0.1, 1.0, 0.6])
    return held(q, side, t)


def clip_strike_knife(side, t):
    """Slash: cock the fist out to the right, cut across and down to the left, recover."""
    if side == "l":
        q = left_guard(0.0)
        q["p"] = q["p"] + np.array([0.0, 0.02 * math.sin(math.pi * t), 0.01 * math.sin(math.pi * t)])
        return q
    h = hold_knife_r()
    cock = P((0.29, 0.24, -0.04), (0.35, 0.8, 0.6), (-0.6, -0.4, 0.5), FIST, FIST_T)
    cut = P((-0.10, 0.46, -0.13), (-0.9, 0.6, -0.1), (-0.3, 0.2, -1.0), FIST, FIST_T)
    seq = [(0.0, h), (0.25, cock), (0.50, cut), (0.62, cut), (1.0, h)]
    return seq_pose(seq, t)


def clip_strike_spear(side, t):
    """Thrust: draw back, drive the spear straight out at full reach, hold, recover."""
    if side == "l":
        q = left_guard(0.0)
        q["p"] = q["p"] + np.array([0.02 * math.sin(math.pi * t), -0.03 * math.sin(math.pi * t), 0.02 * math.sin(math.pi * t)])
        return q
    h = hold_spear_r()
    back = P((0.21, 0.14, -0.18), (-1.0, 0.2, 0.1), (0.0, 0.1, 1.0), FIST, FIST_T)
    out = P((0.07, 0.60, -0.12), (-1.0, 0.15, 0.0), (0.0, 0.0, 1.0), FIST, FIST_T)
    seq = [(0.0, h), (0.30, back), (0.47, out), (0.60, out), (1.0, h)]
    return seq_pose(seq, t)


def clip_strike_axe(side, t):
    """Chop: lift the axe high over the right shoulder, swing it down hard in front, recover."""
    if side == "l":
        q = left_guard(0.0)
        q["p"] = q["p"] + np.array([0.0, 0.0, -0.02 * math.sin(math.pi * t)])
        return q
    h = hold_knife_r()
    h["f"] = np.array([-0.1, 1.0, 0.6])
    up = P((0.20, 0.16, 0.14), (0.0, -0.3, 1.0), (-1.0, 0.0, 0.0), FIST, FIST_T)
    hit = P((0.06, 0.48, -0.15), (0.0, 1.0, -0.5), (-1.0, 0.0, 0.0), FIST, FIST_T)
    seq = [(0.0, h), (0.36, up), (0.54, hit), (0.66, hit), (1.0, h)]
    return seq_pose(seq, t)


CLIPS = {
    # name: (seconds, loop, fn, note)
    "A_FP_Idle": (4.0, True, clip_idle, "покой, дыхание"),
    "A_FP_Walk": (1.05, True, clip_walk, "шаг (2 шага за цикл)"),
    "A_FP_Run": (0.70, True, clip_run, "бег (2 шага за цикл)"),
    "A_FP_JumpStart": (0.40, False, clip_jump, "толчок"),
    "A_FP_Fall": (1.20, True, clip_fall, "в воздухе"),
    "A_FP_Land": (0.50, False, clip_land, "приземление"),
    "A_FP_Swim": (1.60, True, clip_swim, "брасс на поверхности (замена T18)"),
    "A_FP_SwimUnder": (2.00, True, clip_swim_under, "брасс под водой"),
    "A_FP_Dive": (0.70, False, clip_dive, "нырок с поверхности"),
    "A_FP_Climb": (1.40, True, clip_climb, "лазание, перехват руками"),
    "A_FP_PickUp": (0.90, False, clip_pickup, "подобрать"),
    "A_FP_Eat": (1.80, False, clip_eat, "есть (2 укуса)"),
    "A_FP_Drink": (2.00, False, clip_drink, "пить"),
    "A_FP_Hold_Knife": (4.0, True, clip_hold_knife, "нож в руке"),
    "A_FP_Hold_Spear": (4.0, True, clip_hold_spear, "копьё в руке"),
    "A_FP_Hold_Axe": (4.0, True, clip_hold_axe, "топор в руке"),
    "A_FP_Strike_Knife": (0.60, False, clip_strike_knife, "удар ножом"),
    "A_FP_Strike_Spear": (0.80, False, clip_strike_spear, "удар копьём"),
    "A_FP_Strike_Axe": (0.90, False, clip_strike_axe, "удар топором"),
}

ARM_BONES_PREFIX = ("clavicle", "upperarm", "lowerarm", "hand", "thumb", "index", "middle", "ring", "pinky")


def make_action(arm, name, seconds, loop, fn):
    Pz = A.Poser(arm)
    act = bpy.data.actions.new(name)
    arm.animation_data_create()
    arm.animation_data.action = act
    nfr = int(round(seconds * FPS))
    sc = bpy.context.scene
    sc.render.fps = FPS
    sc.frame_start, sc.frame_end = 0, nfr
    for fr in range(nfr + 1):
        t = fr / nfr
        if loop and fr == nfr:
            t = 0.0                                     # exact loop
        for pb in arm.pose.bones:
            pb.rotation_mode = "QUATERNION"
            pb.rotation_quaternion = (1, 0, 0, 0)
            pb.location = (0, 0, 0)
            pb.scale = (1, 1, 1)                        # pb.matrix writes leak scale; never let it accumulate
        bpy.context.view_layer.update()
        for side in ("r", "l"):
            q = fn(side, t)
            T = EYE + np.array([-q["p"][0], -q["p"][1], q["p"][2]])
            fdir = A.nrm(vd(*q["f"]))
            pn = A.nrm(vd(*q["n"]))
            A.pose_arm(Pz, side, T, fdir, pn, np.asarray(POLE[side]) + np.array([0, 0, 0.0]))
            c, th = np.asarray(q["c"], float), np.asarray(q["th"], float)
            if side == "l":
                # arms_real.curl_fingers bends the left fingers (and thumb 02/03) the wrong way: its
                # left across-palm axis is the negated mirror of the right one. Flip them here.
                c, th = -c, np.array([th[0], -th[1], -th[2]])
            A.curl_fingers(Pz, side, c, tuple(th), float(q["sp"]))
        for pb in arm.pose.bones:
            q = pb.rotation_quaternion.normalized()
            pb.rotation_quaternion = q
            pb.scale = (1, 1, 1)
            pb.keyframe_insert("rotation_quaternion", frame=fr)
            pb.keyframe_insert("location", frame=fr)
            pb.keyframe_insert("scale", frame=fr)
    return act


def setup_view(res_x=480, res_y=270):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 24
    sc.render.resolution_x, sc.render.resolution_y = res_x, res_y
    sc.view_settings.view_transform = "AgX"
    w = bpy.data.worlds.new("w")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.42, 0.55, 0.62, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.6
    sc.world = w
    for e, r in ((3.2, (0.9, 0, 0.5)), (1.0, (1.2, 0, 3.6))):
        ld = bpy.data.lights.new("l", "SUN")
        ld.energy = e
        lo = bpy.data.objects.new("l", ld)
        sc.collection.objects.link(lo)
        lo.rotation_euler = r
    cam = bpy.data.objects.new("fpcam", bpy.data.cameras.new("fpcam"))
    sc.collection.objects.link(cam)
    cam.data.sensor_fit = "HORIZONTAL"
    cam.data.sensor_width = 36
    cam.data.lens = 18 / math.tan(math.radians(35))  # 70 deg horizontal, as FirstPersonFieldOfView
    cam.data.clip_start = 0.01
    cam.location = tuple(EYE)
    cam.rotation_euler = (math.radians(90), 0, math.radians(180))    # look along -Y (forward), level
    sc.camera = cam
    return cam


def render_strip(arm, act, nshots, path):
    sc = bpy.context.scene
    arm.animation_data.action = act
    if hasattr(arm.animation_data, "action_slot") and act.slots:
        arm.animation_data.action_slot = act.slots[0]
    rx, ry = sc.render.resolution_x, sc.render.resolution_y
    tiles = []
    for k in range(nshots):
        sc.frame_set(int(round(sc.frame_end * k / max(nshots - 1, 1))) if nshots > 1 else 0)
        sc.render.filepath = path + ".tmp.png"
        bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(sc.render.filepath)
        tiles.append(np.array(im.pixels[:], np.float32).reshape(ry, rx, 4))
        bpy.data.images.remove(im)
        os.remove(sc.render.filepath)
    return np.concatenate(tiles, 1)


def save_rows(rows, path):
    img = np.concatenate(rows[::-1], 0)          # Blender images are bottom-up
    out = bpy.data.images.new("sheet", img.shape[1], img.shape[0], alpha=False)
    out.pixels.foreach_set(img.ravel())
    out.filepath_raw = path
    out.file_format = "PNG"
    out.save()
    bpy.data.images.remove(out)


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="SourceArt/Models")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--preview", default="")
    ap.add_argument("--shots", type=int, default=5)
    ap.add_argument("--no-export", action="store_true")
    a = ap.parse_args(argv)
    out_dir = os.path.join(a.out, "Characters", "FPArms")
    from ue_export import final_material
    _, J = A.load_reference()
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    bpy.ops.import_scene.fbx(filepath=os.path.join(out_dir, "SK_FPArms.fbx"))
    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    mesh = [o for o in bpy.data.objects if o.type == "MESH"][0]
    imgs = {k: bpy.data.images.load(os.path.abspath(os.path.join(out_dir, f"T_FPArms_{s}.png")))
            for k, s in (("bc", "BC"), ("n", "N"), ("orm", "ORM"))}
    for k in ("n", "orm"):
        imgs[k].colorspace_settings.name = "Non-Color"
    final_material(mesh, "FPArms", imgs)
    for side in ("r", "l"):
        A.HANDS[side] = A.Hand(J, side)
        A.REST_HAND[side] = (A.HANDS[side].fwd, A.HANDS[side].palm_n)
    if a.preview:
        setup_view()
        os.makedirs(a.preview, exist_ok=True)
    rows, sheet = [], 0
    names = a.only or list(CLIPS)
    for name in names:
        seconds, loop, fn, note = CLIPS[name]
        act = make_action(arm, name, seconds, loop, fn)
        if a.preview:
            rows.append(render_strip(arm, act, a.shots, os.path.join(a.preview, name)))
            save_rows([rows[-1]], os.path.join(a.preview, f"{name}.png"))
            if len(rows) == 4:
                save_rows(rows, os.path.join(a.preview, f"sheet_{sheet:02d}.png"))
                rows, sheet = [], sheet + 1
        if not a.no_export:
            A.export_action(arm, act, os.path.join(out_dir, f"{name}.fbx"))
        print("ANIM", name, int(round(seconds * FPS)) + 1, "frames", "loop" if loop else "once", "-", note)
    if a.preview and rows:
        save_rows(rows, os.path.join(a.preview, f"sheet_{sheet:02d}.png"))
    print("ORDER", names)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])
