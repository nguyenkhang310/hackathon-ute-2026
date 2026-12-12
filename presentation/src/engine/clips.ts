/**
 * Screen recordings made with Playwright MCP against the real local stack
 * (FastAPI :8000 + web :5173) on 13/12/2026, following docs/DEMO_GUIDE.md.
 * `joins` mark where waiting time was cut in the output; `cut` is the total
 * number of seconds removed. Nothing is sped up.
 */
export interface ClipMeta {
  src: string
  poster: string
  duration: number
  cut: number
  /** cut points in output time and seconds removed there */
  joins: { at: number; sec: number }[]
  /** what was waited on, shown in the cut badge */
  waited?: string
}

export type ClipName = 'ext' | 'link' | 'message' | 'job' | 'jobok' | 'voice' | 'mobile' | 'gateway' | 'agents'

export const CLIPS: Record<ClipName, ClipMeta> = {
  ext: { src: '/demo/ext.mp4', poster: '/demo/ext.jpg', duration: 17.76, cut: 0, joins: [] },
  link: { src: '/demo/link.mp4', poster: '/demo/link.jpg', duration: 21.12, cut: 0, joins: [] },
  message: { src: '/demo/message.mp4', poster: '/demo/message.jpg', duration: 30.48, cut: 10.2, joins: [{ at: 11.4, sec: 10.2 }], waited: 'OCR + phân tích Gemini' },
  job: { src: '/demo/job.mp4', poster: '/demo/job.jpg', duration: 28.04, cut: 3.5, joins: [{ at: 7.6, sec: 3.5 }], waited: 'phân tích Gemini' },
  jobok: { src: '/demo/jobok.mp4', poster: '/demo/jobok.jpg', duration: 24.2, cut: 5.0, joins: [{ at: 9.2, sec: 5.0 }], waited: 'phân tích Gemini' },
  voice: { src: '/demo/voice.mp4', poster: '/demo/voice.jpg', duration: 25.32, cut: 4.1, joins: [{ at: 7.3, sec: 4.1 }], waited: 'Ishiki chạy CPU local' },
  mobile: { src: '/demo/mobile.mp4', poster: '/demo/mobile.jpg', duration: 27.68, cut: 12.6, joins: [{ at: 5.6, sec: 8.6 }, { at: 16.4, sec: 4.0 }], waited: 'cuộn và chờ phản hồi' },
  gateway: { src: '/demo/gateway.mp4', poster: '/demo/gateway.jpg', duration: 33.56, cut: 0, joins: [] },
  agents: { src: '/demo/agents.mp4', poster: '/demo/agents.jpg', duration: 25.0, cut: 0, joins: [] },
}
