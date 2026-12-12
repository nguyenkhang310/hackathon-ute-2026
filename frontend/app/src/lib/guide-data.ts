import knowledge from './scam-knowledge.json';
import type { IconName } from '@/components/icon';

export type Article = { id: string; title: string; detail: string; icon: IconName; color: 'blue' | 'purple' | 'orange' | 'teal';
  lead: string; steps: { title: string; body: string }[]; takeaway: string };
export const ARTICLES: Article[] = [
  { id: 'otp', title: 'Giữ riêng mã OTP', detail: 'Mật khẩu, mã xác nhận và mã PIN', icon: 'lock', color: 'blue',
    lead: 'Một mã xác nhận có thể cho phép người khác đăng nhập hoặc thực hiện giao dịch.',
    steps: [
      { title: 'Không đọc mã qua cuộc gọi', body: 'Không gửi OTP, mật khẩu hay PIN cho người tự xưng là nhân viên hỗ trợ, kể cả khi họ biết tên bạn.' },
      { title: 'Mở ứng dụng chính thức', body: 'Nếu cần kiểm tra tài khoản, tự mở ứng dụng hoặc nhập địa chỉ website bạn đã biết.' },
      { title: 'Đã lỡ chia sẻ?', body: 'Liên hệ ngân hàng hoặc đơn vị quản lý tài khoản qua kênh chính thức để khóa truy cập và kiểm tra giao dịch.' },
    ], takeaway: 'Không có yêu cầu hỗ trợ nào đáng để bạn giao mã xác nhận cho người khác.' },
  { id: 'transfer', title: 'Khi bị giục chuyển tiền', detail: 'Gấp, giữ bí mật, không được gọi lại', icon: 'alert', color: 'orange',
    lead: 'Áp lực thời gian khiến bạn dễ bỏ qua bước kiểm tra người nhận và lý do chuyển tiền.',
    steps: [
      { title: 'Tạm dừng giao dịch', body: 'Không chuyển tiền ngay chỉ vì lời dọa nạt, một tình huống khẩn cấp hoặc lời hứa hoàn tiền.' },
      { title: 'Xác minh bằng kênh khác', body: 'Gọi số bạn đã lưu hoặc liên hệ trực tiếp. Không chỉ dùng số điện thoại hay liên kết do người đang yêu cầu cung cấp.' },
      { title: 'Nếu đã chuyển tiền', body: 'Liên hệ ngay ngân hàng qua kênh chính thức. Giữ tin nhắn và biên lai để cung cấp khi trình báo cơ quan chức năng.' },
    ], takeaway: 'Một lần gọi xác minh có thể giúp bạn tránh một giao dịch sai.' },
  { id: 'link', title: 'Nhìn kỹ trước khi bấm', detail: 'Tên miền nhái, trang đăng nhập lạ', icon: 'link', color: 'purple',
    lead: 'Giao diện và logo có thể bị sao chép. HTTPS cũng không chứng minh một website đáng tin.',
    steps: [
      { title: 'Đọc toàn bộ tên miền', body: 'Để ý chữ bị thay, thêm dấu gạch hoặc tên thương hiệu nằm trong một tên miền khác.' },
      { title: 'Không nhập thông tin vội', body: 'Tránh nhập mật khẩu và mã xác nhận vào trang mở từ tin nhắn chưa xác minh.' },
      { title: 'Tự tìm kênh chính thức', body: 'Mở ứng dụng quen thuộc hoặc tự nhập địa chỉ đã kiểm tra. Không cần truy cập liên kết đáng ngờ để kiểm tra bằng SENTINAL.' },
    ], takeaway: 'Chưa có trong nguồn cảnh báo không có nghĩa là liên kết an toàn.' },
  { id: 'job', title: 'Việc làm có yêu cầu đóng phí', detail: 'Đặt cọc, nạp tiền để nhận nhiệm vụ', icon: 'briefcase', color: 'orange',
    lead: 'Yêu cầu trả tiền trước, nạp tiền để làm nhiệm vụ hoặc mở khóa hoa hồng là dấu hiệu cần kiểm tra kỹ.',
    steps: [
      { title: 'Đối chiếu tin tuyển dụng', body: 'Tìm vị trí tương ứng trên trang tuyển dụng chính thức của doanh nghiệp. Tên công ty và logo xuất hiện trong tin chưa đủ xác minh.' },
      { title: 'Kiểm tra người liên hệ', body: 'Đối chiếu email, tên miền và kênh ứng tuyển. Khi cần, hỏi lại doanh nghiệp qua thông tin liên hệ trên website chính thức.' },
      { title: 'Không nạp thêm để rút tiền', body: 'Dừng lại khi bị yêu cầu đóng thêm phí để lấy lại tiền hoặc nhận khoản thu nhập đã hứa.' },
    ], takeaway: 'Lương cao riêng lẻ không đủ để kết luận. Hãy kiểm tra cả yêu cầu, nguồn tin và kênh liên hệ.' },
  { id: 'voice', title: 'Giọng quen vẫn cần xác minh', detail: 'Cuộc gọi mượn tiền, nhờ việc gấp', icon: 'wave', color: 'teal',
    lead: 'Nghe giống giọng người quen không đủ để xác minh người đang gọi.',
    steps: [
      { title: 'Gọi lại số đã biết', body: 'Kết thúc cuộc gọi và gọi lại qua số hoặc tài khoản bạn đã lưu trước đó.' },
      { title: 'Kiểm tra bối cảnh', body: 'Xác nhận thông tin bằng một kênh độc lập trước khi chuyển tiền hay chia sẻ dữ liệu.' },
      { title: 'Hiểu giới hạn công cụ', body: 'Phân tích âm thanh của SENTINAL đang thử nghiệm, chưa kiểm chứng chất lượng tiếng Việt. Kết quả không xác thực danh tính hay chứng minh giọng thật/giả.' },
    ], takeaway: 'Nội dung cuộc gọi có thể đáng ngờ dù chưa xác định được nguồn gốc giọng nói.' },
  { id: 'privacy', title: 'Trước khi gửi ảnh hoặc bản ghi', detail: 'Giữ thông tin riêng ở mức cần thiết', icon: 'eye', color: 'blue',
    lead: 'Chỉ gửi phần nội dung cần kiểm tra và nội dung bạn có quyền sử dụng.',
    steps: [
      { title: 'Che dữ liệu không cần thiết', body: 'Che số tài khoản đầy đủ, số giấy tờ, địa chỉ riêng, khuôn mặt hoặc thông tin không liên quan.' },
      { title: 'Kiểm tra lựa chọn xử lý', body: 'Ảnh được gửi đến Google để đọc nội dung. Bản ghi mặc định xử lý local trên backend; chỉ gửi Google khi bạn bật tùy chọn phân tích lời nói.' },
      { title: 'Kết thúc phiên sử dụng', body: 'Kết quả gần đây chỉ được giữ trong bộ nhớ của phiên đang mở. Bạn có thể xóa kết quả trong Cài đặt.' },
    ], takeaway: 'Bỏ metadata ảnh không đồng nghĩa đã che thông tin trong ảnh.' },
];
export function searchArticles(query: string): Article[] {
  const normalize = (value: string) => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd').toLowerCase();
  const needle = normalize(query.trim());
  return ARTICLES.filter(article => normalize(`${article.title} ${article.detail} ${article.lead} ${article.steps.map(step => `${step.title} ${step.body}`).join(' ')}`).includes(needle));
}
const articleSources: Record<string, (keyof typeof knowledge.sources)[]> = {
  otp: ['vcb-credentials'], transfer: ['vcb-transactions', 'ftc-pressure', 'bca-mistaken-transfer'],
  link: ['vcb-transactions', 'ais-handbook'], job: ['ais-handbook'], voice: ['ftc-emergency'], privacy: [],
};
export function sourcesForArticle(id: string) { return (articleSources[id] ?? []).map(key => knowledge.sources[key]); }
