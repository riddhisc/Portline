const fs=require('fs');const path=require('path');const html=fs.readFileSync(path.join(__dirname,'..','index.html'),'utf8');
const sc=[...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(x=>x[1]);const ship=sc.find(x=>x.includes('MESSY=')),dc=sc.find(x=>x.includes('FIELDS='));
const els={};const el=id=>els[id]||(els[id]={id,innerHTML:'',contains:()=>true});const store={};
global.localStorage={getItem:k=>store[k]||null,setItem:(k,v)=>{store[k]=v}};global.document={getElementById:el,addEventListener(){}};global.window=global;global.location={hash:''};
global.PL={trucks:()=>[]};new Function(ship)();new Function(dc)();const T=PLdc._T;let ok=true;const chk=(n,c)=>{console.log(c?'PASS':'FAIL',n);if(!c)ok=false};
const N=40000,lines=['Shipment ID,Customer,Direction,Port,Goods,HS Code,Vehicle,Delivery Date,Status'];
for(let i=0;i<N;i++)lines.push(`S${i},Cust ${i%50},${i%2?'import':'export'},JNPT,Goods ${i},${100000+i},box,${(i%28)+1}/12/2026,ordered`);
let t=Date.now();T.load(PLs.parse(lines.join('\n')));T.validate();const ms=Date.now()-t;
chk('40,000 rows parsed and validated in under 5 seconds ('+ms+' ms)',ms<5000&&T.S.res.items.length==N);
chk('all rows classified',Object.values(T.S.res.c).reduce((a,b)=>a+b,0)==N);
try{T.load(PLs.parse(lines.concat(lines.slice(1,12000)).join('\n')));chk('over 50,000 rows is rejected',false)}catch(e){chk('over 50,000 rows is rejected',/50,000/.test(e))}
console.log(ok?'ALL PASS':'SOME FAIL');process.exitCode=ok?0:1;
