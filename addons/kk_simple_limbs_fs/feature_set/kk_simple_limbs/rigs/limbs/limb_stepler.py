# SPDX-License-Identifier: GPL-2.0-or-later
#
# limbs.limb_stepler -- super_limb_col tuned for the Stepler character  (KK)
#
# Arm and paw are exactly the super_limb_col ones. The leg adds:
#
#   * Proxy leg: MCH-thigh_proxy.* + MCH-shin_proxy.* -- a copy of the thigh /
#     shin hanging on the limb's parent (hips) with its OWN 2-bone IK to the
#     real ankle (head of ORG-foot) and its own pole, MCH-thigh_proxy_pole.*,
#     fixed to the hips where Rigify puts the IK pole at rest.
#     Crouching / sitting / lifting the leg changes the hip-ankle distance and
#     direction, so the proxy bends exactly like the real leg. Moving the real
#     pole or rotating thigh_ik around Y only spins the knee around the
#     hip-ankle line - the proxy ignores that, its plane comes from the fixed
#     pole. Tweaks never touch ORG bones, so they never reach the proxy either.
#
#   * MCH-thigh_notwist.* -- child of the proxy thigh, placed exactly like
#     DEF-thigh.* (thigh head, 1/segments of the thigh length).
#
#   * thigh_extra_tweak.* -- tweak control on the hip, child of that MCH bone.
#     Untouched it changes nothing; moved / rotated / scaled it adjusts
#     DEF-thigh.* (the shorts) by hand on top of the automatic motion.
#
#   * DEF-thigh.* (the first thigh segment, e.g. the shorts) copies the extra
#     tweak instead of the hip / mid-thigh tweaks: no twist, no pole, no
#     regular tweak influence, but it bends with the hip when crouching.
#
#   * DEF-thigh.*.001 is disconnected from DEF-thigh.*, so the mid-thigh tweak
#     keeps moving it freely; its B-Bone start handle points at DEF-thigh.* so
#     the bend across the seam stays smooth. DEF-thigh.* itself gets no end
#     handle, so nothing from .001 can leak back into it.
#
#   * DEF-foot.* copies ORG-foot.* instead of foot_tweak.* and is
#     disconnected from the shin: the ankle tweak still pulls the end of the
#     shin, but neither its rotation nor its location reaches the foot.
#     It does not stretch to the toe either, so moving the toe leaves the
#     foot alone.

import importlib

import bpy

from . import super_limb_col as base


def _rigify_module(path):
    """Import a rigify submodule regardless of how Rigify is installed."""
    for prefix in ("rigify", "bl_ext.core.rigify", "bl_ext.blender_org.rigify"):
        try:
            return importlib.import_module(prefix + path)
        except ImportError:
            continue
    raise ImportError("Rigify is not enabled / could not be imported")


SubstitutionRig = _rigify_module(".base_generate").SubstitutionRig
BaseLimbRig = _rigify_module(".rigs.limbs.limb_rigs").BaseLimbRig
make_derived_name = _rigify_module(".utils.naming").make_derived_name
align_bone_roll = _rigify_module(".utils.bones").align_bone_roll
stage = _rigify_module(".base_rig").stage
leg = _rigify_module(".rigs.limbs.leg")

ControlLayersOption = _rigify_module(".utils.layers").ControlLayersOption
create_sphere_widget = _rigify_module(".utils.widgets_basic").create_sphere_widget

LOG = "[limb_stepler]"


