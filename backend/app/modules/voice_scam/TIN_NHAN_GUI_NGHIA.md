# Tin nhắn gửi Nghĩa — cập nhật DeepVoice

Nghĩa ơi, mình gửi tình hình phần DeepVoice của **ShipCODE SENTINAL** để bạn đọc code,
review và đề xuất cải tiến. Cập nhật ngày **12/12/2026**, đối chiếu repo tới `6087b32`;
code và pilot Voice chính nằm ở `90b0d58` và `dea1f7d`.

**Hiện tại: đã chạy model thật trên Mac và nối API, nhưng chất lượng nhận diện giọng Việt
chưa đạt. Chưa fine-tune. Đừng hiểu “chạy được” là đã phân biệt thật/giả đáng tin cậy.**

**1. Mình đã làm được gì?**

Có hai nhánh riêng:

- **Phân tích âm thanh:** WAV/MP3 → kiểm file/chất lượng → FFmpeg về mono 16 kHz → AASIST-L
  local → điểm từng đoạn và điểm tổng hợp. Model không gọi Gemini, không gửi audio ra ngoài.
- **Phân tích nội dung:** khi người dùng chọn `external_ai` và server cho phép, dùng ASR
  trong provider chung của bạn → transcript → Scam Assistant của mình → bằng chứng/lý do/
  hướng xử lý. Nhánh này tìm xin OTP, giả danh, thúc chuyển tiền… chứ không xác thực giọng.

Vẫn một backend, cùng `POST /api/v1/analyze`; điện thoại không phải cài model. Model chạy
trong worker Python optional, CPU 2 threads; tiến trình API không import torch. Giữ nguyên
kiến trúc/trọng số upstream AASIST-L, pin commit và checksum, không tải model khi inference.

File giới hạn **10 MiB / 60 giây**, cần ít nhất 2 giây để chấm; có gate im lặng/âm lượng thấp/
clipping, timeout và cleanup. Cắt cửa sổ 64.600 samples, khung cuối repeat-pad; tổng hợp
`spoof_logit - bonafide_logit` theo thời lượng gốc. Điểm cao hơn nghi spoof hơn, **không phải %**.

API mặc định `audio_processing=local_only`; gửi Gemini cần cả `external_ai` trong request và
`ALLOW_EXTERNAL_MEDIA=true` phía server. Hiện code còn chặn nhánh ASR nếu worker không trả
`SCORED_UNVALIDATED`: thiếu môi trường model cũng chưa chạy được phân tích nội dung audio.
Đây là điểm đáng review, không nên mô tả hai nhánh đã độc lập hoàn toàn về lỗi.

**2. Benchmark tiếng Việt ra sao?**

