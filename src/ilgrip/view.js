function surface(id) {
  const c = document.getElementById(id),
    w = c.clientWidth,
    h = c.clientHeight,
    d = window.devicePixelRatio || 1;
  c.width = w * d;
  c.height = h * d;
  const ctx = c.getContext("2d");
  ctx.scale(d, d);
  ctx.font = "12px Segoe UI, sans-serif";
  return [ctx, w, h];
}
function plot() {
  const [c, w, h] = surface("chart"),
    X = (f) => 35 + ((w - 60) * f) / p.max,
    Y = (n) => 9 + (h - 34) * (1 - n / 10000);
  c.fillStyle = "#536878";
  c.strokeStyle = "#dce4ea";
  for (const a of [0, 2500, 5000, 7500, 10000]) {
    c.fillText(a / 100 + "%", 0, Y(a) + 4);
    c.beginPath();
    c.moveTo(35, Y(a));
    c.lineTo(w - 25, Y(a));
    c.stroke();
  }
  c.textAlign = "center";
  for (let i = 0; i <= 5; i++)
    c.fillText(fmt((p.max * i) / 5), X((p.max * i) / 5), h - 4);
  if (r.best) {
    c.fillStyle = "#00897618";
    c.fillRect(X(r.first), 9, X(r.last) - X(r.first), h - 34);
  }
  c.lineWidth = 2.6;
  for (const [key, color] of [
    ["slip", "#dc821e"],
    ["press", "#ce4370"],
  ]) {
    c.strokeStyle = color;
    c.beginPath();
    for (const a of r.rows) c.lineTo(X(a.F), Y(a.probability[key] * 10000));
    c.stroke();
  }
  for (const [row, color] of [
    [r.current, "#233750"],
    [r.best, "#008976"],
  ]) {
    if (!row) continue;
    c.setLineDash(row === r.current ? [4, 4] : []);
    c.strokeStyle = color;
    c.lineWidth = 2;
    c.beginPath();
    c.moveTo(X(row.F), 9);
    c.lineTo(X(row.F), Y(0));
    c.stroke();
  }
}
let yaw=.37, tilt=.225, zoomRig=1, playbackRate=1;
const scene=document.getElementById('scene');
let paintRig;
try{ if(scene.getContext('webgl2',{antialias:true,alpha:true,preserveDrawingBuffer:true}))paintRig=createRig(scene); }catch(e){console.warn(e)}
scene.addEventListener('webglcontextlost',e=>{e.preventDefault();paintRig=null;draw()});
scene.addEventListener('webglcontextrestored',()=>{try{paintRig=createRig(scene)}catch(e){paintRig=null}draw()});
function gripFrame(k){
 const t=r.duration*k/1000,ta=p.speed/p.acc,D=p.speed*(ta+p.cruise);
 const lift=1000*(t<ta?.5*p.acc*t*t:t<ta+p.cruise?p.speed*(t-ta/2):D-.5*p.acc*Math.max(0,2*ta+p.cruise-t)**2);
 const slip=r.displacement(t),detached=slip>=p.travel;
 const force=p.force*p.gain*(1-(1-p.initial/100)*Math.max(0,1-t*1000/p.ramp))/2;
 let age=0;
 if(detached){
 let lo=0,hi=t;
 for(let j=0;j<28;j++){let m=(lo+hi)/2;if(r.displacement(m)>=p.travel)hi=m;else lo=m}
 age=t-hi;
 }
 // Camera follows the carriage. 24 local units = full illustrative contact span.
 return {t,lift,slip,force,detached,travel:p.travel,ratio:lift/(D*1000),down:24*Math.min(1,slip/p.travel)+2600*age*age};
}
function draw(){
 const f=gripFrame(+$('progress').value), [c,w,h]=surface('meters');
 if(!w||!h)return;
 const small=w<530,mid=small?w*.5:w*.435,base=small?h-112:h-48,
 s=Math.min((base-45)/235,w/(small?232:301))*zoomRig,
 cy=(base+45)/2+s*(10+(29+(0.5-f.ratio)*22)/Math.max(1,zoomRig)**2),co=Math.cos(yaw),si=Math.sin(yaw),ct=Math.cos(tilt),st=Math.sin(tilt);
 const pt=(x,y,z)=>[mid+s*(co*x-si*z),cy-s*(ct*y-st*(si*x+co*z))];
 const accent=f.detached?'#ff846e':f.slip>.00001?'#ffc067':'#5df0d2',white='#eff8ff',muted='#a1bccf';
 $('clock').textContent=f.t.toFixed(4)+' s';
 $('state').textContent=f.detached?T('공칭 이탈|Detached'):f.slip>.00001?T('상대 이동 |Slip ')+f.slip.toFixed(2)+' mm':T('공칭 유지|Nominal hold');
 $('state').style.color=accent;
 const text=(x,y,t,color=white,size=12,align='left',bold=500)=>{
 c.font=bold+' '+size+'px "Segoe UI","Malgun Gothic",sans-serif';c.textAlign=align;c.fillStyle=color;c.fillText(t,x,y)};
 function line(x,y,X,Y,color,width=1){c.beginPath();c.moveTo(x,y);c.lineTo(X,Y);c.strokeStyle=color;c.lineWidth=width;c.stroke()}
 function rect(x,y,W,H,color,r=0){c.beginPath();c.roundRect(x,y,W,H,r);c.fillStyle=color;c.fill()}
 if(paintRig)paintRig(f,w,h,s,mid,cy,yaw,tilt);
 scene.style.opacity=paintRig?1:0;
 scene.dataset.mode=paintRig?'WebGL2':'2D';
 scene.dataset.contact=String(!f.detached);
 // Software path for machines with graphics acceleration disabled
 if(!paintRig){
 const face=(pts,color)=>{c.beginPath();for(let q of pts)c.lineTo(...pt(...q));c.closePath();c.fillStyle=color;c.fill()};
 function box(x,y,W,H,D,col){
 const l=x-W/2,b=x+W/2,t=y+H/2,k=y-H/2,m=D/2,j=si>0?b:l,z=co>0?m:-m,a=st>0?t:k;
 let g=c.createLinearGradient(mid+s*x*co-s*W/2,0,mid+s*x*co+s*W/2,0);
 g.addColorStop(0,col[1]);g.addColorStop(.35,col[0]);g.addColorStop(1,col[2]);
 face([[l,a,-m],[b,a,-m],[b,a,m],[l,a,m]],col[0]);
 face([[j,t,-m],[j,t,m],[j,k,m],[j,k,-m]],col[1]);
 face([[l,t,z],[b,t,z],[b,k,z],[l,k,z]],g)
 }
 const steel=['#e6eff7','#617889','#b8ccde'],black=['#4c6172','#111b26','#263543'];
 function jaw(i){
 box(i*68,27,20,52,48,steel);box(i*66,60,34,15,54,black);box(i*53,20,10,40,60,black);
 for(let j=0;j<=11;j++)line(...pt(i*49,22.6-j*2,Math.sign(co)*30),...pt(i*(j%3?52:56),22.6-j*2,Math.sign(co)*30),j?muted:'#60ebd0');
 for(let y of [13,41]){c.beginPath();c.arc(...pt(i*68,y,Math.sign(co)*24),s*4,0,7);c.fillStyle='#192e3d';c.fill()}}
 function top(){box(0,89,175,38,66,steel);box(0,90,159,23,69,black);box(0,121,54,26,48,steel)}
 if(st<0)top();jaw(si>0?-1:1);
 box(0,-8-f.down,96,64,60,['#ffd178','#bc6419','#ff9221']);
 line(...pt(-47,22.6-f.down,Math.sign(co)*30),...pt(47,22.6-f.down,Math.sign(co)*30),white,2);
 if(!f.detached)for(let i of [-1,1])line(...pt(47*i,24-f.down,Math.sign(co)*30),...pt(47*i,0,Math.sign(co)*30),'#25100080',3);
 jaw(si>0?1:-1);if(st>=0)top();
 }
 rect(0,0,w,40,'#0c1925');
 rect(0,small?h-116:h-38,w,small?116:38,'#0c1925');
 if(!small&&w>=625&&h>350&&zoomRig<1.35){
 const x=25,y=h/2-62,H=124;
 text(x,y-15,T("상승 · mm|Lift · mm"),muted,11);
 for(let i=0;i<=16;i++)line(x,y+i*H/16,x+(i%4?5:12),y+i*H/16,"#65859c");
 const y0=y+H*(1-f.ratio);
 line(x+17,y+H,x+17,y0,"#61eed1",2);
 line(x,y0,x+25,y0,"#61eed1",2);
 text(x+32,y0+4,f.lift.toFixed(2),white,12);
 }
 if(!f.detached&&Math.abs(co)>.45&&zoomRig<=1.45){
 for(let i of [-1,1]){
 let [x,y]=pt(i*96,12-f.down/2,0),dir=i*Math.sign(co);
 if(x<28||x>w-28||(!small&&x>w-157))continue;
 line(x,y,x+dir*22,y,'#5ef6db',2);for(let k of [-1,1])line(x,y,x+dir*6,y+k*4,'#5ef6db',2)
 }}
 // Calibrated orthogonal gauge independent of orbit
 if(zoomRig<=1.45||small){
 const X=small?10:w-152,Y=small?h-110:h/2-115,W=small?w-20:136,H=small?65:206;
 rect(X,Y,W,H,'#071520cf',8);
 const A=X+(small?W*.34:30),B=Y+(small?12:54),L=small?41:113,frac=Math.min(1,f.slip/f.travel);
 text(X+12,Y+20,T('상대 이동|Slip'),muted,11);
 text(X+12,Y+(small?46:41),f.slip.toFixed(2)+' mm',accent,small?12:17,'left',700);
 rect(A-4,B,21,L,'#314553',2);
 for(let n=0;n<=12;n++)line(A-3,B+n*L/12,A+(n%3?4:12),B+n*L/12,n?muted:'#62e5d0',n?1:2);
 text(A+48,B+4,'0',muted,11);
 text(A+48,B+L+4,fmt(f.travel)+'',muted,11);
 const YY=B+L*frac;
 line(A+12,YY,A+43,YY,accent,2);
 c.beginPath();c.moveTo(A+10,YY);c.lineTo(A+19,YY-5);c.lineTo(A+19,YY+5);c.fillStyle=accent;c.fill();
 text(small?X+W-8:X+12,small?Y+24:Y+H-10,f.detached?T('낙하 연출|Fall illustrative'):T('이탈 한계|Limit')+' '+fmt(f.travel)+' mm',f.detached?accent:muted,11,small?'right':'left');
 }else{
 const label=f.detached?T("낙하 연출|Fall illustrative"):T("상대 이동|Slip");
 rect(w-192,48,180,30,"#081721",6);
 text(w-22,68,label+"   "+f.slip.toFixed(2)+" mm",accent,13,"right",700);
 }
 line(14,h-36,w-14,h-36,'#476072');
 text(14,h-14,T('상승 |Lift ')+f.lift.toFixed(2)+' mm',white,small?11:13);
 text(w-14,h-14,(f.detached?T('한쪽 설정 |Jaw setting '):T('한쪽 힘 |Per jaw '))+f.force.toFixed(2)+' N',white,small?11:13,'right');
 if(w>580)text(w/2,h-14,(paintRig?'':'2D  ·  ')+T('드래그 회전   /   휠 확대|Drag to orbit   /   Scroll to zoom'),muted,11,'center');
}
function orbit(x,y,z=1){yaw+=x;tilt=Math.max(-1.35,Math.min(1.35,tilt+y));zoomRig=Math.max(.65,Math.min(3,zoomRig*z));draw()}
scene.onpointerdown=e=>scene.setPointerCapture(e.pointerId);
scene.onpointermove=e=>{if(scene.hasPointerCapture(e.pointerId))orbit(-e.movementX*.009,e.movementY*.009)};
scene.addEventListener('wheel',e=>{e.preventDefault();orbit(0,0,Math.exp(-e.deltaY*.001))},{passive:false});
scene.onkeydown=e=>{const a={ArrowLeft:[.08,0],ArrowRight:[-.08,0],ArrowUp:[0,-.08],ArrowDown:[0,.08],'+':[0,0,1.1],'-':[0,0,.91]}[e.key];if(a){e.preventDefault();orbit(...a)}};
document.getElementById('home').onclick=scene.ondblclick=()=>{yaw=.37;tilt=.225;zoomRig=1;draw()};
document.getElementById('rate').onclick=()=>{const active=raf;stop();playbackRate=playbackRate===1?.25:1;$('rate').textContent=playbackRate+'×';$('rate').setAttribute('aria-pressed',playbackRate!==1);if(active)$('play').click()};

document.getElementById('inspectPad').onclick=()=>{
 yaw=0;tilt=0;zoomRig=2.08;draw();
};

