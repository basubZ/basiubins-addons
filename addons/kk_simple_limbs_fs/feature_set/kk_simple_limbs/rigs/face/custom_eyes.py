"""
custom_eyes.py — Custom Rigify Eye Rig  (KK feature set)
========================================================
Track To eye rig: individual targets + master target with Armature parent switch.

rigify_type = 'face.custom_eyes'

METARIG SAMPLE
--------------
  eyes_root            <- rigify_type = 'face.custom_eyes'
    +- eye.L
    +- eye.R

The eye bones say where the eyes are, how big their controls are and which way
they look; the root bone is only the anchor and the parent. The two eye
directions are averaged into a single look axis and every generated bone is
built along it with its Z axis up, so mirrored or unevenly rolled eye bones can
no longer skew the result - the controls, the targets and the master target all
come out with identical local axes, and each target sits directly in front of
its own eye.

GENERATED RIG
-------------
  eye.L / eye.R                controls, Track To -> target.eye.L/.R
  DEF-eye.L / DEF-eye.R        deform bones (children of the controls, DEF collection)
  target.eye.L / target.eye.R  individual targets (children of 'eyes')
  eyes                         master target, parent switch  1 = head (default), 2 = root
  MCH-eyes.parent              hidden MCH bone carrying the Armature constraint

WIDGETS
-------
The target shapes are baked into this module (geometry taken from eyes_sample.blend),
so nothing has to exist in the .blend beforehand — they are generated into the rig's
own WGTS collection like any stock Rigify widget.

Set "Use Scene Widgets" in the rig parameters if you'd rather hook up existing
WGT-* objects from the file by name (WGT-eyes_target, WGT-eyes_target.L/.R,
WGT-eye_target.L/.R).
"""

import importlib
import re

import bpy

from bpy.props import StringProperty, FloatProperty, BoolProperty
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

strip_org = _rigify_module(".utils.naming").strip_org
make_derived_name = _rigify_module(".utils.naming").make_derived_name

_layers = _rigify_module(".utils.layers")
DEF_COLLECTION = _layers.DEF_COLLECTION
set_bone_layers = _layers.set_bone_layers

widget_generator = _rigify_module(".utils.widgets").widget_generator
create_circle_widget = _rigify_module(".utils.widgets_basic").create_circle_widget


# ---------------------------------------------------------------------------
# Baked widget geometry (bone space, extracted from eyes_sample.blend)
# ---------------------------------------------------------------------------

EYE_TARGET_VERTS = [
    (0.00000, 0.00000, 2.10808), (-0.41127, 0.00000, 2.06757), (-0.80673, 0.00000, 1.94761),
    (-1.17119, 0.00000, 1.75280), (-1.49064, 0.00000, 1.49064), (-1.75280, 0.00000, 1.17118),
    (-1.94761, 0.00000, 0.80673), (-2.06757, 0.00000, 0.41126), (-2.10808, 0.00000, 0.00000),
    (-2.06757, 0.00000, -0.41127), (-1.94761, 0.00000, -0.80673), (-1.75280, 0.00000, -1.17119),
    (-1.49064, 0.00000, -1.49064), (-1.17119, 0.00000, -1.75280), (-0.80673, 0.00000, -1.94761),
    (-0.41127, 0.00000, -2.06757), (0.00000, 0.00000, -2.10808), (0.41127, 0.00000, -2.06757),
    (0.80673, 0.00000, -1.94761), (1.17119, 0.00000, -1.75280), (1.49064, 0.00000, -1.49064),
    (1.75280, 0.00000, -1.17119), (1.94761, 0.00000, -0.80673), (2.06757, 0.00000, -0.41126),
    (2.10808, 0.00000, 0.00000), (2.06757, 0.00000, 0.41127), (1.94761, 0.00000, 0.80673),
    (1.75280, 0.00000, 1.17119), (1.49063, 0.00000, 1.49064), (1.17118, 0.00000, 1.75280),
    (0.80672, 0.00000, 1.94761), (0.41126, 0.00000, 2.06757),
]

