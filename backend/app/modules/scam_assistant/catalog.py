"""Small, auditable taxonomy; no reputation lookup, scores or criminal labels."""

from __future__ import annotations

from dataclasses import dataclass

from .contracts import Severity


@dataclass(frozen=True, slots=True)
class Pattern:
    code: str
    severity: Severity
    hard: bool
    message_vi: str
    action_vi: str
    follow_up_vi: str


PATTERNS = {
    item.code: item
    for item in (
        Pattern(
            "SA_OTP_REQUEST",
            "high",
            True,
            "Nội dung đề nghị giao mã OTP hoặc mã xác thực cho người khác.",
            "Không gửi mã xác thực cho người khác.",
            "Bạn có đang bị yêu cầu đọc hoặc gửi mã xác thực cho người liên hệ không?",
        ),
        Pattern(
            "SA_PASSWORD_REQUEST",
            "critical",
            True,
            "Nội dung đề nghị cung cấp mật khẩu hoặc mã PIN.",
            "Không cung cấp mật khẩu hoặc mã PIN qua tin nhắn.",
            "Yêu cầu này xuất hiện trong ứng dụng chính thức hay do người khác nhắn tới?",
        ),
        Pattern(
            "SA_OTP_LINK_ENTRY",
            "medium",
            False,
            "Nội dung yêu cầu nhập mã xác thực qua một đường dẫn chưa xác minh.",
            "Mở ứng dụng chính thức đã biết để kiểm tra yêu cầu.",
            "Bạn đã tự mở ứng dụng chính thức thay vì bấm đường dẫn trong tin nhắn chưa?",
        ),
        Pattern(
            "SA_AUTHORITY_PRESSURE",
            "high",
            False,
            "Có dấu hiệu dùng danh nghĩa cơ quan hoặc ngân hàng để thúc ép thao tác nhạy cảm.",
            "Xác minh đơn vị liên hệ bằng kênh chính thức đã biết.",
            "Bạn đã liên hệ lại đơn vị bằng số hoặc địa chỉ chính thức tự tìm được chưa?",
        ),
        Pattern(
            "SA_URGENT_TRANSFER",
            "medium",
            False,
            "Yêu cầu chuyển tiền đi kèm áp lực phải thực hiện ngay.",
            "Tạm dừng chuyển tiền và xác minh độc lập người yêu cầu.",
            "Bạn có thể gọi xác minh bằng số đã lưu của người yêu cầu không?",
        ),
        Pattern(
            "SA_SECRECY_REQUEST",
            "high",
            False,
            "Yêu cầu tiền hoặc thông tin nhạy cảm đi kèm việc ngăn xác minh với người khác.",
            "Liên hệ người thân hoặc người đáng tin qua kênh khác.",
            "Người liên hệ có ngăn bạn gọi lại hoặc trao đổi với người thân không?",
        ),
        Pattern(
            "SA_FAMILY_EMERGENCY",
            "medium",
            False,
            "Người tự nhận là người thân yêu cầu tiền trong tình huống khẩn cấp.",
            "Gọi số người thân đã lưu trước khi làm theo yêu cầu.",
            "Bạn đã xác minh tình huống qua người thân khác chưa?",
        ),
        Pattern(
            "SA_REMOTE_CONTROL_REQUEST",
            "high",
            False,
            "Có yêu cầu cài ứng dụng điều khiển từ xa hoặc chia sẻ màn hình liên quan tài khoản.",
            "Dừng chia sẻ màn hình và kiểm tra yêu cầu qua kênh chính thức.",
            "Người liên hệ có yêu cầu mở ứng dụng ngân hàng khi đang chia sẻ màn hình không?",
        ),
        Pattern(
            "SA_ADVANCE_FEE_REWARD",
            "high",
            True,
            "Có yêu cầu chuyển phí trước để nhận thưởng, hoàn tiền hoặc mở khóa tài khoản.",
            "Chưa chuyển phí cho tới khi xác minh được nguồn yêu cầu.",
            "Khoản phí này có được xác nhận qua kênh chính thức độc lập không?",
        ),
        Pattern(
            "SA_TRANSFER_FOR_INVESTIGATION",
            "high",
            True,
            "Có yêu cầu chuyển tiền để xác minh điều tra hoặc đưa vào tài khoản an toàn.",
            "Dừng chuyển tiền và xác minh trực tiếp với cơ quan được nhắc tới.",
            "Bạn có nhận được yêu cầu chuyển tiền chỉ qua cuộc gọi hoặc tin nhắn không?",
        ),
        Pattern(
            "SA_RECEIPT_PRESSURE",
            "medium",
            False,
            "Lời khẳng định đã thanh toán được dùng để thúc ép giao hàng hoặc hoàn tiền.",
            "Kiểm tra tiền vào tài khoản trong ứng dụng chính thức của bạn.",
            "Bạn đã tự kiểm tra số dư hoặc giao dịch trong tài khoản của mình chưa?",
        ),
        Pattern(
            "SA_EXTRA_PAYMENT_REQUEST",
            "medium",
            False,
            "Có yêu cầu chuyển thêm hoặc chuyển trả sang tài khoản khác.",
            "Xác minh giao dịch với đơn vị cung cấp tài khoản trước khi chuyển tiếp.",
            "Yêu cầu chuyển tiếp có đến từ người lạ hoặc tài khoản khác giao dịch ban đầu không?",
        ),
    )
}

# These are background guidance sources, NOT proof about a submitted person,
# domain, account or transaction. No live checks are implied.
KNOWLEDGE_SOURCES = (
    {
        "id": "bca-2026-scam-scenarios",
        "title": "Cảnh báo các kịch bản lừa đảo trên không gian mạng",
        "url": "https://bocongan.gov.vn/bai-viet/nang-cao-canh-giac-truoc-25-kich-ban-lua-dao-tren-khong-gian-mang-nam-2026-1788865614",
        "published_at": "2026-09-08",
        "checked_at": "2026-12-12",
        "kind": "background_guidance",
    },
    {
        "id": "bca-fake-traffic-fine",
        "title": "Cảnh báo tin nhắn phạt nguội giả mạo",
        "url": "https://www.bocongan.gov.vn/bai-viet/canh-bao-thu-doan-gia-danh-co-quan-cong-an-gui-tin-nhan-phat-nguoi-kem-duong-link-gia-mao-de-lua-dao-chiem-doat-tai-san-1788945012",
        "published_at": "2026-09",
        "checked_at": "2026-12-12",
        "kind": "background_guidance",
    },
)
