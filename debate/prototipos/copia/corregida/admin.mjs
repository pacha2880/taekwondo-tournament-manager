import http from "node:http";
const [,, base, tok, cada, seg, torneo, modo="hoy"] = process.argv;
const agent = new http.Agent({ keepAlive: true, maxSockets: 2000 });
const get = (p) => new Promise((ok, mal) => { const r = http.get(base + p, { agent, timeout: 60000, headers:{authorization:"Bearer "+tok} }, (res) => { const t=[]; res.on("data",d=>t.push(d)); res.on("end",()=> res.statusCode===200?ok(Buffer.concat(t)):mal(new Error("http "+res.statusCode))); }); r.on("timeout",()=>r.destroy(new Error("tiempo"))); r.on("error",mal); });
const T=`/api/v1/tournaments/${torneo}`;
// el mismo orden que admin/(panel)/torneos/[id]/page.tsx
const hoy=async()=>{ await Promise.all([get(T),get(`/api/v1/registrations?tournament_id=${torneo}`)]); const cs=JSON.parse(await get(`/api/v1/categories?tournament_id=${torneo}&has_registrants=true`)); await Promise.all(cs.filter(c=>c.has_bracket).map(c=>get(`/api/v1/categories/${c.id}/bracket`))); await Promise.all([get(T+"/exhibition-brackets"),get(T+"/exhibition-candidates")]); };
const resumen=async()=>{ await Promise.all([get(T),get(`/api/v1/registrations?tournament_id=${torneo}`)]); await Promise.all([get(`/api/v1/categories?tournament_id=${torneo}&has_registrants=true`),get(T+"/progress"),get(T+"/exhibition-brackets"),get(T+"/exhibition-candidates")]); };
const f=modo==="hoy"?hoy:resumen; const t=[],fallas={}; console.log("lista");
const fin=Date.now()+seg*1000; let viv=0;
while(Date.now()<fin){ const a=performance.now(); viv++; f().then(()=>t.push(Math.round(performance.now()-a)),e=>{fallas[e.message]=(fallas[e.message]||0)+1}).finally(()=>viv--); await new Promise(r=>setTimeout(r,cada*1000)); }
t.sort((a,b)=>a-b); console.log(JSON.stringify({cargas:t.length,sin_terminar:viv,fallas,p50:t[t.length>>1],max:t.at(-1)})); process.exit(0);
