# Bàn giao app — 12/12/2026

Owner: Nguyên Khang. Phạm vi commit: `frontend/app/`. Source backend/web và thay đổi đồng đội được giữ nguyên. Yêu cầu giao app trong phiên này là quyền triển khai mới, thay cho mô tả giữ chỗ native trước đó.

## Đợt chỉnh theo ảnh Apple Music — PASS trên Chrome

- Chuyển sang bốn tab chức năng ở dock dưới: Tin nhắn, Liên kết, Tuyển dụng, Giọng nói; giữ URL cũ qua redirect và bản nháp riêng theo tab.
- Nền trắng/đen, chữ hệ thống, large title, symbol đơn sắc và danh sách separator mảnh. Gỡ dashboard ô màu, banner, Ionicons, gradient và các content card có shadow; kết quả giữ màu đỏ riêng cho cảnh báo/lỗi có ý nghĩa.
- Icon iOS gọi SF Symbols trực tiếp; Android/web là fallback của Expo Symbols. Đã đối chiếu type với SDK đang cài, không dùng hình raster giả SF Symbols.
- Typecheck, lint, **23 unit test**: PASS. Expo Doctor **20/20**. Export iOS/Android/web: PASS; đây là kiểm tra bundle, không phải native runtime.
- `APP_TEST_URL=http://127.0.0.1:8082 npm run test:ui`: **93 checks, 0 runtime errors**. Chín màn hình × sáu kích thước 320/360/390/430/768/1024 px; bốn tab dưới có đúng nhãn và chuyển được; không có bộ chọn chức năng lặp. Kiểm tra thêm validation, API lỗi/giữ draft/thử lại, kết quả PARTIAL/MOCK ở bốn kích thước, bằng chứng, theme và xóa phiên.
- `APP_TEST_URL=http://127.0.0.1:8082 npm run test:states`: **13 checks, 0 runtime errors**. Giới hạn file/consent/QR/audio, hủy và HTTP 200 ERROR giữ draft; thêm bản nháp riêng theo tab và tương thích bốn deep link cũ. Chỉ theme/rung persist. Đã kiểm bốn module + cẩm nang tối và chữ web tăng 150%; CTA cuộn lên trên dock được.
- Đã xem screenshot bốn module, cẩm nang, cài đặt, kết quả, nền tối và chữ lớn. Không có content card màu, icon nền màu, banner hoặc biểu đồ trang trí. Screenshot/report mới dùng tiền tố `apple-` và report `ui-report.json`, `states-report.json` trong thư mục ignored `artifacts/`.
- Dev smoke ở cổng 8081: chín màn hình mở được, không page error; proxy health HTTP 200. Gửi URL synthetic `.invalid` qua giao diện mới, không interceptor: HTTP 200 / RULES_ONLY / PARTIAL / UNKNOWN / Phishing; mở được màn kết quả. Evidence: `artifacts/apple-dev-smoke-report.json` và `apple-live-link-result-390.png`. Ca này kiểm transport/render, không chứng minh chất lượng detector.
- Native simulator/thiết bị vẫn NOT TESTED; máy không có Xcode/simctl. Không dùng screenshot web làm bằng chứng SF Symbols/Liquid Glass native đã chạy.
- Rà mã cuối: fallback lỗi root không gọi component phụ thuộc AppProvider; deep link chỉ nhận bốn giá trị module hợp lệ, tham số khác/đa trị quay về Tin nhắn. Bài trạng thái kiểm cả tên thuộc prototype và query lặp; không chỉ thử đường dẫn đúng.

## Evidence của đợt UI trước (lịch sử, không thay số liệu mới ở trên)

## Đã kiểm tra

- Node 22.22.2. TypeScript strict và ESLint: PASS.
- `npm test`: **23 passed**, gồm boundary input/MIME/size, JSON/multipart/hint, audio consent, chặn SAFE mâu thuẫn, HTTP errors, response sai, cancel/timeout, chia sẻ có nhãn và parity catalog web.
- Expo Doctor: **20/20 PASS**; đã bổ sung peer `expo-linking`.
- Audit sau khi cập nhật minimatch chỉ trong dependency build `@expo/fingerprint`: **0 vulnerabilities** tại lượt kiểm tra. Không dùng `audit fix --force` hoặc hạ Expo.
- Export iOS/Android/web: tạo được Hermes bundles và static routes. Đây là kiểm tra bundle, không phải IPA/APK hoặc native runtime.
- Đã xem screenshot Trang chủ, form nhập, cẩm nang, cài đặt và kết quả; chỉnh CTA tránh sát dock, chữ/vùng bấm và nhãn accessibility cho nút mở bằng chứng.
- `npm ci --dry-run --ignore-scripts`: lockfile được chấp nhận; không coi dry-run là một lần cài sạch thật.

## HTTP thật qua giao diện app

