"""Renders a clean head-to-toe contact sheet of clips from an exported model (headless review of animation poses).

    blender --background --factory-startup --python tools/blender/preview_clips.py -- bima out.png idle:0.0 walk:0.0 victory:0.55
    (Accepts either integer frame numbers like idle:20 or fractional 0..1 progress like idle:0.5, optional @yaw suffix like kick:0.42@48)
"""
import math
import os
import sys

import bpy
from mathutils import Vector

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

from sijenggo_pipeline import preview  # noqa: E402


def parse_shot(spec):
    yaw = 20.0
    if "@" in spec:
        spec, yaw_s = spec.split("@", 1)
        yaw = float(yaw_s)
    clip, pos_s = spec.split(":", 1)
    val = float(pos_s)
    is_frac = "." in pos_s and 0.0 <= val <= 1.0
    return clip, val, is_frac, yaw


args = sys.argv[sys.argv.index("--") + 1:]
key, out, shots = args[0], args[1], [parse_shot(s) for s in args[2:]]

bpy.ops.wm.read_homefile(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.path.join(REPO, "assets", "models", key + ".glb"))
for o in [o for o in bpy.data.objects if o.type == "MESH" and not any(m.type == "ARMATURE" for m in o.modifiers)]:
    bpy.data.objects.remove(o, do_unlink=True)

arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
mesh = next(o for o in bpy.data.objects if o.type == "MESH")
arm.animation_data_create()
H = max(float(mesh.dimensions.z), 1.4)
spacing = H * 0.88

baked_objs = []
for i, (clip, val, is_frac, yaw) in enumerate(shots):
    act = bpy.data.actions[clip]
    f0, f1 = act.frame_range
    fr = int(round(f0 + (f1 - f0) * val)) if is_frac else int(round(val))
    preview(arm, clip, fr)
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(mesh.evaluated_get(deps), preserve_all_data_layers=False, depsgraph=deps)
    for mat in mesh.data.materials:
        me.materials.append(mat)
    ob = bpy.data.objects.new(f"shot_{i}", me)
    bpy.context.collection.objects.link(ob)
    ob.location = Vector((i * spacing, 0.0, 0.0))
    ob.rotation_euler = (0.0, 0.0, math.radians(yaw))
    baked_objs.append(ob)

mesh.hide_render = True
mesh.hide_set(True)
arm.hide_render = True
arm.hide_set(True)

# Subtle ground line so foot contact reads cleanly.
cx = (len(shots) - 1) * spacing * 0.5
total_w = max(len(shots) * spacing + 0.55, H * 1.4)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(cx, 0.0, -0.015))
floor = bpy.context.active_object
floor.scale = (total_w, 1.2, 0.03)
fmat = bpy.data.materials.new("floor_mat")
fmat.diffuse_color = (0.28, 0.30, 0.34, 1.0)
floor.data.materials.append(fmat)

scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.color_type = "TEXTURE"
scene.display.shading.light = "STUDIO"
scene.display.shading.studio_light = "studio.sl"
scene.render.film_transparent = False
scene.world = bpy.data.worlds.new("w")
scene.world.color = (0.16, 0.17, 0.20)

cam_data = bpy.data.cameras.new("cam")
cam_data.type = "ORTHO"
cam_data.ortho_scale = total_w
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
cam.location = Vector((cx, -10.0, H * 0.52))
cam.rotation_euler = (math.radians(90), 0.0, 0.0)
scene.camera = cam

res_x = max(1080, 320 * len(shots))
view_h = H * 1.38
res_y = max(480, int(round(res_x * view_h / total_w)))
scene.render.resolution_x = res_x
scene.render.resolution_y = res_y
scene.render.filepath = os.path.abspath(out)
bpy.ops.render.render(write_still=True)
print("wrote", out)
