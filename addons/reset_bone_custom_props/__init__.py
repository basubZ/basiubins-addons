bl_info = {
    "name": "Reset Bone Custom Properties",
    "author": "Basiubins Animation Corp",
    "version": (1, 0, 0),
    "blender": (4, 2, 0),
    "location": "Pose Mode > Alt+T  |  Pose > Clear Transform",
    "description": "Сбрасывает кастом проперти костей к дефолтным значениям",
    "category": "Animation",
}

import bpy
import rna_keymap_ui
from bpy.props import BoolProperty

addon_keymaps = []


def _get_default(owner, key):
    """Дефолт из настроек проперти (то, что задаётся в Edit Property)."""
    try:
        return owner.id_properties_ui(key).as_dict().get("default", None)
    except Exception:
        # группы, ссылки на ID и т.п. — дефолта нет
        return None


def _reset_owner(owner, keyframe, group_name):
    changed = 0
    for key in list(owner.keys()):
        default = _get_default(owner, key)
        if default is None:
            continue

        val = owner[key]
        try:
            if hasattr(val, "to_list"):  # массив (вектор, цвет и т.п.)
                cur = val.to_list()
                if isinstance(default, (list, tuple)):
                    new = list(default)
                    if len(new) != len(cur):
                        continue
                else:
                    new = [default] * len(cur)
                if cur == new:
                    continue
                owner[key] = new
            else:
                if val == default:
                    continue
                owner[key] = default
        except Exception:
            continue

        changed += 1
        if keyframe:
            try:
                owner.keyframe_insert(
                    data_path='["%s"]' % bpy.utils.escape_identifier(key),
                    group=group_name,
                )
            except Exception:
                pass
    return changed


class POSE_OT_reset_custom_props(bpy.types.Operator):
    """Сбросить кастом проперти костей к дефолту"""
    bl_idname = "pose.reset_custom_props_default"
    bl_label = "Reset Custom Properties"
    bl_options = {'REGISTER', 'UNDO'}

    only_selected: BoolProperty(
        name="Only Selected",
        description="Только выделенные кости (иначе — все кости арматуры)",
        default=True,
    )

    @classmethod
    def poll(cls, context):
        return context.mode == 'POSE'

    def execute(self, context):
        if self.only_selected:
            bones = list(context.selected_pose_bones or [])
        else:
            bones = [pb for ob in context.objects_in_mode if ob.type == 'ARMATURE'
                     for pb in ob.pose.bones]

        if not bones:
            self.report({'WARNING'}, "Нет костей")
            return {'CANCELLED'}

        keyframe = context.scene.tool_settings.use_keyframe_insert_auto
        total = 0
        touched_objects = set()
        for pb in bones:
            n = _reset_owner(pb, keyframe, pb.name)
            if n:
                total += n
                touched_objects.add(pb.id_data)

        for ob in touched_objects:
            ob.update_tag()
        for area in context.screen.areas:
            area.tag_redraw()

        self.report({'INFO'}, f"Сброшено проперти: {total}")
        return {'FINISHED'}


class ResetBonePropsPreferences(bpy.types.AddonPreferences):
    bl_idname = __name__

    def draw(self, context):
        layout = self.layout
        layout.label(text="Хоткей (можно поменять тут):")
        kc = context.window_manager.keyconfigs.user
        km = kc.keymaps.get("Pose")
        if not km:
            return
        for kmi in km.keymap_items:
            if kmi.idname == POSE_OT_reset_custom_props.bl_idname:
                rna_keymap_ui.draw_kmi([], kc, km, kmi, layout, 0)


def menu_func(self, context):
    self.layout.separator()
    self.layout.operator(POSE_OT_reset_custom_props.bl_idname)


def register():
    bpy.utils.register_class(POSE_OT_reset_custom_props)
    bpy.utils.register_class(ResetBonePropsPreferences)
    bpy.types.VIEW3D_MT_pose_transform.append(menu_func)

    kc = bpy.context.window_manager.keyconfigs.addon
    if kc:
        km = kc.keymaps.new(name="Pose", space_type='EMPTY')
        kmi = km.keymap_items.new(
            POSE_OT_reset_custom_props.bl_idname, type='T', value='PRESS', alt=True
        )
        addon_keymaps.append((km, kmi))


def unregister():
    for km, kmi in addon_keymaps:
        km.keymap_items.remove(kmi)
    addon_keymaps.clear()

    bpy.types.VIEW3D_MT_pose_transform.remove(menu_func)
    bpy.utils.unregister_class(ResetBonePropsPreferences)
    bpy.utils.unregister_class(POSE_OT_reset_custom_props)


if __name__ == "__main__":
    register()
