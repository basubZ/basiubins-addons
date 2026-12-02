bl_info = {
    "name": "Rigify Color L/R",
    "author": "",
    "version": (5, 3, 1),
    "blender": (4, 2, 0),
    "category": "Rigging",
    "description": "Post-gen: CloudRig/Lanaro colors, DEF fix, eyes, asset mechanism, IK/FK switch panels, brow emotions, root/torso shapes, keeps rig customizations across regeneration",
}

import bpy
import re

from mathutils import Vector
from rna_prop_ui import rna_idprop_ui_create

from . import kk_preserve


# =====================================================================
# Colors - CloudRig bone color presets
#
# Both tables are copied verbatim from CloudRig
# (cloudrig/operators/apply_bone_color_preset.py): PRESETS_LANARO, the set
# by Andrea Lanaro that CloudRig's docs recommend, and PRESETS_CLOUDRIG.
# Each slot is (normal, select, active), linear floats exactly as CloudRig
# stores them. They are written as CUSTOM colors, so the rig looks the same
# for everyone, whatever their theme.
# =====================================================================

# 'LANARO' or 'CLOUDRIG'
COLOR_PRESET = 'LANARO'

LANARO_PRESET = (
    ((1.0, 0.364705890417099, 0.4117647409439087), (1.0, 0.5333333611488342, 0.5529412031173706), (1.0, 0.9098039865493774, 0.9058824181556702)),                       # 01 red
    ((1.0, 0.4784314036369324, 0.10196079313755035), (1.0, 0.6392157077789307, 0.3607843220233917), (1.0, 0.917647123336792, 0.8627451658248901)),                      # 02 orange
    ((1.0, 0.6470588445663452, 0.0), (1.0, 0.7960785031318665, 0.1725490242242813), (1.0, 0.9333333969116211, 0.8392157554626465)),                                     # 03 amber
    ((0.9843137860298157, 0.7843137979507446, 0.0), (1.0, 0.9215686917304993, 0.0), (0.9803922176361084, 0.9490196704864502, 0.8313726186752319)),                      # 04 yellow
    ((0.7372549176216125, 0.8823530077934265, 0.0), (0.8666667342185974, 1.0, 0.23137256503105164), (0.9333333969116211, 0.9647059440612793, 0.8509804606437683)),       # 05 lime
    ((0.11764706671237946, 0.917647123336792, 0.4431372880935669), (0.43137258291244507, 1.0, 0.6039215922355652), (0.8784314393997192, 0.9803922176361084, 0.8941177129745483)),  # 06 green
    ((0.0, 0.8784314393997192, 0.6000000238418579), (0.40000003576278687, 1.0, 0.7411764860153198), (0.8588235974311829, 0.9843137860298157, 0.917647123336792)),        # 07 spring green
    ((0.0, 0.8431373238563538, 0.7490196228027344), (0.2980392277240753, 0.960784375667572, 0.8705883026123047), (0.8392157554626465, 0.9843137860298157, 0.9568628072738647)),   # 08 teal
    ((0.0, 0.7686275243759155, 0.9137255549430847), (0.30588236451148987, 0.8901961445808411, 1.0), (0.8352941870689392, 0.9764706492424011, 1.0)),                     # 09 cyan
    ((0.0, 0.6941176652908325, 0.9843137860298157), (0.3607843220233917, 0.8196079134941101, 1.0), (0.8549020290374756, 0.9686275124549866, 1.0)),                      # 10 azure
    ((0.3607843220233917, 0.6117647290229797, 1.0), (0.5137255191802979, 0.7411764860153198, 1.0), (0.8862745761871338, 0.9529412388801575, 1.0)),                      # 11 blue
    ((0.5254902243614197, 0.545098066329956, 1.0), (0.6509804129600525, 0.6823529601097107, 1.0), (0.9215686917304993, 0.9411765336990356, 1.0)),                       # 12 periwinkle
    ((0.6823529601097107, 0.49803924560546875, 1.0), (0.8000000715255737, 0.6392157077789307, 1.0), (0.960784375667572, 0.9294118285179138, 1.0)),                      # 13 violet
    ((0.8352941870689392, 0.46274513006210327, 0.9647059440612793), (0.9490196704864502, 0.6117647290229797, 1.0), (0.9921569228172302, 0.917647123336792, 1.0)),       # 14 purple
    ((0.9725490808486938, 0.40000003576278687, 0.8588235974311829), (1.0, 0.5607843399047852, 0.9725490808486938), (1.0, 0.9098039865493774, 0.988235354423523)),       # 15 magenta
    ((1.0, 0.38431376218795776, 0.6823529601097107), (1.0, 0.5529412031173706, 0.803921639919281), (1.0, 0.9058824181556702, 0.9529412388801575)),                      # 16 pink
    ((0.6431372761726379, 0.6431372761726379, 0.6431372761726379), (0.7411764860153198, 0.7411764860153198, 0.7411764860153198), (0.9450981020927429, 0.9450981020927429, 0.9450981020927429)),  # 17 grey
    ((0.7019608020782471, 0.6313725709915161, 0.572549045085907), (0.8431373238563538, 0.7176470756530762, 0.6196078658103943), (0.988235354423523, 0.9372549653053284, 0.8980392813682556)),     # 18 warm grey
    ((0.5647059082984924, 0.6705882549285889, 0.6627451181411743), (0.6000000238418579, 0.7882353663444519, 0.7725490927696228), (0.8941177129745483, 0.9647059440612793, 0.960784375667572)),    # 19 slate
    ((0.6549019813537598, 0.6313725709915161, 0.7098039388656616), (0.760784387588501, 0.7176470756530762, 0.8549020290374756), (0.9568628072738647, 0.9372549653053284, 0.9960784912109375)),    # 20 lilac grey
)

CLOUDRIG_PRESET = (
    ((0.8784314393997192, 0.38431376218795776, 0.3294117748737335), (1.0, 0.6235294342041016, 0.5803921818733215), (1.0, 0.9137255549430847, 0.9019608497619629)),      # 01 coral red
    ((0.8235294818878174, 0.6274510025978088, 0.529411792755127), (0.9333333969116211, 0.7215686440467834, 0.6000000238418579), (1.0, 0.9372549653053284, 0.9019608497619629)),      # 02 peach
    ((0.8235294818878174, 0.5803921818733215, 0.3019607961177826), (0.9294118285179138, 0.6666666865348816, 0.3450980484485626), (1.0, 0.9568628072738647, 0.9019608497619629)),     # 03 orange
    ((0.8352941870689392, 0.7333333492279053, 0.22745099663734436), (0.8156863451004028, 0.7137255072593689, 0.22352942824363708), (1.0, 0.9843137860298157, 0.9019608497619629)),   # 04 yellow
    ((0.7254902124404907, 0.7019608020782471, 0.4745098352432251), (0.7372549176216125, 0.7098039388656616, 0.48235297203063965), (1.0, 0.988235354423523, 0.9019608497619629)),     # 05 khaki
    ((0.6235294342041016, 0.7450980544090271, 0.22352942824363708), (0.6745098233222961, 0.7568628191947937, 0.22745099663734436), (0.9843137860298157, 1.0, 0.9019608497619629)),   # 06 lime
    ((0.48235297203063965, 0.7843137979507446, 0.23137256503105164), (0.5215686559677124, 0.8000000715255737, 0.2352941334247589), (0.9529412388801575, 1.0, 0.9019608497619629)),   # 07 grass
    ((0.6352941393852234, 0.7686275243759155, 0.5686274766921997), (0.6313725709915161, 0.7372549176216125, 0.545098066329956), (0.9450981020927429, 1.0, 0.9019608497619629)),      # 08 sage
    ((0.18039216101169586, 0.7450980544090271, 0.29019609093666077), (0.21568629145622253, 0.8823530077934265, 0.30588236451148987), (0.9019608497619629, 1.0, 0.9137255549430847)), # 09 green
    ((0.4431372880935669, 0.7725490927696228, 0.5843137502670288), (0.46666669845581055, 0.7843137979507446, 0.545098066329956), (0.9019608497619629, 1.0, 0.9254902601242065)),     # 10 mint
    ((0.2039215862751007, 0.8431373238563538, 0.6117647290229797), (0.20784315466880798, 0.8549020290374756, 0.6196078658103943), (0.9019608497619629, 1.0, 0.9647059440612793)),    # 11 teal
    ((0.22745099663734436, 0.8352941870689392, 0.8313726186752319), (0.23137256503105164, 0.8235294818878174, 0.8431373238563538), (0.9019608497619629, 0.9960784912109375, 1.0)),   # 12 cyan
    ((0.3803921937942505, 0.6901960968971252, 0.8666667342185974), (0.41960787773132324, 0.7568628191947937, 0.9529412388801575), (0.9019608497619629, 0.9647059440612793, 1.0)),    # 13 sky blue
    ((0.5764706134796143, 0.7098039388656616, 0.8431373238563538), (0.5372549295425415, 0.7411764860153198, 0.7843137979507446), (0.9019608497619629, 0.9843137860298157, 1.0)),     # 14 steel blue
    ((0.615686297416687, 0.5803921818733215, 1.0), (0.6980392336845398, 0.6705882549285889, 1.0), (0.9098039865493774, 0.9019608497619629, 1.0)),                                   # 15 periwinkle
    ((0.8117647767066956, 0.6980392336845398, 0.9450981020927429), (0.7686275243759155, 0.658823549747467, 0.8901961445808411), (0.9490196704864502, 0.9019608497619629, 1.0)),      # 16 lavender
    ((0.8078432083129883, 0.4078431725502014, 0.9490196704864502), (0.8980392813682556, 0.6117647290229797, 1.0), (0.9725490808486938, 0.9019608497619629, 1.0)),                   # 17 violet
    ((0.9058824181556702, 0.29019609093666077, 0.8235294818878174), (1.0, 0.5843137502670288, 0.9450981020927429), (1.0, 0.9019608497619629, 0.988235354423523)),                    # 18 magenta
    ((0.8549020290374756, 0.6313725709915161, 0.7882353663444519), (0.8666667342185974, 0.6392157077789307, 0.8000000715255737), (1.0, 0.9019608497619629, 0.9725490808486938)),     # 19 rose
    ((0.847058892250061, 0.3490196168422699, 0.5372549295425415), (1.0, 0.5960784554481506, 0.8509804606437683), (1.0, 0.9019608497619629, 0.9647059440612793)),                    # 20 raspberry
)

