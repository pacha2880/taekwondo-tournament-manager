using Workerd = import "/workerd/workerd.capnp";
const config :Workerd.Config = (
  services = [ (name="main", worker = .f), (name="disco", disk=(path="/tmp/r-4/out/estado", writable=true)) ],
  sockets = [ (name="http", address="127.0.0.1:9555", http=(), service="main") ]
);
const f :Workerd.Worker = (
  modules = [ (name="index.js", esModule=embed "index.js"), (name="f67b319a1b7a2736ef5bdf9cdb096e8f256f35cc-index_bg.wasm", wasm=embed "f67b319a1b7a2736ef5bdf9cdb096e8f256f35cc-index_bg.wasm") ],
  compatibilityDate = "2026-12-16",
  durableObjectNamespaces = [ (className="Federacion", uniqueKey="federacion", enableSql=true) ],
  durableObjectStorage = (localDisk="disco"),
  bindings = [ (name="FEDERACION", durableObjectNamespace="Federacion"), (name="CLAVE", text="medida-local-solo-para-la-prueba-0123456789") ]
);
