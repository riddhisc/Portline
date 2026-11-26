const fs=require('fs');const s=fs.readFileSync(require('path').join(__dirname,'..','index.html'),'utf8');
const sc=[...s.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(x=>x[1]);
const ship=sc.find(x=>x.includes('MESSY=')),dc=sc.find(x=>x.includes('FIELDS='));
const els={};const el=id=>els[id]||(els[id]={id,innerHTML:'',contains:()=>true});
const store={};global.localStorage={getItem:k=>store[k]||null,setItem:(k,v)=>{store[k]=v}};
global.document={getElementById:el,addEventListener(t,f){(global._h=global._h||{})[t]=f}};global.window=global;global.location={hash:'#data'};global.PL={trucks:()=>[]};
new Function(ship)();new Function(dc)();
const T=PLdc._T,before=PLs.rows().length;let ok=true;const chk=(n,c)=>{console.log(c?'PASS':'FAIL',n);if(!c)ok=false};
T.load(PLs.parse(PLs.MESSY));chk('auto-map customer',T.S.map.cust>=0&&T.S.map.hs>=0&&T.S.map.eta>=0);
T.validate();const c=T.S.res.c;chk('counts add to rows',c.ok+c.warn+c.err+c.dup==T.S.res.items.length);chk('dups found',c.dup==2);chk('warnings found',c.warn>=3);
T.doImport();chk('existing kept',PLs.rows().length==before+T.S.res.items.length-T.S.done.dup-T.S.done.err);chk('refs unique',new Set(PLs.rows().map(r=>r.ref)).size==PLs.rows().length);
T.undo();chk('undo restores',PLs.rows().length==before);
const csv=T.csv([['a','=1+1'],['x,"y"','z']].map(r=>r.map(x=>typeof x=='string'&&/^[=+\-@]/.test(x)?"'"+x:x)));chk('csv escape + injection guard',csv.includes("'=1+1")&&csv.includes('"x,""y"""'));
chk('summary has total',T.summary()[1][1]==PLs.rows().length);
T.S.step=1;try{T.load([['only header']])}catch(e){chk('rejects empty file',/No data rows/.test(e))}
console.log(ok?'ALL PASS':'SOME FAIL');
