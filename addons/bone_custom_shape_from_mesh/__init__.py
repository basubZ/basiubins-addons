bl_info = {
    "name": "Bone Custom Shape from Mesh",
    "author": "Basiubins Animation Corp",
    "version": (1, 2, 0),
    "blender": (4, 2, 0),
    "location": "Pose Mode > Right-click / Pose menu / Bone > Viewport Display > Custom Shape",
    "description": "Assign a mesh as a bone custom shape, edit the shape, mirror shapes between L/R bones",
    "category": "Rigging",
}

import bpy
import bmesh
from mathutils import Matrix, Vector, kdtree

# Keys stored on the shape mesh so we can return to the bone afterwards
K_ARM = "_bcs_ret_arm"
K_BONE = "_bcs_ret_bone"
K_HIDDEN = "_bcs_was_hidden"
K_HIDE_VP = "_bcs_was_hide_viewport"
K_HIDE_SEL = "_bcs_was_hide_select"
K_TMP_LINK = "_bcs_tmp_linked"
K_MIRROR_OF = "_bcs_mirror_of"

_MX = Matrix.Diagonal((-1.0, 1.0, 1.0, 1.0))


def _get_armature_and_bones(context):
    arm = context.active_object
    if arm is None or arm.type != 'ARMATURE':
        return None, []
    if context.mode == 'POSE':
        bones = list(context.selected_pose_bones or [])
        if not bones and context.active_pose_bone:
            bones = [context.active_pose_bone]
    else:
        active = arm.data.bones.active
        bones = [arm.pose.bones[active.name]] if active else []
    return arm, bones


def _get_mesh(context, arm):
    for ob in context.selected_objects:
        if ob is not arm and ob.type == 'MESH':
            return ob
    return None


def _active_pose_bone(context):
    arm = context.active_object
    if arm is None or arm.type != 'ARMATURE':
        return None, None
    pb = context.active_pose_bone
    if pb is None and arm.data.bones.active:
        pb = arm.pose.bones.get(arm.data.bones.active.name)
    return arm, pb


def _select_bone(arm, name):
    arm.data.bones.active = arm.data.bones[name]
    pb = arm.pose.bones[name]
    try:
        pb.select = True          # 5.x
    except AttributeError:
        pb.bone.select = True     # 4.x


def _deselect_all_objects(context):
    for ob in list(context.selected_objects):
        ob.select_set(False)


# ---------------------------------------------------------------------------
# Mesh -> Custom Shape
# ---------------------------------------------------------------------------

class POSE_OT_custom_shape_from_mesh(bpy.types.Operator):
    """Select the mesh, then the armature (active), pick the bone(s) in Pose Mode and run"""
    bl_idname = "pose.custom_shape_from_mesh"
    bl_label = "Mesh to Custom Shape"
    bl_options = {'REGISTER', 'UNDO'}

    keep_placement: bpy.props.BoolProperty(
        name="Keep Placement",
        description="The shape stays exactly where the mesh is now (via the custom shape Translation/Rotation/Scale). "
                    "Off: default Blender behavior, the mesh is drawn in bone space",
        default=True,
    )
    hide_mesh: bpy.props.BoolProperty(
        name="Hide Mesh",
        description="Hide the widget mesh in the viewport and in renders",
        default=True,
    )

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return ob is not None and ob.type == 'ARMATURE' and context.mode in {'POSE', 'OBJECT'}

    def execute(self, context):
        arm, bones = _get_armature_and_bones(context)
        if not bones:
            self.report({'ERROR'}, "No active/selected bone")
            return {'CANCELLED'}
        mesh = _get_mesh(context, arm)
        if mesh is None:
            self.report({'ERROR'}, "No mesh selected (select the mesh, then the armature)")
            return {'CANCELLED'}

        context.view_layer.update()
        for pb in bones:
            pb.custom_shape = mesh
            if self.keep_placement:
                pb.use_custom_shape_bone_size = False
                bone_world = arm.matrix_world @ pb.matrix
                offset = bone_world.inverted_safe() @ mesh.matrix_world
                loc, rot, scale = offset.decompose()
                pb.custom_shape_translation = loc
                pb.custom_shape_rotation_euler = rot.to_euler('XYZ')
                pb.custom_shape_scale_xyz = scale
            else:
                pb.use_custom_shape_bone_size = True
                pb.custom_shape_translation = (0.0, 0.0, 0.0)
                pb.custom_shape_rotation_euler = (0.0, 0.0, 0.0)
                pb.custom_shape_scale_xyz = (1.0, 1.0, 1.0)

        if self.hide_mesh:
            mesh.hide_render = True
            try:
                mesh.hide_set(True)
            except RuntimeError:
                mesh.hide_viewport = True

        names = ", ".join(pb.name for pb in bones)
        self.report({'INFO'}, f"{mesh.name} -> {names}")
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Edit custom shape / back to bone
# ---------------------------------------------------------------------------

