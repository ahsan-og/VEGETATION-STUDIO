"""Convert the actual Arbaro OBJ palm to textured, self-contained GLB assets."""
import bpy, math, json, sys, urllib.request
from pathlib import Path
from mathutils import Vector
out=Path("arbaro-output").resolve();out.mkdir(exist_ok=True)
src=out/"arbaro_palm.obj"
assert src.stat().st_size>100
bpy.ops.object.select_all(action="SELECT");bpy.ops.object.delete(use_global=False)
# Arbaro exports Y-up vertices. Parse its three named material groups directly.
verts=[];uvs=[];groups={}
group="trunk"
for line in src.read_text().splitlines():
    parts=line.split()
    if not parts:continue
    if parts[0]=="v":
        x,y,z=map(float,parts[1:4]);verts.append((x,-z,y))
    elif parts[0]=="vt":uvs.append(tuple(map(float,parts[1:3])))
    elif parts[0]=="usemtl":group=parts[1]
    elif parts[0]=="f":
        groups.setdefault(group,[]).append([tuple(int(x) if x else 0 for x in item.split("/")) for item in parts[1:]])
assert "trunk" in groups and "leaves" in groups,groups.keys()
def mat(name,color,rough):
    m=bpy.data.materials.new(name);m.use_nodes=True;m.diffuse_color=(*color,1)
    bs=m.node_tree.nodes.get("Principled BSDF");bs.inputs["Base Color"].default_value=(*color,1);bs.inputs["Roughness"].default_value=rough;bs.inputs["Specular IOR Level"].default_value=.2
    return m
bark=mat("Palm bark",(.24,.19,.13),.85)
rachis=mat("Frond stems",(.19,.30,.065),.78)
leaf=mat("Green leaflets",(.075,.20,.035),.72)
leaf.use_backface_culling=False
req=urllib.request.Request("https://api.polyhaven.com/files/palm_tree_bark",headers={"User-Agent":"Mangandi-Studios/1.0"})
with urllib.request.urlopen(req,timeout=60) as r: maps=json.load(r)
for aliases,socket in [(("Diffuse","diff","Color"),"Base Color"),(("Rough","rough","Roughness"),"Roughness"),(("nor_gl","Normal"),"Normal")]:
    key=next(k for k in aliases if k in maps)
    entry=maps[key]["1k"];fmt="jpg" if "jpg" in entry else "png"
    path=out/(socket.replace(" ","_")+"."+fmt)
    with urllib.request.urlopen(urllib.request.Request(entry[fmt]["url"],headers={"User-Agent":"Mangandi-Studios/1.0"}),timeout=60) as r:path.write_bytes(r.read())
    im=bpy.data.images.load(str(path))
    if socket!="Base Color":im.colorspace_settings.name="Non-Color"
    im.pack()
    n=bark.node_tree.nodes.new("ShaderNodeTexImage");n.image=im
    bs=bark.node_tree.nodes.get("Principled BSDF");links=bark.node_tree.links
    if socket=="Normal":
        normal=bark.node_tree.nodes.new("ShaderNodeNormalMap");normal.inputs["Strength"].default_value=.65;links.new(n.outputs["Color"],normal.inputs["Color"]);links.new(normal.outputs["Normal"],bs.inputs["Normal"])
    else:links.new(n.outputs["Color"],bs.inputs[socket])
    path.unlink()
