"""
kk_spine.py — Spine rig and sample  (KK feature set)
====================================================
rigify_type = 'spines.kk_spine'

The stock 'spines.basic_spine' rig with a different sample:

  spine        4 bones   ('spines.kk_spine', stock basic_spine proportions)
  neck         1 bone    ('spines.kk_head', connected to spine.003)
  head

The spine chain uses the coordinates of the stock basic_spine sample. The neck
is built by 'spines.kk_head' with its "Neck Tweaks" option off, so it generates
no tweak controls of its own, and it is a single bone instead of the two the
standard human metarig uses.

pivot_pos stays at basic_spine's default of 2, which is also the maximum the rig
allows on a 4 bone chain. basic_spine parents the tweak at the pivot to
MCH-pivot, which blends hips and chest 50/50, while every DEF bone copies the
tweak below it and stretches to the tweak above it. The two DEF bones straddling
the pivot therefore always shear - that shear is the torso bend, and it has to
sit in the middle of the chain, not right under the neck.
"""

import importlib

import bpy

from . import kk_head


def _rigify_module(path):
    """Import a rigify submodule regardless of how Rigify is installed."""
    for prefix in ("rigify", "bl_ext.core.rigify", "bl_ext.blender_org.rigify"):
        try:
            return importlib.import_module(prefix + path)
        except ImportError:
            continue
    raise ImportError("Rigify is not enabled / could not be imported")


stage = _rigify_module(".base_rig").stage
basic_spine = _rigify_module(".rigs.spines.basic_spine")


class Rig(basic_spine.Rig):
    """Spine rig with fixed pivot, hip/chest controls and tweaks."""

    def initialize(self):
        super().initialize()

        # The tweak sitting on the torso pivot is parented to MCH-pivot, which
        # blends hips and chest 50/50, while its neighbours follow hips or chest
        # fully. Every DEF bone copies the tweak below it and stretches to the
        # tweak above it, so the two DEF bones straddling the pivot always shear
        # - that shear is the torso bend and belongs in the middle of the chain.
        #
        # On a short chain a pivot near the top leaves the shear on the last
        # spine bone, right under the neck, where it reads as that bone doing
        # its own thing. Keep at least two bones above the pivot.
        max_pivot = len(self.bones.org) - 2

        if self.pivot_pos > max_pivot:
            print("[kk_spine] pivot_position %d leaves less than two bones above "
                  "the pivot on a %d bone chain, using %d instead"
                  % (self.pivot_pos, len(self.bones.org), max_pivot))
            self.pivot_pos = max_pivot

    ####################################################
    # Deform chain

    @stage.parent_bones
    def parent_deform_chain(self):
        super().parent_deform_chain()

        # The DEF chain is made of 8 segment B-Bones. A rig that connects on top
        # of the spine - the neck - parents its first DEF bone to the last one
        # here with "Connect", and a B-Bone end handle left on AUTO picks that
        # connected child up by itself. The last spine DEF bone then pulls both
        # the direction and the roll of DEF-neck into its own segments, so
        # rotating the neck control - twisting it around its own axis in
        # particular - bends and twists the top of the chest with it.
        #
        # Switching the handle away from AUTO and leaving it empty drops the end
        # handle altogether: the last DEF bone ends straight along its own axis
        # and the neck no longer bleeds into the chest at all.
        #
        # The tweak controls are untouched by this. The tweak on the spine/neck
        # joint is still shared with the neck rig, still parented to the neck
        # control, and the DEF chain still stretches to it - but STRETCH_TO only
        # reads that tweak's head, which sits exactly on the neck control's
        # pivot, so rotating the neck cannot move it.
        deform = self.bones.deform

        if deform:
            last_def = self.get_bone(deform[-1])
            last_def.bbone_handle_type_end = 'ABSOLUTE'
            last_def.bbone_custom_handle_end = None


# ---------------------------------------------------------------------------
# Sample
# ---------------------------------------------------------------------------

def create_sample(obj):
    bpy.ops.object.mode_set(mode='EDIT')
    arm = obj.data

    bones = {}

    bone = arm.edit_bones.new('spine')
    bone.head[:] = 0.0000, 0.0552, 1.0099
    bone.tail[:] = 0.0000, 0.0172, 1.1573
    bone.roll = 0.0000
    bone.use_connect = False
    bones['spine'] = bone.name

    bone = arm.edit_bones.new('spine.001')
    bone.head[:] = 0.0000, 0.0172, 1.1573
    bone.tail[:] = 0.0000, 0.0004, 1.2929
    bone.roll = 0.0000
    bone.use_connect = True
    bone.parent = arm.edit_bones[bones['spine']]
    bones['spine.001'] = bone.name

    bone = arm.edit_bones.new('spine.002')
    bone.head[:] = 0.0000, 0.0004, 1.2929
    bone.tail[:] = 0.0000, 0.0059, 1.4657
    bone.roll = 0.0000
    bone.use_connect = True
    bone.parent = arm.edit_bones[bones['spine.001']]
    bones['spine.002'] = bone.name

    bone = arm.edit_bones.new('spine.003')
    bone.head[:] = 0.0000, 0.0059, 1.4657
    bone.tail[:] = 0.0000, 0.0114, 1.6582
    bone.roll = 0.0000
    bone.use_connect = True
    bone.parent = arm.edit_bones[bones['spine.002']]
    bones['spine.003'] = bone.name

    bpy.ops.object.mode_set(mode='OBJECT')

    pbone = obj.pose.bones[bones['spine']]
    pbone.rigify_type = 'spines.kk_spine'
    # basic_spine's default, and the highest this rig allows on a 4 bone chain:
    # it keeps two bones above the pivot so the torso bend stays in the middle
    # of the back instead of landing on the bone right under the neck.
    try:
        pbone.rigify_parameters.pivot_pos = 2
    except AttributeError:
        pass
    pbone.lock_location = (False, False, False)
    pbone.lock_rotation = (False, False, False)
    pbone.lock_rotation_w = False
    pbone.lock_scale = (False, False, False)
    pbone.rotation_mode = 'QUATERNION'

    for name in ('spine.001', 'spine.002', 'spine.003'):
        pbone = obj.pose.bones[bones[name]]
        pbone.rigify_type = ''
        pbone.lock_location = (False, False, False)
        pbone.lock_rotation = (False, False, False)
        pbone.lock_rotation_w = False
        pbone.lock_scale = (False, False, False)
        pbone.rotation_mode = 'QUATERNION'

    # neck + head, connected to the top of the spine
    bones.update(kk_head.create_sample(obj, parent=bones['spine.003']))

    bpy.ops.object.mode_set(mode='EDIT')
    for bone in arm.edit_bones:
        bone.select = False
        bone.select_head = False
        bone.select_tail = False
    for b in bones:
        bone = arm.edit_bones[bones[b]]
        bone.select = True
        bone.select_head = True
        bone.select_tail = True
        arm.edit_bones.active = bone
        if bcoll := arm.collections.active:
            bcoll.assign(bone)

    bpy.ops.object.mode_set(mode='OBJECT')

    return bones
