const { getDefaultConfig } = require('expo/metro-config');
const http = require('node:http');
const config = getDefaultConfig(__dirname);

// Local development proxy only. Production/native clients use EXPO_PUBLIC_API_URL.
config.server.enhanceMiddleware = (metro) => (req, res, next) => {
  if (!req.url?.startsWith('/api/v1/')) return metro(req, res, next);
  if (req.headers.origin) {
    let sameLocalOrigin = false;
    try {
      const origin = new URL(req.headers.origin);
      sameLocalOrigin = ['http:', 'https:'].includes(origin.protocol)
        && ['127.0.0.1', 'localhost'].includes(origin.hostname)
        && origin.host === req.headers.host;
    } catch { /* Invalid origins never reach the analysis backend. */ }
    if (!sameLocalOrigin) {
      res.writeHead(403, { 'content-type': 'application/json', 'cache-control': 'no-store' });
      res.end(JSON.stringify({ error: { code: 'ORIGIN_NOT_ALLOWED', message_vi: 'Nguồn truy cập không hợp lệ.' } }));
      return;
    }
  }
  const upstream = http.request({
    hostname: '127.0.0.1', port: 8000, path: req.url, method: req.method,
    headers: { ...req.headers, host: '127.0.0.1:8000', origin: 'http://127.0.0.1:5173' },
    timeout: 70000,
  }, (response) => {
    res.writeHead(response.statusCode || 502, { ...response.headers, 'cache-control': 'no-store' });
    response.pipe(res);
  });
  upstream.on('timeout', () => upstream.destroy());
  upstream.on('error', () => {
    if (!res.headersSent) res.writeHead(503, { 'content-type': 'application/json', 'cache-control': 'no-store' });
    res.end(JSON.stringify({ error: { code: 'BACKEND_UNAVAILABLE', message_vi: 'Chưa kết nối được dịch vụ.' } }));
  });
  req.on('aborted', () => upstream.destroy());
  res.on('close', () => { if (!res.writableEnded) upstream.destroy(); });
  req.pipe(upstream);
};
module.exports = config;