objects=[]
for name,faces in groups.items():
    ids=sorted({f[0] for face in faces for f in face});index={v:i for i,v in enumerate(ids)}
    mesh=bpy.data.meshes.new(name);mesh.from_pydata([verts[v-1] for v in ids],[],[[index[f[0]] for f in face] for face in faces]);mesh.update()
    ob=bpy.data.objects.new(name,mesh);bpy.context.collection.objects.link(ob);objects.append(ob)
    mesh.materials.append(leaf if name=="leaves" else bark if name=="trunk" else rachis)
    uv=mesh.uv_layers.new(name="UVMap")
    for poly,face in zip(mesh.polygons,faces):
        poly.use_smooth=name!="leaves"
        for li,f in zip(poly.loop_indices,face):
            if len(f)>1 and f[1]>0 and f[1]<=len(uvs): uv.data[li].uv=uvs[f[1]-1]
            elif name=="trunk":
                x,y,z=verts[f[0]-1];uv.data[li].uv=(math.atan2(y,x)/(2*math.pi)+.5,z*.7)
    if name!="leaves":
        bpy.context.view_layer.objects.active=ob;ob.select_set(True)
        bpy.ops.object.mode_set(mode="EDIT");bpy.ops.mesh.select_all(action="SELECT");bpy.ops.mesh.normals_make_consistent(inside=False);bpy.ops.object.mode_set(mode="OBJECT");ob.select_set(False)
def tri(ob):
    ob.data.calc_loop_triangles();return len(ob.data.loop_triangles)
report={"engine":"Arbaro","preset":"palm.xml","lods":[],"limitations":"Photographic bark; procedural leaf geometry and color; no fruit or wind animation."}
for level,budget in enumerate((20000,5000,1000)):
    copies=[]
    for orig in objects:
        ob=orig.copy();ob.data=orig.data.copy();bpy.context.collection.objects.link(ob);ob.name=orig.name+"_LOD"+str(level);copies.append(ob)
    count=sum(tri(o) for o in copies)
    if count>budget:
        ratio=budget/count*.93
        for ob in copies:
            bpy.ops.object.select_all(action="DESELECT");ob.select_set(True);bpy.context.view_layer.objects.active=ob
            mod=ob.modifiers.new("LOD","DECIMATE");mod.ratio=ratio;bpy.ops.object.modifier_apply(modifier=mod.name)
    count=sum(tri(o) for o in copies)
    assert count<=budget*1.05 and count>0
    bpy.ops.object.select_all(action="DESELECT")
    for ob in copies:ob.select_set(True)
    bpy.context.view_layer.objects.active=copies[0]
    path=out/f"arbaro_palm_lod{level}.glb"
    assert bpy.ops.export_scene.gltf(filepath=str(path),export_format="GLB",use_selection=True)=={"FINISHED"}
    report["lods"].append({"level":level,"triangles":count,"bytes":path.stat().st_size})
    for ob in copies:bpy.data.objects.remove(ob,do_unlink=True)
bpy.ops.wm.save_as_mainfile(filepath=str(out/"arbaro_palm.blend"))
scene=bpy.context.scene;scene.render.engine="CYCLES";scene.cycles.samples=20;scene.cycles.use_denoising=True
scene.render.resolution_x=720;scene.render.resolution_y=900;scene.render.resolution_percentage=100
scene.world.use_nodes=True;scene.world.node_tree.nodes.get("Background").inputs[0].default_value=(.35,.45,.55,1);scene.world.node_tree.nodes.get("Background").inputs[1].default_value=.65
lo=Vector(tuple(min(v[i] for v in verts) for i in range(3)));hi=Vector(tuple(max(v[i] for v in verts) for i in range(3)));center=(lo+hi)/2;h=max(hi-lo)
bpy.ops.object.light_add(type="SUN");bpy.context.object.rotation_euler=(.55,-.5,-.4);bpy.context.object.data.energy=1.7
bpy.ops.object.camera_add(location=center+Vector((h,-h*1.6,h*.35)));cam=bpy.context.object;scene.camera=cam;cam.rotation_euler=(center-cam.location).to_track_quat("-Z","Y").to_euler();cam.data.type="ORTHO";cam.data.ortho_scale=h*1.25
scene.render.filepath=str(out/"arbaro_preview.png");bpy.ops.render.render(write_still=True)
(out/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report))
(out/"CREDITS.txt").write_text("Arbaro: Wolfram Diestel, GPL-2.0-or-later source: https://github.com/wdiestel/arbaro\nPalm Tree Bark: Poly Haven, CC0 https://polyhaven.com/a/palm_tree_bark\n")
