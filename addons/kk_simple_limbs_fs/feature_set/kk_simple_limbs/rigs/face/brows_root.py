# SPDX-License-Identifier: GPL-2.0-or-later
#
# face.brows_root -- eyebrow chain rig with a root control  (KK feature set)
#
# Same as face.brows, plus:
#   * one root control placed at the middle of the brow, parented to the
#     parent of the first chain bone (the head bone);
#   * the end controls and the MCH blend bones hang on that root, so moving,
#     rotating or scaling the root carries every brow control with it;
#   * the root gets a custom widget: a closed brow-shaped outline built along
#     the chain (thick at the first bone, tapering towards the tip);
#   * the root control itself carries NO constraints: it hangs on
#     MCH-<root>, which holds a Track To (default: scene camera, Track X,
#     Up Y, World/World) so the whole brow faces the camera.
#   * the root is oriented at generation so that its track axis already
#     points at the track target: at rest the Track To adds no rotation and
#     the brow stays exactly where the metarig put it.

import importlib
import math
import re

import bpy

from mathutils import Vector

from . import brows


def _rigify_module(path):
    """Import a rigify submodule regardless of how Rigify is installed."""
    for prefix in ("rigify", "bl_ext.core.rigify", "bl_ext.blender_org.rigify"):
        try:
            return importlib.import_module(prefix + path)
        except ImportError:
            continue
    raise ImportError("Rigify is not enabled / could not be imported")


stage = _rigify_module(".base_rig").stage

_naming = _rigify_module(".utils.naming")
strip_org = _naming.strip_org
make_derived_name = _naming.make_derived_name
split_name = _naming.split_name
combine_name = _naming.combine_name

align_bone_to_axis = _rigify_module(".utils.bones").align_bone_to_axis
put_bone = _rigify_module(".utils.bones").put_bone
ControlLayersOption = _rigify_module(".utils.layers").ControlLayersOption
create_widget = _rigify_module(".utils.widgets").create_widget


####################################################
# Brow outline geometry

def _catmull_rom(points, samples):
    """Smooth curve through the given points (armature space Vectors)."""
    pts = [points[0] * 2.0 - points[1]] + list(points) + [points[-1] * 2.0 - points[-2]]
    out = []

    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[i + 1], pts[i + 2]
        for k in range(samples):
            t = k / samples
            t2 = t * t
            t3 = t2 * t
            out.append(0.5 * ((2.0 * p1)
                              + (p2 - p0) * t
                              + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
                              + (3.0 * p1 - p0 - 3.0 * p2 + p3) * t3))

    out.append(points[-1].copy())
    return out


def brow_outline(points, up, half_width, taper, lower_ratio=0.75, cap_segments=6):
    """
    Closed loop of points shaped like an eyebrow, following `points`.
    Returns a list of armature space Vectors (the loop is implicitly closed).
    """
    curve = _catmull_rom(points, 8)

    lengths = [0.0]
    for a, b in zip(curve, curve[1:]):
        lengths.append(lengths[-1] + (b - a).length)
    total = lengths[-1] or 1.0

    frames = []
    for i, p in enumerate(curve):
        if i == 0:
            tan = curve[1] - curve[0]
        elif i == len(curve) - 1:
            tan = curve[-1] - curve[-2]
        else:
            tan = curve[i + 1] - curve[i - 1]
        tan = tan.normalized()

        nrm = up - tan * up.dot(tan)
        if nrm.length < 1e-6:
            nrm = tan.orthogonal()
        nrm.normalize()

        h = half_width * (1.0 - taper * lengths[i] / total)
        frames.append((p, tan, nrm, h))

    upper = [p + n * h for p, t, n, h in frames]
    lower = [p - n * (h * lower_ratio) for p, t, n, h in frames]

    def cap(frame, forward):
        p, t, n, h = frame
        hc = h * (1.0 + lower_ratio) * 0.5
        res = []
        for k in range(1, cap_segments):
            a = math.pi * k / cap_segments
            c, s = math.cos(a), math.sin(a)
            if forward:     # upper -> lower, bulging along +tangent
                off = n * (h * c if c >= 0 else h * lower_ratio * c) + t * (hc * s)
            else:           # lower -> upper, bulging along -tangent
                off = -n * (h * lower_ratio * c if c >= 0 else h * c) - t * (hc * s)
            res.append(p + off)
        return res

    return upper + cap(frames[-1], True) + lower[::-1] + cap(frames[0], False)


####################################################
# Rig

