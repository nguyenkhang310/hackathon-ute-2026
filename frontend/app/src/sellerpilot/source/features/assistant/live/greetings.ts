import type { LivePreferences } from './locale';

const WELCOMES = {
  vi: {
    female: require('../../../../assets/live-greetings/vi-female.mp3'),
    male: require('../../../../assets/live-greetings/vi-male.mp3'),
  },
  en: {
    female: require('../../../../assets/live-greetings/en-female.mp3'),
    male: require('../../../../assets/live-greetings/en-male.mp3'),
  },
} satisfies Record<LivePreferences['language'], Record<LivePreferences['voice'], number>>;

export function welcomeSource({ language, voice }: LivePreferences): number {
  return WELCOMES[language][voice];
}
