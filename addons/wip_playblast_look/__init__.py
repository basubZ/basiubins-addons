bl_info = {
    "name": "WIP Playblast Look",
    "author": "Basiubins Animation Corp",
    "version": (1, 0, 0),
    "blender": (4, 2, 0),
    "location": "3D View > Sidebar > WIP Look",
    "description": "Clay viewport look with light wireframe and thick rig controls for WIP playblasts",
    "category": "3D View",
}

import json

import bpy
from bpy.props import BoolProperty, FloatProperty, FloatVectorProperty, StringProperty

BACKUP_KEY = "wip_look_backup"

SHADING_KEYS = (
    "type", "light", "studio_light", "color_type", "single_color", "show_xray",
    "show_specular_highlight", "show_cavity", "cavity_type",
    "curvature_ridge_factor", "curvature_valley_factor",
    "cavity_ridge_factor", "cavity_valley_factor",
    "show_shadows", "show_object_outline", "object_outline_color", "use_dof",
)
OVERLAY_KEYS = (
    "show_overlays", "show_floor", "show_axis_x", "show_axis_y", "show_axis_z",
    "show_extras", "show_cursor", "show_text", "show_bones",
    "show_wireframes", "wireframe_opacity", "wireframe_threshold",
)


# ----------------------------------------------------------------------------
# Preferences (the look itself)
# ----------------------------------------------------------------------------

def color_prop(name, default, size=3):
    return FloatVectorProperty(name=name, subtype='COLOR', size=size, min=0.0, max=1.0, default=default)


class WIPLOOK_Preferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    matcap: StringProperty(name="Matcap", default="basic_side.exr",
                           description="Matcap file name (as shown in the Matcap list)")
    base_color: color_prop("Base Color", (0.70, 0.76, 0.86))
    outline_color: color_prop("Outline Color", (0.03, 0.03, 0.05))
    background_color: color_prop("Background (World) Color", (0.62, 0.66, 0.74))

    cavity_world_ridge: FloatProperty(name="World Ridge", default=1.3, min=0.0, max=2.5)
    cavity_world_valley: FloatProperty(name="World Valley", default=0.8, min=0.0, max=2.5)
    cavity_screen_ridge: FloatProperty(name="Screen Ridge", default=1.5, min=0.0, max=2.0)
    cavity_screen_valley: FloatProperty(name="Screen Valley", default=0.7, min=0.0, max=2.0)

    wire_opacity: FloatProperty(name="Wireframe Opacity", default=0.22, min=0.0, max=1.0)
    wire_threshold: FloatProperty(name="Wireframe Threshold", default=1.0, min=0.0, max=1.0)

    bone_wire_width: FloatProperty(name="Control Line Width", default=3.5, min=1.0, max=16.0,
                                   description="Custom shape wire width for all pose bones")
    bones_in_front: BoolProperty(name="Bones In Front", default=False)

    theme_wire_color: color_prop("Theme Wire Color", (0.12, 0.12, 0.12))
    change_theme_wire: BoolProperty(
        name="Override Theme Wire Color", default=True,
        description="Temporarily recolor curves/wires in the theme (restored on Restore)")

    restore_after_render: BoolProperty(
        name="Restore After Render", default=True,
        description="Put everything back after the playblast is rendered")

    # internal: original theme wire color, kept in preferences so it survives file loads
    theme_saved: BoolProperty(default=False, options={'HIDDEN'})
    theme_wire_orig: color_prop("Original Theme Wire", (0.0, 0.0, 0.0))

    def draw(self, context):
        col = self.layout.column()
        box = col.box()
        box.label(text="Shading")
        box.prop(self, "matcap")
        box.prop(self, "base_color")
        box.prop(self, "outline_color")
        box.prop(self, "background_color")
        row = box.row(align=True)
        row.prop(self, "cavity_world_ridge")
        row.prop(self, "cavity_world_valley")
        row = box.row(align=True)
        row.prop(self, "cavity_screen_ridge")
        row.prop(self, "cavity_screen_valley")
        box = col.box()
        box.label(text="Overlays")
        row = box.row(align=True)
        row.prop(self, "wire_opacity")
        row.prop(self, "wire_threshold")
        box.prop(self, "bone_wire_width")
        box.prop(self, "bones_in_front")
        row = box.row()
        row.prop(self, "change_theme_wire")
        sub = row.row()
        sub.enabled = self.change_theme_wire
        sub.prop(self, "theme_wire_color", text="")
        col.prop(self, "restore_after_render")


def prefs(context):
    return context.preferences.addons[__package__].preferences


# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------

def to_json_value(v):
    if isinstance(v, (str, bool, int, float)):
        return v
    try:
        return [float(x) for x in v]
    except (TypeError, ValueError):
        return v


