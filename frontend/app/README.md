# ShipCODE SENTINAL — App

Expo SDK 58 / React Native. Giao diện iOS với SF Symbols, native tabs và Liquid Glass khi hệ điều hành hỗ trợ; bản web phục vụ kiểm tra bố cục. Yêu cầu hiện hành ngày 12/12/2026: thêm nhận diện ShipCODE, tổng quan và các luồng tương ứng web. Chỉ sửa `frontend/app/`, dùng một backend API v1 của nhóm.

## Chạy trên iPhone bằng Expo Go

Node **22.13+ trong nhánh 22**; máy đã kiểm dùng 22.22.2. Tại thư mục repo:

```sh
cd frontend/app
nvm use                 # nếu dùng nvm
npm ci                  # lần đầu hoặc khi lockfile đổi
npm run phone
```

Mac và iPhone cùng Wi-Fi/LAN. Dùng Camera iPhone quét QR → mở bằng Expo Go. **Không cần Xcode để dùng Expo Go trên điện thoại thật.** `phone` tự tìm IPv4 LAN, đặt API public tới Metro proxy trên cổng 8081; backend vẫn chỉ bind loopback 8000. Địa chỉ LAN không ghi vào source hoặc file môi trường chung. Nếu có nhiều card mạng có thể đặt `SENTINAL_DEV_HOST`; đổi cổng bằng `SENTINAL_DEV_PORT`.

Backend khởi động riêng theo root README. Với môi trường Mac đã cài dependency/DB:

