# ShipCODE SENTINAL — App

Ứng dụng Expo / React Native, triển khai theo yêu cầu Nguyên Khang ngày 12/12/2026. Dùng chung backend và API v1 với web; toàn bộ thay đổi của đợt app nằm trong thư mục này. Không sửa repo TTS, backend, web hoặc tài liệu tích hợp của session Voice.

## Chạy local

Node 22.13 trở lên trong nhánh Node 22; máy kiểm tra dùng **22.22.2**. Có `.nvmrc` và một npm lockfile riêng.

```sh
cd frontend/app
nvm use                 # nếu dùng nvm
npm ci
npm run web             # http://localhost:8081
```

Backend chung chạy riêng ở `127.0.0.1:8000` theo hướng dẫn root repo. Metro proxy `/api/v1/*` về backend này trong môi trường phát triển. Proxy không tạo nghiệp vụ/backend thứ hai và không có trong static export.

```sh
npm start               # mở bằng Expo Go, cùng mạng với máy phát Metro
npm run ios             # cần Xcode và iOS Simulator trên Mac
npm run android         # cần Android SDK/emulator
```

Điện thoại thật cần **backend HTTPS truy cập được từ thiết bị**, do owner backend cấu hình host, mạng và quyền truy cập. Sao chép `.env.example` thành `.env.local`, đặt `EXPO_PUBLIC_API_URL` gồm hậu tố `/api/v1`, rồi khởi động lại Metro. Không dùng `127.0.0.1` trên điện thoại để trỏ tới Mac. URL mặc định native dành cho iOS Simulator cùng Mac / Android Emulator (`10.0.2.2`); backend phải cho phép host tương ứng. Chưa nghiệm thu điện thoại thật, chưa deploy và chưa tạo EAS project.

Static web cần `EXPO_PUBLIC_API_URL` hợp lệ khi build, hoặc reverse proxy `/api/v1` trên hosting. Không có key, token, DSN hoặc cấu hình AWS trong app.

## Giao diện và chức năng

- **Bốn tab dưới:** Tin nhắn, Liên kết, Tuyển dụng, Giọng nói. Mở app vào thẳng Tin nhắn; mỗi tab giữ bản nháp riêng trong RAM. Không có dashboard ô màu hoặc bộ chọn chức năng lặp phía trên.
- **Nhập nội dung:** text/URL, PNG/JPEG, chụp ảnh, WAV/MP3. Có giới hạn dung lượng/ký tự, đồng ý xử lý ảnh, loading, hủy, lỗi và thử lại. Khi lỗi giữ bản nháp; khi thành công xóa bản nháp và giải phóng tệp tạm của picker.
- **Kết quả:** giữ nguyên risk/status/mode từ backend; tối đa ba lý do, ba khuyến nghị, bằng chứng và điều kiện đối chiếu. Có chi tiết Phishing và Voice khi API trả về, nguồn tham khảo, sao chép và chia sẻ. Không tạo điểm rủi ro ở client.
- **Nút Thêm:** mở Gần đây, Cẩm nang và Cài đặt. Cẩm nang có sáu chủ đề, tìm kiếm có/không dấu, bài viết và nguồn đúng chủ đề. Đường dẫn nguồn cố định từ catalog, không tự mở liên kết người dùng gửi.
- **Cài đặt:** hệ thống/sáng/tối, rung và xóa kết quả phiên. Chỉ hai tùy chọn `theme`, `haptics` được lưu vào `sentinal.preferences.v1`; input, ảnh, audio và kết quả không ghi vào AsyncStorage/localStorage.

Theo ảnh tham chiếu Apple Music người dùng cung cấp: nền trắng/đen, typography hệ thống, tiêu đề lớn 34 pt, biểu tượng đơn sắc, hàng danh sách với separator mảnh và nhiều khoảng trắng. Bỏ các ô icon màu, banner, gradient, viền nét đứt, shadow của content card và font thương hiệu trang trí khỏi màn hình chính. Chỉ cảnh báo nguy cơ cao/lỗi dùng màu đỏ mang nghĩa trạng thái. Tên **ShipCODE SENTINAL** giữ nguyên; logo nguồn được bảo toàn trong assets, không dùng làm đồ họa trang trí cho form.

iOS dùng **NativeTabs** bốn mục và **SF Symbols thật** qua `expo-symbols`, kiểu monochrome/regular; native large title và `@expo/ui` cho picker/toggle. Đã gỡ Ionicons khỏi component icon. Expo dùng Material Symbols làm fallback trên Android/web; không gọi fallback là SF Symbols. `expo-glass-effect` có guard API, fallback và Reduce Transparency. Bản web dùng dock kính mờ; hiệu ứng web không chứng minh Liquid Glass native đã được kiểm tra trên thiết bị.

## Input → output và lỗi

```text
Nhập/chọn tệp → validation client → POST /api/v1/analyze
→ validation response → risk / evidence / action / limitation
→ giữ tối đa 10 kết quả trong RAM của phiên đang mở
```

JSON cho text/URL/job; multipart một file cho ảnh/QR/audio. Dùng `source=manual`, `language=vi`, hint phù hợp. Không đặt Content-Type thủ công cho multipart. QR gửi ảnh để backend giải mã, không tự mở URL. Ảnh tin nhắn/tuyển dụng chỉ gửi sau khi đồng ý xử lý qua Google.

