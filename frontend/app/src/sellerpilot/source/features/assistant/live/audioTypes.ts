export const REPLY_SAMPLE_RATE = 24_000;
export const MAX_PLAYBACK_SECONDS = 120;
export const NATIVE_REPLY_RATE = 1.08;
export const WEB_REPLY_RATE = 1.05;
export const NATIVE_VI_REPLY_RATE = 1.055;
export const WEB_VI_REPLY_RATE = 1.04;
const MAX_VOICE_GAIN = 7;
const TARGET_VOICE_RMS = .33;
const GAIN_WINDOW = REPLY_SAMPLE_RATE / 50;

/** Use one gain across the utterance to preserve the stress and pauses in speech. */
export class ReplyVolume {
  private readonly gain: number;

  constructor(utterance: Uint8Array) {
    const samples = new DataView(utterance.buffer, utterance.byteOffset, utterance.byteLength);
    let total = 0;
    let active = 0;
    for (let start = 0; start < utterance.length; start += GAIN_WINDOW * 2) {
      let energy = 0;
      let count = 0;
      const end = Math.min(start + GAIN_WINDOW * 2, utterance.length);
      for (let offset = start; offset + 1 < end; offset += 8) {
        energy += (samples.getInt16(offset, true) / 32768) ** 2;
        count++;
      }
      if (count && energy / count >= .017 ** 2) {
        total += energy;
        active += count;
      }
    }
    this.gain = active ? Math.min(MAX_VOICE_GAIN, Math.max(1, TARGET_VOICE_RMS / Math.sqrt(total / active))) : 1;
  }

  sample(sample: number) {
    const amplified = sample * this.gain;
    const peak = Math.abs(amplified);
    return peak <= .70 ? amplified : Math.sign(amplified) * (.70 + .27 * (1 - Math.exp(-((peak - .70) / .27))));
  }
}

export type AudioCallbacks = {
  vietnamese?: boolean;
  microphone: (pcm: Uint8Array, rate: number) => void;
  speaking: (playing: boolean) => void;
  playbackIssue?: () => void;
  inputIssue?: () => void;
};

export type LiveAudio = {
  start: (afterCue?: Promise<void>) => Promise<void>;
  mute: (muted: boolean) => void;
  restartInput: () => Promise<void>;
  play: (pcm: Uint8Array) => void;
  flush: () => void;
  interrupt: () => void;
  close: () => void;
};
