# ShipCODE SENTINAL — Job Scam Detection

**Owner: Long + Trung Khang; Long là đầu mối contract. Task L-03 + TK-J01/TK-J02/TK-J03.** Kế thừa root và `backend/AGENTS.md`.

## Đọc và phạm vi

Đọc toàn bộ plan và docs API/architecture/decisions/test-plan. Source module ở đây. Status: `backend/architecture-integration/long/status.md` từ repo root.

Phạm vi mới do Long yêu cầu ngày 12/12/2026: Job Scam chạy độc lập, tự chủ AI/OCR/privacy/entity và đối chiếu nguồn, không chờ module thành viên khác. Adapter riêng chỉ nằm trong module này, thay thế được qua injection và giữ schema/context/budget chung; không sửa provider/helper hoặc status của owner khác. Xem quyết định D-10 và README module. Backend chung vẫn có thể inject helper/provider của team.

Long nhắc lại: đợt phát triển hiện tại chỉ làm module độc lập và kiểm tra tương thích contract.
Không tự mở rộng sang startup/API/orchestrator/Fusion/persistence của backend chung hoặc lấy
source thành viên khác làm dependency bắt buộc. Các task tích hợp sẽ được thực hiện ở đợt riêng.

## Làm song song

Ownership từng file duy nhất tại plan mục 3.4; task Trung Khang ở mục 8. Trung Khang chuyển từ Voice sang Job theo user ngày 12/12/2026. Không cùng ghi một file; đổi interface/file của người kia phải bàn giao writer trước. Mỗi người cập nhật status của chính mình. Đợt đã được user duyệt: kiểm tra rồi commit + push main cùng đợt, không hỏi lại push; xác nhận remote commit khi bàn giao. Không tự mở lại Voice/ASR.

## Triển khai

- Text tuyển dụng hoặc OCR → rule/AI và đối chiếu nguồn phù hợp → ModuleResult chuẩn. CLI local có JobReport riêng theo phạm vi Job; không thêm HTTP server/database riêng hoặc đổi public response.
- Tìm đóng phí nhận việc, nạp tiền mở nhiệm vụ, xin OTP/credentials, ép gấp/đổi kênh. Lương cao/mô tả vague là yếu, không tự xác nhận công ty lừa đảo.
- Hard rule cần evidence và ngữ cảnh yêu cầu thực; “không thu phí”, lời cảnh báo hoặc trích dẫn để hỏi phải có test, không bắt từ khóa trần.
- Không copy general Scam Assistant. URL chuyển orchestrator gọi Phishing; không cross-import nội bộ detector.
- Giới hạn role detector: không ghi DB/HTTP hoặc tự set risk cuối; phần tích hợp do các file orchestration/fusion riêng quản lý.

## Nghiệm thu

10–15 mẫu giả lập có bình thường, phí trước, top-up, vague, phủ định và prompt injection; output/evidence chuẩn. Một luồng API/UI và ảnh qua OCR chung nếu đã hỗ trợ. Cập nhật status Long, nêu dependency/giới hạn và kết quả đã chạy.
