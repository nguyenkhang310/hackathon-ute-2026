# Voice API — bàn giao session app

Một backend, vẫn `POST /api/v1/analyze`. Không cần model trong app điện thoại.
Web đã nhận thêm kết quả Ishiki pilot trong đợt demo 13/12/2026. Native app mới chưa được
kiểm thử với backend này.

## Ishiki Compact — kết quả pilot local

Server chọn `VOICE_MODEL_ID=ishiki-deepfake-0.5-compact`, không nhận model/path từ client.
Request audio bên dưới giữ nguyên. Khi chạy thành công, `voice_assessment` trả
`model="Ishiki Compact"`, `status="SCORED_PILOT"`, `segments=[]`,
`acoustic_summary=null`, `authenticity="UNKNOWN"`, `vietnamese_validated=false`.
Thêm field optional `pilot_detection` (null với baseline và trường hợp chưa chấm điểm):

```json
{
  "score": -0.2,
  "threshold": -0.16770941019058228,
  "decision": "BONAFIDE_LIKE",
  "analyzed_seconds": 4.0375,
  "scope": "first_window_64600",
  "calibration_scope": "pilot_development",
  "manifest_sha256": "970025d1dcbfeb392689dea6b8fd3ec0fd827f2ce24433e351b0fb69fe539093"
}
```

Ví dụ trên minh họa contract, không phải một phép đo. Điểm >= threshold trả `SPOOF_LIKE`,
thấp hơn trả `BONAFIDE_LIKE`; điểm hữu hạn, không phải xác suất. Chỉ xét tối đa 4,0375 giây
đầu; không tạo logits hai lớp hoặc segments giả cho mô hình này. `analysis_mode=REAL`
cho biết đã inference thật, không có nghĩa chất lượng đã được xác nhận production.
Không dùng kết quả acoustic để hạ cảnh báo nội dung ASR. Ngoài `voice_assessment`, trường
risk tổng vẫn theo contract chung và có thể UNKNOWN/NEED_REVIEW cho bản ghi local-only.

Backbone/config/head/metadata/threshold đều được kiểm hash. Thiếu hoặc sửa artifact trả
typed error thay vì tải tự động hoặc đổi sang mock. Khi nâng full model cần cập nhật gói
artifact và manifest deployment đồng bộ; không tái sử dụng threshold của pilot.

## Request multipart

| Field | Giá trị |
| --- | --- |
| `input_type` | `audio` |
| `file` | Một WAV/MP3 thật, tối đa 10 MiB và 60 giây; tối thiểu 2 giây để model chấm |
| `module_hint` | Bỏ qua hoặc `voice_scam` |
| `source`, `language` | `web` hoặc `manual`; `vi` |
| `audio_processing` | `local_only` mặc định; `external_ai` chỉ sau opt-in rõ ràng |

Không gửi boolean `true` thay cho literal. Không gửi API key, model path, logits, risk,
threshold hoặc transcript như kết quả đã xác minh. `text` nhập kèm chưa được dùng trong
nhánh audio; hiện app nên bỏ field đó để không gây hiểu nhầm.

```sh
curl http://127.0.0.1:8000/api/v1/analyze \
  -F input_type=audio -F module_hint=voice_scam \
  -F audio_processing=local_only \
  -F 'file=@/duong-dan/ban-ghi.wav;type=audio/wav'
```

Nếu người dùng đồng ý gửi bản ghi sang Gemini để chép lời và phân tích nội dung, đổi
`audio_processing=external_ai`. Audio có thể chứa PII chưa che; không opt-in sẵn. Không có
opt-in, API không gọi provider và không phân tích nội dung lời nói. Server cũng phải cho phép
`ALLOW_EXTERNAL_MEDIA=true`. Cả hai nhánh chỉ bắt đầu sau khi tệp hợp lệ, giải mã được và qua
kiểm tra thời lượng, âm lượng và clipping. Nếu qua bước này nhưng model âm thanh lỗi, API
vẫn có thể chạy ASR khi đủ quyền. Nếu ASR lỗi, API giữ kết quả âm thanh đã có. Âm thanh xử lý
trong request, không có history/download.

## Response

Giữ các field v1: status, risk_level, reasons_vi, recommendations_vi, signals,
modules_run/module_statuses, limitations_vi. Thêm `voice_assessment` (null cho input khác):

