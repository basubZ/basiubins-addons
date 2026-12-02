# SPDX-License-Identifier: GPL-2.0-or-later
"""Stepler mouth: a group of free controls blended by Copy Location, with
constraint-free controls.

Rig type: face.stepler_mouth

METARIG
-------
Put this rig type on a root bone (in the sample: lower.metal.root and
upper.metal.root). The rig owns the root and every bone below it that has no
rig type of its own.

The blend logic is authored directly on the metarig bones as ordinary
constraints (Copy Location, Local -> Local, Offset, with influence), exactly
like on a hand-made rig. A bone with constraints = a "driven" control, a bone
without = a free control. Symmetrize mirrors these constraints and flips
their .L/.R subtargets, so one side is enough: author .L, then
Edit Mode > Armature > Symmetrize. Bones without a side suffix
(lower.metal.root, upper.metal.root, mouth_lower.00, mouth_upper.00) stay central.

GENERATED RIG
-------------
For every metarig bone X:
  X          control. NO constraints. Parented to MCH-X when X is driven,
             otherwise to the control of the metarig parent.
             Root + free controls = primary (cube widgets, metarig collection).
             Driven controls = secondary (small spheres) on the bone
             collection "Mouth Secondary" (parameter), which gets its own
             button in the rig UI; created if the metarig has none.
  MCH-X      only for driven X. Same rest transform as the control, parented
             to the control of the metarig parent. Carries the metarig
             constraints, retargeted to ORG bones.
  ORG-X      keeps the metarig hierarchy and copies the final world transform
             of the control. Its Local space therefore equals the local pose of
             X on the original hand-made rig (own animation + blend), so
             constraints reading ORG-X in Local space give the same result as
             the original - including chains (mouth_lower.07 <- .08 <- mouth_upper.09).
  DEF-X      only when X has Deform enabled. Parented to the control,
             no constraints.
"""

import importlib

import bpy

from mathutils import Vector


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

_naming = _rigify_module(".utils.naming")
make_derived_name = _naming.make_derived_name
make_original_name = _naming.make_original_name
strip_org = _naming.strip_org

ControlLayersOption = _rigify_module(".utils.layers").ControlLayersOption

_widgets_basic = _rigify_module(".utils.widgets_basic")
create_sphere_widget = _widgets_basic.create_sphere_widget
create_cube_widget = _widgets_basic.create_cube_widget


# Constraint RNA properties that must not be copied blindly.
_SKIP_PROPS = {
    "rna_type", "name", "type", "target", "subtarget", "space_object",
    "space_subtarget", "is_valid", "active", "show_expanded",
    "is_override_data_editable", "error_location", "error_rotation",
    "pole_target", "pole_subtarget", "targets",
}


