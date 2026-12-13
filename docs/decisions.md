# ShipCODE SENTINAL — Quyết định và điểm chưa xác minh

**Writer tích hợp:** Long. “Đã chọn” nghĩa là chọn trong kế hoạch, không phải đã triển khai/kiểm chứng. Chỉ đổi quyết định dùng chung sau khi báo owner bị ảnh hưởng và cập nhật contract/caller/tests.

**Quyết định người dùng 12/12/2026:** dừng Voice, Trung Khang chuyển sang cùng Long làm Job
Scam độc lập. Ownership từng file/task tại plan mục 3.4/8. Voice/audio giữ enum/code/test
lịch sử, không còn tiêu chí bắt buộc của MVP hiện tại; nội dung Voice bên dưới là lịch sử.
Đợt thay đổi được user duyệt thì kiểm tra, commit và push main trong cùng đợt, không hỏi lại
riêng push, không tự tạo branch. Giải conflict giữ thay đổi hai phía, không force-push/reset;
xác nhận remote commit trước khi báo đã lên repo. User đã duyệt xuất bản Job + phân công TK.

## D-01 — Tên, phạm vi và MVP — ĐÃ CHỌN

- Tên hiển thị **ShipCODE SENTINAL**, identifier kỹ thuật dùng `shipcode_sentinal`/`shipcode-sentinal`.
- Anti-Scam hiện có ba detector hoạt động: Phishing, Scam Assistant, Job Scam; Voice dừng theo người dùng 12/12/2026. Trung Khang cùng Long phát triển Job độc lập, ownership file ở plan mục 3.4. Frontend web responsive; phân biệt nhóm chức năng người dùng và module nội bộ.
- Native, bot, extension, video, history, ScamGraph, LLM Gateway và Agent Security sau Gate 4, không tự bắt đầu.

## D-02 — Source và stack — ĐÃ CHỌN, PHIÊN BẢN KHÓA MỘT PHẦN

