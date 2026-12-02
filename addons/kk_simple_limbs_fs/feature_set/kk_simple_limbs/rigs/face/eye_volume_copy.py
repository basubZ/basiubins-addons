# SPDX-License-Identifier: GPL-2.0-or-later
"""face.eye_volume_copy -- basic.super_copy whose control keeps its volume.

Rig type: face.eye_volume_copy

Same as basic.super_copy (control, deform, same parameters), plus:
  * MCH-<name>: same parent as the control, Copy Transforms of the control,
    then Maintain Volume (free axis from the parameter, Z by default, local
    space);
  * the ORG bone copies the MCH instead of the control, so DEF-<name> and
    every child of the ORG bone (pupil, lid root...) get the volume-kept
    scale, while the control itself carries no constraints.
"""

import importlib

import bpy


def _rigify_module(path):
    """Import a rigify submodule regardless of how Rigify is installed."""
    for prefix in ("rigify", "bl_ext.core.rigify", "bl_ext.blender_org.rigify"):
        try:
            return importlib.import_module(prefix + path)
        except ImportError:
            continue
    raise ImportError("Rigify is not enabled / could not be imported")


_super_copy = _rigify_module(".rigs.basic.super_copy")
make_derived_name = _rigify_module(".utils.naming").make_derived_name


class Rig(_super_copy.Rig):
    """basic.super_copy + Maintain Volume on an MCH between control and ORG."""

    def generate_bones(self):
        super().generate_bones()
        if self.make_control:
            self.bones.mch = self.copy_bone(
                self.bones.org, make_derived_name(self.org_name, 'mch'), parent=True)

    def parent_bones(self):
        super().parent_bones()
        if self.make_control:
            # Same parent as the control (after a possible relink).
            self.set_bone_parent(self.bones.mch, self.get_bone_parent(self.bones.ctrl))

    def rig_bones(self):
        super().rig_bones()
        if not self.make_control:
            return
        bones = self.bones
        for con in self.get_bone(bones.org).constraints:
            if con.type == 'COPY_TRANSFORMS' and con.subtarget == bones.ctrl:
                con.subtarget = bones.mch
        self.make_constraint(bones.mch, 'COPY_TRANSFORMS', bones.ctrl)
        self.make_constraint(bones.mch, 'MAINTAIN_VOLUME',
                             free_axis='SAMEVOL_' + self.params.volume_free_axis,
                             owner_space='LOCAL')

    @classmethod
    def add_parameters(cls, params):
        super().add_parameters(params)
        params.volume_free_axis = bpy.props.EnumProperty(
            name="Volume Axis",
            items=[('X', "X", "Scale X freely, keep the volume with Y / Z"),
                   ('Y', "Y", "Scale Y freely, keep the volume with X / Z"),
                   ('Z', "Z", "Scale Z freely, keep the volume with X / Y")],
            default='Z',
            description="Free axis of the Maintain Volume constraint (local space)",
        )

    @classmethod
    def parameters_ui(cls, layout, params):
        super().parameters_ui(layout, params)
        layout.prop(params, "volume_free_axis", expand=True)


def create_sample(obj):
    """Add a sample bone for this rig type."""
    bpy.ops.object.mode_set(mode='EDIT')
    arm = obj.data
    bone = arm.edit_bones.new('eye')
    bone.head = (0.0, 0.0, 0.0)
    bone.tail = (0.0, -0.2, 0.0)
    bone.roll = 0.0
    bone.use_connect = False
    name = bone.name

    bpy.ops.object.mode_set(mode='OBJECT')
    pbone = obj.pose.bones[name]
    pbone.rigify_type = 'face.eye_volume_copy'
    pbone.rotation_mode = 'QUATERNION'

    bpy.ops.object.mode_set(mode='EDIT')
    for edit_bone in arm.edit_bones:
        edit_bone.select = edit_bone.select_head = edit_bone.select_tail = False
    edit_bone = arm.edit_bones[name]
    edit_bone.select = edit_bone.select_head = edit_bone.select_tail = True
    arm.edit_bones.active = edit_bone
    if bcoll := arm.collections.active:
        bcoll.assign(edit_bone)
    return {'eye': name}
