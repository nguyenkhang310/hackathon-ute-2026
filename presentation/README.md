# ShipCODE SENTINAL — slide thuyết trình dạng web

Deck 13 slide chính + 3 slide phụ lục Q&A, nội dung theo `docs/PRESENTATION_OUTLINE.md`.
Khung 1920×1080 tự co giãn theo màn hình; video demo gắn trong slide, tự phát khi sang slide.

## Chạy và build

```powershell
cd presentation
npm ci
npm run dev        # http://127.0.0.1:5180
npm run build      # typecheck + build ra dist/
```

Không cần backend khi trình chiếu: mọi video/ảnh nằm trong `public/`.

## Điều khiển khi trình chiếu

| Phím / nút | Tác dụng |
| --- | --- |
| → ← Space PageUp/PageDown, vuốt trên điện thoại | Sang / lùi slide |
| Bấm vào laptop/điện thoại | Phóng to phẳng video để đọc rõ; bấm lại hoặc Esc để thu |
| Bấm một mục 01/02/03 | Nhảy tới đoạn demo đó |
| K | Dừng / phát demo của slide hiện tại |
| G | Lưới tất cả slide |
| N | Ghi chú người nói (lời thuyết trình lấy từ outline) |
| P | Mở cửa sổ chế độ người nói (slide hiện tại, slide kế, ghi chú, đồng hồ theo kế hoạch 10 phút); hai cửa sổ đồng bộ |
| F | Toàn màn hình |
| PDF | Mở `#print`, in/lưu PDF khổ 1920×1080 (bản tĩnh, video thay bằng ảnh) |

Đường dẫn trực tiếp: `#slides/5`, `#presenter/5`, `#print`.

## Deploy lên Vercel

Dự án Vercel trỏ **Root Directory = `presentation`**; framework Vite, build `npm run build`,
output `dist` (đã khai báo trong `vercel.json`, kèm `noindex` và cache cho `/demo/*`).
Hoặc từ thư mục này: `npx vercel` (preview) rồi `npx vercel --prod`.

## Video demo được làm thế nào

- Quay ngày 13/12/2026 bằng Playwright MCP trên hệ thống chạy thật ở máy local
  (FastAPI `:8000`, web `:5173`, `AI_PROVIDER=gemini`), thao tác theo `docs/DEMO_GUIDE.md`.
  Script trong `recording/`: `head.js` (con trỏ giả, hiệu ứng click, cuộn mượt, mốc thời gian)
  + `body-*.js` cho từng clip, ghép bằng `build.sh`; `encode.py` cắt/encode H.264.
- **Chỉ cắt thời gian chờ, không tăng tốc.** Clip có đoạn cắt hiện nhãn
  “⏩ Đã cắt N giây chờ …” đúng lúc nối (OCR/Gemini 10,2 s; Job 3,5/5 s; Ishiki 4,1 s; mobile 12,6 s).
  Không dùng video để nói về độ trễ.
- Extension MV3 chạy trong Chromium của Playwright với ID khác máy demo; header `Origin`
  được proxy về origin web đã cấu hình để backend chấp nhận. Popup, logic và phản hồi backend là thật.
- Slide 05: nội dung trả lời Telegram là output thật của `_infer_module_hint()` + `format_result()`
  gọi API local (`recording/telegram_reply.py`); khung chat Telegram là mô phỏng, không quay app Telegram.
- Slide 06: clip điện thoại là web responsive 390×844, chưa phải Expo Go trên máy thật.
- Dữ liệu đầu vào đều tổng hợp: URL `.invalid`, `receipt-synthetic.png`, câu OTP/tuyển dụng tự viết,
  `voice_conversion_01.wav` (VSASV, chỉ hiển thị giao diện, video không có tiếng).
