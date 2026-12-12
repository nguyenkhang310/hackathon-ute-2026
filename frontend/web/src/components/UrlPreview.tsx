import { useDeferredValue } from "react";

/** Local visual breakdown. The backend remains responsible for URL risk checks. */
export default function UrlPreview({ value }: { value: string }) {
  const input = useDeferredValue(value.trim());
  let url: URL;
  try {
    url = new URL(input);
    if (!["http:", "https:"].includes(url.protocol) || !url.hostname) return null;
  } catch {
    return null;
  }

  const parts = [
    { kind: "scheme", label: "Giao thức", text: `${url.protocol}//` },
    { kind: "domain", label: "Tên miền", text: url.hostname },
    ...(url.port ? [{ kind: "port", label: "Cổng", text: `:${url.port}` }] : []),
    ...(url.pathname !== "/" ? [{ kind: "path", label: "Đường dẫn", text: url.pathname }] : []),
    ...(url.search ? [{ kind: "query", label: "Tham số", text: "?…" }] : []),
    ...(url.hash ? [{ kind: "fragment", label: "Vị trí trong trang", text: "#…" }] : []),
  ];

  return (
    <div className="url-live" aria-label="Các phần của liên kết" dir="ltr">
      {parts.map((part, index) => (
        <div
          className={`url-token url-token-${part.kind}`}
          key={part.kind}
          style={{ animationDelay: `${index * 55}ms` }}
        >
          <span className="url-token-text">{part.text}</span>
          <span className="url-token-label">{part.label}</span>
        </div>
      ))}
    </div>
  );
}
