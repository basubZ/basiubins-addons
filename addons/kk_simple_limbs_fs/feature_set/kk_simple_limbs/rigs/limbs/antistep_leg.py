# SPDX-License-Identifier: GPL-2.0-or-later
#
# limbs.antistep_leg -- one-bone stretchy leg + Rigify foot / toe / roll  (KK)
#
# Metarig (layer "sample" of antistep_leg.blend):
#     leg.L   hip -> ankle, one bone
#     boot.ring.L  child of leg, not connected (any extra child of leg)
#     foot.L  ankle -> ball, child of leg
#     toe.L   ball -> tip, connected to foot
#     heel.L  across the back of the heel (roll / rock pivots), child of foot,
#             not connected (same as heel.02 in the default Rigify leg)
#
# What is generated (layer "Bones" of the reference file):
#   * MCH-leg_hip   -- the hip end of the leg (leg.001 in the file). No parent,
#                      Armature constraint: the leg's parent (IK) / leg_fk (FK).
#   * ORG/DEF-leg   -- hangs on MCH-leg_hip, Stretch To MCH-leg_ankle
#                      (rubber leg, same as "leg" in the file).
#   * MCH-leg_ankle -- the point the leg stretches to (leg.002 in the file).
#                      No parent, Armature: IK foot roll output / leg_fk.
#   * foot_ik       -- IK foot control (foot_control in the file), on
#                      MCH-foot_ik_parent: Armature root / leg_fk,
#                      weight = IK_follow (the leg.003 target with weight 0
#                      in the file).
#   * boot.ring     -- (and any other child of leg except the foot) plain
#                      control on leg_fk (leg.003 in the file), ORG/DEF copy it.
#                      A sibling boot.ring (own rig type, next to the leg)
#                      hangs on leg_hip_ik.
#   * foot_heel_ik  -- roll control, exactly the Rigify leg mechanism:
#                      rotate X = roll on heel / ball, rotate Y = rock on the
#                      sides of the heel (MCH-heel_rock1/2, roll1/2 chain).
#   * toe_ik        -- IK toe, stays on the ground when rolling on the ball.
#   * leg_fk / foot_fk / toe_fk -- FK chain; scale Y of leg_fk stretches the leg.
#   * MCH-foot_switch / MCH-toe_switch -- Armature IK / FK, ORG copies them.
#   * leg_hip_ik    -- also holds the IK_FK (0 = IK, 1 = FK), IK_follow,
#                      IK_twist and IK_parent (0 = Root, 1 = Torso) properties,
#                      shown in the Rig UI when any leg control is selected,
#                      with Rigify's Switch Parent (keep transform) operator.
#   * Tweaks        -- leg_tweak (hip), foot_tweak (ankle), foot_tweak.001
#                      (middle of the foot), toe_tweak (ball), toe_tweak.001
#                      (toe tip). DEF chain: DEF-leg, DEF-foot, DEF-foot.001,
#                      DEF-toe, each copies its tweak and stretches to the next.
#   * leg_hip_ik     -- top of the IK chain at the hip. Rides on
#                      MCH-leg_hip_ik_parent (Armature: root or torso / leg_fk).
#   * MCH-leg_ik_twist -- child of leg_hip_ik, parent of leg_tweak, boot.ring
#                      MCH-leg_hip follows it in IK.
#                      Locked Track (Y locked) to
#                      MCH-leg_ik_twist_target on foot_ik: in IK the hip,
#                      boot.ring and hip tweak turn with the foot around the
#                      leg axis. IK_twist slider (leg_hip_ik) = influence.
#   * Rig UI buttons FK->IK / IK->FK snap the controls and flip IK_FK.

import importlib
import math

import bpy
from mathutils import Matrix, Vector


def _rigify_module(path):
    """Import a rigify submodule regardless of how Rigify is installed."""
    for prefix in ("rigify", "bl_ext.core.rigify", "bl_ext.blender_org.rigify"):
        try:
            return importlib.import_module(prefix + path)
        except ImportError:
            continue
    raise ImportError("Rigify is not enabled / could not be imported")


BaseRig = _rigify_module(".base_rig").BaseRig
stage = _rigify_module(".base_rig").stage
_naming = _rigify_module(".utils.naming")
make_derived_name = _naming.make_derived_name
strip_org = _naming.strip_org
_bones = _rigify_module(".utils.bones")
put_bone = _bones.put_bone
BoneDict = getattr(_bones, "BoneDict", None) or _bones.BaseBoneDict
_misc = _rigify_module(".utils.misc")
matrix_from_axis_roll = _misc.matrix_from_axis_roll
matrix_from_axis_pair = _misc.matrix_from_axis_pair
ControlLayersOption = _rigify_module(".utils.layers").ControlLayersOption
_wbasic = _rigify_module(".utils.widgets_basic")
_wrigs = _rigify_module(".rigs.widgets")
adjust_widget_transform_mesh = _rigify_module(".utils.widgets").adjust_widget_transform_mesh
_anim = _rigify_module(".utils.animation")
_switch = _rigify_module(".utils.switch_parent")
ROOT_NAME = getattr(_naming, "ROOT_NAME", "root")

