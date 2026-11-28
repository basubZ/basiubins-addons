bl_info = {
    "name": "Bone Gradient (Weight Paint)",
    "author": "Basiubins Animation Corp",
    "version": (1, 2, 0),
    "blender": (4, 2, 0),
    "location": "Weight Paint > Toolbar > Bone Gradient",
    "description": "Gradient weight that radiates from the bone body (capsule) in all directions",
    "category": "Paint",
}

import math
import bpy
import numpy as np
import gpu
from mathutils import Vector
from bpy_extras import view3d_utils
from gpu_extras.batch import batch_for_shader

OP_ID = "paint.weight_bone_gradient"
WHEEL_STEP = 0.05


# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------

def find_armature(obj):
    for m in obj.modifiers:
        if m.type == 'ARMATURE' and m.object and m.object.type == 'ARMATURE':
            return m.object
    if obj.parent and obj.parent.type == 'ARMATURE':
        return obj.parent
    return None


def resolve_target(obj):
    """Returns (armature, bone_name, error)."""
    arm = find_armature(obj)
    if arm is None:
        return None, None, "No armature found: add an Armature modifier or parent the mesh to an armature"
    vg = obj.vertex_groups.active
    if vg and vg.name in arm.data.bones:
        return arm, vg.name, None
    ab = arm.data.bones.active
    if ab:
        return arm, ab.name, None
    return None, None, "No bone selected: the active vertex group must match a bone name"


def bone_segment(arm, bone_name, use_deformed):
    mw = arm.matrix_world
    if use_deformed:
        pb = arm.pose.bones[bone_name]
        return mw @ pb.head, mw @ pb.tail
    b = arm.data.bones[bone_name]
    return mw @ b.head_local, mw @ b.tail_local


def vertex_positions(context, obj, use_deformed):
    me = obj.data
    n = len(me.vertices)
    co = None
    if use_deformed:
        dg = context.evaluated_depsgraph_get()
        ev = obj.evaluated_get(dg)
        em = ev.to_mesh()
        try:
            if len(em.vertices) == n:
                co = np.empty(n * 3, np.float32)
                em.vertices.foreach_get("co", co)
        finally:
            ev.to_mesh_clear()
    if co is None:
        co = np.empty(n * 3, np.float32)
        me.vertices.foreach_get("co", co)
    co = co.reshape(n, 3).astype(np.float64)
    M = np.array(obj.matrix_world)
    return co @ M[:3, :3].T + M[:3, 3]


def dist_to_bone(P, a, b, shape):
    a = np.array(a, np.float64)
    b = np.array(b, np.float64)
    ab = b - a
    L2 = float(ab @ ab)
    ap = P - a
    if L2 < 1e-12:
        return np.linalg.norm(ap, axis=1)
    t = (ap @ ab) / L2
    if shape == 'CAPSULE':
        t = np.clip(t, 0.0, 1.0)
    closest = a + t[:, None] * ab
    return np.linalg.norm(P - closest, axis=1)


def read_weights(obj, gi):
    me = obj.data
    w = np.full(len(me.vertices), -1.0)   # -1 = vertex not in group
    for v in me.vertices:
        for g in v.groups:
            if g.group == gi:
                w[v.index] = g.weight
                break
    return w


def paint_mask(me):
    n = len(me.vertices)
    if me.use_paint_mask_vertex:
        sel = np.zeros(n, bool)
        me.vertices.foreach_get("select", sel)
        return sel
    if me.use_paint_mask:
        nf = len(me.polygons)
        fs = np.zeros(nf, bool)
        me.polygons.foreach_get("select", fs)
        lt = np.empty(nf, np.int32)
        me.polygons.foreach_get("loop_total", lt)
        lv = np.empty(len(me.loops), np.int32)
        me.loops.foreach_get("vertex_index", lv)
        sel = np.zeros(n, bool)
        sel[lv[np.repeat(fs, lt)]] = True
        return sel
    return None


def gradient_radii(radius, smoothness):
    """Full weight up to `inner`, zero at `outer` (= radius).
    smoothness 0 -> hard edge at radius, 1 -> transition spans from the bone to radius."""
    return radius * (1.0 - smoothness), radius


