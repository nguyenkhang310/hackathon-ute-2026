# VSASV pilot thực tế — 12/12/2026

**Kết luận: AASIST-L hiện tại chưa đạt để kết luận giọng Việt thật/giả.** Đã chạy dữ liệu
có nhãn thật; đây không phải metric từ mock hoặc một bản TTS demo. API tiếp tục trả
`authenticity=UNKNOWN`, `vietnamese_validated=false`; không triển khai ngưỡng thử nghiệm.

## Dung lượng và bộ mẫu

- Không tải cả corpus 215 GB giải mã / 69 GB nén. Dữ liệu giữ lại **57.8 MB**, peak dữ liệu
  gồm shard tạm **195.2 MB**, dưới trần **256 MiB**. Các shard Parquet tạm đã xóa.
- Tổng mạng tải tuần tự **987.3 MB**; đây là lưu lượng, không phải dung lượng cùng lúc.
  Trần dữ liệu không bao gồm môi trường Python/model. Môi trường optional hiện khoảng
  583 MiB, checkpoint khoảng 417 KiB; không cần cài lại cho mỗi lượt chạy.
- **171 mẫu / 26 speaker IDs**: calibration 48 thật + 31 spoof; evaluation 48 thật + 44 spoof.
  Speaker không trùng giữa hai tập; đây là custom split từ bản nguồn `train`.
- Chỉ 8 shard chọn theo size/schema trước khi xem score, mẫu trọn vẹn 2–15 giây, có giới hạn
  số mẫu mỗi người. Pilot nhỏ và lệch theo shard khả dụng, không đại diện toàn bộ corpus.
- Nhãn nguồn: `label` là ID người nói; `utt_type` mới là loại mẫu. 75 spoof gồm 34
  `voice_conversion` và 41 `adversarial_attack`. Loại thứ hai là taxonomy của nguồn, không
  có nghĩa mọi mẫu đều là giọng được tổng hợp. Không có đánh giá TTS/replay/clone mới đầy đủ.

## Kết quả held-out

Ngưỡng **8.317415048134773** được chọn chỉ trên calibration/raw, target false alarm 5%
(thực tế 2/48 = 4.17%). Giữ nguyên ngưỡng cho cả ba điều kiện; score cao hơn nghi spoof hơn.

| Điều kiện | Bắt được spoof | Bỏ sót spoof | Báo nhầm giọng thật | EER | AUC |
| --- | ---: | ---: | ---: | ---: | ---: |
| Raw | 5/44 | 39/44 (88.64%) | 3/48 (6.25%) | 61.36% | 0.4001 |
| MP3 64 kbps | 3/44 | 41/44 (93.18%) | 2/48 (4.17%) | 68.75% | 0.3452 |
| Telephone mô phỏng | 7/44 | 37/44 (84.09%) | 20/48 (41.67%) | 70.83% | 0.2656 |

Coverage **92/92 ở mỗi điều kiện**, không có lỗi bị âm thầm bỏ khỏi metric. EER là diagnostic
nội suy ROC, không phải tỷ lệ lỗi tại ngưỡng triển khai. Hai stress không tái tạo đầy đủ cuộc
gọi Zalo/Telegram thật. Raw phát hiện 5/20 voice conversion và 0/24 adversarial attack.

Đã đối chiếu upstream: bonafide là lớp 1; margin `logit[0] - logit[1]` đúng chiều nghi spoof.
AUC dưới 0.5 được giữ nguyên để báo kết quả kém; không đảo score theo đáp án evaluation.
Kết quả cũng có thể chịu ảnh hưởng confound corpus/codec và cỡ mẫu nhỏ; không suy rộng thành
mọi model đều không nhận được giọng Việt.

Warm scoring CPU p50 **0.343 s**, p95 **1.023 s**; load model **1.308 s**, peak RSS tiến trình
**965.6 MiB**. Đây là đo trên máy dev dùng chung, loại trừ decode/load khỏi warm latency,
không phải HTTP latency hoặc SLA. Tổng RAM thực tế còn gồm API/hệ điều hành/app khác.

## Tái lập, nguồn và giới hạn

- [HuSTeP Lab VSASV](https://huggingface.co/datasets/hustep-lab/VSASV-Dataset), CC BY-NC 4.0;
  revision `92de668616780ed4f3d7f58a82262f82b56b4557`. Không đưa audio/row IDs/token vào Git.
- [AASIST](https://github.com/clovaai/aasist), MIT, commit
  `a04c9863f63d44471dde8a6abcb3b082b07cd1d1`; trọng số/checksum và fingerprint đầy đủ trong
  [aggregate JSON](results/vsasv-pilot-2026-12-12.json). Giữ private report/scores local.
- Lệnh, cách chọn mẫu, giới hạn byte và protocol tại [BENCHMARK.md](BENCHMARK.md).
  Ý tưởng tham khảo VietPrism và giới hạn tại [RESEARCH_NOTES.md](RESEARCH_NOTES.md).
- Thiếu dialect/generator/transcript-pair/recording ID thật: để unknown, origin chỉ là speaker
  proxy. Không gọi là recording-disjoint, fairness validation, official leaderboard hoặc
  tái lập VietPrism. Chưa có bootstrap CI; same-speaker diagnostic chưa khớp transcript.

## Việc tiếp theo và cách giải thích

Ưu tiên checkpoint có huấn luyện tiếng Việt hoặc fine-tune có quyền dùng dữ liệu và tài nguyên
phù hợp. Mọi so sánh mới cần version protocol và tập đánh giá mới được khóa trước khi thử;
không chọn model/ngưỡng theo tập evaluation đã xem rồi gọi đó là kiểm định độc lập.
Nhánh phân tích nội dung lời nói qua ASR/Scam Assistant tiếp tục hoạt động riêng, không được
dùng kết quả đó để chứng minh nhận diện deepfake.

- **Chạy được trên Mac có nghĩa dùng được chưa?** Chạy được, nhưng pilot này cho thấy chất
  lượng chưa đạt. Tốc độ và độ đúng là hai tiêu chí riêng.
- **Sao vẫn UNKNOWN?** Vì raw bỏ sót 39/44 spoof trong pilot; điểm chưa đủ cơ sở để kết luận.
- **Cần tải hết 215 GB không?** Không. Importer giới hạn đĩa, tải tuần tự, giữ mẫu nhỏ có
  provenance; đổi lại pilot ít mẫu và không đại diện toàn corpus.
