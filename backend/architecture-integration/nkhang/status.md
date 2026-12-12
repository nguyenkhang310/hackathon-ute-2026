# ShipCODE SENTINAL — Status Nguyên Khang

Cập nhật 12/12/2026. Chỉ Nguyên Khang/agent của người này sửa file. Task catalog ở `plan.md`; [bàn giao chi tiết](../../app/modules/scam_assistant/INTEGRATION.md) là nguồn cách chạy, file, test và giới hạn hiện tại.

## Trạng thái hiện tại

| Task | Trạng thái | Bằng chứng / phần còn lại |
| --- | --- | --- |
| NK-01 | DONE — web foundation | React/TS/Vite, npm lock, logo chính chủ; Arial cho nội dung, giữ wordmark SENTINAL italic/gradient. Frontend riêng đã push main `09045db`. |
| NK-02 | DONE trong phạm vi text/ảnh local | Scam Assistant 12 nhóm rule/model grounded, adapter schema/context thật, Gemini 3.5 Flash-Lite qua provider chung, upload/image cleanup và giới hạn. Không bao gồm Job/Phishing/DB/production. |
| NK-03 | DONE trong phạm vi text/ảnh local | Web → Vite proxy → FastAPI chung → Gemini thật → kết quả có quote/hướng xử lý. Ảnh mờ incomplete; lời nhập kèm có nguồn riêng, không làm ảnh mờ thành hoàn tất. |
| NK-04 | PARTIAL | Đã thử Chrome desktop 1440×1000 và responsive 390×844, mạng lỗi/cancel, 14 trang, ảnh rõ/mờ, typecheck/build/tests. Còn điện thoại vật lý, ghép toàn hệ thống, deployment và diễn tập team. |

Người dùng đã cho phép bổ sung HTTP API và vision tối thiểu vào file chung ngày 12/12 sau pull. Long + TK tiếp tục Job Scam độc lập; không khôi phục Voice. Không viết status/module của đồng đội, không tạo server riêng cho từng người.

## Giao diện đã bàn giao

- `09045db`: toàn bộ frontend có form tin nhắn/ảnh, URL/QR, tuyển dụng; bỏ màn chặn “chờ backend” theo yêu cầu. JSON/multipart có module_hint đúng tab, địa chỉ proxy cấu hình qua env public. API lỗi không tự fallback mock.
- `e5af9ac`: biểu đồ Tổng quan dạng đường xanh/cam/xám, tooltip theo ngày, chọn 7/14/30 ngày, bật/tắt đường, phím mũi tên/Home/End/Escape; không thêm số giả để làm mượt dữ liệu. Đã xem desktop/mobile screenshot, không tràn ngang.
- Dải chỉ số mới sáu ô theo ảnh người dùng: bo tròn/bóng nhẹ, vạch ngăn mảnh, Arial/tabular numbers. Tỷ trọng lấy từ lịch sử; tăng/giảm chỉ tính khi có mẫu kỳ trước, không sinh phần trăm tùy ý.
- Trang history/community/graph/AI Defense còn prototype trong RAM. Các form được mở cho team ghép, không nghĩa API đã hỗ trợ mọi modality. Native/Telegram/video không được bổ sung trong đợt này.

## Kiểm chứng

- Sau khi đồng bộ Job Scam tại `ec78f8b`: `cd backend && .venv/bin/pytest -q` → **1252 passed, 2 skipped, 26 subtests passed**. Hai skip cần optional QR; một warning deprecation Starlette/httpx được giữ nguyên.
- Ruff check phần NK/image/API/provider: PASS. Format check: 34 files. Mypy strict 18 file runtime đã qua; 6 file tích hợp chạy lại sau đổi context cũng qua.
- `cd frontend/web && npm test` → **20 passed**; `npm run build` → PASS, gồm TypeScript. Biểu đồ/stats mới được browser check tooltip/keyboard/legend/period/mobile.
- Live HTTP provider chung SDK 2.34.0, model `gemini-3.5-flash-lite`: tin xin OTP và ảnh OTP DANGEROUS/ANALYZED/REAL, tin phòng tránh OTP không cảnh báo, ảnh mờ NEED_REVIEW/UNKNOWN/REAL. Chrome web text/ảnh/ordinary đã chạy thật. Lượt cuối ảnh mờ + lời nhập OTP DANGEROUS/PARTIAL/REAL; sidebar layout đúng và mobile không tràn.
- Trước prompt v2 có ca tin thường trả ambiguous_context/UNKNOWN. Đã phân biệt thiếu danh tính với thiếu nội dung cần thiết; không ép mọi tin thường thành SAFE. Lịch sử SDK diagnostic trước đợt tích hợp được giữ tại [LIVE_TESTS](../../app/modules/scam_assistant/LIVE_TESTS.md), không trộn làm benchmark HTTP mới.
- Dữ liệu kiểm thử synthetic; không gửi dữ liệu người thật. Key chỉ ở root .env bị Git ignore; không đưa vào frontend hoặc báo cáo. Chưa deploy.

## Bàn giao tiếp

Long tiếp nhận `app/main.py`, `schemas/http.py`, `services/analysis.py` cho routing/global fusion/persistence; đợt này chỉ chạy Scam Assistant. Nghĩa tiếp tục provider/Phishing/data; provider text và vision đang chung client pool, budget tối đa 3 attempts/case. TK tiếp tục review privacy/upload; ảnh trong pixel vẫn có thể chứa PII dù metadata đã bỏ.

