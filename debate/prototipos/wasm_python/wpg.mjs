import {loadPyodide} from "pyodide"; import fs from "node:fs";
const t=performance.now(); const py=await loadPyodide({env:{HOME:'/home/pyodide',ARG:process.env.ARG??'19',PGP:process.env.PGP??'6001'}}); const wasm=()=>Math.round(py._module.HEAPU8.length/1048576);
const js=()=>{global.gc?.();const m=process.memoryUsage();return Math.round((m.heapUsed)/1048576)+" JS, "+Math.round((m.external)/1048576)+" externa"};
globalThis.CPUT=()=>{const c=process.cpuUsage();return (c.user+c.system)/1e6};
globalThis.MB=(s)=>console.log(`[memoria] ${s}: WebAssembly ${wasm()} MB, ${js()}, RSS ${Math.round(process.memoryUsage().rss/1048576)}`);
MB("vacío"); 
for (const [d,s] of [["/site","/tmp/p-4r/site"],["/repo","/tmp/p-4/repo-w2"]]) {py.FS.mkdirTree(d); py.FS.mount(py._module.NODEFS??py.FS.filesystems.NODEFS,{root:s},d)}
py.FS.mkdirTree("/x"); for (const f of ["app.py","pg.py"]) py.FS.writeFile("/x/"+f,fs.readFileSync(f)); await py.useNodeSockFS();
py.runPython("import sys; sys.dont_write_bytecode=True; sys.path[:0]=['/site','/repo']; from js import MB, CPUT");
await py.runPythonAsync("exec(open(\"/x/pg.py\").read())\nawait todo()\nawait contrasena()");