class Rig(brows.Rig):
    """Eyebrow chain with a brow-shaped root control moving all brow controls."""

    root_outline: list

    def initialize(self):
        super().initialize()

        self.root_size = self.params.brow_root_size
        self.root_taper = self.params.brow_root_taper

    ####################################################
    # BONES

    class CtrlBones(brows.Rig.CtrlBones):
        brow: list[str]                # Control chain, one per joint + tip.
        root: str                      # Root control moving the whole brow.

    class MchBones(brows.Rig.MchBones):
        brow: list[str]                # Blend bones, one per control in between.
        root: str                      # Track To carrier the root control hangs on.

    ####################################################
    # Root control

    def _root_name(self):
        parts = split_name(strip_org(self.bones.org[0]))
        base = re.sub(r'[._\-]?\d+$', '', parts.base) or parts.base
        return combine_name(parts, prefix=None, base=base + '_root')

    @stage.generate_bones
    def make_root_control(self):
        orgs = self.bones.org
        points = [self.get_bone(org).head.copy() for org in orgs]
        points.append(self.get_bone(orgs[-1]).tail.copy())

        center = sum(points, Vector((0.0, 0.0, 0.0))) / len(points)

        name = self.copy_bone(orgs[0], self._root_name(), parent=False)
        put_bone(self.obj, name, center)
        align_bone_to_axis(self.obj, name, 'z', length=self.control_length * 1.25, roll=0.0)
        self._face_track_target(name)
        self.bones.ctrl.root = name
        self.bones.mch.root = self.copy_bone(name, make_derived_name(name, 'mch'), parent=False)

        # Widget outline, kept in armature space until the widget stage.
        half_width = self.control_length * 0.5 * self.root_size
        self.root_outline = brow_outline(
            points, Vector((0.0, 0.0, 1.0)), half_width, self.root_taper)

    def _track_target(self):
        if not self.params.brow_root_track:
            return None
        name = self.params.brow_root_track_target
        return bpy.data.objects.get(name) if name else bpy.context.scene.camera

    def _face_track_target(self, name):
        """
        Orient the root so that, in rest pose, it already looks the way the
        Track To will make it look (track axis at the target, up axis towards
        world Z). The Track To then adds no rotation at rest, so the brow stays
        exactly as it was placed in the metarig.
        """
        target = self._track_target()
        if target is None:
            return

        axes = {'X': 0, 'Y': 1, 'Z': 2}
        track = self.params.brow_root_track_axis
        up = self.params.brow_root_up_axis[-1]
        t_axis = track[-1]
        if t_axis == up:
            return

        bone = self.get_bone(name)
        to_arm = self.obj.matrix_world.inverted()
        head = bone.head.copy()

        t_dir = (to_arm @ target.matrix_world.translation) - head
        if t_dir.length < 1e-6:
            return
        t_dir.normalize()
        if 'NEGATIVE' in track:
            t_dir = -t_dir

        world_up = (to_arm.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
        u_dir = world_up - t_dir * world_up.dot(t_dir)
        if u_dir.length < 1e-6:
            return
        u_dir.normalize()

        cols = [None, None, None]
        cols[axes[t_axis]] = t_dir
        cols[axes[up]] = u_dir
        rest = 3 - axes[t_axis] - axes[up]
        # right handed basis: X = Y x Z, Y = Z x X, Z = X x Y
        cols[rest] = cols[(rest + 1) % 3].cross(cols[(rest + 2) % 3])

        y_axis, z_axis = cols[1], cols[2]
        length = bone.length
        bone.tail = head + y_axis * length
        bone.align_roll(z_axis)

    @stage.parent_bones
    def parent_root_control(self):
        self.set_bone_parent(self.bones.mch.root, self.rig_parent_bone)
        self.set_bone_parent(self.bones.ctrl.root, self.bones.mch.root)

    @stage.rig_bones
    def rig_root_track(self):
        if not self.params.brow_root_track:
            return

        name = self.params.brow_root_track_target
        target = self._track_target()
        if target is None:
            print("[face.brows_root] no Track To target ('%s' / scene camera), skipped" % name)
            return

        con = self.get_bone(self.bones.mch.root).constraints.new('TRACK_TO')
        con.name = "Track To"
        con.target = target
        con.track_axis = self.params.brow_root_track_axis
        con.up_axis = self.params.brow_root_up_axis
        con.use_target_z = False
        con.owner_space = 'WORLD'
        con.target_space = 'WORLD'
        con.influence = 1.0

    @stage.parent_bones
    def parent_control_chain(self):
        ctrls = self.bones.ctrl.brow
        mch = self.bones.mch.brow
        root = self.bones.ctrl.root

        # End controls and MCH blend bones hang on the root, so the root
        # carries the whole brow; the controls in between stay on their MCH.
        self.set_bone_parent(ctrls[0], root)
        self.set_bone_parent(ctrls[-1], root)

        for ctrl, mch_bone in zip(ctrls[1:-1], mch):
            self.set_bone_parent(ctrl, mch_bone)

    @stage.parent_bones
    def parent_mch_chain(self):
        for mch_bone in self.bones.mch.brow:
            self.set_bone_parent(mch_bone, self.bones.ctrl.root)

    @stage.configure_bones
    def configure_root_control(self):
        ControlLayersOption.SKIN_PRIMARY.assign(self.params, self.obj, [self.bones.ctrl.root])

    @stage.generate_widgets
    def make_root_widget(self):
        root = self.bones.ctrl.root
        obj = create_widget(self.obj, root)
        if obj is None:
            # Rigify keeps the widget of the previous generation and returns
            # None. This outline is derived from the chain and the root
            # orientation, so it is always rebuilt (a stale one would show up
            # rotated when the root orientation changes).
            obj = self._existing_widget(root)
            if obj is None:
                return

        # This outline is built per side in the bone's own space, so it must not
        # share a mesh with the other side or use Rigify's mirrored (-X) scale:
        # the root faces the track target, so L and R are not mirror images.
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        obj.data.name = obj.name
        pbone = self.obj.pose.bones[root]
        sx, sy, sz = pbone.custom_shape_scale_xyz
        pbone.custom_shape_scale_xyz = (abs(sx), sy, sz)
        obj.scale.x = abs(obj.scale.x)

        bone = self.obj.data.bones[root]
        inv = bone.matrix_local.inverted()
        scale = 1.0 / max(bone.length, 1e-6)

        verts = [tuple((inv @ p) * scale) for p in self.root_outline]
        edges = [(i, (i + 1) % len(verts)) for i in range(len(verts))]

        mesh = obj.data
        mesh.clear_geometry()
        mesh.from_pydata(verts, edges, [])
        mesh.update()

    def _existing_widget(self, bone_name):
        generator = getattr(self, 'generator', None)
        table = getattr(generator, 'new_widget_table', None) or {}
        obj = table.get(bone_name)
        if obj is None:
            obj = self.obj.pose.bones[bone_name].custom_shape
        return obj if obj is not None and obj.type == 'MESH' else None

    ####################################################
    # SETTINGS

    @classmethod
    def add_parameters(cls, params):
        super().add_parameters(params)

        params.brow_root_size = bpy.props.FloatProperty(
            name="Root Widget Size",
            default=1.0, min=0.05, soft_max=4.0,
            description="Thickness of the brow-shaped root widget, "
                        "relative to the control size",
        )

        params.brow_root_taper = bpy.props.FloatProperty(
            name="Root Widget Taper",
            default=0.35, min=0.0, max=0.95,
            description="How much the root widget thins out towards the tip of the chain",
        )

        params.brow_root_track = bpy.props.BoolProperty(
            name="Root Track To",
            default=True,
            description="Add a Track To on MCH-<root> (the root control stays constraint-free)",
        )

        params.brow_root_track_target = bpy.props.StringProperty(
            name="Track Target",
            default="",
            description="Object to track; empty = the scene camera at generation time",
        )

        params.brow_root_track_axis = bpy.props.EnumProperty(
            name="Track Axis",
            items=[(a, a.replace('TRACK_NEGATIVE_', '-').replace('TRACK_', ''), "") for a in
                   ('TRACK_X', 'TRACK_Y', 'TRACK_Z',
                    'TRACK_NEGATIVE_X', 'TRACK_NEGATIVE_Y', 'TRACK_NEGATIVE_Z')],
            default='TRACK_X',
        )

        params.brow_root_up_axis = bpy.props.EnumProperty(
            name="Up",
            items=[(a, a.replace('UP_', ''), "") for a in ('UP_X', 'UP_Y', 'UP_Z')],
            default='UP_Y',
        )

    @classmethod
    def parameters_ui(cls, layout, params):
        super().parameters_ui(layout, params)

        layout.prop(params, 'brow_root_size')
        layout.prop(params, 'brow_root_taper')

        box = layout.box()
        box.prop(params, 'brow_root_track')
        if params.brow_root_track:
            box.prop(params, 'brow_root_track_target')
            row = box.row()
            row.prop(params, 'brow_root_track_axis', expand=True)
            row = box.row()
            row.prop(params, 'brow_root_up_axis', expand=True)


def create_sample(obj):
    """Create a sample metarig for this rig type."""
    bones = brows.create_sample(obj)

    bpy.ops.object.mode_set(mode='OBJECT')
    obj.pose.bones[bones['brow.01']].rigify_type = 'face.brows_root'
    bpy.ops.object.mode_set(mode='EDIT')

    return bones
