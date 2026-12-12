// Material Symbols Outlined (Google Fonts icon font, weight 300) — the icon family used by Google AI Studio.
import type { CSSProperties, FC } from 'react'

export type IconType = FC<{ className?: string; style?: CSSProperties }>

/** Derive the glyph size from Tailwind `size-*` classes so existing call sites keep working. */
function px(className = '') {
  const arb = /(?:^|\s)size-\[(\d+(?:\.\d+)?)px\]/.exec(className)
  if (arb) return Number(arb[1])
  const step = /(?:^|\s)size-(\d+(?:\.\d+)?)(?:\s|$)/.exec(className)
  return step ? Number(step[1]) * 4 : 20
}

const make = (name: string, fill = false): IconType => {
  const Icon: IconType = ({ className = '', style }) => {
    const size = px(className)
    return (
      <span
        aria-hidden
        className={`msym ${className}`}
        style={{
          fontSize: size,
          fontVariationSettings: `'FILL' ${fill ? 1 : 0}, 'wght' 300, 'GRAD' 0, 'opsz' ${Math.min(48, Math.max(20, size))}`,
          ...style,
        }}
      >
        {name}
      </span>
    )
  }
  return Icon
}

const I = {
  ArrowCounterclockwise: make('refresh'),
  ArrowDownDoc: make('download'),
  ArrowRight: make('arrow_forward'),
  ArrowUpCircleFill: make('swap_vert'),
  ArrowUpRight: make('arrow_outward'),
  BellFill: make('notifications'),
  BoltFill: make('bolt'),
  BriefcaseFill: make('work'),
  ChatBubbleTextFill: make('chat'),
  CheckmarkCircleFill: make('check_circle'),
  CheckmarkSealFill: make('task_alt'),
  CheckmarkShieldFill: make('verified_user'),
  ChevronDown: make('expand_more'),
  ChevronLeft: make('chevron_left'),
  ChevronRight: make('chevron_right'),
  CircleGridHexFill: make('hub'),
  ClockFill: make('history'),
  CreditcardFill: make('credit_card'),
  CubeFill: make('deployed_code'),
  DocOnDoc: make('content_copy'),
  DocTextFill: make('receipt_long'),
  ExclamationmarkBubble: make('feedback'),
  ExclamationmarkOctagonFill: make('report'),
  ExclamationmarkTriangleFill: make('warning'),
  EyeSlashFill: make('visibility_off'),
  FlagFill: make('flag'),
  GearAltFill: make('settings'),
  Globe: make('language'),
  HandThumbsup: make('thumb_up'),
  HandThumbsupFill: make('thumb_up', true),
  InfoCircleFill: make('info'),
  LineHorizontal3: make('menu'),
  Link: make('link'),
  LockFill: make('lock'),
  LockShieldFill: make('admin_panel_settings'),
  Nosign: make('block'),
  Paperclip: make('attach_file'),
  PauseFill: make('pause'),
  Pencil: make('edit'),
  Person2Fill: make('group'),
  Person3Fill: make('campaign'),
  PersonBadgePlusFill: make('person_add'),
  PhoneFill: make('call'),
  PhotoFill: make('image'),
  PlayFill: make('play_arrow'),
  Plus: make('add'),
  Qrcode: make('qr_code_2'),
  QuestionCircle: make('help'),
  QuestionCircleFill: make('help'),
  Search: make('search'),
  ShieldLefthalfFill: make('shield'),
  SquareGrid2x2Fill: make('dashboard'),
  TextBubbleFill: make('sms'),
  TrashFill: make('delete'),
  VideocamFill: make('videocam'),
  Waveform: make('graphic_eq'),
  WifiSlash: make('wifi_off'),
  Xmark: make('close'),
  DockLeft: make('left_panel_close'),
  DockRight: make('left_panel_open'),
  Check: make('check'),
}

export default I
