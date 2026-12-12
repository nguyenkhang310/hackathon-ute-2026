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

/** Single-select filter chips. */
export default function Segmented<T extends string>({ value, onChange, options, label, disabled, size = 'md', className = '' }: Props<T>) {
  const h = size === 'sm' ? 'min-h-11 px-3.5 py-2 text-[15px]' : 'min-h-11 px-4 py-2 text-[16px]'
  return (
    <div role="group" aria-label={label} className={`seg ${className}`}>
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
            className={`inline-flex shrink-0 items-center gap-1.5 rounded-lg font-medium whitespace-nowrap transition-colors ${h} ${
              on ? 'is-selected border border-transparent text-ink' : 'border border-[#c4c7c5] text-subtle hover:bg-hover'
            }`}
          >
            {on && !Icon && (
              <span className="msym text-orange" style={{ fontSize: 16 }}>
                check
              </span>
            )}
            {Icon && <Icon className="size-4" />}
            {o.label}
          </button>
        )
      })}
    </div>
  )
}
