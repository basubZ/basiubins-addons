"""
kk_head.py — Head / neck rig with optional neck tweaks  (KK feature set)
========================================================================
rigify_type = 'spines.kk_head'

Same as the stock 'spines.super_head', plus a "Neck Tweaks" switch.
With it off (the default) the neck generates no tweak controls of its own —
the ORG chain follows the neck control and the head control directly.

The tweak sitting exactly on the spine/neck joint is still shared with the
parent spine rig, because that one belongs to the spine: it is the control at
the top of its chain and the spine's stretch relies on it.

METARIG
-------
  neck
    +- head        (connected)

Parent 'neck' to the last spine bone and leave "Connect chain" on.
"""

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


stage = _rigify_module(".base_rig").stage
make_derived_name = _rigify_module(".utils.naming").make_derived_name
super_head = _rigify_module(".rigs.spines.super_head")


class Rig(super_head.Rig):
    """Head rig with long neck support, connect option and optional neck tweaks."""

    make_neck_tweaks: bool
    neck_follow_head: float
    neck_follow: str | None
    detach_head: float

    def initialize(self):
        super().initialize()

        self.make_neck_tweaks = self.params.head_neck_tweaks
        self.neck_follow_head = self.params.head_neck_follow
        self.neck_follow = None
        self.detach_head = self.params.head_detach

    @property
    def skip_neck_tweaks(self):
        return self.has_neck and not self.make_neck_tweaks

    @property
    def neck_base(self):
        """
        The control at the bottom of the neck: the tweak shared with the spine,
        or the neck control itself when the chain is not connected.
        """
        if self.skip_neck_tweaks:
            return self.connected_tweak or self.bones.ctrl.neck

        return self.bones.ctrl.tweak[0]

    def get_neck_targets(self):
        """
        Bones the ORG chain follows when no neck tweaks are generated.

        One entry per neck bone — the bottom of the neck, followed by the MCH
        bones that distribute the head rotation along a longer neck.
        """
        return [self.neck_follow or self.neck_base, *self.bones.mch.chain]

    ####################################################
    # Tweak bones

    @stage.generate_bones
    def make_tweak_chain(self):
        if not self.skip_neck_tweaks:
            super().make_tweak_chain()
            return

        self.bones.ctrl.tweak = []

        # Still claim the tweak on the joint with the parent spine: it stays in
        # the spine's own tweak list, this only shares and renames it.
        self.check_connect_tweak(self.bones.org[0])

    @stage.parent_bones
    def parent_tweak_chain(self):
        if not self.skip_neck_tweaks:
            super().parent_tweak_chain()
            return

        if self.connected_tweak:
            self.set_bone_parent(self.connected_tweak, self.bones.ctrl.neck)

    @stage.rig_bones
    def generate_neck_tweak_widget(self):
        if not self.skip_neck_tweaks:
            super().generate_neck_tweak_widget()

    ####################################################
    # MCH IK chain for the long neck

    @stage.parent_bones
    def parent_mch_ik_chain(self):
        if not (self.skip_neck_tweaks and self.long_neck):
            super().parent_mch_ik_chain()
            return

        ik = self.bones.mch.ik
        self.set_bone_parent(ik[0], self.neck_base)
        self.parent_bone_chain(ik, use_connect=True)

    ####################################################
    # ORG chain

    @stage.rig_bones
    def rig_org_chain(self):
        ctrl = self.bones.ctrl

        if self.skip_neck_tweaks:
            targets = self.get_neck_targets() + [ctrl.head]
        elif self.has_neck:
            # Same list super() builds, with the bottom of the neck swapped for
            # the head follow bone.
            targets = [self.neck_follow or ctrl.tweak[0], *ctrl.tweak[1:], ctrl.head]
        else:
            targets = [self.connected_tweak or ctrl.head]

        orgs = self.bones.org
        next_targets = [*targets[1:], None]

        # The last neck bone is the one that stretches onto the head. Its
        # STRETCH_TO is what glues the chain together, so instead of dropping it
        # at generation time it is driven by "Detach Head" on the head control:
        # at 0 the neck follows the head exactly as it always did, at 1 the head
        # is a free bone and the neck ignores where it went.
        detach_idx = len(orgs) - 2 if self.has_neck else None

        for i, org, target, next_target in zip(count(0), orgs, targets, next_targets):
            if i == detach_idx and next_target:
                self.make_constraint(org, 'COPY_TRANSFORMS', target)
                self.rig_detachable_stretch(org, next_target)
            else:
                self.rig_org_bone(i, org, target, next_target)

    def rig_detachable_stretch(self, bone: str, head: str):
        con = self.make_constraint(bone, 'STRETCH_TO', head, keep_axis='SWING_Y')

        self.make_driver(
            con, 'influence',
            variables=[(self.bones.ctrl.head, 'head_detach')],
            polynomial=[1, -1],
        )

    ####################################################
    # Detach Head property

    @stage.configure_bones
    def configure_head_detach_property(self):
        if not self.has_neck:
            return

        ctrl = self.bones.ctrl

        self.make_property(
            ctrl.head, 'head_detach', default=float(self.detach_head),
            description="Let the head control move away from the neck as a free "
                        "bone. The neck stops stretching towards it, and stops "
                        "following its rotation",
        )

        panel = self.script.panel_with_selected_check(self, ctrl.flatten())
        panel.custom_prop(ctrl.head, 'head_detach', text='Detach Head', slider=True)

    ####################################################
    # Deform chain

    @stage.parent_bones
    def parent_deform_chain(self):
        super().parent_deform_chain()

        # The neck DEF bones are 8 segment B-Bones, and DEF-head is parented to
        # the last of them with "Connect". A B-Bone end handle left on AUTO
        # picks that connected child up by itself, so the last neck DEF bone
        # takes the direction and the roll of DEF-head into its own segments -
        # rotating the head control then bends and twists the neck with it.
        #
        # Switching the handle away from AUTO and leaving it empty drops the end
        # handle: the neck ends straight along its own axis and the head does
        # not bleed into it at all. Whatever the neck does follow the head by is
        # then only what MCH-neck_follow_head explicitly asks for.
        #
        # The start handle is untouched, so the head still follows the neck, and
        # the neck still follows the chest.
        deform = self.bones.deform

        if len(deform) >= 2:
            last_neck_def = self.get_bone(deform[-2])
            last_neck_def.bbone_handle_type_end = 'ABSOLUTE'
            last_neck_def.bbone_custom_handle_end = None

    ####################################################
    # MCH stretch bone

    def rig_mch_stretch_bone(self, mch, head):
        # MCH-STR-neck is what a longer neck hangs off, and it stretches to the
        # head too - otherwise the neck would still be dragged along by the head
        # position through its own MCH chain and tweaks. Same driver as the ORG
        # chain, so both let go together.
        #
        # A long neck (4+ bones) is left alone: there the neck is driven by an IK
        # chain aimed at the head, and detaching it is a different rig.
        if self.long_neck:
            super().rig_mch_stretch_bone(mch, head)
            return

        self.rig_detachable_stretch(mch, head)

    ####################################################
    # MCH bone blending head rotation into the neck

    @stage.generate_bones
    def make_mch_neck_follow_bone(self):
        """
        A clean bone between the bottom of the neck and the neck ORG chain.

        It is a copy of the first neck bone, so at rest its local rotation is
        zero - a Copy Rotation from the head at 0.5 therefore lands exactly
        halfway between "not moving" and "moving with the head", instead of
        eating half of what the neck control itself is doing.

        With the head detached this is the only thing the head does to the neck,
        and it now shows as a real bend: there is no STRETCH_TO left afterwards
        to force the neck back onto the head.
        """
        if self.has_neck and self.neck_follow_head > 0.0:
            org = self.bones.org[0]
            self.neck_follow = self.bones.mch.neck_follow = self.copy_bone(
                org, make_derived_name(org, 'mch', '_follow_head'), parent=False)

    @stage.parent_bones
    def parent_mch_neck_follow_bone(self):
        # A child of the bottom of the neck, and nothing else reads it except
        # the neck ORG chain below it. The head control descends from the neck
        # control, not from this bone, so there is no dependency loop.
        if self.neck_follow:
            self.set_bone_parent(self.neck_follow, self.neck_base)

    @stage.rig_bones
    def rig_mch_neck_follow_bone(self):
        # Local to local, exactly like the MCH bones Rigify puts along a longer
        # neck. ORG-neck copies this bone and only then stretches to the head,
        # so while the head is attached the neck stays glued at both ends and
        # what survives is the part of the head rotation it can actually take -
        # the twist. Detach the head and the same influence turns into a real
        # bend, because there is no STRETCH_TO left to aim the neck back.
        #
        # "Detach Head" scales this down to nothing as well, so at 1 the head is
        # free of the neck in every sense: neither its position nor its rotation
        # reaches it.
        if not self.neck_follow:
            return

        con = self.make_constraint(
            self.neck_follow, 'COPY_ROTATION', self.bones.ctrl.head,
            space='LOCAL', influence=self.neck_follow_head,
        )

        self.make_driver(
            con, 'influence',
            variables=[(self.bones.ctrl.head, 'head_detach')],
            polynomial=[self.neck_follow_head, -self.neck_follow_head],
        )

    ####################################################
    # Settings

    @classmethod
    def add_parameters(cls, params):
        super().add_parameters(params)

        params.head_neck_follow = bpy.props.FloatProperty(
            name="Neck Follows Head",
            default=0.5, min=0.0, max=1.0, subtype='FACTOR',
            description="Copy Rotation from the head control onto the bottom of "
                        "the neck, local to local, at this influence. "
                        "0 leaves the neck completely independent of the head. "
                        "Scaled down by \"Detach Head\"",
        )

        params.head_detach = bpy.props.FloatProperty(
            name="Detach Head",
            default=0.0, min=0.0, max=1.0, subtype='FACTOR',
            description="Default value of the \"Detach Head\" slider on the head "
                        "control. 0 keeps the neck attached to the head, "
                        "1 lets the head float free of it entirely",
        )

        params.head_neck_tweaks = bpy.props.BoolProperty(
            name="Neck Tweaks",
            default=False,
            description="Generate tweak controls along the neck. "
                        "The tweak on the joint with the spine is not affected",
        )

    @classmethod
    def parameters_ui(cls, layout, params):
        layout.prop(params, "head_detach", slider=True)
        layout.prop(params, "head_neck_follow", slider=True)
        layout.prop(params, "head_neck_tweaks")

        super().parameters_ui(layout, params)


