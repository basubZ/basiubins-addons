"""
Keep hand-made rig customizations across Rigify regeneration.

Rigify rebuilds the target rig from scratch, so everything that was tuned on
the generated rig by hand (or by later scripts) is lost: fitted widgets,
colors, bone collection membership, locks, custom property ranges, extra
constraints, drivers, bones added or renamed by hand, helper bones that were
moved by hand.

Workflow (wired into "Generate & Color"):
    1. snapshot_rig(old_rig)       - before rigify_generate()
    2. rigify_generate() + post-gen steps
    3. restore_rig(new_rig, snap)  - put every customization back

Rules
    * Bones that exist in the snapshot get their pose-level settings back
      (custom shape, shape transform, wire, colors, collections, locks,
      rotation mode, custom properties, constraint stack, IK/FK etc. drivers).
    * Edit-mode flags (parent, connect, deform, inherit, bbone segments) are
      restored for every snapshot bone.
    * Bone geometry is NOT restored for bones that follow the metarig
      (ORG bones and anything whose ORG counterpart moved), so metarig edits
      still come through. It IS restored for bones added by hand, for the
      IK/FK switch panel bones and for bones that were moved by hand while
      their ORG bone stayed put.
    * Bones that disappeared are recreated; a new bone that looks like a
      renamed one (same widget, same spot) is renamed back instead.
    * Widgets created by the generation that end up unused are deleted.
    * Baseline: after every generation the fresh pipeline output is stored
      ("KK_baseline_<rig>"). Parents, edit flags and constraint stacks of
      generated bones are restored only where the old rig differed from the
      previous baseline, i.e. where they were changed by hand. Metarig edits
      (a leg reparented to another bone, new constraint targets) now come
      through. Without a baseline (first run) those are left as generated.
      The same goes for bone collections (membership, collections added or
      removed in the metarig), widgets, colors, locks and custom properties.
      If the metarig changed a setting this time, the metarig wins even over
      an earlier hand edit of that setting.
"""

import bpy
import json
import math
import re

from mathutils import Vector


SNAPSHOT_TEXT_PREFIX = "KK_snapshot_"
BASELINE_TEXT_PREFIX = "KK_baseline_"
POS_TOL = 1e-4
ROLL_TOL = math.radians(1.0)
MECH_PREFIXES = ('ORG-', 'DEF-', 'MCH-')
ADDON_BONE_RE = re.compile(r'_(ikfk_switch|ik_label|fk_label)([._-][LlRr])?(\.\d+)?$')
NUM_SUFFIX_RE = re.compile(r'\.\d{3}$')

# Constraint properties that are derived from bone geometry or are UI state
CON_SKIP = {
    'rna_type', 'type', 'is_valid', 'active', 'show_expanded',
    'error_location', 'error_rotation', 'is_override_data_editable',
    'rest_length', 'inverse_matrix', 'set_inverse_pending',
    'action_suitable_slots', 'targets',
}
# Pointers that other properties depend on are written first
APPLY_FIRST = ('target', 'action', 'pole_target', 'space_object', 'target_space', 'owner_space')

UI_KEYS = {'min', 'max', 'soft_min', 'soft_max', 'step', 'precision',
           'default', 'description', 'subtype', 'items'}

ID_COLLECTIONS = {
    'Object': 'objects', 'Action': 'actions', 'Text': 'texts', 'Mesh': 'meshes',
    'Armature': 'armatures', 'Collection': 'collections', 'Material': 'materials',
    'Image': 'images', 'Curve': 'curves', 'Scene': 'scenes', 'Camera': 'cameras',
    'Key': 'shape_keys', 'World': 'worlds', 'Lattice': 'lattices',
    'Light': 'lights', 'GreasePencil': 'grease_pencils',
}


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------

def _vec(v):
    return [float(x) for x in v]


def _norm(x):
    if isinstance(x, float):
        return round(x, 5)
    if isinstance(x, (list, tuple)):
        return [_norm(i) for i in x]
    if isinstance(x, dict):
        return {k: _norm(v) for k, v in x.items()}
    return x


def _strip_num(name):
    return NUM_SUFFIX_RE.sub('', name or '')


def _id_ref(v, rig):
    if v is None:
        return None
    return {'__id__': v.name, '__type__': v.bl_rna.identifier, '__is_rig__': v == rig}


