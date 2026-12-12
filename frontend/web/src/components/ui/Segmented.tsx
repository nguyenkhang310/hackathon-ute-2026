import type { IconType } from '../icons'

interface Option<T extends string> {
  value: T
  label: string
  icon?: IconType
}

interface Props<T extends string> {
  value: T
  onChange: (v: T) => void
  options: Option<T>[]
  label: string
  disabled?: boolean
  size?: 'sm' | 'md'
  className?: string
}

/** Single-select pill toggle (same look as the ScamGraph source switch). */
export default function Segmented<T extends string>({ value, onChange, options, label, disabled, size = 'md', className = '' }: Props<T>) {
  const h = size === 'sm' ? 'min-h-9 px-3.5 text-[15px]' : 'min-h-10 px-4 text-[16px]'
  return (
    <div role="group" aria-label={label} className={`seg-pill ${className}`}>
      {options.map((o) => {
        const on = o.value === value
        const Icon = o.icon
        return (
          <button
            key={o.value}
            type="button"
            aria-pressed={on}
            disabled={disabled}
            onClick={() => onChange(o.value)}
            className={`seg-pill-item ${h} ${on ? 'is-on' : ''}`}
          >
            {Icon && <Icon className="size-4" />}
            {o.label}
          </button>
        )
      })}
    </div>
  )
}