EYE_TARGET_EDGES = [
    (0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 6), (6, 7), (7, 8),
    (8, 9), (9, 10), (10, 11), (11, 12), (12, 13), (13, 14), (14, 15), (15, 16),
    (16, 17), (17, 18), (18, 19), (19, 20), (20, 21), (21, 22), (22, 23), (23, 24),
    (24, 25), (25, 26), (26, 27), (27, 28), (28, 29), (29, 30), (30, 31), (0, 31),
]

EYES_TARGET_VERTS = [
    (0.95167, 0.00000, 0.72206), (0.69620, 0.00000, 0.65752), (0.52782, 0.00000, 0.55301),
    (0.52782, 0.00000, -0.55301), (0.69620, 0.00000, -0.65752), (0.95167, 0.00000, -0.72206),
    (1.23454, 0.00000, -0.68896), (1.49014, 0.00000, -0.54288), (1.66985, 0.00000, -0.29985),
    (1.73479, 0.00000, 0.00000), (1.66985, 0.00000, 0.29985), (1.49014, 0.00000, 0.54288),
    (1.23454, 0.00000, 0.68896), (0.31048, 0.00000, 0.44145), (0.31048, 0.00000, -0.44145),
    (0.14244, 0.00000, -0.44190), (0.14244, 0.00000, 0.44190), (0.41749, 0.00000, 0.45854),
    (0.41749, 0.00000, -0.45854), (-0.95167, 0.00000, 0.72206), (-0.69620, 0.00000, 0.65752),
    (-0.52782, 0.00000, 0.55301), (0.00000, 0.00000, -0.44183), (0.00000, 0.00000, 0.44183),
    (-0.52782, 0.00000, -0.55301), (-0.69620, 0.00000, -0.65752), (-0.95167, 0.00000, -0.72206),
    (-1.23454, 0.00000, -0.68896), (-1.49014, 0.00000, -0.54288), (-1.66985, 0.00000, -0.29985),
    (-1.73479, 0.00000, 0.00000), (-1.66985, 0.00000, 0.29985), (-1.49014, 0.00000, 0.54288),
    (-1.23454, 0.00000, 0.68896), (-0.31048, 0.00000, 0.44145), (-0.31048, 0.00000, -0.44145),
    (-0.14244, 0.00000, -0.44190), (-0.14244, 0.00000, 0.44190), (-0.41749, 0.00000, 0.45854),
    (-0.41749, 0.00000, -0.45854), (0.81569, 0.00000, 0.69857), (0.60162, 0.00000, 0.60762),
    (0.06705, 0.00000, -0.44185), (0.22937, 0.00000, 0.44188), (0.60162, 0.00000, -0.60762),
    (0.81569, 0.00000, -0.69857), (1.09353, 0.00000, -0.71966), (1.36884, 0.00000, -0.62954),
    (1.59228, 0.00000, -0.43144), (1.71821, 0.00000, -0.15367), (1.71821, 0.00000, 0.15367),
    (1.59228, 0.00000, 0.43144), (1.36884, 0.00000, 0.62954), (1.09353, 0.00000, 0.71966),
    (0.46804, 0.00000, 0.49879), (0.22937, 0.00000, -0.44188), (0.06705, 0.00000, 0.44185),
    (0.36982, 0.00000, -0.44279), (0.36982, 0.00000, 0.44279), (0.46804, 0.00000, -0.49879),
    (-0.81569, 0.00000, 0.69857), (-0.60162, 0.00000, 0.60762), (-0.06705, 0.00000, -0.44185),
    (-0.22937, 0.00000, 0.44188), (-0.60162, 0.00000, -0.60762), (-0.81569, 0.00000, -0.69857),
    (-1.09353, 0.00000, -0.71966), (-1.36884, 0.00000, -0.62954), (-1.59228, 0.00000, -0.43144),
    (-1.71821, 0.00000, -0.15367), (-1.71821, 0.00000, 0.15367), (-1.59228, 0.00000, 0.43144),
    (-1.36884, 0.00000, 0.62954), (-1.09353, 0.00000, 0.71966), (-0.46804, 0.00000, 0.49879),
    (-0.22937, 0.00000, -0.44188), (-0.06705, 0.00000, 0.44185), (-0.36982, 0.00000, -0.44279),
    (-0.36982, 0.00000, 0.44279), (-0.46804, 0.00000, -0.49879),
]

