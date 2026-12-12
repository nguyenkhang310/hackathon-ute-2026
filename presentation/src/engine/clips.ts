/**
 * Screen recordings made with Playwright MCP against the local stack
 * (FastAPI :8000, web :5173, Expo web :8081) on 13/12/2026, following
 * docs/DEMO_GUIDE.md. Only waiting time is trimmed; nothing is sped up.
 * See presentation/recording/ for the scripts.
 */
export interface ClipMeta {
  src: string
  poster: string
  duration: number
  /** true when the file carries an audio track (voice demo) */
  sound?: boolean
}

export type ClipName = 'ext' | 'link' | 'qr' | 'satext' | 'saimage' | 'message' | 'jobt5' | 'jobt1' | 'voice2' | 'expo' | 'gateway' | 'agents' | 'defense' | 'live'

export const CLIPS: Record<ClipName, ClipMeta> = {
  ext: { src: '/demo/ext.mp4', poster: '/demo/ext.jpg', duration: 17.76 },
  link: { src: '/demo/link.mp4', poster: '/demo/link.jpg', duration: 21.12 },
  qr: { src: '/demo/qr.mp4', poster: '/demo/qr.jpg', duration: 18.72 },
  satext: { src: '/demo/satext.mp4', poster: '/demo/satext.jpg', duration: 19.6 },
  saimage: { src: '/demo/saimage.mp4', poster: '/demo/saimage.jpg', duration: 22.2 },
  message: { src: '/demo/message.mp4', poster: '/demo/message.jpg', duration: 30.48 },
  jobt5: { src: '/demo/jobt5.mp4', poster: '/demo/jobt5.jpg', duration: 22.4 },
  jobt1: { src: '/demo/jobt1.mp4', poster: '/demo/jobt1.jpg', duration: 22.48 },
  voice2: { src: '/demo/voice2.mp4', poster: '/demo/voice2.jpg', duration: 37.92, sound: true },
  expo: { src: '/demo/expo.mp4', poster: '/demo/expo.jpg', duration: 34.08 },
  gateway: { src: '/demo/gateway.mp4', poster: '/demo/gateway.jpg', duration: 33.56 },
  agents: { src: '/demo/agents.mp4', poster: '/demo/agents.jpg', duration: 25.0 },
  live: { src: '/demo/live.mp4', poster: '/demo/live.jpg', duration: 43.72, sound: true },
  defense: { src: '/demo/defense.mp4', poster: '/demo/defense.jpg', duration: 27.16 },
}
