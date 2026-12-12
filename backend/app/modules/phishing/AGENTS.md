# ShipCODE SENTINAL — Phishing Detection

**Owner: Trung Nghĩa. Task N-02; provider/data liên quan N-01/03/04.** Kế thừa root và `backend/AGENTS.md`.

## Đọc và phạm vi

Đọc plan mục 1–4, 6, 9–13; docs API/decisions/test-plan. Source module chỉ ở đây; helper text, provider và database theo ownership root. Status: `backend/phish_dect/nghia/status.md` tính từ repo root.

## Triển khai

- Tạo detector async theo interface chuẩn, rules và tests/fixtures. Không route HTTP, DB riêng hoặc cross-import detector.
- URL/QR → parse/normalize → evidence/signals. Không network fetch/redirect/browser navigation; test phải kiểm không phát sinh network.
- Ngoại lệ được user giao sau P0: endpoint opt-in `api/phishing.py` gọi Docker worker riêng cho HEAD URL gốc công khai; không gọi từ core/detector hoặc tự follow redirect. Giữ đồng ý của người dùng, kiểm quyền riêng tư/DNS mỗi hop và các giới hạn ở docs/api.md. Graph chỉ current input; đối chiếu ảnh chỉ chữ OCR, không tự nhận đã xác thực logo.
- IDN/punycode/lookalike/brand trong subdomain/IP/shortener là dấu hiệu có ngữ cảnh. HTTPS không là chứng nhận; TLD lạ không tự hard/dangerous.
- QR local decoder: URL đi Phishing, text gửi orchestrator xử lý, lỗi/không đọc được trả limitation rõ; không tự mở đích.
- Entity extraction ở `services/preprocessing/text.py`; redaction dùng helper Trung Khang, không để user/password/query nhạy cảm ra log/response/DB.
- Nếu cần allowlist/reputation, ghi nguồn/ngày/license; không giả domain hay xác nhận malicious từ heuristic yếu. Fixture dùng .example/.invalid phải đánh dấu giả lập.
- Gửi yêu cầu dependency backend cho Long; không sửa pyproject/lock/schema chung.

## Nghiệm thu

10–15 mẫu giả lập, normal/suspicious/malformed/Unicode/QR URL-text-unreadable; response ModuleResult chuẩn và evidence thật. Chạy unit tests, phối hợp một luồng API/web; ghi rõ phần rule-only, QR/provider/DB chưa thử. Cập nhật status của Nghĩa, bàn giao interface/commands cho Long.