def _id_resolve(ref, rig):
    if not ref:
        return None
    if ref.get('__is_rig__'):
        return rig
    t = ref.get('__type__', '')
    coll = ID_COLLECTIONS.get(t)
    if coll is None and t.endswith('NodeTree'):
        coll = 'node_groups'
    if coll is None:
        return None
    return getattr(bpy.data, coll).get(ref['__id__'])


def _ser_color(c):
    d = {'palette': c.palette}
    if c.palette == 'CUSTOM':
        d['normal'] = _vec(c.custom.normal)
        d['select'] = _vec(c.custom.select)
        d['active'] = _vec(c.custom.active)
    return d


def _apply_color(c, d):
    c.palette = d['palette']
    if d['palette'] == 'CUSTOM':
        c.custom.normal = d['normal']
        c.custom.select = d['select']
        c.custom.active = d['active']


def _jsonable(v):
    try:
        json.dumps(v)
        return True
    except (TypeError, ValueError):
        return False


# ---------------------------------------------------------------------------
# generic RNA (constraints)
# ---------------------------------------------------------------------------

def _ser_rna(struct, rig, skip):
    out = {}
    for p in struct.bl_rna.properties:
        k = p.identifier
        if k in skip:
            continue
        if p.type == 'COLLECTION':
            continue
        try:
            v = getattr(struct, k)
        except Exception:
            continue
        if p.type == 'POINTER':
            if v is None:
                out[k] = None
            elif isinstance(v, bpy.types.ID):
                out[k] = _id_ref(v, rig)
            elif k == 'action_slot':
                out[k] = {'__slot__': v.identifier}
            continue
        if p.is_readonly:
            continue
        if p.type in {'FLOAT', 'INT', 'BOOLEAN'} and p.array_length > 0:
            dims = tuple(getattr(p, 'array_dimensions', (p.array_length, 0, 0)))
            if len(dims) > 1 and dims[1] > 0:
                continue        # matrices: derived data
            out[k] = list(v)
        elif p.type == 'ENUM' and p.is_enum_flag:
            out[k] = sorted(v)
        else:
            out[k] = v
    return out


def _apply_rna(struct, data, rig):
    keys = sorted(data, key=lambda k: (0 if k in APPLY_FIRST else 1,
                                       APPLY_FIRST.index(k) if k in APPLY_FIRST else 0, k))
    for k in keys:
        p = struct.bl_rna.properties.get(k)
        if p is None:
            continue
        v = data[k]
        try:
            if p.type == 'POINTER':
                if isinstance(v, dict) and '__slot__' in v:
                    act = getattr(struct, 'action', None)
                    if act is not None:
                        for slot in act.slots:
                            if slot.identifier == v['__slot__']:
                                setattr(struct, k, slot)
                                break
                    continue
                if p.is_readonly:
                    continue
                setattr(struct, k, _id_resolve(v, rig) if v else None)
            elif p.is_readonly:
                continue
            elif p.type == 'ENUM' and p.is_enum_flag:
                setattr(struct, k, set(v))
            else:
                setattr(struct, k, v)
        except Exception:
            pass


def _ser_con(c, rig):
    d = _ser_rna(c, rig, CON_SKIP)
    d['type'] = c.type
    d['name'] = c.name
    if c.type == 'ARMATURE':
        d['targets'] = [{'target': _id_ref(t.target, rig), 'subtarget': t.subtarget,
                         'weight': t.weight} for t in c.targets]
    return d


def _apply_con(c, d, rig):
    cur = _ser_con(c, rig)
    changed = {k: v for k, v in d.items()
               if k not in ('type', 'name', 'targets') and _norm(cur.get(k)) != _norm(v)}
    if changed:
        _apply_rna(c, changed, rig)
    if c.type == 'ARMATURE' and 'targets' in d and _norm(cur.get('targets')) != _norm(d['targets']):
        while len(c.targets):
            c.targets.remove(c.targets[0])
        for t in d['targets']:
            nt = c.targets.new()
            nt.target = _id_resolve(t['target'], rig)
            nt.subtarget = t['subtarget']
            nt.weight = t['weight']
    return bool(changed)


# ---------------------------------------------------------------------------
# custom properties
# ---------------------------------------------------------------------------

