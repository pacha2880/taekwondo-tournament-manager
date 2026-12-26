import { argon2id, argon2Verify, setWASMModules } from "argon2-wasm-edge";
import argon2WASM from "argon2-wasm-edge/wasm/argon2.wasm";
import blake2bWASM from "argon2-wasm-edge/wasm/blake2b.wasm";
import { scryptSync } from "node:crypto";
setWASMModules({ argon2WASM, blake2bWASM } as any);
export default { async fetch(request: Request) {
  const { hash, password, mode } = await request.json() as any;
  if (mode === "scrypt") { scryptSync(password, "sal-de-prueba-16", 32, { N: 16384, r: 8, p: 5, maxmem: 64 * 1024 * 1024 }); return Response.json({ ok: true }); }
  return Response.json({ ok: await argon2Verify({ hash, password }).catch((e: any) => String(e)) });
} };
