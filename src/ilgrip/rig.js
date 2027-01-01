import * as THREE from 'three';
import {RoundedBoxGeometry} from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';
import {mergeGeometries} from 'three/examples/jsm/utils/BufferGeometryUtils.js';
// Orthographic machined assembly. Local dimensions are illustrative, not a CAD specification.
window.createRig = function(canvas){
 const renderer=new THREE.WebGLRenderer({canvas,alpha:true,antialias:true,preserveDrawingBuffer:true});
 const world=new THREE.Scene(),cam=new THREE.OrthographicCamera(-1,1,1,-1,1,2200);
 const live={value:1},drop={value:0};
 const mat=new THREE.ShaderMaterial({
 uniforms:{live,drop},
 vertexShader:`attribute vec4 alloy;
 varying vec4 a;varying vec3 P,N,V;
 void main(){a=alloy;P=position;N=normal;V=normalize((vec4(0.,0.,1.,0.)*viewMatrix).xyz);
 gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
 fragmentShader:`varying vec4 a;varying vec3 P,N,V;uniform float live,drop;
 float sat(float f){return clamp(f,0.,1.);}
 float band(float d,float w){return exp(-d*d/(w*w));}
 void main(){
 vec3 n=normalize(N),v=normalize(V),q=reflect(-v,n);
 float edge=pow(1.-sat(dot(n,v)),3.);
 float key=sat(dot(n,normalize(vec3(-.45,.82,.7))));
 float rim=sat(dot(n,normalize(vec3(.8,.3,-.65))));
 float brushed=fract(sin(dot(floor(P*3.),vec3(13.1,23.47,4.9)))*1853.7)-.5;
 float l=.46+.64*key+.24*rim;
 vec3 col=a.rgb*l;
 float x=P.x+.36*P.y+q.x*52.;
 if(a.w==1.){
 float stripe=.32*band(x+32.,24.)+.16*band(x-63.,14.)-.20*band(x-15.,18.);
 col=a.rgb*(l+stripe+.07*brushed)+vec3(.25,.29,.33)*edge+vec3(.55)*band(q.y-.72,.16);
 col+=.21*band(q.x+.88,.11);
 }else if(a.w==2.){
 col+=.045*brushed+vec3(.11,.14,.16)*edge+.06*band(x-50.,18.);
 }else if(a.w==3.){
 col=a.rgb*(.65+.46*key+.10*rim+.09*band(x+24.,30.)+.055*brushed)+.22*edge;
 }else if(a.w==4.){col=a.rgb;}
 float X=abs(P.x);
 if(a.w==3.){
 float under=sat((P.y+6.-drop)/23.);
 col*=1.-live*under*(.62*exp(-abs(X-48.)*.22)+.12);
 }else if(a.w<3.){
 if(P.y<72.)col*=1.-.49*exp(-abs(P.y-70.)*.12);
 if(P.y<50.&&X>48.)col*=1.-live*.48*exp(-abs(X-48.)*.28)*sat((28.-P.y-drop)*.18);
 if(P.y>103.)col*=1.-.34*exp(-abs(P.y-108.)*.35)*sat((46.-X)*.13);
 }
 gl_FragColor=vec4(col,1.);
 }`
 });
 const steel=[.77,.83,.88,1],titan=[.43,.51,.61,1],black=[.13,.18,.23,1],rubber=[.085,.11,.145,2],voids=[.025,.04,.06,2],jade=[.21,.94,.81,4],gold=[1.,.57,.16,3],ivory=[1,.96,.80,4];
 let parts=[];
 function add(g,x,y,z,m){
 if(g.index)g=g.toNonIndexed();g.translate(x,y,z);g.deleteAttribute('uv');
 let a=new Float32Array(g.attributes.position.count*4);
 for(let i=0;i<a.length;i+=4)a.set(m,i);
 g.setAttribute('alloy',new THREE.BufferAttribute(a,4));parts.push(g);
 }
 function box(x,y,z,w,h,d,m,b=0){add(b?new RoundedBoxGeometry(w,h,d,2,b):new THREE.BoxGeometry(w,h,d),x,y,z,m)}
 function cylinder(x,y,z,r,h,m,axis='y',seg=32){
 let g=new THREE.CylinderGeometry(r,r,h,seg);
 if(axis==='z')g.rotateX(Math.PI/2);if(axis==='x')g.rotateZ(Math.PI/2);add(g,x,y,z,m);
 }
 function screw(x,y,z,r,side){
 const front=side===undefined;
 for(let [size,h,m,n] of [[1,.1,voids,28],[.82,.32,titan,28],[.69,.48,black,28],[.44,.56,voids,6]]){
 cylinder(x+(front?0:side*h/2),y,z+(front?Math.sign(z)*h/2:0),r*size,h,m,front?'z':'x',n);
 }}
 function combine(){let mesh=new THREE.Mesh(mergeGeometries(parts),mat);world.add(mesh);parts=[];return mesh}
 // Rotary flange, adapter, anodized body, rail
 for(let [y,r,h,m] of [[110,34,6,titan],[114,27,3,voids],[119,29,8,steel],[124,23,3,black],[129,21,8,titan],[134,24,3,steel]])cylinder(0,y,0,r,h,m);
 for(let i=0;i<8;i++)cylinder(30*Math.sin(i*Math.PI/4),113,30*Math.cos(i*Math.PI/4),2,1.7,black);
 box(0,89,0,175,38,66,steel,3);
 box(0,69,0,162,6,55,black,1);
 box(0,65,0,155,4,39,titan,1);
 for(const j of [-1,1]){
 box(0,90,j*33,159,24,1.8,black,.85);
 box(0,90,j*34,125,15,1,voids,.4);
 box(0,90,j*34.6,41,13,1.4,titan,.6);
 box(0,90,j*35.4,36,9,1,black,.35);
 box(0,90,j*36,24,2,.35,jade);
 for(let i=-7;i<=7;i++)box(i*6,77,j*33.1,.55,i%5?2:4,.2,black);
 for(const k of [-1,1]){
 screw(k*72,90,j*33.9,4.4);
 for(let i=0;i<6;i++)box(k*(29+i*5),90,j*34.6,2,9,.5,titan);
 }
 box(j*87,89,0,6,36,64,titan,2);
 for(const k of [-1,1])screw(j*90,89,k*19,5,j);
 box(j*66,60,0,34,15,54,black,1.9);
 box(j*66,53,0,32,5,52,titan,1);
 box(j*68,27,0,20,52,48,steel,1.8);
 box(j*58,22,0,4,44,51,titan,.7);
 box(j*52,20,0,8,40,60,rubber,.45);
 for(let i=1;i<10;i++)box(j*52,i*4,0,7.98,.52,60.1,voids);
 for(let k of [-1,1]){
 screw(j*68,41,k*24,4.4);screw(j*68,13,k*24,4.4);
 box(j*68,27,k*24,6,11,.7,titan,.3);
 for(let i=0;i<=11;i++)box(j*51.6,22.6-i*2,k*30.2,i%3?2.7:6,i%3?.44:1,.32,i?steel:jade);
 screw(j*66,60,k*27,3.2);
 screw(j*78,27,k*12,4.1,j);
 }
 }
 combine();
 box(0,-8,0,96,64,60,gold,.65);
 for(let j of [-1,1]){
 box(0,21.9,j*30.15,95,2,.18,black);
 box(0,22.6,j*30.32,95,1.1,.2,ivory);
 for(let i=0;i<16;i++)box(-35+i*1.35,-27,j*30.1,.3+((i*7)%4)*.2,7,.15,black);
 for(let i=0;i<2;i++){
 let x=25+i*8;box(x,-27,j*30.1,1.5,8,.2,black);
 for(let k=0;k<4;k++)box(x,-23-k,j*30.1,1+k*1.5,1.1,.2,black);
 }
 box(29,-32,j*30.1,17,1.2,.2,black);
 }
 const load=combine();
 return function(f,w,h,s,mid,cy,ang,elev){
 let d=Math.min(devicePixelRatio*1.35,2.4),W=Math.round(w*d),H=Math.round(h*d);
 if(canvas.width!==W||canvas.height!==H)renderer.setSize(W,H,false);
 cam.left=-mid/s;cam.right=(w-mid)/s;cam.top=cy/s;cam.bottom=(cy-h)/s;cam.updateProjectionMatrix();
 cam.position.set(900*Math.sin(ang)*Math.cos(elev),900*Math.sin(elev),900*Math.cos(ang)*Math.cos(elev));cam.lookAt(0,0,0);
 load.position.y=-f.down;load.visible=f.down<520;
 live.value=+!f.detached;drop.value=f.down;
 renderer.render(world,cam);
 }
}

