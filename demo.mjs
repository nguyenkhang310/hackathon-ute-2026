import { spawn } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { createServer } from 'node:net';
import { join } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';
import { parseArgs, parseEnv } from 'node:util';

const root = fileURLToPath(new URL('.', import.meta.url));
const backend = join(root, 'backend');
const envFile = join(root, '.env');
const host = '127.0.0.1';
const api = `http://${host}:8000`;
const health = '/api/v1/health';
const windows = process.platform === 'win32';
const lifecycle = new AbortController();
const signal = lifecycle.signal;
const processes = new Set();
const uv = ['run', '--frozen', '--extra', 'qr'];
const log = message => console.log(`[demo] ${message}`);

function fail(error) {
  if (signal.aborted) return;
  console.error(`[demo] ${error.message}`);
  process.exitCode = 1;
  lifecycle.abort();
}

function launch(name, command, args, { cwd = root, env = process.env, service = false, optional = false } = {}) {
  signal.throwIfAborted();
  const child = spawn(command, args, { cwd, env, detached: !windows, stdio: ['ignore', 'inherit', 'inherit'] });
  const ended = new Promise((resolve, reject) => {
    child.once('error', () => reject(new Error(`Không mở được ${name}. Kiểm tra ${command} đã cài và có trong PATH.`)));
    child.once('close', (code, reason) => resolve({ code, reason }));
  });
  const entry = { child, ended };
  processes.add(entry);
  ended.then(({ code, reason }) => {
    if (!service) processes.delete(entry);
    if (service && !signal.aborted) {
      const message = `${name} đã thoát (${reason ?? code}). Xem log phía trên.`;
      if (optional) log(message);
      else fail(new Error(message));
    }
  }, error => {
    if (service && !signal.aborted) {
      if (optional) log(error.message);
      else fail(error);
    }
  });
  return ended;
}

async function run(name, command, args, options) {
  const { code, reason } = await launch(name, command, args, options);
  if (code !== 0) throw new Error(`${name} thất bại (${reason ?? code}). Xem log phía trên.`);
}

function terminate(child, force = false) {
  if (!child.pid) return;
  if (windows) {
    if (child.exitCode !== null || child.signalCode !== null) return;
    const killer = spawn('taskkill', ['/pid', String(child.pid), '/T', '/F'], { stdio: 'ignore', windowsHide: true });
    killer.on('error', () => child.kill());
    return;
  }
  try {
    process.kill(-child.pid, force ? 'SIGKILL' : 'SIGTERM');
  } catch (error) {
    if (error.code !== 'ESRCH') log('Có tiến trình con cần dừng thủ công.');
  }
}

async function shutdown() {
  const active = [...processes];
  for (const { child } of active) terminate(child);
  await Promise.race([
    Promise.allSettled(active.map(({ ended }) => ended)),
    delay(4000, undefined, { ref: false }),
  ]);
  for (const { child } of active) terminate(child, true);
}

function portAvailable(port) {
  return new Promise((resolve, reject) => {
    const probe = createServer();
    probe.once('error', error => {
      if (error.code === 'EADDRINUSE') resolve(false);
      else reject(error);
    });
    probe.listen(port, host, () => probe.close(() => resolve(true)));
  });
}

async function ready(name, url, validate = async () => true, timeoutMs = 90_000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    signal.throwIfAborted();
    try {
      const response = await fetch(url, { signal: AbortSignal.any([signal, AbortSignal.timeout(2000)]) });
      const valid = response.ok && await validate(response);
      if (response.body && !response.bodyUsed) await response.body.cancel();
      if (valid) return;
    } catch {
      signal.throwIfAborted();
    }
    await delay(400, undefined, { signal });
  }
  throw new Error(`${name} chưa phản hồi tại ${url}. Xem log phía trên.`);
}

async function ensureDependencies({ name, cwd, executable }) {
  if (existsSync(executable)) return;
  if (!process.env.npm_execpath) throw new Error('Chạy bộ demo bằng npm run demo để cài dependency.');
  log(`Cài dependency ${name} từ package-lock.json.`);
  await run(`npm ci (${name})`, process.execPath, [process.env.npm_execpath, 'ci', '--no-audit', '--no-fund'], { cwd });
}

async function startDatabase(config) {
  if (!config.DATABASE_URL) {
    log('PostgreSQL được bỏ qua vì DATABASE_URL đang trống.');
    return;
  }
  const url = URL.parse(config.DATABASE_URL);
  if (url?.protocol !== 'postgresql+asyncpg:') {
    throw new Error('DATABASE_URL cần dùng driver postgresql+asyncpg. Dùng --no-db để demo không lưu dữ liệu.');
  }
  const port = Number(config.POSTGRES_PORT || 5432);
  const usesCompose = [host, 'localhost'].includes(url.hostname)
    && Number(url.port || 5432) === port
    && decodeURIComponent(url.username) === (config.POSTGRES_USER || 'shipcode')
    && decodeURIComponent(url.pathname) === `/${config.POSTGRES_DB || 'shipcode_sentinal'}`
    && Boolean(config.POSTGRES_PASSWORD);
  if (!usesCompose || !await portAvailable(port)) {
    log('Backend sẽ dùng PostgreSQL đã cấu hình. Nếu chưa có schema, chạy migration theo README.');
    return;
  }
  log('Khởi động PostgreSQL local bằng Docker Compose.');
  await run('PostgreSQL', 'docker', ['compose', 'up', '-d', '--no-recreate', '--wait', '--wait-timeout', '60', 'postgres']);
  await run('Migration PostgreSQL', 'uv', [...uv, 'alembic', 'upgrade', 'head'], {
    cwd: backend, env: { ...process.env, DATABASE_URL: config.DATABASE_URL },
  });
}

