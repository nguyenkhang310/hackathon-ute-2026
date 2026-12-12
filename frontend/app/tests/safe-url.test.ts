import assert from 'node:assert/strict';
import test from 'node:test';
import { safeExternalUrl } from '../src/lib/safe-url';

test('opens plain https references only', () => {
  assert.equal(safeExternalUrl('https://chinhphu.vn/canh-bao'), 'https://chinhphu.vn/canh-bao');
  for (const raw of ['javascript:alert(1)', 'tel:0901234567', 'sms:0901234567', 'intent://scan#Intent;end', 'myapp://pay?to=x',
    'http://bank-login.invalid', 'https://user:pass@bank.example/', 'data:text/html,x', '/relative', '', 'https://' + 'a'.repeat(2100)]) {
    assert.equal(safeExternalUrl(raw), null, raw);
  }
  assert.equal(safeExternalUrl(undefined), null);
  assert.equal(safeExternalUrl({ href: 'https://x.example' }), null);
});
