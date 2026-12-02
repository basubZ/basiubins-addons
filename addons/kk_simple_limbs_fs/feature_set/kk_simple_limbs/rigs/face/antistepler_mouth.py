# SPDX-License-Identifier: GPL-2.0-or-later
"""Antistepler mouth: the face.stepler_mouth logic on the antistepler example.

Rig type: face.antistepler_mouth

Same rig as face.stepler_mouth (see stepler_mouth.py for the full
description):
  * controls carry NO constraints;
  * a metarig bone with constraints (Copy Location, Local -> Local, Offset,
    with influence) is a driven / secondary control: small sphere, collection
    "Mouth Secondary", the blend lives on MCH-X retargeted to ORG bones;
  * free bones + the root are primary controls (cubes);
  * ORG-X keeps the metarig hierarchy and copies the control, DEF-X hangs on
    the control.

Only the sample differs: it is the antistepler_mouth_sample armature from
antistepler_rig.blend, one profile side, no .L/.R (nothing to Symmetrize).
Bones are renamed mouth_lower.NN / mouth_upper.NN (bone collection of the
example), numbered front (.00) to back. mouth_upper.10 hangs on mouth_lower.09
(lower jaw) and follows mouth_upper.09 by 0.5 -- exactly as in the example.

Example name -> sample name:
  Bone4     -> mouth_lower.00
  Bone1     -> mouth_lower.01
  Bone9     -> mouth_lower.02
  Bone2     -> mouth_lower.03
  Bone      -> mouth_lower.04
  Bone3     -> mouth_lower.05
  Bone5     -> mouth_lower.06
  Bone6     -> mouth_lower.07
  Bone7     -> mouth_lower.08
  Bone8     -> mouth_lower.09
  Bone8.001 -> mouth_lower.10
  Bone.006  -> mouth_upper.00
  Bone.003  -> mouth_upper.01
  Bone.007  -> mouth_upper.02
  Bone.002  -> mouth_upper.03
  Bone9_1   -> mouth_upper.04
  Bone.004  -> mouth_upper.05
  Bone.005  -> mouth_upper.06
  Bone.009  -> mouth_upper.07
  Bone.011  -> mouth_upper.08
  Bone.010  -> mouth_upper.09
  Bone.013  -> mouth_upper.10
  Bone10    -> mouth_lower.11  (secondary, between mouth_lower.07 and .08)
  Bone.012  -> mouth_upper.11  (secondary, between mouth_upper.08 and .09)
Added later, so they are numbered after the rest instead of front to back.
"""

import bpy

from . import stepler_mouth as base


class Rig(base.Rig):
    """face.stepler_mouth with the antistepler sample."""


def add_parameters(params):
    Rig.add_parameters(params)


def parameters_ui(layout, params):
    Rig.parameters_ui(layout, params)


####################################################
# Sample (antistepler_mouth_sample, armature space)

_SAMPLE_BONES = [
    # name, parent, head, tail, z axis (roll), rotation locked
    ('lower.metal.root', None, (-0.14978, 0.49366, 0.12899), (-0.14978, 0.49366, 0.24065), (0.00000, -1.00000, 0.00000), False),
    ('mouth_lower.04', 'lower.metal.root', (0.03662, -0.20054, 0.14525), (0.03662, -0.19076, 0.20213), (0.00000, -0.98553, 0.16953), True),
    ('mouth_lower.01', 'lower.metal.root', (0.03662, -0.29009, 0.26542), (0.03662, -0.29009, 0.32312), (0.00000, -1.00000, 0.00000), True),
    ('mouth_lower.03', 'lower.metal.root', (0.03662, -0.24116, 0.22381), (0.03662, -0.23785, 0.28142), (0.00000, -0.99835, 0.05734), True),
    ('mouth_lower.05', 'lower.metal.root', (0.03662, -0.12153, 0.06402), (0.03662, -0.11959, 0.12169), (0.00000, -0.99944, 0.03357), True),
    ('mouth_lower.00', 'lower.metal.root', (0.03662, -0.30108, 0.08994), (0.03662, -0.35754, 0.07799), (-0.00000, 0.20714, -0.97831), True),
    ('mouth_lower.06', 'lower.metal.root', (0.03662, -0.01545, 0.06148), (0.03662, -0.01545, 0.11918), (0.00000, -1.00000, 0.00000), True),
    ('mouth_lower.07', 'lower.metal.root', (0.03662, 0.25847, 0.10394), (0.03662, 0.24333, 0.15963), (0.00000, -0.96495, -0.26244), True),
    ('mouth_lower.08', 'lower.metal.root', (0.03662, 0.47824, 0.14314), (0.03662, 0.43534, 0.18173), (0.00000, -0.66880, -0.74344), True),
    ('mouth_lower.02', 'lower.metal.root', (0.03662, -0.28315, -0.01217), (0.03662, -0.33874, -0.02768), (0.00000, 0.26868, -0.96323), True),
    ('mouth_lower.09', 'lower.metal.root', (0.03662, 0.52927, 0.25667), (0.03662, 0.47647, 0.27994), (0.00000, -0.40326, -0.91509), True),
    ('mouth_upper.10', 'mouth_lower.09', (0.07987, 0.53535, 0.26706), (0.08012, 0.47780, 0.26277), (0.01246, 0.07430, -0.99716), True),
    ('mouth_lower.10', 'lower.metal.root', (0.03662, 0.57396, 0.38776), (0.03662, 0.52115, 0.41104), (0.00000, -0.40326, -0.91509), True),
    ('mouth_lower.11', 'lower.metal.root', (0.03662, 0.35271, 0.11855), (0.03662, 0.33756, 0.17424), (0.00000, -0.96495, -0.26244), True),
    ('upper.metal.root', None, (-0.16754, 0.13864, 0.37972), (-0.16754, 0.13864, 0.26806), (0.00000, 1.00000, 0.00000), False),
    ('mouth_upper.08', 'upper.metal.root', (0.07987, 0.29721, 0.47227), (0.08012, 0.27504, 0.41899), (0.00209, 0.92329, -0.38410), True),
    ('mouth_upper.11', 'upper.metal.root', (0.07987, 0.41390, 0.42789), (0.08012, 0.39173, 0.37461), (0.00209, 0.92329, -0.38410), True),
    ('mouth_upper.03', 'upper.metal.root', (0.07987, -0.21643, 0.45897), (0.07987, -0.22332, 0.36615), (0.00000, 0.99725, -0.07410), True),
    ('mouth_upper.01', 'upper.metal.root', (0.07987, -0.27294, 0.42845), (0.07987, -0.28479, 0.35698), (0.00000, 0.98654, -0.16351), True),
    ('mouth_upper.05', 'upper.metal.root', (0.07987, -0.16036, 0.52736), (0.07987, -0.16778, 0.45926), (0.00000, 0.99411, -0.10837), True),
    ('mouth_upper.06', 'upper.metal.root', (0.07987, -0.06617, 0.59038), (0.07987, -0.06847, 0.52373), (0.00000, 0.99941, -0.03441), True),
    ('mouth_upper.00', 'upper.metal.root', (0.07987, -0.28293, 0.49470), (0.07987, -0.30258, 0.41474), (0.00000, 0.97112, -0.23858), True),
    ('mouth_upper.02', 'upper.metal.root', (0.07987, -0.24719, 0.60238), (0.07987, -0.31146, 0.62613), (0.00000, -0.34663, -0.93800), True),
    ('mouth_upper.04', 'upper.metal.root', (0.07987, -0.20841, 0.69853), (0.07987, -0.26116, 0.72192), (0.00000, -0.40539, -0.91414), True),
    ('mouth_upper.07', 'upper.metal.root', (0.07987, 0.03812, 0.57079), (0.08012, 0.02572, 0.51444), (0.00125, 0.97664, -0.21489), True),
    ('mouth_upper.09', 'upper.metal.root', (0.07987, 0.51173, 0.37281), (0.08012, 0.47230, 0.33068), (0.00424, 0.73005, -0.68338), True),
]

