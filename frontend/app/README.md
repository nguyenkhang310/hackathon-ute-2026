# ShipCODE SENTINAL — App

Expo SDK 58 / React Native.

Giao diện chính hiện tại ở `/` lấy trực tiếp bố cục SellerPilot từ thư mục mẫu: header, trang thống kê, biểu đồ, danh sách, thanh dưới có nút Trợ lý nhô lên, drawer lịch sử và composer cố định. Nhãn được đổi thành **Tổng quan · Kiểm tra · Trợ lý · Lịch sử · Cài đặt**. Nút Trợ lý dùng ảnh robot SENTINAL do người dùng cung cấp; avatar tài khoản dùng logo HCMUTE.

`src/sellerpilot/source/` chứa phần giao diện chuyển từ mẫu; `screens/sellerpilot.tsx` ghép vào provider hiện có. Chất liệu dock gọi lại `components/ui.tsx` (Glass) của repo. Dashboard lấy số liệu lịch sử trong phiên, không tạo doanh thu hoặc hoạt động mẫu. Tên field của adapter dashboard giữ từ mẫu để bảo toàn cấu trúc trình bày; các giá trị hiện là số lượt kiểm tra.

### Trợ lý SENTINAL và SENTINAL Live

Tab **Trợ lý** có hai cách dùng rõ ràng: **Nhắn tin** và **Nói chuyện** (SENTINAL Live), cùng gợi ý *Kiểm tra đường link*, *Xem ảnh đáng ngờ*, *Kiểm tra bản ghi âm*, *Đã lỡ chuyển tiền?*.

- **Nhắn tin** gọi `POST /api/v1/assistant/chat` kèm lịch sử ngắn. Gemini chỉ được gọi 4 tool cố định của backend (kiểm tra nội dung, link, tuyển dụng; đề xuất mở form). Mỗi lần kiểm tra hiện **thẻ kết quả SENTINAL** lấy từ `/analyze`, có *Xem chi tiết* và *Trang kết quả*. Lời trò chuyện của trợ lý tách riêng khỏi kết quả detector.
- Nút **+** mở *Ảnh tin nhắn, hóa đơn* / *Mã QR* / *Bản ghi âm*: dùng lại form Kiểm tra có sẵn (consent, giới hạn tệp, DeepVoice). Kết quả quay lại khung chat để hỏi tiếp.
- **Nói chuyện** mở SENTINAL Live: phát lời chào (Gemini TTS, cùng giọng Live), chỉ bật micro sau khi bấm, trạng thái *Đang nghe / Đang kiểm tra / Đã có kết quả*, nút *Dừng nghe*, *Hủy kiểm tra*, *Kết thúc*. Âm thanh đi qua WebSocket `/api/v1/assistant/live` của backend; key Gemini chỉ nằm ở server. Nếu Live chưa bật hoặc lỗi, app báo rõ và người dùng vẫn nhắn tin được.
- Metro dev proxy chuyển cả WebSocket của Live (`metro.config.js`); `SENTINAL_API_PORT` đổi cổng backend khi cần (mặc định 8000). Cần khởi động lại Metro sau khi đổi file này.
- Kiểm thử giao diện đầu-cuối (backend + `npm run web` đang chạy): `APP_TEST_URL=http://localhost:8081 FAKE_MIC_WAV=<giọng nói.wav> TEST_IMAGE=<ảnh.png> npm run test:assistant`. Không có `FAKE_MIC_WAV` thì bỏ qua bước Live.

Hội thoại và bản nháp chat chỉ giữ trong RAM. API bán hàng và đăng nhập SellerPilot không được bật trong SENTINAL. Các thao tác chưa nối trả lỗi, không thực hiện giao dịch ngoài ứng dụng.

Chạy `npm run test:template` khi static preview đang ở 8082 để kiểm giao diện chính mới. Các route cũ `/overview`, `/scan`, `/message`, `/link`, `/job`, `/voice`, `/recent`, `/library` vẫn có để tích hợp. Nội dung bên dưới mô tả các luồng có sẵn trước đợt chuyển giao diện.

 Giao diện iOS với SF Symbols, native tabs và Liquid Glass khi hệ điều hành hỗ trợ; bản web phục vụ kiểm tra bố cục. App dùng API v1 chung của SENTINAL. Trang Tổng quan giữ phong cách thương hiệu và các khối bo góc của bản đầu, với các thao tác được nhóm lại.

## Chạy trên iPhone bằng Expo Go

Node **22.13+ trong nhánh 22**; máy đã kiểm dùng 22.22.2. Tại thư mục repo:

```sh
cd frontend/app
nvm use                 # nếu dùng nvm
npm ci                  # lần đầu hoặc khi lockfile đổi
npm run phone
```