- Một modular monolith `backend/app/`, Python 3.12, FastAPI + Pydantic; không import từ thư mục phân công có dấu gạch ngang.
- Frontend React + TypeScript + Vite, Vitest/Testing Library, Node 22 đáp ứng engines của package được chọn; npm lock tại `frontend/web/`.
- Backend uv với `backend/pyproject.toml`/`uv.lock`, Ruff, pytest, mypy. Long chọn và thử versions trước khi ghi vào README.
- PostgreSQL, SQLAlchemy 2 và Alembic. **Long chốt 12/12/2026: AsyncSession + asyncpg**, session_factory inject vào repository, transaction do repository quản lý; không dùng DB blocking trong event loop. Binding và tình trạng thực thi ở [API mục 2](api.md#session-và-repository-n-03--async-đã-chốt).
- Không thêm Redis/Celery/vector DB/Neo4j hoặc hạ tầng phụ khi chưa cần. Background cleanup có thể thuộc process demo; giới hạn multi-instance phải ghi rõ.
- Cơ sở cấu trúc: [FastAPI multiple files](https://fastapi.tiangolo.com/tutorial/bigger-applications/). Yêu cầu runtime web phải kiểm lại theo [Vite guide](https://vite.dev/guide/) lúc cài.

Ghi nhận triển khai 12/12/2026 (Long, bước L-03): đã thiết lập phần package/schema/context và kiểm thử module với Python 3.12.13, Pydantic 2.14.4, pytest 9.2.0, Ruff 0.17.7, mypy 1.20.2; phiên bản đầy đủ trong `backend/uv.lock`. Đây là subset của Foundation, chưa có FastAPI/uvicorn/HTTP/config đầy đủ hoặc dependency của các owner khác. Không xem các phiên bản này là đã kiểm chứng với toàn stack tương lai.

Đợt tháo dependency L-01/N-01/N-03, 12/12/2026:

| Dependency | Version trong lock | Quyết định / giới hạn |
| --- | --- | --- |
| Pydantic | 2.14.4 | Giữ bản đã thử với Long; bản 2.13.4 Nghĩa báo chưa phải lock chung, chờ chạy source N-01 trên lock này |
| google-genai | 2.34.0 | Pin bản Nghĩa báo đã thử, không tự nâng major; chỉ smoke config/schema tại máy Long, chưa provider/key thật |
| SQLAlchemy[asyncio] | 2.0.49 | Pin bản Nghĩa yêu cầu, greenlet được khóa cùng |
| Alembic / asyncpg | 1.20.1 / 0.32.0 | Cài/import được Python 3.12 Windows; chưa migration/transaction PostgreSQL thật |
| tldextract | 5.4.0 | Snapshot offline, cache/network tắt khi khởi tạo; PSL không là reputation |
| Pillow / zxing-cpp | 12.3.0 / 3.2.2 | Extra `qr`, cài wheel và thử PNG QR synthetic local; chưa N-02/HTTP QR pipeline |

Lý do chọn async: hợp với orchestration async sẵn có, một engine chung nhưng session riêng/lần save, không giữ connection chờ AI; trade-off là transaction phải được await và tránh implicit ORM I/O/lazy loading. Theo [SQLAlchemy asyncio](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html), không chia sẻ AsyncSession giữa các task. [Alembic async recipe](https://alembic.sqlalchemy.org/en/latest/cookbook.html#using-asyncio-with-alembic) là căn cứ cho env.py do Nghĩa triển khai.

Phishing ML P0: **rule-only**, không cài torch/transformers/scikit-learn hay tải urlbert khi chưa biết tài nguyên deploy/license/metrics. Quyết định này để hoàn tất URL pipeline nhẹ trước, không khẳng định rules tương đương mô hình. QR chọn binding local [zxing-cpp + Pillow](https://github.com/zxing-cpp/zxing-cpp/tree/master/wrappers/python); [tldextract](https://github.com/john-kurkowski/tldextract#how-to-use-a-local-suffix-list) mặc định có fetch PSL nên bắt buộc cấu hình offline như contract. Kiểm tra nguồn và wheel ngày 12/12/2026. Các tham khảo sản phẩm ScamShield/LinkedIn trong README Job Scam còn áp dụng cho evidence/limitation; không có công bố để suy ra driver/ORM nội bộ của họ.

## D-03 — AI provider — ADAPTER ĐÃ CHỌN, MODEL/KEY CHƯA XÁC MINH

- Một adapter `google-genai`, model từ `GEMINI_MODEL`, key chỉ backend. Không chép model ID từ ví dụ chưa thử với tài khoản team.
- Nghĩa xác minh text/structured output/image/audio của model thực tế và ghi ngày/model/quota/smoke test an toàn. Dựa tài liệu [Google GenAI SDK](https://github.com/googleapis/python-genai), không suy ra mọi model cùng hỗ trợ mọi modality.
- Mặc định `AI_PROVIDER=mock` cho phát triển; UI/response phải hiện MOCK. Không key trong chế độ gemini là typed error, không tự chuyển mock rồi che giấu.
- Output có schema validation; provider không tạo risk score, không sửa hard flag, không được gọi tool. Model chỉ phân tích dữ liệu không tin cậy.
- Mock OCR/STT chỉ trả fixture giả lập đã xác định; file bất kỳ không được nhận nội dung mẫu như kết quả thật.

## D-04 — Transport và file — ĐÃ CHỌN, LIMIT CẦN KIỂM THỬ

- Một analyze endpoint: JSON cho text/URL/job, multipart cho image/QR/audio. Không có upload/history endpoint riêng trong P0.
- Text 10000 ký tự, URL 2048 ký tự; file 10 MiB; ảnh 20 triệu pixel; audio 60 giây. PNG/JPEG/WAV/MP3 là định dạng mục tiêu, chưa xác nhận hỗ trợ trước test decoder/provider.
- Streaming file limit và request overhead phải giới hạn; không đọc toàn bộ upload không giới hạn rồi mới kiểm size. Kiểm extension/MIME/bytes/decoder, decompression và duration.
- Temp private, filename ngẫu nhiên, cleanup trong finally. TK đề xuất TTL cleanup 5 phút cho file bỏ dở; phải xử lý cả crash/process restart và không xóa file đang xử lý hợp lệ.
- Không fetch URL, truy redirect, tự mở QR hoặc gửi link đi reputation service khi chưa có nguồn/ủy quyền riêng.

## D-05 — AI timeout/budget — MẶC ĐỊNH CẦN ĐO

- Timeout từng call 30 giây, toàn analysis 60 giây; tối đa 1 retry cho lỗi tạm thời, tối đa 3 network calls AI/case **gồm retry**.
- Dùng một counter/deadline chung trong context; OCR/STT chỉ chạy một lần và tái sử dụng. Khi hết budget, giữ bằng chứng rule/other module và báo thiếu phần phân tích.
- Request cap không đồng nghĩa giới hạn tiền chính xác. Budget tài khoản/quota và giá model chưa xác minh; Nghĩa/Long ghi cấu hình thực tế trước dùng REAL.
- Phần bị timeout phải hủy/chốt cleanup; không tiếp tục call ngầm vô hạn sau response.
- Long chốt: dùng **một AnalysisBudget** trong context, alias ai_budget/budget cùng identity. N-01 tắt retry SDK, tự reserve từng attempt; P0 không gọi explain_evidence sau fusion để giữ budget cho extraction/detector. Task và mapping ProviderError tại API mục 2.

## D-06 — Risk Fusion P0 — ĐÃ CHỌN, CHƯA HIỆU CHỈNH THỐNG KÊ

**Bổ sung 12/12/2026:** các quy tắc dưới là shared fusion thiết kế ban đầu. Hybrid Phishing HTTP đã có policy riêng tại D-11, được dùng cho URL/QR trong đợt Nghĩa triển khai độc lập theo user. Không diễn giải D-06 thành hành vi đã tích hợp đầy đủ mọi module.

Risk score P0 luôn **null**; dùng rule định tính, không bịa trọng số/độ chính xác.

1. Chuẩn hóa/dedup theo `code + masked evidence chuẩn hóa`; giữ module/source contributors, severity mạnh nhất và hard hợp lệ. Không nhân số lượng cùng một câu thành nhiều bằng chứng độc lập.
2. Nếu có rule `hard=true` mức high/critical đã review, có evidence phù hợp ngữ cảnh → **DANGEROUS**. Model/reputation không tự đặt hard. Model không được hạ risk floor.
3. Không có hard floor nhưng có ít nhất một tín hiệu cảnh báo hợp lệ → **SUSPICIOUS**. Tín hiệu yếu như lương cao/TLD lạ không tự thành kết luận DANGEROUS.
4. Không có cảnh báo, mọi bước cần thiết của các module được chọn đã hoàn thành, có đủ input/evidence để đánh giá và không phải giả lập → **SAFE**, lời hiển thị “Chưa thấy dấu hiệu rõ ràng”. Không đảm bảo nguồn là thật/an toàn.
5. Không có evidence hữu ích hoặc thiếu bước cần thiết mà chưa có cảnh báo → **UNKNOWN/NEED_REVIEW**, không SAFE. Noisy OCR/ASR và provider fail không được coi như nội dung trống bình thường.
6. Một phần module/stage lỗi nhưng còn evidence → **PARTIAL**; risk vẫn theo bằng chứng: hard floor DANGEROUS, warning SUSPICIOUS, không đủ thì UNKNOWN. `PARTIAL` không có quyền ghi SAFE nếu bước bắt buộc còn thiếu.
7. Mock chỉ minh họa expected result của fixture giả lập, luôn MOCK/limitation; không được dùng test/mock output để kết luận input thật.

Module chỉ được đặt `coverage_complete=true` khi hoàn tất pipeline đã định nghĩa cho loại input đó. Phishing chỉ phân tích chuỗi có thể hoàn tất mà không cần model. Scam/job cần bước model nếu thiết kế module dựa vào nó; audio/ảnh cần extraction tương ứng. Rule-only fallback thiếu bước cần thiết là coverage incomplete dù không tìm thấy rule.

**Xác nhận cho TK-02 (12/12/2026):** Voice cần speech_presence → ASR có lời → rules → semantic model + output/evidence validation. ASR/model không hoàn tất hoặc có output bị loại → incomplete, không SAFE. SILENT bỏ qua ASR; UNKNOWN (MP3) không chứng minh có lời. Thêm internal ExtractionResult.has_speech và safe code NO_SPEECH_DETECTED. TK đổi expected_risk của fixture thành tên phản ánh riêng lớp rule khi cập nhật module; Long không sửa fixture của TK. Mode vẫn theo stage thật đã dùng: ASR REAL thành công + semantic lỗi là REAL/PARTIAL, không đổi thành RULES_ONLY chỉ vì bước sau lỗi. Đây là quyết định pipeline, chưa phải nghiệm thu ASR/Voice analyze thật.

Ví dụ strong rule có thể review: **yêu cầu đóng phí để được bắt đầu công việc**, **đề nghị giao OTP/mật khẩu**. Phải phân biệt yêu cầu thực với phủ định, lời khuyên phòng tránh hoặc trích dẫn để hỏi. Không gán hard chỉ vì xuất hiện từ khóa.

Các mức này là chính sách MVP để test, không phải xác suất lừa đảo hoặc benchmark. Thay đổi phải thêm regression tests trong L-02 và thông báo UI/module owner.

## D-07 — Privacy/persistence — ĐÃ CHỌN

- Lưu case/signals/module execution tối thiểu, masked evidence/entity, mode/status/timestamp; không raw input, full transcript, audio/image/video, model prompt hoặc secret.
- Không public case/history/download; case ID không thay auth. Nếu thêm tính năng này sau Gate 4, TK/Long phải thiết kế account/session/ownership/retention riêng.
- Trước model phải giảm PII không cần thiết khi khả thi. Ảnh gửi OCR/vision và raw audio gửi STT/multimodal vẫn có thể chứa PII trước extraction: phải thông báo và xác minh chính sách, không hứa đã che toàn bộ file.
- P0 chưa cần liên kết raw phone/account thành graph. Hash/HMAC hoặc correlation chỉ thêm khi có mục đích hợp lệ, nguồn/retention và task riêng.

## D-08 — Baseline security — CHỌN MỤC TIÊU, CHƯA TRIỂN KHAI

- CORS allowlist cấu hình, secrets env, generic errors, redacted logs và upload limits. Provider structured output không thay runtime validation.
- Endpoint phân tích local: hiện 20 request/phút/socket-peer/process và admission 4 trước đọc body. In-memory limit chỉ một process; reverse proxy/trustProxy phải cấu hình riêng và được kiểm chứng trước deploy.
- Không quảng bá rate limit như chống DDoS toàn diện. Không thêm auth độc lập cho từng module. P0 không lưu dữ liệu riêng tư truy cập lại qua ID công khai.

## D-09 — Các điểm mở phải xác minh

| ID | Việc còn mở | Owner | Cách tiếp tục khi chưa rõ |
| --- | --- | --- | --- |
| O-01 | Deadline, hình thức nộp, quyền dùng AI API và code/dữ liệu chuẩn bị | Long + Nguyên Khang | Ghi xác nhận thể lệ; không tự invent trọng số/giờ nộp |
| O-02 | Gemini model, API key, modality, quota/budget | Nghĩa | Adapter/mock/rules trước; mode và lỗi rõ |
| O-03 | Driver/session đã chốt asyncpg/AsyncSession; còn môi trường DB và N-03 implementation | Nghĩa + Long | Session factory/config đã có; Docker daemon tắt, chưa PostgreSQL verified |
| O-04 | QR chọn Pillow/zxing-cpp; còn decoder N-02, OCR/STT thực tế và hosting | Nghĩa/TK/NK theo owner | Wheel QR đã thử synthetic; giữ media tắt trước nghiệm thu pipeline |
| O-05 | Allowlist/reputation dataset, nguồn/ngày/license | Nghĩa | Heuristic trên chuỗi, không bịa nguồn/độ tin |
| O-06 | Hosting/domain/HTTPS/CORS/proxy/rollback | Long + NK + TK | Demo local, tài liệu lệnh/backup; deploy khi được phép |
| O-07 | Mô hình xác thực deepfake chuyên dụng | Trung Khang | Chỉ voice-scam transcript, ghi giới hạn |
| O-08 | Retention của metadata theo môi trường demo | Nghĩa + Trung Khang | Dữ liệu giả lập, không mở history; chốt trước dữ liệu thật |

Khi đóng điểm mở, ghi ngày, người quyết định, bằng chứng/config an toàn, ảnh hưởng contract và trade-off. Không đưa key hoặc payload thật vào đây.

## D-10 — Job Scam độc lập theo yêu cầu Long — ĐÃ SMOKE AI THẬT, CHƯA NGHIỆM THU SẢN PHẨM

Ngày 12/12/2026, Long yêu cầu tự chủ các phần AI và phần còn thiếu của Job Scam, không chờ
thành viên khác, giữ tương thích repo. Cho phép adapter Gemini/OCR/privacy/entities và nguồn
chính thức riêng **trong job_scam**, thay giới hạn cũ bắt buộc chờ shared helper cho module này.
Không thay quyền sở hữu provider/helper của team, không thêm server/DB/frontend hoặc sửa public
response. Các task API/orchestrator/Fusion/persistence chung vẫn theo plan, chưa hoàn tất.

- Adapter dùng SDK google-genai đã khóa, model/key qua env, async client có scope, schema strict,
  không tools, SDK retry attempts=1; adapter tối đa một retry có reserve counter chung. OCR và
  semantic dùng cùng budget/deadline. Tham khảo [SDK chính thức](https://googleapis.github.io/python-genai/),
  kiểm installed source 2.34.0. Job CLI đọc root `.env` bằng `dotenv_values` (python-dotenv
  1.2.4), không sửa process env/interpolate; shell env ưu tiên. Không áp dụng loader này vào
  startup backend chung. `--check-config` chỉ kiểm presence, không network/in key. Tham khảo
  [python-dotenv chính thức](https://bbc2.github.io/python-dotenv/).
- Model mặc định Job CLI là `gemini-3.5-flash-lite`, stable có text/image/structured output theo
  [Google model docs](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite), kiểm
  12/12/2026; override bằng GEMINI_MODEL, không fallback model tự động. Đã smoke inference
  thật 2 text +1 ảnh synthetic, 4 attempts; chưa benchmark/quota dài hạn. Key chỉ root.env
  ignored, không commit. Shared provider Nghĩa vẫn giữ cấu hình riêng của nó.
- Gửi `response_json_schema` giữ `additionalProperties=false`; system policy từ code, tools
  và automatic continuation tắt. Kiểm JSON object <=128 KiB, không key trùng/NaN/Infinity;
  generation báo chưa hoàn tất/tool call bị loại. Test SDK serialization qua HTTPX MockTransport
  đã chạy, không phải network Gemini thật. Evidence/facts vẫn phải khớp text đã che.
- Text mask trước semantic; ảnh chỉ re-encode bỏ metadata, chưa che nội dung nhìn thấy và cần
  opt-in. Image validation local dùng extra job-media/Pillow đã có trong lock QR, không OCR server.
- Kiểm chứng bắt đầu bằng catalog nguồn chính thức đã review (FPT/Vietcombank); chỉ đối chiếu
  kênh, không pháp lý/danh tính. Catalog tối đa 30 ngày. Ngoài coverage → UNKNOWN; chưa triển
  khai tra cứu mọi doanh nghiệp hoặc crawler. Nguồn/ngày/phạm vi tại references.json và README.
- `httpx` 0.29.0 nay là dependency trực tiếp (trước là transitive), bounded stream HTTPS/exact
  host allowlist, không redirects/proxy env, max 6 requests/4 pages/512 KB mỗi trang/8 s mỗi request.
  Dựa [HTTPX async streaming](https://www.python-httpx.org/async/); DNS kiểm public IP nhưng chưa
  pin DNS transport, vì vậy không nhận host/catalog từ client. Chỉ đọc nguồn chính thức do server
  quản lý; không fetch URL người dùng gửi hoặc chạy JavaScript từ trang.
- Search tùy chọn dùng [Brave Web Search API](https://api-dashboard.search.brave.com/documentation/services/web-search),
  chỉ tìm đường dẫn trên careers host đã đăng ký; không coi snippet là bằng chứng và không gửi
  nguyên tin. Không key thì không search. Chưa nghiệm thu Brave thật; cần quota/budget tài khoản.
- JobPosting JSON-LD cần khớp công ty/vị trí và không hết hạn; lương chỉ so VND/tháng rõ ràng.
  Source URL là trang thực sự đã đọc; posting_url là URL bài công bố trong metadata, có thể chưa
  được fetch riêng. Match tên vị trí đơn lẻ không đủ coverage, cần URL bài ứng tuyển tương ứng.
- `JobScamModule.analyze` trả ModuleResult chung; CLI trả JobReport có verdict chỉ phạm vi Job.
  Signal nguồn đối chiếu không hard, score null; global fusion vẫn thuộc L-02. Core analyze cũ
  giữ tương thích content-only. Injection dùng lại provider/helper team khi có, không bắt buộc.

Trade-off: chủ động chạy/test module, đổi lại phải duy trì adapter/privacy nhỏ của riêng Job và
coverage nguồn ban đầu hẹp. Tham khảo ScamShield/LinkedIn theo README ở mức xử lý có bằng chứng,
không suy ra kiến trúc nội bộ hay số đo tương đương. Primary sources kiểm tra ngày 12/12/2026.

## D-11 — Hybrid Phishing HTTP — ĐÃ TRIỂN KHAI LOCAL, CHƯA NGHIỆM THU TOÀN SẢN PHẨM

Theo yêu cầu Nghĩa ngày 12/12/2026, ghép giao diện Khang với backend chung và hoàn thiện Phishing độc lập, bàn giao Long hợp nhất sau. Source `services/phishing_pipeline.py`, HTTP `api/analysis.py` và startup `main.py`; không tạo backend/DB riêng.

- Dedup `code+masked evidence`. TI verified MATCH → DANGEROUS, source reputation/hard=false; ML positive hoặc rule medium+ hoặc hai low → SUSPICIOUS; không có signal và đủ validation/rules/ML âm tính/TI NO_MATCH thì SAFE (UI: Chưa phát hiện rủi ro); thiếu coverage hoặc còn signal yếu thì UNKNOWN. Score null. Policy SAFE hẹp này thay quy định không SAFE trước đó theo phản hồi Nghĩa 12/12. Đây là policy định tính, không xác suất đã hiệu chuẩn; khác D-06 về một low và authority của reputation. Shared Job fusion chưa đổi; cần Long review khi hợp nhất.
- Rules đọc full URL offline; ML dùng 21 feature hostname, bỏ `www`, scheme/path/query/userinfo/port để giảm acquisition bias. Chọn Random Forest 64 cây tự train CPU: validation F1 74,55% so LR 70,84%; fit 31,70 giây, không cần Modal/GPU. Bỏ v1 F1~99,48% vì học dấu vết thu thập; không quảng bá số đó. Hostname-only không nhận diện malicious path trên domain lành.
- UCI PhiUSIIL 2024, CC BY 4.0, label gốc 1=legitimate/0=phishing. Domain-disjoint train/validation/test; threshold 0,36 chọn validation. Test 33.957 URL/29.770 domain: precision 81,65%, recall 67,95%, F1 74,17%; hybrid bằng ML. FP tăng từ 1.920 của LR lên 2.070 của RF (FPR 10,15%). Đây là đánh giá nội bộ một nguồn; test tái dùng sau audit (exploratory), chưa untouched lockbox/external benchmark. Không dùng LegitPhish chưa rõ provenance.
- Model runtime JSON 3,90 MiB, validate checksum/schema/tree/size/depth, không pickle, remote code hoặc network lúc import. Artifact/dataset ignored; đồng đội cần train hoặc nhận artifact riêng trong team. Pretrained URLBERT candidate mới đọc card/config/metadata, chưa download weights/inference nên không so A/B quality. Inference không cần sklearn.
- TI: Google Safe Browsing v5 endpoint cố định, timeout 3 giây, không redirect/proxy env, tuân cacheDuration kể cả negative; hỗ trợ JSON và Protobuf. Chỉ gửi root/`www` công khai; bỏ URL nhạy cảm, không fetch URL đích. Local registry chỉ verified entry còn hạn; không dùng tập benchmark làm threat list. Adapter live example.com trả HTTP 200/NO_MATCH ngày 12/12; không coi NO_MATCH là an toàn. Phi thương mại dùng Safe Browsing; thương mại cân nhắc Web Risk, cần adapter riêng.
- Gemini nhận evidence code/message/source, không raw URL/text hoặc quyết định risk. Chỉ chọn câu từ catalog bằng chứng backend qua schema enum và membership check; đổi lại lời giải thích ít linh hoạt. Opt-in `PHISHING_GEMINI_EXPLANATIONS`; lỗi AI giữ local decision. Live một attempt/9,862 giây đã kiểm. Ảnh OCR cần `ALLOW_EXTERNAL_MEDIA`; không gọi OCR là Visual Brand Detection.
- QR PNG/JPEG giải mã local bằng zxing-cpp/Pillow rồi cùng pipeline; URL dataset → QR là test decoder/integration, không benchmark camera. Web có nút camera cam và annotation đỏ/vàng; Unicode mixed-script/confusable là heuristic hữu hạn, không đầy đủ UTS #39 hay xác minh thương hiệu. Extension MV3 Load unpacked chỉ gửi khi user bấm, activeTab + loopback API; ID origin khớp chính xác. Phone camera, Visual Phishing/brand registry, Redirect Analysis trong môi trường cô lập chưa nghiệm thu/triển khai.
- HTTP admission 4 trước đọc body, rate-limit 20/phút/socket-peer/process; DB một transaction metadata đã mask. Không public history/auth API. Bản merge đã ghép Scam Assistant, Job assess/catalog và Phishing; Job live source fetching không bật trong HTTP. Fusion giữ risk cao nhất và lỗi từng module; PARTIAL khi một module lỗi nhưng vẫn có bằng chứng, UNKNOWN/NEED_REVIEW khi thiếu toàn bộ bằng chứng. SAFE không được giữ khi DB lỗi hoặc trạng thái thiếu coverage. Không tuyên bố toàn bộ sản phẩm đã được nghiệm thu.

Các điểm O-03/O-04 đã có PostgreSQL local/QR được kiểm thực tế tại máy Nghĩa, không đại diện hosting/team. Voice/audio O-07 dừng; giữ shim/enum tương thích, không mở lại ASR. Bằng chứng và hướng dẫn tại status Nghĩa/README, không có secret hoặc raw URL dataset trong tài liệu chung.

## D-12 — Giữ ScamGraph, bỏ hai mở rộng ít giá trị trong phạm vi demo

Theo phản hồi Nghĩa ngày 12/12/2026:

- Khôi phục ScamGraph bố cục vòng tròn, animation đổi tâm và panel chi tiết cũ. Chế độ **Minh họa** ghi rõ dữ liệu giả; **URL của bạn** dùng API thật, PSL offline/private suffix, chỉ nối cùng registered domain. Giữ cả URL không có quan hệ; không bịa báo cáo/risk/date/phone/account cho dữ liệu thật. Không history/cross-user graph hoặc kết luận cùng nhóm lừa đảo.
- Gỡ đối chiếu 3 brand bằng chữ OCR, field/signal liên quan. Chữ nhắc tên ngân hàng không đủ chứng minh giao diện giả. Yêu cầu ảnh chụp toàn trang cần nhận diện thương hiệu từ ảnh + đối chiếu domain + đánh giá false positive. [Phishpedia](https://github.com/lindsey98/Phishpedia) là hướng tham khảo đã đọc README, chưa tải model/dataset hoặc tích hợp; không quảng bá là chức năng hiện có. OCR/receipt/URL trong ảnh vẫn giữ.
- Gỡ worker root-only HEAD, API và UI redirect; privacy policy bỏ path/query nên không kiểm được phần lớn link cần xét. Trình duyệt tự theo chuyển hướng không đồng nghĩa phát hiện phishing; [Chrome webNavigation](https://developer.chrome.com/docs/extensions/reference/api/webNavigation) có các sự kiện điều hướng, nhưng extension hiện chỉ quét khi người dùng bấm. Không tuyên bố tự chặn/theo dõi URL tự động.
- Giữ trọng tâm URL/QR local, Unicode/confusable, local ML, TI, giải thích evidence, benchmark và extension. Không thêm feature mới trong đợt này. N-X02/X03 là REMOVED theo lựa chọn sản phẩm, không ghi DONE cho visual phishing đầy đủ.

## Phụ lục D-11 — Kết quả thử nghiệm Phishing

Random Forest dùng 64 cây và 21 đặc trưng hostname. Để tái tạo JSON local với CSV đã được cấp quyền, chạy từ `backend/`:

```sh
uv sync --frozen --extra qr --extra training
uv run --frozen --extra qr --extra training python -m app.modules.phishing.training --dataset phish_dect/data/PhiUSIIL.csv --model ../docs-nghia/models/url-random-forest.json --output ../docs-nghia/evaluation --algorithm random-forest
```

Nguồn [UCI PhiUSIIL, 2024](https://archive.ics.uci.edu/dataset/967/phiusiil+phishing+url+dataset), CC BY 4.0; label gốc 1=legitimate, 0=phishing. SHA-256 CSV: `a236549cd369cd80bd478ff8e1779cbf44c58d5c3f79f7a51a1adbed7d06d1c6`. Chia theo registrable domain, không overlap; threshold chọn validation. Test nội bộ 33.957 URL/29.770 domain chưa gặp:

| Phương pháp | Precision | Recall | F1 | p95 CPU ấm |
| --- | ---: | ---: | ---: | ---: |
| Rule (medium+ hoặc hai low) | 100,00% | 0,78% | 1,55% | 0,098 ms |
| ML Random Forest | 81,65% | 67,95% | 74,17% | 2,314 ms |
| Hybrid ML OR rule | 81,65% | 67,95% | 74,17% | 2,292 ms |

ML/Hybrid confusion matrix: `[[TN=18334, FP=2070], [FN=4344, TP=9209]]`, FPR 10,15%. LR baseline F1 70,79%, FP 1.920; RF tăng recall nhưng cũng tăng false positive. Các ngân hàng Việt Nam được sanity-check không còn vượt threshold trong mẫu thử nhỏ; không phải bảo đảm mọi domain ngân hàng. Latency lấy 1.000 mẫu, không gồm HTTP/network/UI; chênh lệch Hybrid/ML nhỏ là biến thiên đo. Hybrid chưa gồm TI/Gemini và chưa cải thiện metrics so ML. Test đã dùng lại sau audit v1, là **exploratory**, chưa phải lockbox/nguồn độc lập hoặc temporal/live validation. Model không nhìn path và chưa hiệu chuẩn.
