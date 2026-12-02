# SPDX-License-Identifier: GPL-2.0-or-later
#
# face.brows -- eyebrow chain rig  (KK feature set)
#
# Metarig input: a connected chain of N bones (N >= 2).
# Generated:
#   * N+1 vertical control bones, one at every joint of the chain plus one at
#     the tip. All of them are parented to the parent of the first chain bone
#     (i.e. the head bone the sample is attached to).
#   * The two end controls are free; every control in between hangs on a hidden
#     MCH bone that follows the two end controls with Copy Location
#     (Local/Local) constraints. The control itself carries no constraints, so
#     it can still be animated freely on top of that blend.
#   * N deform bones, each parented to the control at its head and stretched
#     to the next control.

import importlib

from itertools import count

import bpy


def _rigify_module(path):
    """Import a rigify submodule regardless of how Rigify is installed."""
    for prefix in ("rigify", "bl_ext.core.rigify", "bl_ext.blender_org.rigify"):
        try:
            return importlib.import_module(prefix + path)
        except ImportError:
            continue
    raise ImportError("Rigify is not enabled / could not be imported")


_base_rig = _rigify_module(".base_rig")
BaseRig = _base_rig.BaseRig
stage = _base_rig.stage

connected_children_names = _rigify_module(".utils.rig").connected_children_names
make_derived_name = _rigify_module(".utils.naming").make_derived_name

_bones = _rigify_module(".utils.bones")
put_bone = _bones.put_bone
align_bone_to_axis = _bones.align_bone_to_axis

ControlLayersOption = _rigify_module(".utils.layers").ControlLayersOption
map_list = _rigify_module(".utils.misc").map_list

_widgets_basic = _rigify_module(".utils.widgets_basic")
create_sphere_widget = _widgets_basic.create_sphere_widget
create_cube_widget = _widgets_basic.create_cube_widget


class Rig(BaseRig):
    """Eyebrow chain driven by controls sitting on the chain joints."""

    min_chain_length = 2

    rig_parent_bone: str

    def find_org_bones(self, bone):
        return [bone.name] + connected_children_names(self.obj, bone.name)

    def initialize(self):
        if len(self.bones.org) < self.min_chain_length:
            self.raise_error(
                "Input to rig type must be a chain of {} or more bones.",
                self.min_chain_length)

        self.main_influence = self.params.brow_main_influence
        self.far_influence = self.params.brow_far_influence
        self.ctrl_size = self.params.brow_ctrl_size

    def parent_bones(self):
        # Whatever the first bone of the sample is parented to (the head bone).
        self.rig_parent_bone = self.get_bone_parent(self.bones.org[0])

    ####################################################
    # BONES

    class CtrlBones(BaseRig.CtrlBones):
        brow: list[str]                # Control chain, one per joint + tip.

    class MchBones(BaseRig.MchBones):
        brow: list[str]                # Blend bones, one per control in between.

    bones: BaseRig.ToplevelBones[
        list[str],
        'Rig.CtrlBones',
        'Rig.MchBones',
        list[str],
    ]

    ####################################################
    # Utilities

    @property
    def control_length(self):
        """Length of the vertical control bones."""
        orgs = self.bones.org
        avg = sum(self.get_bone(org).length for org in orgs) / len(orgs)
        return max(avg * self.ctrl_size, 1e-4)

    ####################################################
    # Control chain

    @stage.generate_bones
    def make_control_chain(self):
        orgs = self.bones.org
        self.bones.ctrl.brow = map_list(self.make_control_bone, count(0), orgs + orgs[-1:])

    def make_control_bone(self, i: int, org: str):
        last = (i == len(self.bones.org))
        name = self.copy_bone(
            org, make_derived_name(org, 'ctrl', '_end' if last else None), parent=False)

        if last:
            put_bone(self.obj, name, self.get_bone(org).tail)

        align_bone_to_axis(self.obj, name, 'z', length=self.control_length, roll=0.0)
        return name

    @stage.parent_bones
    def parent_control_chain(self):
        ctrls = self.bones.ctrl.brow
        mch = self.bones.mch.brow

        # End controls hang directly on the head, the ones in between on their
        # own MCH blend bone, so that they stay freely animatable.
        self.set_bone_parent(ctrls[0], self.rig_parent_bone)
        self.set_bone_parent(ctrls[-1], self.rig_parent_bone)

        for ctrl, mch_bone in zip(ctrls[1:-1], mch):
            self.set_bone_parent(ctrl, mch_bone)

    @stage.configure_bones
    def configure_control_chain(self):
        ctrls = self.bones.ctrl.brow

        ControlLayersOption.SKIN_PRIMARY.assign(self.params, self.obj, [ctrls[0], ctrls[-1]])
        ControlLayersOption.SKIN_SECONDARY.assign(self.params, self.obj, ctrls[1:-1])

    @stage.generate_widgets
    def make_control_widgets(self):
        ctrls = self.bones.ctrl.brow

        for i, ctrl in enumerate(ctrls):
            if i in (0, len(ctrls) - 1):
                create_cube_widget(self.obj, ctrl, radius=0.3)
            else:
                create_sphere_widget(self.obj, ctrl, radius=0.3)

    ####################################################
    # MCH blend chain

    @stage.generate_bones
    def make_mch_chain(self):
        # One blend bone per control in between the two ends.
        self.bones.mch.brow = map_list(
            self.make_mch_bone, count(1), self.bones.ctrl.brow[1:-1])

    def make_mch_bone(self, i: int, ctrl: str):
        return self.copy_bone(
            ctrl, make_derived_name(self.bones.org[i], 'mch'), parent=False)

    @stage.parent_bones
    def parent_mch_chain(self):
        for mch_bone in self.bones.mch.brow:
            self.set_bone_parent(mch_bone, self.rig_parent_bone)

    @stage.rig_bones
    def rig_mch_chain(self):
        ctrls = self.bones.ctrl.brow
        first, last = ctrls[0], ctrls[-1]
        mch = self.bones.mch.brow
        count_mid = len(mch)

        for i, mch_bone in enumerate(mch):
            # 0 at the first end, 1 at the last end
            factor = 0.5 if count_mid == 1 else i / (count_mid - 1)

            infl_first = self.main_influence * (1 - factor) + self.far_influence * factor
            infl_last = self.far_influence * (1 - factor) + self.main_influence * factor

            # The stronger constraint goes first in the stack.
            targets = [(first, infl_first), (last, infl_last)]
            targets.sort(key=lambda item: -item[1])

            for target, influence in targets:
                self.make_constraint(
                    mch_bone, 'COPY_LOCATION', target, space='LOCAL', influence=influence)

    ####################################################
    # Deform chain

    @stage.generate_bones
    def make_deform_chain(self):
        self.bones.deform = map_list(self.make_deform_bone, count(0), self.bones.org)

    def make_deform_bone(self, _i: int, org: str):
        return self.copy_bone(org, make_derived_name(org, 'def'), parent=False, bbone=True)

    @stage.parent_bones
    def parent_deform_chain(self):
        for deform, ctrl in zip(self.bones.deform, self.bones.ctrl.brow):
            self.set_bone_parent(deform, ctrl)

    @stage.rig_bones
    def rig_deform_chain(self):
        for deform, ctrl in zip(self.bones.deform, self.bones.ctrl.brow[1:]):
            self.make_constraint(deform, 'STRETCH_TO', ctrl, keep_axis='SWING_Y')

    ####################################################
    # ORG chain

    @stage.rig_bones
    def rig_org_chain(self):
        for org, deform in zip(self.bones.org, self.bones.deform):
            self.make_constraint(org, 'COPY_TRANSFORMS', deform)

    ####################################################
    # SETTINGS

    @classmethod
    def add_parameters(cls, params):
        params.brow_main_influence = bpy.props.FloatProperty(
            name="Near Influence",
            default=0.5, min=0.0, max=1.0,
            description="Influence of the closest end control on the controls in between",
        )

        params.brow_far_influence = bpy.props.FloatProperty(
            name="Far Influence",
            default=0.15, min=0.0, max=1.0,
            description="Influence of the opposite end control on the controls in between",
        )

        params.brow_ctrl_size = bpy.props.FloatProperty(
            name="Control Size",
            default=0.75, min=0.01, soft_max=3.0,
            description="Length of the vertical control bones, "
                        "relative to the average length of the chain bones",
        )

        ControlLayersOption.SKIN_PRIMARY.add_parameters(params)
        ControlLayersOption.SKIN_SECONDARY.add_parameters(params)

    @classmethod
    def parameters_ui(cls, layout, params):
        layout.prop(params, 'brow_main_influence')
        layout.prop(params, 'brow_far_influence')
        layout.prop(params, 'brow_ctrl_size')

        ControlLayersOption.SKIN_PRIMARY.parameters_ui(layout, params)
        ControlLayersOption.SKIN_SECONDARY.parameters_ui(layout, params)


