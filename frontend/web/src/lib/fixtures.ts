import type { AnalyzeResponse, InputType, ScreenId } from './types'

const EMPTY_ENTITIES: AnalyzeResponse['entities'] = { urls: [], phones_masked: [], bank_accounts_masked: [] }

type FixtureResponse = Omit<AnalyzeResponse, 'case_id' | 'risk_score' | 'analysis_mode' | 'entities'> & {
  entities?: Partial<AnalyzeResponse['entities']>
}

interface Fixture {
  /** Text/URL fixtures may also match when the user types the exact same value. */
  match?: { input_type: InputType; value: string }
  response: FixtureResponse
}

export const FIXTURES: Record<string, Fixture> = {
  'msg-otp': {
    match: { input_type: 'text', value: 'Gửi mã OTP để tránh khóa tài khoản.' },
    response: {
      status: 'ANALYZED',
      category: 'PHISHING',
      risk_level: 'DANGEROUS',
      signals: [
        {
          module: 'TEXT_RULES',
          code: 'OTP_REQUEST',
          severity: 'HIGH',
          hard: true,
          message_vi: 'Yêu cầu cung cấp mã OTP.',
          evidence: [{ kind: 'quote', text: 'Gửi mã OTP để tránh khóa tài khoản.', highlight: ['Gửi mã OTP'] }],
          source: 'text',
          confidence: null,
          contributors: ['TEXT_RULES'],
        },
        {
          module: 'TEXT_RULES',
          code: 'THREAT_LOCK',
          severity: 'MEDIUM',
          hard: false,
          message_vi: 'Đe dọa khóa tài khoản.',
          evidence: [],
          source: 'text',
          confidence: null,
          contributors: ['TEXT_RULES'],
        },
      ],
      reasons_vi: ['Tin nhắn yêu cầu bạn gửi mã OTP.', 'Dọa khóa tài khoản để tạo áp lực.'],
      recommendations_vi: ['Không cung cấp OTP', 'Gọi tổng đài chính thức để xác minh', 'Chặn và báo cáo người gửi'],
      modules_run: ['TEXT_RULES'],
      module_statuses: [{ module: 'TEXT_RULES', status: 'OK', error_code: null }],
      limitations_vi: ['Chưa xác minh danh tính người gửi.'],
    },
  },

  'msg-safe': {
    match: { input_type: 'text', value: 'Chiều nay mình gặp nhau lúc 5 giờ nhé.' },
    response: {
      status: 'ANALYZED',
      category: 'UNKNOWN',
      risk_level: 'SAFE',
      signals: [],
      reasons_vi: ['Không thấy yêu cầu chuyển tiền, mã OTP hoặc liên kết lạ.'],
      recommendations_vi: ['Vẫn xác minh nếu người gửi lạ'],
      modules_run: ['TEXT_RULES'],
      module_statuses: [{ module: 'TEXT_RULES', status: 'OK', error_code: null }],
      limitations_vi: ['Chưa xác minh danh tính người gửi.'],
    },
  },

  'msg-blurry': {
    response: {
      status: 'NEED_REVIEW',
      category: 'UNKNOWN',
      risk_level: 'UNKNOWN',
      signals: [
        {
          module: 'IMAGE_TEXT',
          code: 'IMAGE_UNREADABLE',
          severity: 'LOW',
          hard: false,
          message_vi: 'Không đọc được chữ trong ảnh.',
          evidence: [{ kind: 'file', caption: 'Không đọc được chữ trong ảnh này.' }],
          source: 'image',
          confidence: null,
          contributors: ['IMAGE_TEXT'],
        },
      ],
      reasons_vi: ['Ảnh chưa rõ. Thử ảnh khác hoặc dán nội dung.'],
      recommendations_vi: ['Chụp lại ảnh rõ hơn', 'Dán nội dung tin nhắn', 'Hỏi người thân nếu chưa chắc'],
      modules_run: ['IMAGE_TEXT'],
      module_statuses: [{ module: 'IMAGE_TEXT', status: 'FAILED', error_code: 'IMAGE_UNREADABLE' }],
      limitations_vi: ['Chưa có đủ nội dung để đánh giá.'],
    },
  },

  'msg-partial': {
    response: {
      status: 'PARTIAL',
      category: 'MULTI',
      risk_level: 'DANGEROUS',
      signals: [
        {
          module: 'TEXT_RULES',
          code: 'OTP_REQUEST',
          severity: 'HIGH',
          hard: true,
          message_vi: 'Yêu cầu cung cấp mã OTP.',
          evidence: [
            {
              kind: 'quote',
              text: 'Mình chuyển khoản rồi, bạn xem biên lai rồi đọc mã OTP vừa gửi giúp mình nhé.',
              highlight: ['đọc mã OTP vừa gửi'],
            },
          ],
          source: 'text',
          confidence: null,
          contributors: ['TEXT_RULES'],
        },
        {
          module: 'IMAGE_TEXT',
          code: 'RECEIPT_UNVERIFIED',
          severity: 'MEDIUM',
          hard: false,
          message_vi: 'Ảnh biên lai chưa được kiểm tra.',
          evidence: [{ kind: 'file', caption: 'Ảnh biên lai — phần này chưa được kiểm tra.' }],
          source: 'image',
          confidence: null,
          contributors: ['IMAGE_TEXT'],
        },
      ],
      reasons_vi: ['Người gửi xin mã OTP của bạn.', 'Ảnh chưa xác nhận tiền đã vào tài khoản.'],
      recommendations_vi: ['Không cung cấp OTP', 'Kiểm tra số dư trong ứng dụng ngân hàng', 'Xác minh qua kênh chính thức'],
      modules_run: ['TEXT_RULES', 'IMAGE_TEXT'],
      module_statuses: [
        { module: 'TEXT_RULES', status: 'OK', error_code: null },
        { module: 'IMAGE_TEXT', status: 'FAILED', error_code: 'TIMEOUT' },
      ],
      limitations_vi: ['Phần ảnh biên lai chưa được kiểm tra.', 'Ảnh chưa xác nhận tiền đã vào tài khoản.'],
    },
  },

  'link-url': {
    match: { input_type: 'url', value: 'https://bank-login.invalid/verify' },
    response: {
      status: 'ANALYZED',
      category: 'PHISHING',
      risk_level: 'SUSPICIOUS',
      signals: [
        {
          module: 'URL_RULES',
          code: 'BANK_LOOKALIKE',
          severity: 'MEDIUM',
          hard: false,
          message_vi: 'Tên miền dễ nhầm với ngân hàng.',
          evidence: [{ kind: 'url', text: 'https://bank-login.invalid/verify', highlight: ['bank-login', '/verify'] }],
          source: 'url',
          confidence: null,
          contributors: ['URL_RULES'],
        },
      ],
      reasons_vi: ['Tên miền có chữ “bank-login”, dễ nhầm với ngân hàng.', 'Đường dẫn đòi “verify” — xác minh tài khoản.'],
      recommendations_vi: ['Không đăng nhập qua liên kết này', 'Tự gõ địa chỉ ngân hàng chính thức', 'Hỏi người thân trước khi thao tác'],
      entities: { urls: ['bank-login.invalid'] },
      modules_run: ['URL_RULES'],
      module_statuses: [{ module: 'URL_RULES', status: 'OK', error_code: null }],
      limitations_vi: [
        'Tên miền .invalid là dữ liệu giả lập, không phải danh sách chặn thật.',
        'Chưa truy cập hay tải nội dung trang.',
      ],
    },
  },

  'link-qr': {
    response: {
      status: 'ANALYZED',
      category: 'PHISHING',
      risk_level: 'SUSPICIOUS',
      signals: [
        {
          module: 'QR_READ',
          code: 'QR_URL',
          severity: 'LOW',
          hard: false,
          message_vi: 'Mã QR chứa liên kết.',
          evidence: [{ kind: 'file', caption: 'Ảnh QR mẫu (giả lập).' }],
          source: 'qr',
          confidence: null,
          contributors: ['QR_READ'],
        },
        {
          module: 'URL_RULES',
          code: 'BANK_LOOKALIKE',
          severity: 'MEDIUM',
          hard: false,
          message_vi: 'Tên miền dễ nhầm với ngân hàng.',
          evidence: [{ kind: 'url', text: 'https://bank-login.invalid/verify', highlight: ['bank-login'] }],
          source: 'url',
          confidence: null,
          contributors: ['QR_READ', 'URL_RULES'],
        },
      ],
      reasons_vi: ['Mã QR dẫn tới tên miền dễ nhầm với ngân hàng.', 'Đường dẫn đòi xác minh tài khoản.'],
      recommendations_vi: ['Không quét để đăng nhập', 'Tự mở ứng dụng ngân hàng chính thức', 'Hỏi người đưa mã QR'],
      entities: { urls: ['bank-login.invalid'] },
      modules_run: ['QR_READ', 'URL_RULES'],
      module_statuses: [
        { module: 'QR_READ', status: 'OK', error_code: null },
        { module: 'URL_RULES', status: 'OK', error_code: null },
      ],
      limitations_vi: ['Nội dung mã QR là dữ liệu giả lập.', 'Chưa truy cập hay tải nội dung trang.'],
    },
  },

  'job-fee': {
    match: { input_type: 'job', value: 'Chuyển khoản phí kích hoạt trước khi nhận việc.' },
    response: {
      status: 'ANALYZED',
      category: 'JOB_SCAM',
      risk_level: 'DANGEROUS',
      signals: [
        {
          module: 'JOB_RULES',
          code: 'UPFRONT_FEE',
          severity: 'HIGH',
          hard: true,
          message_vi: 'Yêu cầu đóng phí trước khi nhận việc.',
          evidence: [
            { kind: 'quote', text: 'Chuyển khoản phí kích hoạt trước khi nhận việc.', highlight: ['phí kích hoạt'] },
          ],
          source: 'text',
          confidence: null,
          contributors: ['JOB_RULES'],
        },
      ],
      reasons_vi: ['Tin yêu cầu chuyển khoản trước khi nhận việc.', 'Khoản “phí kích hoạt” không rõ mục đích.'],
      recommendations_vi: ['Không chuyển khoản trước', 'Xin thông tin tuyển dụng chính thức', 'Lưu lại tin nhắn làm bằng chứng'],
      modules_run: ['JOB_RULES'],
      module_statuses: [{ module: 'JOB_RULES', status: 'OK', error_code: null }],
      limitations_vi: ['Chưa tra cứu thông tin doanh nghiệp.', 'Kết quả dựa trên nội dung tin, không đánh giá công ty.'],
    },
  },

  'voice-urgent': {
    response: {
      status: 'ANALYZED',
      category: 'VOICE_SCAM',
      risk_level: 'SUSPICIOUS',
      signals: [
        {
          module: 'VOICE_TRANSCRIPT',
          code: 'URGENT_TRANSFER',
          severity: 'MEDIUM',
          hard: false,
          message_vi: 'Hối thúc chuyển tiền.',
          evidence: [
            {
              kind: 'quote',
              text: 'Đừng gọi cho ai, chuyển tiền ngay giúp tôi.',
              highlight: ['Đừng gọi cho ai', 'chuyển tiền ngay'],
            },
          ],
          source: 'audio',
          confidence: null,
          contributors: ['VOICE_TRANSCRIPT', 'TEXT_RULES'],
        },
      ],
      reasons_vi: ['Người nói hối thúc chuyển tiền ngay.', 'Dặn bạn không liên lạc với ai khác.'],
      recommendations_vi: ['Gác máy, gọi lại số quen', 'Hỏi thêm người thân khác', 'Không chuyển tiền khi bị hối thúc'],
      entities: { bank_accounts_masked: ['•••• 789'] },
      modules_run: ['VOICE_TRANSCRIPT', 'TEXT_RULES'],
      module_statuses: [
        { module: 'VOICE_TRANSCRIPT', status: 'OK', error_code: null },
        { module: 'TEXT_RULES', status: 'OK', error_code: null },
      ],
      limitations_vi: ['Phân tích lời thoại, chưa xác minh giọng nói.', 'Lời thoại là bản giả lập.'],
      transcript_masked_vi: 'Alo, tôi đây. Đừng gọi cho ai, chuyển tiền ngay giúp tôi. Số tài khoản •••• 789, tên [đã che].',
    },
  },
}