class POSE_OT_edit_custom_shape(bpy.types.Operator):
    """Enter Edit Mode on the active bone's custom shape (even if it is hidden)"""
    bl_idname = "pose.edit_custom_shape"
    bl_label = "Edit Custom Shape"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        arm, pb = _active_pose_bone(context)
        return pb is not None and pb.custom_shape is not None and context.mode in {'POSE', 'OBJECT'}

    def execute(self, context):
        arm, pb = _active_pose_bone(context)
        shape = pb.custom_shape
        if shape.type != 'MESH':
            self.report({'ERROR'}, f"{shape.name} is not a mesh")
            return {'CANCELLED'}
        if shape.library or (shape.data and shape.data.library):
            self.report({'ERROR'}, f"{shape.name} is linked and cannot be edited")
            return {'CANCELLED'}

        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        vl = context.view_layer
        shape[K_ARM] = arm.name
        shape[K_BONE] = pb.name
        shape[K_HIDE_VP] = shape.hide_viewport
        shape[K_HIDE_SEL] = shape.hide_select
        shape[K_TMP_LINK] = False
        in_vl = vl.objects.get(shape.name) is not None
        shape[K_HIDDEN] = shape.hide_get() if in_vl else False

        shape.hide_viewport = False
        shape.hide_select = False
        if in_vl:
            shape.hide_set(False)

        # Mesh lives in an excluded/hidden collection: temporarily link it to the scene root
        if not in_vl or not shape.visible_get():
            context.scene.collection.objects.link(shape)
            shape[K_TMP_LINK] = True
            shape.hide_set(False)

        _deselect_all_objects(context)
        shape.select_set(True)
        vl.objects.active = shape
        bpy.ops.object.mode_set(mode='EDIT')
        return {'FINISHED'}


class OBJECT_OT_custom_shape_back_to_bone(bpy.types.Operator):
    """Leave the shape's Edit Mode and return to Pose Mode on the same bone"""
    bl_idname = "object.custom_shape_back_to_bone"
    bl_label = "Back to Bone"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return ob is not None and K_ARM in ob

    def execute(self, context):
        shape = context.active_object
        arm = bpy.data.objects.get(shape[K_ARM])
        bone_name = shape.get(K_BONE)

        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        if shape.get(K_TMP_LINK) and shape.name in context.scene.collection.objects:
            context.scene.collection.objects.unlink(shape)
        vl = context.view_layer
        if vl.objects.get(shape.name) is not None:
            shape.select_set(False)
            if shape.get(K_HIDDEN):
                shape.hide_set(True)
        shape.hide_viewport = bool(shape.get(K_HIDE_VP, False))
        shape.hide_select = bool(shape.get(K_HIDE_SEL, False))
        for k in (K_ARM, K_BONE, K_HIDDEN, K_HIDE_VP, K_HIDE_SEL, K_TMP_LINK):
            if k in shape:
                del shape[k]

        if arm is None or vl.objects.get(arm.name) is None:
            self.report({'WARNING'}, "Armature not found, staying in Object Mode")
            return {'FINISHED'}

        _deselect_all_objects(context)
        arm.select_set(True)
        vl.objects.active = arm
        bpy.ops.object.mode_set(mode='POSE')
        if bone_name and bone_name in arm.pose.bones:
            _select_bone(arm, bone_name)
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Symmetrize custom shape
# ---------------------------------------------------------------------------