class Rig(BaseRig):
    """Root + free/driven controls; the blend lives on MCH bones."""

    def find_org_bones(self, bone):
        # The root and every descendant that has no rig type of its own.
        names = []

        def walk(pbone):
            names.append(pbone.name)
            for child in sorted(pbone.children, key=lambda b: b.name):
                if not getattr(child, "rigify_type", ""):
                    walk(child)

        walk(bone)
        return names

    def initialize(self):
        self.ctrl_size = self.params.stepler_mouth_ctrl_size

        # Driven = has constraints authored on the metarig bone. Rigify copies
        # them onto the ORG bones when it duplicates the metarig.
        self.driven = {
            org for org in self.bones.org
            if len(self.obj.pose.bones[org].constraints) > 0
        }
        self.make_def = {
            org for org in self.bones.org
            if self.obj.data.bones[org].use_deform
        }

        self.ctrl_of = {}
        self.mch_of = {}
        self.def_of = {}

        # Optional group parent: one extra control that carries a set of bones
        # (both sides), e.g. the back row mouth_*.00 / .01 / .02.
        wanted = {n.strip() for n in self.params.stepler_mouth_group_bones.split(",") if n.strip()}
        self.group_members = []
        if wanted:
            for org in self.bones.org[1:]:
                name = strip_org(org)
                base = name[:-2] if name.endswith((".L", ".R")) else name
                if name in wanted or base in wanted:
                    self.group_members.append(org)
        self.group_ctrl = None

    ####################################################
    # Bones

    @stage.generate_bones
    def make_bones(self):
        for org in self.bones.org:
            ctrl = self.copy_bone(org, make_derived_name(org, "ctrl"), parent=False)
            self.ctrl_of[org] = ctrl

            if org in self.driven:
                self.mch_of[org] = self.copy_bone(
                    org, make_derived_name(org, "mch"), parent=False)

            if org in self.make_def:
                self.def_of[org] = self.copy_bone(
                    org, make_derived_name(org, "def"), parent=False, bbone=True)

        if self.group_members:
            root = self.bones.org[0]
            gname = self.params.stepler_mouth_group_name or (strip_org(root) + "_group")
            grp = self.copy_bone(root, gname, parent=False)
            ebones = self.obj.data.edit_bones
            heads = [ebones[o].head for o in self.group_members]
            center = sum(heads, Vector((0.0, 0.0, 0.0))) / len(heads)
            length = max(ebones[o].length for o in self.group_members) * 1.6
            eb = ebones[grp]
            direction = (eb.tail - eb.head).normalized()
            eb.head = center
            eb.tail = center + direction * length
            self.group_ctrl = grp

        orgs = self.bones.org
        self.bones.ctrl.main = [self.ctrl_of[o] for o in orgs]
        if self.group_ctrl:
            self.bones.ctrl.group = self.group_ctrl
        self.bones.mch.blend = [self.mch_of[o] for o in orgs if o in self.mch_of]
        self.bones.deform = [self.def_of[o] for o in orgs if o in self.def_of]

    @stage.parent_bones
    def parent_bones_stage(self):
        if self.group_ctrl:
            self.set_bone_parent(self.group_ctrl, self.ctrl_of[self.bones.org[0]])
        members = set(self.group_members)

        for org in self.bones.org:
            parent = self.get_bone_parent(org)          # ORG name or None
            ctrl_parent = self.ctrl_of.get(parent, parent)
            if org in members:
                ctrl_parent = self.group_ctrl
            ctrl = self.ctrl_of[org]

            if org in self.mch_of:
                mch = self.mch_of[org]
                self.set_bone_parent(mch, ctrl_parent)
                self.set_bone_parent(ctrl, mch, inherit_scale="FULL")
                bone = self.get_bone(ctrl)
                bone.use_inherit_rotation = True
                bone.use_local_location = True
            else:
                self.set_bone_parent(ctrl, ctrl_parent)

            if org in self.def_of:
                self.set_bone_parent(self.def_of[org], ctrl, inherit_scale="FULL")

    ####################################################
    # Configure

    @stage.configure_bones
    def configure_controls(self):
        for org in self.bones.org:
            self.copy_bone_properties(org, self.ctrl_of[org], widget=False)

        for org, mch in self.mch_of.items():
            pbone = self.get_bone(mch)
            pbone.rotation_mode = self.get_bone(org).rotation_mode
            pbone.matrix_basis.identity()

        if self.group_ctrl:
            root = self.bones.org[0]
            self.copy_bone_properties(root, self.group_ctrl, widget=False, props=False)
            pb = self.get_bone(self.group_ctrl)
            pb.lock_location = (False, False, False)
            pb.lock_rotation = (False, False, False)
            pb.lock_rotation_w = False
            pb.lock_scale = (False, False, False)

        free = [self.ctrl_of[o] for o in self.bones.org if o not in self.driven]
        if self.group_ctrl:
            free.append(self.group_ctrl)
        driven = [self.ctrl_of[o] for o in self.bones.org if o in self.driven]
        ControlLayersOption.SKIN_PRIMARY.assign(self.params, self.obj, free)

        if getattr(self.params, ControlLayersOption.SKIN_SECONDARY.toggle_option):
            ControlLayersOption.SKIN_SECONDARY.assign(self.params, self.obj, driven)
        elif driven:
            self.move_to_secondary_collection(free[0] if free else None, driven)

    def move_to_secondary_collection(self, primary_ctrl, driven):
        """Put the driven (secondary) controls on their own bone collection,
        with a button in the rig UI. Reuses a collection with that name if the
        metarig already has one (to control its row / position)."""
        arm = self.obj.data
        name = self.params.stepler_mouth_secondary_name or "Mouth Secondary"
        coll = arm.collections_all.get(name)

        if coll is None:
            primary = None
            if primary_ctrl:
                colls = list(arm.bones[primary_ctrl].collections)
                primary = colls[0] if colls else None

            parent = primary.parent if primary else None
            coll = arm.collections.new(name, parent=parent)

            if primary:
                coll.rigify_color_set_name = primary.rigify_color_set_name
                coll.rigify_sel_set = primary.rigify_sel_set
                row = primary.rigify_ui_row
                if row > 0:
                    used = {c.rigify_ui_row for c in arm.collections_all}
                    coll.rigify_ui_row = row + 1 if (row + 1) not in used else row
            if coll.rigify_ui_row <= 0:
                coll.rigify_ui_row = 1 + max(
                    (c.rigify_ui_row for c in arm.collections_all), default=0)

        for ctrl in driven:
            bone = arm.bones[ctrl]
            for old in list(bone.collections):
                old.unassign(bone)
            coll.assign(bone)

    ####################################################
    # Rig

    def _remap_target(self, target, subtarget):
        """Metarig / ORG references -> ORG bones of the generated rig."""
        metarig = getattr(self.generator, "metarig", None)
        if target is None or target == self.obj or target == metarig:
            if subtarget:
                org_name = make_original_name(strip_org(subtarget))
                if org_name in self.obj.data.bones:
                    return self.obj, org_name
                if subtarget in self.obj.data.bones:
                    return self.obj, subtarget
                self.raise_error("Constraint subtarget '{}' not found", subtarget)
            return self.obj, subtarget
        return target, subtarget

    def _clone_constraint(self, src, owner_name):
        owner = self.get_bone(owner_name)
        con = owner.constraints.new(src.type)
        con.name = src.name

        for prop in src.bl_rna.properties:
            ident = prop.identifier
            if ident in _SKIP_PROPS or prop.is_readonly:
                continue
            try:
                setattr(con, ident, getattr(src, ident))
            except (AttributeError, TypeError, ValueError):
                pass

        if hasattr(src, "target"):
            con.target, con.subtarget = self._remap_target(
                src.target, getattr(src, "subtarget", ""))

        if getattr(src, "owner_space", None) == "CUSTOM" or \
                getattr(src, "target_space", None) == "CUSTOM":
            con.space_object, con.space_subtarget = self._remap_target(
                src.space_object, src.space_subtarget)

        return con

    @stage.rig_bones
    def rig_blend(self):
        for org in self.bones.org:
            org_pbone = self.get_bone(org)
            authored = list(org_pbone.constraints)

            if org in self.mch_of:
                for src in authored:
                    self._clone_constraint(src, self.mch_of[org])

            # ORG becomes a clean proxy of the final control transform.
            for src in authored:
                org_pbone.constraints.remove(src)

            self.make_constraint(org, "COPY_TRANSFORMS", self.ctrl_of[org])

    ####################################################
    # Widgets

    @stage.generate_widgets
    def make_widgets(self):
        # Primary (root + free controls): cubes. Secondary (driven): small spheres.
        for org in self.bones.org:
            ctrl = self.ctrl_of[org]
            if org in self.driven:
                create_sphere_widget(self.obj, ctrl, radius=0.3 * self.ctrl_size)
            else:
                create_cube_widget(self.obj, ctrl, radius=0.5 * self.ctrl_size)
        if self.group_ctrl:
            create_cube_widget(self.obj, self.group_ctrl, radius=0.6 * self.ctrl_size)

    ####################################################
    # Settings

    @classmethod
    def add_parameters(cls, params):
        params.stepler_mouth_ctrl_size = bpy.props.FloatProperty(
            name="Control Size",
            default=1.0, min=0.01, soft_max=5.0,
            description="Widget size multiplier for the mouth controls",
        )

        params.stepler_mouth_group_bones = bpy.props.StringProperty(
            name="Group Bones",
            default="",
            description="Comma-separated bone names (without .L/.R) that get one extra "
                        "parent control moving them together, e.g. "
                        "'mouth_upper.00, mouth_upper.01, mouth_upper.02'. Empty = none",
        )

        params.stepler_mouth_group_name = bpy.props.StringProperty(
            name="Group Control",
            default="",
            description="Name of the group parent control (empty = <root>_group)",
        )

        params.stepler_mouth_secondary_name = bpy.props.StringProperty(
            name="Secondary Collection",
            default="Mouth Secondary",
            description="Bone collection (with a rig UI button) for the secondary, "
                        "blended controls. Created if missing; ignored when the "
                        "Skin Secondary layers override below is enabled",
        )

        ControlLayersOption.SKIN_PRIMARY.add_parameters(params)
        ControlLayersOption.SKIN_SECONDARY.add_parameters(params)

    @classmethod
    def parameters_ui(cls, layout, params):
        layout.prop(params, "stepler_mouth_ctrl_size")
        layout.prop(params, "stepler_mouth_secondary_name")
        box = layout.box()
        box.prop(params, "stepler_mouth_group_bones")
        box.prop(params, "stepler_mouth_group_name")
        col = layout.column(align=True)
        col.label(text="Blend logic = constraints on the metarig bones.")
        col.label(text="Generated controls get no constraints (MCH-/ORG-).")

        ControlLayersOption.SKIN_PRIMARY.parameters_ui(layout, params)
        ControlLayersOption.SKIN_SECONDARY.parameters_ui(layout, params)


