"""Large tropical trees: species-inspired procedural geometry + CC0 source textures.
Not a scan or an exact botanical reconstruction. Blender 4.5, headless.
"""
import bpy, math, random, json, urllib.request, struct, os, re
from pathlib import Path
from mathutils import Vector
import numpy as np
out=Path("tropical-output").resolve();out.mkdir(exist_ok=True)
cache=Path("tropical-textures").resolve();cache.mkdir(exist_ok=True)
UA={"User-Agent":"Mangandi-Studios/1.0"}
def get(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers=UA),timeout=90) as r:return r.read()
def filemap(asset):
    return json.loads(get("https://api.polyhaven.com/files/"+asset))
def urls(obj):
    if isinstance(obj,dict):
        if isinstance(obj.get("url"),str):yield obj["url"]
        for v in obj.values():yield from urls(v)
    elif isinstance(obj,list):
        for v in obj:yield from urls(v)
def load(url,name,non=False):
    path=cache/(name+Path(url.split("?")[0]).suffix)
    if not path.exists():path.write_bytes(get(url))
    im=bpy.data.images.load(str(path),check_existing=True)
    if non:im.colorspace_settings.name="Non-Color"
    im.pack();return im
def barkmap(key,non=False):
    data=barkfiles
    aliases={"diff":("Diffuse","diff","Color"),"rough":("Rough","rough","Roughness"),"nor_gl":("nor_gl","Normal")}
    entry=data[next(k for k in aliases[key] if k in data)]["1k"]
    return load((entry.get("jpg") or entry["png"])["url"],"bark_"+key,non)
def leafmap(key,non=False):
    # Locate the actual model's 1K texture URLs, including glTF dependencies.
    candidates=[u for u in all_leaf_urls if "1k" in u.lower() and ("leaves_"+key) in u.lower() and u.lower().endswith((".jpg",".png"))]
    if not candidates:
        raise RuntimeError("Missing island_tree_01 leaves "+key+"; URLs: "+str(all_leaf_urls[:50]))
    candidates.sort(key=lambda x:(not x.lower().endswith(".png") if key=="alpha" else not x.lower().endswith(".jpg"),len(x)))
    return load(candidates[0],"leaf_"+key,non)
def pixels(im):
    w,h=map(int,im.size);p=np.empty(w*h*4,np.float32);im.pixels.foreach_get(p);return p.reshape(h,w,4)
def packed(name,p):
    h,w=p.shape[:2];im=bpy.data.images.new(name,width=w,height=h,alpha=True);im.pixels.foreach_set(np.ascontiguousarray(p,dtype=np.float32).ravel());im.pack();return im
def material(name,rough=.8):
    m=bpy.data.materials.new(name);m.use_nodes=True;bs=m.node_tree.nodes.get("Principled BSDF");bs.inputs["Roughness"].default_value=rough;bs.inputs["Specular IOR Level"].default_value=.22;return m
def attach(m,im,socket,normal=False):
    n=m.node_tree.nodes.new("ShaderNodeTexImage");n.image=im;bs=m.node_tree.nodes.get("Principled BSDF");l=m.node_tree.links
    if normal:
        nm=m.node_tree.nodes.new("ShaderNodeNormalMap");nm.inputs["Strength"].default_value=.55;l.new(n.outputs["Color"],nm.inputs["Color"]);l.new(nm.outputs["Normal"],bs.inputs["Normal"])
    else:l.new(n.outputs["Color"],bs.inputs[socket])
    return n
