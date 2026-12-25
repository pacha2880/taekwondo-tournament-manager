import http from "node:http";
const [,,base,n]=process.argv; const agent=new http.Agent({maxSockets:5000}); let vivas=0,t0=0,primera=true;
const abrir=()=>{const r=http.get(base+"/api/v1/tournaments/5/live/stream",{agent},res=>{let v=false;const cae=()=>{if(v){v=false;vivas--;if(!t0)t0=Date.now();}setTimeout(abrir,100+Math.random()*900)};let h=false;const una=()=>{if(!h){h=true;cae()}};
 res.on("data",()=>{if(!v){v=true;if(++vivas==+n){console.log(primera?"lista":`500 pantallas otra vez con la foto a los ${Date.now()-t0} ms (espera propia al azar de 100 a 1000 ms)`);primera=false;t0=0;}}});res.on("end",una);res.on("error",una);res.on("close",una);});r.on("error",()=>setTimeout(abrir,300));};
for(let i=0;i<+n;i++)abrir();
