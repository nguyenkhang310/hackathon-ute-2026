# ShipCODE SENTINAL — Job Scam Detection

**Owner: Long + Trung Khang; Long là đầu mối contract. Task L-03 + TK-J01/TK-J02/TK-J03.** Kế thừa root và `backend/AGENTS.md`.

## Đọc và phạm vi

Đọc [API](../../../../docs/api.md), [quyết định kỹ thuật](../../../../docs/decisions.md) và [cách chạy Job Scam](README.md).

Phạm vi mới do Long yêu cầu ngày 12/12/2026: Job Scam chạy độc lập, tự chủ AI/OCR/privacy/entity và đối chiếu nguồn, không chờ module thành viên khác. Adapter riêng chỉ nằm trong module này, thay thế được qua injection và giữ schema/context/budget chung; không sửa provider/helper. Xem quyết định D-10 và README module. Backend chung vẫn có thể inject helper/provider của team.

Long nhắc lại: đợt phát triển hiện tại chỉ làm module độc lập và kiểm tra tương thích contract.
Không tự mở rộng sang startup/API/orchestrator/Fusion/persistence của backend chung hoặc lấy
source thành viên khác làm dependency bắt buộc. Các task tích hợp sẽ được thực hiện ở đợt riêng.

## Làm song song

| Writer duy nhất | File được sửa | Vai trò |
| --- | --- | --- |
| Long | `ai.py`, `semantic.py`, `rules.py`, `detector.py` | Gemini/semantic, rule ngữ cảnh, validate evidence |
| Long | `service.py`, `domain.py`, `config.py`, `__main__.py`, `__init__.py`, `demo.py` | Pipeline, contract nội bộ, config CLI cục bộ, báo cáo Job |
| Long | `tests/test_ai_adapter.py`, `tests/test_job_scam.py`, `tests/test_standalone.py`, `tests/test_config.py` | AI/core/contract/config/CLI và tương thích |
| Trung Khang | `sources.py`, `verification.py`, `references.json`, `tests/test_official_sources.py` | Nguồn chính thức, company/job checks và ngày/phạm vi bằng chứng |
| Trung Khang | `local.py`, `image.py`, `tests/test_image.py`; file mới `tests/test_privacy.py` | Privacy/entities/facts, kiểm ảnh, regression dữ liệu nhạy cảm |
| Trung Khang | `fixtures/cases.json`; file JSON mới trong `fixtures/` phục vụ verification/privacy | Mẫu synthetic có nguồn/cách tạo/nhãn cần review; không PII thật |
| Long | `README.md`, `AGENTS.md` của Job; shared schemas/context, backend deps/lock, tài liệu chung | Một đầu mối cập nhật interface/dependency và bàn giao |

Phối hợp trước khi sửa file hoặc interface thuộc người khác.

## Triển khai

- Text tuyển dụng hoặc OCR → rule/AI và đối chiếu nguồn phù hợp → ModuleResult chuẩn. CLI local có JobReport riêng theo phạm vi Job; không thêm HTTP server/database riêng hoặc đổi public response.
- Tìm đóng phí nhận việc, nạp tiền mở nhiệm vụ, xin OTP/credentials, ép gấp/đổi kênh. Lương cao/mô tả vague là yếu, không tự xác nhận công ty lừa đảo.
- Hard rule cần evidence và ngữ cảnh yêu cầu thực; “không thu phí”, lời cảnh báo hoặc trích dẫn để hỏi phải có test, không bắt từ khóa trần.
- Không copy general Scam Assistant. URL chuyển orchestrator gọi Phishing; không cross-import nội bộ detector.
- Giới hạn role detector: không ghi DB/HTTP hoặc tự set risk cuối; phần tích hợp do các file orchestration/fusion riêng quản lý.

## Nghiệm thu

10–15 mẫu giả lập có bình thường, phí trước, top-up, vague, phủ định và prompt injection; output/evidence chuẩn. Một luồng API/UI và ảnh qua OCR chung nếu đã hỗ trợ. Ghi dependency, giới hạn và kết quả thực chạy khi bàn giao.
