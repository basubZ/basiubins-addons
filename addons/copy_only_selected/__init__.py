bl_info = {
    "name": "Copy Only Selected",
    "author": "Basiubins Animation Corp",
    "version": (1, 0, 0),
    "blender": (4, 2, 0),
    "location": "3D Viewport > Object Mode > Ctrl+C / Cmd+C",
    "description": "Ctrl/Cmd+C копирует только выделенные объекты, без родителей "
                   "и других объектов, на которые они ссылаются",
    "category": "Object",
}

import bpy

# Типы ссылок, которые тянут за собой «лишние» объекты в буфер обмена
DEP_TYPES = {"Object", "Collection"}


def _addon_prefs(context):
    return context.preferences.addons[__name__].preferences


def _dep_pointer_props(struct):
    """Редактируемые указатели на Object/Collection у модификатора/констрейнта."""
    for prop in struct.bl_rna.properties:
        if prop.type != 'POINTER' or prop.is_readonly:
            continue
        if prop.fixed_type and prop.fixed_type.identifier in DEP_TYPES:
            yield prop.identifier


def _clear_refs(struct, keep, saved):
    """Обнуляет ссылки на невыделенные объекты, запоминая старые значения."""
    for pid in _dep_pointer_props(struct):
        value = getattr(struct, pid)
        if value is None or value in keep:
            continue
        try:
            setattr(struct, pid, None)
            saved.append((struct, pid, value))
        except (AttributeError, TypeError, ValueError):
            pass


class OBJECT_OT_copy_only_selected(bpy.types.Operator):
    """Копировать в буфер только выделенные объекты (без родителей и зависимостей)"""
    bl_idname = "object.copy_only_selected"
    bl_label = "Copy Only Selected Objects"
    bl_options = {'REGISTER'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and bool(context.selected_objects)

    def execute(self, context):
        prefs = _addon_prefs(context)
        objs = [o for o in context.selected_objects if o.library is None]
        keep = set(context.selected_objects)

        # Запоминаем мировые матрицы ДО любых изменений
        worlds = {o: o.matrix_world.copy() for o in objs}

        saved_parents = []   # (obj, parent, type, bone, parentinv, loc, rot_e, rot_q, rot_aa, scale)
        saved_refs = []      # (struct, prop_id, old_value)

        try:
            for o in objs:
                if prefs.clear_parent and o.parent is not None and o.parent not in keep:
                    saved_parents.append((
                        o, o.parent, o.parent_type, o.parent_bone,
                        o.matrix_parent_inverse.copy(),
                        o.location.copy(), o.rotation_euler.copy(),
                        o.rotation_quaternion.copy(), tuple(o.rotation_axis_angle),
                        o.scale.copy(),
                    ))
                    o.parent = None
                    o.matrix_world = worlds[o]  # остаётся на том же месте в мире

                if prefs.clear_constraints:
                    for con in o.constraints:
                        _clear_refs(con, keep, saved_refs)
                        for t in getattr(con, "targets", ()):  # Armature constraint
                            _clear_refs(t, keep, saved_refs)

                if prefs.clear_modifiers:
                    for mod in o.modifiers:
                        _clear_refs(mod, keep, saved_refs)

            result = bpy.ops.view3d.copybuffer()

        finally:
            # Возвращаем всё как было
            for struct, pid, value in reversed(saved_refs):
                try:
                    setattr(struct, pid, value)
                except Exception:
                    pass

            for (o, parent, ptype, pbone, pinv,
                 loc, rot_e, rot_q, rot_aa, scale) in saved_parents:
                o.parent = parent            # сбрасывает parentinv, поэтому ставим его после
                o.parent_type = ptype
                if pbone:
                    o.parent_bone = pbone
                o.matrix_parent_inverse = pinv
                o.location = loc
                o.rotation_euler = rot_e
                o.rotation_quaternion = rot_q
                o.rotation_axis_angle = rot_aa
                o.scale = scale

        return result


class CopyOnlySelectedPrefs(bpy.types.AddonPreferences):
    bl_idname = __name__

    clear_parent: bpy.props.BoolProperty(
        name="Не копировать родителей",
        description="Копировать объект без родителя (объект остаётся на своём месте в мире)",
        default=True,
    )
    clear_constraints: bpy.props.BoolProperty(
        name="Не копировать цели констрейнтов",
        description="Цели констрейнтов (Child Of, Copy Location, Track To...) не попадают в буфер",
        default=True,
    )
    clear_modifiers: bpy.props.BoolProperty(
        name="Не копировать объекты из модификаторов",
        description="Объекты/коллекции из модификаторов (Armature, Boolean, Mirror, Hook...) "
                    "не попадают в буфер",
        default=True,
    )

    def draw(self, context):
        col = self.layout.column()
        col.prop(self, "clear_parent")
        col.prop(self, "clear_constraints")
        col.prop(self, "clear_modifiers")
        col.label(text="Если родитель/цель тоже выделены — связь сохраняется.", icon='INFO')


addon_keymaps = []


def register():
    bpy.utils.register_class(CopyOnlySelectedPrefs)
    bpy.utils.register_class(OBJECT_OT_copy_only_selected)

    kc = bpy.context.window_manager.keyconfigs.addon
    if kc:
        km = kc.keymaps.new(name="Object Mode", space_type='EMPTY')
        for mod in ({"ctrl": True}, {"oskey": True}):
            kmi = km.keymap_items.new(OBJECT_OT_copy_only_selected.bl_idname,
                                      'C', 'PRESS', **mod)
            addon_keymaps.append((km, kmi))


def unregister():
    for km, kmi in addon_keymaps:
        km.keymap_items.remove(kmi)
    addon_keymaps.clear()

    bpy.utils.unregister_class(OBJECT_OT_copy_only_selected)
    bpy.utils.unregister_class(CopyOnlySelectedPrefs)


if __name__ == "__main__":
    register()