# Which preset slot (1..20, as numbered in Blender's color dropdown) each
# kind of control gets, per preset. Set a value to None to leave those
# bones alone.
COLOR_SLOTS_BY_PRESET = {
    'LANARO': {
        'left':   1,    # .L controls          - red
        'right':  11,   # .R controls          - blue
        'center': 9,    # unsided controls     - cyan (root, torso, spine, head)
        'tweak':  15,   # tweak / detail bones - magenta
        'face':   6,    # face and eyes        - green
        'finger': 2,    # finger masters       - orange
        'torso':  4,    # 'Torso' collection   - yellow
    },
    'CLOUDRIG': {
        'left':   1,    # coral red
        'right':  13,   # sky blue
        'center': 12,   # cyan
        'tweak':  18,   # magenta
        'face':   9,    # green
        'finger': 3,    # orange
        'torso':  4,    # yellow ('Torso' collection)
    },
}

PRESETS = {
    'LANARO': LANARO_PRESET,
    'CLOUDRIG': CLOUDRIG_PRESET,
}

FACE_PATTERNS = re.compile(
    r'(?<![a-z])('
    r'nose|lip|chin|cheek|brow|brove|forehead|temple|jaw|tongue|teeth|ear'
    r'|eye|lid|master_eye|eyes|emotions'
    r')(?![a-z])',
    re.IGNORECASE
)

FINGER_MASTER_PATTERN = re.compile(
    r'(f_\w+|thumb)\.\d+_master[._-][LlRr](\.\d+)?$',
    re.IGNORECASE
)

LEFT_PATTERN = re.compile(r'[._-][Ll](\.\d+)?$')
RIGHT_PATTERN = re.compile(r'[._-][Rr](\.\d+)?$')

MECHANISM_PREFIXES = ('ORG-', 'MCH-', 'DEF-', 'mch.')


def is_face_or_eye(name):
    return bool(FACE_PATTERNS.search(name))


def is_finger_master(name):
    return bool(FINGER_MASTER_PATTERN.search(name))


def is_tweak_or_detail(pose_bone):
    low = pose_bone.name.lower()
    if 'tweak' in low:
        return True
    for coll in pose_bone.bone.collections:
        clow = coll.name.lower()
        if 'tweak' in clow or 'detail' in clow:
            return True
    return False


def _color_kind(pose_bone):
    name = pose_bone.name
    if name.startswith(MECHANISM_PREFIXES):
        return None
    if any(c.name == 'Torso' for c in pose_bone.bone.collections):
        return 'torso'
    if is_face_or_eye(name):
        return 'face'
    if is_finger_master(name):
        return 'finger'
    if is_tweak_or_detail(pose_bone):
        return 'tweak'
    if LEFT_PATTERN.search(name):
        return 'left'
    if RIGHT_PATTERN.search(name):
        return 'right'
    return 'center'


def _apply_preset(color, slot):
    normal, select, active = PRESETS[COLOR_PRESET][slot - 1]
    color.palette = 'CUSTOM'
    color.custom.normal = normal
    color.custom.select = select
    color.custom.active = active


def color_rig_bones(rig_obj):
    count = 0
    for pb in rig_obj.pose.bones:
        kind = _color_kind(pb)
        slot = COLOR_SLOTS_BY_PRESET[COLOR_PRESET].get(kind) if kind else None
        if not slot:
            continue
        # pose color is what animators see; the armature-level color keeps
        # edit mode and the metarig-style display consistent
        _apply_preset(pb.color, slot)
        _apply_preset(pb.bone.color, slot)
        count += 1
    return count


# =====================================================================
# DEF stretch_to → NO_VOLUME
# =====================================================================

def fix_def_stretch_to(rig_obj):
    count = 0
    for pb in rig_obj.pose.bones:
        if not pb.name.startswith('DEF-'):
            continue
        for con in pb.constraints:
            if con.type == 'STRETCH_TO':
                con.volume = 'NO_VOLUME'
                count += 1
    return count


# =====================================================================
# Limb property bones in both IK and FK collections
#
# The bone carrying IK_FK (upper_arm_parent.L, thigh_parent.L, ...) must stay
# visible in either mode, so it joins every collection its limb's IK and FK
# controls live in. Works for any limb type and any collection naming.
# =====================================================================

def assign_dual_collections(rig_obj):
    bones = rig_obj.data.bones
    skip = {'ORG', 'MCH', 'DEF', SWITCH_COLLECTION}
    done = 0
    for limb in _find_limbs(rig_obj):
        prop = bones.get(limb['prop_bone'])
        if prop is None:
            continue
        wanted = []
        for name in limb['fk'] + limb['ik']:
            bone = bones.get(name)
            if bone is None:
                continue
            for coll in bone.collections:
                if coll.name not in skip and coll not in wanted:
                    wanted.append(coll)
        have = set(c.name for c in prop.collections)
        for coll in wanted:
            if coll.name not in have:
                coll.assign(prop)
        done += 1
    return done


# =====================================================================
# Reparent eye.L / eye.R → DEF-spine.006
# =====================================================================

def reparent_eyes(rig_obj):
    bpy.ops.object.mode_set(mode='EDIT')
    arm_data = rig_obj.data

    target_name = 'DEF-spine.006'
    if target_name not in arm_data.edit_bones:
        bpy.ops.object.mode_set(mode='OBJECT')
        return 0

    target = arm_data.edit_bones[target_name]
    count = 0
    for eye_name in ('eye.L', 'eye.R'):
        if eye_name in arm_data.edit_bones:
            arm_data.edit_bones[eye_name].parent = target
            count += 1

    bpy.ops.object.mode_set(mode='OBJECT')
    return count


# =====================================================================
# Helper: find bone by keyword + side
# =====================================================================

def find_bone_containing(rig_obj, keyword, side):
    """Find a bone whose name contains keyword and ends with side."""
    for bone in rig_obj.data.bones:
        if keyword in bone.name and bone.name.endswith(side):
            return bone.name
    return None


# =====================================================================
# Asset mechanism: slots, constraints, drivers, custom props
# =====================================================================

