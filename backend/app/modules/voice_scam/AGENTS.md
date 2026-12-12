# ShipCODE SENTINAL — Voice Scam

## Phân công hiện hành — mở lại theo yêu cầu Nguyên Khang 12/12/2026

Người dùng đã duyệt AASIST/AASIST-L local trên Mac M1 và chia hai session: session Voice
do Nguyên Khang chịu trách nhiệm backend; session app chỉ sửa `frontend/app/`. Ưu tiên
chỉ dẫn hiện hành này hơn mô tả dừng bên dưới. Không khôi phục code TK đã xóa.

- Runtime mới: model CPU optional worker trong module này; không server/DB/SDK riêng.
- Shared HTTP/audio binding tối thiểu ở api/analysis.py, main.py, schemas/http.py,
  services/analysis.py do session Voice cập nhật và kiểm hồi quy. Tái sử dụng ASR mới của
  Nghĩa trên provider chung. Không sửa Job/Phishing.
- Model dependencies khóa riêng cho worker macOS; không thay backend/uv.lock.
- Mặc định local_only, chỉ gửi raw audio sang provider chung khi có external_ai rõ ràng.
- Đã chạy pilot VSASV nhưng chất lượng chưa đạt (xem VSASV_PILOT.md): authenticity=UNKNOWN,
  vietnamese_validated=false; không phần trăm giả giọng hoặc SAFE cho toàn bộ audio. Tách điểm
  acoustic và cảnh báo nội dung. Không đưa threshold pilot vào runtime.
- Model/CLI/API và lỗi đều phải test; không gọi chạy TTS một mẫu là đạt accuracy.
- Xem README.md và API.md trong thư mục này để bàn giao session app.

## Lịch sử trước khi mở lại

**Dừng phát triển trong phạm vi hiện tại — 12/12/2026.** Người dùng chuyển Trung Khang sang cùng Long làm Job Scam độc lập. Đọc plan mục 3.4/8 và AGENTS job_scam để nhận việc mới. TK đã gỡ code/test Voice đợt 1 ở bc81960; không khôi phục. Hướng dẫn dưới đây là lịch sử; giữ shim/enum còn cần tương thích, chỉ mở lại Voice/ASR khi được giao riêng.

**Owner: Trung Khang. Task TK-02; helper/security TK-01/03.** Kế thừa root và `backend/AGENTS.md`.

## Đọc và phạm vi

Đọc plan mục 1–4, 8–13; docs API/decisions/test-plan. Source module ở đây; shared `files.py`, `privacy.py`, `audio.py` theo ownership root. Status: `backend/security/trkhang/status.md` từ repo root.

## Triển khai

- Audio đã validate → STT qua provider Nghĩa → transcript → rules/AI kịch bản giả danh → ModuleResult.
- File/MIME/size/duration/privacy/cleanup làm trước khi gọi model. Không mở server, SDK/key hoặc auth riêng cho module.
- Tìm giục chuyển tiền, giả người thân/công an/ngân hàng, ép bí mật, xin OTP/credentials; test cuộc nói chuyện thường và phủ định.
- Evidence là trích đoạn transcript đã mask. Không tuyên bố giọng AI, danh tính hoặc độ chính xác deepfake nếu chỉ phân tích nội dung lời nói.
- Audio không rõ/ASR fail không được thành transcript mẫu hoặc SAFE. Mock chỉ dùng fixture được biết và luôn ghi mode.
- Raw audio có thể chứa PII trước STT; phải ghi giới hạn, tuân thủ thông báo/quyền xử lý và xóa file, không hứa che binary toàn bộ.
- Video và mô hình biometric là ngoài P0. Dependency cần thêm gửi Long; không sửa shared schema/lock.

## Nghiệm thu

10–15 mẫu normal/scam/phủ định/noisy/unsupported, unit tests transcript và một audio thật qua STT/API/UI khi provider sẵn. Ghi rõ NOT_TESTED/BLOCKED phần real ASR nếu chưa chạy, tách khỏi mock tests. Nộp review security và status Trung Khang cho Long.
