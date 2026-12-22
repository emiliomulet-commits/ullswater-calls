// ullswater-videos: serves the 3-minute call videos of the Cascade Funding Intelligence Board from a private R2 bucket.
// Read only. GET /<slug>.mp4, /<slug>.jpg (poster) or /<slug>.vtt (subtitles); supports byte ranges, which Safari needs to play video.
const TYPES = { mp4: 'video/mp4', jpg: 'image/jpeg', vtt: 'text/vtt; charset=utf-8' };
export default {
  async fetch(request, env) {
    const cors = { 'Access-Control-Allow-Origin': '*', 'X-Content-Type-Options': 'nosniff' };
    if (request.method !== 'GET' && request.method !== 'HEAD') return new Response('Method not allowed', { status: 405, headers: { ...cors, Allow: 'GET, HEAD' } });
    const path = new URL(request.url).pathname;
    if (path === '/') return new Response('ullswater-videos', { headers: cors });
    const m = path.match(/^\/([a-z0-9-]{1,60})\.(mp4|jpg|vtt)$/);
    if (!m) return new Response('Not found', { status: 404, headers: cors });
    const key = m[1] + '.' + m[2];
    const range = request.headers.has('range');
    let o;
    try {
      o = request.method === 'HEAD' ? await env.VIDEOS.head(key) : await env.VIDEOS.get(key, { range: range ? request.headers : undefined, onlyIf: range ? undefined : request.headers });
    } catch { return new Response('Range not satisfiable', { status: 416, headers: cors }); }
    if (!o) return new Response('Not found', { status: 404, headers: cors });
    const h = new Headers({ ...cors, 'Content-Type': TYPES[m[2]], 'Accept-Ranges': 'bytes', 'Cache-Control': 'public, max-age=3600', ETag: o.httpEtag });
    if (request.method === 'HEAD') { h.set('Content-Length', o.size); return new Response(null, { headers: h }); }
    if (!o.body) return new Response(null, { status: 304, headers: h });
    if (range && o.range) {
      const start = o.range.offset ?? (o.range.suffix ? Math.max(0, o.size - o.range.suffix) : 0), len = o.range.length ?? o.size - start;
      h.set('Content-Range', `bytes ${start}-${start + len - 1}/${o.size}`); h.set('Content-Length', len);
      return new Response(o.body, { status: 206, headers: h });
    }
    h.set('Content-Length', o.size);
    return new Response(o.body, { headers: h });
  }
};