EYES_TARGET_EDGES = [
    (1, 40), (0, 40), (2, 41), (1, 41), (15, 42), (22, 42), (16, 43), (13, 43),
    (4, 44), (3, 44), (5, 45), (4, 45), (6, 46), (5, 46), (7, 47), (6, 47),
    (8, 48), (7, 48), (9, 49), (8, 49), (10, 50), (9, 50), (11, 51), (10, 51),
    (12, 52), (11, 52), (0, 53), (12, 53), (17, 54), (2, 54), (14, 55), (15, 55),
    (23, 56), (16, 56), (18, 57), (14, 57), (13, 58), (17, 58), (3, 59), (18, 59),
    (20, 60), (19, 60), (21, 61), (20, 61), (36, 62), (22, 62), (37, 63), (34, 63),
    (25, 64), (24, 64), (26, 65), (25, 65), (27, 66), (26, 66), (28, 67), (27, 67),
    (29, 68), (28, 68), (30, 69), (29, 69), (31, 70), (30, 70), (32, 71), (31, 71),
    (33, 72), (32, 72), (19, 73), (33, 73), (38, 74), (21, 74), (35, 75), (36, 75),
    (23, 76), (37, 76), (39, 77), (35, 77), (34, 78), (38, 78), (24, 79), (39, 79),
]


# ---------------------------------------------------------------------------
# Widget generators
# ---------------------------------------------------------------------------

@widget_generator
def create_eye_target_widget(geom, scale=1.0):
    """Ring shape used by target.eye.L / target.eye.R."""
    geom.verts = [(x * scale, y * scale, z * scale) for x, y, z in EYE_TARGET_VERTS]
    geom.edges = list(EYE_TARGET_EDGES)


@widget_generator
def create_eyes_target_widget(geom, scale=1.0):
    """Double-eye shape used by the master 'eyes' bone."""
    geom.verts = [(x * scale, y * scale, z * scale) for x, y, z in EYES_TARGET_VERTS]
    geom.edges = list(EYES_TARGET_EDGES)


# ---------------------------------------------------------------------------
# Optional lookup of widgets already present in the .blend
# ---------------------------------------------------------------------------

def strip_num_suffix(name):
    """'WGT-eyes_target.L.003' -> 'WGT-eyes_target.L'"""
    return re.sub(r'\.\d+$', '', name)


def get_side(name):
    """Return '.L', '.R' or '' for a (numeric-suffix stripped) name."""
    base = strip_num_suffix(name)
    if base.endswith('.L'):
        return '.L'
    if base.endswith('.R'):
        return '.R'
    return ''


def find_widget_object(candidates, side='', fuzzy=True):
    """
    Find a widget mesh object.

    First tries the exact candidate names (a trailing .001 is tolerated),
    then falls back to any 'WGT-*' mesh whose name mentions eye + target
    and has the requested .L/.R side.
    """
    for name in candidates:
        obj = bpy.data.objects.get(name)
        if obj and obj.type == 'MESH':
            return obj

    wgt_objects = [obj for obj in bpy.data.objects
                   if obj.type == 'MESH' and obj.name.startswith('WGT-')]

    for name in candidates:
        for obj in wgt_objects:
            if strip_num_suffix(obj.name) == name:
                return obj

    # fuzzy: WGT-...eye...target... with the same side suffix
    for obj in wgt_objects if fuzzy else ():
        base = strip_num_suffix(obj.name).lower()
        if 'eye' in base and 'target' in base and get_side(obj.name) == side:
            return obj

    return None


