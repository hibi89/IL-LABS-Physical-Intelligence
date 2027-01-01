"use strict";
// Intersection witnesses and one-item exceptions, independent of UI filters.
function planFor(b) {
 const rows=b.rows, feasible=rows.filter(x=>x.reason==="ok");
 const left=rows.slice().sort((a,b)=>b.first-a.first),right=rows.slice().sort((a,b)=>a.last-b.last);
 const common=b.first<=b.last;
 const exceptions=[];
 if(!common&&rows.length>1) for(const row of rows){
   const lo=left[+(row===left[0])].first,hi=right[+(row===right[0])].last;
   if(lo<=hi) exceptions.push({id:row.id,lo,hi});
 }
 const plan=b.groups.map(g=>({...g,items:[]}));
 for(const row of feasible)plan[row.group-1].items.push(row.id);
 return {common,left:left[0],right:right[0],exceptions,plan,blocked:rows.filter(x=>x.reason!=="ok")};
}
if(typeof module!=="undefined")module.exports=planFor;
else {
 function describePlan(b,compact=false){
  const a=planFor(b),l=a.left,h=a.right,base=b.source.base;
  const reason=x=>T(reasonText[x.reason]);
  const cap=x=>x.pressureMax<=base.max?T("압력|pressure"):T("구동 한도|drive limit");
  const top=a.common?T("공통 가능|Common range")+"　"+b.first+" – "+b.last+" N":
    T("전체 공통 설정 없음|No common setting");
  const explanation=l.id+" ≥ "+l.first+" N ("+T("마찰|friction")+")　/　"+h.id+" ≤ "+h.last+" N ("+cap(h)+")";
  const range=a.exceptions.map(x=>x.id+" → "+x.lo+" – "+x.hi+" N").join(" · ");
  const table=a.plan.map(g=>["G"+g.id,g.first+" – "+g.last+" N",g.command+" N",g.items.join(", ")]);
  const limit=compact?6:table.length;
  const brief=compact&&b.rows.length>12;
  const cols=T("그룹|Group")+"|"+T("가능 범위|Interval")+"|"+T("시험 명령|Trial force")+"|"+T("품목|Items");
  const examples=a.blocked.slice(0,compact?3:10).map(x=>x.id+" ("+reason(x)+")").join(" · ");
  return '<div class="plan"><h2>'+top+'</h2><p>'+explanation+'</p>'+
   '<p>'+T("전체 품목 |All items ")+b.rows.length+T(" · 최소 설정 수(가능 품목) | · Minimum settings (feasible) ")+a.plan.length+T(" · 개별 불가 | · Infeasible ")+a.blocked.length+'</p>'+
   (examples?'<p class="blocked">'+examples+(a.blocked.length>(compact?3:10)?" …":"")+'</p>':"")+
   (range?'<p>'+T("한 품목을 따로 시험하면 나머지는 공통 가능 · 제외 품목 → 남은 범위|Review separately to share one setting for the rest · item → remaining range")+"　"+range+'</p>':"")+
   (table.length?'<table><thead><tr>'+cols.split("|").map(x=>'<th>'+x+'</th>').join("")+'</tr></thead><tbody>'+
    table.slice(0,limit).map((row,i)=>'<tr>'+row.map((s,k)=>'<td>'+(k===3&&brief?a.plan[i].count+T("개| items"):s)+'</td>').join("")+'</tr>').join("")+'</tbody></table>':"")+
   (brief||limit<table.length?'<p>'+T("요약만 표시 · 전체 그룹과 품목은 전체 표 CSV 참조|Summary only · see All rows CSV for every item and group")+'</p>':"")+
   '<p>'+T("전체 입력 기준 · 양쪽 합산 명령 · 최대|All input rows · total commanded force · max")+" "+base.max+" N · "+T("단위|step")+" "+base.step+" N · "+T("힘 배율|gain")+" "+base.gain+" · "+T("초기|initial")+" "+base.initial+"% · "+T("질량 / 마찰 / 힘 오차|mass / friction / force bounds")+" ±"+base.dm+" / ±"+base.du+" / ±"+base.df+"%</p>"+
   '<p>'+T("현장 확인 · 중심 정렬과 패드 면적, 최저 마찰, 실제 힘, 압흔 및 이탈을 별도 시험하세요. 평균 압력과 설정 오차 범위로 계산한 후보이며 실기 미검증입니다.|Check centring, pad area, lowest friction, delivered force, marks and slip on the actual equipment. Average pressure and bounded errors only. No hardware validation.")+'</p></div>';
 }
 window.renderDecision=()=>{$("decision").innerHTML=describePlan(batchData)};
 on("decisionPdf",()=>{
  if(!batchData||dirty)return;
  const box=$("listPrint");
  box.innerHTML='<div class="sheet"><div class="bar"><strong>IL GRIP　/　1.0 R3</strong><span></span></div><h3></h3>'+describePlan(batchData,true)+'</div>';
  box.querySelector("span").textContent=new Date().toLocaleDateString();
  box.querySelector("h3").textContent=$("job").value.trim()||T("품목 설정 검토|Changeover review");
  document.body.classList.add("listMode");window.print();
 });
}