DEG_360 = math.pi * 2
HEEL_EULER = 'ZXY'
TWEAK_EULER = 'ZXY'

# FK<->IK snap: Rigify generic snap + flip the IK_FK switch afterwards.
SCRIPT_REGISTER_OP_ANTISTEP_SNAP = ['POSE_OT_antistep_leg_snap']

SCRIPT_UTILITIES_OP_ANTISTEP_SNAP = ['''
###########################
## Antistep leg FK/IK snap ##
###########################

class POSE_OT_antistep_leg_snap(RigifyGenericSnapBase, RigifySingleUpdateMixin, bpy.types.Operator):
    bl_idname = "pose.antistep_leg_snap_" + rig_id
    bl_label = "Snap FK/IK"
    bl_description = "Snap the leg and switch IK/FK on the current frame"

    prop_bone:  StringProperty(name="Property Bone")
    prop_id:    StringProperty(name="Property")
    prop_value: bpy.props.FloatProperty(name="Value")
    reset_bones: StringProperty(name="Reset Bones", default="[]")

    @classmethod
    def description(cls, context, props):
        return "Snap " + props.tooltip + " on the current frame and switch"

    def apply_frame_state(self, context, obj, matrices):
        for name in json.loads(self.reset_bones):
            bone = obj.pose.bones[name]
            bone.location = (0, 0, 0)
            bone.rotation_euler = (0, 0, 0)
            bone.rotation_quaternion = (1, 0, 0, 0)
            bone.scale = (1, 1, 1)
            if self.keyflags is not None:
                keyframe_transform_properties(obj, name, self.keyflags)
        context.view_layer.update()
        super().apply_frame_state(context, obj, matrices)
        set_custom_property_value(obj, self.prop_bone, self.prop_id, self.prop_value,
                                  keyflags=self.keyflags_switch)
''']


