import { describe, expect, it } from 'vitest'
import { safeExternalUrl } from './safeUrl'

describe('safeExternalUrl', () => {
  it('keeps plain https references', () => {
    expect(safeExternalUrl('https://chinhphu.vn/canh-bao?id=1')).toBe('https://chinhphu.vn/canh-bao?id=1')
  })
  it.each([
    'javascript:alert(1)',
    'JAVASCRIPT:alert(1)',
    ' javascript:alert(1)',
    'data:text/html,<script>alert(1)</script>',
    'http://bank-login.invalid/verify',
    'https://user:pass@bank.example/',
    'vbscript:msgbox',
    '//evil.example/x',
    '/relative/path',
    '',
    'https://' + 'a'.repeat(2100),
  ])('refuses %s', (raw) => {
    expect(safeExternalUrl(raw)).toBeNull()
  })
  it('refuses non-strings', () => {
    expect(safeExternalUrl(undefined)).toBeNull()
    expect(safeExternalUrl({ href: 'https://x.example' })).toBeNull()
  })
})