def _ser_prop(owner, k):
    v = owner[k]
    if hasattr(v, 'to_list'):
        v = v.to_list()
    elif hasattr(v, 'to_dict'):
        v = v.to_dict()
    elif isinstance(v, bpy.types.ID):
        v = _id_ref(v, None)
    if not _jsonable(v):
        return None
    ui = None
    try:
        ui = owner.id_properties_ui(k).as_dict()
        ui = {x: y for x, y in ui.items() if x in UI_KEYS and _jsonable(y)}
    except Exception:
        pass
    return {'v': v, 'ui': ui}


def _apply_prop(owner, k, d, rig):
    v = d['v']
    if isinstance(v, dict) and '__id__' in v:
        v = _id_resolve(v, rig)
    owner[k] = v
    ui = d.get('ui')
    if ui:
        ui = dict(ui)
        if 'items' in ui:
            ui['items'] = [tuple(i) for i in ui['items']]
        try:
            owner.id_properties_ui(k).update(**ui)
        except Exception:
            ui.pop('items', None)
            try:
                owner.id_properties_ui(k).update(**ui)
            except Exception:
                pass


# ---------------------------------------------------------------------------
# drivers
# ---------------------------------------------------------------------------

def _ser_mod(m):
    d = {'type': m.type, 'mute': m.mute}
    if m.type == 'GENERATOR':
        d.update(mode=m.mode, poly_order=m.poly_order,
                 coefficients=list(m.coefficients), use_additive=m.use_additive)
    return d


def _ser_driver(fc, tag, rig):
    drv = fc.driver
    return {
        'owner': tag, 'path': fc.data_path, 'index': fc.array_index,
        'type': drv.type, 'expression': drv.expression, 'use_self': drv.use_self,
        'variables': [{
            'name': v.name, 'type': v.type,
            'targets': [{
                'id_type': t.id_type, 'id': _id_ref(t.id, rig), 'data_path': t.data_path,
                'bone_target': t.bone_target, 'transform_type': t.transform_type,
                'transform_space': t.transform_space, 'rotation_mode': t.rotation_mode,
            } for t in v.targets],
        } for v in drv.variables],
        'extrapolation': fc.extrapolation,
        'keys': [{'co': _vec(k.co), 'hl': _vec(k.handle_left), 'hr': _vec(k.handle_right),
                  'hlt': k.handle_left_type, 'hrt': k.handle_right_type,
                  'interp': k.interpolation} for k in fc.keyframe_points],
        'modifiers': [_ser_mod(m) for m in fc.modifiers],
    }


def _owner(rig, tag):
    return rig if tag == 'obj' else rig.data


def _find_fc(owner, path, index):
    ad = owner.animation_data
    if ad is None:
        return None
    return ad.drivers.find(path, index=index)


def _make_driver(rig, d):
    owner = _owner(rig, d['owner'])
    old = _find_fc(owner, d['path'], d['index'])
    if old is not None:
        owner.animation_data.drivers.remove(old)
    try:
        fc = owner.driver_add(d['path'], d['index'])
    except Exception:
        fc = owner.driver_add(d['path'])
    if isinstance(fc, list):
        fc = fc[0]
    drv = fc.driver
    drv.type = d['type']
    drv.use_self = d['use_self']
    for v in list(drv.variables):
        drv.variables.remove(v)
    for vd in d['variables']:
        v = drv.variables.new()
        v.name = vd['name']
        v.type = vd['type']
        for t, td in zip(v.targets, vd['targets']):
            if v.type == 'SINGLE_PROP':
                try:
                    t.id_type = td['id_type']
                except Exception:
                    pass
            try:
                t.id = _id_resolve(td['id'], rig)
            except Exception:
                pass
            for k in ('data_path', 'bone_target', 'transform_type', 'transform_space', 'rotation_mode'):
                try:
                    setattr(t, k, td[k])
                except Exception:
                    pass
    drv.expression = d['expression']
    for m in list(fc.modifiers):
        fc.modifiers.remove(m)
    while len(fc.keyframe_points):
        fc.keyframe_points.remove(fc.keyframe_points[0])
    if d['keys']:
        fc.keyframe_points.add(len(d['keys']))
        for k, kd in zip(fc.keyframe_points, d['keys']):
            k.co = kd['co']
            k.interpolation = kd['interp']
            k.handle_left_type = kd['hlt']
            k.handle_right_type = kd['hrt']
            k.handle_left = kd['hl']
            k.handle_right = kd['hr']
    for md in d['modifiers']:
        try:
            m = fc.modifiers.new(md['type'])
            m.mute = md.get('mute', False)
            if md['type'] == 'GENERATOR':
                m.mode = md['mode']
                m.poly_order = md['poly_order']
                m.use_additive = md['use_additive']
                for i, c in enumerate(md['coefficients']):
                    m.coefficients[i] = c
        except Exception:
            pass
    try:
        fc.extrapolation = d['extrapolation']
    except Exception:
        pass
    return fc


