import { useLayoutEffect, useRef } from 'react'

export default function AnimatedBackground() {
  const rootRef = useRef<HTMLDivElement>(null)
  const glowRef = useRef<HTMLSpanElement>(null)

  useLayoutEffect(() => {
    const root = rootRef.current
    const glow = glowRef.current
    if (!root || !glow) return
    const motion = window.matchMedia('(prefers-reduced-motion: reduce)')
    let width = 0
    let height = 0
    let diameter = 0
    let x = 0
    let y = 0
    let vx = 42
    let vy = 30
    let initialized = false
    let frame = 0
    let previousTime = 0

    const draw = () => {
      glow.style.transform = `translate3d(${x}px, ${y}px, 0)`
    }
    const resize = () => {
      width = root.clientWidth
      height = root.clientHeight
      diameter = Math.min(900, Math.min(width, height) * 0.9)
      const maxX = Math.max(0, width - diameter)
      const maxY = Math.max(0, height - diameter)
      x = initialized ? Math.min(x, maxX) : maxX * 0.45
      y = initialized ? Math.min(y, maxY) : maxY * 0.55
      glow.style.width = `${diameter}px`
      glow.style.height = `${diameter}px`
      initialized = true
      draw()
    }
    const tick = (time: number) => {
      const elapsed = previousTime ? Math.min((time - previousTime) / 1000, 0.05) : 0
      previousTime = time
      const speed = width < 640 ? 0.7 : 1
      x += vx * elapsed * speed
      y += vy * elapsed * speed
      const maxX = Math.max(0, width - diameter)
      const maxY = Math.max(0, height - diameter)
      if (x < 0 || x > maxX) {
        x = Math.max(0, Math.min(maxX, x))
        vx *= -1
      }
      if (y < 0 || y > maxY) {
        y = Math.max(0, Math.min(maxY, y))
        vy *= -1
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
      <span ref={glowRef} className="ambient-glow" />
    </div>
  )
}
