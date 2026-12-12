/** SENTINAL in the ShipCODE two-tone: navy + logo orange. */
export default function Wordmark({ className = '' }: { className?: string }) {
  return (
    <span className={`wordmark whitespace-nowrap ${className}`} aria-label="SENTINAL">
      <span aria-hidden className="wordmark-primary">
        Senti
      </span>
      <span aria-hidden className="wordmark-accent">
        nal
      </span>
    </span>
  )
}