export type SampleFile =
  | { kind: 'asset'; path: string; name: string; type: string }
  | { kind: 'wav'; name: string; seconds: number }

export interface Sample {
  id: string
  screen: ScreenId
  label: string
  preview: string
  text?: string
  url?: string
  linkMode?: 'url' | 'qr'
  file?: SampleFile
}

export const SAMPLES: Sample[] = [
  {
    id: 'msg-otp',
    screen: 'message',
    label: 'Tin nhắn đòi OTP',
    preview: 'Gửi mã OTP để tránh khóa tài khoản.',
    text: 'Gửi mã OTP để tránh khóa tài khoản.',
  },
  {
    id: 'msg-safe',
    screen: 'message',
    label: 'Tin nhắn hẹn gặp',
    preview: 'Chiều nay mình gặp nhau lúc 5 giờ nhé.',
    text: 'Chiều nay mình gặp nhau lúc 5 giờ nhé.',
  },
  {
    id: 'msg-blurry',
    screen: 'message',
    label: 'Ảnh chụp bị mờ',
    preview: 'Ảnh không đọc được chữ.',
    file: { kind: 'asset', path: 'samples/anh-mo-mau.jpg', name: 'anh-mo-mau.jpg', type: 'image/jpeg' },
  },
  {
    id: 'msg-partial',
    screen: 'message',
    label: 'Biên lai kèm tin nhắn',
    preview: 'Phần ảnh chưa kiểm tra được.',
    text: 'Mình chuyển khoản rồi, bạn xem biên lai rồi đọc mã OTP vừa gửi giúp mình nhé.',
    file: { kind: 'asset', path: 'samples/bien-lai-mau.png', name: 'bien-lai-mau.png', type: 'image/png' },
  },
  {
    id: 'link-url',
    screen: 'link',
    label: 'Liên kết đăng nhập',
    preview: 'https://bank-login.invalid/verify',
    url: 'https://bank-login.invalid/verify',
    linkMode: 'url',
  },
  {
    id: 'link-qr',
    screen: 'link',
    label: 'Ảnh QR mẫu',
    preview: 'Mã QR dẫn tới liên kết giả lập.',
    linkMode: 'qr',
    file: { kind: 'asset', path: 'samples/qr-mau.png', name: 'qr-mau.png', type: 'image/png' },
  },
  {
    id: 'job-fee',
    screen: 'job',
    label: 'Tin đòi phí kích hoạt',
    preview: 'Chuyển khoản phí kích hoạt trước khi nhận việc.',
    text: 'Chuyển khoản phí kích hoạt trước khi nhận việc.',
  },
  {
    id: 'voice-urgent',
    screen: 'voice',
    label: 'Cuộc gọi hối thúc',
    preview: '“Đừng gọi cho ai, chuyển tiền ngay giúp tôi.”',
    file: { kind: 'wav', name: 'ghi-am-mau.wav', seconds: 6 },
  },
]

export function fixtureResponse(id: string, caseId: string): AnalyzeResponse | null {
  const f = FIXTURES[id]
  if (!f) return null
  const { entities, ...rest } = structuredClone(f.response)
  return { ...rest, case_id: caseId, risk_score: null, analysis_mode: 'MOCK', entities: { ...EMPTY_ENTITIES, ...entities } }
}