def assign_existing_widget(rig_obj, bone_name, candidates, side='', fuzzy=True, quiet=False):
    """Assign an existing mesh object as custom shape. Returns True if found."""
    wgt = find_widget_object(candidates, side, fuzzy)
    if wgt:
        rig_obj.pose.bones[bone_name].custom_shape = wgt
        print(f"[custom_eyes] '{bone_name}' <- widget '{wgt.name}'")
        return True

    if not quiet:
        available = [obj.name for obj in bpy.data.objects
                     if obj.type == 'MESH' and obj.name.startswith('WGT-')]
        print(f"[custom_eyes] no widget for '{bone_name}', looked for {list(candidates)}; "
              f"WGT objects in file: {available}")
    return False


# ---------------------------------------------------------------------------
# Rig class
# ---------------------------------------------------------------------------

class Rig(BaseRig):
    """Eye rig — Track To with individual + master targets and parent switching."""

    # Proportions measured on eyes_sample.blend, all relative to the eye bone.
    DEF_LENGTH_FACTOR = 1.7024       # DEF-eye.L / eye.L
    TARGET_LENGTH_FACTOR = 0.4744    # target.eye.L / eye.L
    MASTER_LENGTH_FACTOR = 1.2862    # length of 'eyes' / eye.L

    # The master widget is drawn 1.4x bigger than the baked shape
    MASTER_WIDGET_SCALE = 1.4

    class CtrlBones(BaseRig.CtrlBones):
        eyes: list                  # eye.L, eye.R
        targets: list               # target.eye.L, target.eye.R
        master: str                 # eyes

    class MchBones(BaseRig.MchBones):
        parent: str                 # MCH-eyes.parent

    bones: BaseRig.ToplevelBones[dict, CtrlBones, MchBones, list]

    # ------------------------------------------------------------------
    # Init
    # ------------------------------------------------------------------

    def find_org_bones(self, bone):
        children = sorted([b.name for b in bone.bone.children])
        return {'master': bone.name, 'eyes': children}

    def initialize(self):
        if not self.bones.org['eyes']:
            self.raise_error("The '{}' bone must have child bones (eye.L / eye.R).",
                             self.base_bone)

        self.target_distance = self.params.eyes_target_distance
        self.make_deform = self.params.eyes_make_deform
        self.parent_bone_1 = self.params.eyes_parent_1.strip() or 'head'
        self.parent_bone_2 = self.params.eyes_parent_2.strip() or 'root'
        self.use_scene_widgets = self.params.eyes_use_scene_widgets
        self.widget_scale = self.params.eyes_widget_scale
        self.org_parent = None      # resolved in parent_bones()

    # ------------------------------------------------------------------
    # Orientation — one common look axis for every generated bone
    # ------------------------------------------------------------------

    def get_look_axis(self):
        """
        Direction the eyes look in: the average of the metarig eye bones.

        Averaging is what makes mirrored or unevenly rolled eye bones harmless -
        every generated bone is then built along this single vector, so the eye
        controls, the targets and the master target all end up with exactly the
        same local axes.
        """
        total = Vector((0.0, 0.0, 0.0))

        for org_name in self.bones.org['eyes']:
            org_eb = self.get_bone(org_name)
            total += (org_eb.tail - org_eb.head).normalized()

        if total.length < 1e-6:
            self.raise_error("The eye bones of '{}' point in opposite directions.",
                             self.base_bone)

        return total.normalized()

    def get_eye_length(self):
        """Average length of the metarig eye bones — the scale of everything."""
        lengths = [self.get_bone(name).length for name in self.bones.org['eyes']]
        return sum(lengths) / len(lengths)

    def align_along_look(self, name, head, length):
        """Place a bone at 'head', pointing along the look axis, Z axis up."""
        look = self.get_look_axis()

        eb = self.get_bone(name)
        eb.head = head.copy()
        eb.tail = head + look * length

        # roll so that the local Z points up; near-vertical looks fall back to Y
        up = Vector((0.0, 0.0, 1.0))
        if abs(look.dot(up)) > 0.99:
            up = Vector((0.0, 1.0, 0.0))
        eb.align_roll(up)

        return eb

    # ------------------------------------------------------------------
    # Stage: generate_bones
    # ------------------------------------------------------------------

    @stage.generate_bones
    def make_eye_controls(self):
        ctrl = self.bones.ctrl
        ctrl.eyes = []

        for org_name in self.bones.org['eyes']:
            org_eb = self.get_bone(org_name)
            head, length = org_eb.head.copy(), org_eb.length

            # parent=True -> keeps the ORG parent (ORG-eyes_root), like in the sample
            name = self.copy_bone(org_name, strip_org(org_name), parent=True)
            self.align_along_look(name, head, length)
            ctrl.eyes.append(name)

    @stage.generate_bones
    def make_deform_bones(self):
        self.bones.deform = []
        if not self.make_deform:
            return

        for org_name in self.bones.org['eyes']:
            org_eb = self.get_bone(org_name)
            head, length = org_eb.head.copy(), org_eb.length

            def_name = self.copy_bone(org_name, make_derived_name(org_name, 'def'))
            self.bones.deform.append(def_name)

            # DEF bone points straight up (+Z), as in the reference file
            def_eb = self.get_bone(def_name)
            def_eb.head = head
            def_eb.tail = head + Vector((0.0, 0.0, length * self.DEF_LENGTH_FACTOR))
            def_eb.roll = 0.0

    def get_target_head(self, org_name):
        """Point directly in front of one eye, at the target distance."""
        org_eb = self.get_bone(org_name)
        return org_eb.head + self.get_look_axis() * (self.get_eye_length()
                                                     * self.target_distance)

    @stage.generate_bones
    def make_target_bones(self):
        ctrl = self.bones.ctrl
        ctrl.targets = []

        length = self.get_eye_length() * self.TARGET_LENGTH_FACTOR

        for org_name in self.bones.org['eyes']:
            base = strip_org(org_name)                              # eye.L
            target = self.copy_bone(org_name, f'target.{base}')     # target.eye.L
            self.align_along_look(target, self.get_target_head(org_name), length)
            ctrl.targets.append(target)

    @stage.generate_bones
    def make_master_target(self):
        org_master = self.bones.org['master']

        # exactly between the individual targets
        heads = [self.get_target_head(name) for name in self.bones.org['eyes']]
        center = sum(heads, Vector((0.0, 0.0, 0.0))) / len(heads)

        length = self.get_eye_length() * self.MASTER_LENGTH_FACTOR

        master = self.copy_bone(org_master, 'eyes')
        self.align_along_look(master, center, length)
        self.bones.ctrl.master = master

    @stage.generate_bones
    def make_mch_parent(self):
        """MCH bone driven by the Armature constraint (parent switching)."""
        master = self.bones.ctrl.master
        self.bones.mch.parent = self.copy_bone(
            master, make_derived_name(master, 'mch', '.parent'), scale=1 / 3)

    # ------------------------------------------------------------------
    # Stage: parent_bones
    # ------------------------------------------------------------------

    @stage.parent_bones
    def parent_hierarchy(self):
        bones = self.bones

        # remember what the metarig root was parented to (fallback for the switch)
        self.org_parent = self.get_bone_parent(bones.org['master'])

        # MCH has no parent — the Armature constraint fully drives it
        self.set_bone_parent(bones.mch.parent, None)

        # eyes -> MCH
        self.set_bone_parent(bones.ctrl.master, bones.mch.parent)

        # individual targets -> eyes
        for target in bones.ctrl.targets:
            self.set_bone_parent(target, bones.ctrl.master)

        # DEF bones follow their control
        for def_name, ctrl in zip(bones.deform, bones.ctrl.eyes):
            self.set_bone_parent(def_name, ctrl)

    # ------------------------------------------------------------------
    # Stage: configure_bones
    # ------------------------------------------------------------------

    @stage.configure_bones
    def configure_parent_switch_property(self):
        master = self.bones.ctrl.master
        names = self.get_parent_options()

        description = "Parent of " + master + ": " + \
                      ", ".join(f"{i + 1}={n}" for i, n in enumerate(names))

        try:
            # dropdown with readable names (index 0 is unused, min is 1)
            self.make_property(
                master, 'parent', 1, min=1, max=len(names), description=description,
                items=[('P0', '--', '')] + [(f'P{i + 1}', n.title(), '')
                                            for i, n in enumerate(names)],
            )
        except Exception:  # noqa — Blender versions without enum items on int props
            self.make_property(
                master, 'parent', 1, min=1, max=len(names), description=description,
            )

        panel = self.script.panel_with_selected_check(self, self.bones.ctrl.flatten())
        panel.custom_prop(master, 'parent', text='Eyes Parent')

    # ------------------------------------------------------------------
    # Stage: rig_bones (constraints)
    # ------------------------------------------------------------------

    def get_parent_options(self):
        """Resolve the parent switch targets, with fallbacks if bones are missing."""
        pose_bones = self.obj.pose.bones
        options = []

        for name in (self.parent_bone_1, self.parent_bone_2):
            if name and name in pose_bones:
                options.append(name)
                continue

            # fall back to the parent of the metarig root bone, then to 'root'
            fallback = 'root'
            if self.org_parent and self.org_parent in pose_bones:
                fallback = self.org_parent

            print(f"[custom_eyes] parent bone '{name}' not found, using '{fallback}'")

            if fallback not in options:
                options.append(fallback)

        return options or ['root']

    @stage.rig_bones
    def rig_track_to(self):
        for ctrl, target in zip(self.bones.ctrl.eyes, self.bones.ctrl.targets):
            self.make_constraint(
                ctrl, 'TRACK_TO', target,
                name='Eye Track To',
                track_axis='TRACK_Y', up_axis='UP_Z', use_target_z=False,
            )

    @stage.rig_bones
    def rig_parent_switch(self):
        """Armature constraint on MCH: weight of each target driven by 'parent'."""
        mch = self.bones.mch.parent
        master = self.bones.ctrl.master
        options = self.get_parent_options()

        con = self.make_constraint(
            mch, 'ARMATURE', name='Parent Switch',
            targets=[(name, 0.0) for name in options],
        )

        for i in range(len(options)):
            self.make_driver(
                con.targets[i], 'weight',
                expression='var == %d' % (i + 1),
                variables=[(master, 'parent')],
            )

    # ------------------------------------------------------------------
    # Stage: generate_widgets
    # ------------------------------------------------------------------

    @stage.generate_widgets
    def assign_widgets(self):
        master = self.bones.ctrl.master
        scale = self.widget_scale

        # --- master target ---
        if not (self.use_scene_widgets and assign_existing_widget(self.obj, master, [
                'WGT-eyes', 'WGT-eyes_target', 'WGT-eye_target', 'WGT-target.eyes',
                f'WGT-{master}',
        ], side='')):
            create_eyes_target_widget(
                self.obj, master, scale=scale * self.MASTER_WIDGET_SCALE)

        # --- individual targets ---
        for target in self.bones.ctrl.targets:
            side = get_side(target)
            if self.use_scene_widgets and assign_existing_widget(self.obj, target, [
                    f'WGT-eyes_target{side}',
                    f'WGT-eye_target{side}',
                    f'WGT-target.eye{side}',
                    f'WGT-{target}',
            ], side=side):
                continue
            create_eye_target_widget(self.obj, target, scale=scale)

        # --- eye controls ---
        for ctrl in self.bones.ctrl.eyes:
            if self.use_scene_widgets and assign_existing_widget(
                    self.obj, ctrl, [f'WGT-{ctrl}'], fuzzy=False, quiet=True):
                continue
            create_circle_widget(self.obj, ctrl, radius=0.6, head_tail=0.25)

    # ------------------------------------------------------------------
    # Stage: finalize — make sure DEF bones sit on the DEF collection
    # ------------------------------------------------------------------

    @stage.finalize
    def push_deform_to_def_collection(self):
        if not self.bones.deform:
            return

        arm = self.obj.data
        coll = arm.collections_all.get(DEF_COLLECTION)
        if not coll:
            coll = arm.collections.new(DEF_COLLECTION)
            coll.is_visible = False

        for name in self.bones.deform:
            bone = arm.bones[name]
            bone.use_deform = True
            set_bone_layers(bone, [coll])

    # ------------------------------------------------------------------
    # Parameters
    # ------------------------------------------------------------------

    @classmethod
    def add_parameters(cls, params):
        params.eyes_target_distance = FloatProperty(
            name="Target Distance",
            default=4.3864, min=0.5, max=50.0,
            description="Distance of the eye targets in front of the eyes, "
                        "in eye bone lengths",
        )
        params.eyes_make_deform = BoolProperty(
            name="Generate Deform Bones",
            default=True,
            description="Create DEF- bones parented to the eye controls",
        )
        params.eyes_parent_1 = StringProperty(
            name="Parent 1",
            default="head",
            description="Bone used by parent switch option 1 (default)",
        )
        params.eyes_widget_scale = FloatProperty(
            name="Widget Scale",
            default=1.0, min=0.05, max=10.0,
            description="Size multiplier for the generated target widgets",
        )
        params.eyes_use_scene_widgets = BoolProperty(
            name="Use Scene Widgets",
            default=False,
            description="Use existing WGT-* mesh objects from the file "
                        "instead of the built-in shapes, when they can be found by name",
        )
        params.eyes_parent_2 = StringProperty(
            name="Parent 2",
            default="root",
            description="Bone used by parent switch option 2",
        )

    @classmethod
    def parameters_ui(cls, layout, params):
        layout.prop(params, "eyes_target_distance")
        layout.prop(params, "eyes_make_deform")
        layout.prop(params, "eyes_widget_scale")
        layout.prop(params, "eyes_use_scene_widgets")
        col = layout.column(align=True)
        col.label(text="Parent Switch:")
        col.prop(params, "eyes_parent_1", text="1")
        col.prop(params, "eyes_parent_2", text="2")