def find_view3d(context):
    """Returns (window, area). Prefers the current area, then a camera view, then the largest 3D view."""
    if context.area and context.area.type == 'VIEW_3D':
        return context.window, context.area
    best = None
    for win in context.window_manager.windows:
        for area in win.screen.areas:
            if area.type != 'VIEW_3D':
                continue
            is_cam = area.spaces[0].region_3d.view_perspective == 'CAMERA'
            key = (is_cam, area.width * area.height)
            if best is None or key > best[0]:
                best = (key, win, area)
    return (best[1], best[2]) if best else (None, None)


def area_id(window, area):
    return f"{window.screen.name}|{list(window.screen.areas).index(area)}"


def get_area_by_id(context, aid):
    screen_name, idx = aid.rsplit("|", 1)
    for win in context.window_manager.windows:
        if win.screen.name == screen_name:
            areas = list(win.screen.areas)
            idx = int(idx)
            if idx < len(areas) and areas[idx].type == 'VIEW_3D':
                return areas[idx]
    return None


def has_backup(scene):
    return BACKUP_KEY in scene.keys()


def armatures(scene):
    return [o for o in scene.objects if o.type == 'ARMATURE']


def try_set(owner, attr, value):
    try:
        setattr(owner, attr, value)
        return True
    except (AttributeError, TypeError, ValueError, RuntimeError):
        return False


# ----------------------------------------------------------------------------
# Apply / restore
# ----------------------------------------------------------------------------

def make_backup(context, window, area):
    scene = context.scene
    sp = area.spaces[0]
    data = {
        "area": area_id(window, area),
        "shading": {k: to_json_value(getattr(sp.shading, k)) for k in SHADING_KEYS if hasattr(sp.shading, k)},
        "overlay": {k: to_json_value(getattr(sp.overlay, k)) for k in OVERLAY_KEYS if hasattr(sp.overlay, k)},
        "film_transparent": scene.render.film_transparent,
        "world_color": to_json_value(scene.world.color) if scene.world else None,
        "armatures": {},
    }
    for ob in armatures(scene):
        entry = {"in_front": ob.show_in_front, "widths": {}}
        if ob.pose:
            for pb in ob.pose.bones:
                if hasattr(pb, "custom_shape_wire_width"):
                    entry["widths"][pb.name] = pb.custom_shape_wire_width
        data["armatures"][ob.name] = entry
    scene[BACKUP_KEY] = json.dumps(data)


def apply_look(context, window, area):
    p = prefs(context)
    scene = context.scene
    if not has_backup(scene):
        make_backup(context, window, area)

    sp = area.spaces[0]
    sh = sp.shading
    sh.type = 'SOLID'
    sh.light = 'MATCAP'
    matcaps = {l.name for l in context.preferences.studio_lights if l.type == 'MATCAP'}
    if p.matcap in matcaps:
        sh.studio_light = p.matcap
    sh.color_type = 'SINGLE'
    sh.single_color = p.base_color
    sh.show_xray = False
    sh.show_specular_highlight = False
    sh.show_cavity = True
    sh.cavity_type = 'BOTH'
    sh.cavity_ridge_factor = p.cavity_world_ridge
    sh.cavity_valley_factor = p.cavity_world_valley
    sh.curvature_ridge_factor = p.cavity_screen_ridge
    sh.curvature_valley_factor = p.cavity_screen_valley
    sh.show_shadows = False
    sh.show_object_outline = True
    sh.object_outline_color = p.outline_color
    sh.use_dof = False

    ov = sp.overlay
    ov.show_overlays = True
    ov.show_floor = False
    ov.show_axis_x = ov.show_axis_y = ov.show_axis_z = False
    ov.show_extras = False
    ov.show_cursor = False
    ov.show_text = False
    ov.show_bones = True
    ov.show_wireframes = True
    ov.wireframe_opacity = p.wire_opacity
    ov.wireframe_threshold = p.wire_threshold

    # H264 has no alpha: a transparent film turns the background black
    scene.render.film_transparent = False
    if scene.world:
        try_set(scene.world, "color", p.background_color)

    for ob in armatures(scene):
        try_set(ob, "show_in_front", p.bones_in_front)
        if ob.pose:
            for pb in ob.pose.bones:
                if hasattr(pb, "custom_shape_wire_width"):
                    try_set(pb, "custom_shape_wire_width", p.bone_wire_width)

    if p.change_theme_wire:
        theme = context.preferences.themes[0].view_3d
        if not p.theme_saved:
            p.theme_wire_orig = tuple(theme.wire)
            p.theme_saved = True
        theme.wire = p.theme_wire_color

    area.tag_redraw()


def restore_theme(context):
    p = prefs(context)
    if p.theme_saved:
        context.preferences.themes[0].view_3d.wire = p.theme_wire_orig
        p.theme_saved = False


