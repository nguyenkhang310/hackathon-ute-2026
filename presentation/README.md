# ShipCODE SENTINAL — slide thuyết trình dạng web

Deck 17 slide chính + 3 slide phụ lục Q&A, nội dung theo `docs/PRESENTATION_OUTLINE.md`.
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
| Thanh điều khiển | Tự ẩn sau 1,8 giây không rê chuột hoặc khi chuột rời cửa sổ |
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
  (FastAPI `:8000`, web `:5173`, app Expo bản web `:8081`), theo `docs/DEMO_GUIDE.md`
  và `backend/architecture-integration/long/job-scam-manual-test-cases.md` (tin T1, T4, T5).
  Script trong `recording/`: `head.js` + `body-*.js`, ghép bằng `build.sh`; `encode.py` cắt/encode H.264.
- Chỉ cắt thời gian chờ phản hồi, không tăng tốc. Không dùng video để nói về độ trễ.
- Clip giọng nói có tiếng (bản ghi TTS tổng hợp `bao_tai_nan.wav`). Trình duyệt chặn tự phát có tiếng
  khi mở trang lần đầu: khi đó video phát không tiếng và có nút "Bật tiếng"; chuyển slide bằng phím thì có tiếng.
- **Gemini:** key free tier của `gemini-3-flash-preview` chỉ có 20 lượt/ngày và đã hết khi quay. Hai clip
  "Tin nhắn đòi OTP" và "Ảnh chụp đoạn chat" được quay với một backend tạm cổng 8010 chạy cùng source,
  chỉ đổi `GEMINI_MODEL=gemini-3.5-flash` qua biến môi trường (`.env` không đổi); `route8010.js` chuyển
  request của trang web sang backend đó. Trước khi demo trực tiếp phải kiểm tra lại hạn mức key.
- Extension MV3 chạy trong Chromium của Playwright với ID khác máy demo; header `Origin` được đổi qua proxy
  để backend chấp nhận. Popup, logic và phản hồi backend là thật.
- App điện thoại: bản web của chính app Expo (`frontend/app`) trong khung iPhone 15 Pro 393×852;
  chưa quay trên iPhone thật bằng Expo Go.
- Telegram: nội dung trả lời là output thật của `format_result()` gọi API (`recording/telegram_reply.py`);
  khung chat Telegram là mô phỏng.
- Dữ liệu đầu vào đều tổng hợp: URL `.invalid`, ảnh chat và biên lai tự tạo, tin tuyển dụng giả lập T1/T4/T5,
  giọng TTS.
- SENTINAL Live (slide 09): quay bằng `recording/rec-live.js` trên app Expo bản web nối backend có
  `/api/v1/assistant/live` (`gemini-4-live`). Micro là micro giả lập của Chromium phát file WAV câu hỏi
  (giọng TTS tổng hợp `gemini-3.1-flash-tts-preview`, giọng Charon). Âm thanh trợ lý được ghi từ AudioContext
  của trang; lời chào là file `vi-female.mp3` của app phát đúng mốc. `recording/mix-live.sh` ghép tiếng và chỉ
  cắt khoảng chờ trước khi trợ lý nói (app phát giọng khi đã nhận đủ câu trả lời).
