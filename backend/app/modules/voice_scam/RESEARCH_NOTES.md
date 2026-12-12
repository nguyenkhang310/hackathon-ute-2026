# NK-V02 — Áp dụng VietPrism và benchmark VSASV

## Tài liệu đã đọc

VietPrism: A large-scale Vietnamese speech and deepfake corpus with diverse dialects and
code-switching, Minh Hoang và Thai Le, arXiv:2609.30005v1 (24/09/2026), **preprint**, không
ghi đã qua phản biện. Đã đọc cả 5 trang của PDF người dùng đưa, xem trực quan bảng/biểu đồ
trang 3–4. PDF SHA-256: `868ef341d5e00b3ae487caf6f042fdbe371697a01758318500f745a19985b29d`.
Nguồn: [arXiv](https://arxiv.org/abs/2609.30005). Không commit PDF hoặc dữ liệu giọng nói.

VSASV và VietPrism là **hai corpus khác nhau**. Benchmark trên VSASV không được gọi là
tái lập kết quả VietPrism. Trọng số đang chạy là AASIST-L gốc, không phải 5 detector của
VietPrism. Không dùng EER bài báo làm số đo của ShipCODE SENTINAL.

## Ý tưởng, áp dụng và giới hạn

| Quan sát trong paper | Áp dụng vào hệ thống | Điều không được suy diễn |
| --- | --- | --- |
| Cặp thật–giả cùng speaker/transcript giảm confound (mục 2.1, trang 3) | Manifest có pair_id/speaker_id/origin_id; kiểm metadata nhất quán; báo xếp hạng trong cặp và subset khớp của từng generator | Không tự đoán người nói/cặp khớp từ tên file, ASR hay LLM |
| Kết quả thay đổi mạnh theo generator (bảng 4) | EER/AUC/FPR/FNR riêng theo generator; threshold chỉ lấy từ calibration/raw | Không lấy một bộ sinh dễ phát hiện đại diện mọi voice clone |
| Chênh lệch theo dialect và code-switching (bảng 5, hình 3) | Báo theo dialect/code_switching có sẵn; thiếu metadata ghi unknown và số mẫu | VSASV thiếu nhãn vùng giọng thì không tự tạo nhãn bằng AI để báo fairness |
| Giọng giả giống người thật hơn gây khó hơn (hình 2) | Có stratification similarity nếu nguồn cung cấp điểm với provenance | Không coi speaker similarity là xác suất giả giọng; không thêm biometric enrollment vào sản phẩm |
| Khác biệt độ dài/corpus có thể tạo shortcut | Decoder/16 kHz/window nhất quán; file score lấy trung bình logit margin theo thời lượng gốc; khung cuối không được tính như một khung đầy | Đây là thiết kế adapter của team, không phải mô hình/accuracy mới được paper chứng minh |
| Kiểm soát chất lượng và người nói cần thiết (mục 2.1) | Chống trùng byte/PCM, speaker/origin/pair leakage, gate im lặng/clipping, báo coverage/lỗi | Gate energy không phải VAD; model chưa xác nhận có lời nói |

**Đã áp dụng runtime:** `acoustic_summary` chứa duration-weighted margin, min/max margin,
thời lượng padding và cờ các đoạn trái chiều. Cờ trái chiều chỉ mô tả model; chưa định vị
partial spoof. API vẫn UNKNOWN và vietnamese_validated=false. Không gắn quote ASR với thời
gian acoustic nếu chưa có forced alignment. Những giá trị debug không nên biến thành % tin cậy.

**Đã áp dụng benchmark:** schema manifest chặt, checksum model/input/protocol, calibration
và evaluation tách nhóm, EER có xử lý ties, AUC và cảnh báo chiều score, FPR/FNR cố định
threshold, matched-pair/subgroup, stress telephone/MP3, coverage/lỗi từng lớp, latency/RSS.
Tool tải snapshot pin revision, giới hạn byte và receipt; không tự chấp nhận điều kiện HF.

## Những ý tưởng không bê nguyên vào runtime

- ClearerVoice/Qwen3-Omni/MFA và model 500M–2B của nghiên cứu phục vụ mục tiêu và tài nguyên
  khác. Không cài thêm trên Mac 8 GB chỉ vì có trong paper. Không thay model trước khi so sánh
  với baseline và xác minh license/checkpoint/dataset.
- Denoise và loudness normalization hữu ích cho curation/ASR, nhưng có thể thay đổi dấu vết
  tổng hợp. Acoustic mặc định giữ waveform sau decode/resample, không chạy enhancer hoặc
  chuẩn hóa peak 0 dBFS. Stress là điều kiện phụ có ghi nhãn, không thay bộ raw để chọn số đẹp.
- Gemini ASR dùng provider chung với consent/budget và giữ ngôn ngữ gốc. Chưa triển khai
  forced alignment, diarization, MOS, speaker verification hoặc generator attribution.
- Không lấy video/cá nhân từ YouTube rồi tự gán nhãn bonafide. Nguồn có nhãn/quyền dùng rõ
  hoặc mẫu nghiên cứu được người nói đồng ý là điều kiện đầu vào.

## Điểm cần đọc phê phán

- Bảng 4 có EER rất cao, gồm 79.97/99.99. Cần kiểm score direction, protocol, nhãn và domain
  shift trước khi kết luận. Công cụ mới cảnh báo AUC < .5, **không** đảo dấu tự động theo đáp
  án evaluation; lỗi mapping phải được sửa và chạy lại theo một protocol có phiên bản.
- Quy mô spoof ở abstract/bảng 3 và conclusion khác nhau (3,190 so với 2,765.74 giờ). Có thể
  liên quan bước lọc, nhưng cần metadata xác nhận; không chọn một con số để công bố cho team.
- Thống kê trung bình có thể che một generator/vùng giọng yếu. Báo count/coverage kèm từng
  nhóm, không chỉ accuracy tổng hoặc số test code xanh.
- Một pilot vài trăm mẫu không chứng minh hiệu quả mọi cuộc gọi thực tế hoặc phân phối vùng
  miền. Threshold không phải probability calibration; chưa có xác suất 95% giọng giả.

## Trạng thái thực tế

Paper đã đọc; công cụ và thay đổi runtime có test. Lượt đầu thiếu HF_TOKEN/request nguồn
trả 429. Sau khi người dùng cấu hình token, đã xác minh quyền tải HTTP 206, đọc schema
nguồn và chấm 171 mẫu tiếng Việt/26 speaker IDs trong giới hạn đĩa 256 MiB. Chỉ `utt_type`
là nhãn thật/giả, còn `label` là speaker. [Kết quả thật](VSASV_PILOT.md): raw bỏ sót 39/44
spoof, báo nhầm 3/48 thật, EER 61.36%; checkpoint hiện chưa đạt. Đã kiểm chiều lớp upstream,
không đảo dấu score theo nhãn test. Threshold không được đưa vào runtime; UNKNOWN giữ nguyên.
Pilot không đại diện toàn corpus, không tái lập VietPrism và không chứng minh các ý tưởng paper
làm tăng accuracy. Dữ liệu giữ 57.8 MB, peak dữ liệu tạm 195.2 MB, shard tạm đã xóa.

## Phản biện

- **Đã dùng ý tưởng paper thì model có giỏi lên không?** Chưa thể khẳng định. Đã giảm các lỗi
  đo/diễn giải và cải thiện cách tổng hợp; mức cải thiện phải so sánh trên tập held-out thật.
- **Vì sao vẫn UNKNOWN khi model có điểm?** Vì score/threshold chưa được kiểm chứng cho
  miền triển khai; có score không đồng nghĩa đã xác thực danh tính hay giọng thật/giả.
- **Tại sao không đảo score khi EER xấu?** Xem đáp án test để đảo score làm sai quy trình.
  Phải xác minh hướng lớp từ source/checkpoint trước, rồi sửa protocol có phiên bản rõ ràng.
