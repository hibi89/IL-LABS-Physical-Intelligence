"use strict";
const $=id=>document.getElementById(id);
const code=n=>n<0?"보류":n.toString(2).padStart(2,"0");
const sum=a=>a.reduce((s,t)=>s+t,0);
function learn(extra){
  const aug=D.train[0].map((row,i)=>row.concat(D.train[1][i]).map((v,j)=>
    v+(i===j&&i<16?.01:0)+(extra?(j<17?D.extra[0][i][j]:D.extra[1][i][j-17]):0)));
  for(let i=0;i<17;i++){
    const pivot=aug[i][i];
    if(Math.abs(pivot)<1e-12) throw Error("학습 행렬 오류");
    aug[i]=aug[i].map(v=>v/pivot);
    for(let j=0;j<17;j++)if(i!==j){
      const f=aug[j][i];
      aug[j]=aug[j].map((v,k)=>v-f*aug[i][k]);
    }
  }
  return aug.map(r=>r.slice(17));
}
function program(w,pct,cal){
  return w.map((row,i)=>row.map((v,j)=>{
    if(i===16)return v;
    const sign=v<0?1:0;
    const gain=1+D.variation[sign][i][j]*pct/100;
    const reading=gain+D.noise[sign][i][j];
    if(cal&&Math.abs(reading-1)>.2)throw Error("보정 범위 초과");
    return v*gain/(cal?reading:1);
  }));
}
function detect(samples){
  let prev=null, events=[],orphans=[];
  samples.forEach((v,i)=>{
    if(v<.35)return;
    if(prev===null||i-prev>15){if(prev!==null)orphans.push(prev);prev=i;return}
    if(i-prev<2)return;
    const x=Array.from({length:24},(_,t)=>samples[i-23+t]??0);
    const state=Array.from({length:16},(_,j)=>sum(x.map((v,k)=>v*D.k[k][j]))).concat(1);
    const peaks=x.map((v,j)=>j).sort((a,b)=>x[b]-x[a]).slice(0,2).sort((a,b)=>a-b);
    const [l,r]=peaks;
    events.push({end:i,x,state,cpu:2*Number(r-l>=8)+Number(x[l]>x[r])});
    prev=null;
  });
  if(prev!==null)orphans.push(prev);
  return {events,orphans};
}
function decide(state,w,limit){
  const times=[0,1,2,3].map(j=>{
    const current=4+sum(state.map((v,i)=>v*w[i][j]));
    return current>0&&current<10?400/current:Infinity;
  });
  const sorted=times.slice().sort((a,b)=>a-b);
  const invalid=!times.every(Number.isFinite);
  const gap=invalid?null:sorted[1]-sorted[0];
  const first=invalid||gap<=limit?-1:times.indexOf(sorted[0]);
  return {first,times,gap};
}
const original=learn(false);
let model=original, data=detect(D.signal), labels=D.labels, index=0, results=[],msg="기본판 · 학습 1,024건";
function active(w){return program(w,Number($("drift").value),$("cal").checked)}
function guard(w){
  const used=active(w);
  return D.validation.map(([states,truth])=>{
    let wrong=0,held=0;
    states.forEach((v,i)=>{
      const a=decide(v,used,Number($("limit").value)).first;
      if(a<0)held++;else if(a!==truth[i])wrong++;
    });
    return {wrong,held,n:truth.length};
  });
}
function refresh(){
  const w=active(model), limit=Number($("limit").value);
  results=data.events.map(({end,state,cpu},i)=>{
    const r=decide(state,w,limit);
    return {...r,end,truth:labels?.[i]??null,final:r.first<0?cpu:r.first,cpu};
  });
  $("pct").textContent="±"+$("drift").value+"%";
  $("margin").textContent=String(limit);
  $("status").textContent=msg;
  $("train").disabled=model!==original;
  $("undo").disabled=model===original;
  $("total").textContent=results.length;
  $("correct").textContent=labels?results.filter(r=>r.first===r.truth).length:"—";
  $("held").textContent=results.filter(r=>r.first<0).length;
  $("wrong").textContent=labels?results.filter(r=>r.final!==r.truth).length:"—";
  show();
}
function show(){
  const r=results[index];
  $("event").textContent="사건 "+(index+1)+" / "+results.length;
  const x=data.events[index].x, y=v=>104-61*v;
  const path=x.map((v,i)=>(i?"L":"M")+(12+i*25)+" "+y(v)).join(" ");
  $("plot").innerHTML=[20,62,104,146].map(t=>'<path stroke="#23484f" d="M0 '+t+'H600"/>').join("")+
    '<path stroke="#b99150" stroke-dasharray="6 6" d="M0 '+y(.35)+'H600"/>'+
    '<path stroke="#67e7c3" fill="none" stroke-width="3" stroke-linejoin="round" d="'+path+'"/>'+
    x.map((v,i)=>'<circle cx="'+(12+i*25)+'" cy="'+y(v)+'" r="'+(v>=.35?5:2)+'" fill="'+(v>=.35?"#ffc875":"#83e0ca")+'"/>').join("");
  $("bars").innerHTML=r.times.map((v,i)=>'<div class="bar"><b>'+code(i)+'</b><div class="track"><div class="ink '+(i===r.first?'best':'')+'" style="width:'+Math.min(100,v/1.5)+'%"></div></div><b>'+(Number.isFinite(v)?v.toFixed(2):"범위 밖")+'</b></div>').join("");
  $("verdict").textContent=r.first<0?"회로 보류 → CPU "+code(r.final):"회로 선택 "+code(r.first);
  $("reason").textContent=(r.gap===null?"전류 범위 이탈":"도착 차이 "+r.gap.toFixed(3)+" · 기준 "+$("limit").value)+"  /  "+(labels?"정답 "+code(r.truth)+(r.truth===r.final?" · 일치":" · 오판"):"정답 미제공");
}
function browse(offset){index=(index+offset+results.length)%results.length;show()}
$("next").onclick=()=>browse(1);
$("prev").onclick=()=>browse(-1);
$("exception").onclick=()=>{
  for(let i=1;i<=results.length;i++){
    const r=results[(index+i)%results.length];
    if(r.first<0||(labels&&r.first!==r.truth)){browse(i);return}
  }
  $("reason").textContent=labels?"오판과 보류가 없습니다.":"보류가 없습니다. 정답은 미제공입니다.";
};
$("train").onclick=()=>{
  const candidate=learn(true),before=guard(original),after=guard(candidate);
  const passed=after.every((r,i)=>r.wrong<=before[i].wrong&&r.held<=r.n*.15);
  if(passed)model=candidate;
  msg=(passed?"갱신 적용 · 1,536건":"갱신 거절 · 기본판 유지")+" / 검증 오판 "+after.map((r,i)=>before[i].wrong+"→"+r.wrong).join(", ")+" / 후보 보류 "+after.map(r=>r.held).join(", ");
  refresh();
};
$("undo").onclick=()=>{model=original;msg="기본판 복원 · 1,024건";refresh()};
function settings(){
  if(model!==original)model=original;
  msg="설정 변경 · 기본판으로 재검증 가능";
  refresh();
}
for(const key of ["drift","limit","cal"])$(key).oninput=settings;
$("restore").onclick=()=>{index=0;labels=D.labels;data=detect(D.signal);$("inputNote").textContent="";refresh()};
$("reset").onclick=()=>{
  $("drift").value=5;$("limit").value=2;$("cal").checked=false;
  model=original;msg="기본판 · 학습 1,024건";$("restore").onclick();
};
$("load").onclick=()=>{
  const text=$("custom").value.trim(),x=text.split(/[,\s]+/).map(Number);
  if(!text||x.length>100000||x.some(v=>!Number.isFinite(v)||Math.abs(v)>1.5)){
    $("inputNote").textContent="입력 오류 · 유한한 수 1~100,000개를 입력하세요. 이전 결과를 유지합니다.";return;
  }
  const d=detect(x);
  if(!d.events.length){$("inputNote").textContent="판독할 쌍이 없습니다. 이전 결과를 유지합니다.";return}
  labels=null;data=d;index=0;
  $("inputNote").textContent="직접 입력 · 짝이 없는 신호 "+d.orphans.length+"개 · 정답과 학습에는 사용하지 않습니다.";
  refresh();
};
$("save").onclick=()=>{
  const record={version:"PD-04",source:labels?"synthetic-902":"manual",learned:model!==original,
    drift:Number($("drift").value),limit:Number($("limit").value),calibrated:$("cal").checked,orphans:data.orphans,results};
  const url=URL.createObjectURL(new Blob([JSON.stringify(record)],{type:"application/json"}));
  const a=document.createElement("a");a.href=url;a.download="PD04-results.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
};
refresh();
