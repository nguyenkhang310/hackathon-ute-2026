import { z } from 'zod'

// The built site forbids eval (CSP script-src 'self'); tell zod not to probe for it.
// Imported first in main.tsx so it runs before any schema is created.
z.config({ jitless: true })