async function start(options) {
  const config = { ...(existsSync(envFile) ? parseEnv(readFileSync(envFile, 'utf8')) : {}), ...process.env };
  if (options['no-db']) config.DATABASE_URL = '';
  const expoPort = Number(options.phone ? config.SENTINAL_DEV_PORT || 8081 : 8081);
  if (!Number.isInteger(expoPort) || expoPort < 1024 || expoPort > 65535) {
    throw new Error('SENTINAL_DEV_PORT cần là cổng từ 1024 đến 65535.');
  }
  const ports = [8000, 5173, expoPort, 5180];
  if (new Set(ports).size !== ports.length) throw new Error('Cổng Expo trùng cổng của dịch vụ khác.');
  for (const port of ports) {
    if (!await portAvailable(port)) throw new Error(`Cổng ${port} đang được dùng. Dừng phiên cũ của dự án trước khi chạy demo.`);
  }

  const services = [
    { name: 'Web', cwd: join(root, 'frontend/web'), cli: 'vite/bin/vite.js', url: `http://${host}:5173` },
    { name: 'Expo', cwd: join(root, 'frontend/app'), cli: 'expo/bin/cli', url: `http://${host}:${expoPort}` },
    { name: 'Slide', cwd: join(root, 'presentation'), cli: 'vite/bin/vite.js', url: `http://${host}:5180` },
  ].map(service => ({ ...service, executable: join(service.cwd, 'node_modules', service.cli) }));
  const [web, expo, slides] = services;
  await Promise.all(services.map(ensureDependencies));
  await startDatabase(config);

  launch('API', 'uv', [...uv, 'uvicorn', 'app.main:app', '--host', host, '--port', '8000', '--no-access-log'], {
    cwd: backend, env: { ...process.env, DATABASE_URL: config.DATABASE_URL || '' }, service: true,
  });
  const isSentinal = async response => (await response.json()).service === 'ShipCODE SENTINAL';
  await ready('API', api + health, isSentinal);

  launch('Web', process.execPath, [web.executable, '--host', host, '--port', '5173', '--strictPort', '--clearScreen', 'false'], {
    cwd: web.cwd, env: { ...process.env, VITE_API_BASE_URL: '/api/v1', VITE_API_PROXY_TARGET: api }, service: true,
  });
  const expoArgs = options.phone
    ? [join(expo.cwd, 'scripts/start-phone.mjs')]
    : [expo.executable, 'start', '--web', '--localhost', '--port', String(expoPort)];
  launch('Expo', process.execPath, expoArgs, {
    cwd: expo.cwd,
    env: {
      ...process.env,
      CI: '1',
      BROWSER: 'none',
      SENTINAL_API_PORT: '8000',
      SENTINAL_DEV_PORT: String(expoPort),
      SENTINAL_DEV_HOST: config.SENTINAL_DEV_HOST || '',
    },
    service: true,
  });
  launch('Slide', process.execPath, [slides.executable, '--host', host, '--port', '5180', '--strictPort', '--clearScreen', 'false'], {
    cwd: slides.cwd, service: true,
  });
  await Promise.all([
    ready('Web → API', web.url + health, isSentinal),
    ready('Expo → API', expo.url + health, isSentinal),
    ready('Slide', slides.url),
  ]);

  if (!options['no-telegram'] && config.TELEGRAM_BOT_TOKEN
      && (config.TELEGRAM_ALLOWED_CHAT_IDS || config.TELEGRAM_PUBLIC_DEMO?.trim().toLowerCase() === 'true')) {
    log('Khởi động bot Telegram với cấu hình chat hiện có.');
    launch('Telegram', 'uv', ['run', '--frozen', '--no-sync', 'python', '-m', 'app.bots.telegram', '--run'], {
      cwd: backend, env: { ...process.env, TELEGRAM_BACKEND_URL: api }, service: true, optional: true,
    });
  } else {
    log(options['no-telegram'] ? 'Telegram đã tắt cho lần chạy này.' : 'Telegram cần token và cấu hình quyền chat.');
  }
  log(`API ${api + health}`);
  log(`Web ${web.url}/`);
  log(options.phone ? 'App: dùng liên kết Expo Go ở log phía trên.' : `App ${expo.url}/`);
  log(`Slide ${slides.url}/`);
  log('Ctrl+C để dừng nhóm tiến trình demo.');
}

process.on('SIGINT', () => lifecycle.abort());
process.on('SIGTERM', () => lifecycle.abort());
const stopped = new Promise(resolve => signal.addEventListener('abort', () => resolve(shutdown()), { once: true }));
try {
  const { values } = parseArgs({
    options: {
      phone: { type: 'boolean' },
      'no-telegram': { type: 'boolean' },
      'no-db': { type: 'boolean' },
      help: { type: 'boolean', short: 'h' },
    },
  });
  if (values.help) {
    console.log('npm run demo -- [--phone] [--no-telegram] [--no-db]');
    lifecycle.abort();
  } else {
    await Promise.race([start(values), stopped]);
  }
} catch (error) {
  fail(error);
}
await stopped;