def setup_asset_mechanism(rig_obj):
    arm_data = rig_obj.data

    # check bones exist
    needed = ['asset', 'mch.asset', 'slot.L', 'slot.R']
    for name in needed:
        if name not in arm_data.bones:
            return 0

    # --- Edit mode: reparent bones ---
    bpy.ops.object.mode_set(mode='EDIT')

    # find extra_tweak hand bones
    tweak_l = None
    tweak_r = None
    for eb in arm_data.edit_bones:
        if 'extra_tweak' in eb.name:
            if eb.name.endswith('.L'):
                tweak_l = eb.name
            elif eb.name.endswith('.R'):
                tweak_r = eb.name

    # reparent slots to extra_tweak (fallback: keep as is)
    if tweak_l and 'slot.L' in arm_data.edit_bones:
        arm_data.edit_bones['slot.L'].parent = arm_data.edit_bones[tweak_l]
    if tweak_r and 'slot.R' in arm_data.edit_bones:
        arm_data.edit_bones['slot.R'].parent = arm_data.edit_bones[tweak_r]

    # reparent mch.asset to root
    if 'root' in arm_data.edit_bones and 'mch.asset' in arm_data.edit_bones:
        arm_data.edit_bones['mch.asset'].parent = arm_data.edit_bones['root']

    # asset parented to mch.asset
    if 'asset' in arm_data.edit_bones and 'mch.asset' in arm_data.edit_bones:
        arm_data.edit_bones['asset'].parent = arm_data.edit_bones['mch.asset']

    bpy.ops.object.mode_set(mode='OBJECT')

    # --- Pose mode: custom properties + constraints + drivers ---
    bpy.ops.object.mode_set(mode='POSE')

    pb_asset = rig_obj.pose.bones['asset']
    pb_mch = rig_obj.pose.bones['mch.asset']

    # custom property: parent (int 1-3)
    rna_idprop_ui_create(
        pb_asset, "parent",
        default=1, min=1, max=3,
        soft_min=1, soft_max=3,
        description="1=Free, 2=Right Hand, 3=Left Hand",
        overridable=True,
    )

    # custom property: Asset (int 1-2)
    rna_idprop_ui_create(
        pb_asset, "Asset",
        default=1, min=1, max=2,
        soft_min=1, soft_max=2,
        description="Asset Type",
        overridable=True,
    )

    # --- Copy Transform 1: slot.R (parent == 2) ---
    con_r = pb_mch.constraints.new('COPY_TRANSFORMS')
    con_r.name = "Copy Transforms - Right"
    con_r.target = rig_obj
    con_r.subtarget = 'slot.R'
    con_r.influence = 0.0

    fcurve = con_r.driver_add('influence')
    drv = fcurve.driver
    drv.type = 'SCRIPTED'
    var = drv.variables.new()
    var.name = 'parent'
    var.type = 'SINGLE_PROP'
    var.targets[0].id = rig_obj
    var.targets[0].data_path = 'pose.bones["asset"]["parent"]'
    drv.expression = '1 if parent == 2 else 0'

    # --- Copy Transform 2: slot.L (parent == 3) ---
    con_l = pb_mch.constraints.new('COPY_TRANSFORMS')
    con_l.name = "Copy Transforms - Left"
    con_l.target = rig_obj
    con_l.subtarget = 'slot.L'
    con_l.influence = 0.0

    fcurve = con_l.driver_add('influence')
    drv = fcurve.driver
    drv.type = 'SCRIPTED'
    var = drv.variables.new()
    var.name = 'parent'
    var.type = 'SINGLE_PROP'
    var.targets[0].id = rig_obj
    var.targets[0].data_path = 'pose.bones["asset"]["parent"]'
    drv.expression = '1 if parent == 3 else 0'

    bpy.ops.object.mode_set(mode='OBJECT')
    return 1



# =====================================================================
# IK/FK switch panels
#
# For every limb (any bone carrying an "IK_FK" custom property) three bones
# are added beside it:
#
#   <base>_ik_label<side>     static marker with the "IK" widget
#   <base>_fk_label<side>     static marker with the "FK" widget
#   <base>_ikfk_switch<side>  the slider, resting on the IK marker
#
# The slider bone also carries a plain integer custom property,
# Hand_switch<side> (0..9), for picking a hand pose. Nothing drives it.
#
# All three are parented to a reference deform bone - DEF-forearm for arms,
# DEF-shin for legs - so the panel travels with the limb.
#
# Limbs are found from Rigify's own naming contract, not from bone
# collections (those are whatever the metarig author made them):
#
#   prop bone   <base>_parent<tail>      carries IK_FK   (tail = .L, .R.001 ...)
#   limb root   ORG-<base><tail>
#   segments    every ORG-<seg><tail> under the root that has a <seg>_fk<tail>
#   FK controls <seg>_fk<tail>
#   IK controls <seg>_..._ik..<tail>, VIS_<seg>_..._ik..<tail>
#
# That covers limbs.arm, limbs.leg, limbs.paw, limbs.front_paw,
# limbs.rear_paw and limbs.super_limb, with any bone names and any number
# suffix, and limbs can never steal each other's controls.
#
# Mostly horizontal limbs (arms) get a panel tilted to match the limb; mostly
# vertical ones (legs) stay world horizontal. Either way the reading direction
# keeps a positive world X component, so the text is never mirrored and FK is
# always on the left, IK on the right.
#
# The slider does NOT drive IK_FK directly. It drives a separate property so
# IK_FK stays free:
#
#   IK_FK_switch = clamp(slider_x / gap + IK_FK, 0, 1)
#
# All of Rigify's own IK/FK drivers are retargeted onto IK_FK_switch, so with
# the slider parked on the IK marker the IK_FK slider in the N-panel (and the
# IK<->FK snap buttons) keep working exactly as before, and IK_FK remains
# keyframable.
# =====================================================================

IK_WIDGET_VERTS = [
    (0.0445, 0.018), (0.3415, 0.341), (0.2195, 0.341), (-0.0675, 0.029),
    (-0.0675, 0.341), (-0.1655, 0.341), (-0.1655, -0.341), (-0.0675, -0.341),
    (-0.0675, -0.004), (0.2795, -0.341), (0.4145, -0.341), (-0.3165, 0.341),
    (-0.4145, 0.341), (-0.4145, -0.341), (-0.3165, -0.341),
]
IK_WIDGET_EDGES = [
    (6, 7), (7, 8), (5, 6), (9, 10), (0, 10), (1, 2), (0, 1), (4, 5),
    (3, 4), (2, 3), (8, 9), (12, 13), (13, 14), (11, 14), (11, 12),
]

FK_WIDGET_VERTS = [
    (0.154, 0.018), (0.451, 0.341), (0.329, 0.341), (0.042, 0.029),
    (0.042, 0.341), (-0.056, 0.341), (-0.056, -0.341), (0.042, -0.341),
    (0.042, -0.004), (0.389, -0.341), (0.524, -0.341), (-0.16, 0.341),
    (-0.524, 0.341), (-0.524, -0.341), (-0.426, -0.341), (-0.426, -0.024),
    (-0.16, -0.024), (-0.16, 0.064), (-0.426, 0.064), (-0.426, 0.253),
    (-0.16, 0.253),
]
FK_WIDGET_EDGES = [
    (6, 7), (7, 8), (5, 6), (9, 10), (0, 10), (1, 2), (0, 1), (4, 5),
    (3, 4), (2, 3), (8, 9), (13, 14), (14, 15), (12, 13), (19, 20), (11, 20),
    (15, 16), (16, 17), (17, 18), (18, 19), (11, 12),
]

CONTROLLER_WIDGET_VERTS = [
    (-0.46409, 0.57897), (-0.57991, 0.54383), (-0.68666, 0.48678), (-0.78022, 0.40999),
    (-0.85701, 0.31643), (-0.91406, 0.20968), (-0.94919, 0.09386), (-0.96106, -0.02659),
    (-0.94919, -0.14704), (-0.91406, -0.26286), (-0.85701, -0.36961), (-0.78022, -0.46317),
    (-0.68666, -0.53996), (-0.57991, -0.59701), (-0.46409, -0.63215), (0.23185, -0.63215),
    (0.34767, -0.59701), (0.45442, -0.53996), (0.54798, -0.46317), (0.62477, -0.36961),
    (0.68182, -0.26286), (0.71695, -0.14704), (0.72882, -0.02659), (0.71695, 0.09386),
    (0.68182, 0.20968), (0.62477, 0.31643), (0.54798, 0.40999), (0.45442, 0.48678),
    (0.34767, 0.54383), (0.23185, 0.57897),
]
CONTROLLER_WIDGET_EDGES = [
    (1, 0), (2, 1), (3, 2), (4, 3), (5, 4), (6, 5), (7, 6), (8, 7),
    (9, 8), (10, 9), (11, 10), (12, 11), (13, 12), (14, 13), (15, 14), (16, 15),
    (17, 16), (18, 17), (19, 18), (20, 19), (21, 20), (22, 21), (23, 22), (24, 23),
    (25, 24), (26, 25), (27, 26), (28, 27), (29, 28), (0, 29),
]

# Distance between the IK and FK markers, in the same units as the
# widget vertices above (i.e. one bone length == 1.0).
SWITCH_GAP_UNITS = 1.60774

SWITCH_SUFFIXES = ('_ik_label', '_fk_label', '_ikfk_switch')

# The panel bones get a bone collection of their own. Visibility in Blender
# 4.x/5.x is driven by bone collections - Bone.hide is not reliable any more
# (Bone.select is gone outright in 5.2), and a bone shows up if ANY of its
# collections is visible, so they must not sit in the limb collections too.
SWITCH_COLLECTION = "FK-IK Switchers"

WGT_SCALE_KEY = "_ikfk_wgt_scale"

# Property the slider actually drives. IK_FK is left untouched.
SWITCH_PROPERTY = "IK_FK_switch"

