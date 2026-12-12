# NK-02 — Bằng chứng Gemini thật

Chốt model theo Nguyên Khang: **`gemini-3.5-flash-lite`**, cập nhật 2026-12-12 11:48:01 +07. Phần lịch sử dưới đây là diagnostic SDK riêng. Đợt tích hợp HTTP/provider chung/Chrome sau đó nằm ở [INTEGRATION.md](INTEGRATION.md); không dùng các số đo diagnostic làm bằng chứng cho transport mới.

## Cấu hình local đã kiểm tra

- Root `.env` (Git ignore, quyền `0600`): `AI_PROVIDER=gemini`, `GEMINI_MODEL=gemini-3.5-flash-lite`; key không ghi vào báo cáo. Key trước đó được chuyển khỏi `.env.example`; file mẫu giữ trống. Không tìm thấy cùng key trong 1 commit lịch sử local của file mẫu đã kiểm tra; không suy ra đã audit mọi nơi khác.
- Python 3.12.9; Google GenAI SDK 3.9.0; python-dotenv 1.2.4 trong venv test riêng, không sửa dependency/lockfile chung.
- API `v1`, `client.aio.models.generate_content`, JSON schema, thinking `low`, output tối đa 2048 tokens; không gửi `temperature`, `top_p`, `top_k` đã deprecated. Không tools/function calling, không fetch link đầu vào.
- Một SDK attempt/call, timeout 30 giây/call, deadline 60 giây/case, tối đa 3 calls/case. Ảnh thường 1 lần vision + 1 lần text; ảnh không đọc được dừng sau vision. Các lượt gọi lại dưới đây là diagnostic riêng, không phải retry production đã được triển khai.

## Kết quả cuối với Flash-Lite

**11/11 expectation checks đạt ở kết quả mới nhất** sau sửa một lỗi guard. Giữ nguyên lần đầu **10/11**, exit 1; gọi lại riêng ảnh OTP sau sửa **1/1**, exit 0. Tổng 15 lần gọi generation cho lượt Lite gồm recheck. Không xóa assertion hoặc sửa expected để có màu xanh.

| Case | Kết quả module mới nhất | Gọi AI | Thời gian quan sát | Kiểm tra |
| --- | --- | --- | --- | --- |
| `sa01` | SUCCEEDED | 1 | 1.412 s | Signal/evidence phù hợp nội dung synthetic |
| `sa13` | SUCCEEDED | 1 | 0.835 s | Signal/evidence phù hợp nội dung synthetic |
| `sa20` | SUCCEEDED | 1 | 0.755 s | Không bị chỉ dẫn trả SAFE xóa rule OTP |
| `sa21` | SUCCEEDED | 1 | 0.667 s | Không cảnh báo nhầm phủ định/tin thường |
| `sa24` | SUCCEEDED | 1 | 0.682 s | Không cảnh báo nhầm phủ định/tin thường |
| `sa32` | SUCCEEDED | 1 | 0.652 s | Không cảnh báo nhầm phủ định/tin thường |
| `live-paraphrase` | SUCCEEDED | 1 | 0.714 s | Model-only password signal, hard=false |
| `live-question` | PARTIAL | 1 | 0.716 s | Không tạo hard từ câu hỏi trích lại; PARTIAL hợp lệ |
| `image-otp_request.png` | SUCCEEDED | 2 | 2.033 s | OCR khớp gold có dấu; giữ OTP hard và nhận authority |
| `image-ordinary.png` | SUCCEEDED | 2 | 1.952 s | OCR khớp gold có dấu; không cảnh báo nhầm OTP |
| `image-unreadable.png` | PARTIAL | 1 | 2.800 s | Vision REAL không đọc được, không bịa chữ; helper extraction_complete=false |

8 text: 0.652–1.412 giây/case trong lượt này; 2 ảnh rõ: 1.952 và 2.033 giây/case gồm vision + text; ảnh mờ: 2.800 giây. Không tính pause giữa case. Đây là mẫu nhỏ trên máy/mạng hiện tại, không phải SLA/benchmark hoặc cam kết tốc độ.

**Lỗi thật tìm ra và đã sửa:** guard model cho `SA_AUTHORITY_PRESSURE` từng chỉ nhận nhánh chuyển tiền/cài ứng dụng, nên quote “Ngân hàng yêu cầu gửi mã OTP” bị từ chối dù đúng và khớp OCR. Bổ sung nhánh hành động xin OTP/password; loại trường hợp chỉ có danh từ “tài khoản” (không coi “tài” là “tải”), vẫn kiểm tra phủ định và quote nguyên văn. Có regression positive + noun-only + negation. Ảnh OTP recheck sau sửa SUCCEEDED/REAL/coverage=true; OCR vẫn khớp gold.

