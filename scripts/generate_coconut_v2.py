"""VEGETATION-STUDIO / mobile botanical mesh generator.
Modular Tree supplies woody branching. Tropical palms/banana use custom
botanical meshes; textures are procedural raster textures, not photo scans.
"""
import argparse, json, math, os, random, sys
from pathlib import Path
import bpy, numpy as np
from mathutils import Vector

p=argparse.ArgumentParser()
p.add_argument("--species", choices=["OAK","PINE","WILLOW","COCONUT","ARECA","BANANA"],default="COCONUT")
p.add_argument("--seed",type=int,default=42)
a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
out=Path("realistic-output").resolve(); out.mkdir(exist_ok=True)
rng=random.Random(a.seed)
bpy.ops.object.select_all(action="SELECT"); bpy.ops.object.delete(use_global=False)
def texture(name, pixels):
    h,w,_=pixels.shape
    im=bpy.data.images.new(name,width=w,height=h,alpha=True)
    im.pixels.foreach_set(np.ascontiguousarray(pixels,dtype=np.float32).ravel())
    im.pack()
    return im
def material(name,image,rough,alpha=False):
    m=bpy.data.materials.new(name); m.use_nodes=True
    n=m.node_tree.nodes; l=m.node_tree.links
    bs=n.get("Principled BSDF"); bs.inputs["Roughness"].default_value=rough
    t=n.new("ShaderNodeTexImage"); t.image=image
    l.new(t.outputs["Color"],bs.inputs["Base Color"])
    if alpha:
        l.new(t.outputs["Alpha"],bs.inputs["Alpha"])
        m.surface_render_method="DITHERED"
    m.use_backface_culling=False
    return m
N=512
y,x=np.mgrid[0:N,0:N]/N
nr=np.random.default_rng(a.seed)
noise=nr.random((N,N))
groove=(.5+.5*np.sin(x*math.tau*34+1.3*np.sin(y*20)+.8*np.sin(y*63+x*19)))**6
rings=(.5+.5*np.sin(y*math.tau*22+.45*np.sin(x*18)))**10
is_palm=a.species in ("COCONUT","ARECA","BANANA")
g=rings if is_palm else groove
val=np.clip(.66+.18*noise-.38*g,.16,1)
bark_rgb=np.array([.43,.35,.25] if is_palm else [.36,.25,.16])
bark=material("Bark",texture("Bark_base",np.dstack((val[...,None]*bark_rgb,np.ones_like(val)))),.85)
leafval=np.clip(.72+.18*np.sin(x*70)*np.sin(y*11)+.08*noise+.11*np.exp(-abs(x-.5)*100),.35,1)
leaf=material("Leaf",texture("Leaf_base",np.dstack((leafval[...,None]*np.array([.22,.48,.095]),np.ones_like(val)))),.58)
# Leaf-cluster atlas: individual tapered leaf silhouettes and fine midribs.
rgba=np.zeros((N,N,4),dtype=np.float32)
for i in range(25):
    cx=rng.uniform(.12,.88); cy=rng.uniform(.12,.88); angle=rng.uniform(0,math.tau)
    X=(x-cx)*math.cos(angle)+(y-cy)*math.sin(angle)
    Y=-(x-cx)*math.sin(angle)+(y-cy)*math.cos(angle)
    width=rng.uniform(.028,.055); length=rng.uniform(.075,.16)
    mask=(abs(X)/length)**1.6+(abs(Y)/width)**1.5<1
    shade=np.clip(.7+.13*noise+.16*np.exp(-abs(Y)*260),.4,1)
    color=np.array([rng.uniform(.10,.23),rng.uniform(.32,.57),rng.uniform(.045,.13)])
    rgba[mask,:3]=shade[mask,None]*color; rgba[mask,3]=1
cards=material("Leaf clusters",texture("Leaf_cluster_atlas",rgba),.65,True)