# Extra custom property carried by the slider bone itself. It is a plain,
# undriven integer - a hand pose index - and it lives here rather than on
# upper_arm_parent so it sits on the bone the animator already grabs.
HAND_SWITCH_PROPERTY = "Hand_switch"
HAND_SWITCH_MAX = 9

# --- panel geometry ---------------------------------------------------
# Widget vertices above are the raw proportions from ikfkswitch.blend, so the
# whole panel is driven by a single scale factor. One widget unit == one bone
# length == SWITCH_SCALE metres.
SWITCH_SCALE = 0.05        # metres per widget unit (text height = 0.682 units)
SWITCH_DISTANCE = 0.10     # metres away from the reference bone
SWITCH_ALONG = 0.05        # metres further along the limb (tilted panels only)
SWITCH_HEIGHT = 0.0        # extra vertical shift for upright panels, metres

# Parent the panel to the reference DEF bone so it travels with the limb.
# Set to False to hang it off `root` instead.
SWITCH_PARENT_TO_DEF = True

# Tilt the panel to match the limb? None = decide automatically from the
# reference bone (horizontal limb -> tilted, vertical limb -> upright).
# Override per limb base name, e.g. {'thigh': False, 'upper_arm': True}.
SWITCH_ALIGN = {}

# Optional explicit reference bone per limb base name. When a base is missing
# here the second segment of the FK chain is used, which resolves to
# DEF-forearm for arms and DEF-shin for legs on a stock Rigify metarig.
SWITCH_REFERENCE = {}


def _widget_collection(rig_obj):
    """Reuse the rig's existing widget collection, or make one."""
    for pb in rig_obj.pose.bones:
        shape = pb.custom_shape
        if shape is not None and shape.users_collection:
            return shape.users_collection[0]

    name = "WGTS_" + rig_obj.name
    coll = bpy.data.collections.get(name)
    if coll is None:
        coll = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(coll)
        coll.hide_viewport = True
        coll.hide_render = True
    return coll


def _make_widget_object(coll, name, verts_2d, edges):
    old = bpy.data.objects.get(name)
    if old is not None:
        bpy.data.objects.remove(old, do_unlink=True)

    mesh = bpy.data.meshes.new(name)
    # Widget space: x is the bone's local X, y runs along the bone, and one
    # unit equals one bone length - which is exactly SWITCH_SCALE metres.
    mesh.from_pydata([(x, y, 0.0) for x, y in verts_2d], edges, [])
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    coll.objects.link(obj)
    return obj


_IK_TOKEN = re.compile(r'_ik(_|$)')
_FK_TOKEN = re.compile(r'_fk(_|$)')
_SIDE_RE = re.compile(r'^([._-][LlRr])')


def _split_prop_bone(name):
    """'upper_arm_parent.L.001' -> ('upper_arm', '.L.001')."""
    i = name.rfind('_parent')
    if i <= 0:
        return None
    return name[:i], name[i + len('_parent'):]


def _strip_tail(name, tail):
    if not tail:
        return name
    return name[:-len(tail)] if name.endswith(tail) else None


def _is_switch_bone(name):
    return any(suffix in name for suffix in SWITCH_SUFFIXES)


def _org_subtree(root):
    """The root ORG bone and every ORG bone below it, breadth first."""
    out, queue = [], [root]
    while queue:
        bone = queue.pop(0)
        out.append(bone)
        queue.extend(c for c in bone.children if c.name.startswith('ORG-'))
    return out


def _limb_segments(bones, root, tail):
    """Segment base names of one limb, in chain order (root first)."""
    segs = []
    for org in _org_subtree(root):
        seg = _strip_tail(org.name[4:], tail)
        if seg and (seg + '_fk' + tail) in bones:
            segs.append(seg)
    return segs


def _is_tweak_bone(bone):
    """Tweak / detail controls stay visible in both IK and FK mode."""
    if 'tweak' in bone.name.lower():
        return True
    for coll in bone.collections:
        clow = coll.name.lower()
        if 'tweak' in clow or 'detail' in clow:
            return True
    return False


def _limb_controls(bones, segs, tail, prop_bone):
    """FK and IK animator controls belonging to exactly this limb."""
    by_length = sorted(segs, key=len, reverse=True)
    fk, ik = [], []
    for bone in bones:
        name = bone.name
        if name == prop_bone or name.startswith(MECHANISM_PREFIXES):
            continue
        if _is_switch_bone(name) or _is_tweak_bone(bone):
            continue
        core = _strip_tail(name, tail)
        if core is None:
            continue
        if core.startswith('VIS_'):
            core = core[4:]
        for seg in by_length:
            if core != seg and not core.startswith(seg + '_'):
                continue
            rest = core[len(seg):]
            if _IK_TOKEN.search(rest):
                ik.append(name)
            elif _FK_TOKEN.search(rest):
                fk.append(name)
            break
    return fk, ik


def _reference_bone_name(bones, root, segs, base, tail):
    """Bone the panel hangs off: DEF of the 2nd segment (forearm / shin)."""
    explicit = SWITCH_REFERENCE.get(base)
    if explicit and (explicit + tail) in bones:
        return explicit + tail

    # second segment = the ORG child of the root that is itself a segment,
    # preferring a connected one
    children = [c for c in root.children if c.name.startswith('ORG-')
                and _strip_tail(c.name[4:], tail) in segs]
    children.sort(key=lambda c: not c.use_connect)
    seg_bone = children[0] if children else root

    seg = _strip_tail(seg_bone.name[4:], tail)
    for candidate in ('DEF-' + seg + tail, seg_bone.name):
        if candidate in bones:
            return candidate
    return None


def _find_limbs(rig_obj):
    """Every bone with an IK_FK custom property is a limb's property bone."""
    bones = rig_obj.data.bones
    limbs = []
    for pb in rig_obj.pose.bones:
        if 'IK_FK' not in pb.keys():
            continue

        split = _split_prop_bone(pb.name)
        if split is None and isinstance(pb.get('ikfk_limb'), str):
            # Property bone without "_parent" in its name (e.g. leg_hip_ik.L):
            # the rig names its limb in 'ikfk_limb', the side comes from the name.
            dot = pb.name.find('.')
            split = (pb['ikfk_limb'], pb.name[dot:] if dot >= 0 else '')
        if split is None:
            print("[ikfk] %s: not a Rigify <limb>_parent bone, skipped" % pb.name)
            continue
        base, tail = split

        root = bones.get('ORG-' + base + tail)
        if root is None:
            print("[ikfk] %s: no ORG-%s%s, skipped" % (pb.name, base, tail))
            continue

        segs = _limb_segments(bones, root, tail)
        fk, ik = _limb_controls(bones, segs, tail, pb.name)
        m = _SIDE_RE.match(tail)

        limbs.append(dict(
            prop_bone=pb.name,
            base=base,
            tail=tail,
            side=m.group(1) if m else '',
            segments=segs,
            fk=fk,
            ik=ik,
            reference=_reference_bone_name(bones, root, segs, base, tail),
        ))
    return limbs


def _panel_frame(ref, base, gap):
    """Return (read_axis, up_axis, ik_pos, fk_pos) for one limb.

    read_axis is the panel's local X - the direction the text runs. It always
    keeps a positive world X component so the text is never mirrored.
    up_axis is what the bones point along.
    """
    full = (ref.tail - ref.head)
    direction = full.copy()
    direction.y = 0.0

    aligned = SWITCH_ALIGN.get(base)
    if aligned is None:
        # horizontal limb (arm) -> tilt the panel, vertical limb (leg) -> keep
        # it upright. A limb pointing mostly along Y (towards/away from the
        # camera) has no usable direction in the front plane - keep it upright.
        aligned = (direction.length > 0.3 * max(full.length, 1e-6)
                   and abs(direction.x) >= abs(direction.z))

    if aligned:
        read = direction.normalized()
        if read.x < 0.0:
            read = -read
        up = Vector((-read.z, 0.0, read.x))

        centre = ref.tail + read * SWITCH_ALONG + up * SWITCH_DISTANCE
        pos_a = centre - read * (gap * 0.5)
        pos_b = centre + read * (gap * 0.5)
    else:
        read = Vector((1.0, 0.0, 0.0))
        up = Vector((0.0, 0.0, 1.0))

        centre = (ref.head + ref.tail) * 0.5
        outward = -1.0 if centre.x < 0.0 else 1.0

        pos_a = centre + Vector((outward * SWITCH_DISTANCE, 0.0, SWITCH_HEIGHT))
        pos_b = pos_a + Vector((outward * gap, 0.0, 0.0))

    # IK always ends up on the world +X side, so both sides read "FK ... IK"
    if pos_a.x >= pos_b.x:
        ik_pos, fk_pos = pos_a, pos_b
    else:
        ik_pos, fk_pos = pos_b, pos_a

    return read, up, ik_pos, fk_pos


