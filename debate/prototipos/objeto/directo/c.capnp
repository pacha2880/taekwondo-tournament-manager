using Workerd = import "/workerd/workerd.capnp";
const config :Workerd.Config = (
  services = [ (name="main", worker = .elTorneo), (name="disco", disk=(path="/tmp/c-3/estado-directo", writable=true)), (name="internet", network=(allow=["public","private","local"])) ],
  sockets = [ (name="http", address="127.0.0.1:9390", http=(), service="main") ]
);
const elTorneo :Workerd.Worker = (
  modules = [ (name="index.js", esModule=embed "index.js") ],
  compatibilityDate = "2026-12-16",
  durableObjectNamespaces = [ (className="Torneo", uniqueKey="torneo", enableSql=true), (className="Indice", uniqueKey="indice", enableSql=true) ],
  durableObjectStorage = (localDisk="disco"),
  bindings = [ (name="TORNEOS", durableObjectNamespace="Torneo"), (name="INDICE", durableObjectNamespace="Indice"), (name="CLAVE", text="medida-local-solo-para-la-prueba-0123456789"), (name="ESPEJO", fromEnvironment="ESPEJO") ]
);
