const assert = require("node:assert/strict");
const analyze = require("../src/ilgrip/model.js");
const p = {mass:1,mu:1,area:500,cap:15,force:15,max:50,speed:.25,acc:2,travel:12,seed:11601,dm:0,df:0,du:0};
for (const [force, slip, press] of [[15,0,0],[15.000000000001,0,1],[11.81,0,0],[11.8099999999999,1,0]]) {
  const r = analyze({...p,force});
  assert.equal(r.last,15);
  for (const [k,v] of Object.entries({slip,press,fail:slip||press})) {
    assert.equal(r.current.probability[k],v, k+" @ "+force);
    assert.equal(r.current[k],10000*v);
  }
}
assert.equal(analyze.settings({...p,step:.29}).step,.29);
assert.throws(()=>analyze.settings({...p,step:.10000000001}),/step/);
console.log("decimal boundary checks passed");