Chạy Chrome 390 × 844, app Metro proxy → backend local đang chạy. Dữ liệu đều tự soạn hoặc fixture synthetic của repo, không có thông tin cá nhân thật. Không dùng interceptor cho các ca này.

| Input | HTTP | Kết quả quan sát |
| --- | --- | --- |
| Text xin OTP tự soạn | 200 | REAL / DANGEROUS, Scam Assistant; app mở được kết quả |
| Ảnh synthetic `otp_request.png` | 200 | REAL / ANALYZED / DANGEROUS, Scam Assistant; chọn file + đồng ý ảnh qua UI |
| Tin tuyển dụng yêu cầu phí tự soạn | 200 | REAL / PARTIAL / SUSPICIOUS, Job Scam; app giữ nhãn chưa hoàn tất |
| URL `.invalid` | 200 | RULES_ONLY / PARTIAL / UNKNOWN, Phishing; không suy thành an toàn |
| Ảnh QR synthetic `qr-mau.png` | 200 | RULES_ONLY / PARTIAL / UNKNOWN, Phishing; app mở kết quả chung |
| WAV synthetic im lặng 2,5 giây | 200 | UNKNOWN / NEED_REVIEW, `SILENT_OR_TOO_QUIET`; app trình bày giới hạn, không xác nhận giọng thật/giả |

Các ca ít này chứng minh transport/render, không phải benchmark detector. Chưa kết luận DB, nguồn cảnh báo hoặc model luôn sẵn sàng chỉ từ health/HTTP 200.

## Kiểm tra giao diện — PASS trên Chrome

- **69 checks**, **0 runtime errors** trên bản production static tại cổng 8082: sáu màn hình × sáu kích thước 320/360/390/430/768/1024 px, bốn chế độ nhập, kết quả ở bốn kích thước, tìm kiếm, validation, lỗi API/giữ draft/thử lại, PARTIAL/MOCK, mở bằng chứng/giới hạn, chuyển tab, đổi theme và xóa kết quả.
- **11 checks**, **0 runtime errors** ở bài trạng thái: CTA nằm trên dock ở 390×844, chặn tệp sai MIME/quá 10 MiB, đồng ý ảnh, tên file dài, kết quả không tồn tại sau reload, QR không nhận nhãn gửi ảnh Google, audio opt-in mặc định tắt, cancel, response HTTP 200 nhưng status ERROR vẫn giữ draft, chỉ theme/rung persist, ba màn tối và chữ web tăng 150% vẫn cuộn được tới CTA.
- Dev smoke sau làm sạch cache: sáu trang mở được, không page error; proxy health HTTP 200. Lỗi `Requiring unknown module` lúc cài thêm dependency đã được xử lý bằng dừng Metro và khởi động lại với `--clear`. Bài kiểm tra cuối chạy trên production để tránh coi hot reload là bằng chứng release.
- Proxy local kiểm Origin trước khi chuyển tiếp: cùng host/port trả health 200, Origin localhost ở cổng khác bị từ chối 403 với error code an toàn. Cấu hình này là proxy phát triển, không thay auth hoặc chính sách triển khai backend.
- Navigator giữ header của tab không hoạt động ở trạng thái inert. Bài test chờ Home hoạt động và chọn đúng header; không force-click, gỡ assertion hoặc bỏ qua lỗi runtime.

## Chưa kiểm chứng / cần bàn giao

- Máy chỉ có Command Line Tools, không có Xcode/simctl. Chưa chạy iOS Simulator, iPhone, Android Emulator/điện thoại hoặc release build; chưa kiểm native camera, Dynamic Type, native glass, haptic, bàn phím và gesture trên thiết bị.
- Điện thoại thật cần API HTTPS/host phù hợp. Đợt này không đổi backend mạng/CORS/TrustedHost, không deploy hoặc tạo tài nguyên EAS/cloud.
- Audio đã thử trường hợp silence/error qua API thật. Chưa gửi bản ghi giọng nói thật sang ASR hoặc đánh giá tiếng Việt; không lấy synthetic silence làm bằng chứng chất lượng model.
- Bộ chọn tệp có cache tạm do hệ điều hành/module tạo. App giải phóng tệp cache thuộc picker/blob URI khi bỏ/chuyển loại/thành công/unmount; không xóa tệp gốc trong thư viện. Không cam kết dọn được cache nếu hệ điều hành kill tiến trình giữa chừng.
- Theme/rung được ghi nhớ; draft/results không persist. Muốn có history lâu dài cần thiết kế privacy/auth/backend riêng.

## Cách đối chiếu kết quả kiểm tra

Report tự động: `artifacts/ui-report.json`, `states-report.json`, `dev-smoke-report.json`. Evidence HTTP: `artifacts/live-text-summary.json`, `live-modes-summary.json`, `live-audio-summary.json`; screenshot tên `result-live-*`. Những file này ở local và ignored để không xuất bản nội dung thử qua Git. Chạy lại các lệnh trong README để có evidence mới ở môi trường khác.
