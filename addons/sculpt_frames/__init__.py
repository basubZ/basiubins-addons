# SPDX-License-Identifier: GPL-3.0-or-later
"""Sculpt Frames: frame-by-frame sculpting with shape keys.

Each sculpt frame is a shape key named ``SF_<frame>``. Its value is keyed
with constant interpolation: 1 from its frame until the next sculpt frame,
0 elsewhere. On frame change the active shape key follows the playhead, so
sculpting always edits the drawing visible on the current frame.
"""

import re

import bpy
from bpy.app.handlers import persistent

PREFIX = "SF_"
NAME_RE = re.compile(r"^SF_(-?\d+)$")
OBJ_FLAG = "sculpt_frames"


# ---------------------------------------------------------------- helpers

def key_name(frame):
    return f"{PREFIX}{frame:04d}" if frame >= 0 else f"{PREFIX}{frame}"


def sculpt_keys(obj):
    """Sorted list of (frame, key_block) for an object's sculpt frames."""
    if obj is None or obj.type != 'MESH' or obj.data.shape_keys is None:
        return []
    out = []
    for kb in obj.data.shape_keys.key_blocks:
        m = NAME_RE.match(kb.name)
        if m:
            out.append((int(m.group(1)), kb))
    out.sort(key=lambda x: x[0])
    return out


def key_at(obj, frame):
    """Key block visible at `frame` (the last one starting at or before it)."""
    found = None
    for f, kb in sculpt_keys(obj):
        if f <= frame:
            found = kb
        else:
            break
    return found


def get_fcurves(id_data):
    ad = id_data.animation_data
    if ad is None or ad.action is None:
        return None
    act = ad.action
    # Blender 4.4+: slotted actions / channelbags
    if hasattr(ad, "action_slot") and hasattr(act, "layers"):
        try:
            from bpy_extras import anim_utils
            cb = anim_utils.action_get_channelbag_for_slot(act, ad.action_slot)
            if cb is not None:
                return cb.fcurves
            return None
        except (ImportError, AttributeError):
            pass
    return getattr(act, "fcurves", None)


def rebuild_animation(obj):
    """Re-key every SF_ shape key so exactly one is visible per frame range."""
    key = obj.data.shape_keys
    items = sculpt_keys(obj)
    if key is None:
        return

    # drop old SF_ curves
    fcurves = get_fcurves(key)
    if fcurves is not None:
        for fc in [fc for fc in fcurves
                   if fc.data_path.startswith('key_blocks["' + PREFIX)]:
            fcurves.remove(fc)

    for i, (f, kb) in enumerate(items):
        points = [(f - 1, 0.0), (f, 1.0)]
        if i + 1 < len(items):
            points.append((items[i + 1][0], 0.0))
        for frame, val in points:
            kb.value = val
            kb.keyframe_insert("value", frame=frame)

    fcurves = get_fcurves(key)
    if fcurves is not None:
        for fc in fcurves:
            if fc.data_path.startswith('key_blocks["' + PREFIX):
                for kp in fc.keyframe_points:
                    kp.interpolation = 'CONSTANT'
                fc.update()


def sync_active(obj, frame):
    if obj is None or not obj.get(OBJ_FLAG):
        return
    kb = key_at(obj, frame)
    keys = obj.data.shape_keys
    if keys is None:
        return
    idx = keys.key_blocks.find(kb.name) if kb else 0
    if idx >= 0 and obj.active_shape_key_index != idx:
        obj.active_shape_key_index = idx


def refresh(context, obj):
    scene = context.scene
    scene.frame_set(scene.frame_current)
    sync_active(obj, scene.frame_current)
    obj.data.update()
    for area in context.screen.areas if context.screen else []:
        area.tag_redraw()


def mesh_poll(context):
    obj = context.active_object
    return obj is not None and obj.type == 'MESH'


# ---------------------------------------------------------------- handler

@persistent
def on_frame_change(scene, depsgraph=None):
    if not scene.sculpt_frames_auto_switch:
        return
    frame = scene.frame_current
    for obj in scene.objects:
        if obj.type == 'MESH' and obj.get(OBJ_FLAG):
            sync_active(obj, frame)


# ---------------------------------------------------------------- operators

class SCULPTFRAMES_OT_add(bpy.types.Operator):
    """Add a sculpt frame (shape key) at the current frame"""
    bl_idname = "sculpt_frames.add"
    bl_label = "Add Sculpt Frame"
    bl_options = {'REGISTER', 'UNDO'}

    from_basis: bpy.props.BoolProperty(
        name="From Basis",
        description="Start the new frame from the base mesh instead of "
                    "copying the drawing visible now",
        default=False,
    )

    @classmethod
    def poll(cls, context):
        return mesh_poll(context)

    def execute(self, context):
        obj = context.active_object
        frame = context.scene.frame_current
        name = key_name(frame)

        if obj.data.shape_keys is None:
            obj.shape_key_add(name="Basis", from_mix=False)

        existing = obj.data.shape_keys.key_blocks.get(name)
        if existing:
            obj.active_shape_key_index = obj.data.shape_keys.key_blocks.find(name)
            self.report({'INFO'}, f"Frame {frame} already has a sculpt key")
            return {'CANCELLED'}

        # make sure mix reflects the current frame before copying it
        context.scene.frame_set(frame)
        kb = obj.shape_key_add(name=name, from_mix=not self.from_basis)
        kb.value = 1.0
        obj[OBJ_FLAG] = True
        rebuild_animation(obj)
        refresh(context, obj)
        obj.active_shape_key_index = obj.data.shape_keys.key_blocks.find(name)
        self.report({'INFO'}, f"Sculpt frame {frame} added")
        return {'FINISHED'}