bpy.ops.object.select_all(action="SELECT");bpy.ops.object.delete(use_global=False)
barkfiles=filemap("tree_bark_03")
all_leaf_urls=list(set(urls(filemap("island_tree_01"))))
bark=material("Photographic tree bark")
attach(bark,barkmap("diff"),"Base Color")
attach(bark,barkmap("rough",True),"Roughness")
attach(bark,barkmap("nor_gl",True),"Normal",True)
leaf=material("Photographic foliage atlas",.76)
diff=leafmap("diff");alpha=leafmap("alpha",True)
p=pixels(diff);a=pixels(alpha)
assert p.shape[:2]==a.shape[:2]
p[...,3]=a[...,0]
assert np.mean(p[...,3]>.5)>.02
atlas=packed("Foliage colour and opacity",p)
n=attach(leaf,atlas,"Base Color")
leaf.node_tree.links.new(n.outputs["Alpha"],leaf.node_tree.nodes.get("Principled BSDF").inputs["Alpha"])
leaf.surface_render_method="DITHERED";leaf.use_backface_culling=False
# Choose alpha-rich tiles instead of treating the entire atlas as one leaf.
tiles=[]
for grid in (2,3,4):
    for j in range(grid):
        for i in range(grid):
            y0=int(j*p.shape[0]/grid);y1=int((j+1)*p.shape[0]/grid);x0=int(i*p.shape[1]/grid);x1=int((i+1)*p.shape[1]/grid)
            if np.mean(p[y0:y1,x0:x1,3]>.45)>.25:tiles.append((i/grid,j/grid,(i+1)/grid,(j+1)/grid))
if not tiles:tiles=[(0,0,1,1)]
try:attach(leaf,leafmap("nor_gl",True),"Normal",True)
except RuntimeError as e:print("Optional foliage normal unavailable:",e)
try:attach(leaf,leafmap("rough",True),"Roughness")
except RuntimeError as e:print("Optional foliage roughness unavailable:",e)
S={
"banyan":dict(h=24,w=17,r=1.5,start=.23,branches=12,roots=11,aerial=34,shape="umbrella"),
"kapok":dict(h=43,w=16,r=1.65,start=.64,branches=10,roots=9,aerial=0,shape="umbrella"),
"mango":dict(h=18,w=9,r=.72,start=.24,branches=11,roots=7,aerial=0,shape="round"),
"jamun":dict(h=26,w=8,r=.80,start=.32,branches=12,roots=7,aerial=0,shape="oval")}
def mesh(name,vs,fs,uvs,mat):
    me=bpy.data.meshes.new(name);me.from_pydata(vs,[],fs);me.update()
    ob=bpy.data.objects.new(name,me);bpy.context.collection.objects.link(ob);me.materials.append(mat)
    uv=me.uv_layers.new(name="UVMap")
    for poly,coords in zip(me.polygons,uvs):
        poly.use_smooth=mat==bark
        for li,co in zip(poly.loop_indices,coords):uv.data[li].uv=co
    return ob