def _path_ok(owner, path):
    try:
        owner.path_resolve(path)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# snapshot
# ---------------------------------------------------------------------------

def snapshot_rig(rig):
    arm = rig.data
    snap = {
        'rig': rig.name, 'format': 1,
        'collections': [], 'bones': {}, 'drivers': [], 'objprops': {}, 'action': None,
    }
    for c in arm.collections_all:
        snap['collections'].append({'name': c.name,
                                    'parent': c.parent.name if c.parent else None,
                                    'visible': c.is_visible})
    for pb in rig.pose.bones:
        b = pb.bone
        snap['bones'][pb.name] = {
            'head': _vec(b.head_local), 'tail': _vec(b.tail_local),
            'z': _vec(b.matrix_local.to_3x3().col[2]),
            'parent': b.parent.name if b.parent else None,
            'connect': b.use_connect, 'deform': b.use_deform,
            'inherit_scale': b.inherit_scale, 'inherit_rot': b.use_inherit_rotation,
            'local_loc': b.use_local_location, 'relpar': b.use_relative_parent,
            'bbone_segments': b.bbone_segments, 'hide': b.hide,
            'shape': pb.custom_shape.name if pb.custom_shape else None,
            'shape_transform': pb.custom_shape_transform.name if pb.custom_shape_transform else None,
            'shape_loc': _vec(pb.custom_shape_translation),
            'shape_rot': _vec(pb.custom_shape_rotation_euler),
            'shape_scale': _vec(pb.custom_shape_scale_xyz),
            'wire': pb.custom_shape_wire_width,
            'bonesize': pb.use_custom_shape_bone_size,
            'show_wire': b.show_wire,
            'pose_color': _ser_color(pb.color), 'bone_color': _ser_color(b.color),
            'collections': [c.name for c in b.collections],
            'lock_loc': list(pb.lock_location), 'lock_rot': list(pb.lock_rotation),
            'lock_rot_w': pb.lock_rotation_w, 'lock_rot4d': pb.lock_rotations_4d,
            'lock_scale': list(pb.lock_scale), 'rotation_mode': pb.rotation_mode,
            'props': {k: p for k in pb.keys() for p in [_ser_prop(pb, k)] if p is not None},
            'constraints': [_ser_con(c, rig) for c in pb.constraints],
        }
    for tag, owner in (('obj', rig), ('data', arm)):
        ad = owner.animation_data
        if ad:
            for fc in ad.drivers:
                snap['drivers'].append(_ser_driver(fc, tag, rig))
    for k in rig.keys():
        p = _ser_prop(rig, k)
        if p is not None:
            snap['objprops'][k] = p
    ad = rig.animation_data
    if ad and ad.action:
        snap['action'] = {'name': ad.action.name,
                          'slot': ad.action_slot.identifier if getattr(ad, 'action_slot', None) else None}
    return snap


def store_snapshot(snap):
    name = SNAPSHOT_TEXT_PREFIX + snap['rig']
    text = bpy.data.texts.get(name) or bpy.data.texts.new(name)
    text.clear()
    text.write(json.dumps(snap, default=str))
    text.use_fake_user = True
    return text


def store_baseline(snap):
    name = BASELINE_TEXT_PREFIX + snap['rig']
    text = bpy.data.texts.get(name) or bpy.data.texts.new(name)
    text.clear()
    text.write(json.dumps(snap, default=str))
    text.use_fake_user = True
    return text


def load_baseline(rig_name):
    text = bpy.data.texts.get(BASELINE_TEXT_PREFIX + rig_name)
    if text is None:
        return None
    try:
        return json.loads(text.as_string())
    except ValueError:
        return None


EDIT_KEYS = ('parent', 'connect', 'deform', 'inherit_scale', 'inherit_rot',
             'local_loc', 'relpar', 'bbone_segments', 'hide')


