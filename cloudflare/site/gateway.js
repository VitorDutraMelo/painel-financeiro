// Encaminha /api ao servidor em Python. Não guarda nem registra dados.
const MAX_BODY = 2 * 1024 * 1024;

const refuse = (status, code, message) =>
  Response.json({ detail: { code, message } }, { status, headers: { "Cache-Control": "no-store" } });

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const local = url.hostname === "localhost" || url.hostname === "127.0.0.1";
    if (url.protocol === "http:" && !local) {
      url.protocol = "https:";
      return Response.redirect(url, 308);
    }
    if (!url.pathname.startsWith("/api/")) return env.ASSETS.fetch(request);

    const length = request.headers.get("content-length");
    if (request.body && length === null) return refuse(411, "length_required", "Tamanho da requisição não informado.");
    if (Number(length) > MAX_BODY) return refuse(413, "too_large", "Requisição grande demais.");

    const headers = new Headers(request.headers);
    // A borda da Cloudflare define este endereço; o que o visitante enviar é descartado.
    headers.set("x-forwarded-for", request.headers.get("cf-connecting-ip") ?? "?");
    const panel = env.PAINEL.get(env.PAINEL.idFromName("painel"), { locationHint: "sam" });
    try {
      return await panel.fetch(new Request(request, { headers }));
    } catch (error) {
      console.error("api", error?.name, error?.overloaded === true);
      return refuse(503, "unavailable", "O servidor está ocupado. Tente de novo em instantes.");
    }
  },
};