def _shape_offset(pb, ref_bone):
    s = Vector(pb.custom_shape_scale_xyz)
    if pb.use_custom_shape_bone_size:
        s = s * ref_bone.length
    return (Matrix.Translation(pb.custom_shape_translation)
            @ pb.custom_shape_rotation_euler.to_matrix().to_4x4()
            @ Matrix.Diagonal((s.x, s.y, s.z, 1.0)))


def _mesh_is_x_symmetric(me):
    n = len(me.vertices)
    if n == 0:
        return True
    size = max((max(abs(c) for c in v.co) for v in me.vertices), default=1.0) or 1.0
    tol = size * 1e-4
    kd = kdtree.KDTree(n)
    for i, v in enumerate(me.vertices):
        kd.insert(v.co, i)
    kd.balance()
    for v in me.vertices:
        _co, _i, dist = kd.find(Vector((-v.co.x, v.co.y, v.co.z)))
        if dist > tol:
            return False
    return True


def _mirrored_mesh_data(me):
    new = me.copy()
    new.transform(_MX)
    bm = bmesh.new()
    bm.from_mesh(new)
    bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bm.to_mesh(new)
    bm.free()
    return new


class POSE_OT_symmetrize_custom_shape(bpy.types.Operator):
    """Copy the custom shape from the mirrored bone (.L/.R) and mirror it"""
    bl_idname = "pose.symmetrize_custom_shape"
    bl_label = "Symmetrize Custom Shape"
    bl_options = {'REGISTER', 'UNDO'}

    direction: bpy.props.EnumProperty(
        name="Direction",
        items=(
            ('FROM_MIRROR', "From Mirror to Selected", "Selected bones get the mirrored shape of their counterpart"),
            ('TO_MIRROR', "From Selected to Mirror", "Shapes of the selected bones are mirrored onto their counterparts"),
        ),
        default='FROM_MIRROR',
    )

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return ob is not None and ob.type == 'ARMATURE' and context.mode == 'POSE'

    def execute(self, context):
        arm = context.active_object
        bones = list(context.selected_pose_bones or [])
        if not bones and context.active_pose_bone:
            bones = [context.active_pose_bone]
        if not bones:
            self.report({'ERROR'}, "No bones selected")
            return {'CANCELLED'}

        pairs, skipped = [], []
        for pb in bones:
            other = arm.pose.bones.get(bpy.utils.flip_name(pb.name))
            if other is None or other == pb:
                skipped.append(pb.name)
                continue
            src, dst = (other, pb) if self.direction == 'FROM_MIRROR' else (pb, other)
            if src.custom_shape is None:
                skipped.append(src.name)
                continue
            pairs.append((src, dst))

        done = []
        for src, dst in pairs:
            self._mirror(context, arm, src, dst)
            done.append(dst.name)

        if not done:
            self.report({'WARNING'}, "Nothing to symmetrize (no .L/.R counterpart or the source has no shape)")
            return {'CANCELLED'}
        msg = f"Done: {', '.join(done)}"
        if skipped:
            msg += f" | skipped: {', '.join(skipped)}"
        self.report({'INFO'}, msg)
        return {'FINISHED'}

    def _mirror(self, context, arm, src, dst):
        shape = src.custom_shape
        src_ref = src.custom_shape_transform or src
        dst_ref_name = bpy.utils.flip_name(src_ref.name)
        dst_ref = arm.pose.bones.get(dst_ref_name, dst)

        # Everything in rest pose, armature space
        src_disp = src_ref.bone.matrix_local @ _shape_offset(src, src_ref.bone)
        x = dst_ref.bone.matrix_local.inverted_safe() @ _MX @ src_disp @ _MX

        if shape.type == 'MESH' and _mesh_is_x_symmetric(shape.data):
            new_shape = shape
        else:
            new_me = _mirrored_mesh_data(shape.data)
            cur = dst.custom_shape
            if cur is not None and cur is not shape and cur.get(K_MIRROR_OF) and cur.type == 'MESH':
                old = cur.data
                cur.data = new_me
                if old.users == 0:
                    bpy.data.meshes.remove(old)
                new_shape = cur
            else:
                new_shape = shape.copy()
                new_shape.data = new_me
                for k in (K_ARM, K_BONE, K_HIDDEN, K_HIDE_VP, K_HIDE_SEL, K_TMP_LINK):
                    if k in new_shape:
                        del new_shape[k]
                flipped = bpy.utils.flip_name(shape.name)
                new_shape.name = flipped if flipped != shape.name else shape.name + "_mirror"
                new_me.name = new_shape.name
                cols = shape.users_collection or (context.scene.collection,)
                for c in cols:
                    c.objects.link(new_shape)
                new_shape.hide_render = shape.hide_render
                if context.view_layer.objects.get(new_shape.name) and context.view_layer.objects.get(shape.name):
                    new_shape.hide_set(shape.hide_get())
            new_shape[K_MIRROR_OF] = shape.name
            new_shape.matrix_world = arm.matrix_world @ dst_ref.bone.matrix_local @ x

        dst.custom_shape = new_shape
        dst.custom_shape_transform = dst_ref if src.custom_shape_transform else None
        dst.use_custom_shape_bone_size = False
        loc, rot, scale = x.decompose()
        dst.custom_shape_translation = loc
        dst.custom_shape_rotation_euler = rot.to_euler('XYZ')
        dst.custom_shape_scale_xyz = scale
        if hasattr(src, "custom_shape_wire_width"):
            dst.custom_shape_wire_width = src.custom_shape_wire_width
        if hasattr(src.bone, "show_wire"):
            dst.bone.show_wire = src.bone.show_wire
        elif hasattr(src, "show_wire"):
            dst.show_wire = src.show_wire


# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------

def _menu_pose(self, context):
    self.layout.separator()
    self.layout.operator(POSE_OT_custom_shape_from_mesh.bl_idname, icon='MESH_DATA')
    self.layout.operator(POSE_OT_edit_custom_shape.bl_idname, icon='EDITMODE_HLT')
    self.layout.operator(POSE_OT_symmetrize_custom_shape.bl_idname, icon='MOD_MIRROR')


def _menu_back(self, context):
    ob = context.active_object
    if ob is not None and K_ARM in ob:
        self.layout.separator()
        self.layout.operator(OBJECT_OT_custom_shape_back_to_bone.bl_idname, icon='BONE_DATA')


def _header_back(self, context):
    ob = context.active_object
    if ob is not None and K_ARM in ob:
        self.layout.operator(OBJECT_OT_custom_shape_back_to_bone.bl_idname, icon='BONE_DATA')


_CLASSES = (
    POSE_OT_custom_shape_from_mesh,
    POSE_OT_edit_custom_shape,
    OBJECT_OT_custom_shape_back_to_bone,
    POSE_OT_symmetrize_custom_shape,
)
_MENUS = (
    ("VIEW3D_MT_pose_context_menu", _menu_pose),
    ("VIEW3D_MT_pose", _menu_pose),
    ("BONE_PT_display_custom_shape", _menu_pose),
    ("VIEW3D_MT_edit_mesh_context_menu", _menu_back),
    ("VIEW3D_MT_object_context_menu", _menu_back),
    ("VIEW3D_HT_tool_header", _header_back),
)


def register():
    for c in _CLASSES:
        bpy.utils.register_class(c)
    for name, fn in _MENUS:
        t = getattr(bpy.types, name, None)
        if t:
            t.append(fn)


def unregister():
    for name, fn in _MENUS:
        t = getattr(bpy.types, name, None)
        if t:
            try:
                t.remove(fn)
            except Exception:
                pass
    for c in reversed(_CLASSES):
        bpy.utils.unregister_class(c)


if __name__ == "__main__":
    register()