def tree(spec,level,seed):
    rr=random.Random(seed);h,w,r=spec["h"],spec["w"],spec["r"]
    vs=[];fs=[];uvs=[];ends=[];aerial=[]
    sides=[10,7,5][level]
    def tube(points,radii,sidecount=sides):
        start=len(vs);dist=0.;last=None
        for j,(pt,rad) in enumerate(zip(points,radii)):
            tangent=(points[min(j+1,len(points)-1)]-points[max(j-1,0)]).normalized()
            helper=Vector((0,0,1)) if abs(tangent.z)<.92 else Vector((1,0,0))
            U=tangent.cross(helper).normalized();V=tangent.cross(U).normalized()
            if last is not None:dist+=(pt-last).length
            last=pt
            for k in range(sidecount):
                ang=math.tau*k/sidecount
                wobble=1+.05*math.sin(k*3+j*1.6)
                vs.append(pt+(U*math.cos(ang)+V*math.sin(ang))*rad*wobble)
            if j:
                for k in range(sidecount):
                    q=(k+1)%sidecount;idx=start+(j-1)*sidecount
                    fs.append((idx+k,idx+q,idx+sidecount+q,idx+sidecount+k))
                    prev=dist-(pt-points[j-1]).length
                    uv_scale=max(.2,rad*2*math.pi/1.5)
                    uvs.append(((k/sidecount*uv_scale,prev/1.5),((k+1)/sidecount*uv_scale,prev/1.5),((k+1)/sidecount*uv_scale,dist/1.5),(k/sidecount*uv_scale,dist/1.5)))
        fs.append(tuple(start+k for k in reversed(range(sidecount))));uvs.append([(.5,.5)]*sidecount)
        base=start+(len(points)-1)*sidecount;fs.append(tuple(base+k for k in range(sidecount)));uvs.append([(.5,.5)]*sidecount)
    def stem(a,b,r0,r1,bend=0.,steps=6):
        pts=[a.lerp(b,j/steps)+Vector((0,0,bend*math.sin(math.pi*j/steps))) for j in range(steps+1)]
        tube(pts,[r0*(1-j/steps)**.85+r1*(j/steps) for j in range(steps+1)])
        return pts
    trunk_top=Vector((r*.45,-r*.25,h*.94))
    stem(Vector((0,0,0)),trunk_top,r*1.22,r*.12,0,[18,12,7][level])
    # Radial ground roots with tall buttress profiles for emergent trees.
    for k in range(spec["roots"]):
        ang=k*2.399963;d=Vector((math.cos(ang),math.sin(ang),0))
        points=[Vector((0,0,r*rr.uniform(1.0,2.4))),d*r*.8+Vector((0,0,r*.75)),d*r*2.0+Vector((0,0,r*.22)),d*r*rr.uniform(3,5)]
        tube(points,[r*.45,r*.34,r*.16,r*.015],max(5,sides-2))
    for i in range(spec["branches"]):
        ang=i*2.399963+rr.uniform(-.24,.24);d=Vector((math.cos(ang),math.sin(ang),0));side=Vector((-d.y,d.x,0))
        t=i/max(1,spec["branches"]-1)
        start=h*(spec["start"]+(.63 if spec["shape"]!="umbrella" else .23)*t)
        z=h*(.73+.19*t) if spec["shape"]!="oval" else min(h*.94,start+h*.15)
        extent=w*(.84+.15*rr.random())*(1-.60*t if spec["shape"]=="oval" else 1-.26*t)
        origin=trunk_top*(start/(h*.94));tip=d*extent+Vector((0,0,z))
        main=stem(origin,tip,r*(.48-.28*t),r*.065,h*.045,[8,5,3][level])
        for j in range([7,5,3][level]):
            frac=(j+1)/([7,5,3][level]+1)
            base=origin.lerp(tip,frac)+Vector((0,0,h*.045*math.sin(math.pi*frac)))
            theta=ang+(-1 if j%2 else 1)*rr.uniform(.45,1.2)
            direction=Vector((math.cos(theta),math.sin(theta),0))
            end=base+direction*w*rr.uniform(.16,.35)+Vector((0,0,h*rr.uniform(.035,.10)))
            stem(base,end,r*.12*(1-frac)+r*.025,r*.012,h*.018,[5,3,2][level])
            for k in range([5,3,2][level]):
                t2=(k+1)/([5,3,2][level]+1)
                b=base.lerp(end,t2);phi=theta+(k-2)*.8
                e=b+Vector((math.cos(phi)*w*.12,math.sin(phi)*w*.12,h*rr.uniform(.015,.06)))
                if level<2:stem(b,e,r*.027,r*.004,0,[3,2,1][level])
                ends.extend([e,end])
            if spec["aerial"] and j%2==0:aerial.append(base.lerp(end,.7))
        ends.append(tip)
    if spec["aerial"]:
        for i,pt in enumerate(aerial[:spec["aerial"]]):
            offset=Vector((rr.uniform(-.4,.4),rr.uniform(-.4,.4),0))
            bot=Vector((pt.x+offset.x,pt.y+offset.y,0))
            stem(pt,bot,r*rr.uniform(.025,.09),r*.075 if i%4==0 else r*.015,0,[6,4,2][level])
    wood=mesh("Trunk_branches_roots",vs,fs,uvs,bark)
    vs=[];fs=[];uvs=[]
    # Multi-plane foliage clusters attached to the branching network.
    rr.shuffle(ends)
    maxends=[620,250,75][level]
    for i,pt in enumerate(ends[:maxends]):
        for j in range([3,2,2][level]):
            yaw=rr.uniform(0,math.tau);pitch=rr.uniform(-.65,.65)
            u=Vector((math.cos(yaw),math.sin(yaw),0));v=Vector((-math.sin(yaw)*math.sin(pitch),math.cos(yaw)*math.sin(pitch),math.cos(pitch)))
            size=w*([.09,.125,.19][level])*rr.uniform(.72,1.35)
            c=pt+Vector((rr.uniform(-.35,.35)*size,rr.uniform(-.35,.35)*size,rr.uniform(-.2,.45)*size))
            q=len(vs);vs.extend([c-u*size-v*size*.72,c+u*size-v*size*.72,c+u*size+v*size*.72,c-u*size+v*size*.72])
            fs.append((q,q+1,q+2,q+3));a,b,d,e=rr.choice(tiles);uvs.append(((a,b),(d,b),(d,e),(a,e)))
    leaves=mesh("Foliage_clusters",vs,fs,uvs,leaf)
    return [wood,leaves]
