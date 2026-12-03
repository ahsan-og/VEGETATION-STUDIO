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
out=Path("mobile-output").resolve(); out.mkdir(exist_ok=True)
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
            uv.append(((k/sides,j/(len(points)-1)),((k+1)/sides,j/(len(points)-1)),((k+1)/sides,(j+1)/(len(points)-1)),(k/sides,(j+1)/(len(points)-1))))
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
    height={"COCONUT":13.0,"ARECA":11.0,"BANANA":2.6}[a.species]
    radius={"COCONUT":.26,"ARECA":.14,"BANANA":.14}[a.species]
    bend=rr.uniform(.15,.9) if a.species!="ARECA" else .15
    n=[24,12,6][level]; sides=[14,10,6][level]
    pts=[(bend*(j/n)**1.8,0,height*j/n) for j in range(n+1)]
    rs=[radius*(1-.43*j/n)+radius*.28*math.exp(-j/n*14) for j in range(n+1)]
    trunk=tube(f"Stem_LOD{level}",pts,rs,sides)
    vs=[]; fs=[]; uv=[]
    def ribbon(path,widths):
        start=len(vs)
        for j,(pt,w) in enumerate(zip(path,widths)):
            t=(path[min(j+1,len(path)-1)]-path[max(j-1,0)]).normalized()
            side=Vector((-t.y,t.x,0))
            if side.length<.001: side=Vector((1,0,0))
            side.normalize()
            vs.extend([pt-side*w,pt+Vector((0,0,w*.14)),pt+side*w])
        for j in range(len(path)-1):
            for k in range(2):
                q=start+j*3+k
                fs.append((q,q+1,q+4,q+3))
                uv.append(((k/2,j/(len(path)-1)),((k+1)/2,j/(len(path)-1)),((k+1)/2,(j+1)/(len(path)-1)),(k/2,(j+1)/(len(path)-1))))
    nfr=[14,10,7][level] if a.species!="BANANA" else [8,6,5][level]
    for f in range(nfr):
        angle=f*2.399963+rr.uniform(-.15,.15)
        d=Vector((math.cos(angle),math.sin(angle),0)); side=Vector((-d.y,d.x,0))
        origin=Vector((bend,0,height-(f%3)*.11))
        length=({"COCONUT":3.9,"ARECA":2.4,"BANANA":2.1}[a.species])*rr.uniform(.78,1.12)
        lift=rr.uniform(.3,1.3)
        def center(t): return origin+d*(length*t)+Vector((0,0,lift*math.sin(math.pi*t)-length*.35*t*t))
        if a.species=="BANANA":
            steps=[12,8,5][level]
            path=[center(i/steps) for i in range(steps+1)]
            widths=[max(.008,.40*math.sin(math.pi*i/steps)**.75) for i in range(steps+1)]
            ribbon(path,widths)
        else:
            ribbon([center(i/8) for i in range(9)],[.035*(1-i/9) for i in range(9)])
            count=[28,16,7][level]
            for j in range(count):
                t=.09+.86*j/max(1,count-1); c=center(t)
                for sign in (-1,1):
                    w=length*.23*math.sin(math.pi*t)**.7
                    tip=c+side*(sign*w)+d*(length*.11)+Vector((0,0,-w*.35))
                    ribbon([c,c.lerp(tip,.55)+Vector((0,0,w*.1)),tip],[.012,max(.026,w*.10),.003])
    leaves=mesh_object(f"Fronds_LOD{level}",vs,fs,leaf,uv)
    return [trunk,leaves]

report={"species":a.species,"seed":a.seed,"source":"Modular Tree branches" if woody else "custom botanical tropical meshes","textures":"packed procedural color maps; no photographic scans","lods":[]}
all_objects=[]
for level,budget in enumerate([20000,5000,1000]):
    objs=broadleaf_lod(level) if woody else tropical_lod(level)
    total=sum(tris(o) for o in objs)
    if total>budget:
        # Keep stems intact where possible and reduce excess leaf geometry.
        stem=tris(objs[0]); simplify(objs[1],max(16,budget-stem))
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
for ob in all_objects[:2]: ob.hide_set(False); ob.hide_render=False
bpy.ops.wm.save_as_mainfile(filepath=str(out/"vegetation_mobile.blend"))
(out/"report.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report))
