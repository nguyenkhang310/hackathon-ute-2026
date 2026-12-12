import I from '../icons'

interface Props {
  value: string
  onChange: (v: string) => void
  placeholder: string
  label: string
  className?: string
}

export default function SearchField({ value, onChange, placeholder, label, className = '' }: Props) {
  return (
    <label className={`well flex h-12 min-w-0 items-center gap-2 rounded-full px-3.5 ${className}`}>
      <span className="sr-only">{label}</span>
      <I.Search className="size-4 shrink-0 text-muted" />
      <input
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="h-full min-w-0 flex-1 bg-transparent text-[16px] text-ink placeholder:text-[#98a2b3] [&::-webkit-search-cancel-button]:hidden"
      />
      {value && (
        <button type="button" onClick={() => onChange('')} aria-label="Xóa tìm kiếm" className="icon-btn shrink-0 text-muted">
          <I.Xmark className="size-4" />
        </button>
      )}
    </label>
  )
}