def count(obs):
    for ob in obs:ob.data.calc_loop_triangles()
    return sum(len(ob.data.loop_triangles) for ob in obs)
def select(obs):
    bpy.ops.object.select_all(action="DESELECT")
    for ob in obs:ob.select_set(True)
    bpy.context.view_layer.objects.active=obs[0]
def clear(obs):
    for ob in obs:bpy.data.objects.remove(ob,do_unlink=True)
report={"source":"Original species-inspired procedural geometry; Poly Haven CC0 bark and island-tree foliage atlas reused (not species-specific).","species":{}}
seed=int(os.getenv("TREE_SEED","42"))
requested=os.getenv("TREE_SPECIES","all")
for idx,(name,spec) in enumerate(S.items()):
    if requested!="all" and requested!=name:continue
    report["species"][name]=[]
    for level,budget in enumerate((32000,12000,4000)):
        obs=tree(spec,level,seed+idx*101)
        # Reduce wood tessellation if necessary; never decimate alpha foliage cards.
        if count(obs)>budget:
            select([obs[0]]);m=obs[0].modifiers.new("Mobile budget","DECIMATE");m.ratio=max(.01,(budget-count([obs[1]]))/count([obs[0]])*.96);bpy.ops.object.modifier_apply(modifier=m.name)
        total=count(obs);assert 0<total<=budget*1.05,(name,level,total,budget)
        select(obs);path=out/f"{name}_lod{level}.glb"
        assert bpy.ops.export_scene.gltf(filepath=str(path),export_format="GLB",use_selection=True)=={"FINISHED"}
        raw=path.read_bytes();n,typ=struct.unpack_from("<I4s",raw,12);doc=json.loads(raw[20:20+n])
        assert len(doc.get("images",[]))>=4 and all("bufferView" in im for im in doc["images"])
        fm=next(m for m in doc["materials"] if m["name"]=="Photographic foliage atlas")
        assert fm.get("alphaMode") in ("MASK","BLEND")
        report["species"][name].append({"lod":level,"triangles":total,"bytes":len(raw),"images":len(doc["images"])})
        if level==0:
            bpy.ops.wm.save_as_mainfile(filepath=str(out/f"{name}.blend"))
            sc=bpy.context.scene;sc.render.engine="CYCLES";sc.cycles.samples=16;sc.cycles.use_denoising=True
            sc.render.resolution_x=720;sc.render.resolution_y=720;sc.render.resolution_percentage=100
            sc.world.use_nodes=True;sc.world.node_tree.nodes.get("Background").inputs[0].default_value=(.45,.53,.65,1);sc.world.node_tree.nodes.get("Background").inputs[1].default_value=.65
            bpy.ops.object.light_add(type="SUN");sun=bpy.context.object;sun.rotation_euler=(.5,-.5,-.4);sun.data.energy=1.6
            center=Vector((0,0,spec["h"]*.52));scale=max(spec["h"],spec["w"]*2.5)
            bpy.ops.object.camera_add(location=center+Vector((scale*.85,-scale*1.3,scale*.23)));cam=bpy.context.object;sc.camera=cam;cam.data.type="ORTHO";cam.data.ortho_scale=scale*1.2;cam.rotation_euler=(center-cam.location).to_track_quat("-Z","Y").to_euler()
            sc.render.filepath=str(out/f"{name}_preview.png");bpy.ops.render.render(write_still=True);clear([sun,cam])
        clear(obs)
assert report["species"]
(out/"report.json").write_text(json.dumps(report,indent=2));print(json.dumps(report))
(out/"CREDITS.txt").write_text("Poly Haven CC0 bark: https://polyhaven.com/a/tree_bark_03\nPoly Haven CC0 foliage source: https://polyhaven.com/a/island_tree_01\nSpecies-inspired procedural geometry, not botanical scans.\n")
