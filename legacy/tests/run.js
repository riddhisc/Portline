// Runs every suite in this folder. Usage: node tests/run.js   (needs Node 18+, no install)
const {spawnSync}=require('child_process');const fs=require('fs');const path=require('path');
const files=fs.readdirSync(__dirname).filter(f=>f.endsWith('.test.js')).sort();let bad=0,total=0;
for(const f of files){const r=spawnSync(process.execPath,[path.join(__dirname,f)],{encoding:'utf8',timeout:120000});const out=r.stdout||'';const p=(out.match(/^PASS/gm)||[]).length,x=(out.match(/^FAIL/gm)||[]).length;total+=p+x;
console.log((x||r.status?'FAIL':'ok  ')+'  '+f.padEnd(34)+p+' passed'+(x?', '+x+' failed':''));if(x||r.status){bad++;console.log(out.split('\n').filter(l=>/^FAIL/.test(l)).join('\n')+(r.stderr?'\n'+r.stderr:''))}}
console.log('\n'+total+' checks across '+files.length+' suites: '+(bad?bad+' suite(s) failing':'all passing'));process.exitCode=bad?1:0;
