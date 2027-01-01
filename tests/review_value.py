"""Timed automated table creation only, excluding interpreter startup and human steps.
Usage: python tests/review_value.py <review02.py output directory>"""
from pathlib import Path
from decimal import Decimal as D, ROUND_CEILING, ROUND_FLOOR
from time import perf_counter
from statistics import median
import csv, io, json, subprocess, sys, zipfile
import numpy as np
from scipy.signal import periodogram
from sklearn.model_selection import LeaveOneGroupOut
from touch_windows import reference, LABELS, CODES

out=Path(sys.argv[1])
src=out/"01_입력양식"
items=src/"blocked.csv"
windows=next(out.rglob("IntelliMan-folds.csv"))
def grip():
    rows=[]
    for key,m,u,a,k,v in list(csv.reader(items.read_text().splitlines()))[1:]:
        lo=(100*D(m)*(D("9.81")+D(v))/D(u)).to_integral_value(rounding=ROUND_CEILING)/100
        hi=min(D(50),(D(a)*D(k)/5).to_integral_value(rounding=ROUND_FLOOR)/100)
        rows.append((key,lo,hi))
    points=[]
    for _,lo,hi in sorted(rows,key=lambda x:x[2]):
        if lo<=hi and not any(lo<=p<=hi for p in points):points.append(hi)
    return [[k,str(l),str(h),next((i+1 for i,p in enumerate(points) if l<=p<=h),0)] for k,l,h in rows]
def touch():
    by={}
    for k,g,f,y,t,*v in list(csv.reader(windows.read_text().splitlines()))[1:]:
        by.setdefault((k,g,f,y),[]).append(list(map(float,v)))
    data=[(int(g[1:]),y,np.array(by[k,g,f,y])) for k,g,f,y in by]
    folds=[int(f[-1])-1 for k,g,f,y in by]
    keys=list(by)
    result=[]
    for train,test in LeaveOneGroupOut().split(data,groups=folds):
        assert not {data[i][0] for i in train}&{data[i][0] for i in test}
        for name,(pred,_,_) in zip(CODES,reference(data,"middle",folds[test[0]])):
            for i,j in zip(test,pred):
                result.append([keys[i][0],name,data[i][1],LABELS[j]])
    return result
def run(fn):
    times=[]
    for _ in range(6):
        t=perf_counter()
        rows=fn()
        with (out/(fn.__name__+"-reference.csv")).open("w",newline="") as dst:
            csv.writer(dst).writerows(rows)
        times.append(round(1000*(perf_counter()-t),3))
    return rows,[times[0],median(times[1:])]
js=r"""
const fs=require("fs"),T=require("./src/iltouch/node.cjs"),G=require("./src/ilgrip/data.js");
const [items,w,base,out]=process.argv.slice(1);
(async()=>{
const result={};
for(const kind of ["grip","touch"]){
 const times=[];
 for(let n=0;n<6;n++){
 const t=performance.now();let rows=[];
 if(kind==="grip"){
   const b=G.screenItems(fs.readFileSync(items,"utf8"),JSON.parse(fs.readFileSync(base)).p);
   rows=b.rows.map(x=>[x.id,x.first,x.last,x.group||0]);
 }else{
   const r=await T.windows(fs.readFileSync(w,"utf8"));
   r.test.forEach((v,i)=>r.summaries.forEach((s,j)=>rows.push([v.id,["rms","shape","lda"][j],v.label,s.predictions[i].answer])));
 }
 fs.writeFileSync(out+"/"+kind+"-engine.csv",T.csv(rows));
 times.push(+(performance.now()-t).toFixed(3));
 }
 result[kind]=[times[0],times.slice(1).sort((a,b)=>a-b)[2]];
}
console.log(JSON.stringify(result))})()
"""
stats=json.loads(subprocess.check_output(["node","-e",js,items,windows,src/"changeover.json",out]))
for fn in (grip,touch):
    rows,t=run(fn)
    other=list(csv.reader((out/(fn.__name__+"-engine.csv")).read_text(encoding="utf-8-sig").splitlines()))
    if fn==grip:
        norm=lambda r:sorted((a,D(b),D(c),int(d)) for a,b,c,d in r)
        assert norm(rows)==norm(other),(rows,other)
    else:
        assert sorted(rows)==sorted(other)
    print(fn.__name__,len(rows),"matched. First / repeat median ms. Python",t,"product",stats[fn.__name__])
for f in (125,500,875):
    hz,p=periodogram(np.cos(2*np.pi*np.arange(256)*f/1000),1000,window=np.hanning(256),scaling="spectrum")
    print("SciPy power spectrum",f,hz[p.argmax()])
