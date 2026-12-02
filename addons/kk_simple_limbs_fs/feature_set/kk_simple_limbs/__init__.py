rigify_info = {
    "name": "KK Simple Limbs",
    "author": "KK",
    "version": (1, 14, 0),
    "blender": (4, 2, 0),
    "description": "super_limb_col: arm/leg/paw with side coloring, a non-twisting "
                   "simplified deform chain, an extra hand tweak driving DEF-hand (leg: extra foot tweak driving DEF-foot), "
                   "and every bone disconnected for toy rigging. The IK/FK switch panel is "
                   "built by the rigify_color_lr post-gen addon, not here. "
                   "face.custom_eyes: Track To eye rig with individual + master "
                   "targets, parent switching (head/root) and built-in target widgets. "
                   "props.asset: asset control with a slot switch "
                   "(free / slot.R / slot.L) driven by a custom property. "
                   "face.emotions: emotion property holder. "
                   "face.mouths: Z-only mouth dial with a locked backdrop. "
                   "face.brows: eyebrow chain with N+1 vertical controls parented to "
                   "the head, blended by Copy Location, driving stretched DEF bones. "
                   "limbs.limb_stepler: super_limb_col whose leg keeps DEF-thigh free of IK twist, pole "
                   "and tweaks: it follows a proxy IK leg with a pole fixed to the hips, plus a thigh extra tweak. "
                   "face.brows_root: face.brows plus a brow-shaped root control "
                   "that carries every brow control. "
                   "face.stepler_mouth: stepler jaw controls blended by Copy Location authored "
                   "on the metarig, rebuilt on MCH/ORG bones so controls carry no constraints; mirrorable. "
                   "spines.kk_spine / spines.kk_head: 3-bone spine with a "
                   "one-bone neck and no neck tweaks. "
                   "limbs.antistep_leg: one-bone stretchy leg with Rigify foot roll, an IK hip "
                   "control (root / torso parent switch), IK twist from the foot and movable toes. "
                   "face.antistepler_mouth: face.stepler_mouth on the antistepler sample. "
                   "face.eye_volume_copy: basic.super_copy whose ORG follows a "
                   "Maintain Volume MCH, so the control carries no constraints.",
    "link": "https://github.com/basubZ/basiubins-addons",
    "doc_url": "",
}


def register():
    pass


def unregister():
    pass
