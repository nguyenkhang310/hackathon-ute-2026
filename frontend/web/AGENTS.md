# ShipCODE SENTINAL — Frontend web

Kế thừa root `AGENTS.md`. **Owner: Nguyên Khang. Task: NK-01, NK-03, NK-04.**

Đọc [API](../../docs/api.md), [quyết định kỹ thuật](../../docs/decisions.md) và fixture JSON trong `docs/examples/`.

- React/TypeScript/Vite, responsive trước; dependency/lockfile chỉ trong workspace web. Đã nhập giao diện prototype, dùng npm và package-lock.json; các màn hình phụ vẫn là dữ liệu minh họa.
- Backend URL qua `VITE_API_BASE_URL`, chỉ public config. NK-01 cấu hình `/api` proxy local sang `http://127.0.0.1:8000`; production dùng route/API URL đã xác minh.
- JSON cho text/url/job, multipart image/qr/audio. Một màn hình kết quả chung; mode/status/risk là ba khái niệm riêng.
- Fixture phải hiện MOCK/dữ liệu giả lập. Không suy ra kết quả từ tab đang chọn, không tự tính risk khác backend.
- Loading/error/empty/retry/partial/unknown phải có hướng xử lý; hiển thị tối đa 3 lý do và 3 khuyến nghị, evidence đã mask.
- Không cache dữ liệu nhạy cảm vào localStorage/service worker; không nhận key Gemini ở client; render user content dạng text, không HTML không tin cậy.
- Giữ đúng branding **ShipCODE SENTINAL**. Phối hợp với owner khi thay đổi API dùng chung với app hoặc bot.
- Khi bàn giao, ghi lệnh build/typecheck/lint/test thực chạy và browser/device đã thử.