def _hex_to_linear(hex_str):
    hex_str = hex_str.lstrip('#')
    rgb = (int(hex_str[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb)


# ---------------------------------------------------------------------------
# Leg with a twist-free upper thigh
# ---------------------------------------------------------------------------

class LegStepler(base.LegWithColor):
    """super_limb_col leg + DEF-thigh driven by a twist-free MCH bone."""

    def initialize(self):
        super().initialize()
        self.proxy_thigh = ''
        self.proxy_shin = ''
        self.proxy_pole = ''
        self.thigh_notwist = ''
        self.thigh_extra_tweak = ''

    # -------------------------------------------------- proxy leg

    @stage.generate_bones
    def make_proxy_leg(self):
        orgs = self.bones.org.main

        # Proxy thigh + shin: a copy of the ORG chain with its own IK.
        name = make_derived_name(orgs[0], 'mch', '_proxy')
        self.proxy_thigh = self.copy_bone(orgs[0], name)
        name = make_derived_name(orgs[1], 'mch', '_proxy')
        self.proxy_shin = self.copy_bone(orgs[1], name)

        # Fixed pole: in front of the knee, exactly where Rigify puts the IK
        # pole control at rest - but it lives on the hips and nobody moves it.
        name = make_derived_name(orgs[0], 'mch', '_proxy_pole')
        self.proxy_pole = self.copy_bone(orgs[0], name)
        pole = self.get_bone(self.proxy_pole)
        pole.head = self.get_bone(orgs[0]).tail + self.elbow_vector
        pole.tail = pole.head - self.elbow_vector / 8
        pole.roll = 0

        # Same placement as DEF-thigh: thigh head, 1/segments of its length.
        name = make_derived_name(orgs[0], 'mch', '_notwist')
        self.thigh_notwist = self.copy_bone(orgs[0], name, scale=1 / self.segments)

        # Extra tweak on the hip: animator's hand-adjust of DEF-thigh on top of
        # the proxy motion. A bit bigger than thigh_tweak so both can be picked.
        name = make_derived_name(orgs[0], 'ctrl', '_extra_tweak')
        self.thigh_extra_tweak = self.copy_bone(orgs[0], name, scale=0.75 / self.segments)

        print(f"{LOG} created {self.proxy_thigh}, {self.proxy_shin}, "
              f"{self.proxy_pole}, {self.thigh_notwist}, {self.thigh_extra_tweak}")

    @stage.parent_bones
    def parent_proxy_leg(self):
        # Proxy chain and its pole hang on the limb's parent (hips): nothing
        # from the real leg chain, its pole or its tweaks reaches them.
        self.set_bone_parent(self.proxy_thigh, self.rig_parent_bone)
        self.set_bone_parent(self.proxy_shin, self.proxy_thigh, use_connect=True)
        self.set_bone_parent(self.proxy_pole, self.rig_parent_bone)
        # The DEF driver rides the proxy thigh, the extra tweak rides that.
        self.set_bone_parent(self.thigh_notwist, self.proxy_thigh)
        self.set_bone_parent(self.thigh_extra_tweak, self.thigh_notwist)

        # Declared after BaseLimbRig in the MRO, so the DEF chain is already
        # parented (and connected) here.
        self._split_thigh_seam()
        self._split_foot()

    @stage.apply_bones
    def split_thigh_seam_final(self):
        # Last edit-mode pass, nothing can re-connect anything after this.
        self._split_thigh_seam()
        self._split_foot()

    def _split_foot(self):
        # A connected bone always has its head pinned to the parent's tail,
        # whatever its constraints say. DEF-shin.*.001 ends on foot_tweak, so
        # a connected DEF-foot would still follow the tweak's location.
        name = make_derived_name(self.bones.org.main[2], 'def')
        foot = self.obj.data.edit_bones.get(name)
        if foot is not None:
            foot.use_connect = False

    def _split_thigh_seam(self):
        deform = self.bones.deform
        if len(deform) < 2:
            return

        edit_bones = self.obj.data.edit_bones
        first = edit_bones.get(deform[0])
        second = edit_bones.get(deform[1])
        if first is None or second is None:
            return

        second.use_connect = False

        # DEF-thigh: no end handle -> nothing from .001 bends or twists it.
        first.bbone_handle_type_end = 'ABSOLUTE'
        first.bbone_custom_handle_end = None

        # DEF-thigh.001: keep a smooth bend across the seam.
        if second.bbone_segments > 1:
            second.bbone_handle_type_start = 'ABSOLUTE'
            second.bbone_custom_handle_start = first

    @stage.rig_bones
    def rig_proxy_leg(self):
        orgs = self.bones.org.main

        # Hip stays on the real hip.
        self.make_constraint(self.proxy_thigh, 'COPY_LOCATION', orgs[0])

        # Reach for the real ankle (head of ORG-foot) with the FIXED pole:
        # knee bend from crouching / sitting is reproduced, the plane the
        # animator picks with the pole / thigh_ik Y rotation is not.
        self.make_constraint(
            self.proxy_shin, 'IK', orgs[2], chain_count=2,
            pole_target=self.obj, pole_subtarget=self.proxy_pole,
            pole_angle=self.pole_angle,
        )

    # -------------------------------------------------- thigh extra tweak

    @stage.configure_bones
    def configure_thigh_extra_tweak(self):
        name = self.thigh_extra_tweak
        self.obj.data.bones[name].use_deform = False
        pbone = self.get_bone(name)
        pbone.rotation_mode = 'ZXY'
        pbone.lock_location = (False, False, False)
        pbone.lock_rotation = (False, False, False)
        pbone.lock_scale = (False, False, False)

        ControlLayersOption.TWEAK.assign_rig(self, [name])

        # Same colors ColorBySideMixin gives the tweak bones.
        pbone.color.palette = 'CUSTOM'
        pbone.color.custom.normal = _hex_to_linear('#C706B5')
        pbone.color.custom.select = _hex_to_linear('#98E5FF')
        pbone.color.custom.active = _hex_to_linear('#C4FFFF')

    @stage.generate_widgets
    def make_thigh_extra_tweak_widget(self):
        create_sphere_widget(self.obj, self.thigh_extra_tweak)

    # -------------------------------------------------- deform chain

    def rig_deform_bone(self, i, deform, entry, next_entry, tweak, next_tweak):
        if i == 0:
            # DEF-thigh follows the extra tweak (riding the twist-free proxy
            # MCH bone), not the regular tweaks.
            self.make_constraint(deform, 'COPY_TRANSFORMS', self.thigh_extra_tweak)

            bone = self.get_bone(deform).bone
            bone.bbone_easein = 0.0
            bone.bbone_easeout = 0.0
            return

        if entry.org == self.bones.org.main[2]:
            # DEF-foot follows ORG-foot only: foot_tweak keeps bending the
            # shin end (DEF-shin.*.001 stretches to it) and the toe controls
            # move the toe, but neither of them touches the foot itself
            # (no Stretch To the toe).
            self.make_constraint(deform, 'COPY_TRANSFORMS', entry.org)
            return

        super().rig_deform_bone(i, deform, entry, next_entry, tweak, next_tweak)


# ---------------------------------------------------------------------------
# Dispatch
# ---------------------------------------------------------------------------

RIGS = {'arm': base.ArmWithHandTweak, 'leg': LegStepler, 'paw': base.PawWithColor}


class Rig(SubstitutionRig):
    def substitute(self):
        return [self.instantiate_rig(RIGS[self.params.limb_type], self.base_bone)]


def add_parameters(params):
    # Same `limb_type` definition as super_limb_col, so the two rig types
    # share the parameter without a redefinition conflict.
    base.add_parameters(params)


def parameters_ui(layout, params):
    r = layout.row()
    r.prop(params, "limb_type")

    RIGS[params.limb_type].parameters_ui(layout, params)


def create_sample(obj):
    """Leg sample (thigh / shin / foot / toe / heel) set to limbs.limb_stepler."""
    bones = leg.create_sample(obj)

    bpy.ops.object.mode_set(mode='OBJECT')
    pbone = obj.pose.bones[bones['thigh.L']]
    pbone.rigify_type = 'limbs.limb_stepler'
    pbone.rigify_parameters.limb_type = 'leg'
    bpy.ops.object.mode_set(mode='EDIT')

    return bones