Nếu Expo đã chạy, `npm run phone` in lại QR và liên kết của đúng server đó rồi thoát thành công; không tạo thêm tiến trình hoặc chiếm cổng mới. Giữ tiến trình Expo hiện có đang chạy khi dùng điện thoại.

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

## Bố cục

- **Tổng quan** có lưới Kiểm tra nhanh, số lượt kiểm tra/nguy cơ cao của phiên và tối đa hai kết quả gần đây. Bốn lối vào form ở ngay đầu trang.
- **Kiểm tra** có danh sách Tin nhắn & ảnh, Liên kết & QR, Tuyển dụng và Giọng nói. Nhấn một hàng để tới form; các form nằm trong stack riêng của tab này.
- **Lịch sử** hiển thị kết quả của phiên. Có tìm kiếm, bộ lọc và chế độ Sửa để xóa từng kết quả.
- **Thư viện** nhóm Cẩm nang an toàn và các tùy chọn ứng dụng. Cẩm nang có tìm kiếm và hướng dẫn khi đã lỡ chuyển tiền.
- Nút bánh răng cạnh logo ShipCODE mở **Cài đặt**. Hai tùy chọn được lưu trên máy là giao diện và rung. Kết quả tối đa 100 mục và bản nháp giữ trong bộ nhớ phiên.

`src/app/(tabs)` định nghĩa bốn tab. `components/tab-stack.tsx` giữ toolbar thương hiệu gọn, không dự trữ vùng large title phía trên tiêu đề Tổng quan. `screens/overview.tsx` là điểm bắt đầu, `scan.tsx` chọn loại kiểm tra, `library.tsx` nhóm nội dung tra cứu. `/scan` mở tab Kiểm tra, `/check?kind=…` mở đúng form, `/more` mở Cài đặt.

Form dùng ô nhập nhiều dòng cao 176 pt ở cỡ chữ mặc định và cuộn nội dung bên trong. Chiều cao tăng theo cỡ chữ hệ thống, không theo số dòng hoặc chiều cao bàn phím. Bộ đếm luôn có vị trí riêng; nhập/xóa ký tự đầu không thêm/bớt một hàng. Form dùng tiêu đề native gọn, cấu hình navigation nằm ngoài chu kỳ render mỗi ký tự. ScrollView dùng keyboard inset native trên iOS; Android dùng chế độ resize có sẵn. Không có handler tự nhảy/cuộn theo focus hay animation bàn phím riêng. Đổi lại, văn bản dài cần cuộn trong ô để đọc lại.

## Luồng xử lý

```text
Nhập hoặc chọn tệp → Kiểm tra → POST /api/v1/analyze
→ nhãn nguy cơ và hướng xử lý → lịch sử phiên nếu đang bật
```

`screens/check.tsx` và `lib/api.ts` giữ bản nháp và thông báo lỗi khi yêu cầu thất bại, kể cả HTTP 200 với trạng thái ERROR. `screens/result.tsx` đặt hướng xử lý gần nhãn nguy cơ và giữ bằng chứng, lý do, giới hạn trong các phần tiếp theo. `state/app-state.tsx` giữ dữ liệu phiên. Khi tắt lịch sử, người dùng vẫn xem được kết quả vừa phân tích.

Text/URL/job gửi JSON, ảnh/QR/audio gửi multipart. Người dùng đồng ý trước khi gửi ảnh đi đọc, và chỉ gửi bản ghi sang Google khi bật tùy chọn riêng. Audio mặc định dùng `local_only`. Bản dựng tĩnh và native dùng cùng hợp đồng API.

**Có cần nhiều thao tác trước khi kiểm tra?** Không. Lưới trên Tổng quan mở thẳng từng form; tab Kiểm tra cũng có danh sách bốn loại.

**Tắt lịch sử có làm mất kết quả đang xem?** Không. Tùy chọn chỉ ngừng thêm kết quả mới vào danh sách phiên.

**Dữ liệu nào xuất hiện ở Lịch sử?** Chỉ response được nhận qua luồng kiểm tra trong phiên hiện tại. Nếu API đánh dấu response là MOCK, app hiện đúng nhãn này.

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

Bài UI dùng Chrome tại macOS; có thể đổi `CHROME_PATH`. API interceptor chỉ trong test, không đóng gói mock vào luồng phân tích. Artifacts/screenshot/report ignored. Sau khi đổi dependency hoặc route, khởi động Metro với `--clear` nếu gặp lỗi graph/cache. Kiểm tra trình duyệt và typecheck cần được ghi riêng với kết quả trên iPhone hoặc Android thật.
