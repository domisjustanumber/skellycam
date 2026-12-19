# script-purpose: local-study (pairs by count and pairs by time, on the recorded arrivals of replay_gate_arrivals.py)
"""Run: python pair_by_time.py <arrivals.json>. `sample_ns` steps with the delivery, so the time of each frame is a line
through the frame numbers (a camera clock is steady), moved to the earliest samples."""
import json, statistics as st, sys

def fit(log):
    n=len(log); xs=range(n); ys=[f[0] for f in log]; y0=ys[0]; ys=[y-y0 for y in ys]
    mx=(n-1)/2; my=sum(ys)/n; b=sum((x-mx)*(y-my) for x,y in zip(xs,ys))/sum((x-mx)**2 for x in xs)
    res=[y-(my+b*(x-mx)) for x,y in zip(xs,ys)]; low=min(res)
    return [y0+my+b*(x-mx)+low for x in xs], (max(res)-low)/1e6

def lockstep(frames,size):
    nxt=[0,0];place=[[],[]];lost=[0,0];taken=[[],[]];free=[0,0]
    now=max(f[0][0] for f in frames);end=min(f[-1][0] for f in frames);free=[now,now]
    while now<end:
        for i in (0,1):
            while nxt[i]<len(frames[i]) and frames[i][nxt[i]][0]<=now:
                place[i].append(frames[i][nxt[i]]);nxt[i]+=1
                if len(place[i])>size: place[i].pop(0);lost[i]+=1
        c=[len(t) for t in taken]
        for i in (0,1):
            if free[i]<=now:
                if c[i]>min(c): free[i]=now+1_000_000
                elif place[i]: taken[i].append(place[i].pop(0));free[i]=now+700_000
        now+=100_000
    return lost,list(zip(*taken))

def by_time(frames):
    """Each frame of the slower camera gets the nearest frame of the other camera, known only when a later one came."""
    a,b=sorted(frames,key=len); pairs=[];j=0;wait=[]
    for f in a:
        if f[1]>b[-1][1]: break
        while j+1<len(b) and abs(b[j+1][1]-f[1])<=abs(b[j][1]-f[1]): j+=1
        known=max(f[0],b[min(j+1,len(b)-1)][0]); wait.append((known-max(f[0],b[j][0]))/1e6); pairs.append((f,b[j]))
    used=[p[1][1] for p in pairs]; skipped=len([x for x in b if used[0]<=x[1]<=used[-1]])-len(set(used))
    return [skipped,len(used)-len(set(used))],pairs,wait

def text(pairs):
    g=sorted(abs(x[1]-y[1])/1e6 for x,y in pairs); return st.mean(g),g[int(len(g)*.99)]

runs=json.load(open(sys.argv[1]))
for fps in (120,60):
    rows={"now (1 waits)":[], "queue of 2":[], "pairs by time":[]}; waits=[]; spreads=[]
    for r in (r for r in runs if r["fps"]==fps):
        logs=[[f for f in l if f[1]>=max(m[0][1] for m in r["logs"])+10**9] for l in r["logs"]]
        fits=[fit(l) for l in logs]; spreads.append([round(s,1) for _,s in fits])
        fr=[[(f[1],t) for f,t in zip(l,x[0])] for l,x in zip(logs,fits)]
        for name,size in (("now (1 waits)",1),("queue of 2",2)):
            lost,p=lockstep(fr,size); rows[name].append((lost,*text(p)))
        lost,p,w=by_time(fr); rows["pairs by time"].append((lost,*text(p))); waits+=w
    print(fps,"fps; spread of the sample times about the line, ms:",spreads)
    for name,v in rows.items():
        print(f"  {name:14} lost {[x[0] for x in v]}\n{'':17}mean gap per run {[round(x[1],1) for x in v]}  p99 {[round(x[2],1) for x in v]}")
    waits.sort(); print(f"  by time: extra wait mean {st.mean(waits):.1f} ms, p99 {waits[int(len(waits)*.99)]:.1f} ms")
