"""
Si Jenggo asset pipeline for Blender (headless CLI or Blender MCP).

    Rodin .glb  ->  weld UV seams + normalise (feet at Z=0, body-centred, facing -Y)
                ->  anatomy-aware 20-bone armature (handles T-pose, A-pose, skirts, wings)
                ->  smooth normalized 4-bone skin weights (zero seam tearing)
                ->  decimate LOD0 (14k) & LOD1 (4.5k) preserving smooth weights
                ->  canonical A-pose-compensated fighting animations (25 base clips)
                ->  export .glb for ThreeNet

Headless batch rebuild from repo root:
    blender --background --factory-startup --python tools/blender/sijenggo_pipeline.py -- all
    blender --background --factory-startup --python tools/blender/sijenggo_pipeline.py -- jenggo bima

Conventions shared with C# (SiJenggo.Presentation/Actors/ActorManager.cs & ActorAnimator.cs):
  * +Z up in Blender (+Y up in glTF), character faces -Y in Blender (+Z in glTF), +X = Left, -X = Right.
  * Bone names: root, hips, spine, chest, neck, head, shoulder/upper_arm/forearm/hand.L/R, thigh/shin/foot.L/R.
  * hand.R is used to attach held weapons in-game.
  * Attack clip impact frames match ActorAnimator.s_impact so hitboxes align with visual strikes.
"""

import math
import os
import sys
import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

FPS = 30
BONES = [
    # name, parent
    ("root", None), ("hips", "root"), ("spine", "hips"), ("chest", "spine"), ("neck", "chest"), ("head", "neck"),
    ("shoulder.L", "chest"), ("upper_arm.L", "shoulder.L"), ("forearm.L", "upper_arm.L"), ("hand.L", "forearm.L"),
    ("shoulder.R", "chest"), ("upper_arm.R", "shoulder.R"), ("forearm.R", "upper_arm.R"), ("hand.R", "forearm.R"),
    ("thigh.L", "hips"), ("shin.L", "thigh.L"), ("foot.L", "shin.L"),
    ("thigh.R", "hips"), ("shin.R", "thigh.R"), ("foot.R", "shin.R"),
]

BONE_PARENTS = dict(BONES)

# Canonical T-pose directions in Blender armature space (+X=L, -Y=front, +Z=up).
CANON_DIR = {
    "upper_arm.L": Vector((1, 0, 0)),
    "forearm.L": Vector((1, 0, 0)),
    "hand.L": Vector((1, 0, 0)),
    "upper_arm.R": Vector((-1, 0, 0)),
    "forearm.R": Vector((-1, 0, 0)),
    "hand.R": Vector((-1, 0, 0)),
    "thigh.L": Vector((0, 0, -1)),
    "shin.L": Vector((0, 0, -1)),
    "thigh.R": Vector((0, 0, -1)),
    "shin.R": Vector((0, 0, -1)),
}

# Character inventory: target heights (m) + per-model rig hints.
CHARACTER_SPECS = {
    # Heroes
    "jenggo":          {"height": 1.82},
    "bima":            {"height": 1.76, "skirt": True},
    "rani":            {"height": 1.70},
    "ucup":            {"height": 1.70, "skirt": True, "palm_fwd": 65},
    # Enemies
    "preman_gang":     {"height": 1.74},
    "preman_pisau":    {"height": 1.78},
    "tukang_pukul":    {"height": 1.78},
    "jagoan_silat":    {"height": 1.78, "skirt": True},
    "pelempar_botol":  {"height": 1.78},
    "ninja_garuda":    {"height": 1.78},
    "robot_garuda":    {"height": 1.78},
    # Bosses
    "bang_kodir":      {"height": 1.78, "palm_fwd": 65},
    "kapten_badai":    {"height": 1.78, "skirt": True},
    "nyi_angin_laut":  {"height": 1.78, "skirt": True, "long_sleeves": True, "long_hair": True},
    "raja_penebang":   {"height": 1.78, "skirt": True},
    "jagal_merapi":    {"height": 1.78, "skirt": True},
    "patih_abadi":     {"height": 1.78, "skirt": True},
    "jenderal_garuda": {"height": 1.78, "skirt": True, "back_wings": True},
}

# Static inventory: size, axis, long_axis_up, optional post-normalise Euler rotation (deg) and cleanup hooks.
STATIC_SPECS = {
    # Props (motor & gerobak rotated 90 deg around Z so their iconic side profiles align with the 2.5D street X axis)
    "prop_kursi":          {"size": 0.48, "axis": "height"},
    "prop_motor":          {"size": 1.90, "axis": "max", "rot_z": 90},
    "prop_gerobak":        {"size": 1.90, "axis": "max", "rot_z": 90},
    "prop_tong_sampah":    {"size": 0.90, "axis": "height"},
    "prop_bambu":          {"size": 2.42, "axis": "max"},
    "prop_pagar":          {"size": 1.40, "axis": "max"},
    "prop_peti_kayu":      {"size": 0.80, "axis": "max"},
    "prop_batu_besar":     {"size": 1.40, "axis": "max"},
    # Weapons (long axis along Blender +Z / glTF +Y, grip at bottom Z=0, blade pointing up)
    "weapon_golok":        {"size": 0.60, "axis": "height", "long_axis_up": True},
    "weapon_keris":        {"size": 0.45, "axis": "height", "long_axis_up": True},
    "weapon_kujang":       {"size": 0.42, "axis": "height", "long_axis_up": True},
    "weapon_celurit":      {"size": 0.50, "axis": "height", "long_axis_up": True, "fix_celurit": True},
    "weapon_rencong":      {"size": 0.40, "axis": "height", "long_axis_up": True, "rot_x": 180},
    "weapon_tombak_dayak": {"size": 2.00, "axis": "height", "long_axis_up": True},
    "weapon_mandau":       {"size": 0.80, "axis": "height", "long_axis_up": True},
    "weapon_pipa_besi":    {"size": 1.00, "axis": "height", "long_axis_up": True},
    # Pickups
    "pickup_nasi_padang":  {"size": 0.45, "axis": "max"},
    "pickup_sate":         {"size": 0.45, "axis": "max"},
    "pickup_es_teh":       {"size": 0.32, "axis": "height"},
    "pickup_kopi_tubruk":  {"size": 0.22, "axis": "max", "rot_z": 90, "clean_mug_text": True},
    "pickup_uang":         {"size": 0.32, "axis": "max"},
}


def ctx(active, selected=()):
    """Operator context that works in both GUI (MCP) and headless --background mode."""
    sel = list(selected) or [active]
    for o in bpy.context.scene.objects:
        if o is not None:
            o.select_set(o in sel)
    bpy.context.view_layer.objects.active = active
    wm = bpy.context.window_manager
    if wm.windows:
        win = wm.windows[0]
        area = next((a for a in win.screen.areas if a.type == "VIEW_3D"), win.screen.areas[0])
        return bpy.context.temp_override(window=win, area=area, screen=win.screen, active_object=active, object=active,
                                         selected_objects=sel, selected_editable_objects=sel)
    return bpy.context.temp_override(active_object=active, object=active, selected_objects=sel, selected_editable_objects=sel)


# ───────────────────────────── import + weld + normalise ─────────────────────────────

def clear_scene():
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.context.scene.render.fps = FPS


