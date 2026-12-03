"""Generate a separate TreeForge coconut pack with self-contained GLBs."""
import os, json, struct, shutil
from pathlib import Path
from treeforge import TreeEngine
out=Path("treeforge-output");out.mkdir(exist_ok=True)
seed=int(os.environ.get("TREE_SEED","42"))
height=float(os.environ.get("TREE_HEIGHT","13"))
assert 3<=height<=25 and 0<=seed<2**31
def embed_glb(path):
    raw=path.read_bytes()
    magic,version,total=struct.unpack_from("<4sII",raw)
    assert magic==b"glTF" and version==2 and total==len(raw)
    n,typ=struct.unpack_from("<I4s",raw,12)
    assert typ==b"JSON"
    doc=json.loads(raw[20:20+n])
    m,typ=struct.unpack_from("<I4s",raw,20+n)
    assert typ==b"BIN\0"
    blob=bytearray(raw[28+n:28+n+m][:doc["buffers"][0]["byteLength"]])
    for im in doc.get("images",[]):
        uri=im.pop("uri",None)
        if uri is None: continue
        source=(path.parent/uri).resolve()
        assert source.parent==path.parent.resolve() and source.is_file()
        data=source.read_bytes()
        blob.extend(b"\0"*((-len(blob))%4))
        im["bufferView"]=len(doc["bufferViews"]);im["mimeType"]="image/png"
        doc["bufferViews"].append({"buffer":0,"byteOffset":len(blob),"byteLength":len(data)})
        blob.extend(data)
    doc["buffers"][0]["byteLength"]=len(blob)
    blob.extend(b"\0"*((-len(blob))%4))
    j=json.dumps(doc,separators=(",",":")).encode();j+=b" "*((-len(j))%4)
    path.write_bytes(struct.pack("<4sII",b"glTF",2,28+len(j)+len(blob))+struct.pack("<I4s",len(j),b"JSON")+j+struct.pack("<I4s",len(blob),b"BIN\0")+blob)
    assert all("bufferView" in x or x.get("uri","").startswith("data:") for x in doc.get("images",[]))
    return len(doc.get("images",[]))
report={"engine":"TreeForge","preset":"coconut_palm","seed":seed,"height_m":height,"lods":[],"limitations":"Procedural bark and leaves; no photo scans or fruit geometry; not guaranteed photorealistic."}
with TreeEngine(cache_size=0) as engine:
    for idx,(quality,budget,fronds,segments,density,radial) in enumerate([
        ("medium",20000,22,27,1.0,12),
        ("low",5000,14,15,1.0,8),
        ("low",1000,7,6,1.0,4),
    ]):
        overrides={"height":height,"base_radius":.29,"lean":9.0,"frond_count":fronds,"frond_segments":segments,"frond_length":4.6,"frond_rise":48.0,"frond_arch":85.0,"crown_droop_spread":.85,"leaf_size":.85,"foliage_density":density,"radial_segments":radial,"segments":[12,7,3][idx],"bark_roughness":.12,"leaf_width":1.3}
        model=engine.generate(preset="coconut_palm",seed=seed,lod=quality,overrides=overrides,use_cache=False)
        # Regenerate using lower tessellation if a budget is exceeded.
        for _ in range(8):
            if model.triangle_count<=budget: break
            overrides["frond_segments"]=max(3,int(overrides["frond_segments"]*.75))
            overrides["frond_count"]=max(3,int(overrides["frond_count"]*.85))
            overrides["radial_segments"]=max(3,int(overrides["radial_segments"]*.85))
            overrides["segments"]=max(1,int(overrides["segments"]*.75))
            model=engine.generate(preset="coconut_palm",seed=seed,lod="low",overrides=overrides,use_cache=False)
        assert 0<model.triangle_count<=budget,(idx,model.triangle_count,budget)
        assert model.leaf_mesh.triangle_count>0
        path=out/f"treeforge_coconut_lod{idx}.glb"
        model.export(str(path))
        images=embed_glb(path)
        if idx==0: model.export(str(out/"treeforge_preview.png"),fmt="preview")
        report["lods"].append({"level":idx,"triangles":model.triangle_count,"target":budget,"bytes":path.stat().st_size,"embedded_images":images,"parameters":overrides})
    engine.shutdown()
for p in out.glob("*_bark_*.png"): p.unlink()
shutil.copyfile("treeforge-source/LICENSE",out/"TREEFORGE_LICENSE.txt")
(out/"report.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report))
