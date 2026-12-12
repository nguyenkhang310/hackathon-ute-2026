import { useLayoutEffect, useRef } from 'react'

const BUBBLES = [
  { x: 0.08, y: 0.7, size: 0.3, vx: 32, vy: -24, tone: 'warm' },
  { x: 0.8, y: 0.12, size: 0.24, vx: -30, vy: 28, tone: 'cool' },
  { x: 0.52, y: 0.6, size: 0.34, vx: 26, vy: -32, tone: 'warm' },
  { x: 0.22, y: 0.15, size: 0.2, vx: 36, vy: 22, tone: 'cool' },
  { x: 0.995, y: 0.8, size: 0.28, vx: 34, vy: -26, tone: 'warm' },
  { x: 0.65, y: 0.3, size: 0.18, vx: -28, vy: 34, tone: 'warm' },
]

export default function AnimatedBackground() {
  const rootRef = useRef<HTMLDivElement>(null)

  useLayoutEffect(() => {
    const root = rootRef.current
    if (!root) return
    const elements = [...root.querySelectorAll<HTMLElement>('.ambient-bubble')]
    const bubbles = BUBBLES.map((seed, index) => ({
      ...seed, x: 0, y: 0, diameter: 0, element: elements[index],
    }))
    const motion = window.matchMedia('(prefers-reduced-motion: reduce)')
    let width = 0
    let height = 0
    let initialized = false
    let frame = 0
    let previousTime = 0

    const draw = () => {
      for (const bubble of bubbles) {
        bubble.element.style.transform = `translate3d(${bubble.x}px, ${bubble.y}px, 0)`
      }
    }
    const resize = () => {
      width = root.clientWidth
      height = root.clientHeight
      for (const [index, bubble] of bubbles.entries()) {
        bubble.diameter = Math.min(360, Math.min(width, height) * BUBBLES[index].size)
        const maxX = Math.max(0, width - bubble.diameter)
        const maxY = Math.max(0, height - bubble.diameter)
        bubble.x = initialized ? Math.min(bubble.x, maxX) : BUBBLES[index].x * maxX
        bubble.y = initialized ? Math.min(bubble.y, maxY) : BUBBLES[index].y * maxY
        bubble.element.style.width = `${bubble.diameter}px`
        bubble.element.style.height = `${bubble.diameter}px`
      }
      initialized = true
      draw()
    }
    const tick = (time: number) => {
      const elapsed = previousTime ? Math.min((time - previousTime) / 1000, 0.05) : 0
      previousTime = time
      const speed = width < 640 ? 0.7 : 1
      for (const bubble of bubbles) {
        bubble.x += bubble.vx * elapsed * speed
        bubble.y += bubble.vy * elapsed * speed
        const maxX = Math.max(0, width - bubble.diameter)
        const maxY = Math.max(0, height - bubble.diameter)
        if (bubble.x < 0 || bubble.x > maxX) {
          bubble.x = Math.max(0, Math.min(maxX, bubble.x))
          bubble.vx *= -1
        }
        if (bubble.y < 0 || bubble.y > maxY) {
          bubble.y = Math.max(0, Math.min(maxY, bubble.y))
          bubble.vy *= -1
        }
      }
      draw()
      frame = requestAnimationFrame(tick)
    }
    const updateMotion = () => {
      cancelAnimationFrame(frame)
      previousTime = 0
      if (!motion.matches && !document.hidden) frame = requestAnimationFrame(tick)
    }

    resize()
    const observer = new ResizeObserver(resize)
    observer.observe(root)
    updateMotion()
    motion.addEventListener('change', updateMotion)
    document.addEventListener('visibilitychange', updateMotion)
    return () => {
      cancelAnimationFrame(frame)
      observer.disconnect()
      motion.removeEventListener('change', updateMotion)
      document.removeEventListener('visibilitychange', updateMotion)
    }
  }, [])

  return (
    <div ref={rootRef} className="app-backdrop" aria-hidden="true">
      {BUBBLES.map((bubble, index) => (
        <span key={index} className={`ambient-bubble ambient-bubble-${bubble.tone}`} />
      ))}
    </div>
  )
}