```json
{
  "model": "AASIST-L",
  "revision": "a04c9863f63d44471dde8a6abcb3b082b07cd1d1",
  "weights_sha256": "814331d088032bb4c3fa61cc014789eadeed464209dd094ab3a2dd6ffbdce27a",
  "device": "cpu",
  "status": "SCORED_UNVALIDATED",
  "authenticity": "UNKNOWN",
  "vietnamese_validated": false,
  "duration_seconds": 3.0,
  "elapsed_seconds": 2.0,
  "error_code": null,
  "segments": [
    {
      "start_seconds": 0.0,
      "end_seconds": 3.0,
      "bonafide_logit": -1.0,
      "spoof_logit": 2.0,
      "model_preference": "SPOOF_LIKE"
    }
  ],
  "limitations_vi": ["Ví dụ minh họa contract, không phải benchmark."]
}
```

Mẫu trên là fixture tài liệu. `SPOOF_LIKE`/`BONAFIDE_LIKE` chỉ là lớp có logit cao hơn,
không phải xác suất, không dùng ngưỡng đó để khẳng định giọng thật/giả tiếng Việt. Không
đổi logit thành thanh phần trăm. Khung cuối có thể được repeat-pad theo upstream, không
phải định vị cắt ghép chính xác. Không chứng minh tiếng ồn là lời nói hoặc người nói là ai.

UI gợi ý hai phần: **Phân tích âm thanh thử nghiệm** (model, trạng thái, giới hạn, tùy chọn
xem điểm theo đoạn) và **Dấu hiệu trong lời nói** (signals/reasons/actions đã mask từ ASR).
Hiển thị thông báo cần xác minh, không thay UNKNOWN bằng “giọng thật”. Cảnh báo OTP vẫn có
thể DANGEROUS/PARTIAL khi acoustic chưa xác thực; không để acoustic hạ mức cảnh báo nội dung.

## Lỗi và tích hợp

- Boundary sai định dạng/MIME trả 415; quá dung lượng/thời lượng trả 413; field sai trả 422;
  giới hạn request 429, hết thời gian request 504. Không retry liên tục hoặc tự dùng mock.
- Bước kiểm tra âm thanh hoặc model lỗi xuất hiện trong `voice_assessment.error_code`.
  `MODEL_ENV_UNAVAILABLE` nghĩa là chưa cài môi trường worker tùy chọn. Lỗi ASR xem trong
  `limitations_vi`. HTTP 200 có thể trả `NEED_REVIEW` hoặc `PARTIAL` nếu đã có cảnh báo nội dung.
- SILENT_OR_TOO_QUIET, AUDIO_TOO_SHORT, AUDIO_CLIPPED: đề nghị bản ghi phù hợp hơn.
- Không giữ/copy nguyên audio vào log, analytics hay cache. Ghi âm M4A/OGG trên điện thoại
  chưa được hỗ trợ; giai đoạn này chọn WAV/MP3, không chỉ đổi đuôi file để gửi.
- API local đang bind loopback và TrustedHost của máy dev. Simulator iOS cùng Mac có thể
  thử loopback; điện thoại thật cần đợt cấu hình mạng/HTTPS/host phù hợp, chưa được nghiệm thu.

Schema backend phản ánh field mới; canonical app hiện tắt OpenAPI public. Session app chỉ sửa `frontend/app/`; báo nhu cầu đổi
contract cho session Voice thay vì sửa shared schema/entrypoint đồng thời.

## Bổ sung NK-V02 — điểm tổng hợp thử nghiệm

`voice_assessment.acoustic_summary` là field optional/nullable mới, không thay field cũ:

```json
{
  "aggregation": "duration_weighted_margin_v1",
  "spoof_margin": 1.5,
  "min_segment_margin": -0.5,
  "max_segment_margin": 2.0,
  "analyzed_seconds": 8.0,
  "padded_tail_seconds": 0.075,
  "conflicting_segments": true
}
```

Đây chỉ là fixture minh họa shape, không phải score của một bản ghi thật. Backend kiểm
summary khớp các segment thật. `spoof_margin` là trung bình `(spoof_logit - bonafide_logit)`
theo độ dài gốc; cao hơn là xu hướng spoof hơn của model. Phần lặp bù không được tính như
âm thanh mới. Min/max và conflicting_segments chỉ mô tả các cửa sổ cho xu hướng khác nhau,
không định vị từ/câu bị sửa hay chứng minh partial deepfake. Không biến số này thành % hoặc
hiển thị “giọng thật”. authenticity UNKNOWN, vietnamese_validated false và các cảnh báo nội
dung vẫn giữ nguyên. Runtime không tự nạp threshold từ báo cáo pilot; không gửi dialect,
generator hoặc speaker metadata suy đoán lên API.
