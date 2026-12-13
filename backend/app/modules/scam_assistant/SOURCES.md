# Nguồn và quyết định tái sử dụng — Scam Assistant

Kiểm tra 12/12/2026. Nguồn quy tắc hiện hành là `knowledge.json`, phiên bản `sa-knowledge-2026.12.12.2`. Tám tài liệu gồm **4 nguồn Việt Nam + 4 FTC**, hỗ trợ biên soạn 12 quy tắc hành vi; 8 quy tắc có ít nhất một nguồn Việt Nam. Đây là khuyến cáo tham khảo, không phải bộ luật pháp lý, blacklist hoặc kết quả tra cứu một cá nhân/tài khoản. Không sao chép nguyên tài liệu vào repo.

| Nguồn | Đơn vị / vị trí | Quy tắc liên quan |
| --- | --- | --- |
| [Vietcombank — Bảo vệ OTP, PIN và mật khẩu](https://vietcombank.com.vn/vi-VN/Trang-thong-tin-dien-tu/Articles/2026/10/26/MKTTT_Website_Canh-bao-ung-dung-chiem-quyen-dieu-khien-thiet-bi) | Vietcombank · Quyền truy cập thiết bị và bảo vệ thông tin bảo mật | OTP_REQUEST, PASSWORD_REQUEST, AUTHORITY_PRESSURE, REMOTE_CONTROL_REQUEST |
| [Vietcombank — Hướng dẫn giao dịch an toàn](https://digibankm5.vietcombank.com.vn/get_file/ibomni/html/huong-dan-giao-dich-an-toan.html) | Vietcombank · Phần I, nguyên tắc 1–3 | OTP_LINK_ENTRY, ADVANCE_FEE_REWARD |
| [Cẩm nang nhận diện và phòng chống lừa đảo trực tuyến](https://vkist.mst.gov.vn/vkist-media/2023/t7/20/cam_nang_nhan_dien_va_phong_tranh_ldtt_7493280830.pdf#page=10) | Cục An toàn thông tin, Bộ TT&TT (2023) · Mục 4: Biên lai; mục 5: người thân cấp cứu | RECEIPT_PRESSURE |
| [Cảnh giác thủ đoạn chuyển nhầm tiền và yêu cầu chuyển trả](https://bocongan.gov.vn/bai-viet/canh-giac-thu-doan-lua-dao-va-quy-trinh-xu-ly-an-toan-khi-chuyen-nham-tien-qua-tai-khoan-1770361075) | Bộ Công an · Nhận diện thủ đoạn; xử lý qua ngân hàng | EXTRA_PAYMENT_REQUEST, AUTHORITY_PRESSURE |
| [How To Avoid Imposter Scams](https://consumer.ftc.gov/features/how-avoid-imposter-scams) | FTC (Hoa Kỳ) · Signs of an Imposter Scam | AUTHORITY_PRESSURE, TRANSFER_FOR_INVESTIGATION |
| [Unexpected calls that claim your money is at risk](https://consumer.ftc.gov/consumer-alerts/2026/01/how-handle-unexpected-calls-claim-your-money-risk) | FTC (Hoa Kỳ) · Verify independently; do not keep the call secret | URGENT_TRANSFER, SECRECY_REQUEST |
| [Scammers Use Fake Emergencies To Steal Your Money](https://consumer.ftc.gov/articles/scammers-use-fake-emergencies-steal-your-money) | FTC (Hoa Kỳ) · Urgency, secrecy and independent family verification | FAMILY_EMERGENCY |
| [FTC asking for access to your computer? It’s a scam.](https://consumer.ftc.gov/consumer-alerts/2018/04/ftc-asking-access-your-computer-its-scam) | FTC (Hoa Kỳ) · Requests for remote computer access | REMOTE_CONTROL_REQUEST |

Cẩm nang 2023 được dùng cho một số thủ đoạn cụ thể; không tự coi mọi khuyến nghị cũ trong tài liệu là quy tắc đúng hiện nay (ví dụ HTTPS không chứng minh website an toàn). FTC được dùng cho cơ chế hành vi, không suy diễn thủ tục pháp lý Hoa Kỳ sang Việt Nam. Mọi explanation đều là câu chữ của team, có điều chưa xác minh và điều kiện chưa đủ kết luận.

## GitHub đã kiểm tra

| Repo / revision đã xem | Quan sát | Quyết định |
| --- | --- | --- |
| [Nexsoium-labs/Scam-Shield-AI](https://github.com/Nexsoium-labs/Scam-Shield-AI), `fb09e19de85002db5f918d0a36e1232090ca9a91` | License Apache-2.0. Đã đọc README, `lib/analysis/run-hybrid-analysis.ts` và `lib/risk/score.ts`: rule + AI, exact-quote grounding, dedup, family caps và safety floors. | Tham khảo phân tách bằng chứng/decision và chống đếm lặp. Code NK tự viết; không vendor TypeScript, không đem thang điểm 0–100 của repo vào sản phẩm chưa calibration. Không dùng sao/star hoặc README thay cho audit chất lượng. |
| [tocong282/vietnamese-fraud-detection](https://github.com/tocong282/vietnamese-fraud-detection), `e2342379fd7e76cc6144e6a06ce568182c8706b4` | README mô tả PhoBERT classifier, dữ liệu gồm ví dụ synthetic; metadata GitHub không có SPDX license ở revision đã xem. | Chưa xác minh đủ giấy phép/provenance để vendor model/dữ liệu. Không thêm dependency Torch/Transformers, không gửi dữ liệu người dùng đến dịch vụ của repo. Có thể đánh giá riêng sau khi chốt điều kiện tái sử dụng. |
| [hoangvt2501/data_scam](https://github.com/hoangvt2501/data_scam), `966f71543dbadb1fd2b607a06356cb35a99414cd` | README mô tả 29 nhóm kịch bản và hội thoại tổng hợp/dịch; metadata không có SPDX license ở revision đã xem. | Tham khảo phạm vi taxonomy, không nhập corpus hoặc dùng nhãn làm ground truth. Tám scenario của NK là tổ hợp các rule đã có, không tuyên bố hỗ trợ đủ 29 nhóm. |

Không clone/chạy ứng dụng của các repo, không import corpus chat thật/weights/blacklist chưa review. Chỉ đọc mã và metadata công khai trong lượt này. Source checks qua web/GitHub không phải audit bảo mật hay xác nhận accuracy.

## SDK và nguyên tắc giải thích

- [Google Gemini structured output](https://ai.google.dev/gemini-api/docs/structured-output): dùng schema và kiểm tra output; JSON hợp lệ không chứng minh ý nghĩa đúng.
- [Google Gemini image understanding](https://ai.google.dev/gemini-api/docs/image-understanding): gửi ảnh qua provider chung; OCR có thể sai, không xác minh giao dịch từ ảnh.
- Rule catalog/counterexamples được gắn vào schema gửi Gemini từ cấu hình server; người dùng không cung cấp nguồn hay đổi rule. Quote phải khớp nội dung đã mask và qua guard ngữ cảnh.

Xem [README](README.md) và [hướng dẫn tích hợp](INTEGRATION.md) để chạy và kiểm tra.
