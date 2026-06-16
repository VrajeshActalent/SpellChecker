import re

WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9_']*")


def on_battery_power() -> bool:
    """Return True if running on battery (Windows). Safe fallback = False."""
    try:
        import ctypes

        class SYSTEM_POWER_STATUS(ctypes.Structure):
            _fields_ = [
                ("ACLineStatus", ctypes.c_ubyte),
                ("BatteryFlag", ctypes.c_ubyte),
                ("BatteryLifePercent", ctypes.c_ubyte),
                ("SystemStatusFlag", ctypes.c_ubyte),
                ("BatteryLifeTime", ctypes.c_uint),
                ("BatteryFullLifeTime", ctypes.c_uint),
            ]

        sps = SYSTEM_POWER_STATUS()
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(sps)):
            return sps.ACLineStatus == 0
    except Exception:
        pass
    return False


def index_from_line_col(line: int, col: int) -> str:
    return f"{line}.{col}"


def should_skip_token(token: str, *, next_char: str | None) -> bool:
    if len(token) <= 2:
        return True
    if "_" in token:
        return True
    if token.isupper():
        return True
    if any(ch.isdigit() for ch in token):
        return True
    if any(ch.islower() for ch in token) and any(ch.isupper() for ch in token):
        return True
    if next_char == "(":
        return True
    return False