# ShipCODE SENTINAL — Chrome extension

Extension Manifest V3 chạy thật với backend chung, cài bằng **Load unpacked**; không cần npm, build, tài khoản Chrome Web Store hoặc API key trong extension. Bản này kiểm tra khi người dùng bấm, chưa tự chặn website và chưa phát hành lên Chrome Web Store.

## Cài và kết nối

1. Khởi động backend chung tại `http://127.0.0.1:8000` theo README root. Backend đọc model local/database từ cấu hình máy bạn; pull Git không tự mang theo model bị ignore.
2. Mở `chrome://extensions`, bật **Developer mode**, chọn **Load unpacked**, chọn thư mục `frontend/extension` của repo đã clone.
3. Copy **ID** của extension (32 chữ cái `a`–`p`) ở trang đó. Trong `.env` root, đặt `CHROME_EXTENSION_ID=<ID vừa copy>`; khởi động lại backend. Không dùng dấu `< >`, không wildcard. ID có thể khác khi đổi đường dẫn repo/profile.
4. Ghim extension vào toolbar rồi mở popup. Dán một URL hoặc bấm **Lấy URL tab hiện tại**. Chỉ khi bấm **Kiểm tra link**, URL mới được gửi tới backend local.
5. **Mở giao diện đầy đủ** mở web ở `http://127.0.0.1:5173/`; cần chạy web riêng theo README. URL đang kiểm tra không được đính kèm vào đường dẫn web.

Ví dụ kiểm tra chuỗi offline: `https://example.com/`, `http://127.0.0.1/`, `https://login.example.com/`. Extension không truy cập các URL này. Khi kiểm tra tab hiện tại, website có thể đã được trình duyệt mở trước đó; dùng cách dán link khi muốn kiểm tra trước khi mở.

## Đọc kết quả

- Mức cảnh báo và trạng thái lấy từ backend; extension không tự phân loại.
- Gạch chân đỏ cho bằng chứng mức medium trở lên, vàng cho low; câu giải thích và ký hiệu đi kèm để không phụ thuộc riêng màu. Chỉ hiển thị URL công khai đã ẩn path/query/userinfo do backend cung cấp.
- Phần trăm là ước lượng của model URL, chưa hiệu chuẩn thành xác suất lừa đảo. `UNKNOWN` và Safe Browsing `NO_MATCH` không chứng minh an toàn.
- `PARTIAL` chỉ lần phân tích còn thiếu bước. `MOCK` là giả lập, không phải kết quả model/API live.
- Ví dụ ghi “Ví dụ minh họa” để phân biệt với bằng chứng đang quan sát.

## Quyền và giới hạn

Chỉ `activeTab` và host `http://127.0.0.1:8000/*`; không `tabs`, `storage`, history, content script, `<all_urls>` hoặc tự quét website. Không tải script/font từ CDN, không giữ lịch sử URL, không mở URL đáng ngờ. Popup đóng sẽ mất dữ liệu và không chạy nền. Backend có thể gọi Safe Browsing theo privacy policy của module, Gemini chỉ giải thích evidence nếu server bật; key chỉ ở backend. Phiên bản này cố định backend loopback, chưa hỗ trợ production host/HTTPS hoặc Safari/mobile extension.

## Kiểm chứng

Tại root repo, dùng Node đã có:

```powershell
node --test frontend/extension/contract.test.mjs
```

Test tự động kiểm contract, output không hợp lệ, giới hạn response, highlights và quyền manifest. Không cài dependency. Các test này không chứng minh đã Load unpacked/đã chạy backend thật. Tình trạng kiểm thử browser thực tế được Manager ghi trong handoff; nếu chưa có bằng chứng, coi là **NOT VERIFIED**.

Kiểm tra thủ công: URL hợp lệ → kết quả có risk/mode/stages; URL sai → thông báo; backend tắt → thông báo kết nối; ID chưa cấu hình → 403; URL có query nhạy cảm → Safe Browsing bỏ qua; kiểm chữ Unicode và gạch chân không tràn popup. Không paste link chứa secret để thử.
