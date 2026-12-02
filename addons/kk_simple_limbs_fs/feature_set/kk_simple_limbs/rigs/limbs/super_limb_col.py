# SPDX-FileCopyrightText: 2017-2022 Blender Foundation
#
# SPDX-License-Identifier: GPL-2.0-or-later

import importlib

import bpy


def _rigify_module(path):
    """Import a rigify submodule regardless of how Rigify is installed.

    This file lives in a feature set, not inside the rigify package, so the
    original relative imports (`from ...base_generate import ...`) cannot be
    used here.
    """
    for prefix in ("rigify", "bl_ext.core.rigify", "bl_ext.blender_org.rigify"):
        try:
            return importlib.import_module(prefix + path)
        except ImportError:
            continue
    raise ImportError("Rigify is not enabled / could not be imported")


SubstitutionRig = _rigify_module(".base_generate").SubstitutionRig
BaseLimbRig = _rigify_module(".rigs.limbs.limb_rigs").BaseLimbRig
make_derived_name = _rigify_module(".utils.naming").make_derived_name
ControlLayersOption = _rigify_module(".utils.layers").ControlLayersOption
create_sphere_widget = _rigify_module(".utils.widgets_basic").create_sphere_widget
stage = _rigify_module(".base_rig").stage

arm = _rigify_module(".rigs.limbs.arm")
leg = _rigify_module(".rigs.limbs.leg")
paw = _rigify_module(".rigs.limbs.paw")


LOG = "[super_limb_col]"


# ---------------------------------------------------------------------------
# Shared coloring mixin — works for any limb type
# ---------------------------------------------------------------------------

class ColorBySideMixin:
    """Mixin that colors generated bones by .L / .R suffix."""

    @stage.configure_bones
    def color_bones_by_side(self):
        def _hex_to_linear(hex_str):
            hex_str = hex_str.lstrip('#')
            r, g, b = (int(hex_str[i:i+2], 16) / 255.0 for i in (0, 2, 4))
            def s2l(c):
                return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
            return (s2l(r), s2l(g), s2l(b))

        def _apply_color(rig_obj, bone_name, normal, select, active):
            pb = rig_obj.pose.bones[bone_name]
            pb.color.palette = 'CUSTOM'
            pb.color.custom.normal = normal
            pb.color.custom.select = select
            pb.color.custom.active = active

        # --- exact colors ---
        COLOR_L_NORMAL = _hex_to_linear('#C73F34')
        COLOR_R_NORMAL = _hex_to_linear('#4C46C7')
        COLOR_SELECT   = _hex_to_linear('#98E5FF')   # same for L and R
        COLOR_ACTIVE   = _hex_to_linear('#C4FFFF')   # same for L and R
        COLOR_TWEAK    = _hex_to_linear('#C706B5')
        TWEAK_SELECT   = _hex_to_linear('#98E5FF')
        TWEAK_ACTIVE   = _hex_to_linear('#C4FFFF')

        # --- collect all bone names from nested attrs (str or list of str) ---
        def _flatten(obj):
            names = []
            for v in obj.__dict__.values():
                if isinstance(v, str):
                    names.append(v)
                elif isinstance(v, (list, tuple)):
                    for item in v:
                        if isinstance(item, str):
                            names.append(item)
            return names

        # --- tweak bones ---
        tweak_bones = []
        if hasattr(self.bones, 'ctrl') and hasattr(self.bones.ctrl, 'tweak'):
            tw = self.bones.ctrl.tweak
            if isinstance(tw, (list, tuple)):
                tweak_bones = list(tw)
            elif isinstance(tw, str):
                tweak_bones = [tw]

        # extra hand tweak if present (arm subclass)
        extra = getattr(self, 'extra_hand_tweak', '')
        if extra:
            tweak_bones.append(extra)

        # color tweak bones
        for name in tweak_bones:
            if name in self.obj.pose.bones:
                _apply_color(self.obj, name, COLOR_TWEAK, TWEAK_SELECT, TWEAK_ACTIVE)

        # --- IK / FK / MCH bones ---
        tweak_set = set(tweak_bones)
        all_names = []
        if hasattr(self.bones, 'ctrl'):
            all_names += _flatten(self.bones.ctrl)
        if hasattr(self.bones, 'mch'):
            all_names += _flatten(self.bones.mch)

        for name in all_names:
            if name in tweak_set or name not in self.obj.pose.bones:
                continue
            if name.endswith('.L'):
                _apply_color(self.obj, name, COLOR_L_NORMAL, COLOR_SELECT, COLOR_ACTIVE)
            elif name.endswith('.R'):
                _apply_color(self.obj, name, COLOR_R_NORMAL, COLOR_SELECT, COLOR_ACTIVE)


