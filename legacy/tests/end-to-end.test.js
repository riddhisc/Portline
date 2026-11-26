// Boots every script of the page together, then runs one realistic workflow across all modules.
const fs=require('fs');const path=require('path');const html=fs.readFileSync(path.join(__dirname,'..','index.html'),'utf8');
const scripts=[...html.matchAll(/<script(?![^>]*src=)>([\s\S]*?)<\/script>/g)].map(x=>x[1]);
const ctx=new Proxy({},{get:(t,k)=>k in t?t[k]:(()=>({addColorStop(){}})),set:(t,k,v)=>{t[k]=v;return true}});
const els={};const mk=id=>({id,value:'',innerHTML:'',textContent:'',hidden:true,className:'',style:{},dataset:{},classList:{contains:()=>false,add(){},remove(){}},contains:()=>true,querySelector:()=>mk('q'),querySelectorAll:()=>[],setAttribute(){},removeAttribute(){},appendChild(){},insertBefore(){},remove(){},focus(){},addEventListener(){},getContext:()=>ctx,getBoundingClientRect:()=>({width:1300,height:760,left:0,top:0}),offsetTop:20,offsetHeight:60});
const el=id=>els[id]||(els[id]=mk(id));const store={};
Object.assign(global,{window:global,localStorage:{getItem:k=>store[k]||null,setItem:(k,v)=>{store[k]=v}},location:{hash:''},matchMedia:()=>({matches:false}),devicePixelRatio:1,addEventListener(){},requestAnimationFrame(){},performance:{now:()=>0},MutationObserver:class{observe(){}},ResizeObserver:class{observe(){}},scrollTo(){},
document:{getElementById:el,createElement:()=>mk('c'),addEventListener(){},querySelector:()=>mk('q'),querySelectorAll:()=>[],body:{appendChild(){}},documentElement:{getAttribute:()=>'dark',setAttribute(){}},activeElement:null,contains:()=>true}});
let ok=true;const chk=(n,c)=>{console.log(c?'PASS':'FAIL',n);if(!c)ok=false};
(async()=>{let err=null;try{scripts.forEach(s=>new Function(s)())}catch(e){err=e}
chk('all '+scripts.length+' page scripts boot together without errors'+(err?' ('+err.message+')':''),!err);
await new Promise(r=>setTimeout(r,30));
for(const k of ['PLs','PL','PLdc','PLdash','PLdocs','PLship'])chk('module available: '+k,!!global[k]);
// docs storage (in-memory) + import
const mem={rows:{},all:async()=>Object.values(mem.rows),put:async d=>{mem.rows[d.id]=d},del:async id=>{delete mem.rows[id]}};PLdocs._T.setStore(mem);
const T=PLdc._T,before=PLs.rows().length;T.load(PLs.parse(PLs.MESSY));T.validate();T.doImport();
chk('1. messy CSV imported, nothing lost',PLs.rows().length>before&&PLs.rows().length==before+T.S.done.added);
const m=PLdash._T.metrics();chk('2. dashboard counts include imported rows',m.total==PLs.rows().length);
const ship=PLs.rows().find(r=>r.status!='Delivered'&&!r.truckId&&r.ref.startsWith('IMP-5'));ship.status='Documentation';
const truck=PL.trucks().find(t=>t.status=='Available'&&!t.assign);
let r=PL.assign(ship.ref,truck.id);chk('3. truck assigned to imported shipment',r.ok&&ship.truckId==truck.id);
r=PL.assign(ship.ref,truck.id);chk('4. double assignment blocked',!r.ok);
chk('5. missing documents flagged for Documentation stage',PLdocs.missing(ship).length==3);
for(const k of ['Commercial invoice','Packing list','Bill of lading']){r=await PLdocs._T.addDoc(ship.ref,k,new File(['%PDF-1.4 '+k],k+'.pdf'))}
chk('6. documents uploaded, none missing',PLdocs.missing(ship).length==0);
PLs._D.detail(ship.ref);els['d-st']=Object.assign(mk('d-st'),{value:'Delivered'});PLs._D.setStatus();
chk('7. delivery frees the truck',truck.status=='Available'&&!truck.assign&&!ship.truckId);
chk('8. history shows import, assignment, documents and delivery',['Document added','Vehicle assigned','Vehicle released','Status:'].every(w=>ship.history.some(h=>h.e.includes(w))));
chk('9. dashboard reflects the new delivered shipment',PLdash._T.metrics().delivered>=m.delivered+1);
const csv=T.csv([['Shipment ID'],[ship.ref]]);chk('10. export produces a CSV',csv.includes(ship.ref));
console.log(ok?'ALL PASS':'SOME FAIL');process.exit(ok?0:1)})();
