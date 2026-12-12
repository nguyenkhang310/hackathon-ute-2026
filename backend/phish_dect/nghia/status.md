# ShipCODE SENTINAL — Status Trung Nghĩa

Cập nhật 12/12/2026. Baseline lượt này main@09045db sau pull fast-forward giao diện Khang từ 8b61beb. User giao hoàn thiện độc lập Phishing/provider/DB và ghép HTTP/frontend; commit/push theo nhóm. Đây là báo cáo thực thi, không phải Gatekeeper PASS.

## Kết quả theo task

| ID | Trạng thái | Phần đã kiểm chứng / giới hạn |
| --- | --- | --- |
| N-01 | VERIFIED component + một Gemini explanation live | Provider pool key, rotation/cooldown, strict schema, timeout/budget, OCR component. Task analyze_voice đã tắt; media/audio helper và enum tương thích còn giữ, HTTP audio/video 415. |
| N-02 | VERIFIED local URL/QR/HTTP | URL validation/rules + PSL offline, QR PNG/JPEG local. 6 QR từ test dataset giải mã đúng, HTTP 200 và case tồn tại PostgreSQL. Camera điện thoại NOT TESTED. |
| N-03 | VERIFIED PostgreSQL local | PostgreSQL 17.12/asyncpg, migration head 0001, một transaction, rollback/constraint/concurrency/cancellation. 9 DB integration tests; HTTP đã lưu 6 case QR thật. Không public history. |
| N-04M | IMPLEMENTED / đánh giá nội bộ | Logistic Regression hostname-only, JSON runtime 4.347 bytes; model/dataset ignored. Chưa external/temporal validation. |
| N-04T | IMPLEMENTED adapter / live BLOCKED key | Safe Browsing v5 + local verified expiring registry, timeout/cache/privacy. Missing key hiện NOT_CONFIGURED; không ảnh hưởng core local. |
| N-04I | VERIFIED Phishing end-to-end local | Web Khang → API → rules/ML/TI → policy Phishing → metadata DB → kết quả. Job HTTP content-only; Scam Assistant chưa nối. |
| N-05 | DEFERRED | Visual Brand Detection và Redirect Analysis chưa triển khai; không fetch URL tùy ý. Cần task riêng/isolation cho redirect. |

## Luồng và file chính

- app/main.py: một FastAPI app, lifespan provider/DB, CORS local, admission 4 trước đọc body, 30 request/phút/peer/process.
- app/api/analysis.py: JSON text/url/job, multipart image/QR, generic safe errors, bounded upload, persistence masked; audio/video 415.
- app/services/phishing_pipeline.py: rules + local ML + TI → policy D-11 → Gemini evidence explanation tùy chọn; không fetch URL, không gửi raw URL/text sang Gemini để giải thích.
- app/modules/phishing/{rules,features,ml,training,threats,qr}.py: validation/PSL, canonical host features, JSON inference, train/evaluate, official TI adapter, QR decoder.
- app/services/ai_provider/provider.py: task analyze_job/analyze_scam/explain_evidence, pool key theo shared context.budget (tối đa 3 attempts gồm retry), SDK tools tắt, strict output; không âm thầm đổi mock.
- app/database/{models,repository}.py và migrations/: metadata-only; không raw input/prompt/image/QR. SQLAlchemyAnalysisRepository(session_factory).save_analysis(case,signals,executions) là async một transaction.
- frontend/web/src/components/PhishingDetails.tsx + ResultCard/apiResponse/types: ML chưa hiệu chuẩn, rule count, TI status và Gemini explanation; risk giữ nguyên từ backend.

Shared schemas/context không đổi. Module detector analyze(PreparedInput,AnalysisContext)->ModuleResult vẫn độc lập; HTTP hybrid policy là lớp ghép, cần Long review/hợp nhất vào orchestration của team. API/D-11 đã ghi rõ khác shared D-06: verified TI MATCH → DANGEROUS/hard=false; medium+ hoặc hai low hoặc ML positive → SUSPICIOUS; còn lại UNKNOWN, không SAFE, score null.

## Benchmark đúng phạm vi

Nguồn UCI PhiUSIIL 2024, CC BY 4.0, dataset 967; nhãn gốc 1=legitimate/0=phishing. CSV SHA-256 a236549cd369cd80bd478ff8e1779cbf44c58d5c3f79f7a51a1adbed7d06d1c6. LegitPhish chưa xác minh đủ nên không dùng. Giữ 234.663/235.795 URL; train 167.072, validation 33.634, test 33.957; không trùng registrable domain.

| Method | Precision | Recall | F1 | p95 warm CPU |
| --- | ---: | ---: | ---: | ---: |
| Rule medium+ OR hai low | 100,00% | 0,78% | 1,55% | 0,117 ms |
| ML hostname | 81,53% | 62,55% | 70,79% | 1,171 ms |
| Hybrid ML OR rule | 81,53% | 62,55% | 70,79% | 1,220 ms |

