import { fileURLToPath } from 'node:url';
import sharp from 'sharp';

// Rasterize the authored vector; the original ShipCODE logo is never modified.
const root = new URL('../assets/brand/', import.meta.url);
await sharp(fileURLToPath(new URL('app-icon.svg', root))).png().toFile(fileURLToPath(new URL('app-icon.png', root)));
await sharp(fileURLToPath(new URL('app-icon.svg', root))).resize(64, 64).png().toFile(fileURLToPath(new URL('favicon.png', root)));