####################################################
# Sample (taken from stepler_matal_sample.blend / stepler_mouth_sample,
# centred on X = 0; one side is .L, Symmetrize to get .R)

_SAMPLE_BONES = [
    # name, parent, head, tail, roll, rotation locked
    ("lower.metal.root", None, (0.0, 0.3935, -0.0004), (0.0, 0.3935, 0.1112), 0.0, False),
    ("mouth_lower.04.L", "lower.metal.root", (0.1496, 0.0, -0.0166), (0.1496, 0.0, 0.0411), 0.0, True),
    ("mouth_lower.02.L", "lower.metal.root", (0.1476, -0.3354, -0.0158), (0.1476, -0.3354, 0.0419), 0.0, True),
    ("mouth_lower.03.L", "lower.metal.root", (0.1486, -0.1701, -0.0163), (0.1486, -0.1701, 0.0414), 0.0, True),
    ("mouth_lower.05.L", "lower.metal.root", (0.1506, 0.1657, -0.0147), (0.1506, 0.1657, 0.0430), 0.0, True),
    ("mouth_lower.01.L", "lower.metal.root", (0.0520, -0.3348, -0.0154), (0.0520, -0.3348, 0.0423), 0.0, True),
    ("mouth_lower.06.L", "lower.metal.root", (0.1520, 0.3689, 0.0450), (0.1520, 0.3689, 0.1027), 0.0, True),
    ("mouth_lower.07.L", "lower.metal.root", (0.1529, 0.4787, 0.0882), (0.1529, 0.4787, 0.1459), 0.0, True),
    ("mouth_lower.08.L", "lower.metal.root", (0.1535, 0.5461, 0.1527), (0.1535, 0.5461, 0.2104), 0.0, True),
    ("mouth_lower.00", "lower.metal.root", (0.0, -0.3345, -0.0152), (0.0, -0.3345, 0.0425), 0.0, True),
    ("upper.metal.root", None, (0.0, 0.4348, 0.2549), (0.0, 0.4348, 0.1433), 0.0, False),
    ("mouth_upper.09.L", "upper.metal.root", (0.1542, 0.5919, 0.2517), (0.1542, 0.5919, 0.3094), 0.0, True),
    ("mouth_upper.10.L", "upper.metal.root", (0.1322, 0.6219, 0.2949), (0.1324, 0.6529, 0.2463), -0.0049, True),
    ("mouth_upper.04.L", "upper.metal.root", (0.1285, 0.0767, 0.2494), (0.1285, 0.0712, 0.1920), 0.0, True),
    ("mouth_upper.03.L", "upper.metal.root", (0.1275, -0.1274, 0.2902), (0.1275, -0.1409, 0.2340), 0.0, True),
    ("mouth_upper.05.L", "upper.metal.root", (0.1292, 0.1979, 0.2364), (0.1292, 0.1977, 0.1787), 0.0, True),
    ("mouth_upper.06.L", "upper.metal.root", (0.1298, 0.2828, 0.2393), (0.1298, 0.2855, 0.1816), 0.0, True),
    ("mouth_upper.02.L", "upper.metal.root", (0.1232, -0.3245, 0.3145), (0.1232, -0.3403, 0.2590), 0.0, True),
    ("mouth_upper.01.L", "upper.metal.root", (0.0720, -0.3308, 0.3190), (0.0720, -0.3465, 0.2635), 0.0, True),
    ("mouth_upper.00", "upper.metal.root", (0.0, -0.3304, 0.3259), (0.0, -0.3461, 0.2704), 0.0, True),
    ("mouth_upper.07.L", "upper.metal.root", (0.1302, 0.3815, 0.2490), (0.1305, 0.3866, 0.1915), -0.0041, True),
    ("mouth_upper.08.L", "upper.metal.root", (0.1313, 0.4858, 0.2651), (0.1315, 0.5084, 0.2120), -0.0044, True),
]