# ---------------------------------------------------------------------------
# Extended Arm rig
#
#   * simplified, non-twisting deform chain (from arm_presset.blend):
#     a tweak sitting on a joint follows the bone that ENDS there, so rotating
#     the elbow no longer drags DEF-upper_arm.02 / pre-twists DEF-forearm.01.
#     Rigify's own mid-segment tweak blending is kept, so a twist still
#     spreads smoothly along each bone instead of stepping between segments.
#
#   * hand_extra_tweak.* — free tweak parented to ORG-hand, DRIVING DEF-hand
#     through COPY_TRANSFORMS. Rotating the hand moves DEF-hand only; the
#     forearm deform bones stay put.
#
#   * every bone of the limb is disconnected from its parent, so parts can be
#     pulled apart — toy rigging.
#
#   * Hand_switch<side> — added by the rigify_color_lr post-gen addon, onto
#     the IK/FK slider bone. Not created here.
#
# The IK/FK switch panel is NOT built here: it lives in the post-generation
# addon (rigify_color_lr), which builds one for every limb of the character.
# Having both would create two sets of bones with the same names and two sets
# of drivers on custom_shape_scale_xyz.
# ---------------------------------------------------------------------------

class ArmWithHandTweak(ColorBySideMixin, arm.Rig):
    """arm.Rig + non-twisting deform chain + extra tweak driving DEF-hand."""

    def initialize(self):
        super().initialize()
        self.extra_hand_tweak = ''

    # -------------------------------------------------- extra hand tweak

    @stage.generate_bones
    def make_extra_hand_tweak(self):
        org = self.bones.org.main[2]
        base = make_derived_name(org, 'ctrl', '_extra_tweak')
        self.extra_hand_tweak = self.copy_bone(org, base, scale=0.4)
        print(f"{LOG} created {self.extra_hand_tweak}")

    @stage.parent_bones
    def parent_extra_hand_tweak(self):
        # Child of ORG-hand, i.e. of the bone that blends between the FK and
        # IK hand controls.
        #
        # It canNOT hang off the wrist tweak any more: that tweak now lives in
        # forearm space (see parent_tweak_mch_bone), so the hand would stop
        # following its own control. Going through ORG-hand keeps the hand
        # fully steerable while the forearm stays untwisted.
        self.set_bone_parent(self.extra_hand_tweak, self.bones.org.main[-1])

        # This method is declared in ArmWithHandTweak, i.e. after BaseLimbRig
        # in the MRO, so it runs after parent_deform_chain has connected the
        # DEF chain — safe place to break it apart again.
        self._disconnect_all('parent_bones')

    @stage.apply_bones
    def disconnect_limb(self):
        # Last edit-mode pass, nothing can re-connect anything after this.
        self._disconnect_all('apply_bones')

    def _disconnect_all(self, where):
        edit_bones = self.obj.data.edit_bones

        count = 0
        for name in self.bones.flatten():
            if not name:
                continue
            bone = edit_bones.get(name)
            if bone is not None and bone.use_connect:
                bone.use_connect = False
                count += 1

        extra = edit_bones.get(self.extra_hand_tweak)
        if extra is not None:
            extra.use_connect = False

        self._restore_bbone_handles(edit_bones)

        def_hand = edit_bones.get(self.bones.deform[-1])
        state = def_hand.use_connect if def_hand is not None else 'missing'
        print(f"{LOG} {where}: disconnected {count}, "
              f"{self.bones.deform[-1]}.use_connect = {state}")

    def _restore_bbone_handles(self, edit_bones):
        """Give the DEF chain explicit B-Bone handles again.

        Rigify builds the deform chain out of B-Bones (segments = the "B-Bone
        Segments" rig parameter) and parents it with use_connect=True. Their
        handles are set to AUTO, and AUTO only finds a handle through a
        CONNECTED parent or child - that curve is what carries a twist
        smoothly from one deform bone into the next.

        Disconnecting the chain for toy rigging silently kills that: every DEF
        bone becomes a rigid stick, so a twist steps abruptly at the seam
        between DEF-upper_arm.L and DEF-upper_arm.L.001 and the mesh shears
        there. Pointing the handles at the neighbours by hand restores exactly
        what AUTO used to find.
        """
        chain = [edit_bones.get(name) for name in self.bones.deform]

        def usable(index):
            """A neighbour is only a valid handle if it is a B-Bone too.

            DEF-hand has a single segment and, unlike the rest of the chain, it
            follows the hand control rather than the forearm. Handing it to
            DEF-forearm.02 as an end handle would pipe hand rotation straight
            back into the forearm - the exact twist the tweak parenting above
            goes out of its way to cut.
            """
            if index < 0 or index >= len(chain):
                return None
            neighbour = chain[index]
            if neighbour is None or neighbour.bbone_segments <= 1:
                return None
            return neighbour

        fixed = 0
        for i, bone in enumerate(chain):
            if bone is None or bone.bbone_segments <= 1:
                continue

            previous = usable(i - 1)
            following = usable(i + 1)

            # No neighbour means no handle at all: ABSOLUTE with an empty slot
            # isolates that end instead of letting AUTO pick something up.
            bone.bbone_handle_type_start = 'ABSOLUTE'
            bone.bbone_custom_handle_start = previous

            bone.bbone_handle_type_end = 'ABSOLUTE'
            bone.bbone_custom_handle_end = following

            fixed += 1

        if fixed:
            print(f"{LOG} restored B-Bone handles on {fixed} deform bones")

    @stage.configure_bones
    def configure_extra_hand_tweak(self):
        self.obj.data.bones[self.extra_hand_tweak].use_deform = False
        self.get_bone(self.extra_hand_tweak).rotation_mode = 'ZXY'

        ControlLayersOption.TWEAK.assign_rig(self, [self.extra_hand_tweak])

        # Connected bones have Location greyed out; unlock the controls now
        # that nothing is connected any more.
        for name in list(self.bones.ctrl.fk) + list(self.bones.ctrl.tweak):
            bone = self.get_bone(name)
            if bone is not None:
                bone.lock_location = (False, False, False)

        for name in self.bones.ctrl.tweak:
            bone = self.get_bone(name)
            if bone is not None:
                bone.lock_rotation = (False, False, False)
                bone.lock_scale = (False, False, False)

    @stage.generate_widgets
    def make_extra_hand_tweak_widget(self):
        create_sphere_widget(self.obj, self.extra_hand_tweak)

    # Hand_switch<side> is NOT created here.
    #
    # It lives on <base>_ikfk_switch<side>, and that bone is built by the
    # post-generation addon (rigify_color_lr), well after this rig type has
    # finished - there is nothing here to hang the property on yet.

    # -------------------------------------------------- non-twisting tweaks

    def parent_tweak_mch_bone(self, i, mch, entry):
        if i == 0:
            # stock: hangs off the rig parent, constrained to the ORG head,
            # so the shoulder never twists it
            self.set_bone_parent(mch, self.rig_parent_bone, inherit_scale='FIX_SHEAR')
        elif entry.seg_idx == 0 or entry.seg_idx is None:
            # A tweak sitting on a joint follows the bone that ENDS there:
            #   elbow tweak -> ORG-upper_arm   (no forearm twist)
            #   wrist tweak -> ORG-forearm     (no hand twist)
            #
            # The wrist tweak is what the mid-forearm tweak blends towards, so
            # leaving it on ORG-hand is exactly how hand rotation used to leak
            # into DEF-forearm.01 / .02.
            self.set_bone_parent(mch, self.bones.org.main[entry.org_idx - 1])
        else:
            # mid-segment tweak stays on its own bone
            self.set_bone_parent(mch, entry.org)

    # Rigid segment twist
    #
    # The FIRST tweak of the limb is a special case in stock Rigify: instead of
    # riding its ORG bone it hangs off the rig parent and gets COPY_LOCATION +
    # DAMPED_TRACK. It follows the shoulder and AIMS along the arm, but it
    # deliberately picks up no roll - so a twist of the upper arm reaches it as
    # exactly zero.
    #
    # Every other tweak of that bone does get the twist, so DEF-upper_arm.L
    # sits at 0% twist while DEF-upper_arm.L.001 sits at full, and the mesh
    # shears along the seam between them. Stock hides this because its deform
    # bones are B-Bones that curve the twist across the gap; on a toy rig with
    # everything disconnected there is nothing left to smooth it.
    #
    # Since the whole point here is rigid, plastic-toy segments, the shoulder
    # tweak simply takes the full ORG transform. Every tweak of the bone then
    # carries the same twist, the deform bones agree, and the seam disappears.
    #
    # Set RIGID_SEGMENT_TWIST = False to get the stock no-twist shoulder back.

    RIGID_SEGMENT_TWIST = True

    def rig_tweak_mch_bone(self, i, tweak, entry):
        if i == 0 and self.RIGID_SEGMENT_TWIST:
            # full transform, twist included - COPY_TRANSFORMS first, because
            # it would otherwise wipe the scale that COPY_SCALE sets up
            self.make_constraint(tweak, 'COPY_TRANSFORMS', entry.org)

            if entry.seg_idx is not None:
                self.make_constraint(tweak, 'COPY_SCALE', self.bones.mch.follow,
                                     use_make_uniform=True)
            return

        super().rig_tweak_mch_bone(i, tweak, entry)

    # apply_tweak_mch_bone is NOT overridden.
    #
    # Stock Rigify blends every mid-segment tweak between the tweak at the
    # start of its ORG bone and the tweak at the end of it (COPY_TRANSFORMS
    # twice + DAMPED_TRACK, factor = seg_idx / segments). That blend is what
    # spreads a twist smoothly along the limb - without it the first segment
    # gets no twist at all while the second gets all of it, and the mesh
    # pinches where the two DEF bones meet.
    #
    # The blend was never the source of the elbow bleed: it only ever mixes
    # the two tweaks of the SAME ORG bone. The bleed came from the parenting
    # above, where stock hangs a joint tweak off the bone that STARTS there.
    # With that fixed, the blend is safe to keep, so the roll baking is left
    # alone and the twist distributes the way it should.

    # -------------------------------------------------- deform chain

    def rig_deform_bone(self, i, deform, entry, next_entry, tweak, next_tweak):
        # DEF-hand is bound to the extra tweak instead, see below
        if entry.seg_idx is None:
            return

        super().rig_deform_bone(i, deform, entry, next_entry, tweak, next_tweak)

    @stage.rig_bones
    def rig_extra_hand_tweak(self):
        self._bind_def_hand()

    @stage.finalize
    def finalize_extra_hand_tweak(self):
        self._bind_def_hand()

    def _bind_def_hand(self):
        def_hand = self.bones.deform[-1]
        pose_bone = self.obj.pose.bones[def_hand]

        for con in list(pose_bone.constraints):
            if getattr(con, 'subtarget', '') != self.extra_hand_tweak:
                pose_bone.constraints.remove(con)

        for con in pose_bone.constraints:
            if con.type == 'COPY_TRANSFORMS':
                return

        con = pose_bone.constraints.new('COPY_TRANSFORMS')
        con.name = 'Copy Transforms'
        con.target = self.obj
        con.subtarget = self.extra_hand_tweak

        print(f"{LOG} {def_hand} <- COPY_TRANSFORMS <- {self.extra_hand_tweak}")