ML/Hybrid [[TN,FP],[FN,TP]] = [[18484,1920],[5076,8477]]. Threshold 0,395 chọn validation; model_id url-logistic-f20b60497b9747ff. Latency 1.000 mẫu local ấm, không HTTP/network/UI; Hybrid chưa gồm TI/Gemini, chưa cải thiện hơn ML. Test 29.770 domain chưa gặp nhưng đã dùng lại sau audit v1; không untouched lockbox hoặc benchmark nguồn độc lập. Không dùng F1 v1 ~99,48% vì acquisition bias. Host-only không phát hiện malicious path trên domain lành. Sáu QR test chứa 3 legit/3 phishing; model bỏ sót 2 phishing: giữ ca này để minh họa giới hạn, không chấm accuracy từ 6 mẫu.

Pretrained URLBERT candidate chỉ đọc card/config/metadata tại fd962a5cd04e20ceed46aa8a6e31a2b40d4c8916, chưa tải/chạy: không có A/B quality claim. Chọn baseline sklearn nhẹ vì kiểm soát pipeline/artifact và thời gian tích hợp.

## Bằng chứng chạy thực tế

Python 3.12.6; uv sync --frozen --extra qr --extra training thành công. Thêm FastAPI/uvicorn/python-multipart vào shared lock; training extra optional, inference không cần sklearn.

Tại backend, opt-in PHISHING_TEST_DATABASE_URL từ root .env trong process, không in credential:

```powershell
.venv/Scripts/python.exe -B -m pytest app/modules tests app/services/ai_provider/test_provider.py app/database/test_repository.py app/database/test_postgres.py -q -p no:cacheprovider
```

**1.217 passed, 132 subtests passed in 60.50s, exit 0**; có 9 PostgreSQL integration thật. Không bỏ assertion hoặc skip lỗi. QA custom chạy độc lập focused 153 passed +130 subtests/16,64 s; Ruff và mypy 11 source files đều exit 0. Frontend npm test: 33/33; npm run build gồm tsc/vite exit 0.

Chrome thật: URL synthetic → POST 200 → có ML/TI trên UI; desktop 1440×1100 padding sidebar đúng 256px, mobile emulation 390×844; không overflow. Không coi emulation là phone camera test. QR 6/6 decode trùng URL gốc → HTTP 200 → kiểm case thật tồn tại DB, không gọi ngoài.

Gemini live mới: gemini-3-flash-preview, evidence synthetic chỉ code/message/source, 1 attempt, 11,531 s, explanation schema hợp lệ, risk SUSPICIOUS giữ nguyên khi bật/tắt AI. .env vẫn mock/explanations=false để tiết kiệm quota. Trước đó text/OCR component đã smoke live; ASR là lịch sử, đã dừng và không dùng cho release.

Reviewer read-only không còn finding HIGH/MEDIUM mở trong phạm vi sau sửa model path/admission/TI subdomain/health. Xác minh request thứ 5 trả 503 và không đọc body; cancellation trả đủ slot. Sanity canonical model 4host×5biến thể không đổi probability; không phải accuracy proof. Skills repo-file-lifecycle, hackathon-guarded-data, hackathon-test-evidence, hackathon-threat-check được đọc thủ công theo task; auto-trigger NOT VERIFIED.

## Long / Nguyên Khang cần nhận

1. Dùng entrypoint app.main:app và optional phishing_details; UI tương thích response cũ. Long review D-11 khi hợp nhất shared fusion; Job HTTP chưa dùng official sources adapter/full fusion. Khang nối Scam Assistant và giữ prototype chưa có backend được phân biệt.
2. Model JSON/dataset không push: train theo root README hoặc chuyển riêng trong team. Máy khác không có artifact sẽ nhận ML unavailable/PARTIAL, không giả success. Không chuyển key/DB URL qua chat.
3. Root .env riêng: Gemini model/pool key, DATABASE_URL PostgreSQL+asyncpg, PHISHING_MODEL_PATH; Safe Browsing key còn thiếu. Hướng dẫn tạo key và lệnh chạy/benchmark ở root README.
4. Safe Browsing là nguồn cảnh báo, không ground truth của benchmark; không seed local registry bằng test labels để tăng điểm. Root-only privacy giảm coverage. API outage giữ local result.
5. Còn NOT TESTED/BLOCKED: TI live, camera thật, production/HTTPS/proxy/CORS/retention, model external/temporal validation, toàn hệ thống ba module. Visual/Redirect chưa có, không gọi OCR là visual phishing chuyên dụng.

## Kiến thức / phản biện

- Vì sao F1 giảm từ ~99,5% xuống 70,79%? Bỏ dấu vết cách thu thập dataset; số mới khó hơn, vẫn còn bias. Không có bằng chứng model chính xác ngoài đời tới mức đó.
- Threat Intelligence có chấm model không? Không. Benchmark dùng nhãn dataset; TI tra cứu độc lập, NO_MATCH không là SAFE.
- Gemini lỗi có dừng sản phẩm không? Rules/ML local tiếp tục, giữ risk và báo stage unavailable; Gemini không có quyền đổi risk.
- Vì sao dùng chung với Long? Một schema/context/budget/DB/HTTP cho nhiều detector, tránh kết quả và transaction mâu thuẫn; phần fusion/Job còn cần hợp nhất theo phạm vi đã nêu.