# ---------------------------------------------------------------------------
# Sample — a single neck bone plus the head
# ---------------------------------------------------------------------------

def create_sample(obj, *, parent=None):
    bpy.ops.object.mode_set(mode='EDIT')
    arm = obj.data

    bones = {}

    bone = arm.edit_bones.new('neck')
    bone.head[:] = 0.0000, 0.0114, 1.6582
    bone.tail[:] = 0.0000, -0.0247, 1.7813
    bone.roll = 0.0000
    bone.use_connect = False
    if parent:
        bone.parent = arm.edit_bones[parent]
    bones['neck'] = bone.name

    bone = arm.edit_bones.new('head')
    bone.head[:] = 0.0000, -0.0247, 1.7813
    bone.tail[:] = 0.0000, -0.0247, 1.9796
    bone.roll = 0.0000
    bone.use_connect = True
    bone.parent = arm.edit_bones[bones['neck']]
    bones['head'] = bone.name

    bpy.ops.object.mode_set(mode='OBJECT')

    pbone = obj.pose.bones[bones['neck']]
    pbone.rigify_type = 'spines.kk_head'
    pbone.lock_location = (False, False, False)
    pbone.lock_rotation = (False, False, False)
    pbone.lock_rotation_w = False
    pbone.lock_scale = (False, False, False)
    pbone.rotation_mode = 'QUATERNION'
    try:
        pbone.rigify_parameters.connect_chain = bool(parent)
    except AttributeError:
        pass
    try:
        pbone.rigify_parameters.head_neck_tweaks = False
    except AttributeError:
        pass

    pbone = obj.pose.bones[bones['head']]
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

    bpy.ops.object.mode_set(mode='OBJECT')

    return bones
