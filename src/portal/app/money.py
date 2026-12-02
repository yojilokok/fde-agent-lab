"""金额工具：Decimal 规范化、2 位小数格式化、人民币大写。"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

_CENT = Decimal("0.01")

_DIGITS = "零壹贰叁肆伍陆柒捌玖"
_UNITS = ("", "拾", "佰", "仟")
_GROUPS = ("", "万", "亿", "万亿")


def to_decimal(value) -> Decimal:
    """转为 2 位小数 Decimal（四舍五入），无法解析为数字时抛 ValueError。"""
    if isinstance(value, bool):
        raise ValueError(f"不是有效金额：{value!r}")
    if isinstance(value, Decimal):
        parsed = value
    else:
        text = str(value).strip() if value is not None else ""
        try:
            parsed = Decimal(text)
        except (InvalidOperation, ValueError, TypeError):
            raise ValueError(f"不是有效金额：{value!r}") from None
    if not parsed.is_finite():
        raise ValueError(f"不是有效金额：{value!r}")
    return parsed.quantize(_CENT, rounding=ROUND_HALF_UP)


def fmt_money(value) -> str:
    """格式化为 2 位小数字符串，如 "6759.43"。"""
    return format(to_decimal(value), ".2f")


def yuan(value) -> str:
    """格式化为带单位的金额，如 "6759.43 元"。"""
    return f"{fmt_money(value)} 元"


def _four_digit_upper(number: int) -> str:
    """0..9999 的组内大写，去掉尾部零。"""
    text = ""
    for index in range(3, -1, -1):
        digit = (number // 10**index) % 10
        if digit == 0:
            if text and not text.endswith(_DIGITS[0]):
                text += _DIGITS[0]
        else:
            text += _DIGITS[digit] + _UNITS[index]
    return text.rstrip(_DIGITS[0])


def _integer_upper(number: int) -> str:
    if number == 0:
        return _DIGITS[0]

    groups: list[int] = []
    while number > 0:
        groups.append(number % 10000)
        number //= 10000

    parts: list[str] = []
    for index in range(len(groups) - 1, -1, -1):
        group = groups[index]
        if group == 0:
            if parts and not parts[-1].endswith(_DIGITS[0]):
                parts.append(_DIGITS[0])
            continue
        if parts and group < 1000 and not parts[-1].endswith(_DIGITS[0]):
            parts.append(_DIGITS[0])
        parts.append(_four_digit_upper(group) + _GROUPS[index])

    return "".join(parts).rstrip(_DIGITS[0])


def rmb_upper(value) -> str:
    """人民币大写，如 "陆仟柒佰伍拾玖元肆角叁分"；0 返回 "零元整"。"""
    amount = to_decimal(value)
    negative = amount < 0
    cents = int(abs(amount) * 100)
    if cents == 0:
        return "零元整"

    jiao = (cents // 10) % 10
    fen = cents % 10
    text = f"{_integer_upper(cents // 100)}元{_DIGITS[jiao]}角{_DIGITS[fen]}分"
    return f"-{text}" if negative else text