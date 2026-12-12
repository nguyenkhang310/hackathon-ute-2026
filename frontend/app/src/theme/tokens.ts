export const light = {
  bg: '#ffffff', surface: '#ffffff', raised: '#f2f2f7', text: '#000000', secondary: '#6c6c70', faint: '#8e8e93',
  line: '#e5e5ea', glass: '#ffffffb3', glassLine: '#ffffffeb', tint: '#000000', onTint: '#ffffff',
  danger: '#d70015', warning: '#6c6c70', accent: '#b66b00', grouped: '#f7f7f9',
};
export const dark: typeof light = {
  bg: '#000000', surface: '#000000', raised: '#1c1c1e', text: '#ffffff', secondary: '#ababaf', faint: '#8e8e93',
  line: '#2c2c2e', glass: '#1c1c1eb8', glassLine: '#ffffff24', tint: '#ffffff', onTint: '#000000',
  danger: '#ff453a', warning: '#ababaf', accent: '#ffb554', grouped: '#131315',
};
export type Palette = typeof light;
export const checkPalette = {
  light: {
    sheet: '#F5F5F7', field: '#FFFFFF', control: '#ECEEF3', line: '#DDE1E8',
    accent: '#A8450D', accentSurface: '#FFF0E5', button: '#A8450D', buttonText: '#FFFFFF', scrim: '#1018287A',
  },
  dark: {
    sheet: '#101114', field: '#1C1D22', control: '#272A32', line: '#363A45',
    accent: '#FFB27D', accentSurface: '#36251D', button: '#FFA463', buttonText: '#26170E', scrim: '#05070CC4',
  },
};
export const space = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32, section: 36 };
export const radius = { small: 8, medium: 12, large: 16, hero: 24, pill: 999 };
export const shadow = { glass: '0 8px 40px rgba(0,0,0,0.07)' };