def compute_weights(orig, dist, radius, p, mask):
    inner, outer = gradient_radii(radius, p.smoothness)
    span = outer - inner
    if span < 1e-9:
        g = (dist < outer).astype(np.float64)
    else:
        s = 1.0 - np.clip((dist - inner) / span, 0.0, 1.0)
        g = s * s * (3.0 - 2.0 * s)          # smoothstep
    val = g * p.weight
    k = p.strength
    base = np.where(orig < 0.0, 0.0, orig)

    if p.mode == 'REPLACE':
        new = base + (val - base) * k
    elif p.mode == 'ADD':
        new = base + val * k
    elif p.mode == 'SUBTRACT':
        new = base - val * k
    elif p.mode == 'LIGHTEN':
        new = base + np.maximum(val - base, 0.0) * k
    else:  # DARKEN
        new = base + np.minimum(val - base, 0.0) * k
    new = np.clip(new, 0.0, 1.0)

    affected = (dist < outer) if p.only_in_radius else np.ones(len(orig), bool)
    if mask is not None:
        affected &= mask

    res = orig.copy()
    res[affected] = new[affected]
    # don't add zero-weight entries for vertices that weren't in the group
    res[(orig < 0.0) & affected & (res <= 1e-6)] = -1.0
    return res


def write_weights(vg, current, target):
    """Writes only changed vertices. Updates `current` in place."""
    idx = np.nonzero(np.abs(target - current) > 1e-6)[0]
    if not len(idx):
        return
    t = target[idx]
    rem = idx[t < 0.0]
    if len(rem):
        vg.remove(rem.tolist())
        current[rem] = -1.0
    keep = t >= 0.0
    idx2 = idx[keep]
    t2 = np.round(t[keep], 4)
    if len(idx2):
        order = np.argsort(t2, kind="stable")
        idx2, t2 = idx2[order], t2[order]
        uniq, starts = np.unique(t2, return_index=True)
        bounds = list(starts) + [len(t2)]
        for i, u in enumerate(uniq):
            vg.add(idx2[bounds[i]:bounds[i + 1]].tolist(), float(u), 'REPLACE')
        current[idx2] = t2


class GradientState:
    """Everything cached at the start of a stroke."""

    def __init__(self, context, obj, p):
        self.obj = obj
        arm, bone, err = resolve_target(obj)
        self.error = err
        if err:
            return
        self.arm, self.bone = arm, bone
        vg = obj.vertex_groups.get(bone)
        if vg is None:
            vg = obj.vertex_groups.new(name=bone)
        obj.vertex_groups.active_index = vg.index
        self.vg_name = bone
        self.a, self.b = bone_segment(arm, bone, p.use_deformed)
        P = vertex_positions(context, obj, p.use_deformed)
        self.dist = dist_to_bone(P, self.a, self.b, p.shape)
        self.orig = read_weights(obj, vg.index)
        self.current = self.orig.copy()
        self.mask = paint_mask(obj.data)

    @property
    def vg(self):
        return self.obj.vertex_groups[self.vg_name]

    def apply(self, p, radius):
        target = compute_weights(self.orig, self.dist, radius, p, self.mask)
        write_weights(self.vg, self.current, target)
        self.obj.data.update()

    def restore(self):
        write_weights(self.vg, self.current, self.orig)
        self.obj.data.update()


def normalize_all(context):
    try:
        bpy.ops.object.vertex_group_normalize_all(group_select_mode='BONE_DEFORM', lock_active=True)
    except Exception as e:
        print("Bone Gradient: normalize failed:", e)


# ----------------------------------------------------------------------------
# Operator
# ----------------------------------------------------------------------------

