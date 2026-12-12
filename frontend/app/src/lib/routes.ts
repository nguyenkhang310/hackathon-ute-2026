import type { CheckKind } from './analysis';
const routes = { message: '/message', link: '/link', job: '/job', voice: '/voice' } as const;
export function checkRoute(kind?: string) {
  return typeof kind === 'string' && Object.hasOwn(routes, kind) ? routes[kind as CheckKind] : '/scan';
}