# ---------------------------------------------------------------------------
# Sample — matches eyes_sample.blend
# ---------------------------------------------------------------------------

def create_sample(obj):
    arm = obj.data
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm.edit_bones

    bones = {}

    bone = eb.new('eyes_root')
    bone.head = Vector((0.0000, -0.0937, 0.0000))
    bone.tail = Vector((0.0000, -0.0937, 0.0964))
    bone.roll = 0.0
    bone.use_connect = False
    bones['eyes_root'] = bone.name

    # The eye bones set where the eyes are, how big the controls are and which
    # way they look. Their directions are averaged, so a mirrored or unevenly
    # rolled pair still comes out with identical axes.
    bone = eb.new('eye.L')
    bone.head = Vector((-0.0312, -0.0010, -0.0007))
    bone.tail = Vector((-0.0312, 0.0422, -0.0007))
    bone.roll = 0.0
    bone.use_connect = False
    bone.parent = eb[bones['eyes_root']]
    bones['eye.L'] = bone.name

    bone = eb.new('eye.R')
    bone.head = Vector((0.0305, -0.0010, -0.0007))
    bone.tail = Vector((0.0305, 0.0422, -0.0007))
    bone.roll = 0.0
    bone.use_connect = False
    bone.parent = eb[bones['eyes_root']]
    bones['eye.R'] = bone.name

    bpy.ops.object.mode_set(mode='OBJECT')

    pb = obj.pose.bones[bones['eyes_root']]
    pb.rigify_type = 'face.custom_eyes'
    pb.rotation_mode = 'QUATERNION'

    # selection / active bone collection assignment (edit mode, like stock Rigify)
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
