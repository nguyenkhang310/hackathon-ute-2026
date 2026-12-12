# ShipCODE SENTINAL — Backend

Kế thừa root `AGENTS.md`. Đọc `plan.md`, API, decisions và AGENTS.md của module trước khi sửa.

**Cập nhật sau phân công cũ:** Nguyên Khang được user giao mở lại Voice AASIST-L local;
session Voice sở hữu module và phần nối audio HTTP tối thiểu, không phục hồi code TK đã xóa.
Optional model worker khóa dependency riêng; không sửa dependency/lock backend chung.
Xem `app/modules/voice_scam/AGENTS.md`, README.md và API.md để biết phần đã chạy và giới hạn.

- Job Scam do Long + Trung Khang cùng phát triển độc lập, một writer/file theo plan mục 3.4. Voice/ASR dừng trong đợt hiện tại, giữ code cũ; việc ghép backend chung để đợt riêng.
- Runtime duy nhất: `backend/app/`, entrypoint dự kiến `app.main:app`; không import từ `architecture-integration/`, `features-data/`, `security/` là nơi ghi status.
- Long viết shared schemas/api/core/entrypoint/orchestrator/fusion và backend dependency/lock. Module owner không tự sửa các file này.
- Nghĩa viết provider/data/migrations/text extraction; Trung Khang viết files/privacy/audio; Nguyên Khang viết image/OCR. Tên và interface ở `docs/api.md`.
- `analyze(PreparedInput, AnalysisContext) -> ModuleResult` là async; không tự ghi DB, mở HTTP route hoặc gọi detector khác.
- Model output không đáng tin: schema validate, source model không được hard; risk cuối chỉ ở fusion.
- Cài/khóa dependency chỉ qua task Foundation/Long; không tự thêm server, database, client SDK hay env key riêng.
- Mọi thư mục hiện là khung; khi code, tạo package `__init__.py` phù hợp và cập nhật lệnh đã kiểm tra. Không ghi test PASS chỉ vì có fixture.
