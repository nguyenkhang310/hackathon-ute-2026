/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Defaults to /api/v1. Explicit empty string enables offline fixtures. */
  readonly VITE_API_BASE_URL?: string;
  /** Local Vite proxy destination; never put secrets in VITE_ variables. */
  readonly VITE_API_PROXY_TARGET?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
