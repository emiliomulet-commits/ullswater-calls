// licitacionesdeobra.ullswaterinvestments.com: same site as tenders., opening on the works tenders section.
// Only "/" runs this script (run_worker_first); every other path is served straight from the static assets.
const OBRAS_HOSTS = new Set(["licitacionesdeobra.ullswaterinvestments.com", "www.licitacionesdeobra.ullswaterinvestments.com"]);

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (OBRAS_HOSTS.has(url.hostname) && url.pathname === "/") {
      return Response.redirect(`https://${url.hostname}/es/espana/obras/`, 302);
    }
    return env.ASSETS.fetch(request);
  },
};
