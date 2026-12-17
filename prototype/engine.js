// Runs inside a worker: a fake API shaped from the docs, then the generated code on top of it.
async function harness(SPEC,CASE,make){
const t0=Date.now(),log=[],add=(level,msg)=>{if(log.length<400)log.push({t_ms:Date.now()-t0,level,msg:String(msg).replace(/([A-Za-z0-9])[\w.+-]*@/g,'$1***@').replaceAll(TOKEN,'***').slice(0,220)})};
const TOKEN='sandbox-credential',copy=o=>JSON.parse(JSON.stringify(o??{}));
const get=(o,p)=>p?String(p).split('.').reduce((a,k)=>a==null?undefined:a[k],o):o;
const put=(o,p,v)=>{if(!p)return;const k=String(p).split('.');let a=o;k.slice(0,-1).forEach((x,i)=>{if(a[x]==null||typeof a[x]!=='object')a[x]=/^\d+$/.test(k[i+1])?[]:{};a=a[x]});a[k[k.length-1]]=v};
const F=['Asha','Ben','Chitra','Daniel','Esha','Farid','Grace','Harsh','Ines','Jacob'],L=['Rao','Miller','Iyer','Costa','Khan','Olsen','Mehta','Park','Silva','Reid'];
let N=0,ACTIVE=0,users=[],events=[];const U=SPEC.users,G=SPEC.usage,idNum=typeof get(U.sample,U.id)==='number',uid=i=>idNum?1000+i:'SBX'+String(i).padStart(4,'0');
const when=(sample,h)=>{const d=Date.now()-h*36e5;return typeof sample==='number'?(sample>1e12?d:Math.floor(d/1000)):new Date(d).toISOString()};
const fillUsers=size=>{N=Math.min(3000,Math.max(125,Math.floor(size*2.5)));ACTIVE=Math.floor(N*.72);users=Array.from({length:N},(_,i)=>{const o=copy(U.sample);put(o,U.id,uid(i));const f=F[i%10],l=L[(Math.floor(i/10)+i)%10];if(U.email)put(o,U.email,(f+'.'+l+i+'@example.com').toLowerCase());if(U.name)put(o,U.name,f+' '+l);if(U.lastActive)put(o,U.lastActive,i<ACTIVE?when(get(U.sample,U.lastActive),i*5):null);return o})};
const fillEvents=size=>{events=Array.from({length:Math.min(3000,Math.max(150,Math.floor(size*2.5)))},(_,k)=>{const o=copy(G.sample);put(o,G.userId,uid((k*7)%(ACTIVE||90)));put(o,G.time,when(get(G.sample,G.time),(k%170)*4));return o})};
let calls=0,waited=0,broke='';
const reply=(status,body,headers={})=>{const h=Object.fromEntries(Object.entries(headers).map(([a,b])=>[a.toLowerCase(),String(b)]));return{ok:status>=200&&status<300,status,statusText:'',url:'',redirected:false,headers:{get:n=>h[String(n).toLowerCase()]??null,has:n=>String(n).toLowerCase() in h,forEach:f=>Object.entries(h).forEach(([a,b])=>f(b,a))},json:async()=>copy(body),text:async()=>JSON.stringify(body)}};
const fail=(status,code)=>{const e=SPEC.errorBody;if(e&&e.okField){const b={};put(b,e.okField,false);if(e.errorField)put(b,e.errorField,code||'invalid_auth');return reply(200,b)}return reply(status,{error:code||'error'})};
const page=(S,q,url)=>{const P=S.paging||{style:'none'},st=P.style;const max=P.max||100;let size=Math.min(Number(P.sizeParam&&q.get(P.sizeParam))||P.default||Math.min(max,25),max);if(!(size>0))size=25;if(S===U){if(!users.length)fillUsers(st==='none'?50:size)}else if(!events.length)fillEvents(st==='none'?50:size);const rows=S===U?users:events;if(st==='none')size=rows.length;
let start=0;const raw=P.param?q.get(P.param):null,first=P.firstPage??1;if(st==='page')start=((raw==null?first:Number(raw))-first)*size;else if(st==='offset')start=Number(raw||0);else if(raw)start=Number(String(raw).replace(/\D/g,''))||0;
const loop=CASE==='loop'&&st!=='none';if(loop)start=0;const slice=rows.slice(start,start+size),more=loop||start+size<rows.length,next='c'+(loop?size:start+size);
let body=S.items?copy(S.envelope||{}):slice;if(S.items)put(body,S.items,slice);if(SPEC.errorBody?.okField)put(body,SPEC.errorBody.okField,true);const headers={};
const nextUrl=()=>{const u=new URL(url);u.searchParams.set(P.param||'cursor',st==='page'?String((loop?first:Number(raw||first))+1):next);return u.toString()};
if(st==='cursor'&&P.next)put(body,P.next,more?next:(P.end===''?'':null));if(st==='url'&&P.next)put(body,P.next,more?nextUrl():null);if(!more&&P.nullParent&&/\./.test(P.next||''))put(body,P.next.replace(/\.[^.]*$/,''),null);if(st==='link'&&more)headers.link='<'+nextUrl()+'>; rel="next"';
if(P.more)put(body,P.more,more);if(P.total)put(body,P.total,loop?1e6:rows.length);if(P.totalPages)put(body,P.totalPages,loop?1e4:Math.ceil(rows.length/size));return reply(200,body,headers)};
const clean=p=>p.replace(/\/+$/,'')||'/';
const api=async(input,init={})=>{calls++;if(calls>1200){broke=broke||'it never stopped calling the API';throw new Error('stopped by the sandbox')}
let url;try{url=new URL(typeof input==='string'?input:input.url??String(input))}catch{broke='it called an address that is not valid';throw new Error('bad address')}
const method=String(init.method||'GET').toUpperCase();if(method!=='GET'){broke='it tried to change data with '+method;add('error','Blocked: '+method+' '+url.pathname);throw new Error('blocked by the sandbox')}
if(url.protocol!=='https:'||url.hostname!==SPEC.host){broke='it called '+url.hostname+', which is not approved';add('error','Blocked: '+url.hostname+' is not approved');throw new Error('blocked by the sandbox')}
const S=clean(url.pathname)===clean(U.path)?U:G&&clean(url.pathname)===clean(G.path)?G:null;const say=s=>add('info','GET '+url.pathname+' returned '+s);
const hs=init.headers||{},hv=n=>{const f=typeof hs.get==='function'?hs.get(n):Object.entries(hs).find(([a])=>a.toLowerCase()===n.toLowerCase())?.[1];return f==null?'':String(f)};
const A=SPEC.auth,sent=A.in==='query'?url.searchParams.get(A.name)||'':hv(A.name);const good=A.scheme==='basic'?/^Basic \S+/.test(sent):sent===(A.prefix||'')+TOKEN;
if(CASE==='expired'||!good){say(SPEC.errorBody?.okField?'200 with an error':401);if(!good&&CASE!=='expired')broke=broke||'the login was sent in the wrong place or format';return fail(401,SPEC.errorBody?.authCode)}
if(!S){say(404);broke=broke||'it called '+url.pathname+', which the docs reading did not list';return reply(404,{error:'not_found'})}
if(CASE==='rate'&&calls===((U.paging?.style||'none')==='none'?1:2)){say(429);return reply(429,{error:'rate_limited'},SPEC.waitHeader?{[SPEC.waitHeader]:30}:{})}
say(200);return page(S,url.searchParams,url.toString())};
const c=make({fetch:api,getCredential:async()=>TOKEN,log:(a,b)=>b===undefined?add('info',a):add(/warn|error/.test(a)?a:'info',typeof b==='string'?b:JSON.stringify(b)),sleep:async s=>{waited+=Number(s)||0}});
let list=null,use=null,err=null;
try{if(!c||typeof c.fetchUsers!=='function')throw new Error('the code has no fetchUsers');list=await c.fetchUsers();add('done',list.length+' users read');
if(CASE==='all'){use=await c.fetchUsage(new Date(Date.now()-30*864e5).toISOString());use=(use||[]).filter(u=>u&&(u.actions>0||u.lastActive));add('done','Usage ready: '+use.length+' of '+list.length+' people active in 30 days')}}catch(e){err=e;add(CASE==='expired'||CASE==='loop'?'warn':'error',e?.customerMessage||e?.message||String(e))}
const said=!!(err&&err.customerMessage),uniq=new Set((list||[]).map(u=>String(u.id))).size,expect=G?new Set(events.map(e=>String(get(e,G.userId)))).size:U.lastActive?ACTIVE:0,bad=(list||[]).find(u=>u.id==null||(U.email&&!/@/.test(u.email||'')));let why='';
if(broke&&CASE!=='loop')why=broke;else if(CASE==='all')why=err?'it stopped with: '+(err.message||err):uniq!==N?`it read ${uniq} of ${N} users`:bad?'some users came back without an id or email':use.length!==expect?`it found ${use.length} active people, expected ${expect}`:'';
else if(CASE==='rate')why=err?'it gave up after one slow-down: '+(err.message||err):uniq!==N?`it read ${uniq} of ${N} users after the slow-down`:SPEC.waitHeader?(waited<30?'it did not wait as long as the API asked':''):waited<=0?'it retried without waiting':'';
else if(CASE==='expired')why=!err?'it ignored the rejected login':!said?'the error has no plain message for the customer':calls>3?'it kept retrying a rejected login':'';
else if(CASE==='loop'){const st=U.paging?.style||'none';why=st==='none'?'':broke?broke:!err?'it accepted endless pages':!said?'the error has no plain message for the customer':''}
const map=new Map((use||[]).map(u=>[String(u.userId),u]));
return{ok:!why,why,log,calls,waited,count:uniq,active:use?use.length:null,message:err?.customerMessage||'',roles:(list||[]).filter(u=>/admin|owner/i.test(u.role||'')).length,sample:(list||[]).slice(0,120).filter((_,i)=>i%20===0).map(u=>{const m=map.get(String(u.id));return{name:String(u.name||''),email:String(u.email||''),role:String(u.role||'user'),actions:m?m.actions??'':0,last_active:m?String(m.lastActive||'').slice(0,10):''}})};
}
function runCase(spec,code,name){return new Promise(done=>{const names=['fetch','XMLHttpRequest','WebSocket','EventSource','importScripts','self','globalThis','postMessage','indexedDB','caches','navigator','location','Worker'];
const src=harness.toString()+`\nconst post=self.postMessage.bind(self);(async()=>{try{const make=(function(${names.join(',')}){"use strict";\n${code}\n;return createConnector})();post(await harness(${JSON.stringify(spec)},${JSON.stringify(name)},make))}catch(e){post({ok:false,why:'the code did not start: '+(e&&e.message||e),log:[],calls:0,waited:0,count:0})}})()`;
let w,url,t;const end=r=>{clearTimeout(t);w&&w.terminate();url&&URL.revokeObjectURL(url);done(r)};
try{url=URL.createObjectURL(new Blob([src],{type:'text/javascript'}));w=new Worker(url);t=setTimeout(()=>end({ok:false,why:'it ran for too long and was stopped',log:[],calls:0,waited:0,count:0}),8000);w.onmessage=e=>end(e.data);w.onerror=e=>{e.preventDefault?.();end({ok:false,why:'the code did not start: '+(e.message||'syntax error'),log:[],calls:0,waited:0,count:0})}}catch(e){end({ok:false,why:'this browser blocked the sandbox',log:[],calls:0,waited:0,count:0})}})}
// Fixed rules, no AI: read the code before anything runs it.
function scanCode(code,host){const out=[];code.split('\n').forEach((line,i)=>{const add=(k,w)=>out.push([i+1,k,String(w).slice(0,60)]);let m;const bare=line.replace(/^\s*(\/\/|\*).*$/,'');
for(m of bare.matchAll(/(?<![\w.$])(eval|Function|importScripts|require|XMLHttpRequest|WebSocket|EventSource|Worker|globalThis|window|document|self|postMessage|localStorage)(?![\w$"'])/g))add('not allowed in a connector',m[1]);
if(/(?<![\w.$])import\s*[({*\w"']/.test(bare))add('not allowed in a connector','import');if(/constructor\s*(\[|\.constructor)|\[\s*["']constructor/.test(bare))add('not allowed in a connector','constructor');
for(m of bare.matchAll(/["'`](POST|PUT|PATCH|DELETE)["'`]/gi))add('tries to change data',m[1]);
for(m of line.matchAll(/\b(?:https?|wss?):\/\/([A-Za-z0-9.-]+)/g))if(m[1].toLowerCase()!==host.toLowerCase())add('address not approved',m[1]);if(/https?:\/\/\$\{/.test(bare))add('address is built at run time','https://${...}');
if(m=bare.match(/(eyJ[\w-]{20,}|sk-[\w-]{16,}|xox[bp]-[\w-]{10,}|Bearer [\w.-]{20,})/))add('secret written in the code',m[1].slice(0,6)+'…')});return out}
