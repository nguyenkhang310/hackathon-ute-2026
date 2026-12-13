export type LiveLanguage = 'vi' | 'en';
export type LivePreferences = { voice: 'male' | 'female'; language: LiveLanguage };

export const DEFAULT_LIVE_PREFERENCES: LivePreferences = { voice: 'female', language: 'vi' };

export const LIVE_TEXT = {
  vi: {
    connecting: 'Đang kết nối', reconnecting: 'Đang nối lại', buffering: 'Đang giữ lời bạn', openingMic: 'Đang bật micro', retry: 'Mở lại',
    greeting: 'Đang chào bạn',
    connectionTimeout: 'Kết nối SENTINAL Live quá lâu. Kiểm tra mạng rồi thử lại.',
    reconnectFailed: 'Mất kết nối SENTINAL Live. Bạn có thể mở lại để nói tiếp.',
    repeatAfterReconnect: 'Khi nối lại, bạn nói lại câu vừa rồi nhé.',
    noVoiceReply: 'Mình chưa nghe được câu trả lời. Bạn nói lại câu vừa rồi nhé.',
    playbackIssue: 'Một đoạn giọng nói chưa phát được. Câu trả lời vẫn có trong khung chat.',
    microphoneIssue: 'Micro chưa thu được tiếng. Bạn bấm Bật mic để thử lại nhé.',
    speaking: 'Đang trả lời', interrupt: 'Ngắt lời', muted: 'Đã dừng nghe', userSpeaking: 'Bạn đang nói',
    processing: 'Đang suy nghĩ', listening: 'Đang nghe', send: 'Gửi lượt nói',
    checking: 'Đang kiểm tra', resultReady: 'Đã có kết quả', cancelCheck: 'Hủy kiểm tra',
    checkCancelled: 'Đã hủy lượt kiểm tra.',
    enableMic: 'Bật mic', disableMic: 'Dừng nghe', finish: 'Kết thúc',
  },
  en: {
    connecting: 'Connecting', reconnecting: 'Reconnecting', buffering: 'Holding your audio', openingMic: 'Opening microphone', retry: 'Reconnect',
    greeting: 'Saying hello',
    connectionTimeout: 'SENTINAL Live took too long to connect. Check your connection and try again.',
    reconnectFailed: 'SENTINAL Live disconnected. Reopen it to continue.',
    repeatAfterReconnect: 'Please repeat your last sentence once Live reconnects.',
    noVoiceReply: 'I didn’t get a reply. Could you say that again?',
    playbackIssue: 'Part of the audio couldn’t play. You can read the answer in chat.',
    microphoneIssue: 'No microphone audio came through. Tap Unmute to try again.',
    speaking: 'Answering', interrupt: 'Interrupt', muted: 'Not listening', userSpeaking: 'You’re speaking',
    processing: 'Thinking', listening: 'Listening', send: 'Send voice turn',
    checking: 'Checking', resultReady: 'Result ready', cancelCheck: 'Cancel check',
    checkCancelled: 'Check cancelled.',
    enableMic: 'Unmute', disableMic: 'Stop listening', finish: 'End',
  },
};

const LIVE_PROVIDER_ENGLISH: Record<string, string> = {
  live_provider_rate_limited: 'SENTINAL Live has reached its usage limit. Try again in a few minutes.',
  live_provider_rejected: 'SENTINAL Live is not authorised for voice yet. Please tell the operator.',
  live_provider_configuration: 'SENTINAL Live is not configured correctly. Please tell the operator.',
  live_provider_unavailable: 'SENTINAL Live is temporarily unavailable. Try again shortly.',
};

export function liveErrorMessage(language: LiveLanguage, code: unknown, fallback: string) {
  return language === 'en' && typeof code === 'string' && Object.prototype.hasOwnProperty.call(LIVE_PROVIDER_ENGLISH, code)
    ? LIVE_PROVIDER_ENGLISH[code]! : fallback;
}

export function parseLivePreferences(raw: string | null): LivePreferences {
  try {
    const saved = raw ? JSON.parse(raw) : null;
    return {
      voice: saved?.voice === 'male' || saved?.voice === 'female' ? saved.voice
        : saved?.language === 'en' ? 'male' : DEFAULT_LIVE_PREFERENCES.voice,
      language: saved?.language === 'en' ? 'en' : 'vi',
    };
  } catch {
    return DEFAULT_LIVE_PREFERENCES;
  }
}
