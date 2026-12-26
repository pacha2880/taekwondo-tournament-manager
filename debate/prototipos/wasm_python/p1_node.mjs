import { loadPyodide } from "pyodide"; import fs from "fs";
const mb=()=> (py._module.HEAP8.length/2**20).toFixed(0)+" MB de memoria lineal"; const py=await loadPyodide();
for (const [d,r] of [["/site","/tmp/r-4r/pyo/site"],["/repo","/tmp/p-4/repo-w2"]]) { py.FS.mkdirTree(d); py.FS.mount(py.FS.filesystems.NODEFS,{root:r},d); }
py.FS.writeFile("/t.db",fs.readFileSync("/tmp/r-4r/pyo/t.db"));
py.runPython('REPO,SITE,DB="/repo","/site","/t.db"'); await py.runPythonAsync(fs.readFileSync("/tmp/r-4r/pyo/prueba.py","utf8")); console.log("tras importar",mb());
console.log(await py.runPythonAsync("await main()")); console.log("al final",mb());
