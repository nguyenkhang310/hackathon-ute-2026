import type { Analysis, CheckKind, Risk } from './analysis';
const descriptions: [CheckKind, string, Risk][] = [
  ['message', 'Yêu cầu cung cấp mã OTP', 'DANGEROUS'], ['link', 'bank-login.invalid', 'SUSPICIOUS'],
  ['job', 'Phí kích hoạt trước khi nhận việc', 'DANGEROUS'], ['message', 'Lịch hẹn buổi chiều', 'UNKNOWN'],
  ['voice', 'Bản ghi chưa đủ dữ liệu đối chiếu', 'UNKNOWN'], ['message', 'Giả danh nhân viên hỗ trợ', 'SUSPICIOUS'],
  ['link', 'Mã QR hoàn tiền', 'SUSPICIOUS'], ['job', 'Tin tuyển dụng cần xác minh', 'UNKNOWN'],
];
export function makeSampleHistory() {
  return Array.from({ length: 16 }, (_, index) => {
    const [kind, reason, risk] = descriptions[index % descriptions.length];
    const analysis: Analysis = { case_id: `sample-history-${index}`, status: 'NEED_REVIEW', category: 'UNKNOWN', risk_level: risk,
      risk_score: null, analysis_mode: 'MOCK', signals: [], reasons_vi: [reason], recommendations_vi: ['Xác minh qua kênh chính thức.'],
      entities: { urls: [], phones_masked: [], bank_accounts_masked: [] }, modules_run: [], module_statuses: [],
      limitations_vi: ['Dữ liệu mẫu để xem bố cục và bộ lọc, không phải kết quả phân tích thật.'] };
    return { kind, analysis, createdAt: Date.now() - Math.floor(index / 2) * 86400000 - index * 60000 };
  });
}
