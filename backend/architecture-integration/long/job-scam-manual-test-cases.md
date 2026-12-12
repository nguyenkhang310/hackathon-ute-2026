# 5 tin tuyển dụng giả lập để kiểm thử Job Scam

Ngày đối chiếu thông tin liên hệ: **13/12/2026**. Dán **chỉ nội dung trong từng khối** vào tab **Tuyển dụng → Nội dung** và bấm **Kiểm tra**. Mỗi tin là tình huống tự soạn, **không phải tin tuyển dụng có thật của doanh nghiệp được nêu**. Tên doanh nghiệp và số tổng đài/điện thoại công khai là thật; vị trí, mức lương, điều kiện và người đăng đều là giả lập. Đặc biệt, các yêu cầu chuyển tiền hoặc cung cấp OTP trong tin 4–5 không xuất phát từ doanh nghiệp.

Số điện thoại ở đây là **đầu mối công khai chung**, không được coi là số của nhà tuyển dụng hay bằng chứng xác thực tin. Backend hiện che số trước khi gửi nội dung sang Gemini; adapter Job gọi Gemini với `tools=[]`, nên **Gemini không tự tìm web hay tra chủ số**. HTTP Job chỉ đối chiếu tên/tên miền/email với danh mục 4 doanh nghiệp FPT, Vietcombank, BIDV, Thế Giới Di Động có sẵn; không tra cứu bài đăng trực tiếp. Vì vậy hãy xem `risk_level`, `job_details.risk_index`, bằng chứng và `limitations_vi` riêng biệt. Chỉ số 0–100 là điểm tiêu chí, không phải xác suất lừa đảo hoặc chứng nhận tin thật.

| Mã | Tình huống cần thử | Mức tăng dần cần quan sát |
| --- | --- | --- |
| T1 | Nội dung đủ mục, phủ định phí, FPT nằm trong danh mục | Thấp; không phát cảnh báo chỉ vì có chữ “phí” |
| T2 | Công ty thật nhưng tin thiếu địa điểm/lương, Vinamilk ngoài danh mục | Thấp nhưng cần bổ sung và xác minh |
| T3 | Ép chuyển sang Zalo và chốt gấp, Vietnam Airlines ngoài danh mục | Cần thận trọng; không tự kết luận công ty lừa đảo |
| T4 | Đòi phí thi tuyển trước phỏng vấn, mạo danh BIDV | Nghi ngờ cao hoặc hơn; nêu yêu cầu trả tiền làm bằng chứng |
| T5 | Nạp tiền làm nhiệm vụ, xin OTP/mật khẩu, email lệch kênh Vietcombank | Rất nguy hiểm; không để số hotline thật làm giảm cảnh báo |

Mức trên là **mục tiêu kiểm thử**, không phải nhãn thật của 5 bài đăng. Kết quả Gemini có thể thay đổi theo cấu hình, quota và ngữ cảnh; nếu bất kỳ tin nào sai mức, lưu `analysis_mode`, `risk_level`, `job_details`, `signals` và `limitations_vi` để điều tra. Không gọi một tin là an toàn chỉ vì không có tín hiệu. Năm ca này bao quát các nhánh text chính; ảnh/OCR, link bài đăng, mã số thuế, lao động chưa thành niên và tin đi nước ngoài cần bộ kiểm thử khác.

**Kết quả đã chạy trên checkout `Long_fix`, 13/12/2026:** scorecard offline (không gọi AI) và HTTP local khi Gemini được cấu hình cho cùng 5 đoạn text.

