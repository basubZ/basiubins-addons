"""
asset.py — Asset / prop slot rig  (KK feature set)
==================================================
One-to-one copy of the mechanic from asset_sample.blend.

rigify_type = 'props.asset'

METARIG SAMPLE
--------------
  slot.L      <- rigify_type = 'props.asset'   (builds the whole mechanic)
  slot.R      <- rigify_type = 'basic.super_copy'  (just a control)

Parent each slot to whatever should carry the asset (hand.L / hand.R, etc.).

GENERATED RIG
-------------
  slot.L / slot.R   slot controls
  asset             asset control, custom shape WGT-asset,
                    custom property 'parent'  0 = free, 1 = slot.R, 2 = slot.L
  mch.asset         parent of 'asset', parented to root, carries two
                    Copy Transforms constraints:
                      "Copy Transforms"     -> slot.R, influence driver 'parent==1'
                      "Copy Transforms.001" -> slot.L, influence driver 'parent==2'
                    (moved to the MCH bone collection and hidden)
"""

import importlib

import bpy

from bpy.props import StringProperty, BoolProperty
from mathutils import Vector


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

_naming = _rigify_module(".utils.naming")
strip_org = _naming.strip_org
mirror_name = _naming.mirror_name
get_name_side = _naming.get_name_side
Side = _naming.Side

_layers = _rigify_module(".utils.layers")
MCH_COLLECTION = _layers.MCH_COLLECTION
set_bone_layers = _layers.set_bone_layers

widget_generator = _rigify_module(".utils.widgets").widget_generator
create_circle_widget = _rigify_module(".utils.widgets_basic").create_circle_widget


# ---------------------------------------------------------------------------
# Baked widget geometry (WGT-asset, extracted from asset_sample.blend)
# ---------------------------------------------------------------------------

ASSET_VERTS = [
    (-0.23234, 0.94484, 0.00000), (0.24890, 0.94484, 0.00000), (-0.23234, -0.02378, 0.00000),
    (0.24890, -0.02378, 0.00000), (0.27077, 0.72470, 0.00000), (0.27077, 0.46053, 0.00000),
    (0.27077, 0.19636, 0.00000), (-0.12297, 0.98886, 0.00000), (0.00828, 0.98886, 0.00000),
    (0.13953, 0.98886, 0.00000), (-0.25421, 0.72470, 0.00000), (-0.25421, 0.46053, 0.00000),
    (-0.25421, 0.19636, 0.00000), (-0.12297, -0.06781, 0.00000), (0.00828, -0.06781, 0.00000),
    (0.13953, -0.06781, 0.00000), (0.27043, 0.13101, 0.00000), (0.26804, 0.06978, 0.00000),
    (0.26154, 0.01681, 0.00000), (0.17200, 0.98818, 0.00000), (0.20241, 0.98336, 0.00000),
    (0.22873, 0.97029, 0.00000), (-0.25387, 0.13101, 0.00000), (-0.25148, 0.06978, 0.00000),
    (-0.24498, 0.01681, 0.00000), (0.17200, -0.06712, 0.00000), (0.20241, -0.06230, 0.00000),
    (0.22873, -0.04923, 0.00000), (0.26154, 0.90425, 0.00000), (0.26804, 0.85128, 0.00000),
    (0.27043, 0.79005, 0.00000), (0.27077, 0.59261, 0.00000), (0.27077, 0.32845, 0.00000),
    (-0.21217, 0.97029, 0.00000), (-0.18586, 0.98336, 0.00000), (-0.15544, 0.98818, 0.00000),
    (-0.05734, 0.98886, 0.00000), (0.07390, 0.98886, 0.00000), (-0.24498, 0.90425, 0.00000),
    (-0.25148, 0.85128, 0.00000), (-0.25387, 0.79005, 0.00000), (-0.25421, 0.59261, 0.00000),
    (-0.25421, 0.32845, 0.00000), (-0.21217, -0.04923, 0.00000), (-0.18586, -0.06230, 0.00000),
    (-0.15544, -0.06712, 0.00000), (-0.05734, -0.06781, 0.00000), (0.07390, -0.06781, 0.00000),
]

ASSET_EDGES = [
    (6, 16), (16, 17), (17, 18), (3, 18), (9, 19), (19, 20), (20, 21), (1, 21),
    (12, 22), (22, 23), (23, 24), (2, 24), (15, 25), (25, 26), (26, 27), (3, 27),
    (1, 28), (28, 29), (29, 30), (4, 30), (4, 31), (5, 31), (5, 32), (6, 32),
    (0, 33), (33, 34), (34, 35), (7, 35), (7, 36), (8, 36), (8, 37), (9, 37),
    (0, 38), (38, 39), (39, 40), (10, 40), (10, 41), (11, 41), (11, 42), (12, 42),
    (2, 43), (43, 44), (44, 45), (13, 45), (13, 46), (14, 46), (14, 47), (15, 47),
]


@widget_generator
def create_asset_widget(geom, scale=1.0):
    """The flag-like shape of the 'asset' control."""
    geom.verts = [(x * scale, y * scale, z * scale) for x, y, z in ASSET_VERTS]
    geom.edges = list(ASSET_EDGES)


