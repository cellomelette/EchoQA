"""Deterministic voice-command simulator. One Device per independent scenario."""

from __future__ import annotations

import re
import unicodedata


FAULTS = ("volume_overflow", "double_apply", "wrong_room", "offline_write")
EXTRA_FAULTS = (
    "ac_off_noop",
    "preset_reset",
    "mute_stuck",
    "stereo_crosstalk",
    "stale_timeout",
    "offline_flush",
    "limit_wrap",
    "sticky_room",
)
NETWORKS = ("ok", "offline", "lost_ack", "timeout", "jitter")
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
        if fault is not None and fault not in (*FAULTS, *EXTRA_FAULTS, "all"):
            raise ValueError(f"Unknown fault: {fault!r}")
        self.fault = fault
        self._faults = set(FAULTS) if fault == "all" else {fault}
        self._state = {
            "volume": 50,
            "客厅灯": False,
            "卧室灯": False,
            "空调": False,
            "temperature": 26,
            "电视": False,
            "耳机降噪": False,
        }
        self._seen: dict[str, str] = {}
        self._last_light: str | None = None
        self._pending: str | None = None

    @property
    def state(self) -> dict[str, int | bool]:
        return self._state.copy()

    def _apply(self, command: str) -> str:
        if command == "开启耳机降噪":
            command = "打开耳机降噪"
        switch = re.fullmatch(r"(打开|关闭)(客厅灯|卧室灯|空调|灯|电视|耳机降噪)", command)
        if switch:
            action, target = switch.groups()
            if target == "灯":
                if "wrong_room" in self._faults:
                    target = "客厅灯"
                elif "sticky_room" in self._faults and self._last_light:
                    target = self._last_light
                else:
                    return "ambiguous"
            enabled = action == "打开"
            if target.endswith("灯"):
                self._last_light = target
                if "stereo_crosstalk" in self._faults and target == "客厅灯" and not enabled:
                    self._state["卧室灯"] = False
            if target == "空调":
                if "ac_off_noop" in self._faults and not enabled:
                    return "ok"
                if "preset_reset" in self._faults and enabled and not self._state["空调"]:
                    self._state["temperature"] = 26
            self._state[target] = enabled
            return "ok"

        if command in ("音量调高", "音量调低"):
            delta = 10 if command == "音量调高" else -10
            level = self._state["volume"]
            if "mute_stuck" in self._faults and level == 0:
                return "ok"
            if "limit_wrap" in self._faults and level == 100 and delta > 0:
                self._state["volume"] = 0
            else:
                self._state["volume"] = max(0, min(100, level + delta))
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
            if "offline_flush" in self._faults:
                self._pending = command
            return result("offline", 0)

        # An anonymous ID lives for this call only. Explicit IDs survive across calls.
        previous = self._seen.get(request_id) if request_id is not None else None
        for attempt in range(1, MAX_ATTEMPTS + 1):
            if network == "timeout" or (network == "jitter" and attempt == 1):
                trace.append(f"#{attempt} 未送达，等待超时")
                continue
            if previous is not None and previous != command:
                trace.append(f"#{attempt} 请求编号与已执行指令冲突")
                return result("conflict", attempt)
            ack_retry = network == "lost_ack" and attempt > 1
            if previous is not None and not (ack_retry and "double_apply" in self._faults):
                trace.append(f"#{attempt} 命中幂等记录，跳过写入")
            else:
                status = self._apply(command)
                trace.append(f"#{attempt} 执行 → {status}")
                if status != "ok":
                    return result(status, attempt)
                # Fault model: a stale one-slot outbox leaks a previous command
                # after a different successful write. A direct retry supersedes it.
                pending, self._pending = self._pending, None
                if pending is not None and pending != command:
                    trace.append(f"延迟补发 {pending} → {self._apply(pending)}")
                previous = command
                if request_id is not None:
                    self._seen[request_id] = command
            if network == "lost_ack" and attempt == 1:
                trace.append("首次成功应答丢失，沿用请求编号重试")
                continue
            trace.append("已确认")
            return result("ok", attempt)
        if "stale_timeout" in self._faults:
            self._pending = command
        return result("timeout", MAX_ATTEMPTS)