def _hand_made(name, snap, base, fresh_names):
    """True for bones the generator did not make (added by hand)."""
    if base is not None:
        return name not in base['bones']
    # no baseline: a bone that has an ORG counterpart comes from the metarig
    return name not in fresh_names and _org_name(name) not in fresh_names \
        and _org_name(name) not in snap['bones']


FRESH = {}


def _edited(name, key, snap, base):
    """True if the old rig differs from the previous generation output here
    (changed by hand) and the metarig did not change it this time."""
    if base is None:
        return False
    bb = base['bones'].get(name)
    if bb is None:
        return True
    fb = FRESH.get('bones', {}).get(name)
    if fb is not None and _norm(fb.get(key)) != _norm(bb.get(key)):
        return False                    # the metarig changed it: metarig wins
    return _norm(snap['bones'][name].get(key)) != _norm(bb.get(key))


def load_snapshot(rig_name):
    text = bpy.data.texts.get(SNAPSHOT_TEXT_PREFIX + rig_name)
    if text is None:
        return None
    return json.loads(text.as_string())


# ---------------------------------------------------------------------------
# restore
# ---------------------------------------------------------------------------

def _geo_differs(eb, sb):
    if (eb.head - Vector(sb['head'])).length > POS_TOL:
        return True
    if (eb.tail - Vector(sb['tail'])).length > POS_TOL:
        return True
    z = eb.matrix.to_3x3().col[2]
    return z.angle(Vector(sb['z']), 0.0) > ROLL_TOL


def _org_name(name):
    for p in MECH_PREFIXES:
        if name.startswith(p):
            return 'ORG-' + name[len(p):]
    return 'ORG-' + name


def _find_renames(rig, snap):
    bones = rig.data.bones
    snap_bones = snap['bones']
    missing = [n for n in snap_bones if n not in bones]
    new = [b.name for b in bones if b.name not in snap_bones]
    renames = {}
    for m in missing:
        sb = snap_bones[m]
        if not sb['shape']:
            continue
        for n in new:
            if n in renames.values():
                continue
            pb = rig.pose.bones[n]
            if not pb.custom_shape or _strip_num(pb.custom_shape.name) != _strip_num(sb['shape']):
                continue
            b = bones[n]
            if ((b.tail_local - Vector(sb['tail'])).length < 0.01
                    or (b.head_local - Vector(sb['head'])).length < 0.01):
                renames[m] = n
                break
    return renames


def _restore_edit(rig, snap, report, base=None, fresh_names=None):
    snap_bones = snap['bones']
    renames = _find_renames(rig, snap)
    for old, new in renames.items():
        rig.data.bones[new].name = old
    report['renamed'] = sorted('%s -> %s' % (n, o) for o, n in renames.items())

    bpy.ops.object.mode_set(mode='EDIT')
    ebs = rig.data.edit_bones

    manual = fresh_names is None          # manual restore: put everything back
    fresh_names = set(fresh_names) if fresh_names is not None else set(b.name for b in ebs)
    created = []
    skipped = []
    for name, sb in snap_bones.items():
        if ebs.get(name) is None:
            if not manual and not _hand_made(name, snap, base, fresh_names):
                skipped.append(name)     # generated bone the metarig no longer makes
                continue
            eb = ebs.new(name)
            eb.head = sb['head']
            eb.tail = sb['tail']
            eb.align_roll(Vector(sb['z']))
            created.append(eb.name)

    # which bones get their geometry back
    geo = set(created) | set(renames)
    for name, sb in snap_bones.items():
        if name in geo or name.startswith('ORG-'):
            continue
        eb = ebs.get(name)
        if eb is None or not _geo_differs(eb, sb):
            continue
        if ADDON_BONE_RE.search(name):
            geo.add(name)
            continue
        org = _org_name(name)
        org_eb = ebs.get(org)
        org_sb = snap_bones.get(org)
        if org_eb is not None and org_sb is not None and not _geo_differs(org_eb, org_sb):
            geo.add(name)       # moved by hand, metarig did not change here

    for name in geo:
        eb = ebs.get(name)
        sb = snap_bones[name]
        eb.use_connect = False
        eb.head = sb['head']
        eb.tail = sb['tail']
        eb.align_roll(Vector(sb['z']))

    flags = 0
    for name, sb in snap_bones.items():
        eb = ebs.get(name)
        if eb is None:
            continue
        own = manual or name in created or _hand_made(name, snap, base, fresh_names)
        if not own and not any(_edited(name, k, snap, base) for k in EDIT_KEYS):
            continue                     # generated bone, untouched by hand
        if own or _edited(name, 'parent', snap, base):
            want_parent = ebs.get(sb['parent']) if sb['parent'] else None
        else:
            want_parent = eb.parent
        if sb['parent'] and want_parent is None:
            want_parent = eb.parent         # parent is gone, keep what we have
        if eb.parent != want_parent:
            eb.parent = want_parent
            flags += 1
        for attr, key in (('use_connect', 'connect'), ('use_deform', 'deform'),
                          ('inherit_scale', 'inherit_scale'),
                          ('use_inherit_rotation', 'inherit_rot'),
                          ('use_local_location', 'local_loc'),
                          ('use_relative_parent', 'relpar'),
                          ('bbone_segments', 'bbone_segments'), ('hide', 'hide')):
            if not own and not _edited(name, key, snap, base):
                continue
            if getattr(eb, attr) != sb[key]:
                try:
                    setattr(eb, attr, sb[key])
                    flags += 1
                except Exception:
                    pass

    bpy.ops.object.mode_set(mode='OBJECT')
    report['created_bones'] = sorted(created)
    report['not_recreated'] = sorted(skipped)
    report['geometry_restored'] = sorted(geo)
    report['edit_flags'] = flags