# ---------------------------------------------------------------------------
# Rig class
# ---------------------------------------------------------------------------

class Rig(BaseRig):
    """Asset control that can snap to one of two slots via a Copy Transforms switch."""

    # length of mch.asset relative to the asset control (as in the sample file)
    MCH_LENGTH_FACTOR = 0.8660858273506165

    class CtrlBones(BaseRig.CtrlBones):
        slot: str                   # slot.L (this rig's own bone)
        asset: str                  # asset

    class MchBones(BaseRig.MchBones):
        asset: str                  # mch.asset

    bones: BaseRig.ToplevelBones[str, CtrlBones, MchBones, list]

    # ------------------------------------------------------------------
    # Init
    # ------------------------------------------------------------------

    def find_org_bones(self, bone):
        return bone.name

    def initialize(self):
        self.slot_name = strip_org(self.bones.org)

        self.make_asset = self.params.asset_make_asset
        self.asset_scale = self.params.asset_widget_scale

        partner = self.params.asset_slot_2.strip()
        self.partner_name = partner or mirror_name(self.slot_name)
        if self.partner_name == self.slot_name:
            self.partner_name = ''

    def get_partner_bone(self):
        """Name of the other slot in the generated rig ('' if there isn't one)."""
        if not self.partner_name:
            return ''

        pose_bones = self.obj.pose.bones
        for candidate in (self.partner_name, 'ORG-' + self.partner_name):
            if candidate in pose_bones:
                return candidate

        print(f"[props.asset] second slot '{self.partner_name}' not found in the rig")
        return ''

    def get_slot_order(self):
        """
        Returns (bone_for_parent_1, bone_for_parent_2).

        In the reference file 'parent' 1 means slot.R and 2 means slot.L,
        so the right side always goes first.
        """
        own = self.bones.ctrl.slot
        partner = self.get_partner_bone()

        if get_name_side(own) == Side.LEFT:
            return partner, own
        if get_name_side(own) == Side.RIGHT:
            return own, partner
        return own, partner

    # ------------------------------------------------------------------
    # Stage: generate_bones
    # ------------------------------------------------------------------

    @stage.generate_bones
    def make_slot_control(self):
        self.bones.ctrl.slot = self.copy_bone(self.bones.org, self.slot_name, parent=True)

    @stage.generate_bones
    def make_asset_bones(self):
        self.bones.ctrl.asset = ''
        self.bones.mch.asset = ''

        if not self.make_asset:
            return

        # both bones sit at the armature origin and point up, as in the sample;
        # length follows the slot bone so the rig scales with the character
        length = self.get_bone(self.bones.org).length

        asset = self.new_bone('asset')
        a_eb = self.get_bone(asset)
        a_eb.head = Vector((0.0, 0.0, 0.0))
        a_eb.tail = Vector((0.0, 0.0, length))
        a_eb.roll = 0.0
        self.bones.ctrl.asset = asset

        mch = self.new_bone('mch.asset')
        m_eb = self.get_bone(mch)
        m_eb.head = Vector((0.0, 0.0, 0.0))
        m_eb.tail = Vector((0.0, 0.0, length * self.MCH_LENGTH_FACTOR))
        m_eb.roll = 0.0
        self.bones.mch.asset = mch

    # ------------------------------------------------------------------
    # Stage: parent_bones
    # ------------------------------------------------------------------

    @stage.parent_bones
    def parent_asset_bones(self):
        if not self.bones.mch.asset:
            return

        # mch.asset -> root
        self.set_bone_parent(self.bones.mch.asset, self.generator.root_bone)

        # asset -> mch.asset
        self.set_bone_parent(self.bones.ctrl.asset, self.bones.mch.asset)

    # ------------------------------------------------------------------
    # Stage: configure_bones
    # ------------------------------------------------------------------

    @stage.configure_bones
    def configure_asset_property(self):
        if not self.bones.ctrl.asset:
            return

        asset = self.bones.ctrl.asset
        slot_1, slot_2 = self.get_slot_order()

        self.make_property(
            asset, 'parent', 0, min=0, max=2,
            description="Asset parent: 0 = free, 1 = %s, 2 = %s"
                        % (slot_1 or '-', slot_2 or '-'),
        )

        panel = self.script.panel_with_selected_check(self, [asset])
        panel.custom_prop(asset, 'parent', text='Asset Parent', slider=True)

    # ------------------------------------------------------------------
    # Stage: rig_bones (constraints + drivers)
    # ------------------------------------------------------------------

    @stage.rig_bones
    def rig_asset_switch(self):
        if not self.bones.mch.asset:
            return

        mch = self.bones.mch.asset
        asset = self.bones.ctrl.asset
        slot_1, slot_2 = self.get_slot_order()

        for index, (slot, con_name) in enumerate(
                ((slot_1, 'Copy Transforms'), (slot_2, 'Copy Transforms.001')), start=1):
            if not slot:
                continue

            con = self.make_constraint(mch, 'COPY_TRANSFORMS', slot,
                                       name=con_name, influence=0.0)

            # variable is named 'parent', exactly like in the reference file
            self.make_driver(con, 'influence',
                             expression='parent==%d' % index,
                             variables={'parent': (asset, 'parent')})

    # ------------------------------------------------------------------
    # Stage: generate_widgets
    # ------------------------------------------------------------------

    @stage.generate_widgets
    def make_widgets(self):
        # same default shape as basic.super_copy, so both slots match
        create_circle_widget(self.obj, self.bones.ctrl.slot, radius=0.5)

        if self.bones.ctrl.asset:
            create_asset_widget(self.obj, self.bones.ctrl.asset, scale=self.asset_scale)

    # ------------------------------------------------------------------
    # Stage: finalize — bone collections
    #   'mch.*' and the slot controls  -> MCH  (hidden)
    #   'asset'                        -> Asset (own toggle in the rig UI)
    # ------------------------------------------------------------------

    ASSET_COLLECTION = 'Asset'

    def ensure_collection(self, name, visible):
        arm = self.obj.data
        coll = arm.collections_all.get(name)
        if not coll:
            coll = arm.collections.new(name)
            coll.is_visible = visible
        return coll

    @stage.finalize
    def assign_bone_collections(self):
        arm = self.obj.data

        # --- MCH: internal bones + both slot controls ---
        hidden = [name for name in self.bones.flatten()
                  if name and name.lower().startswith('mch.')]

        hidden.append(self.bones.ctrl.slot)

        partner = self.get_partner_bone()
        if partner and not partner.startswith('ORG-'):
            hidden.append(partner)

        mch_coll = self.ensure_collection(MCH_COLLECTION, False)

        for name in hidden:
            bone = arm.bones.get(name)
            if not bone:
                continue
            bone.use_deform = False
            set_bone_layers(bone, [mch_coll])

        # --- Asset: its own collection with a visibility button in the UI ---
        if not self.bones.ctrl.asset:
            return

        asset_coll = self.ensure_collection(self.ASSET_COLLECTION, True)

        if asset_coll.rigify_ui_row <= 0:
            asset_coll.rigify_ui_row = 1 + max(
                (coll.rigify_ui_row for coll in arm.collections_all), default=0)

        asset_coll.is_visible = True
        set_bone_layers(arm.bones[self.bones.ctrl.asset], [asset_coll])

    # ------------------------------------------------------------------
    # Parameters
    # ------------------------------------------------------------------

    @classmethod
    def add_parameters(cls, params):
        params.asset_make_asset = BoolProperty(
            name="Generate Asset Bone",
            default=True,
            description="Build the 'asset' control and its 'mch.asset' parent. "
                        "Turn this off on the second slot if both slots use this rig type",
        )
        params.asset_slot_2 = StringProperty(
            name="Second Slot",
            default="",
            description="Name of the other slot bone in the metarig. "
                        "Left empty, the mirrored name of this bone is used",
        )
        params.asset_widget_scale = bpy.props.FloatProperty(
            name="Widget Scale",
            default=1.0, min=0.05, max=10.0,
            description="Size multiplier for the asset widget",
        )

    @classmethod
    def parameters_ui(cls, layout, params):
        layout.prop(params, "asset_make_asset")
        col = layout.column()
        col.enabled = params.asset_make_asset
        col.prop(params, "asset_slot_2")
        col.prop(params, "asset_widget_scale")


