import I, { type IconType } from '../icons'

export type GlyphKind = 'message' | 'link' | 'job' | 'voice' | 'call' | 'bank' | 'domain' | 'phone' | 'agent' | 'shield'

const ICONS: Record<GlyphKind, IconType> = {
  message: I.ChatBubbleTextFill,
  link: I.Link,
  domain: I.Globe,
  job: I.BriefcaseFill,
  voice: I.Waveform,
  call: I.PhoneFill,
  phone: I.PhoneFill,
  bank: I.CreditcardFill,
  agent: I.CubeFill,
  shield: I.LockShieldFill,
}

const SIZES = {
  sm: ['size-8', 'size-[18px]'],
  md: ['size-9', 'size-5'],
  lg: ['size-10', 'size-[22px]'],
} as const

/** Neutral icon disc. */
export default function Glyph({ kind, size = 'md' }: { kind: GlyphKind; size?: keyof typeof SIZES }) {
  const Icon = ICONS[kind]
  const [box, icon] = SIZES[size]
  return (
    <span className={`grid shrink-0 place-items-center rounded-full bg-hover text-subtle ${box}`}>
      <Icon className={icon} />
    </span>
  )
}
