# Nguồn và cách tái sử dụng — NK-02

Đối chiếu ngày 2026-12-12. Các link không được gọi trong detector và không biến thành bằng chứng reputation cho tin nhắn người dùng.

| Nguồn | Áp dụng vào code | Giới hạn |
| --- | --- | --- |
| [Google Gemini — structured outputs](https://aistudio.google.com/docs/structured-output) | JSON schema nhỏ, runtime validation, enum code/confidence, không cho model đặt hard/risk | JSON đúng cấu trúc không đảm bảo ý nghĩa đúng. Length/uniqueItems vẫn cần kiểm tra phía Python. Đã gọi SDK thật trong diagnostic; kết quả/giới hạn ở LIVE_TESTS.md, chưa phải tích hợp provider production. |
| [Google Gemini — image understanding](https://aistudio.google.com/docs/image-understanding) | Adapter vision cho PNG/JPEG qua provider chung, xử lý unreadable/partial | Đã thử vision thật trên ba ảnh synthetic, có đối chiếu text hai ảnh rõ; không suy ra độ chính xác tổng quát. Xem LIVE_TESTS.md để phân biệt lỗi dịch vụ và mock. |
| [Google python-genai](https://github.com/googleapis/python-genai) | Giữ SDK client/config ở provider chung do Nghĩa phụ trách | Module không cài SDK/khởi tạo client/model/key riêng. |
| [Scam-Shield-AI](https://github.com/Nexsoium-labs/Scam-Shield-AI) — Apache-2.0 tại lúc xem | Tham khảo cách tách rule và AI, kiểm tra quote thật, lời khuyên từ catalog, giữ rule khi AI lỗi | Code Python trong NK-02 tự viết; không vendor/copy implementation TypeScript, UI, score registry, dataset hoặc model. Chưa audit hay chứng nhận repo tham khảo. |
| [Bộ Công an — cảnh báo 25 kịch bản lừa đảo](https://bocongan.gov.vn/bai-viet/nang-cao-canh-giac-truoc-25-kich-ban-lua-dao-tren-khong-gian-mang-nam-2026-1788865614) | Bối cảnh Việt Nam: giả danh, OTP, chuyển tiền, cài ứng dụng và xác minh độc lập | Chỉ kiến thức phòng tránh chung. Không chứng minh ai/tài khoản nào đang lừa đảo. |
| [Bộ Công an — tin nhắn phạt nguội giả](https://www.bocongan.gov.vn/bai-viet/canh-bao-thu-doan-gia-danh-co-quan-cong-an-gui-tin-nhan-phat-nguoi-kem-duong-link-gia-mao-de-lua-dao-chiem-doat-tai-san-1788945012) | Khuyến nghị xác minh qua kênh chính thức thay vì tin lời tự xưng/link | Không có kết nối cơ sở dữ liệu công an hoặc kiểm tra phạt thật. |

Không tải tập tin nhắn cá nhân, trọng số mô hình hoặc blacklist không rõ giấy phép vào repo. Fixtures text/ảnh được tự tạo trong task, chưa được cả team review nhãn. Không sao chép số liệu đánh giá hay thành tích của dự án tham khảo sang sản phẩm này.

Model đối chiếu bổ sung: [Gemini 3.8 Flash](https://aistudio.google.com/docs/models/gemini-3.8-flash) và [Gemini 4 Hydrogen](https://aistudio.google.com/docs/models/gemini-4-hydrogen). Cả model list và lời gọi thật được kiểm tra; model local cuối cùng chọn `gemini-3.5-flash-lite` theo yêu cầu Nguyên Khang, sau các lượt kiểm tra Hydrogen/Flash trước đó. Không cấu hình alias Gemini 2.5 đã deprecated/auto-route theo [tài liệu hiện tại](https://aistudio.google.com/docs/models/gemini-2.5-flash).

Model chốt theo người dùng: [Gemini 3.5 Flash-Lite](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite). Theo [hướng dẫn API](https://aistudio.google.com/docs/whats-new-gemini-3.6#api-changes-and-parameter-updates), bỏ temperature/top_p/top_k đã deprecated; diagnostic không gửi các tham số này. Không tự đổi model fallback khi gặp lỗi.

## Transport ảnh ở đợt nối API

[Google Gemini image understanding](https://ai.google.dev/gemini-api/docs/image-understanding): tham khảo gửi ảnh inline qua SDK. Runtime dùng google-genai đã khóa, cùng provider/client/budget với text; không upload ảnh bằng Files API hoặc fetch URL người dùng. Khả năng model/account được kiểm tra bằng fixture synthetic thật, không suy ra độ chính xác chung từ tài liệu.