def _create_switch_bones(rig_obj, limbs):
    """Edit mode: build the three bones for each limb."""
    bpy.ops.object.mode_set(mode='EDIT')
    edit_bones = rig_obj.data.edit_bones

    bone_len = SWITCH_SCALE
    gap = SWITCH_GAP_UNITS * SWITCH_SCALE

    built = []
    for limb in limbs:
        ref = edit_bones.get(limb['reference']) if limb['reference'] else None
        if ref is None:
            continue

        read, up, ik_pos, fk_pos = _panel_frame(ref, limb['base'], gap)

        positions = {
            '_ik_label': ik_pos,
            '_fk_label': fk_pos,
            '_ikfk_switch': ik_pos,
        }

        names = {}
        for suffix in SWITCH_SUFFIXES:
            bone_name = limb['base'] + suffix + limb['tail']
            eb = edit_bones.get(bone_name)
            if eb is None:
                eb = edit_bones.new(bone_name)
                bone_name = eb.name

            pos = positions[suffix]
            eb.head = pos
            eb.tail = pos + up * bone_len
            # local Z towards the viewer in front view => local X == read
            eb.align_roll(Vector((0.0, -1.0, 0.0)))
            eb.use_connect = False
            eb.use_deform = False
            eb.parent = ref if SWITCH_PARENT_TO_DEF else edit_bones.get('root')
            eb.inherit_scale = 'NONE'   # DEF bones stretch, the panel must not

            names[suffix] = bone_name

        entry = dict(limb)
        entry['names'] = names
        # signed travel of the slider along its own local X
        entry['offset'] = (fk_pos - ik_pos).dot(read)
        built.append(entry)

    bpy.ops.object.mode_set(mode='OBJECT')
    return built


def _configure_switch_bones(rig_obj, built):
    coll = _widget_collection(rig_obj)
    bones = rig_obj.data.bones

    shapes = (
        ('_ik_label', IK_WIDGET_VERTS, IK_WIDGET_EDGES),
        ('_fk_label', FK_WIDGET_VERTS, FK_WIDGET_EDGES),
        ('_ikfk_switch', CONTROLLER_WIDGET_VERTS, CONTROLLER_WIDGET_EDGES),
    )

    switch_coll = _ensure_switch_collection(rig_obj)

    for limb in built:

        for suffix, verts, edges in shapes:
            bone_name = limb['names'][suffix]
            pb = rig_obj.pose.bones[bone_name]

            widget = _make_widget_object(
                coll, 'WGT-' + rig_obj.name + '_' + bone_name, verts, edges)
            pb.custom_shape = widget

            pb.rotation_mode = 'XYZ'
            pb.lock_rotation = (True, True, True)
            pb.lock_rotation_w = True
            pb.lock_scale = (True, True, True)
            # only the switch may slide, and only along local X
            pb.lock_location = (suffix != '_ikfk_switch', True, True)

            bone = bones[bone_name]
            for existing in list(bone.collections):
                existing.unassign(bone)
            switch_coll.assign(bone)

        _limit_switch_travel(rig_obj, limb)
        _add_hand_switch_property(rig_obj, limb)


def _add_hand_switch_property(rig_obj, limb):
    """Plain integer pose index on the slider bone. Nothing drives it."""
    switch = limb['names']['_ikfk_switch']
    pb = rig_obj.pose.bones[switch]

    name = HAND_SWITCH_PROPERTY + limb['side']

    # Never clobber a value the animator has already dialled in.
    if name in pb.keys():
        return

    rna_idprop_ui_create(
        pb, name,
        default=0, min=0, max=HAND_SWITCH_MAX,
        soft_min=0, soft_max=HAND_SWITCH_MAX,
        description="Hand pose index (0-%d)" % HAND_SWITCH_MAX,
        overridable=True,
    )

    print("[ikfk] %s on %s" % (name, switch))


def _limit_switch_travel(rig_obj, limb):
    """Clamp the slider between the FK and IK markers."""
    pb = rig_obj.pose.bones[limb['names']['_ikfk_switch']]

    for con in list(pb.constraints):
        if con.type == 'LIMIT_LOCATION':
            pb.constraints.remove(con)

    offset = limb['offset']
    low, high = (offset, 0.0) if offset < 0.0 else (0.0, offset)

    con = pb.constraints.new('LIMIT_LOCATION')
    con.name = "Limit Location"
    con.owner_space = 'LOCAL'
    con.use_transform_limit = True      # clamp while dragging, not just on eval

    con.use_min_x = con.use_max_x = True
    con.min_x, con.max_x = low, high

    con.use_min_y = con.use_max_y = True
    con.min_y = con.max_y = 0.0

    con.use_min_z = con.use_max_z = True
    con.min_z = con.max_z = 0.0


def _retarget_ikfk_drivers(rig_obj, prop_bone):
    """Point Rigify's own IK/FK drivers at SWITCH_PROPERTY instead of IK_FK."""
    old_path = 'pose.bones["%s"]["IK_FK"]' % prop_bone
    new_path = 'pose.bones["%s"]["%s"]' % (prop_bone, SWITCH_PROPERTY)

    moved = 0
    for owner in (rig_obj, rig_obj.data):
        anim = owner.animation_data
        if anim is None:
            continue
        for fcurve in anim.drivers:
            # never touch the driver that feeds SWITCH_PROPERTY itself
            if fcurve.data_path == new_path:
                continue
            for var in fcurve.driver.variables:
                for target in var.targets:
                    if target.id == rig_obj and target.data_path == old_path:
                        target.data_path = new_path
                        moved += 1
    return moved


def _drive_switch_property(rig_obj, limb):
    pb = rig_obj.pose.bones[limb['prop_bone']]
    switch = limb['names']['_ikfk_switch']

    rna_idprop_ui_create(
        pb, SWITCH_PROPERTY,
        default=0.0, min=0.0, max=1.0,
        soft_min=0.0, soft_max=1.0,
        description="Driven IK/FK value: slider position plus manual IK_FK",
        overridable=True,
    )

    # a previous run may have put the driver on IK_FK itself
    pb.driver_remove('["IK_FK"]')
    pb.driver_remove('["%s"]' % SWITCH_PROPERTY)

    fcurve = pb.driver_add('["%s"]' % SWITCH_PROPERTY)
    drv = fcurve.driver
    drv.type = 'SCRIPTED'

    # IMPORTANT: read the raw location channel with SINGLE_PROP, not a
    # Transform Channel variable. A TRANSFORMS variable depends on the bone's
    # *evaluated pose*, which - now that the panel is parented to DEF-forearm
    # - depends on the whole IK/FK chain, which depends on this very property.
    # That is a dependency cycle: Blender falls back to the previous frame and
    # the entire armature starts to jitter. The location channel only depends
    # on the bone's own animation, so the cycle disappears.
    var = drv.variables.new()
    var.name = 'pos'
    var.type = 'SINGLE_PROP'
    var.targets[0].id = rig_obj
    var.targets[0].data_path = 'pose.bones["%s"].location[0]' % switch

    manual = drv.variables.new()
    manual.name = 'manual'
    manual.type = 'SINGLE_PROP'
    manual.targets[0].id = rig_obj
    manual.targets[0].data_path = 'pose.bones["%s"]["IK_FK"]' % limb['prop_bone']

    drv.expression = 'min(max(pos / %.6f + manual, 0.0), 1.0)' % limb['offset']


def _drive_widget_scale(rig_obj, limb, claimed):
    """FK widgets shrink to nothing in IK mode and vice versa."""
    value_path = 'pose.bones["%s"]["%s"]' % (limb['prop_bone'], SWITCH_PROPERTY)

    done = 0
    # 0 is IK mode, so FK widgets follow the value directly
    for names, expression in ((limb['fk'], 'ikfk'), (limb['ik'], '1.0 - ikfk')):
        for name in names:
            pb = rig_obj.pose.bones.get(name)
            if pb is None or name in claimed:
                continue
            claimed.add(name)

            # Clear any existing drivers FIRST. If something else already
            # drives this property (an earlier run, or a rig type that builds
            # its own switch), the current value is the driven one - reading
            # it would bake a collapsed 0 in as the rest scale, and the widget
            # would then stay invisible in both modes.
            for i in range(3):
                pb.driver_remove('custom_shape_scale_xyz', i)

            if WGT_SCALE_KEY not in pb.keys():
                rest = list(pb.custom_shape_scale_xyz)
                # a zero here is always a leftover from a driver, never a real
                # rest scale
                rest = [v if abs(v) > 1e-4 else 1.0 for v in rest]
                pb[WGT_SCALE_KEY] = rest
            rest = pb[WGT_SCALE_KEY]

            for i in range(3):
                fcurve = pb.driver_add('custom_shape_scale_xyz', i)
                drv = fcurve.driver
                drv.type = 'SCRIPTED'

                var = drv.variables.new()
                var.name = 'ikfk'
                var.type = 'SINGLE_PROP'
                var.targets[0].id = rig_obj
                var.targets[0].data_path = value_path

                drv.expression = '%.6f * (%s)' % (rest[i], expression)
            done += 1

    print("[ikfk] %s: segments=%s ref=%s | FK: %s | IK: %s"
          % (limb['prop_bone'], limb['segments'], limb['reference'],
             ', '.join(limb['fk']), ', '.join(limb['ik'])))
    return done