# Use genuine CC0 photographed palm bark. Fail explicitly if the source cannot load.
if a.species=="COCONUT":
    import urllib.request
    def fetch(url,path):
        req=urllib.request.Request(url,headers={"User-Agent":"Mangandi-Studios/1.0"})
        with urllib.request.urlopen(req,timeout=60) as r:
            path.write_bytes(r.read())
    texdir=out/"source-textures"; texdir.mkdir(exist_ok=True)
    req=urllib.request.Request("https://api.polyhaven.com/files/palm_tree_bark",headers={"User-Agent":"Mangandi-Studios/1.0"})
    with urllib.request.urlopen(req,timeout=60) as r: maps=json.load(r)
    def load_map(key,noncolor=False):
        aliases={"diff":("Diffuse","diff","Color"),"rough":("Rough","rough","Roughness"),"nor_gl":("nor_gl","Normal")}
        chosen=next((k for k in aliases[key] if k in maps),None)
        if chosen is None: raise RuntimeError(f"Missing {key} in Poly Haven maps: {list(maps)}")
        entry=maps[chosen]["1k"]
        item=entry.get("jpg") or entry.get("png")
        if not item: raise RuntimeError(f"Missing 1k texture {key}")
        path=texdir/(key+(".jpg" if "jpg" in entry else ".png"))
        fetch(item["url"],path)
        im=bpy.data.images.load(str(path))
        if noncolor: im.colorspace_settings.name="Non-Color"
        im.pack(); return im
    nodes=bark.node_tree.nodes; links=bark.node_tree.links
    bs=nodes.get("Principled BSDF")
    for node in list(nodes):
        if node.type=="TEX_IMAGE": nodes.remove(node)
    for key,socket in [("diff","Base Color"),("rough","Roughness"),("nor_gl","Normal")]:
        node=nodes.new("ShaderNodeTexImage"); node.image=load_map(key,key!="diff")
        if key=="nor_gl":
            nm=nodes.new("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value=.8
            links.new(node.outputs["Color"],nm.inputs["Color"]); links.new(nm.outputs["Normal"],bs.inputs[socket])
        else: links.new(node.outputs["Color"],bs.inputs[socket])
        if key=="diff":
            # Bake a warm grey-brown tint into photographic albedo for glTF.
            im=node.image; w,h=im.size; pix=np.empty(w*h*4,dtype=np.float32)
            im.pixels.foreach_get(pix); pix=pix.reshape(h,w,4)
            pix[...,:3]*=np.array([.68,.60,.49],dtype=np.float32)
            node.image=texture("Palm_bark_photographic_tinted",pix)
    bs.inputs["Specular IOR Level"].default_value=.18
    # Fine longitudinal fibres and midrib; still procedural, not a photo scan.
    rib=np.exp(-((x-.5)/.028)**2)
    vein=.035*np.sin(x*math.tau*95+y*4)+.025*np.sin(x*math.tau*171)
    base=np.clip(.77+vein+.07*noise+.14*rib-.16*y**5,.25,1)
    green=np.dstack((base*.20,base*.36,base*.075,np.ones_like(base)))
    for node in leaf.node_tree.nodes:
        if node.type=="TEX_IMAGE": node.image=texture("Palm_leaf_fibres",green); break
    bsleaf=leaf.node_tree.nodes.get("Principled BSDF")
    bsleaf.inputs["Roughness"].default_value=.73
    bsleaf.inputs["Specular IOR Level"].default_value=.18
    bsleaf.inputs["Subsurface Weight"].default_value=.02
    palm_leaf_mats=[leaf]
    for name,tint in [("Young_fronds",(.95,1.12,.90)),("Mature_fronds",(.77,.86,.68)),("Aging_fronds",(1.12,.88,.48))]:
        m=leaf.copy();m.name=name
        for node in m.node_tree.nodes:
            if node.type=="TEX_IMAGE":
                pix=green.copy();pix[...,:3]*=np.array(tint);node.image=texture(name+"_albedo",np.clip(pix,0,1));break
        palm_leaf_mats.append(m)

def mesh_object(name,verts,faces,mat,uvs=None):
    me=bpy.data.meshes.new(name); me.from_pydata(verts,[],faces); me.update()
    ob=bpy.data.objects.new(name,me); bpy.context.collection.objects.link(ob)
    me.materials.append(mat)
    if uvs:
        uv=me.uv_layers.new(name="UVMap")
        for poly, coords in zip(me.polygons,uvs):
            for idx,co in zip(poly.loop_indices,coords): uv.data[idx].uv=co
    for poly in me.polygons: poly.use_smooth=True
    return ob
def select(ob):
    bpy.ops.object.select_all(action="DESELECT"); ob.select_set(True); bpy.context.view_layer.objects.active=ob
def tris(ob):
    ob.data.calc_loop_triangles(); return len(ob.data.loop_triangles)
def simplify(ob,budget):
    select(ob)
    if tris(ob)>budget:
        mod=ob.modifiers.new("Mobile budget","DECIMATE")
        mod.ratio=min(1,budget/tris(ob)*.95)
        bpy.ops.object.modifier_apply(modifier=mod.name)
    assert tris(ob)<=budget*1.10, f"budget exceeded {ob.name}: {tris(ob)}"
def remove(ob):
    bpy.data.objects.remove(ob,do_unlink=True)
def tube(name,points,radii,sides):
    vs=[]; fs=[]; uv=[]
    for j,(pt,r) in enumerate(zip(points,radii)):
        for k in range(sides):
            t=math.tau*k/sides
            vs.append((pt[0]+r*math.cos(t),pt[1]+r*math.sin(t),pt[2]))
    for j in range(len(points)-1):
        for k in range(sides):
            q=(k+1)%sides
            fs.append((j*sides+k,j*sides+q,(j+1)*sides+q,(j+1)*sides+k))
            tile=max(1,points[-1][2]/1.3) if a.species=="COCONUT" else 1
            uv.append(((k/sides,j/(len(points)-1)*tile),((k+1)/sides,j/(len(points)-1)*tile),((k+1)/sides,(j+1)/(len(points)-1)*tile),(k/sides,(j+1)/(len(points)-1)*tile)))
    fs.extend([tuple(reversed(range(sides))),tuple(range((len(points)-1)*sides,len(points)*sides))])
    uv.extend([[(.5,.5)]*sides]*2)
    return mesh_object(name,vs,fs,bark,uv)

woody=not is_palm
if woody:
    import addon_utils
    assert addon_utils.enable("bl_ext.user_default.modular_tree")
    assert bpy.ops.mtree.quick_generate(preset=a.species,seed=max(1,a.seed),add_leaves=False)=={"FINISHED"}
    original=bpy.context.object
    assert original.type=="MESH"
    original.data.materials.clear(); original.data.materials.append(bark)
    # Normalize scale to a 9m tree, and place origin on ground.
    zz=[v.co.z for v in original.data.vertices]; lo=min(zz); h=max(zz)-lo
    scale=9/max(h,.01)
    rad=original.data.attributes.get("radius")
    points=[]
    for v in original.data.vertices:
        if rad and rad.data[v.index].value*scale>.13: continue
        if v.co.z<lo+h*.24: continue
        points.append(Vector((v.co.x*scale,v.co.y*scale,(v.co.z-lo)*scale)))
    assert points,"No thin branches for foliage"
    for v in original.data.vertices:
        v.co.z-=lo; v.co*=scale
    original.data.update()
    # Spread sampling over space to avoid dozens of cards on the same twig.
    cells={}
    for v in points: cells.setdefault(tuple(math.floor(c/.24) for c in v),v)
    points=list(cells.values()); rng.shuffle(points)
    original.hide_render=True; original.hide_set(True)
def broadleaf_lod(level):
    trunk=original.copy(); trunk.data=original.data.copy(); bpy.context.collection.objects.link(trunk)
    trunk.hide_set(False); trunk.hide_render=False
    trunk.name=f"Trunk_LOD{level}"
    simplify(trunk,[9000,2200,420][level])
    vs=[]; fs=[]; uv=[]
    count=[1600,430,80][level]
    rr=random.Random(a.seed)
    for i,pt in enumerate(points[:count]):
        size=[.48,.83,1.35][level]*rr.uniform(.65,1.3)
        ang=rr.uniform(0,math.tau)
        for j in range(2 if level<2 else 1):
            t=ang+j*math.pi/2
            side=Vector((math.cos(t),math.sin(t),rr.uniform(-.2,.2)))*size
            up=Vector((-math.sin(t)*.25,math.cos(t)*.25,1))*size
            q=len(vs); vs.extend([pt-side-up,pt+side-up,pt+side+up,pt-side+up]); fs.append((q,q+1,q+2,q+3)); uv.append(((0,0),(1,0),(1,1),(0,1)))
    leaves=mesh_object(f"Crown_LOD{level}",vs,fs,cards,uv)
    return [trunk,leaves]
def tropical_lod(level):
    rr=random.Random(a.seed)
    height={"COCONUT":15.0,"ARECA":11.0,"BANANA":2.6}[a.species]
    radius={"COCONUT":.32,"ARECA":.14,"BANANA":.14}[a.species]
    bend=rr.uniform(1.0,2.4) if a.species!="ARECA" else .15
    n=[64,24,10][level]; sides=[18,12,8][level]
    pts=[(bend*(j/n)**1.8,0,height*j/n) for j in range(n+1)]
    rs=[radius*(1-.28*j/n)+radius*.65*math.exp(-j/n*18)+radius*.055*math.sin(j*2.5)+radius*.20*math.exp(-((j/n-.985)/.025)**2) for j in range(n+1)]
    trunk=tube(f"Stem_LOD{level}",pts,rs,sides)
    vs=[]; fs=[]; uv=[]; face_material=[]; active_material=0
    def ribbon(path,widths):
        start=len(vs)
        for j,(pt,w) in enumerate(zip(path,widths)):
            t=(path[min(j+1,len(path)-1)]-path[max(j-1,0)]).normalized()
            side=Vector((-t.y,t.x,0))
            if side.length<.001: side=Vector((1,0,0))
            side.normalize()
            vs.extend([pt-side*w,pt+Vector((0,0,w*.07)),pt+side*w])
        for j in range(len(path)-1):
            for k in range(2):
                q=start+j*3+k
                fs.append((q,q+3,q+4,q+1))
                face_material.append(active_material)
                uv.append(((k/2,j/(len(path)-1)),(k/2,(j+1)/(len(path)-1)),((k+1)/2,(j+1)/(len(path)-1)),((k+1)/2,j/(len(path)-1))))
    nfr=([23,13,7][level] if a.species=="COCONUT" else [14,10,7][level]) if a.species!="BANANA" else [8,6,5][level]
    for f in range(nfr):
        angle=f*2.399963+rr.uniform(-.15,.15)
        d=Vector((math.cos(angle),math.sin(angle),0)); side=Vector((-d.y,d.x,0))
        tier=f/max(1,nfr-1)
        origin=Vector((bend,0,height-tier*.52))+d*(.12+tier*.08)
        length=({"COCONUT":5.0,"ARECA":2.4,"BANANA":2.1}[a.species])*rr.uniform(.81,1.12)
        lift=rr.uniform(.85,1.65)
        if a.species=="COCONUT":
            active_material=1 if tier<.20 else (0 if tier<.50 else (2 if tier<.89 else 3))
            pitch=math.radians(68-90*tier+rr.uniform(-8,8))
            if tier<.17: length*=.74
            horizontal=max(.20,math.cos(pitch))
            def center(t): return origin+d*(length*t*horizontal)+side*(.24*math.sin(math.pi*t)*math.sin(f*1.7))+Vector((0,0,length*math.sin(pitch)*t+lift*math.sin(math.pi*t)-length*(.22+.23*tier)*t*t))
        else:
            def center(t): return origin+d*(length*t)+Vector((0,0,lift*math.sin(math.pi*t)-length*.35*t*t))
        if a.species=="BANANA":
            steps=[12,8,5][level]
            path=[center(i/steps) for i in range(steps+1)]
            widths=[max(.008,.40*math.sin(math.pi*i/steps)**.75) for i in range(steps+1)]
            ribbon(path,widths)
        else:
            steps=[9,7,4][level]
            ribbon([center(i/steps) for i in range(steps+1)],[.048*(1-i/(steps+1)) for i in range(steps+1)])
            count=([42,17,6][level] if a.species=="COCONUT" else [28,16,7][level])
            for j in range(count):
                t=.15+.80*j/max(1,count-1)
                for sign in (-1,1):
                    tt=min(.98,max(.12,t+sign*.004+rr.uniform(-.003,.003)));c=center(tt)
                    w=length*.205*math.sin(math.pi*tt)**.72*rr.uniform(.86,1.12)
                    tip=c+side*(sign*w)+d*(length*rr.uniform(.055,.105))+Vector((0,0,-w*rr.uniform(.23,.58)))
                    mid=c.lerp(tip,.51)+Vector((0,0,w*.09))
                    ribbon([c,mid,tip],[.012,max(.022,w*.057),.002])
    leaves=mesh_object(f"Fronds_LOD{level}",vs,fs,leaf,uv)
    if a.species=="COCONUT":
        for mat in palm_leaf_mats[1:]: leaves.data.materials.append(mat)
        for poly,idx in zip(leaves.data.polygons,face_material): poly.material_index=idx
    if a.species=="COCONUT" and level<2:
        # Real fruit geometry, clustered under the crown, varied ripeness.
        fruit_materials=[]
        for i,color in enumerate(((.12,.23,.035,1),(.19,.29,.055,1),(.25,.16,.045,1))):
            m=bpy.data.materials.new("Coconut_husk_"+str(i));m.diffuse_color=color;m.use_nodes=True
            bs=m.node_tree.nodes.get("Principled BSDF");bs.inputs["Base Color"].default_value=color;bs.inputs["Roughness"].default_value=.78;bs.inputs["Specular IOR Level"].default_value=.18
            fruit_materials.append(m)
        fruit=[]
        for i in range(9 if level==0 else 4):
            ang=i*2.39996; rradius=rr.uniform(.20,.48)
            bpy.ops.mesh.primitive_uv_sphere_add(segments=10 if level==0 else 6,ring_count=6 if level==0 else 4,location=(bend+math.cos(ang)*rradius,math.sin(ang)*rradius,height-.48-rr.uniform(0,.32)))
            ob=bpy.context.object;ob.scale=(.14,.145,.205);ob.rotation_euler=(rr.uniform(-.5,.5),rr.uniform(-.5,.5),ang)
            ob.data.materials.append(fruit_materials[i%3])
            for poly in ob.data.polygons: poly.use_smooth=True
            fruit.append(ob)
        bpy.ops.object.select_all(action="DESELECT")
        for ob in fruit: ob.select_set(True)
        bpy.context.view_layer.objects.active=fruit[0];bpy.ops.object.join()
        fruitob=bpy.context.object;fruitob.name=f"Coconut_cluster_LOD{level}"
        return [trunk,leaves,fruitob]
    return [trunk,leaves]

report={"version":"2.2","species":a.species,"seed":a.seed,"source":"Modular Tree branches" if woody else "custom botanical tropical meshes","textures":"Poly Haven photographed bark diffuse/normal/roughness; procedural leaf and husk" if a.species=="COCONUT" else "procedural color maps","lods":[]}
all_objects=[]
for level,budget in enumerate([20000,5000,1000]):
    objs=broadleaf_lod(level) if woody else tropical_lod(level)
    total=sum(tris(o) for o in objs)
    if total>budget:
        # Keep stems intact where possible and reduce excess leaf geometry.
        stem=sum(tris(o) for o in objs if o!=objs[1]); simplify(objs[1],max(16,budget-stem))
        total=sum(tris(o) for o in objs)
    assert total<=budget*1.1,(level,total,budget)
    bpy.ops.object.select_all(action="DESELECT")
    for ob in objs: ob.select_set(True)
    bpy.context.view_layer.objects.active=objs[0]
    file=out/f"{a.species.lower()}_lod{level}.glb"
    assert bpy.ops.export_scene.gltf(filepath=str(file),export_format="GLB",use_selection=True)=={"FINISHED"}
    assert file.stat().st_size>100
    report["lods"].append({"level":level,"triangles":total,"target":budget,"bytes":file.stat().st_size})
    all_objects.extend(objs)
    for ob in objs: ob.hide_set(True); ob.hide_render=True
if woody: remove(original)
for ob in all_objects[:(3 if a.species=="COCONUT" else 2)]: ob.hide_set(False); ob.hide_render=False
bpy.ops.wm.save_as_mainfile(filepath=str(out/"vegetation_mobile.blend"))
(out/"report.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report))
# Render two actual model previews using the same LOD0 geometry.
if a.species=="COCONUT":
    scene=bpy.context.scene
    scene.render.engine="CYCLES"; scene.cycles.samples=24; scene.cycles.use_denoising=True
    scene.render.resolution_x=900;scene.render.resolution_y=1100;scene.render.resolution_percentage=100
    scene.world.use_nodes=True;scene.world.node_tree.nodes.get("Background").inputs[0].default_value=(.28,.36,.48,1)
    scene.world.node_tree.nodes.get("Background").inputs[1].default_value=.75
    bpy.ops.object.light_add(type="SUN",location=(4,-5,18));bpy.context.object.rotation_euler=(.5,-.4,-.4);bpy.context.object.data.energy=1.7
    bpy.ops.object.camera_add()
    cam=bpy.context.object;scene.camera=cam;cam.data.type="ORTHO"
    for name,loc,target,scale in [("full_tree",(23,-30,15),(1,0,8),20),("crown_detail",(15,-19,19),(1,0,14),12)]:
        cam.location=loc;cam.rotation_euler=(Vector(target)-cam.location).to_track_quat("-Z","Y").to_euler();cam.data.ortho_scale=scale
        scene.render.filepath=str(out/(name+".png"));bpy.ops.render.render(write_still=True)
    (out/"CREDITS.txt").write_text("Palm Tree Bark: Dimitrios Savva and Rico Cilliers, Poly Haven, CC0. https://polyhaven.com/a/palm_tree_bark\nLeaf and fruit generated procedurally.\n")