# owner: [(target, influence), ...]  Copy Location, Local -> Local, Offset
_SAMPLE_BLEND = {
    "mouth_lower.03.L": [("mouth_lower.04.L", 0.5), ("mouth_lower.02.L", 0.5)],
    "mouth_lower.05.L": [("mouth_lower.04.L", 0.7), ("mouth_lower.06.L", 0.3)],
    "mouth_lower.07.L": [("mouth_lower.06.L", 0.5), ("mouth_lower.08.L", 0.5)],
    "mouth_lower.08.L": [("mouth_upper.09.L", 0.5)],
    "mouth_upper.03.L": [("mouth_upper.04.L", 0.5), ("mouth_upper.02.L", 0.5)],
    "mouth_upper.05.L": [("mouth_upper.04.L", 0.5), ("mouth_upper.06.L", 0.5)],
    "mouth_upper.07.L": [("mouth_upper.08.L", 0.5), ("mouth_upper.06.L", 0.5)],
}

_SAMPLE_ROOTS = ("lower.metal.root", "upper.metal.root")

# root: (group bones, group control name) -- back row moved as one piece
_SAMPLE_GROUPS = {
    "lower.metal.root": ("mouth_lower.00, mouth_lower.01, mouth_lower.02", "mouth_lower_back"),
    "upper.metal.root": ("mouth_upper.00, mouth_upper.01, mouth_upper.02", "mouth_upper_back"),
}