class Rig(BaseRig):
    """One-bone stretchy leg with Rigify foot roll and Armature-constraint IK/FK."""

    def find_org_bones(self, pose_bone):
        bones = self.obj.data.bones
        leg = bones[pose_bone.name]
        foot = toe = heel = None

        extra = []
        for child in sorted(leg.children, key=lambda b: b.name):
            if not self.is_own(child):
                continue
            if foot is None and any(c.use_connect for c in child.children):
                foot = child.name
            else:
                extra.append(child.name)
        if foot is None:
            self.raise_error("Foot bone not found: the leg bone needs a child (foot) with a connected toe.")

        for child in bones[foot].children:
            if not self.is_own(child):
                continue
            if child.use_connect and toe is None:
                toe = child.name
            elif not child.use_connect and not child.children and heel is None:
                heel = child.name
        if toe is None:
            self.raise_error("Toe bone not found: needs a child of the foot connected to it.")
        if heel is None:
            self.raise_error("Heel bone not found: needs a child of the foot, not connected, no children.")

        # Sibling rings: bones next to the leg (same parent, same side) with
        # their own rig type and 'boot.ring' in the name. Their control
        # hangs on the IK hip control (leg_hip_ik).
        self.fk_follow_orgs = []
        side = leg.name[leg.name.rfind('.'):] if '.' in leg.name else ''
        if leg.parent:
            for sib in sorted(leg.parent.children, key=lambda b: b.name):
                if sib.name == leg.name or 'boot.ring' not in sib.name:
                    continue
                if side and not sib.name.endswith(side):
                    continue
                if self.is_own(sib):
                    continue          # an untyped child would be a plain ORG bone
                self.fk_follow_orgs.append(sib.name)

        # extra: other children of the leg (boot.ring) -- controls on leg_fk
        return BoneDict(main=[leg.name, foot, toe], heel=heel, extra=extra)

    def is_own(self, bone):
        # A child with its own rig type belongs to another rig.
        return not self.obj.pose.bones[bone.name].rigify_type

    # --------------------------------------------------------------- helpers

    def org(self, i):
        return self.bones.org.main[i]

    def ankle_pos(self):
        return self.get_bone(self.org(1)).head.copy()

    def prepare_bones(self):
        self.rig_parent_bone = self.get_bone_parent(self.org(0))

        foot = self.get_bone(self.org(1))
        y = foot.vector.copy()
        y.z = 0
        if y.length < 1e-6:
            y = Vector((0, -1, 0))
        # Same convention as the Rigify leg: IK Y points from the toe back.
        ik_y = -y.normalized()
        foot_x = ik_y.cross(Vector((0, 0, 1)))
        self.ik_matrix = matrix_from_axis_roll(ik_y, 0)
        self.roll_matrix = matrix_from_axis_pair(ik_y, foot_x, 'x')

        # IK twist: a bone along the leg whose Z axis points where the toe
        # points (projected across the leg). Locked Track to a point in front
        # of the IK foot turns the top of the leg with the foot around the leg
        # axis only; location and swing still come from the leg parent.
        leg = self.get_bone(self.org(0))
        leg_y = leg.vector.normalized()
        fwd = -ik_y
        fwd_proj = fwd - leg_y * fwd.dot(leg_y)
        if fwd_proj.length < 1e-6:
            fwd_proj = leg.z_axis.copy()
        self.twist_matrix = matrix_from_axis_pair(leg_y, fwd_proj.normalized(), 'z')
        # Far in front of the ankle, so moving the foot sideways barely twists.
        self.twist_target_pos = leg.tail + fwd * (leg.length * 5.0)

    def prop_bone(self):
        # The IK hip control holds every leg property (no separate leg_parent).
        return self.bones.ctrl.hip_ik

    def switch_parent(self):
        return self.rig_parent_bone or ROOT_NAME

    # --------------------------------------------------------------- bones

    @stage.generate_bones
    def make_controls(self):
        leg, foot, toe = self.bones.org.main
        heel = self.bones.org.heel
        ctrl = self.bones.ctrl
        mch = self.bones.mch

        # FK chain
        ctrl.fk = [
            self.copy_bone(leg, make_derived_name(leg, 'ctrl', '_fk')),
            self.copy_bone(foot, make_derived_name(foot, 'ctrl', '_fk')),
            self.copy_bone(toe, make_derived_name(toe, 'ctrl', '_fk')),
        ]

        # IK foot + its parent switch
        ctrl.ik = self.copy_bone(foot, make_derived_name(foot, 'ctrl', '_ik'))
        put_bone(self.obj, ctrl.ik, None, matrix=self.ik_matrix)
        mch.ik_parent = self.copy_bone(foot, make_derived_name(foot, 'mch', '_ik_parent'), scale=0.25)
        put_bone(self.obj, mch.ik_parent, None, matrix=self.ik_matrix, scale=0.25)

        # Heel roll control
        ctrl.heel = self.copy_bone(foot, make_derived_name(foot, 'ctrl', '_heel_ik'))
        put_bone(self.obj, ctrl.heel, None, matrix=self.roll_matrix, scale=0.5)

        # IK toe
        ctrl.ik_toe = self.copy_bone(toe, make_derived_name(toe, 'ctrl', '_ik'))

        # Roll chain (Rigify leg): rock2 -> rock1 -> roll2 -> roll1 -> result
        heel_bone = self.get_bone(heel)
        heel_mid = (heel_bone.head + heel_bone.tail) / 2
        result = self.copy_bone(foot, make_derived_name(foot, 'mch', '_roll'), scale=0.25)
        roll1 = self.copy_bone(toe, make_derived_name(heel, 'mch', '_roll1'), scale=0.3)
        roll2 = self.copy_bone(toe, make_derived_name(heel, 'mch', '_roll2'), scale=0.3)
        rock1 = self.copy_bone(heel, make_derived_name(heel, 'mch', '_rock1'))
        rock2 = self.copy_bone(heel, make_derived_name(heel, 'mch', '_rock2'))
        put_bone(self.obj, roll1, None, matrix=self.roll_matrix)
        put_bone(self.obj, roll2, heel_mid, matrix=self.roll_matrix)
        put_bone(self.obj, rock1, heel_bone.tail, matrix=self.roll_matrix, scale=0.5)
        put_bone(self.obj, rock2, heel_bone.head, matrix=self.roll_matrix, scale=0.5)
        mch.heel = [rock2, rock1, roll2, roll1, result]

        # Tweaks: hip, ankle, middle of the foot, ball, toe tip
        foot_b = self.get_bone(foot)
        toe_b = self.get_bone(toe)
        foot_mid = (foot_b.head + foot_b.tail) / 2
        t_hip = self.copy_bone(leg, make_derived_name(leg, 'ctrl', '_tweak'), scale=0.25)
        t_ankle = self.copy_bone(foot, make_derived_name(foot, 'ctrl', '_tweak'), scale=0.25)
        t_mid = self.copy_bone(foot, make_derived_name(foot, 'ctrl', '_tweak'), scale=0.25)
        put_bone(self.obj, t_mid, foot_mid)
        t_ball = self.copy_bone(toe, make_derived_name(toe, 'ctrl', '_tweak'), scale=0.25)
        t_tip = self.copy_bone(toe, make_derived_name(toe, 'ctrl', '_tweak'), scale=0.25)
        put_bone(self.obj, t_tip, toe_b.tail.copy())
        ctrl.tweak = [t_hip, t_ankle, t_mid, t_ball, t_tip]

        # Extra bones of the leg (boot.ring): plain controls riding on leg_fk
        ctrl.extra = [self.copy_bone(org, strip_org(org)) for org in self.bones.org.extra]

        # Snap helpers
        mch.fk_snap = self.copy_bone(leg, make_derived_name(leg, 'mch', '_fk_snap'), scale=0.25)
        mch.ik_snap = self.copy_bone(ctrl.ik, make_derived_name(foot, 'mch', '_ik_snap'), scale=0.25)

        # Armature-constraint switches (no parents)
        mch.hip = self.copy_bone(leg, make_derived_name(leg, 'mch', '_hip'), scale=0.25)
        # leg_fk without its scale: the hip takes only rotation / location
        # from FK, the scale of leg_fk only moves the ankle (= stretch).
        mch.fk_noscale = self.copy_bone(leg, make_derived_name(leg, 'mch', '_fk_noscale'), scale=0.25)
        mch.ankle = self.copy_bone(foot, make_derived_name(leg, 'mch', '_ankle'), scale=0.25)
        mch.foot_switch = self.copy_bone(foot, make_derived_name(foot, 'mch', '_switch'))
        mch.toe_switch = self.copy_bone(toe, make_derived_name(toe, 'mch', '_switch'))

        # IK twist of the leg top (hip, rings, hip tweak) from the IK foot
        mch.twist = self.copy_bone(leg, make_derived_name(leg, 'mch', '_ik_twist'), scale=0.3)
        put_bone(self.obj, mch.twist, None, matrix=self.twist_matrix)
        mch.twist_target = self.copy_bone(foot, make_derived_name(leg, 'mch', '_ik_twist_target'), scale=0.25)
        put_bone(self.obj, mch.twist_target, self.twist_target_pos)

        # IK hip control: parent of the hip tweak and the sibling rings
        # (boot.ring), the top of the IK chain. Rides on MCH-leg_hip_ik_parent:
        # root + IK twist in IK, the FK leg in FK.
        ctrl.hip_ik = self.copy_bone(leg, make_derived_name(leg, 'ctrl', '_hip_ik'), scale=0.4)
        mch.hip_ik_parent = self.copy_bone(leg, make_derived_name(leg, 'mch', '_hip_ik_parent'), scale=0.25)

    @stage.generate_bones
    def make_deform(self):
        leg, foot, toe = self.bones.org.main
        foot_b = self.get_bone(foot)
        mid = (foot_b.head + foot_b.tail) / 2
        d_leg = self.copy_bone(leg, make_derived_name(leg, 'def'), bbone=True)
        d_foot1 = self.copy_bone(foot, make_derived_name(foot, 'def'), bbone=True)
        d_foot2 = self.copy_bone(foot, make_derived_name(foot, 'def'), bbone=True)
        self.get_bone(d_foot1).tail = mid
        self.get_bone(d_foot2).head = mid
        d_toe = self.copy_bone(toe, make_derived_name(toe, 'def'), bbone=True)
        # deform follows the tweaks: hip->ankle, ankle->mid, mid->ball, ball->tip
        self.bones.deform = [d_leg, d_foot1, d_foot2, d_toe]
        self.extra_deform = [
            self.copy_bone(org, make_derived_name(org, 'def'), bbone=True)
            for org in self.bones.org.extra if self.obj.data.edit_bones[org].use_deform
        ]

    @stage.parent_bones
    def parent_all(self):
        leg, foot, toe = self.bones.org.main
        ctrl = self.bones.ctrl
        mch = self.bones.mch
        parent = self.rig_parent_bone


        self.set_bone_parent(ctrl.fk[0], parent)
        # Connected: the foot stays on the leg tip when leg_fk is scaled,
        # but takes none of its (stretch) scale.
        self.set_bone_parent(ctrl.fk[1], ctrl.fk[0], use_connect=True, inherit_scale='NONE')
        # Not connected: the FK toe can be moved (G), not only rotated.
        self.set_bone_parent(ctrl.fk[2], ctrl.fk[1], use_connect=False)

        self.set_bone_parent(mch.ik_parent, None)
        self.generator.disable_auto_parent(mch.ik_parent)
        self.set_bone_parent(ctrl.ik, mch.ik_parent)
        self.set_bone_parent(ctrl.heel, ctrl.ik, inherit_scale='AVERAGE')

        chain = mch.heel
        self.set_bone_parent(chain[0], ctrl.ik)
        self.parent_bone_chain(chain)

        # IK toe stays on the ground while the foot rolls on the ball.
        self.set_bone_parent(ctrl.ik_toe, chain[-3])

        # Armature-constraint bones must have no parent at all (not even root).
        for name in (mch.hip, mch.ankle, mch.foot_switch, mch.toe_switch, mch.hip_ik_parent):
            self.set_bone_parent(name, None)
            self.generator.disable_auto_parent(name)

        # ORG leg hangs on the hip MCH; foot / toe copy the switch MCHs.
        self.set_bone_parent(leg, mch.hip)
        # A connected ORG-toe would keep its head pinned to the foot tip and
        # ignore the location of toe_ik / toe_fk.
        self.set_bone_parent(toe, foot, use_connect=False)

        t_hip, t_ankle, t_mid, t_ball, t_tip = ctrl.tweak
        # Hip tweak rides on the IK twist under the hip control (as boot.ring does).
        self.set_bone_parent(t_hip, mch.twist)
        self.set_bone_parent(ctrl.hip_ik, mch.hip_ik_parent)
        self.set_bone_parent(t_ankle, foot)
        self.set_bone_parent(t_mid, foot)
        self.set_bone_parent(t_ball, toe)
        self.set_bone_parent(t_tip, toe)

        # Snap helpers: FK leg as the IK result would need it, IK foot as the
        # FK result would need it.
        self.set_bone_parent(mch.fk_noscale, ctrl.fk[0], inherit_scale='NONE')
        # FK snap helper: the IK hip (hip control + twist), so FK->IK keeps it.
        self.set_bone_parent(mch.fk_snap, mch.twist)

        # IK twist: child of the hip control, so it only turns the hip around
        # its current position (never swings it around the rest hip); aims at
        # a point riding on the IK foot.
        self.set_bone_parent(mch.twist, ctrl.hip_ik)
        self.set_bone_parent(mch.twist_target, ctrl.ik)
        self.set_bone_parent(mch.ik_snap, ctrl.fk[1])

        # boot.ring etc.: on leg_fk without its stretch scale (= leg.003 in the file)
        for name in ctrl.extra:
            self.set_bone_parent(name, mch.fk_noscale)
        for name in self.extra_deform:
            self.set_bone_parent(name, parent)

        deform = self.bones.deform
        self.set_bone_parent(deform[0], parent)
        self.set_bone_parent(deform[1], deform[0])
        self.set_bone_parent(deform[2], deform[1], use_connect=True)
        self.set_bone_parent(deform[3], deform[2], use_connect=True)

    @stage.configure_bones
    def configure_all(self):
        ctrl = self.bones.ctrl

        pb = self.prop_bone()
        self.make_property(pb, 'IK_FK', default=0.0, description='IK/FK switch: 0 = IK, 1 = FK')
        self.make_property(pb, 'IK_follow', default=0.0,
                           description='IK foot follows leg_fk instead of root')
        self.make_property(pb, 'IK_twist', default=1.0,
                           description='In IK the leg twists with the IK foot (0 = keeps the hip twist)')
        self.make_property(pb, 'IK_parent', default=0, min=0, max=1,
                           description='Parent of the IK hip control: 0 = Root, 1 = Torso')
        # Tells the Generate & Color IK/FK switch which limb this property
        # bone belongs to (its name has no "_parent" to read it from).
        rig_name = strip_org(self.org(0))
        self.get_bone(pb)['ikfk_limb'] = rig_name.split('.')[0]

        panel = self.script.panel_with_selected_check(self, self.all_controls())
        panel.custom_prop(pb, 'IK_FK', text='IK-FK ({})'.format(rig_name), slider=True)
        panel.custom_prop(pb, 'IK_follow', text='IK Follow ({})'.format(rig_name), slider=True)
        panel.custom_prop(pb, 'IK_twist', text='IK Twist ({})'.format(rig_name), slider=True)
        self.add_parent_switch(panel, rig_name)
        self.add_snap_buttons(panel, rig_name)

        for name in ctrl.tweak:
            b = self.get_bone(name)
            b.rotation_mode = TWEAK_EULER
            b.lock_location = (False, False, False)
            b.lock_rotation = (False, False, False)
            b.lock_scale = (False, False, False)
            self.obj.data.bones[name].use_deform = False
        ControlLayersOption.TWEAK.assign_rig(self, ctrl.tweak)

        heel = self.get_bone(ctrl.heel)
        heel.lock_location = (True, True, True)
        heel.lock_scale = (True, True, True)
        heel.rotation_mode = HEEL_EULER

        for name in self.bones.mch.heel:
            self.get_bone(name).rotation_mode = HEEL_EULER

        ControlLayersOption.FK.assign_rig(self, ctrl.fk)

    def all_controls(self):
        ctrl = self.bones.ctrl
        return [*ctrl.fk, ctrl.hip_ik, ctrl.ik, ctrl.heel, ctrl.ik_toe, *ctrl.tweak, *ctrl.extra]

    HIP_PARENTS = ('Root', 'Torso')

    def add_parent_switch(self, panel, rig_name):
        # Rigify's Switch Parent operator: keeps the hip control in place
        # when IK_parent changes (and a bake button for a frame range).
        import json
        hip = self.bones.ctrl.hip_ik
        panel.use_bake_settings()
        panel.script.add_utilities(_switch.SCRIPT_UTILITIES_OP_SWITCH_PARENT)
        panel.script.register_classes(_switch.SCRIPT_REGISTER_OP_SWITCH_PARENT)
        op_props = {
            'bone': hip, 'prop_bone': hip, 'prop_id': 'IK_parent',
            'parent_names': json.dumps(list(self.HIP_PARENTS)),
            'locks': (False, False, False),
        }
        row = panel.row(align=True)
        split = row.split(factor=0.65, align=True)
        split.operator('pose.rigify_switch_parent_{rig_id}', text='IK Hip Parent ({})'.format(rig_name),
                       icon='DOWNARROW_HLT', properties=op_props)
        split.custom_prop(hip, 'IK_parent', text='')
        row.operator('pose.rigify_switch_parent_bake_{rig_id}', text='', icon='ACTION_TWEAK',
                     properties=op_props)

    def add_snap_buttons(self, panel, rig_name):
        ctrl = self.bones.ctrl
        mch = self.bones.mch
        panel.use_bake_settings()
        panel.script.add_utilities(_anim.SCRIPT_UTILITIES_OP_SNAP)
        panel.script.add_utilities(SCRIPT_UTILITIES_OP_ANTISTEP_SNAP)
        panel.script.register_classes(SCRIPT_REGISTER_OP_ANTISTEP_SNAP)

        import json
        row = panel.row(align=True)
        # FK -> IK: FK controls take the IK pose, switch to FK
        row.operator('pose.antistep_leg_snap_{rig_id}', text='FK->IK ({})'.format(rig_name), icon='SNAP_ON',
                     properties={
                         'output_bones': json.dumps(list(ctrl.fk)),
                         'input_bones': json.dumps([mch.fk_snap, mch.heel[-1], ctrl.ik_toe]),
                         'ctrl_bones': json.dumps([ctrl.hip_ik, ctrl.ik, ctrl.heel, ctrl.ik_toe]),
                         'tooltip': 'FK to IK',
                         'prop_bone': ctrl.hip_ik, 'prop_id': 'IK_FK', 'prop_value': 1.0,
                     })
        row = panel.row(align=True)
        # IK -> FK: IK foot / toe take the FK pose, heel roll reset, switch to IK
        row.operator('pose.antistep_leg_snap_{rig_id}', text='IK->FK ({})'.format(rig_name), icon='SNAP_ON',
                     properties={
                         'output_bones': json.dumps([ctrl.hip_ik, ctrl.ik, ctrl.ik_toe]),
                         'input_bones': json.dumps([mch.fk_noscale, mch.ik_snap, ctrl.fk[2]]),
                         'ctrl_bones': json.dumps(list(ctrl.fk)),
                         'tooltip': 'IK to FK',
                         'reset_bones': json.dumps([ctrl.heel]),
                         'prop_bone': ctrl.hip_ik, 'prop_id': 'IK_FK', 'prop_value': 0.0,
                     })

    # --------------------------------------------------------------- rigging

    def fk_driver(self, owner, prop, invert):
        self.make_driver(owner, prop, variables=[(self.prop_bone(), 'IK_FK')],
                         polynomial=[1.0, -1.0] if invert else [0.0, 1.0])

    def switch(self, owner, ik_target, fk_target):
        con = self.make_constraint(owner, 'ARMATURE', targets=[(ik_target, 1.0), (fk_target, 0.0)])
        self.fk_driver(con.targets[0], 'weight', invert=True)
        self.fk_driver(con.targets[1], 'weight', invert=False)
        return con

    @stage.rig_bones
    def rig_all(self):
        leg, foot, toe = self.bones.org.main
        ctrl = self.bones.ctrl
        mch = self.bones.mch
        chain = mch.heel

        # IK foot parent: root <-> leg_fk (foot_control -> leg.003 in the
        # file), weight = IK_follow. leg_fk without its stretch scale.
        con = self.make_constraint(mch.ik_parent, 'ARMATURE',
                                   targets=[(ROOT_NAME, 1.0), (mch.fk_noscale, 0.0)])
        self.make_driver(con.targets[0], 'weight', variables=[(ctrl.hip_ik, 'IK_follow')],
                         polynomial=[1.0, -1.0])
        self.make_driver(con.targets[1], 'weight', variables=[(ctrl.hip_ik, 'IK_follow')])

        # IK twist: turn around the leg axis toward the point on the IK foot.
        # Off in FK (the twist bone rides the FK leg there through hip_ik).
        con = self.make_constraint(mch.twist, 'LOCKED_TRACK', mch.twist_target,
                                   lock_axis='LOCK_Y', track_axis='TRACK_Z')
        self.make_driver(con, 'influence', expression='tw * (1 - fk)',
                         variables={'tw': (ctrl.hip_ik, 'IK_twist'),
                                    'fk': (ctrl.hip_ik, 'IK_FK')})

        # IK hip control: root or torso (IK_parent) in IK, the FK leg control
        # in FK. Rigify's Switch Parent operator changes IK_parent without a jump.
        torso = self.rig_parent_bone or ROOT_NAME
        con = self.make_constraint(mch.hip_ik_parent, 'ARMATURE',
                                   targets=[(ROOT_NAME, 1.0), (torso, 0.0), (mch.fk_noscale, 0.0)])
        hip = ctrl.hip_ik
        drv = {'fk': (hip, 'IK_FK'), 'p': (hip, 'IK_parent')}
        self.make_driver(con.targets[0], 'weight', expression='(1 - fk) * (p == 0)', variables=drv)
        self.make_driver(con.targets[1], 'weight', expression='(1 - fk) * (p == 1)', variables=drv)
        self.make_driver(con.targets[2], 'weight', variables=[(hip, 'IK_FK')])

        # Hip: the twisted IK hip in IK, the FK leg control in FK.
        self.switch(mch.hip, mch.twist, mch.fk_noscale)

        # Ankle point the leg stretches to: IK roll output / FK leg control.
        self.switch(mch.ankle, chain[-1], ctrl.fk[0])

        # Foot / toe
        self.switch(mch.foot_switch, chain[-1], ctrl.fk[1])
        self.switch(mch.toe_switch, ctrl.ik_toe, ctrl.fk[2])

        # ORG chain
        self.make_constraint(leg, 'STRETCH_TO', mch.ankle, keep_axis='SWING_Y',
                             volume='VOLUME_XZX', bulge=1.0)
        self.make_constraint(foot, 'COPY_TRANSFORMS', mch.foot_switch)
        self.make_constraint(toe, 'COPY_TRANSFORMS', mch.toe_switch)

        # Deform: each segment copies its tweak and stretches to the next one.
        tweaks = ctrl.tweak
        for i, deform in enumerate(self.bones.deform):
            self.make_constraint(deform, 'COPY_TRANSFORMS', tweaks[i])
            if i == 0:
                self.make_constraint(deform, 'STRETCH_TO', tweaks[i + 1], keep_axis='SWING_Y',
                                     volume='VOLUME_XZX', bulge=1.0)
            else:
                self.make_constraint(deform, 'STRETCH_TO', tweaks[i + 1], keep_axis='SWING_Y')

        # Extra bones
        for org, name in zip(self.bones.org.extra, ctrl.extra):
            self.make_constraint(org, 'COPY_TRANSFORMS', name)
        for name in self.extra_deform:
            self.make_constraint(name, 'COPY_TRANSFORMS', make_derived_name(name, 'org'))

        # FK snap helper: hip as in IK (follows the parent), stretched to the IK ankle.
        self.make_constraint(mch.fk_snap, 'STRETCH_TO', chain[-1], keep_axis='SWING_Y', volume='NO_VOLUME')

        self.rig_roll(chain, ctrl.heel, self.bones.org.heel)

    def rig_roll(self, chain, heel, org_heel):
        # Rigify leg roll / rock mechanism, main axis X.
        rock2, rock1, roll2, roll1, result = chain

        self.make_constraint(roll1, 'COPY_ROTATION', heel, space='POSE')

        self.make_constraint(roll2, 'COPY_ROTATION', heel, space='LOCAL', use_xyz=(True, False, False))
        self.make_constraint(roll2, 'LIMIT_ROTATION', min_x=-DEG_360, space='LOCAL')

        direction = self.heel_direction(heel, org_heel)
        if direction < 0:
            rock2, rock1 = rock1, rock2

        self.make_constraint(rock1, 'COPY_ROTATION', heel, space='LOCAL', use_xyz=(False, True, False))
        self.make_constraint(rock2, 'COPY_ROTATION', heel, space='LOCAL', use_xyz=(False, True, False))
        self.make_constraint(rock1, 'LIMIT_ROTATION', max_y=DEG_360, space='LOCAL')
        self.make_constraint(rock2, 'LIMIT_ROTATION', min_y=-DEG_360, space='LOCAL')

    def heel_direction(self, heel, org_heel):
        bones = self.obj.data.bones
        x_axis = bones[heel].matrix_local.col[0].xyz
        vec = bones[org_heel].tail_local - bones[org_heel].head_local
        return x_axis.dot(vec)

    # --------------------------------------------------------------- widgets

    @stage.apply_bones
    def parent_sibling_rings(self):
        # Runs after the ring's own rig parented its control: hang it on the
        # IK hip control instead.
        ebs = self.obj.data.edit_bones
        hip = ebs[self.bones.mch.twist]
        for org in self.fk_follow_orgs:
            ctrl = ebs.get(strip_org(org))
            if ctrl is not None:
                ctrl.use_connect = False
                ctrl.parent = hip

    @stage.generate_widgets
    def make_widgets(self):
        ctrl = self.bones.ctrl


        for name in ctrl.fk:
            _wbasic.create_circle_widget(self.obj, name, radius=0.4, head_tail=0.5)

        for name in ctrl.extra:
            _wbasic.create_circle_widget(self.obj, name, radius=0.6, head_tail=0.0)

        _wbasic.create_circle_widget(self.obj, ctrl.hip_ik, radius=0.9, head_tail=0.0)

        obj = _wrigs.create_foot_widget(self.obj, ctrl.ik)
        foot = self.get_bone(self.org(1))
        offset = foot.tail - self.get_bone(ctrl.ik).head
        if obj is not None:
            adjust_widget_transform_mesh(obj, Matrix.Translation(offset))

        for name in ctrl.tweak:
            _wbasic.create_sphere_widget(self.obj, name, radius=0.5)

        _wrigs.create_ball_socket_widget(self.obj, ctrl.heel)
        _wbasic.create_circle_widget(self.obj, ctrl.ik_toe, radius=0.4, head_tail=0.5)

    # --------------------------------------------------------------- params

    @classmethod
    def add_parameters(cls, params):
        ControlLayersOption.FK.add_parameters(params)
        ControlLayersOption.TWEAK.add_parameters(params)

    @classmethod
    def parameters_ui(cls, layout, params):
        ControlLayersOption.FK.parameters_ui(layout, params)
        ControlLayersOption.TWEAK.parameters_ui(layout, params)


