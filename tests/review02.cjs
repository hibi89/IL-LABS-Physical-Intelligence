"use strict";
const fs=require("node:fs"), assert=require("node:assert/strict");
const T=require("../src/iltouch/node.cjs"), G=require("../src/ilgrip/model.js");
const src=fs.readFileSync(process.argv[2]+"/offset.csv","utf8").trim().split(/\r?\n/);
const input=JSON.parse(fs.readFileSync(process.argv[2]+"/boundary.json")).p;
function variant(mode){
 return src.map((row,i)=>{
   if(!i)return row.replace("t_us,","t_us,trial_id,");
   let [id,g,split,y,t,x]=row.split(","),test=split==="test";
   let trial=mode==="cross"&&test?"g0":g;
   if(mode==="raw"&&test)x=Number(x)-10;
   if(mode==="flat")x=test?10:0;
   if(mode==="near"&&test&&+t===0)x=Number(x)+0.00002;
   if(mode==="normal"&&test)x=Number(x)+0.01*Math.sin(i);
   return [id,g,split,y,t,trial,x].join(",");
 }).join("\n");
}
(async()=>{
 for(const f of [14.762499,14.76249999999999,14.7625,14.762501]){
  const r=G({...input,mass:.5,mu:.4,kinetic:50,force:f}),v=+(f<14.7625);
  assert.deepEqual([r.current.probability.slip,r.current.probability.drop,r.displacement()],[v,v,12*v]);
 }
 console.log("G2 pass");
 for(const mode of ["raw","cross"])await assert.rejects(T.windows(variant(mode)),e=>e.code==="leak");
 for(const mode of ["offset","flat","near","normal"]){
  const s=variant(mode),r=await T.windows(s),model=await T.manifest(r.p);
  const test=s.split("\n").filter(x=>!x.includes(",train,")).join("\n");
  const replay=await T.windows(test,model);
  for(const t of [r,replay]){
    assert.ok(t.summaries.every(a=>a.total===(mode==="normal"?6:0)),mode);
    assert.ok(t.test.every(v=>v.exclusion===(mode==="normal"?"":mode==="near"?"rounded_candidate":"centered_match")));
  }
  if(mode==="normal")await assert.rejects(T.windows(test.replaceAll(/,g(6|7|8|9|10|11),(?=[0-9-])/g,",g0,"),model),e=>e.code==="leak");
  console.log(mode,r.summaries[0].total);
 }
 for(const f of [125,500,875]){
  const t={start:0,dt:1000,unit:"N",values:Array.from({length:256},(_,i)=>Math.cos(2*Math.PI*i*f/1000))};
  const s=T.spectrum(t,0,T.end(t));
  console.log(f,s.peakHz);
  assert.equal(s.peakHz,f===500?496.09375:125);
 }
 const limits=Object.fromEntries(Object.keys(T.batchLimits).map(k=>[k,null]));
 for(const [count,runs] of [[54,4],[55,4],[60,1],[61,1]]){
  const c=T.sample(),files=[];
  c.source.runs=runs;
  for(let i=1;i<=count;i++){
   c.source.seed=i;
   files.push({name:i+".json",text:await T.save(c,{lang:"en",index:0,start:0,end:10,cursor:0})});
  }
  const job=T.batchReview(c,files,limits,{band:120000,uncertainty:0,clip:3});
  if(count===55||count===61)await assert.rejects(job,e=>{console.log(count,e.message);return count===55?e.code==="batchCap":!!e.code});
  else {const r=await job;console.log(count,r.complete,r.held);assert.equal(r.complete,count)}
 }
})().catch(e=>{console.error(e);process.exitCode=1});
