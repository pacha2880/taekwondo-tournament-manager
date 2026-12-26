import {loadPyodide} from "pyodide"; import fs from "node:fs";
const [k,n]=process.argv.slice(2).map(Number); const py=await loadPyodide();
for (const [d,s] of [["/site","/tmp/p-4r/site"],["/site2","/tmp/p-4r/site2"],["/repo","/tmp/p-4/repo-w2"]]) {py.FS.mkdirTree(d); py.FS.mount(py.FS.filesystems.NODEFS,{root:s},d)}
const t0=Date.now();
py.runPython("import sys; sys.dont_write_bytecode=True; sys.path[:0]=['/repo','/site','/site2']");
const all=fs.readdirSync("/tmp/p-4/repo-w2/tests",{recursive:true}).filter(f=>f.includes("/")&&/test_[^/]*\.py$/.test(f)).sort(); const mine=all.filter((_,i)=>i%n==k).map(f=>"tests/"+f);
globalThis.MINE=JSON.stringify(mine);
await py.runPythonAsync(fs.readFileSync("shim.py","utf8")+`
import json
from js import MINE
rc=pytest.main(["-q","-W","ignore","--tb=line","-p","no:cacheprovider","-p","no:faulthandler",*json.loads(MINE)])
print("salida",int(rc))`);
console.log("archivos",mine.length,"WebAssembly",Math.round(py._module.HEAPU8.length/1048576),"MB,",Math.round((Date.now()-t0)/1000),"s");
