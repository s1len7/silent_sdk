// silent-inbox wrapping proxy.
// Browser sees only silent-inbox.s1lentium.workers.dev; the real NAS origin
// stays in the ORIGIN_URL secret and never appears in this repository.
// Telemetry: none. Ads: none.
export default {
  async fetch(request, env) {
    if (!env.ORIGIN_URL) {
      return new Response('origin not configured', { status: 500 });
    }
    const origin = new URL(env.ORIGIN_URL);
    const url = new URL(request.url);
    url.protocol = origin.protocol;
    url.hostname = origin.hostname;
    url.port = origin.port;

    const headers = new Headers(request.headers);
    headers.delete('host');
    // Keep the original client address for the origin rate limits.
    const clientIp = request.headers.get('cf-connecting-ip');
    if (clientIp) headers.set('x-forwarded-for', clientIp);

    const init = { method: request.method, headers, redirect: 'manual' };
    if (request.method !== 'GET' && request.method !== 'HEAD') {
      init.body = request.body;
    }
    const response = await fetch(url.toString(), init);

    // Rewrite redirects back to the public wrapping host so the browser
    // address never changes to the origin.
    const outHeaders = new Headers(response.headers);
    const location = outHeaders.get('location');
    if (location) {
      const target = new URL(location, url);
      if (target.hostname === origin.hostname) {
        target.protocol = 'https:';
        target.hostname = new URL(request.url).hostname;
        target.port = '';
        outHeaders.set('location', target.toString());
      }
    }
    return new Response(response.body, {
      status: response.status,
      statusText: response.statusText,
      headers: outHeaders,
    });
  },
};
