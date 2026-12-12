# Bàn giao app — 12/12/2026

Owner: Nguyên Khang. Phạm vi commit: `frontend/app/`. Source backend/web và thay đổi đồng đội được giữ nguyên. Yêu cầu giao app trong phiên này là quyền triển khai mới, thay cho mô tả giữ chỗ native trước đó.


## Đợt chuyển bố cục SellerPilot sang SENTINAL — hiện hành

- Chép bố cục từ mẫu người dùng cung cấp, giữ thanh dưới, hình học dock, chat/composer/drawer và typography. Đổi nhãn sang SENTINAL; ảnh robot mới là nút Trợ lý. HCMUTE làm avatar app và web. Kính gọi lại Glass của repo.
- Typecheck và export iOS/Android/web PASS. App: 25 unit test PASS. Web: build và 79 test PASS. Chrome: `npm run test:template` có **32 checks PASS**, 0 page errors, năm tab ở 320/360/390/430/768/1024 px, tìm/chọn đúng form, đóng sheet, chat giữ composer và thử lại khi API 503, đổi nền tối.
- Đã xem ảnh Tổng quan và Trợ lý: mẫu được dùng trực tiếp, không dùng phiên bản tự thiết kế đầu lượt. Không lấy số 117/22/6/8 của phiên bản đã bỏ làm kết quả nghiệm thu đợt này.
- `npm run lint` hiện còn **10 errors, 14 warnings** trong mã chuyển từ mẫu (refs/effect và namespace audio). Chưa coi lint là PASS; không tắt rule. Các vấn đề Animated.Value phổ biến đã chuyển sang lazy state để giữ đối tượng ổn định.
- Đợt cài dependency phục vụ UI mẫu báo 3 moderate advisories; chưa áp dụng audit fix --force. Chưa kiểm native trên điện thoại/Simulator; export không chứng minh Liquid Glass, bàn phím hoặc camera thực tế.
- API bán hàng/auth/Live từ mẫu không hoạt động. Chat text được chuyển sang API phân tích SENTINAL; hội thoại RAM, các nghiệp vụ backend không bị sửa. Native Live là phần chưa nối, không phải tính năng đã hoàn tất.

## Khôi phục giao diện cũ và ổn định form nhập liệu

- Giữ logo ShipCODE, SF Symbols đơn sắc, Liquid Glass và các khối bo góc 22 pt của bản trước. Trang Tổng quan trở lại với lưới kiểm tra nhanh, thống kê phiên và kết quả gần đây. Thanh dưới có Tổng quan, Kiểm tra, Lịch sử, Thư viện; Cẩm nang nằm trong Thư viện. Không khôi phục dữ liệu mẫu hoặc các phần bản xem trước.
- `screens/overview.tsx`, `scan.tsx`, `library.tsx` sắp xếp nội dung; `components/ui.tsx` dùng lại Group của thiết kế cũ. Các form chuyển vào stack Kiểm tra có anchor `/scan`, Cẩm nang có anchor `/library`. Nút quay lại, tab và các deep link tiếp tục hoạt động.
- `screens/check.tsx` giữ khung nhập nhiều dòng 176 pt, cuộn trong ô và điều chỉnh chiều cao theo cỡ chữ hệ thống. Bộ đếm luôn chiếm chỗ. Tắt large title ở form và đặt `Stack.Screen` ngoài chu kỳ render từng ký tự. Giữ một cơ chế keyboard inset native trên iOS, không thêm handler cuộn theo focus hoặc animation bàn phím. Bản nháp, validation, consent, hủy và xử lý lỗi API giữ nguyên.
- Typecheck, lint, **25 unit test** và export iOS/Android/web thành công. Chrome có **105 kiểm tra giao diện**, **22 kiểm tra trạng thái** và **6 kiểm tra luồng PASS**, 0 runtime errors. Ma trận 11 màn ở sáu độ rộng 320–1024 px và bốn tab. Chín ca mới kiểm ba ô Tin nhắn/Tuyển dụng/Liên kết ở 320/390/430 px, nhập dài, focus/blur lặp, di chuyển con trỏ và xóa hết; chiều cao và khoảng cách đến nút gửi ổn định, văn bản nhiều dòng cuộn trong ô.
- Đã xem ảnh Tổng quan sáng/tối, form Tin nhắn và Thư viện trên Chrome. Bàn phím, caret và khoảng cách khi mở bàn phím trên **iPhone chưa được agent kiểm chứng trực tiếp**; người dùng đã chọn tự kiểm tra Expo Go. Không xem ảnh Chrome hoặc export là bằng chứng native.