Đã lấy dữ liệu được cấp quyền từ [HuSTeP VSASV](https://huggingface.co/datasets/hustep-lab/VSASV-Dataset),
CC BY-NC 4.0, revision `92de668616780ed4f3d7f58a82262f82b56b4557`.

- 171 mẫu / 26 speaker IDs. Calibration: 48 thật + 31 spoof; evaluation: 48 thật + 44 spoof.
  Mỗi split 13 IDs, không trùng speaker. Đây là custom split từ bản **train**, không phải
  official test hoặc điểm leaderboard.
- Schema nguồn rất dễ nhầm: **`label` là ID người nói, `utt_type` mới là loại mẫu**.
  Audio nguồn là array float64 + sample rate; importer lưu WAV float32, không normalize/clip.
- Chọn shard/mẫu trước khi xem score, kiểm trùng byte/PCM và leakage. Ngưỡng chỉ chọn trên
  calibration/raw rồi khóa cho evaluation và cả hai stress.

| Điều kiện | Bắt được spoof | Bỏ sót spoof | Báo nhầm giọng thật | EER |
| --- | ---: | ---: | ---: | ---: |
| Raw | 5/44 | 39/44 | 3/48 | 61.36% |
| MP3 64 kbps | 3/44 | 41/44 | 2/48 | 68.75% |
| Telephone mô phỏng | 7/44 | 37/44 | 20/48 | 70.83% |

Coverage 92/92 mỗi điều kiện, không bỏ lỗi để làm đẹp số. Raw AUC 0.4001; đã đối chiếu lớp
upstream (0 spoof, 1 bonafide), không tự đảo dấu score theo đáp án. Riêng raw: phát hiện
**5/20 voice conversion, 0/24 adversarial attack**. Adversarial attack là taxonomy nguồn,
không đồng nghĩa mọi mẫu đều là giọng AI tổng hợp; cần báo riêng khi bàn về deepfake.

Mình giữ `authenticity=UNKNOWN`, `vietnamese_validated=false`, không SAFE cho toàn bộ audio,
không dùng threshold pilot trong runtime. Cảnh báo nội dung vẫn có thể cao dù giọng chưa xác thực.

Máy Khang không đủ đĩa tải toàn corpus: giữ khoảng **57.8 MB**, peak dữ liệu tạm **195.2 MB**,
trần **256 MiB**, shard Parquet tạm đã xóa. Tổng mạng tuần tự khoảng 987 MB; optional venv
riêng khoảng 583 MiB, checkpoint <1 MB, nằm ngoài trần dữ liệu. Không cần tải 215 GB.
Warm CPU scoring p50 0.343s/p95 1.023s, peak process RAM khoảng 966 MiB; chưa gồm decode/load
trong warm latency, không phải HTTP SLA hoặc tổng RAM cả máy.

**3. Bạn đọc file nào để nắm nhanh?**

Các đường dẫn sau đều trong `backend/app/modules/voice_scam/`, trừ nơi ghi rõ:

- [README.md](README.md), [API.md](API.md): setup Mac, request/response và consent.
- [VSASV_PILOT.md](VSASV_PILOT.md), [aggregate JSON](results/vsasv-pilot-2026-12-12.json):
  kết quả thật, hash model/dataset/protocol, giới hạn. Không lấy số EER upstream làm số sản phẩm.
- `local.py`, `summary.py`: decode/gate/window/inference và tổng hợp điểm;
  `contracts.py`, `worker.py`: kiểm output, timeout/cancel và process cleanup.
- `model_manifest.json`, `assets.py`, `vendor/`: nguồn MIT, pin revision/checksum và installer.
- `benchmarking/import_vsasv.py`, `manifest.py`, `evaluate.py`, `metrics.py`:
  importer tiết kiệm đĩa, split/integrity, scoring và metric.
- [BENCHMARK.md](BENCHMARK.md), [RESEARCH_NOTES.md](RESEARCH_NOTES.md): lệnh tái lập và
  ý tưởng VietPrism đã áp dụng. VSASV khác VietPrism; chưa tái lập paper, chưa train model mới.
- Phần nối chung: `backend/app/api/analysis.py`, `backend/app/services/analysis.py`
  (`analyze_voice_request`), `backend/app/schemas/http.py`; ASR dùng `services/ai_provider/`.

Web mới đã có tab Giọng nói, gửi WAV/MP3, opt-in Gemini mặc định tắt và card kết quả thử nghiệm.
Native app/điện thoại thật chưa được nghiệm thu Voice end-to-end. M4A/OGG/video chưa hỗ trợ.
Voice chưa có persistence/history; URL trong transcript chưa được đưa qua Phishing.
UI và runtime còn câu “chưa được đánh giá trên tiếng Việt”; thực tế đã có pilot nhưng chưa
đạt, nên nên sửa thành “đã thử nghiệm sơ bộ; chưa đạt chất lượng xác thực” khi owner sửa UX.

**4. Những việc mình cần bạn review/cải tiến trước**

- **P0 — Windows:** status của bạn ghi `MODEL_ENV_UNAVAILABLE`, lỗi import `resource`,
  `os.O_NOFOLLOW`, process-group Unix/`killpg`/`SIGKILL` và checksum asset khi CRLF.
  Source hiện vẫn có import `resource` trực tiếp và `O_NOFOLLOW` không guard. Cần xử lý theo
  platform, giữ kiểm file/link và cleanup an toàn; không xóa assertion/skip cả suite để xanh.
  Giữ vendor nguyên byte/LF để hash đúng; không bỏ checksum. Lock macOS chưa được kiểm trên
  Windows. Các lỗi trên là bằng chứng bạn ghi ở baseline trước, cần chạy lại sau khi sửa.
- **P0 — Tách lỗi acoustic khỏi ASR có consent:** xem có thể vẫn phân tích nội dung khi model
  thiếu/lỗi nhưng upload/decoder và gate cần thiết đã đạt hay không. Nếu đổi, phải tách rõ
  validation an toàn, không gửi im lặng/file sai ra provider và bổ sung test cho từng nhánh.
- **P1 — Chất lượng model:** ưu tiên khảo sát checkpoint có dữ liệu Việt hoặc fine-tune model
  nhỏ. Chưa có pipeline train/fine-tune trong module này. Mọi candidate phải có quyền dùng,
  pin/hash và đo CPU/RAM thực tế; không mặc định model lớn hơn sẽ tốt hơn.
- **P1 — Dữ liệu/đánh giá:** cần thêm mẫu và nhiều speaker, tách train/validation/calibration/
  evaluation trước khi thử. Bộ evaluation đã xem chỉ còn dùng diagnostic; lần chọn model
  tiếp theo cần tập mới chưa dùng để lựa chọn. Báo voice conversion riêng adversarial,
  FP/FN/coverage và stress codec, không chỉ accuracy tổng.

Chưa có nhãn dialect/generator/transcript-pair/recording gốc đáng tin: để unknown;
`origin_scope=speaker_proxy` không phải recording-disjoint. Không tự lấy Gemini đoán các
nhãn này. Nếu cần GPU để train, chốt môi trường trước; hiện chưa tạo dịch vụ hoặc chạy GPU.

**5. Kiểm tra và cách tự chạy**

Đợt `dea1f7d` trên Mac: full backend **1.574 passed, 1 optional-suite skipped, 81 subtests**;
benchmark **38 passed**; model/codec thật trong optional env **8 passed**; Ruff/mypy phạm vi
Voice đạt. Đây là kết quả lịch sử của đợt đó, không phải full suite mới trên Windows.
Status mới của bạn cũng đã xác nhận Windows chưa chạy model và còn blocker tương thích.

Từ thư mục `backend`, trên Mac có môi trường đã cài:

```sh
.venv/bin/python -m pytest -q app/modules/voice_scam/tests/test_benchmark.py app/modules/voice_scam/tests/test_boundary.py
app/modules/voice_scam/.venv/bin/python -m pytest -q app/modules/voice_scam/tests/test_model_local.py
app/modules/voice_scam/.venv/bin/python -m app.modules.voice_scam.local /duong-dan/ban-ghi.wav
```

Windows dùng Python trong `.venv/Scripts/python.exe` tương ứng; collection benchmark có thể
đang dừng ở `resource`, chưa coi là đã pass. Không dùng nguyên lock macOS để tuyên bố Windows
đã được hỗ trợ. Cài model/benchmark theo README/BENCHMARK sau khi xác minh môi trường.

Lệnh HTTP local (curl thật; Windows có thể gọi `curl.exe`), thay đường dẫn file:

```sh
curl http://127.0.0.1:8000/api/v1/analyze -F input_type=audio -F audio_processing=local_only -F 'file=@/duong-dan/ban-ghi.wav;type=audio/wav'
```

HTTP 200 chưa có nghĩa model chạy: xem `voice_assessment.status`, `error_code` và limitations.
Chỉ chuyển sang `external_ai` sau consent và quyền server. Test cần có thiếu model, silence,
clip quá ngắn, sai định dạng, timeout/cancel, không consent và provider lỗi. Test code xanh
không thay benchmark giọng Việt. Audio/model/manifest riêng/token không nằm trong Git; máy
khác cần tự có quyền nguồn và credential local, không chia sẻ `.env` qua tin nhắn.

Nghĩa review giúp mình theo thứ tự trên, trả lại lỗi tái hiện được, phương án sửa, file dự
kiến ghi và metric trước/sau nếu có. File này là bàn giao để review; thống nhất writer trước
khi sửa Voice/shared API để tránh hai session cùng ghi. Giữ nguyên Job của Long + Trung Khang,
không khôi phục code Voice cũ TK đã gỡ và không tự đổi contract/frontend trong cùng đợt.

Nếu cần giải thích với team: **chạy được trên M1 ≠ chất lượng đạt; ASR phát hiện nội dung
lừa đảo ≠ phát hiện giọng giả; tăng điểm thô ≠ tăng xác suất đúng**. Đó là ba điều cần giữ
rõ khi cải tiến và demo.
