"""SEC-06: logs never contain phone, account, OTP, password or URL secrets."""

from __future__ import annotations

import io
import logging

import pytest

from app.services.preprocessing.privacy import RedactingFilter

SECRETS = ["0912345678", "1903456789012", "482913", "Abc@12345", "tok_abc123"]


@pytest.fixture()
def capture() -> tuple[logging.Logger, io.StringIO]:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    handler.addFilter(RedactingFilter())
    logger = logging.getLogger("test_redaction")
    logger.handlers = [handler]
    logger.propagate = False
    logger.setLevel(logging.DEBUG)
    return logger, stream


def test_message_and_args_are_masked(capture: tuple[logging.Logger, io.StringIO]) -> None:
    logger, stream = capture
    logger.info("Gọi %s chuyển vào %s, mã OTP %s", "0912345678", "1903456789012", "482913")
    logger.warning("mật khẩu: Abc@12345 tại https://x.invalid/cb?token=tok_abc123")
    out = stream.getvalue()
    for secret in SECRETS:
        assert secret not in out
    assert "091*****78" in out and "**********012" in out and "mã OTP ******" in out


def test_tracebacks_are_masked(capture: tuple[logging.Logger, io.StringIO]) -> None:
    logger, stream = capture
    try:
        raise ValueError("lỗi với tài khoản 1903456789012 và SĐT 0912345678")
    except ValueError:
        logger.exception("module failed")
    out = stream.getvalue()
    assert "Traceback" in out and "ValueError" in out
    assert "1903456789012" not in out and "0912345678" not in out


def test_stack_info_is_masked(capture: tuple[logging.Logger, io.StringIO]) -> None:
    logger, stream = capture
    logger.info("case 0912345678", stack_info=True)
    assert "0912345678" not in stream.getvalue()


def test_bad_format_args_do_not_break_logging_or_leak(
    capture: tuple[logging.Logger, io.StringIO],
) -> None:
    logger, stream = capture
    logger.info("hai tham số %s %s", "0912345678")  # noqa: PLE1206 - wrong arg count on purpose
    out = stream.getvalue()
    assert "unformattable" in out and "0912345678" not in out


def test_filter_never_drops_records(capture: tuple[logging.Logger, io.StringIO]) -> None:
    logger, stream = capture
    for i in range(5):
        logger.debug("dòng %d", i)
    assert stream.getvalue().count("DEBUG") == 5