def _restore_collections(rig, snap, base=None, generated=False):
    """Bring back bone collections made by hand and hand-made visibility.

    With a baseline only what was changed on the rig by hand comes back, so
    collections added or removed in the metarig are respected."""
    arm = rig.data
    base_colls = {cd['name']: cd for cd in base['collections']} if base and 'collections' in base else None
    for cd in snap['collections']:
        if arm.collections_all.get(cd['name']) is not None:
            continue
        if base_colls is not None and cd['name'] in base_colls:
            continue                    # generated before, the metarig dropped it
        if generated and base_colls is None:
            continue                    # no baseline: trust the metarig
        parent = arm.collections_all.get(cd['parent']) if cd['parent'] else None
        arm.collections.new(cd['name'], parent=parent)
    for cd in snap['collections']:
        c = arm.collections_all.get(cd['name'])
        if c is None or c.is_visible == cd['visible']:
            continue
        if base_colls is not None:
            bc = base_colls.get(cd['name'])
            if bc is not None and bc.get('visible') == cd['visible']:
                continue                # not toggled by hand
        c.is_visible = cd['visible']


def _restore_constraints(pb, wanted, rig):
    want_keys = [(d['type'], d['name']) for d in wanted]
    cur_keys = [(c.type, c.name) for c in pb.constraints]
    touched = 0
    if cur_keys != want_keys:
        for c in list(pb.constraints):
            if (c.type, c.name) not in want_keys:
                pb.constraints.remove(c)
                touched += 1
        for d in wanted:
            c = pb.constraints.get(d['name'])
            if c is None or c.type != d['type']:
                c = pb.constraints.new(d['type'])
                c.name = d['name']
                touched += 1
        for i, d in enumerate(wanted):
            idx = next(j for j, c in enumerate(pb.constraints) if c.name == d['name'])
            if idx != i:
                pb.constraints.move(idx, i)
    for d in wanted:
        c = pb.constraints.get(d['name'])
        if c is not None and _apply_con(c, d, rig):
            touched += 1
    return touched