_DRIVER_COEF_RE = re.compile(r'^\s*(-?\d+(?:\.\d+)?)\s*\*')


def release_tweak_widgets(rig_obj):
    """Remove IK/FK visibility drivers from tweak controls and restore their size.

    Older versions of this add-on (and rigs restored from old snapshots) could
    hang the IK/FK widget-scale driver on tweak bones, so tweaks shrank away
    when switching modes. Tweaks must not react to the switch at all.
    """
    anim = rig_obj.animation_data
    if anim is None:
        return 0
    fixed = 0
    for pb in rig_obj.pose.bones:
        if not _is_tweak_bone(pb.bone):
            continue
        path = 'pose.bones["%s"].custom_shape_scale_xyz' % pb.name
        touched = False
        for i in range(3):
            fcurve = anim.drivers.find(path, index=i)
            if fcurve is None:
                continue
            drv = fcurve.driver
            if not any('IK_FK' in t.data_path
                       for v in drv.variables for t in v.targets):
                continue
            rest = None
            m = _DRIVER_COEF_RE.match(drv.expression)
            if m:
                rest = float(m.group(1))
            elif WGT_SCALE_KEY in pb.keys():
                rest = float(pb[WGT_SCALE_KEY][i])
            if rest is None or abs(rest) < 1e-4:
                rest = 1.0
            anim.drivers.remove(fcurve)
            pb.custom_shape_scale_xyz[i] = rest
            touched = True
        if touched:
            if WGT_SCALE_KEY in pb.keys():
                del pb[WGT_SCALE_KEY]
            fixed += 1
    return fixed


def setup_ikfk_switches(rig_obj):
    limbs = _find_limbs(rig_obj)
    if not limbs:
        return 0

    # A rig type may have built its own switch already; drop those drivers so
    # they cannot fight the ones added below.
    for limb in limbs:
        pb = rig_obj.pose.bones[limb['prop_bone']]
        pb.driver_remove('["IK_FK"]')

    missing = [l['prop_bone'] for l in limbs if not l['reference']]
    if missing:
        print("[ikfk] no reference bone for: " + ", ".join(missing))

    built = _create_switch_bones(rig_obj, limbs)
    if not built:
        return 0

    _configure_switch_bones(rig_obj, built)

    claimed = set()
    for limb in built:
        # retarget first, so the driver we add below is not rewritten
        moved = _retarget_ikfk_drivers(rig_obj, limb['prop_bone'])
        _drive_switch_property(rig_obj, limb)
        _drive_widget_scale(rig_obj, limb, claimed)
        print("[ikfk] %s: %d rigify drivers moved to %s"
              % (limb['prop_bone'], moved, SWITCH_PROPERTY))

    return len(built)



# =====================================================================
# Brow emotion constraints
#
# Every control whose name starts with "brow" gets one Action constraint per
# emotion plus a Shrinkwrap at the end of the stack:
#
#   Happy / Sad / Angry / Surprised / OneUp / Serious   (Action)
#   Shrinkwrap                                          (surface snap)
#
# Each Action constraint runs off Evaluation Time - not a transform channel -
# and that time is driven by the same-named custom property on the `emotions`
# bone. So `emotions["Happy"]` at 0..1 scrubs frames 0..10 of `brows.happy`.
#
# The Shrinkwrap is created WITHOUT a target, as requested: pick the head mesh
# by hand once, or set BROW_SHRINKWRAP_TARGET below to have it filled in.
# =====================================================================

BROW_PREFIX = 'brow'
EMOTIONS_BONE = 'emotions'

# Constraint name -> action name. The custom property on the `emotions` bone
# is looked up under the constraint name.
BROW_EMOTIONS = (
    ('Happy', 'brows.happy'),
    ('Sad', 'brows.sad'),
    ('Angry', 'brows.angry'),
    ('Surprised', 'brows.surprised'),
    ('OneUp', 'brows.oneup'),
    ('Serious', 'brows.serious'),
)

BROW_ACTION_FRAME_START = 0
BROW_ACTION_FRAME_END = 10
BROW_ACTION_MIX_MODE = 'BEFORE_SPLIT'      # "Before Original (Split Channels)"

BROW_SHRINKWRAP_NAME = 'Shrinkwrap'
BROW_SHRINKWRAP_TARGET = ''                # object name, '' leaves it empty
BROW_SHRINKWRAP_DISTANCE = 0.004
BROW_SHRINKWRAP_TYPE = 'NEAREST_SURFACE'   # "Nearest Surface Point"
BROW_SHRINKWRAP_WRAP_MODE = 'ABOVE_SURFACE'


# Brow root controls (face.brows_root) stay constraint-free: their Track To
# lives on MCH-<root>, and no emotion / shrinkwrap constraints go on them.
BROW_ROOT_PATTERN = re.compile(r'_root([._-][LlRr])?(\.\d+)?$')


def _brow_bones(rig_obj):
    return [pb for pb in rig_obj.pose.bones
            if pb.name.lower().startswith(BROW_PREFIX)
            and not BROW_ROOT_PATTERN.search(pb.name)]


def _bind_action_slot(con):
    """Blender 4.4+ actions are slotted; a constraint needs one to evaluate."""
    action = con.action
    if action is None or not hasattr(con, 'action_slot'):
        return

    slots = getattr(action, 'slots', None)
    if not slots:
        return

    if getattr(con, 'action_slot', None) is not None:
        return

    try:
        con.action_slot = slots[0]
    except Exception as exc:
        print("[brows] could not bind a slot on %s: %s" % (action.name, exc))


def _drive_eval_time(rig_obj, con, prop_name):
    con.driver_remove('eval_time')

    fcurve = con.driver_add('eval_time')
    drv = fcurve.driver
    drv.type = 'SCRIPTED'

    var = drv.variables.new()
    var.name = 'emotion'
    var.type = 'SINGLE_PROP'
    var.targets[0].id = rig_obj
    var.targets[0].data_path = ('pose.bones["%s"]["%s"]'
                                % (EMOTIONS_BONE, prop_name))

    drv.expression = 'emotion'


def _ensure_emotion_props(rig_obj):
    """Custom properties the drivers read. Existing values are left alone."""
    pb = rig_obj.pose.bones.get(EMOTIONS_BONE)
    if pb is None:
        return False

    for name, _action in BROW_EMOTIONS:
        if name in pb.keys():
            continue
        rna_idprop_ui_create(
            pb, name,
            default=0.0, min=0.0, max=1.0,
            soft_min=0.0, soft_max=1.0,
            description="%s blend for the brows" % name,
            overridable=True,
        )
        print("[brows] added %s['%s']" % (EMOTIONS_BONE, name))

    return True


def setup_brow_emotions(rig_obj):
    bones = _brow_bones(rig_obj)
    if not bones:
        return 0

    has_emotions = _ensure_emotion_props(rig_obj)
    if not has_emotions:
        print("[brows] no '%s' bone - constraints added, drivers skipped"
              % EMOTIONS_BONE)

    handled = {name for name, _ in BROW_EMOTIONS} | {BROW_SHRINKWRAP_NAME}
    missing_actions = set()

    target = bpy.data.objects.get(BROW_SHRINKWRAP_TARGET) if BROW_SHRINKWRAP_TARGET else None

    for pb in bones:
        # rebuild our own constraints, leave anything else untouched
        for con in list(pb.constraints):
            if con.name in handled:
                pb.constraints.remove(con)

        for name, action_name in BROW_EMOTIONS:
            con = pb.constraints.new('ACTION')
            con.name = name

            action = bpy.data.actions.get(action_name)
            if action is None:
                missing_actions.add(action_name)
            else:
                con.action = action
                _bind_action_slot(con)

            con.use_eval_time = True
            con.eval_time = 0.0
            con.mix_mode = BROW_ACTION_MIX_MODE

            # greyed out while use_eval_time is on, but set to match the panel
            con.transform_channel = 'LOCATION_X'
            con.target_space = 'WORLD'
            con.min = 0.0
            con.max = 0.0

            con.use_bone_object_action = False
            con.frame_start = BROW_ACTION_FRAME_START
            con.frame_end = BROW_ACTION_FRAME_END
            con.influence = 1.0

            if has_emotions:
                _drive_eval_time(rig_obj, con, name)

        con = pb.constraints.new('SHRINKWRAP')
        con.name = BROW_SHRINKWRAP_NAME
        con.target = target
        con.distance = BROW_SHRINKWRAP_DISTANCE
        con.shrinkwrap_type = BROW_SHRINKWRAP_TYPE
        con.wrap_mode = BROW_SHRINKWRAP_WRAP_MODE
        con.use_track_normal = False
        con.influence = 1.0

    if missing_actions:
        print("[brows] actions not found in this file: "
              + ", ".join(sorted(missing_actions)))

    print("[brows] %d brow bones set up" % len(bones))
    return len(bones)