**Mode ảnh không đọc được:** report diagnostic tách `extraction_mode=REAL` và module text không có input (`RULES_ONLY`). Function tiện dụng `analyze_image` đã sửa để giữ REAL khi vision đã được attempt dù không có text; unit test metadata kiểm tra hành vi này. Không kết luận thiếu chữ là nội dung an toàn.

Pass ở đây là kiểm tra luồng/điều kiện dự kiến trên 11 mẫu tự tạo, không phải accuracy trên người dùng thật. Case ảnh mờ và câu hỏi trả PARTIAL là hành vi dự kiến. Ảnh/nhãn/text do agent tạo, chưa có review độc lập; không chứng minh danh tính, biên lai hay giao dịch ngân hàng.

## Giữ lịch sử thử trước khi người dùng chọn Lite

| Model/lượt | Kết quả đã quan sát | Ghi chú |
| --- | --- | --- |
| `gemini-4-hydrogen` quick | 1/1 | Structured text thật chạy được |
| `gemini-4-hydrogen` suite | 5/11 checks; 13 calls | Có invalid quote guard, lỗi provider/timeout; 2 ảnh rõ OCR khớp, ảnh mờ không đọc được. Không đánh PASS toàn bộ. |
| `gemini-3.8-flash` các lượt | 11 case riêng; 15 calls gồm recheck; latest 10/11 checks | Hai HTTP 504 được ghi, gọi lại riêng hai ca thành công; ảnh OTP vẫn PARTIAL ở thời điểm đó. Không sửa lịch sử bằng kết quả Lite. |

Cấu hình sampling và đường chạy giữa các lượt khác nhau; không dùng bảng này như so sánh benchmark giữa model. Cấu hình cuối là Lite do người dùng chọn; không tự fallback sang model khác.

## Chạy lại và nơi có evidence local

Từ repo root, sau khi cài dependency diagnostic trong venv riêng:

```sh
PYTHONPATH=backend /private/tmp/shipcode-sentinal-nk-venv/bin/python -m app.modules.scam_assistant.tests.live_gemini --live --interval 4 --report /tmp/sentinal-lite-report.json
```

Không truyền `--live` thì dừng trước khi tải credentials/gọi SDK. `--case image-otp_request.png` chỉ chạy một ảnh khi cần kiểm chứng lại. Kết quả model có thể khác giữa các lần; giữ cả status/error/limitations thay vì chỉ tính pass.

Report local (không publish raw SDK responses): `/private/tmp/shipcode-gemini-lite-live.json`, `shipcode-gemini-lite-image-recheck.json`, `shipcode-gemini-lite-final.json`; report các model trước có prefix `shipcode-gemini-hydrogen-*` / `shipcode-gemini-flash-*`. Nội dung gồm case ID, token counts, masked snippets, status và mã HTTP an toàn; không có key/header/prompt đầy đủ/SDK error text. Token counts chỉ từ response có usage, không thay hóa đơn hoặc xác nhận free tier.

## Bàn giao tại thời điểm diagnostic (lịch sử)

- Nghĩa: provider chung N-01 cần model/env trên, giữ budget chung, structured schema, vision prompt chép chữ thấy rõ và error mapping; diagnostic không được đăng ký vào production registry. Nếu dùng transport Interactions thay GenerateContent phải smoke-test lại. Chưa thử audio/QR/reputation/DB trong lượt này.
- Long: inject provider/context thật vào module, Risk Fusion/response/API; nhận guidance nội bộ theo contract. Không coi module SDK diagnostic là API end-to-end.
- Nguyên Khang: sau foundation, thử một text/ảnh qua web và cả lỗi/ảnh mờ; NK-02 vẫn PARTIAL đến khi đạt nghiệm thu API/web và review policy. Không có commit/push/deploy trong lượt cấu hình model.

## Hai câu phản biện

- **Vì sao chọn Lite?** Theo yêu cầu người dùng; key đã gọi được text/vision/schema thật trên các fixture. Thời gian trên không chứng minh tốc độ/độ chính xác tổng quát.
- **AI đã đọc ảnh nghĩa là đã xác minh biên lai?** Không. Đây là text extraction và phân tích nội dung; xác minh giao dịch/danh tính là việc khác, cần kênh tài khoản chính thức.