# ---------------------------------------------------------------------------
# Extended Leg rig — coloring + extra foot tweak
#
#   * foot_extra_tweak.* — free tweak parented to ORG-foot, DRIVING DEF-foot
#     through COPY_TRANSFORMS, same idea as hand_extra_tweak on the arm.
#     Rotating it moves DEF-foot only; shin and toe deform bones stay put.
#
# The bone name is stored in `extra_hand_tweak` on purpose: ColorBySideMixin
# looks that attribute up to give the extra tweak the tweak color.
# ---------------------------------------------------------------------------

class LegWithColor(ColorBySideMixin, leg.Rig):
    """leg.Rig + bone coloring by side + extra tweak driving DEF-foot."""

    def initialize(self):
        super().initialize()
        self.extra_hand_tweak = ''

    def _def_foot(self):
        """DEF bone of ORG-foot (org index 2), found via the segment table."""
        for i, entry in enumerate(self.segment_table_full):
            if entry.org_idx == 2:
                return self.bones.deform[i]
        return None

    # -------------------------------------------------- extra foot tweak

    @stage.generate_bones
    def make_extra_foot_tweak(self):
        org = self.bones.org.main[2]
        base = make_derived_name(org, 'ctrl', '_extra_tweak')
        self.extra_hand_tweak = self.copy_bone(org, base, scale=0.4)
        print(f"{LOG} created {self.extra_hand_tweak}")

    @stage.parent_bones
    def parent_extra_foot_tweak(self):
        # Child of ORG-foot, i.e. of the bone blending the FK and IK foot.
        self.set_bone_parent(self.extra_hand_tweak, self.bones.org.main[2])

        # Declared after BaseLimbRig in the MRO, so the DEF chain is already
        # parented (and connected) here.
        self._disconnect_after_def_foot()

    @stage.apply_bones
    def disconnect_after_def_foot(self):
        # Last edit-mode pass, nothing can re-connect anything after this.
        self._disconnect_after_def_foot()

    def _disconnect_after_def_foot(self):
        """DEF-foot is driven by the extra tweak only - isolate it.

        DEF-toe must not ride the tail of DEF-foot.

        It is connected to DEF-foot by stock Rigify, so its head would slide
        along with the extra foot tweak while its rotation still comes from
        ORG-toe - the toe would shear. Disconnected, it follows ORG-toe only.
        """
        def_foot = self._def_foot()
        edit_bones = self.obj.data.edit_bones
        for name in self.bones.deform:
            bone = edit_bones.get(name)
            if bone is not None and bone.parent is not None \
                    and bone.parent.name == def_foot and bone.use_connect:
                bone.use_connect = False

        # DEF-foot itself must not hang on the shin either:
        #   * connected, its head is pinned to the shin tail, so moving the
        #     extra tweak would not move the foot;
        #   * the last shin B-Bone uses a CONNECTED child as its AUTO end
        #     handle, so rotating the extra tweak would bend the shin.
        # Cut both, like DEF-hand on the arm.
        foot = edit_bones.get(def_foot)
        if foot is None:
            return

        foot.use_connect = False

        index = self.bones.deform.index(def_foot)
        if index > 0:
            shin = edit_bones.get(self.bones.deform[index - 1])
            if shin is not None and shin.bbone_segments > 1:
                shin.bbone_handle_type_end = 'ABSOLUTE'
                shin.bbone_custom_handle_end = None

    @stage.configure_bones
    def configure_extra_foot_tweak(self):
        self.obj.data.bones[self.extra_hand_tweak].use_deform = False
        self.get_bone(self.extra_hand_tweak).rotation_mode = 'ZXY'

        ControlLayersOption.TWEAK.assign_rig(self, [self.extra_hand_tweak])

    @stage.generate_widgets
    def make_extra_foot_tweak_widget(self):
        create_sphere_widget(self.obj, self.extra_hand_tweak)

    # -------------------------------------------------- deform chain

    def rig_deform_bone(self, i, deform, entry, next_entry, tweak, next_tweak):
        # DEF-foot is bound to the extra tweak instead, see below
        if entry.org_idx == 2:
            return

        super().rig_deform_bone(i, deform, entry, next_entry, tweak, next_tweak)

    @stage.rig_bones
    def rig_extra_foot_tweak(self):
        self._bind_def_foot()

    @stage.finalize
    def finalize_extra_foot_tweak(self):
        self._bind_def_foot()

    def _bind_def_foot(self):
        def_foot = self._def_foot()
        if def_foot is None:
            return

        pose_bone = self.obj.pose.bones[def_foot]

        for con in list(pose_bone.constraints):
            if getattr(con, 'subtarget', '') != self.extra_hand_tweak:
                pose_bone.constraints.remove(con)

        for con in pose_bone.constraints:
            if con.type == 'COPY_TRANSFORMS':
                return

        con = pose_bone.constraints.new('COPY_TRANSFORMS')
        con.name = 'Copy Transforms'
        con.target = self.obj
        con.subtarget = self.extra_hand_tweak

        print(f"{LOG} {def_foot} <- COPY_TRANSFORMS <- {self.extra_hand_tweak}")


# ---------------------------------------------------------------------------
# Extended Paw rig — just coloring
# ---------------------------------------------------------------------------

class PawWithColor(ColorBySideMixin, paw.Rig):
    """paw.Rig + bone coloring by side."""
    pass


# ---------------------------------------------------------------------------
# Dispatch
# ---------------------------------------------------------------------------

RIGS = {'arm': ArmWithHandTweak, 'leg': LegWithColor, 'paw': PawWithColor}


class Rig(SubstitutionRig):
    def substitute(self):
        return [self.instantiate_rig(RIGS[self.params.limb_type], self.base_bone)]


def add_parameters(params):
    items = [
        ('arm', 'Arm', ''),
        ('leg', 'Leg', ''),
        ('paw', 'Paw', '')
    ]

    params.limb_type = bpy.props.EnumProperty(
        items=items,
        name="Limb Type",
        default='arm'
    )

    BaseLimbRig.add_parameters(params)


def parameters_ui(layout, params):
    r = layout.row()
    r.prop(params, "limb_type")

    RIGS[params.limb_type].parameters_ui(layout, params)


def create_sample(obj):
    arm.create_sample(obj, limb=True)