# =====================================================================
# Root and torso custom shapes
#
# Geometry lifted straight out of rootshapes.blend, so the .blend does not
# have to sit next to the rig. Both shapes are flat in XY and already
# centred, exactly as they were authored.
#
# The widget objects are rebuilt on every run and dropped into whatever
# collection the rig already keeps its widgets in.
# =====================================================================

ROOT_WIDGET_VERTS = [
    (-1.12072, 1.12072, 0.0), (1.12072, 1.12072, 0.0), (-1.12072, -1.12072, -0.0),
    (1.12072, -1.12072, -0.0), (-1.07693, -1.07693, -0.0), (-1.07693, 1.07693, 0.0),
    (1.07693, 1.07693, 0.0), (1.07693, -1.07693, -0.0), (1.16758, 0.64583, 0.0),
    (1.16758, -0.64583, -0.0), (1.21506, -0.60798, -0.0), (1.21506, 0.60798, 0.0),
    (-0.64583, 1.16758, 0.0), (0.64583, 1.16758, 0.0), (0.60798, 1.21506, 0.0),
    (-0.60798, 1.21506, 0.0), (-1.16758, -0.64583, -0.0), (-1.16758, 0.64583, 0.0),
    (-1.21506, 0.60798, 0.0), (-1.21506, -0.60798, -0.0), (0.64583, -1.16758, -0.0),
    (-0.64583, -1.16758, -0.0), (-0.60798, -1.21506, -0.0), (0.60798, -1.21506, -0.0),
]
ROOT_WIDGET_EDGES = [
    (8, 11), (9, 10), (12, 15), (13, 14), (16, 19), (17, 18), (20, 23), (21, 22),
    (7, 9), (3, 10), (6, 8), (1, 11), (6, 13), (1, 14), (5, 12), (0, 15),
    (5, 17), (0, 18), (4, 16), (2, 19), (4, 21), (2, 22), (7, 20), (3, 23),
]

TORSO_WIDGET_VERTS = [
    (0.47181, 0.47181, 0.0), (0.47181, -0.47181, 0.0), (-0.47181, 0.47181, 0.0),
    (-0.47181, -0.47181, 0.0), (0.55478, 0.3707, 0.0), (0.55478, -0.3707, 0.0),
    (-0.55478, 0.3707, 0.0), (-0.55478, -0.3707, 0.0), (0.61644, 0.25534, 0.0),
    (0.61644, -0.25534, 0.0), (-0.61644, 0.25534, 0.0), (-0.61644, -0.25534, 0.0),
    (0.65441, 0.13017, 0.0), (0.65441, -0.13017, 0.0), (-0.65441, 0.13017, 0.0),
    (-0.65441, -0.13017, 0.0), (0.13017, 0.65441, 0.0), (0.13017, -0.65441, 0.0),
    (-0.13017, 0.65441, 0.0), (-0.13017, -0.65441, 0.0), (0.25534, 0.61644, 0.0),
    (0.25534, -0.61644, 0.0), (-0.25534, 0.61644, 0.0), (-0.25534, -0.61644, 0.0),
    (0.3707, 0.55478, 0.0), (0.3707, -0.55478, 0.0), (-0.3707, 0.55478, 0.0),
    (-0.3707, -0.55478, 0.0), (0.13017, 0.85458, 0.0), (0.13017, -0.85458, 0.0),
    (-0.13017, 0.85458, 0.0), (-0.13017, -0.85458, 0.0), (0.85458, 0.13017, 0.0),
    (0.85458, -0.13017, 0.0), (-0.85458, 0.13017, 0.0), (-0.85458, -0.13017, 0.0),
    (0.26362, 0.85458, 0.0), (0.26362, -0.85458, 0.0), (-0.26362, 0.85458, 0.0),
    (-0.26362, -0.85458, 0.0), (0.85458, 0.26362, 0.0), (0.85458, -0.26362, 0.0),
    (-0.85458, 0.26362, 0.0), (-0.85458, -0.26362, 0.0), (0.0, 1.05476, 0.0),
    (0.0, -1.05476, 0.0), (1.05475, 0.0, 0.0), (-1.05475, 0.0, 0.0),
]
TORSO_WIDGET_EDGES = [
    (0, 4), (1, 5), (2, 6), (3, 7), (4, 8), (5, 9), (6, 10), (7, 11),
    (8, 12), (9, 13), (10, 14), (11, 15), (16, 20), (17, 21), (18, 22), (19, 23),
    (20, 24), (21, 25), (22, 26), (23, 27), (0, 24), (1, 25), (2, 26), (3, 27),
    (16, 28), (17, 29), (18, 30), (19, 31), (12, 32), (13, 33), (14, 34), (15, 35),
    (28, 36), (29, 37), (30, 38), (31, 39), (32, 40), (33, 41), (34, 42), (35, 43),
    (36, 44), (37, 45), (38, 44), (39, 45), (40, 46), (41, 46), (42, 47), (43, 47),
]

ROOT_SHAPES = {
    'root': (ROOT_WIDGET_VERTS, ROOT_WIDGET_EDGES),
    'torso': (TORSO_WIDGET_VERTS, TORSO_WIDGET_EDGES),
}

# Divisor applied to the authored geometry, per bone. Bigger means smaller:
# 2.0 is half the size it has in rootshapes.blend, 2.5 is 40% of it.
ROOT_SHAPE_DIVISORS = {
    'root': 2.0,
    'torso': 2.5,
}

ROOT_SHAPE_DIVISOR_DEFAULT = 2.0


def _make_shape_object(coll, name, verts, edges, divisor):
    old = bpy.data.objects.get(name)
    if old is not None:
        bpy.data.objects.remove(old, do_unlink=True)

    factor = 1.0 / (divisor or 1.0)

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(v[0] * factor, v[1] * factor, v[2] * factor) for v in verts],
                     [tuple(e) for e in edges], [])
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    coll.objects.link(obj)
    return obj


def setup_root_shapes(rig_obj):
    coll = _widget_collection(rig_obj)

    done = 0
    for bone_name, (verts, edges) in ROOT_SHAPES.items():
        pb = rig_obj.pose.bones.get(bone_name)
        if pb is None:
            continue

        divisor = ROOT_SHAPE_DIVISORS.get(bone_name, ROOT_SHAPE_DIVISOR_DEFAULT)

        widget = _make_shape_object(
            coll, 'WGT-' + rig_obj.name + '_' + bone_name, verts, edges, divisor)

        pb.custom_shape = widget
        # the geometry is already the size it should be
        pb.custom_shape_scale_xyz = (1.0, 1.0, 1.0)
        pb.use_custom_shape_bone_size = False

        done += 1
        print("[shapes] %s <- %s (1/%.2f)" % (bone_name, widget.name, divisor))

    return done


# =====================================================================
# Rig UI panel — Asset props + Arm custom props
# =====================================================================

def _ensure_switch_collection(rig_obj):
    """The bone collection holding every IK/FK panel bone, created if absent."""
    arm = rig_obj.data

    for coll in arm.collections_all:
        if coll.name == SWITCH_COLLECTION:
            return coll

    return arm.collections.new(SWITCH_COLLECTION)


def _switch_bones(rig_obj):
    """Every bone belonging to an IK/FK switch panel."""
    return [pb for pb in rig_obj.pose.bones
            if any(suffix in pb.name for suffix in SWITCH_SUFFIXES)]


def _switches_hidden(rig_obj):
    for coll in rig_obj.data.collections_all:
        if coll.name == SWITCH_COLLECTION:
            return not coll.is_visible
    return False