```sh
cd backend
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Không ghi secret vào frontend. `phone` chỉ kiểm tra kết nối và khởi động Metro, không tạo backend/DB hoặc sửa `.env` của nhóm. Nếu Wi-Fi chặn kết nối giữa thiết bị, cần mạng LAN khác hoặc phương án kết nối được phép; chưa tạo tunnel/public API trong đợt này.

## Chạy trên trình duyệt / simulator

```sh
npm run web             # http://localhost:8081
npm start               # Expo CLI tiêu chuẩn
npm run ios             # iOS Simulator cần Xcode
npm run android         # cần Android SDK/emulator
```

Web dev dùng proxy `/api/v1`; native Simulator mặc định loopback Mac / Android `10.0.2.2`. Điện thoại dùng `npm run phone` như trên, hoặc cấu hình `EXPO_PUBLIC_API_URL` tới API HTTPS truy cập được. Static export cần public API URL khi build hoặc reverse proxy hosting; không có Metro proxy trong `dist`. Không deploy, tạo EAS project hoặc tài nguyên cloud.

## Thiết kế và chức năng

Logo gốc ShipCODE ở góc trái cùng tên SENTINAL; nhấn logo về Tổng quan. Nền trắng/đen, font hệ thống, accent cam chỉ ở nhận diện và dữ liệu biểu đồ, symbol đơn sắc. Bốn tab cấp cao: **Tổng quan – Kiểm tra – Cộng đồng – Thư viện**. Dùng menu/picker/toggle native; form phụ và kết quả dùng stack/sheet. Android/web dùng Material Symbols làm fallback, không gọi đó là SF Symbols.

Bốn trang gốc dùng toolbar native compact cho thương hiệu và nút hệ thống; tiêu đề 34 pt nằm ngay đầu nội dung, khoảng cách các khối 16 pt. Không bật native large-title rỗng phía trên tiêu đề này. Logo ẩn shared glass background; thông báo/hồ sơ dùng native SF Symbol toolbar items, không bọc `GlassView` bên trong nút kính hệ thống. Các form được push vẫn dùng native large title và back navigation. Giữ ScrollView tự điều chỉnh inset, không bù khoảng trắng bằng margin âm hoặc tắt safe area.

- Tổng quan mặc định lấy kết quả trong phiên: thống kê, biểu đồ tương tác 7/14/30 ngày, phân bổ nguy cơ, kiểm tra nhanh và gần đây. Chế độ dữ liệu mẫu có nhãn, tách khỏi kết quả API.
- Bốn module phân tích text/URL/job/ảnh/QR/WAV/MP3 dùng chung API. Bản nháp riêng được giữ khi đổi module/quay lại; có consent, hủy, lỗi, retry và ví dụ synthetic. Không ghi input/ảnh/audio vào storage.
- Kết quả có nguy cơ/bằng chứng/hướng xử lý; chi tiết Phishing, chỉ số tiêu chí Job và âm học Voice khi API cung cấp. Không suy điểm rủi ro ở client, không đổi UNKNOWN/PARTIAL thành SAFE.
- Lịch sử có tìm kiếm không dấu, lọc, xem/xóa có xác nhận và tùy chọn ngừng ghi lịch sử mới. Tối đa 100 kết quả chỉ trong RAM.
- Cộng đồng/Graph/người thân/Gateway/Agents/Logs có các thao tác tương ứng web, được ghi rõ dữ liệu mẫu hoặc hiệu lực trong phiên. CSV tải ở web; native mở sheet chia sẻ file tạm rồi dọn cache. Không giả gửi báo cáo, lời mời, push, email hay thực thi agent.
- Hồ sơ chỉnh được trong phiên; chỉ theme và haptics lưu vào `sentinal.preferences.v1`. Không nhận tài khoản/2FA từ client thay backend; 2FA hiển thị chưa có dịch vụ tài khoản.

Bảng **14 đích web → app**, luồng, trạng thái và dependency: [PARITY.md](PARITY.md). Đây là đối chiếu chức năng UI của web hiện tại, không khẳng định tất cả dịch vụ backend tương lai đã hoạt động.

## Luồng dữ liệu, lỗi và quyền riêng tư

```text
Nhập/chọn tệp → validation → POST /api/v1/analyze → validate response
→ kết quả API → ghi lịch sử RAM nếu bật → thống kê/lọc/xem/chia sẻ
```

JSON cho text/URL/job, multipart một file cho ảnh/QR/audio; không tự đặt Content-Type multipart. Ảnh tin nhắn/job cần đồng ý gửi Google. QR không tự mở URL. Audio mặc định `local_only`; opt-in riêng cho Google. Ví dụ là dữ liệu tự soạn, chỉ gửi khi bấm Kiểm tra; WAV mẫu im lặng không phải benchmark.

Timeout 65 giây, AbortController khi hủy/rời màn, giữ draft khi lỗi kể cả HTTP 200 có status ERROR. Phân biệt lỗi mạng/413/415/422/429/504/schema; không hiện stack/body nội bộ, không retry hoặc chuyển mock ngầm. Bộ chọn tệp có cache hệ điều hành: dọn tệp app sở hữu khi bỏ/thành công/app unmount; asset mẫu đóng gói không bị xóa như tệp picker. OS kill giữa chừng vẫn có thể để cache.

Nhóm bản xem trước dùng state RAM có giới hạn: báo cáo, hồ sơ, người thân, chính sách, phê duyệt và logs. Không có API auth/history/report/contact/gateway/agent được tạo trong đợt này. Chưa thể đồng bộ với dữ liệu web hay thiết bị khác nếu backend chưa cấp các endpoint/quyền tương ứng.

## File chính và trade-off

| File | Vai trò |
| --- | --- |
| `src/app/`, `components/tab-stack.tsx`, `web-dock.tsx` | Bốn tab, stack, sheet và header thương hiệu |
| `screens/overview.tsx`, `scan.tsx`, `library.tsx` | Tổng quan, chọn module, tìm các tính năng |
| `screens/check.tsx`, `result.tsx` | Nhập, trạng thái request và kết quả bốn detector |
| `screens/community.tsx`, `report.tsx`, `graph.tsx`, `contacts.tsx`, `contact-edit.tsx` | Các luồng quản lý an toàn |
| `screens/gateway.tsx`, `agents.tsx`, `logs.tsx` | Bản xem trước AI Defense và CSV |
| `screens/settings.tsx`, `profile.tsx`, `notifications.tsx`, `recent.tsx` | Cá nhân, thông báo và lịch sử phiên |
| `components/ui.tsx`, `workspace-ui.tsx`, `icon.tsx`, `theme/tokens.ts` | Logo, typography, glass, nhóm dữ liệu, symbol và palette |
| `state/app-state.tsx`, `workspace-state.ts` | Trạng thái phiên, draft và hai tùy chọn persist |
| `lib/analysis.ts`, `api.ts`, `media.ts` | Schema, API, validation, hủy/timeout, picker và cleanup |
| `lib/workspace*.ts`, `sample-history.ts`, `samples.ts`, `assets/samples/` | Catalog xem trước, tổng hợp số liệu và ví dụ synthetic |
| `scripts/start-phone.mjs`, `metro.config.js` | Khởi động LAN/Expo Go và proxy dev loopback |

Dùng native layout riêng để giữ trải nghiệm điện thoại; không nhúng web vào WebView. Trade-off là phải duy trì UI app cạnh web và nghiệm thu native riêng. Đối chiếu PageId/catalog bằng unit test để phát hiện thiếu chức năng khi web đổi; seed sao chép có nguồn, không import DOM runtime sang native.

## Kiểm tra và bàn giao

```sh
npm run typecheck
npm run lint
npm test
npx @expo/agent-cli@latest doctor --no-followups
npm run build           # export iOS/Android/web; không tạo IPA/APK
npm audit
npm run preview         # static port 8082
APP_TEST_URL=http://127.0.0.1:8082 npm run test:ui
APP_TEST_URL=http://127.0.0.1:8082 npm run test:states
APP_TEST_URL=http://127.0.0.1:8082 npm run test:features
```

Bài UI dùng Chrome tại macOS; có thể đổi `CHROME_PATH`. API interceptor chỉ trong test, không đóng gói mock vào luồng phân tích. Artifacts/screenshot/report ignored. Sau khi đổi dependency hoặc route, khởi động Metro với `--clear` nếu gặp lỗi graph/cache. Chi tiết số liệu và phần chưa kiểm chứng: [VERIFICATION.md](VERIFICATION.md). Các câu hỏi phản biện và câu trả lời theo đúng phạm vi: [PARITY.md](PARITY.md#cần-nắm-và-câu-hỏi-phản-biện).
