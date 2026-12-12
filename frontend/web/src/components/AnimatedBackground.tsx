import { useLayoutEffect, useRef } from 'react'

const GLOWS = [
  { side: 'left', x: 0.01, y: 0.92, size: 0.72, vx: 112, vy: -72 },
  { side: 'right', x: 0.99, y: 0.06, size: 0.64, vx: -98, vy: 82 },
]

export default function AnimatedBackground() {
  const rootRef = useRef<HTMLDivElement>(null)

  useLayoutEffect(() => {
    const root = rootRef.current
    if (!root) return
    const elements = [...root.querySelectorAll<HTMLElement>('.ambient-glow')]
    const glows = GLOWS.map((seed, index) => ({
      ...seed, x: 0, y: 0, diameter: 0, element: elements[index],
    }))
    const motion = window.matchMedia('(prefers-reduced-motion: reduce)')
    let width = 0
    let height = 0
    let initialized = false
    let frame = 0
    let previousTime = 0

    const draw = () => {
      for (const glow of glows) {
        glow.element.style.transform = `translate3d(${glow.x}px, ${glow.y}px, 0)`
      }
    }
    const resize = () => {
      width = root.clientWidth
      height = root.clientHeight
      for (const [index, glow] of glows.entries()) {
        glow.diameter = Math.min(780, Math.min(width, height) * GLOWS[index].size)
        const maxX = Math.max(0, width - glow.diameter)
        const maxY = Math.max(0, height - glow.diameter)
        glow.x = initialized ? Math.min(glow.x, maxX) : maxX * GLOWS[index].x
        glow.y = initialized ? Math.min(glow.y, maxY) : maxY * GLOWS[index].y
        glow.element.style.width = `${glow.diameter}px`
        glow.element.style.height = `${glow.diameter}px`
      }
      initialized = true
      draw()
    }
    const tick = (time: number) => {
      const elapsed = previousTime ? Math.min((time - previousTime) / 1000, 0.05) : 0
      previousTime = time
      const speed = width < 640 ? 0.7 : 1
      for (const glow of glows) {
        glow.x += glow.vx * elapsed * speed
        glow.y += glow.vy * elapsed * speed
        const maxX = Math.max(0, width - glow.diameter)
        const maxY = Math.max(0, height - glow.diameter)
        if (glow.x < 0 || glow.x > maxX) {
          glow.x = Math.max(0, Math.min(maxX, glow.x))
          glow.vx *= -1
        }
        if (glow.y < 0 || glow.y > maxY) {
          glow.y = Math.max(0, Math.min(maxY, glow.y))
          glow.vy *= -1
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
      {GLOWS.map(glow => (
        <span key={glow.side} className={`ambient-glow ambient-glow-${glow.side}`} />
      ))}
    </div>
  )
}