def add_parameters(params):
    Rig.add_parameters(params)


def parameters_ui(layout, params):
    Rig.parameters_ui(layout, params)


def create_sample(obj):
    """Sample = the 'sample' layer of antistep_leg.blend + a heel pivot bone."""
    bpy.ops.object.mode_set(mode='EDIT')
    arm = obj.data
    bones = {}

    bone = arm.edit_bones.new('leg.L')
    bone.head = (-0.0566, 0.0, 0.7303)
    bone.tail = (-0.0198, 0.0, 0.1947)
    bone.roll = 0.0
    bone.use_connect = False
    bones['leg.L'] = bone.name

    bone = arm.edit_bones.new('foot.L')
    bone.head = (-0.0198, 0.0, 0.1947)
    bone.tail = (0.4710, 0.0, 0.1285)
    bone.roll = 0.0
    bone.use_connect = False
    bone.parent = arm.edit_bones[bones['leg.L']]
    bones['foot.L'] = bone.name

    bone = arm.edit_bones.new('toe.L')
    bone.head = (0.4710, 0.0, 0.1285)
    bone.tail = (0.7539, 0.0, 0.0856)
    bone.roll = 0.0
    bone.use_connect = True
    bone.parent = arm.edit_bones[bones['foot.L']]
    bones['toe.L'] = bone.name

    # Boot ring: hangs on the leg (on leg_fk in the generated rig).
    bone = arm.edit_bones.new('boot.ring.L')
    bone.head = (-0.0566, 0.0, 0.7303)
    bone.tail = (-0.0566, 0.0, 0.9523)
    bone.roll = 0.0
    bone.use_connect = False
    bone.parent = arm.edit_bones[bones['leg.L']]
    bones['boot.ring.L'] = bone.name

    # Heel pivot: across the back of the heel, on the ground.
    bone = arm.edit_bones.new('heel.L')
    bone.head = (-0.0700, 0.0700, 0.0700)
    bone.tail = (-0.0700, -0.0700, 0.0700)
    bone.roll = 0.0
    bone.use_connect = False
    bone.parent = arm.edit_bones[bones['foot.L']]
    bones['heel.L'] = bone.name

    bpy.ops.object.mode_set(mode='OBJECT')
    pbone = obj.pose.bones[bones['leg.L']]
    pbone.rigify_type = 'limbs.antistep_leg'
    for name in bones.values():
        obj.pose.bones[name].rotation_mode = 'QUATERNION'
    bpy.ops.object.mode_set(mode='EDIT')

    for bone in arm.edit_bones:
        bone.select = bone.select_head = bone.select_tail = False
    for name in bones.values():
        b = arm.edit_bones[name]
        b.select = b.select_head = b.select_tail = True
        arm.edit_bones.active = b

    return bones
