await p.goto('http://127.0.0.1:5173/#/job'); await p.waitForLoadState('networkidle'); await sleep(1200); mark('start');
await click(vis('#job-field')); await sleep(300);
await p.keyboard.insertText("Vietcombank tuyển cộng tác viên xử lý đơn online, làm một giờ mỗi ngày, thu nhập 60 triệu đồng/tháng, không cần kinh nghiệm. Để kích hoạt tài khoản nhiệm vụ và nhận hoa hồng, ứng viên phải nạp trước 1.000.000 đồng; muốn rút tiền thì phải nạp thêm để nâng cấp gói VIP. Ứng viên gửi mã OTP ngân hàng và mật khẩu đăng nhập để bộ phận tuyển dụng xác nhận tài khoản. Nộp CV về vcb-recruit@example.com, chỉ trao đổi qua Zalo. Số hotline công khai của Vietcombank để tự đối chiếu: 1900 54 54 13."); mark('pasted');
await sleep(1600);
await click(vis('main button:has-text("Kiểm tra")')); mark('submit');
await waitText(/Đã có kết quả/, 90000); mark('result');
await sleep(1800);
await p.mouse.move(980, 520, { steps: 20 });
for (const [d, k] of [[280, 'r1'], [320, 'r2'], [320, 'r3'], [340, 'r4'], [380, 'r5']]) { await wheel(d); mark(k); await sleep(2200); }
const txt = await p.locator('main').innerText();
return await finish({ snippet: txt.slice(txt.indexOf('Kết quả'), txt.indexOf('Kết quả') + 1600) });