# owner: [(target, influence), ...]  Copy Location, Local -> Local, Offset
_SAMPLE_BLEND = {
    'mouth_lower.03': [('mouth_lower.04', 0.5), ('mouth_lower.01', 0.5)],
    'mouth_lower.05': [('mouth_lower.04', 0.5), ('mouth_lower.06', 0.5)],
    'mouth_upper.10': [('mouth_upper.09', 0.5)],
    'mouth_upper.03': [('mouth_upper.05', 0.5), ('mouth_upper.01', 0.5)],
    'mouth_upper.06': [('mouth_upper.07', 0.5), ('mouth_upper.05', 0.5)],
    'mouth_upper.00': [('mouth_upper.01', 0.5)],
    'mouth_lower.11': [('mouth_lower.07', 0.5), ('mouth_lower.08', 0.5)],
    'mouth_upper.11': [('mouth_upper.08', 0.5), ('mouth_upper.09', 0.5)],
}

_SAMPLE_ROOTS = ('lower.metal.root', 'upper.metal.root')


def create_sample(obj):
    """Add the antistepler mouth sample."""
    bpy.ops.object.mode_set(mode='EDIT')
    arm = obj.data

    bones = {}
    for name, parent, head, tail, z_axis, _locked in _SAMPLE_BONES:
        bone = arm.edit_bones.new(name)
        bone.head = head
        bone.tail = tail
        bone.align_roll(z_axis)
        bone.use_connect = False
        bone.use_deform = True
        if parent:
            bone.parent = arm.edit_bones[bones[parent]]
        bones[name] = bone.name

    bpy.ops.object.mode_set(mode='OBJECT')

    for name, _parent, _head, _tail, _z, locked in _SAMPLE_BONES:
        pbone = obj.pose.bones[bones[name]]
        pbone.rigify_type = 'face.antistepler_mouth' if name in _SAMPLE_ROOTS else ''
        pbone.rotation_mode = 'QUATERNION'
        pbone.lock_location = (False, False, False)
        pbone.lock_rotation = (locked, locked, locked)
        pbone.lock_rotation_w = locked
        pbone.lock_scale = (False, False, False)

    for owner, targets in _SAMPLE_BLEND.items():
        pbone = obj.pose.bones[bones[owner]]
        for i, (target, influence) in enumerate(targets):
            con = pbone.constraints.new('COPY_LOCATION')
            con.name = 'Copy Location' if i == 0 else 'Copy Location.%03d' % i
            con.target = obj
            con.subtarget = bones[target]
            con.use_offset = True
            con.owner_space = 'LOCAL'
            con.target_space = 'LOCAL'
            con.influence = influence

    bpy.ops.object.mode_set(mode='EDIT')
    for edit_bone in arm.edit_bones:
        edit_bone.select = False
        edit_bone.select_head = False
        edit_bone.select_tail = False

    collection = arm.collections.active or arm.collections.new('Mouth')
    for name in bones.values():
        bone = arm.edit_bones[name]
        bone.select = True
        bone.select_head = True
        bone.select_tail = True
        collection.assign(bone)
    arm.edit_bones.active = arm.edit_bones[bones[_SAMPLE_ROOTS[0]]]

    if not any(item.rigify_ui_row > 0 for item in arm.collections_all):
        collection.rigify_ui_row = 1

    return bones
