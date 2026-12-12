import { networkInterfaces } from 'node:os';
import { createRequire } from 'node:module';
import { spawn } from 'node:child_process';
import { createServer } from 'node:net';

const interfaces = networkInterfaces();
const preferred = ['en0', 'en1', 'Wi-Fi', 'Ethernet', ...Object.keys(interfaces)];
const candidates = [...new Set(preferred)].flatMap(name => interfaces[name] ?? []).filter(item => item.family === 'IPv4' && !item.internal);
const privateIp = address => /^10\.|^192\.168\.|^172\.(1[6-9]|2\d|3[01])\./.test(address);
const host = process.env.SENTINAL_DEV_HOST || candidates.find(item => privateIp(item.address))?.address;
const port = Number(process.env.SENTINAL_DEV_PORT || 8081);
if (!host || !privateIp(host) || !Number.isInteger(port) || port < 1024 || port > 65535) {
  console.error('Cần Wi-Fi/LAN với IPv4 nội bộ. Có thể đặt SENTINAL_DEV_HOST và SENTINAL_DEV_PORT.'); process.exit(1);
}
const url = `http://${host}:${port}`;
console.log(`Expo Go: exp://${host}:${port}\nAPI qua Metro: ${url}/api/v1\nĐiện thoại và máy tính cần cùng mạng.`);
// Probe the port by binding it: on Windows a refused connect takes ~2 s, so a short fetch timeout misreads a free port as busy.
const portFree = await new Promise(resolve => {
  const probe = createServer().once('error', () => resolve(false)).once('listening', () => probe.close(() => resolve(true)));
  probe.listen(port);
});
let existing;
if (!portFree) {
  try {
    existing = await fetch(url, { headers: { 'expo-platform': 'ios', accept: 'application/expo+json' }, signal: AbortSignal.timeout(5000) });
  } catch { console.error(`Cổng ${port} đang bị chiếm nhưng không phản hồi. Dừng tiến trình đó hoặc đổi SENTINAL_DEV_PORT.`); process.exit(1); }
}
if (existing) {
  const manifest = await existing.json().catch(() => null);
  if (manifest?.extra?.expoClient?.slug === 'shipcode-sentinal' && manifest.extra?.expoClient?.hostUri === `${host}:${port}`) {
    console.log('Expo của app đang chạy. Quét mã QR bên dưới bằng Camera để mở Expo Go:');
    try {
      // Reuse the QR renderer shipped with our locked Expo CLI version.
      const require = createRequire(import.meta.url);
      const expoRequire = createRequire(require.resolve('expo/package.json'));
      const cliRequire = createRequire(expoRequire.resolve('@expo/cli/package.json'));
      cliRequire('./build/src/utils/qr.js').printQRCode(`exp://${host}:${port}`).print();
    } catch {
      console.log(`Chưa in được QR. Mở liên kết trong Expo Go: exp://${host}:${port}`);
    }
    console.log('Giữ tiến trình Expo đang chạy; không cần khởi động thêm server.');
    process.exit(0);
  }
  console.error(`Cổng ${port} đang được một phiên khác sử dụng. Dừng phiên đó hoặc đổi SENTINAL_DEV_PORT.`); process.exit(1);
}
try {
  const health = await fetch('http://127.0.0.1:8000/api/v1/health', { signal: AbortSignal.timeout(2000) });
  if (!health.ok) console.log('Backend chưa sẵn sàng; xem hướng dẫn chạy backend trong README.');
} catch { console.log('Chưa kết nối backend ở cổng 8000. Vẫn mở được giao diện và các trang xem trước.'); }
const require = createRequire(import.meta.url);
const child = spawn(process.execPath, [require.resolve('expo/bin/cli'), 'start', '--go', '--lan', '--port', String(port)], {
  stdio: 'inherit', env: { ...process.env, REACT_NATIVE_PACKAGER_HOSTNAME: host, EXPO_PUBLIC_API_URL: `${url}/api/v1` },
});
child.on('error', () => { console.error('Chưa khởi động được Expo. Kiểm tra npm ci và Node 22.'); process.exitCode = 1; });
child.on('exit', code => { process.exitCode = code ?? 1; });