def _restore_pose(rig, snap, report, base=None, fresh_names=None):
    counts = dict(shapes=0, colors=0, collections=0, locks=0, props=0, constraints=0)
    arm = rig.data
    manual = fresh_names is None
    for name, sb in snap['bones'].items():
        pb = rig.pose.bones.get(name)
        if pb is None:
            continue
        b = pb.bone
        own = manual or _hand_made(name, snap, base, fresh_names)
        bb = base['bones'].get(name) if base else None

        def chg(*keys):
            """Restore this setting? Hand-made bones and manual restores: always.
            Generated bones: only where the old rig differs from the baseline."""
            if own:
                return True
            if base is None:
                # first run without a baseline: keep the old behaviour for the
                # look of the controls, but let the metarig decide membership
                return 'collections' not in keys
            if bb is None:
                return True
            return any(_edited(name, k, snap, base) for k in keys)

        if chg('shape'):
            shape = bpy.data.objects.get(sb['shape']) if sb['shape'] else None
            if sb['shape'] is None or shape is not None:
                if pb.custom_shape != shape:
                    pb.custom_shape = shape
                    counts['shapes'] += 1
        if chg('shape_transform'):
            st = bpy.data.objects.get(sb['shape_transform']) if sb['shape_transform'] else None
            if sb['shape_transform'] is None or st is not None:
                pb.custom_shape_transform = st
        if chg('shape_loc'):
            pb.custom_shape_translation = sb['shape_loc']
        if chg('shape_rot'):
            pb.custom_shape_rotation_euler = sb['shape_rot']
        if chg('shape_scale'):
            pb.custom_shape_scale_xyz = sb['shape_scale']
        if chg('wire'):
            pb.custom_shape_wire_width = sb['wire']
        if chg('bonesize'):
            pb.use_custom_shape_bone_size = sb['bonesize']
        if chg('show_wire'):
            b.show_wire = sb['show_wire']

        if chg('pose_color', 'bone_color') and (
                _norm(_ser_color(pb.color)) != _norm(sb['pose_color'])
                or _norm(_ser_color(b.color)) != _norm(sb['bone_color'])):
            _apply_color(pb.color, sb['pose_color'])
            _apply_color(b.color, sb['bone_color'])
            counts['colors'] += 1

        if chg('collections'):
            want = set(sb['collections'])
            have = set(c.name for c in b.collections)
            if want != have:
                for c in list(b.collections):
                    if c.name not in want:
                        c.unassign(b)
                for cname in want - have:
                    c = arm.collections_all.get(cname)
                    if c is not None:
                        c.assign(b)
                counts['collections'] += 1

        if chg('lock_loc', 'lock_rot', 'lock_rot_w', 'lock_rot4d', 'lock_scale', 'rotation_mode'):
            locks = ([list(pb.lock_location), list(pb.lock_rotation), pb.lock_rotation_w,
                      pb.lock_rotations_4d, list(pb.lock_scale), pb.rotation_mode])
            want_locks = [sb['lock_loc'], sb['lock_rot'], sb['lock_rot_w'], sb['lock_rot4d'],
                          sb['lock_scale'], sb['rotation_mode']]
            if locks != want_locks:
                pb.rotation_mode = sb['rotation_mode']
                pb.lock_location = sb['lock_loc']
                pb.lock_rotation = sb['lock_rot']
                pb.lock_rotation_w = sb['lock_rot_w']
                pb.lock_rotations_4d = sb['lock_rot4d']
                pb.lock_scale = sb['lock_scale']
                counts['locks'] += 1

        base_props = (bb or {}).get('props', {}) if base else {}
        for k, pd in sb['props'].items():
            if not own and base is not None and bb is not None and k in base_props:
                fresh_props = FRESH.get('bones', {}).get(name, {}).get('props', {})
                if _norm(base_props[k]) == _norm(pd):
                    continue            # property not changed by hand
                if k in fresh_props and _norm(fresh_props[k]) != _norm(base_props[k]):
                    continue            # the generator changed it: generator wins
            if k in pb.keys():
                cur = _ser_prop(pb, k)
                if cur is not None and _norm(cur) == _norm(pd):
                    continue
            try:
                _apply_prop(pb, k, pd, rig)
                counts['props'] += 1
            except Exception:
                pass

        hand = fresh_names is not None and _hand_made(name, snap, base, fresh_names)
        if hand or _edited(name, 'constraints', snap, base) or fresh_names is None:
            counts['constraints'] += _restore_constraints(pb, sb['constraints'], rig)
    report.update(counts)


def _cleanup_collections(rig, snap, report):
    keep = set(cd['name'] for cd in snap['collections'])
    removed = []
    for c in list(rig.data.collections_all):
        if c.name in keep or len(c.bones) or len(c.children):
            continue
        removed.append(c.name)
        rig.data.collections.remove(c)
    report['empty_collections_removed'] = removed


def _drv_missing_bones(rig, d):
    """True if the serialized driver reads a pose bone the rig no longer has."""
    import re
    bones = rig.data.bones
    for v in d.get('variables', []):
        for t in v.get('targets', []):
            tid = t.get('id')
            if not (isinstance(tid, dict) and tid.get('__is_rig__')):
                continue
            for name in re.findall(r'pose\.bones\["([^"]+)"\]', t.get('data_path') or ''):
                if name not in bones:
                    return True
            bt = t.get('bone_target')
            if bt and bt not in bones:
                return True
    return False