def restore_look(context):
    scene = context.scene
    restore_theme(context)
    if not has_backup(scene):
        return False
    data = json.loads(scene[BACKUP_KEY])

    area = get_area_by_id(context, data["area"])
    if area:
        sp = area.spaces[0]
        # 'type'/'light' first so dependent values are accepted
        for k in ("type", "light"):
            if k in data["shading"]:
                try_set(sp.shading, k, data["shading"][k])
        for k, v in data["shading"].items():
            try_set(sp.shading, k, v)
        for k, v in data["overlay"].items():
            try_set(sp.overlay, k, v)
        area.tag_redraw()

    scene.render.film_transparent = data["film_transparent"]
    if scene.world and data["world_color"] is not None:
        try_set(scene.world, "color", data["world_color"])

    for name, entry in data["armatures"].items():
        ob = scene.objects.get(name)
        if not ob:
            continue
        try_set(ob, "show_in_front", entry["in_front"])
        if ob.pose:
            for bname, w in entry["widths"].items():
                pb = ob.pose.bones.get(bname)
                if pb:
                    try_set(pb, "custom_shape_wire_width", w)

    del scene[BACKUP_KEY]
    return True


# ----------------------------------------------------------------------------
# Operators
# ----------------------------------------------------------------------------

class WIPLOOK_OT_apply(bpy.types.Operator):
    bl_idname = "view3d.wip_look_apply"
    bl_label = "Apply WIP Look"
    bl_description = "Apply the WIP playblast look to this 3D view (originals are backed up)"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        win, area = find_view3d(context)
        if not area:
            self.report({'ERROR'}, "No 3D Viewport found")
            return {'CANCELLED'}
        apply_look(context, win, area)
        return {'FINISHED'}


class WIPLOOK_OT_restore(bpy.types.Operator):
    bl_idname = "view3d.wip_look_restore"
    bl_label = "Restore Original"
    bl_description = "Put back the viewport, bones, world and theme as they were before Apply"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        if not restore_look(context):
            self.report({'INFO'}, "Nothing to restore in this scene (theme restored if it was changed)")
        return {'FINISHED'}


class WIPLOOK_OT_render(bpy.types.Operator):
    bl_idname = "render.wip_playblast"
    bl_label = "Render WIP Playblast"
    bl_description = ("Apply the WIP look, render the viewport animation to the scene output path, "
                      "then restore (if enabled in preferences)")

    def execute(self, context):
        win, area = find_view3d(context)
        if not area:
            self.report({'ERROR'}, "No 3D Viewport found")
            return {'CANCELLED'}
        p = prefs(context)
        was_applied = has_backup(context.scene)
        apply_look(context, win, area)
        region = next(r for r in area.regions if r.type == 'WINDOW')
        try:
            with context.temp_override(window=win, area=area, region=region):
                bpy.ops.render.opengl(animation=True, view_context=True)
        finally:
            if p.restore_after_render and not was_applied:
                restore_look(context)
        s = context.scene
        self.report({'INFO'}, "Playblast written: " + bpy.path.abspath(s.render.frame_path(frame=s.frame_start)))
        return {'FINISHED'}


# ----------------------------------------------------------------------------
# UI
# ----------------------------------------------------------------------------

class WIPLOOK_PT_panel(bpy.types.Panel):
    bl_label = "WIP Playblast Look"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "WIP Look"

    def draw(self, context):
        layout = self.layout
        p = prefs(context)
        applied = has_backup(context.scene)

        col = layout.column(align=True)
        row = col.row(align=True)
        row.operator(WIPLOOK_OT_apply.bl_idname, icon='SHADING_SOLID')
        sub = row.row(align=True)
        sub.enabled = applied or p.theme_saved
        sub.operator(WIPLOOK_OT_restore.bl_idname, text="Restore", icon='LOOP_BACK')
        col.separator()
        col.operator(WIPLOOK_OT_render.bl_idname, icon='RENDER_ANIMATION')
        col.prop(p, "restore_after_render")

        box = layout.box()
        box.label(text="Look", icon='MATERIAL')
        box.prop(p, "base_color", text="Color")
        box.prop(p, "background_color", text="Background")
        box.prop(p, "wire_opacity", slider=True)
        box.prop(p, "bone_wire_width")
        box.prop(p, "bones_in_front")

        out = context.scene.render.filepath
        layout.label(text="Output: " + (bpy.path.basename(out) or out or "(not set)"), icon='FILE_MOVIE')
        if applied:
            layout.label(text="Look is applied (originals backed up)", icon='INFO')


classes = (
    WIPLOOK_Preferences,
    WIPLOOK_OT_apply,
    WIPLOOK_OT_restore,
    WIPLOOK_OT_render,
    WIPLOOK_PT_panel,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
