import {loadPyodide} from "pyodide"; const py=await loadPyodide(); const mb=()=>Math.round(py._module.HEAPU8.length/1048576);
console.log("vacío",mb(),"MB",py.runPython("import sys;sys.version")); console.log(py.runPython(`
r=[]
for m in ("sqlite3","ssl","socket","select","_decimal","ctypes"):
    try: __import__(m); r.append(m+" sí")
    except Exception as e: r.append(m+" "+repr(e))
"; ".join(r)`),mb())