Điểm cần nắm khi bàn giao: ô nhập dài cuộn ở đâu? Trong editor, nên các nút phía dưới giữ nguyên vị trí trong bố cục. Vì sao dùng header gọn? Để thao tác focus không đồng thời làm tiêu đề lớn co lại. Kiểm thử Chrome chứng minh gì? Các khung và điều hướng web ổn định; thao tác bàn phím iOS vẫn cần kiểm tra trên thiết bị.

## Bố cục Kiểm tra, Lịch sử, Cẩm nang — đợt trước, đã thay thế

- Trang đầu mở thẳng một nhóm bốn loại kiểm tra. Bốn form mở trong stack Kiểm tra. Nút Cài đặt cạnh logo và lối vào bài xử lý chuyển tiền đều hoạt động từ trang đầu.
- Các trang mô phỏng, thống kê mẫu và tệp ví dụ đã được gỡ khỏi app. Lịch sử dùng response của phiên. Bộ lọc và thao tác xóa mở khi người dùng cần. Màn kết quả đưa hướng xử lý lên ngay sau nhãn nguy cơ và giữ mode/trạng thái từ API.
- `npm test` có **25 unit test PASS**. Typecheck, lint và export iOS/Android/web đều thành công.
- Chrome với bản export ở cổng 8084 có **87 kiểm tra giao diện, 13 kiểm tra trạng thái và 6 kiểm tra luồng** đều qua. Ma trận 320–1024 px, chế độ sáng/tối, chữ tăng 150%, quay lại giữ bản nháp, đồng ý gửi ảnh, lỗi/hủy/timeout ở lớp kiểm thử, lọc và xóa lịch sử. Không có lỗi JavaScript runtime trong các lượt cuối.
- Đã xem ảnh trang Kiểm tra sáng/tối, form tin nhắn và Cài đặt ở 390 px. Hình ảnh lấy từ Chrome. Người dùng kiểm tra cách trình bày trên iPhone trong Expo Go.

Các mục bên dưới là kết quả lịch sử của các bố cục trước.

## Sửa khoảng trắng đầu trang theo ảnh iPhone — code/Chrome PASS, native chờ xác nhận

