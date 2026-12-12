// Light palette mirrors the web app (frontend/web/src/index.css @theme).
export const light = {
  bg: '#f8f9fa', surface: '#ffffff', raised: '#f1f3f4', text: '#1f1f1f', secondary: '#5f6368', faint: '#9aa0a6',
  line: '#e3e3e3', glass: '#ffffffb8', glassLine: '#ffffffeb', tint: '#01072e', onTint: '#ffffff',
  danger: '#b42318', warning: '#9a4310', accent: '#f77a0b', grouped: '#ffffff',
};
export const dark: typeof light = {
  bg: '#000000', surface: '#000000', raised: '#1c1c1e', text: '#ffffff', secondary: '#ababaf', faint: '#8e8e93',
  line: '#2c2c2e', glass: '#1c1c1eb8', glassLine: '#ffffff24', tint: '#ffffff', onTint: '#000000',
  danger: '#ff453a', warning: '#ababaf', accent: '#ffb554', grouped: '#131315',
};
export type Palette = typeof light;
export const checkPalette = {
  light: {
    sheet: '#F8F9FA', field: '#FFFFFF', control: '#F1F3F4', line: '#E3E3E3',
    accent: '#B4530A', accentSurface: '#FFF2E7', button: '#F77A0B', buttonText: '#FFFFFF', scrim: '#01072E66',
  },
  dark: {
    sheet: '#101114', field: '#1C1D22', control: '#272A32', line: '#363A45',
    accent: '#FFB27D', accentSurface: '#36251D', button: '#FFA463', buttonText: '#26170E', scrim: '#05070CC4',
  },
};
export const space = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32, section: 36 };
export const radius = { small: 8, medium: 12, large: 16, hero: 24, pill: 999 };
export const shadow = { glass: '0 8px 40px rgba(0,0,0,0.07)' };
