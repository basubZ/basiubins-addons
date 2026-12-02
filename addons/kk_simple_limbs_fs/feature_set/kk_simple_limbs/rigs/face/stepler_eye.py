# SPDX-License-Identifier: GPL-2.0-or-later
"""One metarig bone -> two eye controls, with scale isolated from the small one.

Rig type: face.stepler_eye

The controls share a head and orientation. The small control is 60% of the
source length by default. It follows the large control's location/rotation,
but keeps its own scale and can be translated/rotated/scaled independently.

The existing ORG bone is reused as a local-space location/rotation proxy.
It shares the large control's parent and rest transform, copying only local
location/rotation, and parents the small control. A translated small control
is isolated from large-control scaling too. Upstream head/root scaling is
preserved normally.

No extra MCH or DEF bones are created. Rigify still creates its standard ORG
and root bones. Both controls inherit the source bone's Deform setting.
"""

import importlib

import bpy


def _rigify_module(path):
    """Use the active Rigify namespace, including extension installations."""
    if ".feature_sets." in __package__:
        prefix = __package__.split(".feature_sets.", 1)[0]
        return importlib.import_module(prefix + path)

    for prefix in ("rigify", "bl_ext.core.rigify", "bl_ext.blender_org.rigify"):
        try:
            return importlib.import_module(prefix + path)
        except ModuleNotFoundError as error:
            if error.name != prefix and not prefix.startswith(error.name + "."):
                raise
    raise ImportError("Rigify is not enabled / could not be imported")


_base_rig = _rigify_module(".base_rig")
BaseRig = _base_rig.BaseRig
stage = _base_rig.stage

make_derived_name = _rigify_module(".utils.naming").make_derived_name
create_bone_widget = _rigify_module(".utils.widgets_basic").create_bone_widget


class Rig(BaseRig):
    """Large eye control with an independently scalable small control."""

    class CtrlBones(BaseRig.CtrlBones):
        main: str
        small: str

    bones: BaseRig.ToplevelBones[str, CtrlBones, BaseRig.MchBones, list[str]]

    def find_org_bones(self, bone):
        # Own exactly one metarig bone, regardless of attached child components.
        return bone.name

    def initialize(self):
        self.small_length = self.params.stepler_eye_small_length
        self.make_deform = self.get_bone(self.bones.org).bone.use_deform

    @stage.generate_bones
    def make_controls(self):
        org = self.bones.org
        self.bones.ctrl.main = self.copy_bone(
            org, make_derived_name(org, "ctrl"), parent=True)
        self.bones.ctrl.small = self.copy_bone(
            org, make_derived_name(org, "ctrl", ".small"),
            scale=self.small_length)

    @stage.parent_bones
    def parent_controls(self):
        org = self.bones.org
        main = self.bones.ctrl.main
        small = self.bones.ctrl.small

        # Keep the attachment of the source bone to the surrounding rig.
        original_parent = self.get_bone_parent(org)
        self.set_bone_parent(main, original_parent, use_connect=False)

        # The required ORG is a sibling of main, with the same rest matrix
        # and inheritance settings. Local-space constraints below transfer
        # only main's location/rotation. This preserves head/root scaling.
        self.set_bone_parent(org, original_parent, use_connect=False)

        # Animator offsets are relative to the proxy, without main's own scale.
        self.set_bone_parent(small, org, use_connect=False, inherit_scale="FULL")
        self.get_bone(small).use_inherit_rotation = True
        self.get_bone(small).use_local_location = True

    @stage.configure_bones
    def configure_controls(self):
        for name in self.bones.ctrl.flatten():
            self.copy_bone_properties(self.bones.org, name, props=False, widget=False)
            bone = self.get_bone(name)
            bone.lock_location = (False, False, False)
            bone.lock_rotation = (False, False, False)
            bone.lock_rotation_w = False
            bone.lock_scale = (False, False, False)

        # A posed metarig may supply a rotation to the main control. Do not
        # apply the same rotation twice through the parent/child chain.
        self.get_bone(self.bones.ctrl.small).matrix_basis.identity()

        # The internal filter is a rest-pose frame, not a third animated control.
        self.get_bone(self.bones.org).matrix_basis.identity()

    @stage.rig_bones
    def rig_scale_filter(self):
        self.make_constraint(
            self.bones.org, "COPY_LOCATION", self.bones.ctrl.main,
            space="LOCAL", use_offset=False)
        self.make_constraint(
            self.bones.org, "COPY_ROTATION", self.bones.ctrl.main,
            space="LOCAL", mix_mode="REPLACE")

    @stage.generate_widgets
    def make_widgets(self):
        for name in self.bones.ctrl.flatten():
            create_bone_widget(self.obj, name)

    @stage.finalize
    def configure_deformation(self):
        # Rigify's default layer pass disables deformation on non-DEF names.
        # Restore it here so only these two working bones are needed for skinning.
        for name in self.bones.ctrl.flatten():
            self.get_bone(name).bone.use_deform = self.make_deform

    @classmethod
    def add_parameters(cls, params):
        params.stepler_eye_small_length = bpy.props.FloatProperty(
            name="Small Bone Length",
            description="Small bone length as a fraction of the metarig bone length",
            default=0.6,
            min=0.05,
            max=0.95,
        )

    @classmethod
    def parameters_ui(cls, layout, params):
        layout.prop(params, "stepler_eye_small_length")
        layout.label(text="Small bone follows location and rotation only.")


def create_sample(obj):
    """Add exactly one metarig bone to the active armature."""
    bpy.ops.object.mode_set(mode="EDIT")
    arm = obj.data

    bone = arm.edit_bones.new("stepler_eye")
    bone.head = (0.0, 0.0, 0.0)
    bone.tail = (0.0, 0.2, 0.0)
    bone.roll = 0.0
    bone.use_connect = False
    bone.use_deform = True
    name = bone.name

    bpy.ops.object.mode_set(mode="OBJECT")
    pose_bone = obj.pose.bones[name]
    pose_bone.rigify_type = "face.stepler_eye"
    pose_bone.rigify_parameters.stepler_eye_small_length = 0.6
    pose_bone.rotation_mode = "QUATERNION"
    pose_bone.lock_location = (False, False, False)
    pose_bone.lock_rotation = (False, False, False)
    pose_bone.lock_rotation_w = False
    pose_bone.lock_scale = (False, False, False)

    bpy.ops.object.mode_set(mode="EDIT")
    for edit_bone in arm.edit_bones:
        edit_bone.select = False
        edit_bone.select_head = False
        edit_bone.select_tail = False

    bone = arm.edit_bones[name]
    bone.select = True
    bone.select_head = True
    bone.select_tail = True
    arm.edit_bones.active = bone
    collection = arm.collections.active or arm.collections.new("Eyes")
    collection.assign(bone)
    # A fresh armature has no Rigify UI rows; give the sample a usable default.
    # Existing metarig collection layouts remain as configured by their author.
    if not any(item.rigify_ui_row > 0 for item in arm.collections_all):
        collection.rigify_ui_row = 1

    return {"stepler_eye": name}
