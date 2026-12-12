export const brand = { navy: '#01072e', sky: '#039ae0', amber: '#fbad01', orange: '#f29100', yellow: '#fdea31' };
export const light = {
  bg: '#f5f7fa', surface: '#ffffff', raised: '#eef1f5', text: '#161e32', secondary: '#5e687a', faint: '#727d8d',
  line: '#e4e8ee', glass: '#ffffffba', glassLine: '#ffffffed', tint: brand.navy, onTint: '#ffffff',
  blue: '#087bad', blueBg: '#e8f4fc', purple: '#7561a8', purpleBg: '#f0edf8', orange: '#9d6200', orangeBg: '#fff4de',
  teal: '#237d77', tealBg: '#e6f3f0', danger: '#b42318', dangerBg: '#fff0ef', warning: '#855600', warningBg: '#fff7df',
};
export const dark: typeof light = {
  bg: '#0d1322', surface: '#171f30', raised: '#212b3e', text: '#edf2fa', secondary: '#a8b4c7', faint: '#8796ae',
  line: '#2b364a', glass: '#1c263adb', glassLine: '#ffffff24', tint: '#dbeaff', onTint: '#101c31',
  blue: '#79caff', blueBg: '#172e46', purple: '#c4b2ef', purpleBg: '#2a2541', orange: '#f4c36d', orangeBg: '#382d1d',
  teal: '#83d6c7', tealBg: '#163730', danger: '#ffada6', dangerBg: '#3e232a', warning: '#f5cd78', warningBg: '#362e1e',
};
export type Palette = typeof light;
export const space = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32, section: 36 };
export const radius = { small: 12, medium: 18, large: 24, hero: 30, pill: 999 };
export const shadow = { card: '0 3px 16px rgba(16,30,60,0.035)', glass: '0 8px 28px rgba(16,30,60,0.10)' };