class SCULPTFRAMES_OT_remove(bpy.types.Operator):
    """Delete the sculpt frame on the current frame"""
    bl_idname = "sculpt_frames.remove"
    bl_label = "Remove Sculpt Frame"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return mesh_poll(context) and bool(sculpt_keys(context.active_object))

    def execute(self, context):
        obj = context.active_object
        frame = context.scene.frame_current
        kb = obj.data.shape_keys.key_blocks.get(key_name(frame))
        if kb is None:
            self.report({'WARNING'}, f"No sculpt frame exactly on frame {frame}")
            return {'CANCELLED'}
        obj.shape_key_remove(kb)
        rebuild_animation(obj)
        refresh(context, obj)
        return {'FINISHED'}


class SCULPTFRAMES_OT_jump(bpy.types.Operator):
    """Jump to the previous / next sculpt frame"""
    bl_idname = "sculpt_frames.jump"
    bl_label = "Jump to Sculpt Frame"

    next: bpy.props.BoolProperty(default=True)

    @classmethod
    def poll(cls, context):
        return mesh_poll(context) and bool(sculpt_keys(context.active_object))

    def execute(self, context):
        cur = context.scene.frame_current
        frames = [f for f, _ in sculpt_keys(context.active_object)]
        target = (min((f for f in frames if f > cur), default=None) if self.next
                  else max((f for f in frames if f < cur), default=None))
        if target is None:
            return {'CANCELLED'}
        context.scene.frame_set(target)
        return {'FINISHED'}


class SCULPTFRAMES_OT_goto(bpy.types.Operator):
    """Go to this sculpt frame"""
    bl_idname = "sculpt_frames.goto"
    bl_label = "Go to Sculpt Frame"

    frame: bpy.props.IntProperty()

    def execute(self, context):
        context.scene.frame_set(self.frame)
        return {'FINISHED'}


class SCULPTFRAMES_OT_rebuild(bpy.types.Operator):
    """Re-key sculpt frames (after renaming or moving shape keys by hand)"""
    bl_idname = "sculpt_frames.rebuild"
    bl_label = "Rebuild Timing"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return mesh_poll(context) and bool(sculpt_keys(context.active_object))

    def execute(self, context):
        obj = context.active_object
        obj[OBJ_FLAG] = True
        rebuild_animation(obj)
        refresh(context, obj)
        return {'FINISHED'}


# ---------------------------------------------------------------- UI

class SCULPTFRAMES_PT_panel(bpy.types.Panel):
    bl_label = "Sculpt Frames"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Sculpt Frames"

    def draw(self, context):
        layout = self.layout
        obj = context.active_object
        if obj is None or obj.type != 'MESH':
            layout.label(text="Select a mesh")
            return

        row = layout.row(align=True)
        row.scale_y = 1.4
        row.operator("sculpt_frames.jump", text="", icon='TRIA_LEFT').next = False
        row.operator("sculpt_frames.add", text="Add Frame", icon='ADD')
        row.operator("sculpt_frames.remove", text="", icon='REMOVE')
        row.operator("sculpt_frames.jump", text="", icon='TRIA_RIGHT').next = True

        layout.operator("sculpt_frames.add", text="Add Blank (from Basis)",
                        icon='MESH_DATA').from_basis = True
        layout.prop(context.scene, "sculpt_frames_auto_switch")

        items = sculpt_keys(obj)
        if not items:
            layout.label(text="Press + in Sculpt Mode", icon='INFO')
            return

        cur_kb = key_at(obj, context.scene.frame_current)
        col = layout.column(align=True)
        for f, kb in items:
            r = col.row(align=True)
            op = r.operator("sculpt_frames.goto", text=f"Frame {f}",
                            depress=(kb == cur_kb),
                            icon='KEYFRAME_HLT' if kb == cur_kb else 'KEYFRAME')
            op.frame = f
        layout.operator("sculpt_frames.rebuild", icon='FILE_REFRESH')


# ---------------------------------------------------------------- register

classes = (
    SCULPTFRAMES_OT_add,
    SCULPTFRAMES_OT_remove,
    SCULPTFRAMES_OT_jump,
    SCULPTFRAMES_OT_goto,
    SCULPTFRAMES_OT_rebuild,
    SCULPTFRAMES_PT_panel,
)

addon_keymaps = []


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.sculpt_frames_auto_switch = bpy.props.BoolProperty(
        name="Follow Playhead",
        description="Make the shape key visible on the current frame the "
                    "active one, so sculpting edits it",
        default=True,
    )
    if on_frame_change not in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.append(on_frame_change)

    kc = bpy.context.window_manager.keyconfigs.addon
    if kc:
        # "+" key (= / Shift+=) adds a frame, "-" removes it; Sculpt Mode only
        km = kc.keymaps.new(name="Sculpt", space_type='EMPTY')
        for shift in (False, True):
            kmi = km.keymap_items.new("sculpt_frames.add", 'EQUAL', 'PRESS',
                                      shift=shift)
            addon_keymaps.append((km, kmi))
        kmi = km.keymap_items.new("sculpt_frames.remove", 'MINUS', 'PRESS')
        addon_keymaps.append((km, kmi))


def unregister():
    for km, kmi in addon_keymaps:
        km.keymap_items.remove(kmi)
    addon_keymaps.clear()
    if on_frame_change in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.remove(on_frame_change)
    del bpy.types.Scene.sculpt_frames_auto_switch
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
