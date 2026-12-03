"""First headless vegetation export using the Modular Tree extension."""
import argparse
import json
import os
import sys
from pathlib import Path

import addon_utils
import bpy

args = argparse.ArgumentParser()
args.add_argument("--preset", choices=["OAK", "PINE", "WILLOW"], default="OAK")
args.add_argument("--seed", type=int, default=42)
args = args.parse_args(sys.argv[sys.argv.index("--") + 1:])
out = Path(os.environ.get("VEGETATION_OUTPUT", "output")).resolve()
out.mkdir(parents=True, exist_ok=True)
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
assert addon_utils.enable("bl_ext.user_default.modular_tree"), "Modular Tree failed to enable"
assert bpy.ops.mtree.quick_generate(preset=args.preset, seed=args.seed, add_leaves=True) == {"FINISHED"}
tree = bpy.context.view_layer.objects.active
assert tree and tree.type == "MESH" and len(tree.data.vertices) > 0
tree.name = f"{args.preset.title()}_{args.seed}"
# Keep the source project with procedural modifiers.
bpy.ops.wm.save_as_mainfile(filepath=str(out / "vegetation.blend"))
# Realize leaf instances before baking the selected tree for export.
for mod in tree.modifiers:
    if mod.type != "NODES" or not mod.node_group:
        continue
    group = mod.node_group.copy()
    mod.node_group = group
    for node in list(group.nodes):
        if node.type != "GROUP_OUTPUT":
            continue
        for socket in node.inputs:
            if socket.type != "GEOMETRY" or not socket.is_linked:
                continue
            link = socket.links[0]
            source = link.from_socket
            group.links.remove(link)
            realize = group.nodes.new("GeometryNodeRealizeInstances")
            group.links.new(source, realize.inputs["Geometry"])
            group.links.new(realize.outputs["Geometry"], socket)
bpy.context.view_layer.update()
bpy.ops.object.select_all(action="DESELECT")
tree.select_set(True)
bpy.context.view_layer.objects.active = tree
original_count = len(tree.data.vertices)
bpy.ops.object.convert(target="MESH")
tree = bpy.context.view_layer.objects.active
assert len(tree.data.vertices) > original_count, "No leaf geometry was baked"
tree.data.calc_loop_triangles()
report = {"preset": args.preset, "seed": args.seed, "vertices": len(tree.data.vertices), "triangles": len(tree.data.loop_triangles), "materials": [m.name for m in tree.data.materials if m], "note": "Starter procedural geometry; species-specific PBR textures and game LODs not yet integrated."}
assert bpy.ops.export_scene.gltf(filepath=str(out / "vegetation.glb"), export_format="GLB", use_selection=True) == {"FINISHED"}
assert bpy.ops.export_scene.fbx(filepath=str(out / "vegetation.fbx"), use_selection=True, bake_anim=False) == {"FINISHED"}
assert (out / "vegetation.glb").stat().st_size > 100
(out / "report.json").write_text(json.dumps(report, indent=2))
print(json.dumps(report))