# ---------------------------------------------------------------------------
# Sample — slot.L / slot.R, coordinates taken from asset_sample.blend
# ---------------------------------------------------------------------------

def create_sample(obj):
    arm = obj.data
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm.edit_bones

    bones = {}

    bone = eb.new('slot.L')
    bone.head = Vector((2.1305, 0.1312, 2.0391))
    bone.tail = Vector((2.0515, -0.7685, 1.6097))
    bone.roll = 0.4718
    bone.use_connect = False
    bones['slot.L'] = bone.name

    bone = eb.new('slot.R')
    bone.head = Vector((-2.1305, 0.1312, 2.0391))
    bone.tail = Vector((-2.0515, -0.7685, 1.6097))
    bone.roll = -0.4718
    bone.use_connect = False
    bones['slot.R'] = bone.name

    bpy.ops.object.mode_set(mode='OBJECT')

    # the left slot builds the whole mechanic, the right one is just a control
    pb = obj.pose.bones[bones['slot.L']]
    pb.rigify_type = 'props.asset'
    pb.rotation_mode = 'QUATERNION'

    pb = obj.pose.bones[bones['slot.R']]
    pb.rigify_type = 'basic.super_copy'
    pb.rotation_mode = 'QUATERNION'
    try:
        pb.rigify_parameters.make_deform = False
    except AttributeError:
        pass

    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm.edit_bones

    for bone in eb:
        bone.select = False
        bone.select_head = False
        bone.select_tail = False

    for name in bones.values():
        bone = eb[name]
        bone.select = True
        bone.select_head = True
        bone.select_tail = True
        eb.active = bone
        if bcoll := arm.collections.active:
            bcoll.assign(bone)

    bpy.ops.object.mode_set(mode='OBJECT')

    return bones
