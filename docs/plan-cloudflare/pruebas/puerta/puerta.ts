import app from "./index";

const PORTED = [["POST", /^\/api\/v1\/matches\/[^/]+\/rounds$/]] as const;

export default {
  async fetch(request: Request, env: any, context: any): Promise<Response> {
    const url = new URL(request.url);
    const ported = PORTED.some(([method, path]) => method === request.method && path.test(url.pathname));
    const testNow = request.headers.get("x-test-now");
    (globalThis as any).testNow = testNow;
    if (ported) {
      const response = await app.fetch(request, env, context);
      response.headers.set("x-atendio", "ts");
      return response;
    }
    return fetch(new Request(env.ORIGIN + url.pathname + url.search, request), { redirect: "manual" });
  },
};