def import_model(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    meshes = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    obj = meshes[0]
    if len(meshes) > 1:
        with ctx(obj, meshes):
            bpy.ops.object.join()
    with ctx(obj):
        bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    for o in list(bpy.data.objects):
        if o.type == "EMPTY":
            bpy.data.objects.remove(o)
    return obj


def weld_and_clean(obj, merge_dist=0.0005, drop_dust=True):
    """Welds coincident UV-seam vertices (preserving loop UVs!), removes tiny stray Rodin dust islands,
    recalculates outward normals and enables smooth shading so rigged meshes never tear along seams."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=merge_dist)

    if drop_dust and len(bm.verts) > 500:
        visited = set()
        islands = []
        for v in bm.verts:
            if v in visited:
                continue
            stack = [v]
            comp = []
            visited.add(v)
            while stack:
                cur = stack.pop()
                comp.append(cur)
                for e in cur.link_edges:
                    o = e.other_vert(cur)
                    if o not in visited:
                        visited.add(o)
                        stack.append(o)
            islands.append(comp)
        if len(islands) > 1:
            # Drop tiny floating dust fragments (< 40 verts) while keeping real accessories (eyes, wings, chains).
            dust = [v for comp in islands if len(comp) < 40 for v in comp]
            if dust:
                bmesh.ops.delete(bm, geom=dust, context="VERTS")

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.validate(verbose=False)
    obj.data.update()
    if len(obj.data.polygons):
        obj.data.polygons.foreach_set("use_smooth", [True] * len(obj.data.polygons))
    obj.data.update()
    return obj


def normalise(obj, height):
    """Feet at Z=0, X centred, Y centred on torso/pelvis median (so wings/hair do not shift pivot off origin),
    scaled to target height, then welded so UV seams never rip during skinning."""
    with ctx(obj):
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    co = np.array([v.co[:] for v in obj.data.vertices])
    lo, hi = co.min(axis=0), co.max(axis=0)
    raw_h = hi[2] - lo[2]
    scale = height / max(raw_h, 1e-5)

    # Centre X symmetrically around torso/legs; centre Y around lower-body/pelvis median (ignores back wings/hair).
    nz = (co[:, 2] - lo[2]) / max(raw_h, 1e-5)
    core_mask = (nz >= 0.05) & (nz <= 0.55)
    core = co[core_mask] if np.any(core_mask) else co
    cx = float((core[:, 0].min() + core[:, 0].max()) * 0.5)
    cy = float(np.median(core[:, 1]))
    centre = Vector((cx, cy, float(lo[2])))
    obj.data.transform(Matrix.Scale(scale, 4) @ Matrix.Translation(-centre))
    obj.data.update()
    weld_and_clean(obj, merge_dist=0.0005, drop_dust=True)
    return obj


def decimate(obj, target_faces):
    faces = len(obj.data.polygons)
    if faces <= target_faces:
        return obj
    others = [m for m in obj.modifiers]
    for m in others:
        m.show_viewport = False
    mod = obj.modifiers.new("lod", "DECIMATE")
    mod.ratio = target_faces / faces
    mod.use_collapse_triangulate = True
    depsgraph = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(depsgraph), preserve_all_data_layers=True, depsgraph=depsgraph)
    obj.modifiers.remove(mod)
    for m in others:
        m.show_viewport = True
    old = obj.data
    obj.data = mesh
    if old.users == 0:
        bpy.data.meshes.remove(old)
    if len(obj.data.polygons):
        obj.data.polygons.foreach_set("use_smooth", [True] * len(obj.data.polygons))
    obj.data.validate(verbose=False)
    obj.data.update()
    return obj


def shrink_textures(obj, size):
    for slot in obj.material_slots:
        if not slot.material or not slot.material.node_tree:
            continue
        for node in slot.material.node_tree.nodes:
            if node.type == "TEX_IMAGE" and node.image and max(node.image.size) > size:
                node.image.scale(size, size)


# ───────────────────────────── anatomy-aware rig ─────────────────────────────

def landmarks(obj, spec=None):
    """Measures true 3D joint positions from the normalised mesh (handles T-pose, A-pose, bulky/slim,
    skirts/sarungs, hanging sleeves, and back wings)."""
    spec = spec or {}
    co = np.array([v.co[:] for v in obj.data.vertices])
    H = float(co[:, 2].max())

    # Torso centerline Y (front-core vertices, excluding wings/long hair on +Y back).
    torso_core = co[(co[:, 2] >= 0.52 * H) & (co[:, 2] <= 0.78 * H) & (np.abs(co[:, 0]) < 0.08 * H)]
    body_y = float(np.median(torso_core[:, 1])) if len(torso_core) else 0.0
    back_cutoff = body_y + (0.11 * H if spec.get("back_wings") or spec.get("long_hair") else 0.18 * H)

    # Neck Z: narrowest horizontal span in [0.76H, 0.87H].
    best_neck_w = 1e9
    neck_z = 0.815 * H
    for frac in np.linspace(0.76, 0.87, 23):
        z = frac * H
        band = co[(np.abs(co[:, 2] - z) < 0.015 * H) & (co[:, 1] < back_cutoff)]
        if len(band) > 10:
            w = float(np.percentile(band[:, 0], 95) - np.percentile(band[:, 0], 5))
            if w < best_neck_w:
                best_neck_w = w
                neck_z = float(z)
    neck_z = float(np.clip(neck_z, 0.78 * H, 0.86 * H))

    # Head center Y & Z.
    head_pts = co[(co[:, 2] >= neck_z) & (co[:, 2] <= 0.97 * H) & (co[:, 1] < back_cutoff)]
    head_y = float(np.median(head_pts[:, 1])) if len(head_pts) else body_y

    # Crotch / hip height.
    if spec.get("skirt"):
        hips_z = 0.49 * H
    else:
        crotch_z = 0.44 * H
        for frac in np.linspace(0.32, 0.54, 45):
            z = frac * H
            mid = co[(np.abs(co[:, 2] - z) < 0.012 * H) & (np.abs(co[:, 0]) < 0.025 * H)]
            if len(mid) > 8:
                crotch_z = float(z)
                break
        hips_z = float(np.clip(crotch_z + 0.045 * H, 0.46 * H, 0.53 * H))

    pelvis_pts = co[(np.abs(co[:, 2] - hips_z) < 0.04 * H) & (np.abs(co[:, 0]) < 0.14 * H)]
    hips_y = float(np.median(pelvis_pts[:, 1])) if len(pelvis_pts) else body_y

    # Shoulder height slightly below neck.
    shoulder_base_z = float(np.clip(neck_z - 0.045 * H, 0.73 * H, 0.81 * H))

    # Torso half-width at chest/underarm to place deltoid pivot cleanly at the edge of the ribcage.
    rib_pts = co[(co[:, 2] >= 0.60 * H) & (co[:, 2] <= 0.72 * H) & (co[:, 1] < back_cutoff)]
    if len(rib_pts) > 20:
        # Inner torso width (70th percentile of |x| below arm height approximates ribcage edge).
        rib_half = float(np.percentile(np.abs(rib_pts[:, 0]), 55))
        shoulder_x_mag = float(np.clip(rib_half * 0.95, 0.095 * H, 0.145 * H))
    else:
        shoulder_x_mag = 0.115 * H

    j = {}
    for s, sign in (("L", 1.0), ("R", -1.0)):
        # Candidate arm vertices: on this side, in arm Z range, not behind back wings.
        arm_mask = (
            (sign * co[:, 0] > shoulder_x_mag * 0.85)
            & (co[:, 2] >= 0.36 * H)
            & (co[:, 2] <= neck_z)
            & (co[:, 1] < back_cutoff)
        )
        arm_pts = co[arm_mask]
        if len(arm_pts) > 20:
            max_reach = float(np.percentile(sign * arm_pts[:, 0], 99.5))
            tip_pts = arm_pts[sign * arm_pts[:, 0] >= max_reach - 0.035 * H]
            # For long hanging sleeves (Nyi Angin Laut), hands are at the upper edge of the sleeve tip.
            if spec.get("long_sleeves") and len(tip_pts) > 5:
                hand_z = float(np.percentile(tip_pts[:, 2], 78))
            else:
                hand_z = float(np.median(tip_pts[:, 2]))
            hand_v = Vector((sign * max_reach, float(np.median(tip_pts[:, 1])), hand_z))

            # Sample upper-shoulder vertices right where the arm emerges.
            sh_pts = arm_pts[(sign * arm_pts[:, 0] >= shoulder_x_mag * 0.85) & (sign * arm_pts[:, 0] <= shoulder_x_mag + 0.05 * H)]
            if len(sh_pts) > 8:
                sh_z = float(np.percentile(sh_pts[:, 2], 75 if spec.get("long_sleeves") else 62))
                sh_z = float(np.clip(sh_z, shoulder_base_z - 0.04 * H, neck_z - 0.02 * H))
                sh_y = float(np.median(sh_pts[:, 1]))
            else:
                sh_z, sh_y = shoulder_base_z, body_y
            shoulder = Vector((sign * shoulder_x_mag, sh_y, sh_z))

            # Sample mid-arm (elbow) and wrist slices along the shoulder->hand_v line to stay centered in the mesh!
            def arm_slice(t_frac):
                est = shoulder.lerp(hand_v, t_frac)
                sx_lo = min(shoulder.x, hand_v.x)
                # Select arm vertices near est.x
                sl = arm_pts[np.abs(arm_pts[:, 0] - est.x) < 0.03 * H]
                if len(sl) > 8:
                    # Reject hanging sleeve fabric far below the arm line.
                    near_line = sl[np.abs(sl[:, 2] - est.z) < 0.09 * H]
                    use = near_line if len(near_line) > 5 else sl
                    z_val = float(np.percentile(use[:, 2], 72 if spec.get("long_sleeves") else 52))
                    y_val = float(np.median(use[:, 1]))
                    return Vector((est.x, y_val, z_val))
                return est

            wrist = arm_slice(0.84)
            elbow = arm_slice(0.44)
            # Keep elbow/wrist smooth and monotonically reaching outward.
            hand_tip = wrist + (hand_v - wrist) * 1.15
        else:
            shoulder = Vector((sign * shoulder_x_mag, body_y, shoulder_base_z))
            hand_v = Vector((sign * 0.45 * H, body_y, shoulder_base_z))
            wrist = shoulder.lerp(hand_v, 0.84)
            elbow = shoulder.lerp(wrist, 0.5)
            hand_tip = hand_v + Vector((sign * 0.03 * H, 0, 0))

        # Legs: measure X and Y from lower shin/ankle band (below sarung/coat hems!).
        ankle_band = co[(co[:, 2] >= 0.05 * H) & (co[:, 2] <= 0.16 * H) & (sign * co[:, 0] > 0.01 * H)]
        if len(ankle_band) > 10 and not spec.get("long_sleeves"):
            leg_x = float(np.median(ankle_band[:, 0]))
            ankle_y = float(np.median(ankle_band[:, 1]))
        else:
            leg_x = sign * 0.078 * H
            ankle_y = hips_y
        leg_x = sign * float(np.clip(abs(leg_x), 0.062 * H, 0.115 * H))

        foot_band = co[(co[:, 2] <= 0.055 * H) & (sign * co[:, 0] > 0.005 * H)]
        toe_y = float(np.percentile(foot_band[:, 1], 8)) if len(foot_band) > 10 else ankle_y - 0.10 * H
        toe_y = float(min(toe_y, ankle_y - 0.065 * H))

        knee_z = hips_z * 0.54
        ankle_z = 0.055 * H
        thigh_head = Vector((leg_x, hips_y, hips_z))
        knee_pt = Vector((leg_x, (hips_y + ankle_y) * 0.5 - 0.01 * H, knee_z))
        ankle_pt = Vector((leg_x, ankle_y, ankle_z))
        toe_pt = Vector((leg_x, toe_y, 0.015 * H))

        clav_head = Vector((sign * 0.025 * H, body_y, shoulder.z - 0.012 * H))
        j["shoulder." + s] = (clav_head, shoulder)
        j["upper_arm." + s] = (shoulder, elbow)
        j["forearm." + s] = (elbow, wrist)
        j["hand." + s] = (wrist, hand_tip)
        j["thigh." + s] = (thigh_head, knee_pt)
        j["shin." + s] = (knee_pt, ankle_pt)
        j["foot." + s] = (ankle_pt, toe_pt)

    spine_z = hips_z + (shoulder_base_z - hips_z) * 0.34
    chest_z = hips_z + (shoulder_base_z - hips_z) * 0.72
    j["root"] = (Vector((0, hips_y, 0)), Vector((0, hips_y + 0.1 * H, 0)))
    j["hips"] = (Vector((0, hips_y, hips_z)), Vector((0, (hips_y + body_y) * 0.5, spine_z)))
    j["spine"] = (Vector((0, (hips_y + body_y) * 0.5, spine_z)), Vector((0, body_y, chest_z)))
    j["chest"] = (Vector((0, body_y, chest_z)), Vector((0, body_y, neck_z)))
    j["neck"] = (Vector((0, body_y, neck_z)), Vector((0, head_y, min(neck_z + 0.055 * H, 0.90 * H))))
    j["head"] = (j["neck"][1], Vector((0, head_y, 0.985 * H)))
    return j, H


def build_armature(obj, name, spec=None):
    joints, H = landmarks(obj, spec)
    arm_data = bpy.data.armatures.new(name + "_rig")
    arm = bpy.data.objects.new(name + "_rig", arm_data)
    bpy.context.collection.objects.link(arm)
    with ctx(arm):
        bpy.ops.object.mode_set(mode="EDIT")
    eb = {}
    for bone, parent in BONES:
        b = arm_data.edit_bones.new(bone)
        head, tail = joints[bone]
        if (tail - head).length < 1e-4:
            tail = head + Vector((0, 0, 0.05))
        b.head, b.tail = head, tail
        b.roll = 0.0
        if parent:
            b.parent = eb[parent]
            b.use_connect = False
        b.use_deform = bone != "root"
        eb[bone] = b
    with ctx(arm):
        bpy.ops.object.mode_set(mode="OBJECT")
    return arm, H


# ───────────────────────────── zero-tear skinning ─────────────────────────────

def _clear_skin(obj):
    for g in list(obj.vertex_groups):
        obj.vertex_groups.remove(g)
    for m in list(obj.modifiers):
        if m.type == "ARMATURE":
            obj.modifiers.remove(m)
    obj.parent = None


def _heat(obj, arm):
    with ctx(arm, [obj, arm]):
        bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    weighted = sum(1 for v in obj.data.vertices if len(v.groups))
    return weighted >= 0.92 * len(obj.data.vertices), weighted


def _assign_unweighted(obj, arm):
    """Ensures 100% of vertices have at least one deform bone (nearest bone segment)."""
    bones = [b for b in arm.data.bones if b.use_deform]
    segs = [(b.name, b.head_local.copy(), b.tail_local.copy()) for b in bones]
    vgroups = {g.name: g for g in obj.vertex_groups}
    for name, _, _ in segs:
        if name not in vgroups:
            vgroups[name] = obj.vertex_groups.new(name=name)
    fixed = 0
    for v in obj.data.vertices:
        if any(g.weight > 1e-4 for g in v.groups):
            continue
        p = v.co
        best_d = 1e9
        best_name = "hips"
        for name, a, b in segs:
            ab = b - a
            t = max(0.0, min(1.0, (p - a).dot(ab) / max(ab.length_squared, 1e-8)))
            d = (p - (a + ab * t)).length
            if d < best_d:
                best_d = d
                best_name = name
        vgroups[best_name].add([v.index], 1.0, "REPLACE")
        fixed += 1
    return fixed


def _postprocess_weights(obj, arm, H, spec=None):
    """Fixes special accessories (back wings, long hair, skirts), smooths joints, limits to 4 influences, normalises."""
    spec = spec or {}
    vgroups = {g.name: g for g in obj.vertex_groups}

    def set_single_bone(vert_indices, bone_name):
        if not vert_indices or bone_name not in vgroups:
            return
        for g in obj.vertex_groups:
            g.remove(vert_indices)
        vgroups[bone_name].add(vert_indices, 1.0, "REPLACE")

    chest_b = arm.data.bones["chest"]
    hips_b = arm.data.bones["hips"]
    neck_b = arm.data.bones["neck"]
    chest_y = float(chest_b.head_local.y)
    hips_z = float(hips_b.head_local.z)
    neck_z = float(neck_b.head_local.z)

    # 1. Back wings (Jenderal Garuda): pin strictly to chest so arm swings never tear the wings!
    if spec.get("back_wings"):
        wing_verts = [
            v.index for v in obj.data.vertices
            if v.co.y > chest_y + 0.105 * H and v.co.z > 0.44 * H
        ]
        set_single_bone(wing_verts, "chest")

    # 2. Long flowing back hair (Nyi Angin Laut): keep off arm bones!
    if spec.get("long_hair"):
        arm_groups = {vgroups[n].index for n in ("upper_arm.L", "forearm.L", "hand.L", "upper_arm.R", "forearm.R", "hand.R") if n in vgroups}
        for v in obj.data.vertices:
            if v.co.y > chest_y + 0.095 * H and v.co.z > 0.58 * H:
                if any(g.group in arm_groups and g.weight > 0.05 for g in v.groups):
                    # Reassign back-hair vertices to chest/head smoothly by height.
                    for g in obj.vertex_groups:
                        g.remove([v.index])
                    if v.co.z > neck_z:
                        vgroups["head"].add([v.index], 0.85, "REPLACE")
                        vgroups["chest"].add([v.index], 0.15, "ADD")
                    else:
                        vgroups["chest"].add([v.index], 0.85, "REPLACE")
                        vgroups["spine"].add([v.index], 0.15, "ADD")

    # 3. Assign any unweighted stragglers before smoothing.
    _assign_unweighted(obj, arm)

    # 4. Smooth skin weights across joints (extra smooth passes on skirted/robed characters so cloth flows).
    smooth_iters = 5 if spec.get("skirt") else 3
    with ctx(obj):
        bpy.ops.object.mode_set(mode="WEIGHT_PAINT")
        bpy.ops.object.vertex_group_smooth(group_select_mode="ALL", factor=0.5, repeat=smooth_iters, expand=0.0)
        bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
        bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)
        bpy.ops.object.mode_set(mode="OBJECT")

    # Re-pin back wings after smoothing so wings stay rigid on the backpack.
    if spec.get("back_wings"):
        wing_verts = [
            v.index for v in obj.data.vertices
            if v.co.y > chest_y + 0.12 * H and v.co.z > 0.46 * H
        ]
        set_single_bone(wing_verts, "chest")


def skin(obj, arm, H=1.8, spec=None):
    """Bone heat on welded mesh; fine voxel proxy + nearest-vertex transfer if needed; smooth + limit-4 + normalise."""
    ok, weighted = _heat(obj, arm)
    method = "heat"
    if not ok:
        print(f"bone heat weighted {weighted}/{len(obj.data.vertices)}, using fine voxel proxy")
        _clear_skin(obj)
        proxy = obj.copy()
        proxy.data = obj.data.copy()
        proxy.name = obj.name + "_proxy"
        bpy.context.collection.objects.link(proxy)
        remesh = proxy.modifiers.new("voxel", "REMESH")
        remesh.mode = "VOXEL"
        remesh.voxel_size = max(proxy.dimensions) * 0.0085
        depsgraph = bpy.context.evaluated_depsgraph_get()
        proxy.data = bpy.data.meshes.new_from_object(proxy.evaluated_get(depsgraph), depsgraph=depsgraph)
        proxy.modifiers.clear()
        ok, weighted = _heat(proxy, arm)
        if ok:
            for g in proxy.vertex_groups:
                obj.vertex_groups.new(name=g.name)
            dt = obj.modifiers.new("weights", "DATA_TRANSFER")
            dt.object = proxy
            dt.use_vert_data = True
            dt.data_types_verts = {"VGROUP_WEIGHTS"}
            dt.vert_mapping = "NEAREST"
            dt.layers_vgroup_select_src = "ALL"
            dt.layers_vgroup_select_dst = "NAME"
            with ctx(obj):
                bpy.ops.object.modifier_apply(modifier=dt.name)
            bpy.data.objects.remove(proxy, do_unlink=True)
            obj.parent = arm
            mod = obj.modifiers.new("Armature", "ARMATURE")
            mod.object = arm
            method = "heat-proxy"
        else:
            print("proxy bone heat failed too, falling back to envelopes")
            bpy.data.objects.remove(proxy, do_unlink=True)
            _clear_skin(obj)
            with ctx(arm, [obj, arm]):
                bpy.ops.object.parent_set(type="ARMATURE_ENVELOPE")
            method = "envelope"

    _postprocess_weights(obj, arm, H, spec)
    return method


# ───────────────────────────── canonical anatomical pose engine ─────────────────────────────

def _rot(axis, deg):
    if abs(deg) < 1e-6:
        return Quaternion()
    v = {"X": Vector((1, 0, 0)), "Y": Vector((0, 1, 0)), "Z": Vector((0, 0, 1))}[axis]
    return Quaternion(v, math.radians(deg))


def _qmul(*qs):
    res = Quaternion()
    for q in qs:
        res = res @ q
    return res


def trunk(lean_fwd=0, lean_left=0, twist_left=0):
    """Canonical trunk rotation: lean_fwd (+) bows forward (-Y), lean_left (+) tilts left (+X), twist_left (+) turns left."""
    return _qmul(_rot("Z", twist_left), _rot("Y", lean_left), _rot("X", lean_fwd))


def clav(side, shrug=0, forward=0):
    """Clavicle: side=+1 (L), -1 (R). shrug (+) lifts shoulder, forward (+) reaches shoulder forward."""
    return _qmul(_rot("Z", -side * forward), _rot("Y", -side * shrug))


def uarm(side, lower=0, forward=0, twist=0):
    """Upper arm from horizontal T-pose: lower (+) drops arm down toward side, forward (+) swings toward -Y,
    twist (+) externally rotates arm (raises bent forearm up / thumb up)."""
    return _qmul(_rot("Z", -side * forward), _rot("Y", side * lower), _rot("X", -twist))


def farm(side, bend=0, twist=0):
    """Forearm: bend (+) is pure anatomical elbow flexion (0..135 deg), twist (+) supinates palm up."""
    return _qmul(_rot("Z", -side * bend), _rot("X", -twist))


def wrist(side, flex=0, tilt=0):
    """Hand: flex (+) curls palm inward, flex (-) cocks wrist back; tilt (+) leans toward thumb."""
    return _qmul(_rot("Z", -side * tilt), _rot("Y", side * flex))


def thigh(side, forward=0, out=0, twist=0):
    """Thigh: forward (+) raises leg forward (-Y), out (+) abducts leg outward, twist (+) turns knee/toe out."""
    return _qmul(_rot("Z", side * twist), _rot("Y", -side * out), _rot("X", -forward))


def knee(bend=0):
    """Shin: bend (+) is pure anatomical knee flexion backward (0..135 deg)."""
    return _rot("X", bend)


def ankle(pitch=0, roll=0):
    """Foot: pitch (+) lifts toes up (dorsiflexion), pitch (-) points toes down (plantarflexion)."""
    return _qmul(_rot("Y", roll), _rot("X", -pitch))


def make_pose(
    hips=None, spine=None, chest=None, neck=None, head=None,
    shL=None, uaL=None, faL=None, haL=None,
    shR=None, uaR=None, faR=None, haR=None,
    thL=None, knL=None, ftL=None,
    thR=None, knR=None, ftR=None,
):
    """Builds a canonical bone-rotation dictionary (bone -> Quaternion in canonical T-pose local space)."""
    p = {}
    if hips is not None: p["hips"] = trunk(*hips)
    if spine is not None: p["spine"] = trunk(*spine)
    if chest is not None: p["chest"] = trunk(*chest)
    if neck is not None: p["neck"] = trunk(*neck)
    if head is not None: p["head"] = trunk(*head)
    if shL is not None: p["shoulder.L"] = clav(+1, *shL)
    if uaL is not None: p["upper_arm.L"] = uarm(+1, *uaL)
    if faL is not None: p["forearm.L"] = farm(+1, *faL)
    if haL is not None: p["hand.L"] = wrist(+1, *haL)
    if shR is not None: p["shoulder.R"] = clav(-1, *shR)
    if uaR is not None: p["upper_arm.R"] = uarm(-1, *uaR)
    if faR is not None: p["forearm.R"] = farm(-1, *faR)
    if haR is not None: p["hand.R"] = wrist(-1, *haR)
    if thL is not None: p["thigh.L"] = thigh(+1, *thL)
    if knL is not None: p["shin.L"] = knee(knL) if isinstance(knL, (int, float)) else knee(*knL)
    if ftL is not None: p["foot.L"] = ankle(ftL) if isinstance(ftL, (int, float)) else ankle(*ftL)
    if thR is not None: p["thigh.R"] = thigh(-1, *thR)
    if knR is not None: p["shin.R"] = knee(knR) if isinstance(knR, (int, float)) else knee(*knR)
    if ftR is not None: p["foot.R"] = ankle(ftR) if isinstance(ftR, (int, float)) else ankle(*ftR)
    return p


def over(base, **changes):
    """Clones a pose dict and overrides specific bones using make_pose() kwargs or raw bone names."""
    out = dict(base)
    named = {}
    for k, v in changes.items():
        if k in ("hips", "spine", "chest", "neck", "head",
                 "shL", "uaL", "faL", "haL", "shR", "uaR", "faR", "haR",
                 "thL", "knL", "ftL", "thR", "knR", "ftR"):
            named[k] = v
        else:
            out[k.replace("__", ".")] = v
    if named:
        out.update(make_pose(**named))
    return out


def _rest_canonical_compensation(arm, palm_fwd_deg=0.0):
    """Per-bone armature-space rotation C_arm[b] that straightens THIS character's rest A-pose / bent limbs
    into the exact canonical T-pose before applying canonical animations."""
    c_arm = {}
    for bname, _ in BONES:
        b = arm.data.bones[bname]
        if bname in CANON_DIR:
            rest_dir = (b.tail_local - b.head_local).normalized()
            q = rest_dir.rotation_difference(CANON_DIR[bname])
            # For Rodin models whose palms face forward instead of down in rest pose (Ucup, Bang Kodir),
            # roll forearm/hand around canonical X axis so palms match the canonical downward rest orientation.
            if palm_fwd_deg and bname in ("forearm.L", "hand.L", "forearm.R", "hand.R"):
                q = _rot("X", palm_fwd_deg) @ q
            c_arm[bname] = q
        else:
            c_arm[bname] = Quaternion()
    return c_arm


def _root_quat(root_rot):
    q = Quaternion()
    for axis, deg in root_rot:
        q = _rot(axis, deg) @ q
    return q


def key_pose(arm, frame, pose, hips_offset=(0, 0, 0), root_rot=(), ground="lowest", palm_fwd_deg=0.0):
    """Solves exact hierarchical pose quaternions with A-pose compensation and automatic foot grounding,
    then inserts keyframes at `frame`."""
    c_arm = _rest_canonical_compensation(arm, palm_fwd_deg=palm_fwd_deg)
    r_rest = {b.name: b.matrix_local.to_quaternion() for b in arm.data.bones}

    # 1. Forward kinematics in canonical T-pose space: W_canon[b] = W_canon[parent] @ L_canon[b]
    w_canon = {}
    a_target = {}
    for bname, parent in BONES:
        if bname == "root":
            l_q = _root_quat(root_rot)
            w_canon[bname] = l_q
        else:
            l_q = pose.get(bname, Quaternion())
            w_canon[bname] = w_canon[parent] @ l_q
        a_target[bname] = w_canon[bname] @ c_arm[bname]

    # 2. Convert armature-space targets to Blender pose-bone local quaternions:
    #    Q_pose[b] = R_rest[b]^-1 @ A_target[parent]^-1 @ A_target[b] @ R_rest[b]
    for bname, parent in BONES:
        pb = arm.pose.bones[bname]
        pb.rotation_mode = "QUATERNION"
        a_par = a_target[parent] if parent else Quaternion()
        q_pose = r_rest[bname].inverted() @ a_par.inverted() @ a_target[bname] @ r_rest[bname]
        pb.rotation_quaternion = q_pose

    # 3. Auto-ground supporting feet via exact pure-FK (zero depsgraph/NLA clobbering, 10x faster!)
    hx, hy, hz = hips_offset
    hips_pb = arm.pose.bones["hips"]
    hips_rest_q_inv = r_rest["hips"].inverted()

    if ground is not None:
        head_pos = {}
        tail_pos = {}
        for bname, parent in BONES:
            b = arm.data.bones[bname]
            if parent is None:
                head_pos[bname] = b.head_local.copy()
            else:
                pb_data = arm.data.bones[parent]
                rel = b.head_local - pb_data.head_local
                if bname == "hips":
                    rel = rel + Vector((hx, hy, 0.0))
                head_pos[bname] = head_pos[parent] + (a_target[parent] @ rel)
            tail_pos[bname] = head_pos[bname] + (a_target[bname] @ (b.tail_local - b.head_local))

        def foot_drop(side_name):
            fb = arm.data.bones[side_name]
            rest_min_z = min(fb.head_local.z, fb.tail_local.z)
            pose_min_z = min(head_pos[side_name].z, tail_pos[side_name].z)
            return rest_min_z - pose_min_z

        if ground == "L":
            dz = foot_drop("foot.L")
        elif ground == "R":
            dz = foot_drop("foot.R")
        else:  # "lowest": lift/drop hips so the LOWEST foot sits cleanly at rest floor Z=0
            dz = max(foot_drop("foot.L"), foot_drop("foot.R"))
        hz = dz + hz

    hips_pb.location = hips_rest_q_inv @ Vector((hx, hy, hz))

    for bname, _ in BONES:
        arm.pose.bones[bname].keyframe_insert("rotation_quaternion", frame=frame)
    hips_pb.keyframe_insert("location", frame=frame)


def _smooth_action_curves(action):
    """Applies smooth AUTO_CLAMPED Bezier handles (Blender 4/5 layered-action safe) and fixes quaternion flips."""
    fcurves = []
    if hasattr(action, "fcurves") and len(action.fcurves):
        fcurves = list(action.fcurves)
    elif hasattr(action, "layers"):
        for layer in action.layers:
            for strip in layer.strips:
                for bag in getattr(strip, "channelbags", []):
                    fcurves.extend(bag.fcurves)

    # Fix quaternion antipodal flips (q vs -q) per bone so slerp never takes the long 300-deg way around!
    quat_groups = {}
    for fc in fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "BEZIER"
            kp.handle_left_type = "AUTO_CLAMPED"
            kp.handle_right_type = "AUTO_CLAMPED"
        if fc.data_path.endswith(".rotation_quaternion"):
            quat_groups.setdefault(fc.data_path, {})[fc.array_index] = fc

    for path, axes in quat_groups.items():
        if len(axes) != 4:
            continue
        n = min(len(axes[i].keyframe_points) for i in range(4))
        prev = None
        for k in range(n):
            q = [axes[i].keyframe_points[k].co.y for i in range(4)]
            if prev is not None and sum(a * b for a, b in zip(prev, q)) < 0:
                q = [-v for v in q]
                for i in range(4):
                    axes[i].keyframe_points[k].co.y = q[i]
            prev = q
        for i in range(4):
            axes[i].update()


def make_action(arm, name, keys, loop=False, palm_fwd_deg=0.0):
    """keys: list of (time_s, pose, [hips_offset], [root_rot], [ground]).
    ground defaults to 'lowest' (auto-plants lowest foot on Z=0); pass None for airborne/fall frames."""
    action = bpy.data.actions.new(name)
    arm.animation_data_create()
    arm.animation_data.use_nla = False
    arm.animation_data.action = action
    for item in keys:
        t, pose = item[0], item[1]
        hips = item[2] if len(item) > 2 else (0, 0, 0)
        root = item[3] if len(item) > 3 else ()
        ground = item[4] if len(item) > 4 else "lowest"
        key_pose(arm, 1 + round(t * FPS), pose, hips, root, ground=ground, palm_fwd_deg=palm_fwd_deg)
    _smooth_action_curves(action)
    action.use_fake_user = True
    track = arm.animation_data.nla_tracks.new()
    track.name = name
    strip = track.strips.new(name, 1, action)
    strip.name = name
    arm.animation_data.action = None
    return action


# ───────────────────────────── base fighting poses & 25 natural clips ─────────────────────────────

# Athletic orthodox fighting guard: left foot forward, right foot back, torso angled slightly right (-18 deg),
# elbows tucked beside ribs, fists protecting chin/ribs (NO chicken wings, NO waiter-tray palms!).
GUARD = make_pose(
    hips=(4, 0, -14), spine=(6, 0, -6), chest=(4, 0, 4), neck=(-4, 0, 10), head=(-4, 0, 8),
    shL=(4, 10), uaL=(56, 36, 12), faL=(102, 12), haL=(4, 0),
    shR=(4, 6),  uaR=(62, 24, 18), faR=(116, 18), haR=(6, 0),
    thL=(22, 8, 12), knL=28, ftL=6,
    thR=(-18, 10, 18), knR=24, ftR=-6,
)

# Natural relaxed standing pose (arms comfortably at sides, slight elbow curve, slight knee softness).
RELAXED = make_pose(
    hips=(0, 0, 0), spine=(2, 0, 0), chest=(0, 0, 0), head=(0, 0, 0),
    shL=(0, 0), uaL=(76, 4, 0), faL=(14, 0), haL=(0, 0),
    shR=(0, 0), uaR=(76, 4, 0), faR=(14, 0), haR=(0, 0),
    thL=(2, 4, 6), knL=6, ftL=4,
    thR=(2, 4, 6), knR=6, ftR=4,
)


def author_clips(arm, H, palm_fwd_deg=0.0):
    """Authors all 25 combat & locomotion clips with natural weight shifts, counter-rotation,
    tucked guards, grounded feet, and exact impact timing matching ActorAnimator.s_impact."""
    g = GUARD
    P = lambda **kw: over(g, **kw)  # noqa: E731
    A = lambda name, keys, loop=False: make_action(arm, name, keys, loop=loop, palm_fwd_deg=palm_fwd_deg)  # noqa: E731

    # 1. IDLE (loop 1.2s): rhythmic fighter breathing + subtle weight bounce + guard weave
    idle_down = P(
        hips=(7, 0, -16), spine=(8, 0, -6), chest=(5, 0, 4), head=(-6, 0, 12),
        shL=(6, 12), uaL=(58, 38, 14), faL=(108, 14),
        shR=(6, 8),  uaR=(64, 26, 20), faR=(120, 20),
        thL=(28, 9, 12), knL=38, ftL=10,
        thR=(-20, 10, 18), knR=32, ftR=-12,
    )
    idle_sway = P(
        hips=(5, 2, -12), spine=(5, -2, -4), chest=(3, 0, 6), head=(-4, 0, 10),
        uaL=(54, 42, 10), faL=(98, 10),
        uaR=(60, 28, 18), faR=(114, 18),
        thL=(24, 8, 12), knL=30, ftL=6,
        thR=(-16, 10, 18), knR=26, ftR=-10,
    )
    A("idle", [(0.0, g), (0.35, idle_down), (0.7, idle_sway), (1.0, idle_down), (1.2, g)], loop=True)

    # 2. WALK (loop 0.72s): real 4-phase athletic combat stride with opposite arm swing & hip/chest counter-twist
    w_L_contact = make_pose(
        hips=(6, 0, 10), spine=(5, 0, -8), chest=(4, 0, -10), neck=(-3, 0, 6), head=(-3, 0, 6),
        shL=(0, -8), uaL=(66, -16, 4), faL=(48, 8),
        shR=(4, 12), uaR=(56, 36, 12), faR=(82, 14),
        thL=(34, 4, 4), knL=10, ftL=14,
        thR=(-24, 4, 6), knR=26, ftR=-16,
    )
    w_L_pass = make_pose(
        hips=(5, 3, 2), spine=(5, -2, -2), chest=(3, 0, -2), head=(-3, 0, 2),
        shL=(2, 2), uaL=(64, 10, 6), faL=(64, 10),
        shR=(2, 4), uaR=(64, 16, 8), faR=(68, 12),
        thL=(12, 4, 4), knL=16, ftL=4,
        thR=(16, 5, 6), knR=62, ftR=-20,
    )
    w_R_contact = make_pose(
        hips=(6, 0, -10), spine=(5, 0, 8), chest=(4, 0, 10), neck=(-3, 0, -6), head=(-3, 0, -6),
        shL=(4, 12), uaL=(56, 36, 12), faL=(82, 14),
        shR=(0, -8), uaR=(66, -16, 4), faR=(48, 8),
        thL=(-24, 4, 6), knL=26, ftL=-16,
        thR=(34, 4, 4), knR=10, ftR=14,
    )
    w_R_pass = make_pose(
        hips=(5, -3, -2), spine=(5, 2, 2), chest=(3, 0, 2), head=(-3, 0, -2),
        shL=(2, 4), uaL=(64, 16, 8), faL=(68, 12),
        shR=(2, 2), uaR=(64, 10, 6), faR=(64, 10),
        thL=(16, 5, 6), knL=62, ftL=-20,
        thR=(12, 4, 4), knR=16, ftR=4,
    )
    A("walk", [
        (0.0, w_L_contact, (0, 0, 0), (), "L"),
        (0.18, w_L_pass, (0, 0, 0.015 * H), (), "L"),
        (0.36, w_R_contact, (0, 0, 0), (), "R"),
        (0.54, w_R_pass, (0, 0, 0.015 * H), (), "R"),
        (0.72, w_L_contact, (0, 0, 0), (), "L"),
    ], loop=True)

    # 3. JAB (0.36s, impact @ 0.28 = 0.10s): snappy dead-straight left jab (|torso_twist|+sh+ua ≈ 90 deg!)
    jab_wind = P(hips=(6, 0, -10), spine=(6, 0, 2), chest=(4, 0, 4), uaL=(58, 22, 14), faL=(118, 14))
    jab_hit = P(
        hips=(6, 0, -14), spine=(6, 0, -8), chest=(4, 0, -10), neck=(-4, 0, 14), head=(-4, 0, 18),
        shL=(6, 14), uaL=(6, 44, -8), faL=(6, -12), haL=(4, 0),
        shR=(6, 4),  uaR=(64, 24, 20), faR=(124, 22),
        thL=(32, 8, 8), knL=34, ftL=4,
        thR=(-24, 10, 20), knR=22, ftR=-10,
    )
    A("jab", [(0.0, g), (0.04, jab_wind), (0.10, jab_hit, (0, -0.06 * H, 0)), (0.18, jab_hit, (0, -0.05 * H, 0)), (0.36, g)])

    # 4. CROSS (0.42s, impact @ 0.30 = 0.125s): heavy dead-straight right cross with full hip/shoulder drive
    cross_wind = P(
        hips=(6, 0, -24), spine=(6, 0, -14), chest=(4, 0, -12), head=(-4, 0, 22),
        shR=(4, -14), uaR=(56, -8, 16), faR=(116, 16),
        uaL=(52, 46, 10), faL=(96, 10),
    )
    cross_hit = P(
        hips=(8, 0, 14), spine=(8, 0, 12), chest=(6, 0, 12), neck=(-5, 0, -18), head=(-4, 0, -20),
        shR=(8, 14), uaR=(6, 38, -10), faR=(6, -14), haR=(4, 0),
        shL=(6, -4), uaL=(64, 24, 18), faL=(124, 22),
        thL=(34, 8, 10), knL=38, ftL=4,
        thR=(-28, 8, 24), knR=20, ftR=-12,
    )
    A("cross", [(0.0, g), (0.06, cross_wind), (0.125, cross_hit, (0, -0.09 * H, 0)), (0.22, cross_hit, (0, -0.08 * H, 0)), (0.42, g)])

    # 5. HOOK (0.46s, impact @ 0.43 = 0.20s): explosive horizontal right hook with hip whip
    hook_wind = P(
        hips=(8, 0, -26), spine=(8, -4, -16), chest=(6, -4, -16), head=(-4, 0, 28),
        shR=(4, -16), uaR=(18, -14, -12), faR=(92, -10),
        uaL=(58, 36, 16), faL=(116, 18),
        thL=(26, 8, 12), knL=34, thR=(-22, 12, 20), knR=30,
    )
    hook_hit = P(
        hips=(8, 0, 16), spine=(8, 4, 18), chest=(6, 4, 18), neck=(-4, 0, -22), head=(-4, 0, -24),
        shR=(8, 10), uaR=(12, 24, -18), faR=(96, -18), haR=(4, 0),
        shL=(4, -8), uaL=(66, 20, 18), faL=(124, 22),
        thL=(30, 8, 6), knL=34, ftL=4,
        thR=(-24, 10, 28), knR=26, ftR=-10,
    )
    A("hook", [(0.0, g), (0.10, hook_wind), (0.20, hook_hit, (0, -0.06 * H, 0)), (0.29, hook_hit, (0, -0.05 * H, 0)), (0.46, g)])

    # 6. UPPERCUT (0.60s, impact @ 0.45 = 0.27s): deep crouch drop -> explosive skyward drive
    upper_wind = P(
        hips=(14, -4, -22), spine=(14, -6, -12), chest=(10, -4, -10), head=(-10, 4, 22),
        shR=(-6, -6), uaR=(64, -10, 18), faR=(92, 42),
        uaL=(56, 38, 16), faL=(112, 18),
        thL=(42, 10, 12), knL=58, ftL=14,
        thR=(-18, 12, 20), knR=48, ftR=-12,
    )
    upper_hit = P(
        hips=(-6, 4, 14), spine=(-10, 4, 12), chest=(-8, 4, 12), neck=(6, 0, -16), head=(-4, 0, -18),
        shR=(14, 10), uaR=(-14, 34, 38), faR=(98, 44), haR=(8, 0),
        shL=(4, -6),  uaL=(66, 16, 16), faL=(122, 20),
        thL=(12, 8, 8), knL=14, ftL=2,
        thR=(-22, 10, 24), knR=12, ftR=-10,
    )
    A("uppercut", [(0.0, g), (0.15, upper_wind), (0.27, upper_hit, (0, -0.05 * H, 0)), (0.39, upper_hit, (0, -0.04 * H, 0)), (0.60, g)])

    # 7. KICK (0.52s, impact @ 0.42 = 0.22s): crisp martial-arts front teep/push kick (compact guard, torso counter-lean!)
    kick_chamber = P(
        hips=(-4, 4, -8), spine=(4, 2, -6), chest=(4, 0, 2), head=(-2, 0, 8),
        uaL=(58, 30, 14), faL=(106, 16),
        uaR=(62, 18, 16), faR=(116, 18),
        thL=(12, 4, 10), knL=18, ftL=6,
        thR=(78, 6, 4), knR=105, ftR=-18,
    )
    kick_hit = P(
        hips=(-14, 6, 10), spine=(-10, 4, -4), chest=(-8, 2, -6), neck=(10, 0, 2), head=(6, 0, 0),
        shL=(4, 10), uaL=(54, 40, 14), faL=(102, 16),
        shR=(0, -8), uaR=(64, -10, 10), faR=(82, 10),
        thL=(8, 4, 14), knL=12, ftL=4,
        thR=(88, 4, 4), knR=6, ftR=12,
    )
    A("kick", [
        (0.0, g, (0, 0, 0), (), "L"),
        (0.11, kick_chamber, (0, 0, 0), (), "L"),
        (0.22, kick_hit, (0, -0.04 * H, 0), (), "L"),
        (0.32, kick_hit, (0, -0.03 * H, 0), (), "L"),
        (0.42, kick_chamber, (0, 0, 0), (), "L"),
        (0.52, g, (0, 0, 0), (), "lowest"),
    ])

    # 8. ROUNDKICK (0.56s, impact @ 0.43 = 0.24s): high whipping roundhouse kick with pivoted hips & torso counter-lean
    rk_hit = make_pose(
        hips=(-6, 22, 42), spine=(-8, 16, 10), chest=(-6, 10, -14), neck=(6, -12, -20), head=(4, -10, -18),
        shL=(4, 10), uaL=(56, 36, 14), faL=(104, 16),
        shR=(0, -6), uaR=(62, -16, 10), faR=(88, 10),
        thL=(10, 8, 28), knL=16, ftL=6,
        thR=(76, 38, -28), knR=8, ftR=-32,
    )
    A("roundkick", [
        (0.0, g, (0, 0, 0), (), "L"),
        (0.12, kick_chamber, (0, 0, 0), (), "L"),
        (0.24, rk_hit, (0, -0.03 * H, 0), [("Z", 22)], "L"),
        (0.34, rk_hit, (0, -0.02 * H, 0), [("Z", 32)], "L"),
        (0.56, g, (0, 0, 0), (), "lowest"),
    ])

    # 9. SWEEP (0.62s, impact @ 0.48 = 0.30s): deep crouching spinning sweep with hand bracing balance
    sweep_pose = make_pose(
        hips=(20, 6, 18), spine=(24, 6, 12), chest=(16, 4, 8), head=(-18, 0, -24),
        shL=(6, 12), uaL=(58, 34, 10), faL=(52, 0),
        shR=(0, -8), uaR=(42, -18, 8), faR=(48, 0),
        thL=(76, 14, 18), knL=118, ftL=24,
        thR=(38, 48, 16), knR=8, ftR=-22,
    )
    A("sweep", [
        (0.0, g),
        (0.12, sweep_pose, (0, 0, 0), [("Z", 35)], "L"),
        (0.30, sweep_pose, (0, 0, 0), [("Z", 170)], "L"),
        (0.45, sweep_pose, (0, 0, 0), [("Z", 315)], "L"),
        (0.62, g),
    ])

    # 10. SPIN (0.56s, impact @ 0.45 = 0.25s): aerial tornado kick
    spin_pose = make_pose(
        hips=(-4, 12, 16), spine=(4, 8, 8), chest=(4, 4, 4), head=(-4, -6, -16),
        shL=(6, 10), uaL=(52, 42, 14), faL=(108, 16),
        shR=(6, 10), uaR=(52, 42, 14), faR=(108, 16),
        thL=(46, 10, 8), knL=86, ftR=-26,
        thR=(72, 34, -20), knR=10, ftL=-22,
    )
    A("spin", [
        (0.0, g),
        (0.10, spin_pose, (0, 0, 0.14 * H), [("Z", 60)], None),
        (0.25, spin_pose, (0, 0, 0.18 * H), [("Z", 180)], None),
        (0.40, spin_pose, (0, 0, 0.14 * H), [("Z", 315)], None),
        (0.56, g),
    ])

    # 11. SLAM (0.74s, impact @ 0.45 = 0.33s): overhead two-hand windup -> ground-shattering smash
    slam_up = make_pose(
        hips=(-8, 0, 0), spine=(-10, 0, 0), chest=(-10, 0, 0), head=(-14, 0, 0),
        shL=(18, 12), uaL=(-62, 48, 22), faL=(42, 18), haL=(12, 0),
        shR=(18, 12), uaR=(-62, 48, 22), faR=(42, 18), haR=(12, 0),
        thL=(16, 12, 10), knL=22, ftL=6,
        thR=(-12, 12, 12), knR=18, ftR=-6,
    )
    slam_hit = make_pose(
        hips=(16, 0, 0), spine=(18, 0, 0), chest=(14, 0, 0), neck=(-10, 0, 0), head=(-12, 0, 0),
        shL=(-4, 18), uaL=(36, 56, -12), faL=(24, 0), haL=(14, 0),
        shR=(-4, 18), uaR=(36, 56, -12), faR=(24, 0), haR=(14, 0),
        thL=(46, 16, 10), knL=62, ftL=16,
        thR=(-20, 16, 14), knR=52, ftR=-14,
    )
    A("slam", [
        (0.0, g),
        (0.20, slam_up, (0, 0.03 * H, 0)),
        (0.33, slam_hit, (0, -0.10 * H, 0)),
        (0.49, slam_hit, (0, -0.09 * H, 0)),
        (0.74, g),
    ])

    # 12. SLASH (0.50s, impact @ 0.48 = 0.24s): high diagonal weapon/hand chop -> sweeping follow-through
    slash_wind = P(
        hips=(6, 0, -24), spine=(4, -4, -18), chest=(-4, -4, -18), head=(2, 4, 30),
        shR=(14, -8), uaR=(-48, 24, 28), faR=(68, 24), haR=(-12, 0),
        uaL=(56, 40, 14), faL=(102, 16),
    )
    slash_hit = P(
        hips=(10, 0, 18), spine=(10, 4, 16), chest=(8, 4, 18), neck=(-6, 0, -20), head=(-6, 0, -22),
        shR=(2, 12), uaR=(28, 38, -20), faR=(14, -18), haR=(20, 0),
        shL=(2, -10), uaL=(66, 8, 12), faL=(112, 16),
        thL=(34, 10, 10), knL=42, ftL=8,
        thR=(-26, 10, 22), knR=26, ftR=-10,
    )
    A("slash", [(0.0, g), (0.14, slash_wind), (0.24, slash_hit, (0, -0.08 * H, 0)), (0.34, slash_hit, (0, -0.07 * H, 0)), (0.50, g)])

    # 13. THRUST (0.45s, impact @ 0.27 = 0.12s): deep forward fencing/spear lunge
    thrust_wind = P(
        hips=(8, 0, -24), spine=(6, 0, -14), chest=(4, 0, -12), head=(-4, 0, 24),
        shR=(2, -16), uaR=(52, -18, 12), faR=(108, 12),
    )
    thrust_hit = P(
        hips=(12, 0, 14), spine=(12, 0, 12), chest=(10, 0, 12), neck=(-8, 0, -16), head=(-8, 0, -16),
        shR=(6, 14), uaR=(10, 40, -4), faR=(6, -6), haR=(12, 0),
        shL=(0, -12), uaL=(68, -14, 8), faL=(96, 10),
        thL=(46, 10, 8), knL=52, ftL=6,
        thR=(-34, 10, 24), knR=18, ftR=-16,
    )
    A("thrust", [(0.0, g), (0.06, thrust_wind), (0.12, thrust_hit, (0, -0.14 * H, 0)), (0.25, thrust_hit, (0, -0.13 * H, 0)), (0.45, g)])

    # 14. GRAB (1.0s, impact @ 0.15 = 0.15s): athletic clinch reach
    grab_pose = P(
        hips=(8, 0, -4), spine=(10, 0, 0), chest=(8, 0, 0), head=(-10, 0, 4),
        shL=(6, 18), uaL=(26, 62, 14), faL=(42, 20), haL=(-12, 0),
        shR=(6, 18), uaR=(26, 62, 14), faR=(42, 20), haR=(-12, 0),
        thL=(28, 10, 10), knL=38, ftL=10,
        thR=(-22, 10, 16), knR=30, ftR=-10,
    )
    A("grab", [(0.0, g), (0.15, grab_pose, (0, -0.05 * H, 0)), (1.0, grab_pose, (0, -0.05 * H, 0))])

    # 15. THROW (0.60s, impact @ 0.58 = 0.35s): pull back -> explosive judo/brawler shoulder toss
    throw_load = over(grab_pose, hips=(6, 0, -24), spine=(4, 0, -20), chest=(2, 0, -22), head=(-4, 0, 32),
                      uaL=(38, 42, 22), faL=(82, 24), uaR=(38, 42, 22), faR=(82, 24))
    throw_rel = make_pose(
        hips=(12, 0, 18), spine=(14, 4, 14), chest=(12, 4, 14), neck=(-8, 0, -18), head=(-8, 0, -20),
        shL=(10, 16), uaL=(-16, 56, 10), faL=(18, 8),
        shR=(10, 12), uaR=(-16, 36, 10), faR=(18, 8),
        thL=(36, 12, 8), knL=42, ftL=6,
        thR=(-26, 12, 22), knR=24, ftR=-10,
    )
    A("throw", [(0.0, grab_pose), (0.18, throw_load), (0.35, throw_rel, (0, -0.08 * H, 0)), (0.60, g)])

    # 16. CARRY (loop 1.0s): heavy prop lifted cleanly overhead
    carry_pose = make_pose(
        hips=(4, 0, 0), spine=(-4, 0, 0), chest=(-4, 0, 0), head=(4, 0, 0),
        shL=(18, 6), uaL=(-68, 22, 34), faL=(42, 30), haL=(-35, 0),
        shR=(18, 6), uaR=(-68, 22, 34), faR=(42, 30), haR=(-35, 0),
        thL=(18, 10, 8), knL=26, ftL=8,
        thR=(-12, 10, 10), knR=22, ftR=-8,
    )
    A("carry", [(0.0, carry_pose), (0.5, over(carry_pose, knL=30, knR=26)), (1.0, carry_pose)], loop=True)

    # 17. CAST (1.0s, impact @ 0.30 = 0.30s): gather power -> double-palm energy surge
    cast_in = make_pose(
        hips=(8, 0, 0), spine=(8, 0, 0), chest=(6, 0, 0), head=(6, 0, 0),
        shL=(4, 10), uaL=(52, 42, 14), faL=(112, 35),
        shR=(4, 10), uaR=(52, 42, 14), faR=(112, 35),
        thL=(22, 12, 10), knL=32, ftL=10, thR=(22, 12, 10), knR=32, ftR=10,
    )
    cast_out = make_pose(
        hips=(-6, 0, 0), spine=(-8, 0, 0), chest=(-10, 0, 0), head=(-12, 0, 0),
        shL=(8, 16), uaL=(8, 68, 10), faL=(14, 12), haL=(-42, 0),
        shR=(8, 16), uaR=(8, 68, 10), faR=(14, 12), haR=(-42, 0),
        thL=(24, 14, 12), knL=28, ftL=4, thR=(-16, 14, 14), knR=20, ftR=-6,
    )
    A("cast", [(0.0, g), (0.14, cast_in), (0.30, cast_out, (0, -0.04 * H, 0)), (0.68, cast_out, (0, -0.04 * H, 0)), (1.0, g)])

    # 18. ROAR (1.0s, impact @ 0.30 = 0.30s): grounded power stance throwing arms wide, chest puffed, head back
    roar_in = P(hips=(10, 0, 0), spine=(12, 0, 0), chest=(8, 0, 0), head=(10, 0, 0),
                uaL=(56, 46, 14), faL=(118, 18), uaR=(56, 46, 14), faR=(118, 18),
                thL=(28, 14, 12), knL=40, thR=(28, 14, 12), knR=40)
    roar_out = make_pose(
        hips=(-6, 0, 0), spine=(-12, 0, 0), chest=(-14, 0, 0), neck=(-10, 0, 0), head=(-18, 0, 0),
        shL=(10, -14), uaL=(26, -24, 34), faL=(78, 22), haL=(10, 0),
        shR=(10, -14), uaR=(26, -24, 34), faR=(78, 22), haR=(10, 0),
        thL=(18, 18, 16), knL=28, ftL=10,
        thR=(18, 18, 16), knR=28, ftR=10,
    )
    A("roar", [(0.0, g), (0.12, roar_in), (0.30, roar_out), (0.76, roar_out), (1.0, g)])

    # 19. COUNTER (0.60s, impact @ 0.66 = 0.40s): tight cross-forearm parry -> explosive counter cross
    block_pose = P(
        hips=(8, 0, -18), spine=(10, 0, -6), chest=(8, 0, -4), head=(-6, 0, 14),
        shL=(12, 16), uaL=(42, 56, 26), faL=(122, 12),
        shR=(12, 16), uaR=(46, 52, 26), faR=(126, 12),
        thL=(28, 10, 12), knL=38, ftL=10,
        thR=(-22, 10, 18), knR=32, ftR=-10,
    )
    A("counter", [(0.0, g), (0.06, block_pose), (0.30, block_pose), (0.40, cross_hit, (0, -0.09 * H, 0)), (0.60, g)])

    # 20. HIT (0.34s): crisp upper-body recoil stagger
    hit_pose = make_pose(
        hips=(-8, 0, -10), spine=(-14, -4, -10), chest=(-16, -4, -8), neck=(-12, 0, -6), head=(-18, 6, 8),
        shL=(8, -10), uaL=(48, -12, 24), faL=(78, 20),
        shR=(8, -10), uaR=(46, -16, 26), faR=(72, 22),
        thL=(22, 8, 8), knL=28, ftL=6,
        thR=(-18, 8, 14), knR=26, ftR=-8,
    )
    A("hit", [(0.0, g), (0.07, hit_pose, (0, 0.08 * H, 0)), (0.16, hit_pose, (0, 0.06 * H, 0)), (0.34, g)])

    # 21. KNOCKDOWN (1.0s): realistic dynamic fall back (knees bent, arms thrown up, lands flat on back!)
    kd_air = make_pose(
        hips=(-14, 0, 0), spine=(-14, 0, 0), chest=(-12, 0, 0), head=(12, 0, 0),
        shL=(12, -10), uaL=(22, 18, 28), faL=(52, 20),
        shR=(12, -10), uaR=(22, 18, 28), faR=(52, 20),
        thL=(42, 12, 10), knL=58, ftL=-18,
        thR=(28, 10, 10), knR=44, ftR=-16,
    )
    kd_flat = make_pose(
        hips=(0, 0, 0), spine=(-4, 0, 0), chest=(-4, 0, 0), head=(12, 0, 8),
        shL=(0, -8), uaL=(54, -8, 18), faL=(24, 30),
        shR=(0, -8), uaR=(48, -12, 22), faR=(32, 28),
        thL=(8, 12, 14), knL=14, ftL=-22,
        thR=(4, 10, 12), knR=10, ftR=-20,
    )
    # Root tips -86 deg around X (lying on back); lift hips along armature -Y (= world +Z when tipped back!)
    A("knockdown", [
        (0.0, hit_pose, (0, 0.06 * H, 0), (), None),
        (0.24, kd_air, (0, -0.04 * H, -0.02 * H), [("X", -52)], None),
        (0.45, kd_flat, (0, -0.085 * H, -0.02 * H), [("X", -86)], None),
        (0.56, over(kd_flat, knL=24, knR=18), (0, -0.105 * H, -0.02 * H), [("X", -84)], None),
        (0.68, kd_flat, (0, -0.085 * H, -0.02 * H), [("X", -86)], None),
        (1.0, kd_flat, (0, -0.085 * H, -0.02 * H), [("X", -86)], None),
    ])

    # 22. GETUP (0.64s): push up off back -> athletic lunge knee -> fighting guard
    getup_kneel = make_pose(
        hips=(20, 0, -6), spine=(18, 0, 0), chest=(12, 0, 0), head=(-22, 0, 6),
        shL=(4, 12), uaL=(48, 42, 8), faL=(68, 10),
        shR=(4, 12), uaR=(54, 36, 12), faR=(82, 12),
        thL=(86, 10, 8), knL=98, ftL=12,
        thR=(-10, 10, 10), knR=102, ftR=-32,
    )
    A("getup", [
        (0.0, kd_flat, (0, -0.085 * H, -0.02 * H), [("X", -86)], None),
        (0.24, getup_kneel, (0, 0, 0), [("X", -16)], "L"),
        (0.44, over(g, knL=52, knR=44, spine=(14, 0, -4)), (0, 0, 0), (), "lowest"),
        (0.64, g),
    ])

    # 23. JUMP (0.60s): athletic aerial tuck with ready guard
    jump_tuck = make_pose(
        hips=(8, 0, -10), spine=(8, 0, -4), chest=(6, 0, 2), head=(-8, 0, 8),
        shL=(8, 10), uaL=(44, 34, 14), faL=(98, 16),
        shR=(8, 10), uaR=(48, 28, 16), faR=(108, 18),
        thL=(68, 10, 10), knL=98, ftL=-28,
        thR=(36, 10, 12), knR=84, ftR=-26,
    )
    A("jump", [(0.0, g, (0, 0, 0), (), None), (0.14, jump_tuck, (0, 0, 0.04 * H), (), None), (0.60, jump_tuck, (0, 0, 0.02 * H), (), None)])

    # 24. DOWNED (loop 2.0s): kneeling injured breathing waiting for co-op revive
    downed_a = make_pose(
        hips=(22, 0, 0), spine=(24, 0, 0), chest=(20, 0, 0), head=(14, 0, 0),
        shL=(-4, 14), uaL=(54, 36, 8), faL=(64, 0),
        shR=(-4, 14), uaR=(56, 32, 10), faR=(74, 0),
        thL=(86, 10, 8), knL=98, ftL=12,
        thR=(-6, 10, 10), knR=104, ftR=-36,
    )
    downed_b = over(downed_a, spine=(29, 0, 0), chest=(24, 0, 0), head=(20, 0, 0))
    A("downed", [(0.0, downed_a, (0, 0, 0), (), "L"), (1.0, downed_b, (0, 0, 0), (), "L"), (2.0, downed_a, (0, 0, 0), (), "L")], loop=True)

    # 25. VICTORY (loop 1.5s): proud fist-pump stance
    win_a = make_pose(
        hips=(-4, 0, -10), spine=(-6, 0, -4), chest=(-6, 0, 4), head=(-8, 0, 10),
        shL=(2, 0),  uaL=(66, 8, 8),   faL=(42, 12),
        shR=(14, 6), uaR=(-48, 22, 42), faR=(62, 22), haR=(10, 0),
        thL=(12, 10, 10), knL=14, ftL=4,
        thR=(-10, 10, 14), knR=12, ftR=-4,
    )
    win_b = over(win_a, shR=(18, 8), uaR=(-58, 24, 46), faR=(54, 24), chest=(-9, 0, 6))
    A("victory", [(0.0, g), (0.35, win_a), (0.90, win_b), (1.50, win_a)], loop=True)


# ───────────────────────────── export + build ─────────────────────────────

def export(obj, arm, path):
    if arm.animation_data:
        arm.animation_data.action = None
        arm.animation_data.use_nla = True
        for t in arm.animation_data.nla_tracks:
            t.mute = False
    with ctx(arm, [obj, arm]):
        bpy.ops.export_scene.gltf(
            filepath=path,
            export_format="GLB",
            use_selection=True,
            export_yup=True,
            export_skins=True,
            export_animations=True,
            export_animation_mode="NLA_TRACKS",
            export_force_sampling=True,
            export_image_format="JPEG",
            export_apply=False,
        )


def build_character(key, source, out_dir, height=1.8, lod0_faces=14000, lod1_faces=4500, texture=1024, spec=None, apply_styles=True):
    spec = spec or CHARACTER_SPECS.get(key, {})
    height = spec.get("height", height)
    palm_fwd_deg = spec.get("palm_fwd", 0.0)
    clear_scene()
    obj = import_model(source)
    obj.name = key
    normalise(obj, height)
    shrink_textures(obj, texture)
    decimate(obj, lod0_faces)
    arm, H = build_armature(obj, key, spec)
    method = skin(obj, arm, H, spec)
    author_clips(arm, H, palm_fwd_deg=palm_fwd_deg)
    style_name = None
    if apply_styles:
        tools_dir = os.path.dirname(os.path.abspath(__file__))
        if tools_dir not in sys.path:
            sys.path.insert(0, tools_dir)
        import character_styles as _cs
        style_name = _cs.apply_style(key, arm, H)
    os.makedirs(out_dir, exist_ok=True)
    lod0 = os.path.join(out_dir, key + ".glb")
    export(obj, arm, lod0)

    # LOD1 shares the exact rig, clips, and smooth weights (decimated from LOD0 + re-limited to 4 weights).
    decimate(obj, lod1_faces)
    with ctx(obj):
        bpy.ops.object.mode_set(mode="WEIGHT_PAINT")
        bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
        bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)
        bpy.ops.object.mode_set(mode="OBJECT")
    export(obj, arm, os.path.join(out_dir, key + "_lod1.glb"))
    print(f"{key}: weights={method} style={style_name} clips={len(bpy.data.actions)} H={H:.2f} faces_lod1={len(obj.data.polygons)} -> {lod0}")
    return obj, arm


def _fix_celurit_geometry(obj):
    """Removes the phantom second crossed handle generated by Rodin on weapon_celurit,
    keeping the clean curved crescent blade and single vertical wooden handle."""
    co = np.array([v.co[:] for v in obj.data.vertices])
    lo, hi = co.min(axis=0), co.max(axis=0)
    span_x = max(hi[0] - lo[0], 1e-5)
    span_z = max(hi[2] - lo[2], 1e-5)

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    to_del = []
    for v in bm.verts:
        nx = (v.co.x - lo[0]) / span_x  # 0..1 left-to-right
        nz = (v.co.z - lo[2]) / span_z  # 0..1 bottom-to-top
        # 1. Lower-left phantom crossed handle leg (below junction, left side)
        if nz < 0.365 and nx < 0.445:
            to_del.append(v)
        # 2. Upper-right phantom protruding stick under the crescent belly (well below the top blade at nz >= 0.85)
        elif 0.455 < nz < 0.76 and nx > 0.525:
            to_del.append(v)
    if to_del:
        bmesh.ops.delete(bm, geom=to_del, context="VERTS")
        # Keep only the largest connected island and fill any open boundary loops cleanly.
        visited = set()
        islands = []
        for v in bm.verts:
            if v in visited:
                continue
            stack = [v]
            comp = []
            visited.add(v)
            while stack:
                cur = stack.pop()
                comp.append(cur)
                for e in cur.link_edges:
                    o = e.other_vert(cur)
                    if o not in visited:
                        visited.add(o)
                        stack.append(o)
            islands.append(comp)
        if len(islands) > 1:
            biggest = max(islands, key=len)
            rem = [v for comp in islands if comp is not biggest for v in comp]
            bmesh.ops.delete(bm, geom=rem, context="VERTS")
        open_edges = [e for e in bm.edges if e.is_boundary]
        if open_edges:
            bmesh.ops.holes_fill(bm, edges=open_edges, sides=0)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.validate(verbose=False)
    obj.data.update()

    # Rotate so the single remaining wooden handle stands vertical along +Z (grip at Z=0, crescent curving above!).
    co = np.array([v.co[:] for v in obj.data.vertices])
    lo, hi = co.min(axis=0), co.max(axis=0)
    h = max(hi[2] - lo[2], 1e-5)
    low_pts = co[co[:, 2] < lo[2] + 0.36 * h]
    if len(low_pts) > 10:
        p_bot = low_pts[low_pts[:, 2] < lo[2] + 0.08 * h].mean(axis=0)
        p_top = low_pts[low_pts[:, 2] > lo[2] + 0.28 * h].mean(axis=0)
        dx = p_top[0] - p_bot[0]
        dz = p_top[2] - p_bot[2]
        # Rotating around +Y by -atan2(dx, dz) maps vector (dx, 0, dz) cleanly onto (0, 0, +1)!
        ang = -math.atan2(dx, max(dz, 1e-4))
        obj.data.transform(Matrix.Rotation(ang, 4, "Y"))
        obj.data.update()


def _clean_kopi_mug_texture(obj):
    """Smoothly removes the garbled AI text patch on the white enamel kopi tubruk mug Base Color texture ONLY."""
    for slot in obj.material_slots:
        if not slot.material or not slot.material.node_tree:
            continue
        bsdf = next((n for n in slot.material.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if not bsdf:
            continue
        bc_inp = bsdf.inputs.get("Base Color")
        if not bc_inp or not bc_inp.is_linked:
            continue
        src = bc_inp.links[0].from_node
        if src.type != "TEX_IMAGE" or not src.image:
            continue
        img = src.image
        w, h = img.size
        if w == 0 or h == 0:
            continue
        px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)
        # In the UV map, the garbled text ("IMDENATAINN KOPI TUBRUK.") occupies an isolated white panel at:
        #   x in [0.76, 0.90], y (bottom-up) in [0.18, 0.44].
        x0, x1 = int(w * 0.755), int(w * 0.905)
        y0, y1 = int(h * 0.175), int(h * 0.445)
        # Seamlessly fill row-by-row using horizontal linear interpolation from clean enamel margins just outside x0..x1.
        left_col = np.median(px[y0:y1, max(0, x0 - 12):x0, :], axis=1, keepdims=True)
        right_col = np.median(px[y0:y1, x1:min(w, x1 + 12), :], axis=1, keepdims=True)
        t = np.linspace(0.0, 1.0, x1 - x0, dtype=np.float32)[None, :, None]
        px[y0:y1, x0:x1, :] = left_col * (1.0 - t) + right_col * t
        img.pixels[:] = px.ravel().tolist()
        img.pack()
        print(f"cleaned kopi mug Base Color text patch ({x1 - x0}x{y1 - y0} px)")


def build_prop(key, source, out_dir, size, faces=3000, texture=512, axis="max", long_axis_up=False,
               rot_x=0, rot_y=0, rot_z=0, fix_celurit=False, clean_mug_text=False):
    """Static prop/weapon/pickup: welds seams, fixes orientation/defects, grounds, scales, decimates, exports."""
    clear_scene()
    obj = import_model(source)
    obj.name = key
    with ctx(obj):
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    weld_and_clean(obj, merge_dist=0.0005, drop_dust=True)

    if long_axis_up:
        co = np.array([v.co[:] for v in obj.data.vertices])
        ext = co.max(axis=0) - co.min(axis=0)
        longest = int(np.argmax(ext))
        if longest == 0:
            obj.data.transform(Matrix.Rotation(math.radians(90), 4, "Y"))
        elif longest == 1:
            obj.data.transform(Matrix.Rotation(math.radians(-90), 4, "X"))

    if fix_celurit:
        _fix_celurit_geometry(obj)

    if rot_x:
        obj.data.transform(Matrix.Rotation(math.radians(rot_x), 4, "X"))
    if rot_y:
        obj.data.transform(Matrix.Rotation(math.radians(rot_y), 4, "Y"))
    if rot_z:
        obj.data.transform(Matrix.Rotation(math.radians(rot_z), 4, "Z"))

    co = np.array([v.co[:] for v in obj.data.vertices])
    lo, hi = co.min(axis=0), co.max(axis=0)
    extent = (hi[2] - lo[2]) if axis == "height" else (hi - lo).max()
    s = size / max(extent, 1e-5)
    centre = Vector(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]))
    obj.data.transform(Matrix.Scale(s, 4) @ Matrix.Translation(-centre))
    obj.data.update()

    if clean_mug_text:
        _clean_kopi_mug_texture(obj)

    shrink_textures(obj, texture)
    decimate(obj, faces)
    os.makedirs(out_dir, exist_ok=True)
    with ctx(obj):
        bpy.ops.export_scene.gltf(
            filepath=os.path.join(out_dir, key + ".glb"),
            export_format="GLB",
            use_selection=True,
            export_yup=True,
            export_image_format="JPEG",
            export_animations=False,
        )
    print(f"{key}: faces={len(obj.data.polygons)}")
    return obj


# ───────────────────────────── preview & review helpers ─────────────────────────────

def rebuild_clips(arm, H, palm_fwd_deg=0.0):
    if arm.animation_data:
        for t in list(arm.animation_data.nla_tracks):
            arm.animation_data.nla_tracks.remove(t)
        arm.animation_data.action = None
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    author_clips(arm, H, palm_fwd_deg=palm_fwd_deg)


def preview(arm, action, frame):
    for t in arm.animation_data.nla_tracks:
        t.mute = True
    arm.animation_data.action = bpy.data.actions[action]
    if hasattr(arm.animation_data, "action_slot") and bpy.data.actions[action].slots:
        arm.animation_data.action_slot = bpy.data.actions[action].slots[0]
    bpy.context.scene.frame_set(frame)


def contact_sheet(arm, mesh, shots, spacing=1.2):
    for o in [o for o in bpy.data.objects if o.name.startswith("sheet_")]:
        bpy.data.objects.remove(o)
    names = []
    for i, (act, fr) in enumerate(shots):
        preview(arm, act, fr)
        bpy.context.view_layer.update()
        a2 = arm.copy()
        a2.name = f"sheet_rig_{i}"
        bpy.context.collection.objects.link(a2)
        a2.animation_data_clear()
        for pb in a2.pose.bones:
            src = arm.pose.bones[pb.name]
            pb.rotation_mode = "QUATERNION"
            pb.rotation_quaternion = src.rotation_quaternion.copy()
            pb.location = src.location.copy()
        m2 = mesh.copy()
        m2.name = f"sheet_mesh_{i}"
        bpy.context.collection.objects.link(m2)
        m2.parent = a2
        for md in m2.modifiers:
            if md.type == "ARMATURE":
                md.object = a2
        a2.location = (i * spacing, 0, 0)
        names.append(m2.name)
    mesh.hide_set(True)
    arm.hide_set(True)
    return names


def clear_sheet(arm, mesh):
    for o in [o for o in bpy.data.objects if o.name.startswith("sheet_")]:
        bpy.data.objects.remove(o)
    mesh.hide_set(False)
    arm.hide_set(False)


if __name__ == "__main__":
    repo = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    src_dir = os.path.join(repo, "assets", "source", "rodin")
    out_dir = os.path.join(repo, "assets", "models")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if not argv or "all" in argv:
        targets_c = list(CHARACTER_SPECS.keys())
        targets_s = list(STATIC_SPECS.keys())
    else:
        targets_c = [k for k in argv if k in CHARACTER_SPECS]
        targets_s = [k for k in argv if k in STATIC_SPECS]
        if "chars" in argv:
            targets_c = list(CHARACTER_SPECS.keys())
        if "statics" in argv:
            targets_s = list(STATIC_SPECS.keys())

    for k in targets_c:
        build_character(k, os.path.join(src_dir, k + ".glb"), out_dir, spec=CHARACTER_SPECS[k])
    for k in targets_s:
        sp = STATIC_SPECS[k]
        build_prop(k, os.path.join(src_dir, k + ".glb"), out_dir, **sp)
