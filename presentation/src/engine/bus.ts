/**
 * Messages between the projector deck window(s) and the presenter window,
 * plus "audio ownership": exactly one deck window plays demo sound.
 *
 * goto       {index}                 any window -> others: show this slide
 * hello      {}                      presenter -> decks: tell me where you are
 * demo       {slide, cue, progress, labels, paused}   deck -> presenter
 * cmd        {cmd: 'pause' | 'black' | 'cue', value?} presenter -> deck
 * black      {on}                    deck -> presenter (blackout state)
 * owner      {id}                    deck -> decks: I am the audio owner
 * deck       {activated}             deck -> presenter: can this window play sound yet?
 */
export type BusMessage =
  | { type: 'goto'; index: number }
  | { type: 'hello' }
  | { type: 'demo'; slide: number; cue: number; progress: number; labels: string[]; paused: boolean }
  | { type: 'cmd'; cmd: 'pause' | 'black' | 'cue'; value?: number }
  | { type: 'black'; on: boolean }
  | { type: 'owner'; id: string }
  | { type: 'deck'; activated: boolean }

const NAME = 'sentinal-deck'
const channel: BroadcastChannel | null = typeof BroadcastChannel !== 'undefined' ? new BroadcastChannel(NAME) : null
const listeners = new Set<(m: BusMessage) => void>()
if (channel) channel.onmessage = (e) => listeners.forEach((l) => l(e.data as BusMessage))

export function post(message: BusMessage) {
  channel?.postMessage(message)
}

export function listen(fn: (m: BusMessage) => void) {
  listeners.add(fn)
  return () => {
    listeners.delete(fn)
  }
}

/* ---- audio ownership (deck windows only) ---- */
const myId = Math.random().toString(36).slice(2)
let owner = ''
let isDeck = false
const ownerListeners = new Set<() => void>()

function setOwner(id: string) {
  owner = id
  ownerListeners.forEach((l) => l())
}

/** Call once from the deck window: it claims sound now and whenever it is focused. */
export function registerDeckWindow() {
  isDeck = true
  const claim = () => {
    setOwner(myId)
    post({ type: 'owner', id: myId })
  }
  claim()
  const offBus = listen((m) => {
    if (m.type === 'owner') setOwner(m.id)
  })
  window.addEventListener('focus', claim)
  window.addEventListener('pointerdown', claim)
  return () => {
    offBus()
    window.removeEventListener('focus', claim)
    window.removeEventListener('pointerdown', claim)
  }
}

/**
 * Sound plays only in the deck window that was used last. With two screens the
 * presenter window has focus but is not a deck, so the projector deck keeps
 * the sound; a second deck tab stays silent instead of echoing.
 */
export function soundAllowed() {
  return isDeck && owner === myId && !document.hidden
}

export function onSoundOwnerChange(fn: () => void) {
  ownerListeners.add(fn)
  document.addEventListener('visibilitychange', fn)
  return () => {
    ownerListeners.delete(fn)
    document.removeEventListener('visibilitychange', fn)
  }
}