Voice theo [contract của session backend](../../backend/app/modules/voice_scam/API.md): `audio_processing=local_only` mặc định; `external_ai` chỉ khi bật tùy chọn riêng. Không gửi text nhập kèm làm transcript, không đổi logit thành phần trăm hoặc khẳng định giọng thật/giả. Chọn WAV/MP3 thay vì ghi âm M4A không được backend hỗ trợ. Giới hạn backend: 2–60 giây, 10 MiB.

Request có timeout 65 giây và AbortController; rời màn hình hoặc bấm Hủy sẽ hủy transport. Phân biệt 413/415/422/429/504, lỗi mạng và response sai schema. Không hiện body/stack của lỗi server, không tự retry và không chuyển sang mock khi lỗi. Mức `SAFE` không được chấp nhận nếu status/mode/signals mâu thuẫn với contract.

## File chính và lựa chọn kỹ thuật

| File / nhóm file | Vai trò |
| --- | --- |
| `src/app/` | Route, native stack/tab, modal kết quả/cài đặt và not-found |
| `src/screens/` | Form dùng chung cho bốn module, kết quả, cẩm nang, bài viết, gần đây và cài đặt |
| `src/components/` | Chữ, nút, glass, dock web, toggle và hàng kết quả dùng chung |
| `src/theme/tokens.ts` | Bảng màu đơn sắc sáng/tối, màu lỗi, spacing, radius và shadow của glass |
| `src/lib/analysis.ts`, `api.ts` | Contract Zod, validation, JSON/multipart, lỗi, hủy, timeout và chia sẻ |
| `src/lib/media.ts` | Picker/camera và giải phóng blob URI/tệp cache thuộc picker |
| `src/lib/routes.ts` | Đường dẫn riêng cho bốn module; giữ tương thích `/check?kind=...` |
| `src/lib/scam-knowledge.json` | Catalog trình bày bằng chứng, cùng phiên bản web; test phát hiện drift |
| `src/state/app-state.tsx` | Theme/accessibility, hai tùy chọn không nhạy cảm và kết quả chỉ trong RAM |
| `metro.config.js` | Proxy loopback dành cho phát triển web |
| `assets/brand/`, `scripts/build-brand.mjs` | Logo gốc, font/OFL, icon app SVG và raster có thể dựng lại |
| `tests/analysis.test.ts`, `scripts/check-ui.mjs` | Kiểm tra contract/transport và giao diện trình duyệt |

Tham khảo app Expo trong `aws-multilingual-tts` ở cách tổ chức shell, glass, safe area và theme. App SENTINAL có source và dependency riêng, không mang theo TTS, AWS, tài khoản hoặc nghiệp vụ không liên quan. Native UI được viết lại cho điện thoại để giữ layout gọn; dùng API hiện có thay vì tạo backend riêng. Trade-off: duy trì UI app bên cạnh web và phải nghiệm thu native riêng.

## Kiểm tra

```sh
npm run typecheck
npm run lint
npm test
npx @expo/agent-cli@latest doctor --no-followups
npm run build           # export bundle iOS, Android và web; không tạo IPA/APK
npm audit
npm run test:ui         # cần app web đang chạy; mặc định dùng Chrome trên macOS
npm run test:states     # consent, cancel, lỗi nghiệp vụ, persistence, chữ lớn
```

`CHROME_PATH` và `APP_TEST_URL` cho phép đổi browser/URL của bài UI test. Test chặn API bằng dữ liệu synthetic chỉ trong tiến trình kiểm thử, không đóng gói mock vào sản phẩm. Screenshot/report nằm trong `artifacts/` và không commit.

Để rà bản production: sau build, chạy `npm run preview`, rồi `APP_TEST_URL=http://127.0.0.1:8082 npm run test:ui` và tương tự với `test:states`. Preview static không có Metro proxy; muốn gọi API thật trên bản đó cần cấu hình public API/reverse proxy như mục trên. Nếu thêm dependency khi Metro đang chạy và gặp `Requiring unknown module`, dừng server rồi `npm run web -- --clear` trước khi tiếp tục.

Kết quả đã chạy và giới hạn được ghi tại [VERIFICATION.md](VERIFICATION.md). Bản export không thay cho thử trên Expo Go, iPhone/Android hoặc build release.

## Điểm cần nắm khi phản biện

1. **App có tự kết luận lừa đảo không?** Không. API quyết định `risk_level`; client validate contract và trình bày bằng chứng. Ước lượng ML/logit âm thanh không thay risk.
2. **Liquid Glass có chạy trên mọi máy không?** Native glass cần iOS/API hỗ trợ. Máy khác dùng bề mặt dự phòng; Reduce Transparency dùng nền đặc. Mới kiểm tra layout trên browser và bundle native, chưa kiểm chứng cảm giác/hiệu năng trên thiết bị.
3. **Lưu gì trên điện thoại, gửi gì ra ngoài?** Chỉ ghi nhớ theme/rung; kết quả giữ trong RAM. Ảnh cần đồng ý trước khi gửi Google; bản ghi mặc định local trên backend. Không tuyên bố ảnh đã che PII chỉ vì đã bỏ metadata.