- Bằng chứng mới: ảnh người dùng gửi có toolbar thương hiệu nhưng thiếu tiêu đề Tổng quan/Cộng đồng, phía dưới có vùng trắng lớn. Đây là lỗi native mà ma trận Chrome đợt trước không xác minh được.
- Source trước sửa: TabStack bật native large title, còn ModuleHeader trả null trên iOS. Chuyển riêng bốn trang gốc sang toolbar compact, tắt vùng native large title và hiện tiêu đề 34 pt trong nội dung; gap gốc 16 pt. Không sửa offset âm hoặc cộng safe area lần hai.
- Dùng native toolbar items cho chuông/hồ sơ; custom logo có `hidesSharedBackground`, bỏ glass lồng glass. Form con giữ large title/back native.
- Typecheck/lint/29 unit test và export iOS/Android/web: PASS. Chrome production ở cổng 8084: **165 UI checks + 12 feature checks PASS, 0 runtime errors**; 21 màn hình ở sáu độ rộng, bốn tab, các nhánh kết quả và luồng chức năng. Đã xem ảnh `header-overview-web.png` và `header-community-web.png`; đây là bằng chứng web, không phải ảnh iPhone sau sửa.
- Đã thử kiểm tra native: Expo inspector không có app kết nối; máy không có Xcode/Simulator. Chụp được riêng cửa sổ iPhone Mirroring nhưng đó là màn lỗi kết nối, sau đó báo iPhone đang được sử dụng, không phải màn app. Người dùng đã chọn tự kiểm tra trên iPhone và yêu cầu tiếp tục code; **chưa ghi PASS cho khoảng cách native**. Không dùng ảnh Chrome làm bằng chứng thay thế.
- Đồng bộ catalog bằng chứng với cập nhật mới của web sau fast-forward từ nhóm; chỉ đổi bản sao JSON trong app. Unit test đối chiếu catalog vẫn PASS, không sửa nghiệp vụ/backend.
- Không dừng server Expo/API do người dùng tự khởi động. Preview kiểm tra riêng ở cổng 8084, dừng sau kiểm tra.
- Nguồn đã đọc: [Expo Skills](https://github.com/expo/skills), [Apple HIG Agent Skills](https://github.com/justinwetch/HIGAgentSkills), [SwiftUI Expert](https://github.com/AvdLee/SwiftUI-Agent-Skill). Expo phù hợp stack hiện tại; SwiftUI skill dành cho source SwiftUI. Không tự cài thêm skill vào máy hoặc đổi framework trong đợt này.

## Đợt thương hiệu, tổng quan và đối chiếu web — PASS trên Chrome

- Owner/phạm vi: chỉ `frontend/app/`. Đã đồng bộ thay đổi backend của nhóm bằng fast-forward, không ghi backend/root config/API chung.
- Thêm logo góc trái + tên SENTINAL, tổng quan, bốn tab cấp cao và đầy đủ 14 đích PageId của web. Luồng và nguồn dữ liệu từng đích tại [PARITY.md](PARITY.md).
- TypeScript strict, lint: PASS. **29 unit test PASS** gồm đối chiếu đủ PageId web, ngày/biên thống kê, sample không SAFE giả, deep link không nhận thuộc tính prototype, CSV chống công thức, che số, Job/URL schema và giữ nhãn backend.
- Expo Doctor **20/20**, `npm audit` **0 vulnerabilities** tại thời điểm chạy. `npm ci --dry-run --ignore-scripts` chấp nhận lockfile; không gọi đây là một lần cài sạch. Thêm `expo-asset`, `expo-sharing` theo SDK bằng agent CLI; Expo Go có sẵn hai native module này.
- Export **iOS/Android/web PASS**. Dùng `expo-router/native-tabs` và `unstable_settings.anchor` theo SDK đang cài; không dùng prop Stack đã bị loại hoặc import NativeTabs deprecated.
- Ma trận cuối trên production static 8082: **165 UI checks + 13 state checks + 12 feature checks PASS, 0 runtime errors**. `test:ui`: 21 màn hình × sáu độ rộng 320/360/390/430/768/1024, bốn tab và các nhánh kết quả/bằng chứng/theme/xóa. `test:states`: MIME/size/consent/cancel/ERROR/draft riêng/deep link/storage/dark/chữ web 150%. `test:features`: logo đã tải, thống kê mẫu 7/14 ngày và chọn cột, tìm/lọc/mở lịch sử, tạo/chi tiết/ẩn danh/hữu ích báo cáo, Graph/focus/prefill không tự gửi, người thân/che số/xác nhận xóa, Agent/pause/quyền/approve/log/CSV lọc, Gateway/log, hồ sơ/validation, thông báo, ba asset mẫu, Job criteria/lương không hạ verdict và tắt ghi lịch sử mới, tám màn tối và chỉ hai tùy chọn persist.
- Bài test chọn đúng màn đang hoạt động khi navigator giữ các màn phía sau ở trạng thái inert; chờ back navigation hoàn tất trước chuyển document. Không force-click hoặc bỏ qua assertion. Lỗi mở tab vào Job thay vì trang chọn module đã được sửa bằng anchor rõ ràng và ma trận cuối kiểm lại.
- HTTP thật qua UI dev 8081 → Metro proxy → backend: tin tuyển dụng tự soạn yêu cầu phí 500.000 đồng, **HTTP 200 / REAL / PARTIAL / SUSPICIOUS**, Job index **60/100**, **19 criteria**, mở được màn kết quả; không interceptor. Evidence `artifacts/studio-live-job.json`, `studio-live-job-390.png`. Chỉ kiểm transport/render; không gọi đây là benchmark detector.
- Đã xem ảnh tổng quan sáng/tối, cộng đồng có báo cáo, Graph, thư viện và Job thật. Màu chỉ ở logo/nhận diện, dữ liệu và trạng thái cảnh báo; các symbol còn lại đơn sắc. Report/screenshot `studio-*` ignored.
- `npm run phone` đã kiểm nhận đúng Expo đang chạy và in URL LAN, proxy health HTTP 200. QR/manifest LAN và luồng validation API không cần mở backend ra LAN. Không tạo tunnel/public deployment hoặc EAS project.
- Native trên thiết bị / Simulator vẫn **NOT TESTED bởi agent**: chưa tự nghiệm thu camera, bàn phím, Dynamic Type, chia sẻ CSV/file, haptic, SF Symbols hoặc Liquid Glass trên iPhone/Android. Export bundle/ảnh Chrome không thay cho kiểm thử thiết bị; người dùng đã có Expo Go có thể reload bản hiện hành.
- Cộng đồng/Graph/Gateway/Agent/Logs/danh sách người thân/notification là bản xem trước hoặc RAM tương ứng web. Chưa gửi báo cáo, SMS, invitation, email, push hoặc thực thi công cụ; không có auth/2FA/backend đồng bộ mới. Chỉ theme/rung persist; file mẫu đóng gói không bị dọn như cache picker.

## Các đợt trước (lịch sử)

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