class PAINT_OT_weight_bone_gradient(bpy.types.Operator):
    """Weight gradient from the bone body: hold LMB and drag away from the bone"""
    bl_idname = OP_ID
    bl_label = "Bone Gradient"
    bl_options = {'REGISTER', 'UNDO'}

    mode: bpy.props.EnumProperty(
        name="Mode",
        items=[
            ('ADD', "Add", "Add to weight"),
            ('REPLACE', "Mix", "Replace weight with the gradient"),
            ('SUBTRACT', "Subtract", "Subtract from weight"),
            ('LIGHTEN', "Lighten", "Only increase weight"),
            ('DARKEN', "Darken", "Only decrease weight"),
        ],
        default='ADD',
    )
    smoothness: bpy.props.FloatProperty(
        name="Smoothness", default=0.5, min=0.0, max=1.0, subtype='FACTOR',
        description="0: hard edge (full weight, then zero right away). "
                    "1: long smooth transition from the bone to the radius. "
                    "Mouse wheel while dragging changes it",
    )
    shape: bpy.props.EnumProperty(
        name="Shape",
        items=[
            ('CAPSULE', "Capsule", "Distance to the bone segment (rounded ends)"),
            ('LINE', "Axis", "Distance to the infinite bone axis (ignores bone ends)"),
        ],
        default='CAPSULE',
    )
    weight: bpy.props.FloatProperty(name="Weight", default=1.0, min=0.0, max=1.0, subtype='FACTOR')
    strength: bpy.props.FloatProperty(name="Strength", default=1.0, min=0.0, max=1.0, subtype='FACTOR')
    only_in_radius: bpy.props.BoolProperty(
        name="Only Within Radius", default=True,
        description="Leave vertices beyond the radius untouched (off: in Mix mode they become 0, like the built-in Gradient)",
    )
    use_deformed: bpy.props.BoolProperty(
        name="Current Pose", default=True,
        description="Measure from the bone and mesh in the current pose (off: use rest pose)",
    )
    normalize_after: bpy.props.BoolProperty(
        name="Normalize After", default=False,
        description="Run Normalize All on deform bone groups, keeping the active group locked",
    )
    radius: bpy.props.FloatProperty(name="Radius", default=0.1, min=0.0, unit='LENGTH')

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return context.mode == 'PAINT_WEIGHT' and ob is not None and ob.type == 'MESH'

    def draw(self, context):
        l = self.layout
        l.use_property_split = True
        for name in ("mode", "smoothness", "radius", "shape", "weight", "strength",
                     "only_in_radius", "use_deformed", "normalize_after"):
            l.prop(self, name)

    # --- non-interactive (also used by F9 redo) ---
    def execute(self, context):
        st = GradientState(context, context.active_object, self)
        if st.error:
            self.report({'ERROR'}, st.error)
            return {'CANCELLED'}
        st.apply(self, self.radius)
        if self.normalize_after:
            normalize_all(context)
        return {'FINISHED'}

    # --- interactive ---
    def mouse_radius(self, coord):
        a, b = self.st.a, self.st.b
        a2 = view3d_utils.location_3d_to_region_2d(self.region, self.rv3d, a)
        b2 = view3d_utils.location_3d_to_region_2d(self.region, self.rv3d, b)
        m = Vector(coord)
        if a2 is None or b2 is None:
            ref = (a + b) * 0.5
        else:
            ab2 = b2 - a2
            L = ab2.length_squared
            t = 0.0 if L < 1e-6 else min(max((m - a2).dot(ab2) / L, 0.0), 1.0)
            ref = a.lerp(b, t)
        p = view3d_utils.region_2d_to_location_3d(self.region, self.rv3d, m, ref)
        P = np.array([p], np.float64)
        return float(dist_to_bone(P, a, b, self.shape)[0])

    def invoke(self, context, event):
        if context.area is None or context.area.type != 'VIEW_3D' or context.region.type != 'WINDOW':
            self.report({'ERROR'}, "Run this in the 3D Viewport")
            return {'CANCELLED'}
        self.st = GradientState(context, context.active_object, self)
        if self.st.error:
            self.report({'ERROR'}, self.st.error)
            return {'CANCELLED'}
        self.region = context.region
        self.rv3d = context.region_data
        self.area = context.area
        self.dragging = False
        self.cur_radius = 0.0
        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            self.dragging = True
        self._handle = bpy.types.SpaceView3D.draw_handler_add(
            draw_callback, (self,), 'WINDOW', 'POST_VIEW')
        context.window_manager.modal_handler_add(self)
        self.update_header()
        return {'RUNNING_MODAL'}

    def update_header(self):
        if self.dragging:
            txt = (f"Bone Gradient [{self.st.bone}]  radius: {self.cur_radius:.4f}  "
                   f"smoothness: {self.smoothness:.2f} (wheel)   Release LMB: apply, RMB/Esc: cancel")
        else:
            txt = f"Bone Gradient [{self.st.bone}]  Hold LMB near the bone and drag outward   RMB/Esc: cancel"
        self.area.header_text_set(txt)

    def refresh(self):
        self.st.apply(self, self.cur_radius)
        self.update_header()
        self.area.tag_redraw()

    def cleanup(self, context):
        bpy.types.SpaceView3D.draw_handler_remove(self._handle, 'WINDOW')
        self.area.header_text_set(None)
        self.area.tag_redraw()

    def modal(self, context, event):
        coord = (event.mouse_region_x, event.mouse_region_y)

        if event.type in {'RIGHTMOUSE', 'ESC'} and event.value == 'PRESS':
            self.st.restore()
            self.cleanup(context)
            return {'CANCELLED'}

        if not self.dragging:
            if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
                self.dragging = True
                self.update_header()
                return {'RUNNING_MODAL'}
            if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE',
                              'TRACKPADPAN', 'TRACKPADZOOM'} or event.type.startswith('NDOF'):
                return {'PASS_THROUGH'}
            return {'RUNNING_MODAL'}

        if event.type == 'MOUSEMOVE':
            self.cur_radius = self.mouse_radius(coord)
            self.refresh()
            return {'RUNNING_MODAL'}

        if event.type in {'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
            step = WHEEL_STEP if event.type == 'WHEELUPMOUSE' else -WHEEL_STEP
            self.smoothness = min(max(self.smoothness + step, 0.0), 1.0)
            self.refresh()
            return {'RUNNING_MODAL'}

        if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
            self.cleanup(context)
            if self.cur_radius <= 1e-5:   # plain click without dragging
                self.st.restore()
                return {'CANCELLED'}
            self.radius = self.cur_radius
            if self.normalize_after:
                normalize_all(context)
            return {'FINISHED'}

        return {'RUNNING_MODAL'}


# ----------------------------------------------------------------------------
# Viewport overlay
# ----------------------------------------------------------------------------

def capsule_outline(a, b, r, view_dir, shape, seg=16):
    ab = b - a
    if ab.length < 1e-9:
        ab = Vector((0, 0, 1e-6))
    u = ab.normalized()
    n = u.cross(view_dir)
    if n.length < 1e-6:          # bone points at the view: draw a circle
        n = u.orthogonal()
        n.normalize()
        w = u.cross(n)
        return [a + (n * math.cos(i / 48 * math.tau) + w * math.sin(i / 48 * math.tau)) * r for i in range(49)], None
    n.normalize()
    if shape == 'LINE':
        ext = u * max(ab.length, r) * 2.0
        return [a - ext + n * r, b + ext + n * r], [a - ext - n * r, b + ext - n * r]
    pts = [a + n * r, b + n * r]
    for i in range(1, seg):
        ang = math.pi * i / seg
        pts.append(b + (n * math.cos(ang) + u * math.sin(ang)) * r)
    pts += [b - n * r, a - n * r]
    for i in range(1, seg):
        ang = math.pi * i / seg
        pts.append(a + (-n * math.cos(ang) - u * math.sin(ang)) * r)
    pts.append(a + n * r)
    return pts, None


def draw_callback(op):
    try:
        st = op.st
        vm = op.rv3d.view_matrix.inverted()
        view_dir = -Vector(vm.col[2][:3]).normalized()
        shader = gpu.shader.from_builtin('UNIFORM_COLOR')
        gpu.state.blend_set('ALPHA')
        gpu.state.depth_test_set('NONE')
        gpu.state.line_width_set(2.0)

        def strip(pts, col):
            if not pts:
                return
            batch = batch_for_shader(shader, 'LINE_STRIP', {"pos": [tuple(p) for p in pts]})
            shader.uniform_float("color", col)
            batch.draw(shader)

        strip([st.a, st.b], (1.0, 0.85, 0.2, 1.0))
        if op.dragging and op.cur_radius > 1e-6:
            inner, outer = gradient_radii(op.cur_radius, op.smoothness)
            # red: end of full weight, blue: weight reaches zero
            for r, col in ((inner, (1.0, 0.3, 0.2, 0.9)), (outer, (0.3, 0.6, 1.0, 0.9))):
                if r > 1e-6:
                    p1, p2 = capsule_outline(st.a, st.b, r, view_dir, op.shape)
                    strip(p1, col)
                    strip(p2, col)

        gpu.state.line_width_set(1.0)
        gpu.state.blend_set('NONE')
    except ReferenceError:
        pass


# ----------------------------------------------------------------------------
# Toolbar tool
# ----------------------------------------------------------------------------

class BoneGradientTool(bpy.types.WorkSpaceTool):
    bl_space_type = 'VIEW_3D'
    bl_context_mode = 'PAINT_WEIGHT'
    bl_idname = "basiubins.bone_gradient"
    bl_label = "Bone Gradient"
    bl_description = ("Weight gradient radiating from the active bone body in all directions.\n"
                      "Hold LMB near the bone and drag outward, mouse wheel changes smoothness")
    bl_icon = "ops.paint.weight_gradient"
    bl_widget = None
    bl_keymap = (
        (OP_ID, {"type": 'LEFTMOUSE', "value": 'PRESS'}, None),
    )

    def draw_settings(context, layout, tool):
        props = tool.operator_properties(OP_ID)
        layout.prop(props, "mode", text="")
        layout.prop(props, "smoothness", slider=True)
        layout.prop(props, "shape", text="")
        layout.prop(props, "weight", slider=True)
        layout.prop(props, "strength", slider=True)
        layout.prop(props, "only_in_radius")
        layout.prop(props, "use_deformed")
        layout.prop(props, "normalize_after")


def register():
    bpy.utils.register_class(PAINT_OT_weight_bone_gradient)
    try:
        bpy.utils.register_tool(BoneGradientTool, after={"builtin.gradient"}, separator=False, group=False)
    except Exception as e:
        print("Bone Gradient: tool registration failed:", e)


def unregister():
    try:
        bpy.utils.unregister_tool(BoneGradientTool)
    except Exception:
        pass
    bpy.utils.unregister_class(PAINT_OT_weight_bone_gradient)


if __name__ == "__main__":
    register()
