await p.goto('http://127.0.0.1:5173/#/job'); await p.waitForLoadState('networkidle'); await sleep(1200); mark('start');
await click(vis('#job-field')); await sleep(300);
await p.keyboard.insertText("Tập đoàn FPT tuyển nhân viên hỗ trợ phần mềm tại Hà Nội. Mô tả công việc: tiếp nhận yêu cầu kỹ thuật, ghi nhận lỗi và phối hợp nhóm phát triển xử lý. Yêu cầu: tốt nghiệp công nghệ thông tin hoặc ngành gần, biết dùng Excel và giao tiếp rõ ràng. Địa điểm làm việc: Tòa nhà FPT, số 10 Phạm Văn Bạch, Hà Nội. Lương 12–16 triệu đồng/tháng. Nộp CV qua cổng tuyển dụng chính thức của FPT; phỏng vấn trực tiếp tại văn phòng. Công ty không thu phí hoặc yêu cầu đặt cọc. Số điện thoại công khai của Tập đoàn FPT để tự đối chiếu: +84 24 7300 7300."); mark('pasted');
await sleep(1600);
await click(vis('main button:has-text("Kiểm tra")')); mark('submit');
await waitText(/Đã có kết quả/, 90000); mark('result');
await sleep(1800);
await p.mouse.move(980, 520, { steps: 20 });
for (const [d, k] of [[280, 'r1'], [320, 'r2'], [320, 'r3'], [340, 'r4'], [380, 'r5']]) { await wheel(d); mark(k); await sleep(2200); }
const txt = await p.locator('main').innerText();
return await finish({ snippet: txt.slice(txt.indexOf('Kết quả'), txt.indexOf('Kết quả') + 1600) });