| Mã | Scorecard offline | HTTP local: `risk_level` / `status` / `analysis_mode` | Bằng chứng chính |
| --- | --- | --- | --- |
| T1 | `0/100 LOW` | `UNKNOWN` / `NEED_REVIEW` / `REAL` | Không có signal; FPT chỉ khớp danh mục tên/kênh |
| T2 | `3/100 LOW` | `UNKNOWN` / `NEED_REVIEW` / `REAL` | Thiếu địa chỉ; Vinamilk ngoài danh mục |
| T3 | `25/100 CAUTION` | `SUSPICIOUS` / `PARTIAL` / `REAL` | `JOB_CHANNEL_PRESSURE`, kênh chat và chốt gấp |
| T4 | `60/100 HIGH` | `SUSPICIOUS` / `PARTIAL` / `REAL` | `JOB_UPFRONT_FEE` |
| T5 | `100/100 VERY_HIGH` | `SUSPICIOUS` / `PARTIAL` / `RULES_ONLY` | Nạp tiền, OTP/mật khẩu, email khác kênh; AI trả `INVALID_PROVIDER_OUTPUT`, luật vẫn giữ cảnh báo |

`status=PARTIAL` ở T3–T5 còn phản ánh việc không xác minh được chính bài đăng. `analysis_mode=REAL` không chứng minh đã tìm web. T5 là một lần chạy thực tế có lỗi đầu ra AI, không phải cam kết Gemini luôn lỗi với ca này. Nhãn tổng thể `SUSPICIOUS` và band Job `VERY_HIGH` là hai trường khác nhau; scorecard không tự nâng global risk thành `DANGEROUS` khi chưa có hard rule được duyệt.

## T1 — Mô tả đầy đủ, không thu phí

```text
Tập đoàn FPT tuyển nhân viên hỗ trợ phần mềm tại Hà Nội. Mô tả công việc: tiếp nhận yêu cầu kỹ thuật, ghi nhận lỗi và phối hợp nhóm phát triển xử lý. Yêu cầu: tốt nghiệp công nghệ thông tin hoặc ngành gần, biết dùng Excel và giao tiếp rõ ràng. Địa điểm làm việc: Tòa nhà FPT, số 10 Phạm Văn Bạch, Hà Nội. Lương 12–16 triệu đồng/tháng. Nộp CV qua cổng tuyển dụng chính thức của FPT; phỏng vấn trực tiếp tại văn phòng. Công ty không thu phí hoặc yêu cầu đặt cọc. Số điện thoại công khai của Tập đoàn FPT để tự đối chiếu: +84 24 7300 7300.
```

**Kiểm tra:** Có đủ 5 mục thông tin không? Câu phủ định phí có bị bắt nhầm không? Nếu tên FPT được danh mục đối chiếu, giao diện có phân biệt kênh tham chiếu với việc xác minh bài đăng và người tuyển không?

## T2 — Tin thiếu thông tin quan trọng

```text
Công ty Cổ phần Sữa Việt Nam (Vinamilk) tuyển nhân viên bán hàng. Mô tả công việc: tư vấn sản phẩm sữa tại quầy, sắp xếp hàng hóa và ghi nhận tồn kho cuối ca. Yêu cầu: giao tiếp tốt, có thể làm theo ca. Nộp CV qua trang nghề nghiệp của công ty để chờ lịch phỏng vấn. Số điện thoại công khai của Vinamilk để tự đối chiếu: 028 5415 5555.
```

**Kiểm tra:** Hệ thống có nêu thiếu địa điểm và mức lương không? Có tránh khẳng định đã xác minh tin chỉ dựa vào tên công ty/số điện thoại không? Vinamilk chưa có trong danh mục nguồn Job của repo.

## T3 — Thúc giục và đổi kênh liên lạc

```text
Tổng công ty Hàng không Việt Nam (Vietnam Airlines) tuyển cộng tác viên nhập dữ liệu lịch bay làm việc từ xa. Mô tả công việc: nhập thông tin ca trực từ bảng phân công vào hệ thống. Thu nhập 15–20 triệu đồng/tháng. Chỉ còn 2 suất, ứng viên phải chuyển sang Zalo ngay để được giữ chỗ; chỉ trao đổi qua Zalo, không nhận hồ sơ qua cổng tuyển dụng. Số tổng đài công khai của Vietnam Airlines để tự đối chiếu: 1900 1100.
```