def create_sample(obj):
    """Add the stepler mouth sample (one side + centre bones)."""
    bpy.ops.object.mode_set(mode="EDIT")
    arm = obj.data

    bones = {}
    for name, parent, head, tail, roll, _locked in _SAMPLE_BONES:
        bone = arm.edit_bones.new(name)
        bone.head = head
        bone.tail = tail
        bone.roll = roll
        bone.use_connect = False
        bone.use_deform = True
        if parent:
            bone.parent = arm.edit_bones[bones[parent]]
        bones[name] = bone.name

    bpy.ops.object.mode_set(mode="OBJECT")

    for name, _parent, _head, _tail, _roll, locked in _SAMPLE_BONES:
        pbone = obj.pose.bones[bones[name]]
        pbone.rigify_type = "face.stepler_mouth" if name in _SAMPLE_ROOTS else ""
        if name in _SAMPLE_GROUPS:
            pbone.rigify_parameters.stepler_mouth_group_bones = _SAMPLE_GROUPS[name][0]
            pbone.rigify_parameters.stepler_mouth_group_name = _SAMPLE_GROUPS[name][1]
        pbone.rotation_mode = "QUATERNION"
        pbone.lock_location = (False, False, False)
        pbone.lock_rotation = (locked, locked, locked)
        pbone.lock_rotation_w = locked
        pbone.lock_scale = (False, False, False)

    for owner, targets in _SAMPLE_BLEND.items():
        pbone = obj.pose.bones[bones[owner]]
        for i, (target, influence) in enumerate(targets):
            con = pbone.constraints.new("COPY_LOCATION")
            con.name = "Copy Location" if i == 0 else "Copy Location.%03d" % i
            con.target = obj
            con.subtarget = bones[target]
            con.use_offset = True
            con.owner_space = "LOCAL"
            con.target_space = "LOCAL"
            con.influence = influence

    bpy.ops.object.mode_set(mode="EDIT")
    for edit_bone in arm.edit_bones:
        edit_bone.select = False
        edit_bone.select_head = False
        edit_bone.select_tail = False

    collection = arm.collections.active or arm.collections.new("Mouth")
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
