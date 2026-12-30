// DOM-free harness for the exact JavaScript embedded in the standalone page.
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict");
const html=fs.readFileSync(process.argv[2],"utf8");
const controls=Object.fromEntries([...html.matchAll(/id="([^"]+)"/g)].map(match=>[match[1],{}]));
Object.assign(controls.drift,{value:5});
Object.assign(controls.limit,{value:2});
const context=vm.createContext({document:{getElementById:id=>controls[id]}});
vm.runInContext(html.split("<script>")[1].split("</script>")[0],context,{timeout:10000});
const raw=JSON.parse(fs.readFileSync("reports/pd04-v1/rows.json","utf8")).find(r=>r.seed===902);
function check(m){
  const rows=JSON.parse(vm.runInContext("JSON.stringify(results)",context));
  for(const field of ["first","final"]){
    assert.deepEqual(rows.map(r=>r[field]),raw.methods[m][field]);
  }
  assert.deepEqual(rows.map(r=>r.truth),raw.truth);
}
check("base");controls.exception.onclick();
controls.cal.checked=true;controls.cal.oninput();check("A");
controls.train.onclick();check("AB");
controls.undo.onclick();check("A");
controls.custom.value="0, 0.55, 0, 0, 0, 1";controls.load.onclick();
assert.equal(controls.total.textContent,1);
controls.restore.onclick();check("A");
controls.limit.value=10;controls.limit.oninput();controls.train.onclick();
assert.match(controls.status.textContent,/거절/);
controls.reset.onclick();check("base");
console.log("PASS 512 events · original / calibrated / trained / restored / custom / rejection");