class RIGIFY_OT_toggle_switch_bones(bpy.types.Operator):
    """Hide or show the IK/FK switch panel bones"""
    bl_idname = "rigify.toggle_switch_bones"
    bl_label = "Hide FK/IK switchers"
    bl_options = {'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj and obj.type == 'ARMATURE'

    def execute(self, context):
        rig = context.active_object

        bones = _switch_bones(rig)
        if not bones:
            self.report({'WARNING'}, "No IK/FK switch bones on this rig")
            return {'CANCELLED'}

        coll = _ensure_switch_collection(rig)

        # Rigs generated before this collection existed still have their panel
        # bones sitting in the limb collections - move them across, otherwise
        # those collections would keep them visible.
        for pb in bones:
            bone = pb.bone
            if coll not in bone.collections.values():
                for existing in list(bone.collections):
                    existing.unassign(bone)
                coll.assign(bone)

            # Bone.hide is unreliable across versions; make sure it is not
            # left over from an older run and fighting the collection.
            try:
                bone.hide = False
            except AttributeError:
                pass

        coll.is_visible = not coll.is_visible

        self.report({'INFO'}, "%s %d switch bones"
                    % ("Hid" if not coll.is_visible else "Revealed", len(bones)))
        return {'FINISHED'}


class RIGIFY_PT_custom_props(bpy.types.Panel):
    bl_label = "Custom Props"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Item'
    bl_order = 100

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        if not obj or obj.type != 'ARMATURE':
            return False
        return bool(_switch_bones(obj))

    def draw(self, context):
        layout = self.layout
        rig = context.active_object

        hidden = _switches_hidden(rig)
        layout.operator(
            "rigify.toggle_switch_bones",
            text="Show FK/IK switchers" if hidden else "Hide FK/IK switchers",
            icon='HIDE_OFF' if hidden else 'HIDE_ON',
        )


# =====================================================================
# Main operator
# =====================================================================

class RIGIFY_OT_generate_and_color(bpy.types.Operator):
    """Generate Rig with all post-processing"""
    bl_idname = "rigify.generate_and_color"
    bl_label = "Generate & Color"
    bl_options = {'UNDO'}

    @classmethod
    def poll(cls, context):
        return (context.active_object
                and context.active_object.type == 'ARMATURE'
                and hasattr(context.active_object.data, 'rigify_colors'))

    def execute(self, context):
        metarig = context.active_object
        target = getattr(metarig.data, 'rigify_target_rig', None)
        keep = getattr(context.scene, 'kk_keep_customizations', True)

        snap = None
        pre_objects = set(bpy.data.objects.keys())
        if keep and target is not None and target.type == 'ARMATURE':
            snap = kk_preserve.snapshot_rig(target)
            kk_preserve.store_snapshot(snap)

        result = bpy.ops.pose.rigify_generate()
        if 'FINISHED' not in result:
            self.report({'ERROR'}, "Rigify generate failed")
            return {'CANCELLED'}

        rig = context.active_object
        if not rig or rig.type != 'ARMATURE':
            self.report({'ERROR'}, "No rig found after generate")
            return {'CANCELLED'}

        # --- post-gen pipeline ---
        stretch_count = fix_def_stretch_to(rig)
        assign_dual_collections(rig)
        eye_count = reparent_eyes(rig)
        asset_ok = setup_asset_mechanism(rig)
        switch_count = setup_ikfk_switches(rig)
        brow_count = setup_brow_emotions(rig)
        shape_count = setup_root_shapes(rig)
        color_count = color_rig_bones(rig)

        # put back everything that was tuned on the previous rig
        kept = ''
        if snap is not None:
            rep = kk_preserve.restore_rig(rig, snap, pre_objects)
            context.view_layer.objects.active = rig
            kept = (f", kept: {len(rep.get('created_bones', []))} bones recreated, "
                    f"{rep.get('constraints', 0)} constraint fixes, "
                    f"{rep.get('drivers_restored', 0)} drivers")

        # tweaks never follow the IK/FK switch, whatever an old snapshot said
        tweak_count = release_tweak_widgets(rig)
        if tweak_count:
            kept += f", {tweak_count} tweak widgets released"

        self.report({'INFO'},
                     f"Done: {color_count} colored, "
                     f"{stretch_count} stretch fixed, "
                     f"{eye_count} eyes reparented, "
                     f"{switch_count} IK/FK switches, "
                     f"{brow_count} brow bones, "
                     f"{shape_count} root shapes, "
                     f"asset={'ok' if asset_ok else 'skip'}" + kept)
        return {'FINISHED'}


def _rig_for_snapshot(context):
    obj = context.active_object
    if obj is None or obj.type != 'ARMATURE':
        return None
    target = getattr(obj.data, 'rigify_target_rig', None)
    return target if target is not None else obj


class RIGIFY_OT_kk_release_tweaks(bpy.types.Operator):
    """Make tweak controls ignore the IK/FK switch on every rig in the file (no regeneration needed)"""
    bl_idname = "rigify.kk_release_tweaks"
    bl_label = "Fix Tweak Visibility (All Rigs)"
    bl_options = {'UNDO'}

    def execute(self, context):
        total, rigs = 0, 0
        for obj in bpy.data.objects:
            if obj.type != 'ARMATURE' or obj.library is not None or obj.pose is None:
                continue
            n = release_tweak_widgets(obj)
            if n:
                total += n
                rigs += 1
        self.report({'INFO'}, "Released %d tweak widgets on %d rigs" % (total, rigs))
        return {'FINISHED'}


class RIGIFY_OT_kk_save_snapshot(bpy.types.Operator):
    """Store the current state of the generated rig (custom shapes, colors, collections, constraints, drivers, extra bones) in a text block"""
    bl_idname = "rigify.kk_save_snapshot"
    bl_label = "Save Rig Snapshot"
    bl_options = {'UNDO'}

    @classmethod
    def poll(cls, context):
        return _rig_for_snapshot(context) is not None

    def execute(self, context):
        rig = _rig_for_snapshot(context)
        text = kk_preserve.store_snapshot(kk_preserve.snapshot_rig(rig))
        self.report({'INFO'}, "Snapshot saved to " + text.name)
        return {'FINISHED'}


class RIGIFY_OT_kk_restore_snapshot(bpy.types.Operator):
    """Re-apply the stored snapshot to the generated rig"""
    bl_idname = "rigify.kk_restore_snapshot"
    bl_label = "Restore Rig Snapshot"
    bl_options = {'UNDO'}

    @classmethod
    def poll(cls, context):
        rig = _rig_for_snapshot(context)
        return rig is not None and kk_preserve.load_snapshot(rig.name) is not None

    def execute(self, context):
        rig = _rig_for_snapshot(context)
        snap = kk_preserve.load_snapshot(rig.name)
        if context.object and context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        active = context.view_layer.objects.active
        rep = kk_preserve.restore_rig(rig, snap)
        context.view_layer.objects.active = active
        self.report({'INFO'}, "Restored: %s" % rep)
        return {'FINISHED'}


# =====================================================================
# Registration
# =====================================================================

def draw_button(self, context):
    if (context.active_object
            and context.active_object.type == 'ARMATURE'
            and hasattr(context.active_object.data, 'rigify_colors')):
        self.layout.separator()
        self.layout.operator("rigify.generate_and_color", icon='ARMATURE_DATA')
        row = self.layout.row(align=True)
        row.prop(context.scene, "kk_keep_customizations")
        row = self.layout.row(align=True)
        row.operator("rigify.kk_save_snapshot", icon='FILE_TICK')
        row.operator("rigify.kk_restore_snapshot", icon='LOOP_BACK')
        self.layout.operator("rigify.kk_release_tweaks", icon='HIDE_OFF')


_panels = []


def _find_rigify_panel():
    for cls in bpy.types.Panel.__subclasses__():
        if cls.__name__ in ('DATA_PT_rigify', 'DATA_PT_rigify_buttons'):
            return cls
    return None


def register():
    bpy.types.Scene.kk_keep_customizations = bpy.props.BoolProperty(
        name="Keep Customizations",
        description="Generate & Color snapshots the existing rig first and restores "
                    "custom shapes, colors, collections, constraints, drivers and "
                    "hand-made bones after regeneration",
        default=True,
    )
    bpy.utils.register_class(RIGIFY_OT_generate_and_color)
    bpy.utils.register_class(RIGIFY_OT_kk_save_snapshot)
    bpy.utils.register_class(RIGIFY_OT_kk_restore_snapshot)
    bpy.utils.register_class(RIGIFY_OT_kk_release_tweaks)
    bpy.utils.register_class(RIGIFY_OT_toggle_switch_bones)
    bpy.utils.register_class(RIGIFY_PT_custom_props)
    panel = _find_rigify_panel()
    if panel:
        panel.append(draw_button)
        _panels.append(panel)


def unregister():
    for panel in _panels:
        try:
            panel.remove(draw_button)
        except Exception:
            pass
    _panels.clear()
    bpy.utils.unregister_class(RIGIFY_PT_custom_props)
    bpy.utils.unregister_class(RIGIFY_OT_toggle_switch_bones)
    bpy.utils.unregister_class(RIGIFY_OT_kk_release_tweaks)
    bpy.utils.unregister_class(RIGIFY_OT_kk_restore_snapshot)
    bpy.utils.unregister_class(RIGIFY_OT_kk_save_snapshot)
    bpy.utils.unregister_class(RIGIFY_OT_generate_and_color)
    del bpy.types.Scene.kk_keep_customizations


if __name__ == "__main__":
    register()
