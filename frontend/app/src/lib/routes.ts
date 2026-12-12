import type { CheckKind } from './analysis';
const routes = { message: '/', link: '/link', job: '/job', voice: '/voice' } as const;
export function checkRoute(kind?: string) { return routes[kind as CheckKind] ?? '/'; }