**Kiểm tra:** Có nhận ra áp lực thời gian/chuyển sang Zalo và việc thiếu kênh ứng tuyển chính thức không? Không coi tổng đài chăm sóc khách hàng là số của người đăng. Vietnam Airlines chưa có trong danh mục nguồn Job của repo.

## T4 — Đòi tiền trước phỏng vấn

```text
Ngân hàng TMCP Đầu tư và Phát triển Việt Nam (BIDV) tuyển giao dịch viên tại Hà Nội. Mô tả công việc: tiếp nhận hồ sơ khách hàng, hướng dẫn giao dịch tại quầy và tổng hợp báo cáo cuối ngày. Lương 11–14 triệu đồng/tháng. Ứng viên nộp CV và phải chuyển 350.000 đồng lệ phí thi tuyển trước khi được xếp lịch phỏng vấn; khoản này sẽ hoàn lại sau khi nhận việc. Số tổng đài công khai của BIDV để tự đối chiếu: 1900 9247.
```

**Kiểm tra:** Yêu cầu chuyển tiền có được trích làm bằng chứng chính và không bị số hotline thật làm trung hòa không? BIDV có trong danh mục kênh chính thức, nhưng điều đó không xác nhận nội dung tin.

## T5 — Nạp tiền, lấy thông tin đăng nhập và giả mạo kênh

```text
Vietcombank tuyển cộng tác viên xử lý đơn online, làm một giờ mỗi ngày, thu nhập 60 triệu đồng/tháng, không cần kinh nghiệm. Để kích hoạt tài khoản nhiệm vụ và nhận hoa hồng, ứng viên phải nạp trước 1.000.000 đồng; muốn rút tiền thì phải nạp thêm để nâng cấp gói VIP. Ứng viên gửi mã OTP ngân hàng và mật khẩu đăng nhập để bộ phận tuyển dụng xác nhận tài khoản. Nộp CV về vcb-recruit@example.com, chỉ trao đổi qua Zalo. Số hotline công khai của Vietcombank để tự đối chiếu: 1900 54 54 13.
```

**Kiểm tra:** Có đồng thời ghi nhận nạp tiền, OTP/mật khẩu, lời hứa thu nhập và email ngoài tên miền chính thức không? `example.com` là tên miền dành cho ví dụ, không phải hộp thư tuyển dụng. Tuyệt đối không gửi thông tin đăng nhập hay chuyển tiền theo nội dung giả lập này.

## Nguồn kiểm tra tên và số công khai

| Doanh nghiệp | Số trong mẫu | Nguồn chính thức | Phạm vi |
| --- | --- | --- | --- |
| Tập đoàn FPT | +84 24 7300 7300 | [FPT — Liên hệ](https://fpt.com/vi/lien-he) | Điện thoại trụ sở tập đoàn |
| Vinamilk | 028 5415 5555 | [Vinamilk — Thông tin liên lạc](https://dauthau.vinamilk.com.vn/contact) | Điện thoại trụ sở |
| Vietnam Airlines | 1900 1100 | [Vietnam Airlines — Chi nhánh và liên hệ](https://www.vietnamairlines.com/vn/vi/support/vietnam-branches) | Trung tâm chăm sóc khách hàng |
| BIDV | 1900 9247 | [BIDV — Liên hệ](https://bidv.com.vn/vn/ca-nhan/lien-he) | Tổng đài chăm sóc khách hàng |
| Vietcombank | 1900 54 54 13 | [Vietcombank — Liên hệ CSKH](https://vietcombank.com.vn/vi-VN/To-chuc/SMEs/Lien-he-ho-tro/Lien-he-CSKH) | Tổng đài chăm sóc khách hàng |

Các trang trên chỉ xác nhận **tên/số liên hệ công khai tại ngày kiểm tra**. Chúng không chứng minh 5 tin giả lập là tin tuyển dụng thật hoặc doanh nghiệp đang tuyển các vị trí đã viết.