Không kết luận đã xác minh danh tính/giao dịch hoặc an toàn tuyệt đối. Global fusion ba module, QR, auth/history server, Telegram, DB và production chưa được nghiệm thu. Cách chạy, trade-off và ba câu phản biện: [INTEGRATION.md](../../app/modules/scam_assistant/INTEGRATION.md).

## NK-04 — Rà layout và cỡ chữ theo phản hồi

- Bỏ max-width 1440px của shell và cap 960/880/760px ở History/Guide/Settings. Mọi tab dùng hết vùng cạnh sidebar; Guide/Settings chia cột trên desktop, về một cột trên mobile. CSS min-width bảo vệ grid, bảng chỉ cuộn trong card.
- Chữ chính 16–18px, chữ phụ 14–15px, số KPI 30px; tăng nhãn/tooltip/trục biểu đồ, giữ Arial và nguyên font/gradient/logo SENTINAL. Nút/icon/input/toggle có vùng bấm tối thiểu 44px, sidebar 48px. Không đổi transport/contract/backend.
- Lịch sử trên mobile: search/select đủ cao và rộng; filter wrap nhìn thấy hết, tiêu đề tin dài xuống dòng, nhãn risk ở hàng riêng. ScamGraph giữ chữ/nút đủ lớn và cuộn trong khung thay vì thu nhỏ toàn SVG; mở sẵn vào tâm sơ đồ. Trade-off: bảng/sơ đồ rộng cần cuộn trên điện thoại.
- Chrome headless: 14 tab × 7 chiều rộng (360/390/768/1024/1280/1440/1920), 98 trường hợp không page error/tràn ngang/root bị bó chiều rộng; rà vùng bấm ở 14 tab không có control đang hiển thị nhỏ hơn 44px. Đã xem screenshot desktop/mobile, phát hiện và sửa search bị flex ép thấp.
- npm run build (gồm TypeScript) và npm test: PASS, 20 test. Browser regression biểu đồ (legend/tooltip/keyboard/period), lỗi mạng/cancel và 14 trang: PASS. Không chạy lại backend vì chỉ sửa presentation; điện thoại vật lý chưa thử.
- Phản biện: Vì sao đặt body 16px chưa đủ? Utility text-[Npx] ghi đè nên phải sửa từng tầng chữ. Vì sao không ẩn overflow toàn trang? Làm vậy che lỗi; dùng min-width:0 và vùng cuộn đúng chỗ. Fill nghĩa gì? Dùng hết chiều rộng nội dung, không kéo giãn chữ hay tự thêm dữ liệu để lấp chiều cao.

## NK-02/03 — Đối chiếu kịch bản và giải thích có nguồn

- Theo yêu cầu bổ sung căn cứ thuyết phục: `knowledge.json` là bộ tham chiếu có phiên bản, 12 rule/8 mẫu hành vi/8 tài liệu. Mỗi rule có điều kiện, trường hợp chưa đủ kết luận, cơ chế rủi ro, điều chưa xác minh và hành động kiểm tra. Source dùng host HTTPS đã duyệt; source/rule/scenario lạ bị chặn khi load.
- `knowledge.py`, `export_knowledge.py`, `guidance.py`, `integration.py`: kiểm catalog, bỏ lặp cùng code, match tổ hợp từ signal có quote, reasons gắn quote và cơ chế; bổ sung criteria/counterexamples vào schema Gemini dùng chung. Loại placeholder che lỗi khỏi giải thích/citation; giữ cảnh báo gốc và báo thiếu quote khi cần. Không đổi HTTP contract/provider client/hard policy, không đụng module đồng đội.
- Web có card căn cứ: bằng chứng đi cùng lý do, phân biệt rule/model, accordion condition/counterexample/source/version, mẫu tương đồng và copy kèm nguồn. Metadata public sinh từ backend, test chống drift; frontend không phân loại lại text hoặc tự tính risk. Đã giữ kiểu chữ/cỡ chữ và responsive hiện hành.
- Đã đọc source Scam-Shield-AI tại `fb09e19` (Apache-2.0), kiểm metadata hai repo tiếng Việt; quyết định dùng/tham khảo và giới hạn tại SOURCES.md. Không vendor code/dataset/model hoặc lấy score 0–100 từ repo khác. Không coi nguồn tham khảo là dữ liệu blacklist hay xác minh danh tính.
- Test: `cd backend && .venv/bin/pytest -q` → **1299 passed, 2 QR skipped**, 1 warning Starlette/httpx được giữ. Có 20 test mới cho catalog/scenario/source/privacy/opaque quote/parity. Ruff module PASS; mypy strict 4 file liên quan PASS; export_knowledge --check PASS. `cd frontend/web && npm test && npm run build` → **29 test passed**, build/typecheck PASS.
- Chrome + Gemini 3.5 Flash-Lite thật: 4 text synthetic (ngân hàng xin OTP, điều tra/chuyển tiền/bí mật, biên lai ép giao, phòng tránh OTP) + 1 ảnh PNG OTP. Tất cả HTTP 200/REAL/ANALYZED; OTP và ảnh cảnh báo cao, hai mẫu tiền/biên lai SUSPICIOUS theo policy cũ, tin phòng tránh SAFE. Source links/accordion/mẫu tương đồng hiển thị đúng; mobile 390px không tràn, không page error trong lượt text. Không dùng các ca ít này làm accuracy benchmark.
- Hạn chế/giải thích/ba câu phản biện và demo cụ thể: [REFERENCE_GUIDE.md](../../app/modules/scam_assistant/REFERENCE_GUIDE.md). Còn cần review độc lập/người dùng và đánh giá ngoài bộ synthetic; catalog không bao phủ mọi thủ đoạn, không phải truy vấn người/tài khoản/URL trong danh sách lừa đảo.