def _restore_drivers(rig, snap, report, base=None):
    want = {(d['owner'], d['path'], d['index']): d for d in snap['drivers']}
    base_drv = None
    if base is not None:
        base_drv = {(d['owner'], d['path'], d['index']): d for d in base.get('drivers', [])}
    made = 0
    for key, d in want.items():
        owner = _owner(rig, d['owner'])
        fc = _find_fc(owner, d['path'], d['index'])
        if fc is not None and _norm(_ser_driver(fc, d['owner'], rig)) == _norm(d):
            continue
        if base_drv is not None and key in base_drv and fc is None:
            continue            # the generator dropped this driver
        if _drv_missing_bones(rig, d):
            continue            # reads a bone that is gone
        if base_drv is not None and key in base_drv and fc is not None:
            bd = _norm(base_drv[key])
            if _norm(d) == bd:
                continue        # not edited by hand: keep the fresh driver
            if _norm(_ser_driver(fc, d['owner'], rig)) != bd:
                continue        # the generator changed it: the fresh one wins
        if not _path_ok(owner, d['path']):
            continue
        try:
            _make_driver(rig, d)
            made += 1
        except Exception as e:
            print("[kk_preserve] driver %s failed: %s" % (d['path'], e))
    removed = 0
    for tag in ('obj', 'data'):
        owner = _owner(rig, tag)
        ad = owner.animation_data
        if not ad:
            continue
        for fc in list(ad.drivers):
            if (tag, fc.data_path, fc.array_index) in want:
                continue
            if not _path_ok(owner, fc.data_path):
                ad.drivers.remove(fc)
                removed += 1
    report['drivers_restored'] = made
    report['drivers_removed_invalid'] = removed


def _cleanup_widgets(pre_objects, report):
    if pre_objects is None:
        return
    used = set()
    for o in bpy.data.objects:
        if o.type == 'ARMATURE' and o.pose:
            for pb in o.pose.bones:
                if pb.custom_shape:
                    used.add(pb.custom_shape.name)
    removed = []
    for name in set(bpy.data.objects.keys()) - set(pre_objects):
        o = bpy.data.objects.get(name)
        if o is None or not name.startswith('WGT-') or name in used:
            continue
        if o.type in {'MESH', 'CURVE', 'EMPTY'} and o.users <= len(o.users_collection):
            removed.append(name)
            bpy.data.objects.remove(o)
    report['unused_widgets_removed'] = len(removed)


def restore_rig(rig, snap, pre_objects=None):
    """Apply a snapshot taken by snapshot_rig() to a freshly generated rig."""
    report = {}
    view_layer = bpy.context.view_layer
    prev_active = view_layer.objects.active
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    view_layer.objects.active = rig

    # pre_objects is passed by Generate & Color: the rig is fresh pipeline output
    generated = pre_objects is not None
    base = load_baseline(rig.name) if generated else None
    fresh_names = None
    FRESH.clear()
    if generated:
        fresh = snapshot_rig(rig)
        fresh_names = set(fresh['bones'])
        store_baseline(fresh)
        FRESH.update(fresh)
    report['baseline'] = 'used' if base is not None else ('none, generated bones kept as made' if generated else 'manual restore')

    _restore_edit(rig, snap, report, base, fresh_names)
    _restore_collections(rig, snap, base, generated)
    _restore_pose(rig, snap, report, base, fresh_names)
    _cleanup_collections(rig, snap, report)
    _restore_drivers(rig, snap, report, base)

    for k, pd in snap.get('objprops', {}).items():
        if k not in rig.keys():
            try:
                _apply_prop(rig, k, pd, rig)
            except Exception:
                pass

    act = snap.get('action')
    if act and bpy.data.actions.get(act['name']):
        ad = rig.animation_data or rig.animation_data_create()
        if ad.action is None:
            ad.action = bpy.data.actions[act['name']]
            if act.get('slot'):
                for slot in ad.action.slots:
                    if slot.identifier == act['slot']:
                        ad.action_slot = slot
                        break

    _cleanup_widgets(pre_objects, report)
    view_layer.objects.active = prev_active if prev_active else rig
    print("[kk_preserve] %s: %s" % (rig.name, report))
    return report