def create_sample(obj):
    """Create a sample metarig for this rig type."""
    # generated by rigify.utils.write_metarig
    bpy.ops.object.mode_set(mode='EDIT')
    arm = obj.data

    bones = {}

    bone = arm.edit_bones.new('brow.01')
    bone.head[:] = -1.4111, -0.0000, 0.0585
    bone.tail[:] = -0.4637, -0.1903, 0.3160
    bone.roll = 1.4432
    bone.use_connect = False
    bones['brow.01'] = bone.name

    bone = arm.edit_bones.new('brow.02')
    bone.head[:] = -0.4637, -0.1903, 0.3160
    bone.tail[:] = 0.3551, -0.1903, 0.3964
    bone.roll = 1.6269
    bone.use_connect = True
    bone.parent = arm.edit_bones[bones['brow.01']]
    bones['brow.02'] = bone.name

    bone = arm.edit_bones.new('brow.03')
    bone.head[:] = 0.3551, -0.1903, 0.3964
    bone.tail[:] = 1.0351, -0.1903, 0.2429
    bone.roll = 1.9468
    bone.use_connect = True
    bone.parent = arm.edit_bones[bones['brow.02']]
    bones['brow.03'] = bone.name

    bpy.ops.object.mode_set(mode='OBJECT')

    pbone = obj.pose.bones[bones['brow.01']]
    pbone.rigify_type = 'face.brows'
    pbone.lock_location = (False, False, False)
    pbone.lock_rotation = (False, False, False)
    pbone.lock_rotation_w = False
    pbone.lock_scale = (False, False, False)
    pbone.rotation_mode = 'QUATERNION'

    pbone = obj.pose.bones[bones['brow.02']]
    pbone.rigify_type = ''
    pbone.lock_location = (False, False, False)
    pbone.lock_rotation = (False, False, False)
    pbone.lock_rotation_w = False
    pbone.lock_scale = (False, False, False)
    pbone.rotation_mode = 'QUATERNION'

    pbone = obj.pose.bones[bones['brow.03']]
    pbone.rigify_type = ''
    pbone.lock_location = (False, False, False)
    pbone.lock_rotation = (False, False, False)
    pbone.lock_rotation_w = False
    pbone.lock_scale = (False, False, False)
    pbone.rotation_mode = 'QUATERNION'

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

    return bones
