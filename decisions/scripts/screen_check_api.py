# script-purpose: local-study (starts and stops the recording of the screen check through the server)
import json,sys,time,urllib.request
B="http://127.0.0.1:53117/skellycam/camera"
def call(path,data=None,method="POST"):
    r=urllib.request.Request(B+path,method=method,data=None if data is None else json.dumps(data).encode(),headers={"content-type":"application/json"})
    try: return 200,json.loads(urllib.request.urlopen(r,timeout=120).read() or b"null")
    except urllib.error.HTTPError as e: return e.code,e.read().decode()[:600]
a=sys.argv[1]
if a=="connect":
    c,d=call("/detect"); print("detect",c); cams=d["cameras"] if c==200 else []
    cfg={}
    for x in cams:
        print("  ",x.get("index"),x.get("name"),{k:x[k] for k in x if k in("vendor_id","product_id","in_use")})
        if "Integrated" in x["name"] or "Webcam" in x["name"]: continue
        cfg[x["camera_id"]]={"camera_id":x["camera_id"],"camera_index":x["index"],"camera_name":x["name"],"resolution":{"width":1280,"height":720},"framerate":30.0}
    c,d=call("/group/apply",{"camera_configs":cfg}); print("apply",c,json.dumps(d)[:300] if c!=200 else [len(d["camera_configs"]),d["camera_failures"],[w.get("kind") for w in d["warnings"]]])
elif a=="start":
    print("start",call("/group/all/record/start",{"recording_name":sys.argv[2],"recording_directory":sys.argv[3],"mic_device_index":-1}))
elif a=="stop": c,d=call("/group/all/record/stop"); print("stop",c,str(d)[:500])
elif a=="close": print("close",call("/group/close/all",method="DELETE"))
elif a=="state": c,d=call("/group/state",method="GET"); print(c,json.dumps(d)[:1500])
