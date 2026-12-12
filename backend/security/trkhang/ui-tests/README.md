# UI tests (Playwright) — Trung Khang

Chạy với backend `:8000` (rules-only, khởi động mới) và Vite `:5173`, từ một thư mục đã
`npm i playwright && npx playwright install chromium`:

| Script | Kiểm tra |
| --- | --- |
| `app-functional.e2e.mjs <dir>` | Bấm thật 27 mục trên toàn app (14 trang, thanh trên, sidebar, điện thoại). `HEADED=1` để xem trình duyệt. |
| `layout-zoom-audit.mjs <dir>` | 14 trang × 7 kích thước (desktop, thu phóng 125/150/200%, tablet, điện thoại 390/360): tràn ngang, phần tử lòi khỏi màn hình, trang không render, lỗi JS; gom chữ dài để soát. |
| `../../../app/modules/ai_defense/ai_defense_ui.e2e.mjs <dir>` | Luồng AI Defense 27 kiểm tra. |

Dữ liệu dùng trong test là tổng hợp; không gọi Gemini.
| `app-mobile.e2e.mjs <dir>` | App Expo (web, khung iPhone 393×852): AI Defense trên Tổng quan, phân tích thật → thẻ gợi ý → duyệt trên app → web thấy `APPROVED/EXECUTED` cùng mã liên kết, Gateway chặn/che, các tab không tràn. Cần `npx expo start --web --port 8081` (không đặt `CI=1`, nếu không Metro không theo dõi file). |
