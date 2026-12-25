import http from "node:http";
const [,,base,n,seg]=process.argv; const agent=new http.Agent({maxSockets:5000}); let listas=0,tramas=[],caidas=0;
for(let i=0;i<+n;i++){ http.get(base+"/api/v1/tournaments/5/live/stream",{agent},r=>{let primera=true,b="";r.setEncoding("utf8");r.on("data",d=>{b+=d;let k;while((k=b.indexOf("\n\n"))>=0){const e=b.slice(0,k);b=b.slice(k+2);if(e.includes("data:")){if(primera){primera=false;if(++listas==+n)console.log("lista");}else tramas.push(Date.now());}}});r.on("end",()=>caidas++);r.on("error",()=>caidas++);}).on("error",()=>caidas++); }
setTimeout(()=>{ tramas.sort((a,b)=>a-b); const g=[];for(const t of tramas){const u=g.at(-1);if(u&&t-u.f<120){u.f=t;u.n++}else g.push({i:t,f:t,n:1})} const d=g.map(x=>x.f-x.i).sort((a,b)=>a-b);
console.log(JSON.stringify({listas,caidas,tramas:tramas.length,por_pantalla:+(tramas.length/n).toFixed(1),reparto_p50_ms:d[d.length>>1],reparto_p95_ms:d[Math.floor(d.length*.95)]}));process.exit(0)},+seg*1000+500);
