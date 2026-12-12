# Bàn giao — đối chiếu hành vi và giải thích có nguồn

## Vấn đề và kết quả

Trước đây UI tách câu kết luận chung và vài quote, người xem khó thấy quy tắc nào được áp dụng. Bản này dùng một bộ tham chiếu có phiên bản: 12 rule gắn điều kiện/counterexample/cơ chế rủi ro/cách xác minh và 8 mẫu hành vi ghép từ rule. Mỗi cảnh báo trên web gắn trực tiếp quote đã mask với lời giải thích, loại tín hiệu (rule/AI), nguồn và phần chưa xác minh.

Không thay HTTP contract, provider client, database hoặc global risk policy. `risk_score` vẫn null; kết luận và hard flags vẫn do backend hiện hành quyết định. Không thay module của Long/Nghĩa/TK. So khớp ở đây là **hành vi/kịch bản**, không phải tra một người hay tài khoản trong blacklist.

## File và luồng

| File trong module này (hoặc đường dẫn ghi rõ) | Vai trò |
| --- | --- |
| `knowledge.json` | Nguồn biên soạn duy nhất: 12 rule, 8 scenario, 8 tài liệu, version, ngày kiểm nguồn |
| `knowledge.py` | Pydantic strict, kiểm đủ rule/nguồn/scenario, giới hạn host HTTPS đã duyệt, khử lặp code, match scenario từ signal đã grounded |
| `guidance.py` | Reasons chứa quote cụ thể + cơ chế rủi ro; source chỉ theo rule có thật; scenario/version là metadata nội bộ, không thêm field public |
| `integration.py` | Đưa điều kiện và tình huống chưa đủ kết luận vào schema cho Gemini; dùng provider/budget chung |
| `export_knowledge.py` | Sinh artifact public cho frontend; `--check` phát hiện bản không đồng bộ |
| `frontend/web/src/lib/scamKnowledge.generated.json` | Artifact tĩnh đã commit; chỉ metadata công khai, không phải detector/secret |
| `frontend/web/src/lib/scamExplanation.ts` | Trình bày signal/case đã có; không đọc/phân loại lại raw text, không tính risk/score |
| `frontend/web/src/components/ScamExplanation.tsx`, `ResultCard.tsx` | Card quote → lý do → điều chưa xác minh; accordion condition/counterexample/source/rule version; copy kết quả kèm source |
| `tests/test_knowledge.py`, frontend `scamExplanation.test.ts` | Kiểm provenance, ghép đúng tổ hợp, không đếm lặp, privacy, trường hợp bình thường, attribution, artifact parity |

Luồng: input → pipeline rule/Gemini/quote guard hiện hành → signals có chứng cứ → khử trùng theo code → đối chiếu tổ hợp rule → reasons có quote/cơ chế → response v1 cũ → UI gắn metadata tham chiếu cùng version.

Một source không được coi là bằng chứng độc lập cho việc người gửi đã phạm tội. Rule và AI cùng nhận một câu cũng không phải hai nguồn độc lập. Model-only được ghi rõ, không hiển thị như rule đã khớp. Quote khớp chữ chỉ chứng minh nội dung có đoạn đó; chưa chứng minh suy luận đúng hoặc hoàn cảnh ngoài tin nhắn.

## Vì sao chọn cách này?

Dễ kiểm tra, chạy được khi không có mạng đến các trang nguồn, không phụ thuộc crawling/model thứ hai hoặc vector database. Tận dụng Gemini chung và các guard hiện có. Các tổ hợp được mô tả minh bạch thay vì đưa điểm số chưa được hiệu chỉnh.

Trade-off: catalog cần người review/cập nhật; chưa có benchmark độc lập về chất lượng dự đoán. Tám mẫu không bao phủ mọi lừa đảo, so khớp nhiều câu có thể thiếu ngữ cảnh; UI chỉ ghi điểm tương đồng. Bản frontend chứa một artifact tĩnh nên phải regenerate khi metadata đổi; parity test kiểm soát drift trong repo. Backend ở máy khác dùng phiên bản khác vẫn cần team đồng bộ cùng commit.

## Chạy kiểm tra

Từ repo root:

```sh
cd backend
uv run --frozen python -m app.modules.scam_assistant.export_knowledge --check
uv run --frozen pytest -q app/modules/scam_assistant/tests/test_knowledge.py
```

Khi sửa knowledge, sinh lại artifact bằng `uv run --frozen python -m app.modules.scam_assistant.export_knowledge` trong backend; không sửa tay file generated. Test web: `cd frontend/web && npm test && npm run build` từ root.

## Demo trực tiếp

Mở http://127.0.0.1:5173/#/message, dán:

> Ngân hàng yêu cầu gửi mã OTP cho tôi để xác minh tài khoản.

Bấm Kiểm tra → Căn cứ cảnh báo → Quy tắc & nguồn đối chiếu. Xem mã rule, điều kiện, trường hợp chưa đủ kết luận, quote và link Vietcombank. Đây là lời nhắn synthetic, không phải bằng chứng tra soát người gửi.

Thử tiếp biên lai thúc ép giao hàng hoặc yêu cầu chuyển tiền vào tài khoản an toàn để thấy mẫu tương đồng khác. Tin “Không gửi OTP cho người khác. Chiều nay mình gặp nhau…” không nên sinh cảnh báo hoặc source. Với ảnh, quote là text OCR nên phải đối chiếu với ảnh gốc.

## Kết quả kiểm chứng

Kết quả/lệnh thực chạy được ghi ở status Nguyên Khang. Lượt live ban đầu trên Chrome có 4 text synthetic: authority+OTP DANGEROUS; điều tra+tiền+giữ bí mật SUSPICIOUS; biên lai thúc ép SUSPICIOUS; tin phòng tránh/hẹn gặp SAFE. Tất cả REAL/ANALYZED, không page error. Risk vẫn theo policy hiện hành, không nâng nhãn chỉ vì nhiều rule lặp hoặc có citation.

Đã mở accordion, kiểm link nguồn HTTPS, điều kiện/counterexample và mobile 390px không tràn. Không dùng offline/mock tests làm bằng chứng gọi Gemini thật. Không dùng mẫu nhỏ này để công bố accuracy/tác động xã hội; không có API blacklist/tra người/tra tài khoản mới.

## Phản biện

- **Có nguồn ngân hàng nghĩa là đã xác minh tin nhắn ngân hàng?** Chưa. Nguồn là hướng dẫn hành vi; người gửi và giao dịch vẫn cần kiểm tra qua kênh chính thức.
- **Vì sao không lấy nguyên model/repo về?** Cần kiểm giấy phép, provenance dữ liệu và benchmark trước; code scoring của dự án khác không trở thành chuẩn xác suất cho sản phẩm này. Đã đọc source/metadata và ghi quyết định ở SOURCES.md.
- **Cùng quote được rule và AI nhận thì độ tin cậy nhân đôi?** Không. Khử trùng theo code, giữ attribution; không coi lặp là chứng cứ độc lập và không tự cộng điểm ở UI.
