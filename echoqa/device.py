"""Deterministic voice-command simulator. One Device per independent scenario."""

from __future__ import annotations

import re
import unicodedata


FAULTS = ("volume_overflow", "double_apply", "wrong_room", "offline_write")
NETWORKS = ("ok", "offline", "lost_ack", "timeout")
MAX_ATTEMPTS = 3


def _chinese_number(n: int) -> str:
    digits = "零一二三四五六七八九"
    if n < 10:
        return digits[n]
    if n == 100:
        return "一百"
    tens, units = divmod(n, 10)
    return (digits[tens] if tens > 1 else "") + "十" + (digits[units] if units else "")


_NUMBERS = {_chinese_number(i): i for i in range(101)}
_NUMBERS["一百零一"] = 101


def _number(token: str) -> int | None:
    if re.fullmatch(r"-?[0-9]{1,6}", token):
        return int(token)
    return _NUMBERS.get(token)


def _normalize(text: str) -> str:
    sentence = "".join(unicodedata.normalize("NFKC", text).split())
    return sentence.removeprefix("小爱同学").lstrip(",。").rstrip("。!！,.?")


class Device:
    """Single-session simulated home with a successful-request ledger."""

    def __init__(self, fault: str | None = None):
        if fault is not None and fault not in (*FAULTS, 'all'):
            raise ValueError(f"Unknown fault: {fault!r}")
        self.fault = fault
        self._faults = set(FAULTS) if fault == 'all' else {fault}
        self._state = {
            "volume": 50,
            "客厅灯": False,
            "卧室灯": False,
            "空调": False,
            "temperature": 26,
        }
        self._seen: dict[str, str] = {}

    @property
    def state(self) -> dict[str, int | bool]:
        return self._state.copy()

    def _apply(self, command: str) -> str:
        switch = re.fullmatch(r"(打开|关闭)(客厅灯|卧室灯|空调|灯)", command)
        if switch:
            action, target = switch.groups()
            if target == "灯":
                if "wrong_room" not in self._faults:
                    return "ambiguous"
                target = "客厅灯"
            self._state[target] = action == "打开"
            return "ok"

        if command in ("音量调高", "音量调低"):
            delta = 10 if command == "音量调高" else -10
            self._state["volume"] = max(0, min(100, self._state["volume"] + delta))
            return "ok"

        volume = re.fullmatch(r"音量调到(.+?)%?", command)
        temperature = re.fullmatch(r"空调调到(.+)度", command)
        if volume:
            key, low, high = "volume", 0, 101 if "volume_overflow" in self._faults else 100
            value = _number(volume[1])
        elif temperature:
            key, low, high = "temperature", 16, 30
            value = _number(temperature[1])
        else:
            return "unsupported"
        if value is None:
            return "unsupported"
        if not low <= value <= high:
            return "out_of_range"
        self._state[key] = value
        return "ok"

    def send(
        self, text: str, *, request_id: str | None = None, network: str = "ok"
    ) -> dict:
        """Replay transport attempts synchronously, without wall-clock sleeps."""
        if network not in NETWORKS:
            raise ValueError(f"Unknown network: {network!r}")
        if request_id is not None and (
            not isinstance(request_id, str) or not request_id.strip()
        ):
            raise ValueError("request_id must be a non-empty string")
        if not isinstance(text, str):
            raise TypeError("text must be a string")
        command = _normalize(text)
        trace = [f"识别文本 → {command}"]

        def result(status: str, attempts: int) -> dict:
            return dict(status=status, attempts=attempts, state=self.state, trace=trace)

        if network == "offline":
            trace.append("网关离线，未发送")
            if "offline_write" in self._faults:
                trace.append(f"错误写入本地状态 → {self._apply(command)}")
            return result("offline", 0)

        # An anonymous ID lives for this call only. Explicit IDs survive across calls.
        previous = self._seen.get(request_id) if request_id is not None else None
        for attempt in range(1, MAX_ATTEMPTS + 1):
            if network == "timeout":
                trace.append(f"#{attempt} 未送达，等待超时")
                continue
            if previous is not None and previous != command:
                trace.append(f"#{attempt} 请求编号与已执行指令冲突")
                return result("conflict", attempt)
            if previous is not None and not (attempt > 1 and "double_apply" in self._faults):
                trace.append(f"#{attempt} 命中幂等记录，跳过写入")
            else:
                status = self._apply(command)
                trace.append(f"#{attempt} 执行 → {status}")
                if status != "ok":
                    return result(status, attempt)
                previous = command
                if request_id is not None:
                    self._seen[request_id] = command
            if network == "lost_ack" and attempt == 1:
                trace.append("首次成功应答丢失，沿用请求编号重试")
                continue
            trace.append("已确认")
            return result("ok", attempt)
        return result("timeout", MAX_ATTEMPTS)
