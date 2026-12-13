const { getDefaultConfig } = require('expo/metro-config');
const http = require('node:http');
const config = getDefaultConfig(__dirname);

const LIVE_PATH = '/api/v1/assistant/live';
// Backend stays on loopback; the port can move for a parallel local test run.
const API_PORT = Number(process.env.SENTINAL_API_PORT || 8000);

function sameLocalOrigin(req) {
  if (!req.headers.origin) return true; // Native clients send no Origin.
  try {
    const origin = new URL(req.headers.origin);
    return ['http:', 'https:'].includes(origin.protocol)
      && ['127.0.0.1', 'localhost'].includes(origin.hostname)
      && origin.host === req.headers.host;
  } catch { return false; /* Invalid origins never reach the analysis backend. */ }
}

// SENTINAL Live is a WebSocket. Metro's dev server only routes its own sockets
// (hot reload, inspector), so forward this one path and hand every other
// upgrade to the original listeners unchanged.
function proxyLiveUpgrade(req, socket, head) {
  if (!sameLocalOrigin(req)) { socket.end('HTTP/1.1 403 Forbidden\r\n\r\n'); return; }
  const upstream = http.request({
    hostname: '127.0.0.1', port: API_PORT, path: req.url, method: 'GET',
    headers: { ...req.headers, host: `127.0.0.1:${API_PORT}`, origin: 'http://127.0.0.1:5173' },
  });
  upstream.on('upgrade', (response, backend, backendHead) => {
    const lines = ['HTTP/1.1 101 Switching Protocols'];
    for (let i = 0; i < response.rawHeaders.length; i += 2) lines.push(`${response.rawHeaders[i]}: ${response.rawHeaders[i + 1]}`);
    socket.write(lines.join('\r\n') + '\r\n\r\n');
    if (backendHead?.length) socket.write(backendHead);
    if (head?.length) backend.write(head);
    const close = () => { socket.destroy(); backend.destroy(); };
    socket.on('error', close); backend.on('error', close);
    socket.on('close', close); backend.on('close', close);
    backend.pipe(socket).pipe(backend);
  });
  upstream.on('response', response => { socket.end(`HTTP/1.1 ${response.statusCode || 502} Bad Gateway\r\n\r\n`); });
  upstream.on('error', () => socket.destroy());
  upstream.end();
}

function routeLiveUpgrades(server) {
  if (!server || typeof server.listeners !== 'function') return;
  server.sentinalUpgrade ??= [];
  const others = server.listeners('upgrade').filter(listener => listener !== server.sentinalDispatch);
  if (server.sentinalDispatch && !others.length) return;
  for (const listener of others) { server.removeListener('upgrade', listener); server.sentinalUpgrade.push(listener); }
  if (!server.sentinalDispatch) {
    server.sentinalDispatch = (req, socket, head) => {
      if (req.url?.split('?')[0] === LIVE_PATH) proxyLiveUpgrade(req, socket, head);
      else for (const listener of server.sentinalUpgrade) listener.call(server, req, socket, head);
    };
    server.on('upgrade', server.sentinalDispatch);
  }
}

// Local development proxy only. Production/native clients use EXPO_PUBLIC_API_URL.
config.server.enhanceMiddleware = (metro) => (req, res, next) => {
  routeLiveUpgrades(req.socket?.server);
  if (!req.url?.startsWith('/api/v1/')) return metro(req, res, next);
  if (req.headers.origin) {
    if (!sameLocalOrigin(req)) {
      res.writeHead(403, { 'content-type': 'application/json', 'cache-control': 'no-store' });
      res.end(JSON.stringify({ error: { code: 'ORIGIN_NOT_ALLOWED', message_vi: 'Nguồn truy cập không hợp lệ.' } }));
      return;
    }
  }
  const upstream = http.request({
    hostname: '127.0.0.1', port: API_PORT, path: req.url, method: req.method,
    headers: { ...req.headers, host: `127.0.0.1:${API_PORT}`, origin: 'http://127.0.0.1:5173' },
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
