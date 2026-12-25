import http from "node:http"; import {readFileSync} from "node:fs";
const [,,modo,ritmo,token,pid]=process.argv; const S=10; const agent=new http.Agent({keepAlive:true,maxSockets:200});
const pide=(m,p,b)=>new Promise((ok,no)=>{const t=performance.now();const r=http.request({host:"127.0.0.1",port:9555,path:"/objeto"+p,method:m,agent,headers:{authorization:"Bearer "+token,"content-type":"application/json"}},s=>{let x="";s.on("data",d=>x+=d);s.on("end",()=>ok({s:s.statusCode,ms:performance.now()-t,x}))});r.on("error",no);r.end(b&&JSON.stringify(b))});
const cats=JSON.parse((await pide("GET","/categories?tournament_id=5&has_registrants=true")).x).filter(c=>c.has_bracket).map(c=>c.id);
const todo=[];for(const c of cats)for(const m of JSON.parse((await pide("GET",`/categories/${c}/bracket`)).x).matches)if(m.status=="pending"&&m.athlete_red_id&&m.athlete_blue_id)for(let r=m.round_scores.length+1;r<3;r++)todo.push([m.id,r]);
const cpu=()=>{const f=readFileSync(`/proc/${pid}/stat`,"utf8").split(") ").pop().split(" ");return(+f[11]+ +f[12])*10}; const c0=cpu();
const g=[],pg=[],err={};let n=0;const all=[];const t0=performance.now();
const pagina=async()=>{const t=performance.now();const ps=modo=="hoy"?[...cats.map(c=>`/categories/${c}/bracket`),"/categories?tournament_id=5&has_registrants=true","/categories?tournament_id=5"]:["/categories?tournament_id=5&has_registrants=true"];const rs=await Promise.all(ps.map(p=>pide("GET",p)));n+=ps.length;for(const r of rs)if(r.s>299)err[r.s]=(err[r.s]||0)+1;pg.push(performance.now()-t)};
await Promise.all([(async()=>{for(let i=0;i<ritmo*S;i++){const w=t0+i*1000/ritmo-performance.now();if(w>0)await new Promise(r=>setTimeout(r,w));all.push(pagina())}})(),
 (async()=>{for(let i=0;i<4*S&&i<todo.length;i++){const w=t0+i*250-performance.now();if(w>0)await new Promise(r=>setTimeout(r,w));all.push(pide("POST",`/matches/${todo[i][0]}/rounds`,{round_number:todo[i][1],red_points:7,blue_points:2}).then(r=>{if(r.s!=201)err[r.s]=(err[r.s]||0)+1;g.push(r.ms)}))}})()]);
await Promise.all(all);const T=(performance.now()-t0)/1000;const q=(a,p)=>a.sort((x,y)=>x-y)[Math.floor(a.length*p)]?.toFixed(1);
console.log(`${modo} ${ritmo} páginas/s: ${(n/T).toFixed(0)} lecturas/s, guardar p50 ${q(g,.5)} p95 ${q(g,.95)} ms (n=${g.length}), página p50 ${q(pg,.5)} p95 ${q(pg,.95)}, CPU ${((cpu()-c0)/T/10).toFixed(0)} %, errores`,err); process.exit()
