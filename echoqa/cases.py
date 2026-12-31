"""Compile symbolic plans into independent, stateful black-box expectations."""

from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from dataclasses import dataclass
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

SPEC = json.loads((Path(__file__).parent / "knowledge/spec.json").read_text("utf-8"))
RULES = SPEC["requirements"]


@dataclass(frozen=True)
class Action:
    rule: str
    text: str
    field: str = ""
    value: int | bool = False
    status: str = "ok"
    network: str = "ok"
    defect: str = ""


def _catalog() -> dict[str, Action]:
    actions = {
        "up": Action("VOL", "音量调高", "delta", 1),
        "down": Action("VOL", "音量调低", "delta", -1),
        "up_retry": Action("ONCE", "音量调高", "delta", 1, network="lost_ack", defect="double_apply"),
        "down_retry": Action("ONCE", "音量调低", "delta", -1, network="lost_ack", defect="double_apply"),
        "ac_offline": Action("NET", "打开空调", network="offline", defect="offline_write"),
        "up_timeout": Action("NET", "音量调高", network="timeout"),
        "which_on": Action("ROUTE", "打开灯", status="ambiguous", defect="wrong_room"),
        "which_off": Action("ROUTE", "关闭灯", status="ambiguous", defect="wrong_room"),
        "wake": Action("NLU", "小爱同学，打开卧室灯！", "卧室灯", True),
        "spaces": Action("NLU", "  音量 调到 ８０％ ", "volume", 80),
        "chinese": Action("NLU", "空调调到二十三度", "temperature", 23),
        "unknown": Action("NLU", "打开书房灯", status="unsupported"),
        "negation": Action("NLU", "不要打开客厅灯", status="unsupported"),
        "compound": Action("NLU", "关闭空调再打开灯", status="unsupported"),
        "silence": Action("NLU", "   ", status="unsupported"),
    }
    for key, target in (("living", "客厅灯"), ("bed", "卧室灯"), ("ac", "空调")):
        actions[key + "_on"] = Action("ROUTE", "打开" + target, target, True)
        actions[key + "_off"] = Action("ROUTE", "关闭" + target, target, False)
    for rule, field, template in (
        ("VOL", "volume", "音量调到{}"),
        ("TEMP", "temperature", "空调调到{}度"),
    ):
        low, high = RULES[rule]["min"], RULES[rule]["max"]
        for n in (low - 1, low, low + 1, (low + high) // 2, high - 1, high, high + 1):
            actions[f"{field}_{n}"] = Action(
                rule, template.format(n), field, n,
                "ok" if low <= n <= high else "out_of_range",
                defect="volume_overflow" if rule == "VOL" and n == high + 1 else "",
            )
    return actions


ACTIONS = _catalog()
ORIGINAL_ACTIONS = tuple(ACTIONS)
ACTIONS.update({
    "tv_on": Action("TV", "打开电视", "电视", True),
    "tv_off": Action("TV", "关闭电视", "电视", False),
    "anc_on": Action("ANC", "打开耳机降噪", "耳机降噪", True),
    "anc_off": Action("ANC", "关闭耳机降噪", "耳机降噪", False),
    "anc_alias": Action("ANC", "开启耳机降噪", "耳机降噪", True),
    "tv_jitter": Action("NET", "打开电视", "电视", True, network="jitter"),
    "anc_jitter": Action("NET", "打开耳机降噪", "耳机降噪", True, network="jitter"),
    "down_jitter": Action("NET", "音量调低", "delta", -1, network="jitter"),
})


def _compile(uid, title, plan, source="rules", ids=None, requirement=None):
    state = SPEC["initial"].copy()
    seen = {}
    steps = []
    rule = requirement or ACTIONS[plan[-1]].rule
    defect = ""
    for i, key in enumerate(plan):
        a = ACTIONS[key]
        if a.rule == rule and a.defect:
            defect = a.defect
        request = {"text": a.text, "network": a.network}
        attempts = {"ok": 1, "lost_ack": 2, "offline": 0, "timeout": 3, "jitter": 2}[a.network]
        status = a.network if a.network in ("offline", "timeout") else a.status
        rid = ids[i] if ids else None
        if rid:
            request["request_id"] = rid
        if status == "ok":
            if rid in seen:
                status = "ok" if seen[rid] == a.text else "conflict"
            else:
                if rid:
                    seen[rid] = a.text
                if a.field == "delta":
                    bounds = RULES["VOL"]
                    value = state["volume"] + a.value * bounds["delta"]
                    state["volume"] = min(bounds["max"], max(bounds["min"], value))
                else:
                    state[a.field] = a.value
        expected = dict(status=status, attempts=attempts, state=state.copy())
        steps.append(dict(request=request, expect=expected))
    return dict(id=uid, title=title, category=RULES[rule]["name"], requirement=rule,
                defect=defect, source=source, steps=steps)


def generate_cases() -> list[dict]:
    cases = [
        _compile(f"{a.rule}-{key.upper()}", a.text.strip() or "空白输入", [key])
        for key, a in ACTIONS.items() if key in ORIGINAL_ACTIONS
    ]
    for key, title, plan in [
        ("ceiling", "上调跨越上限时饱和", ["volume_99", "up"]),
        ("floor", "下调跨越下限时饱和", ["volume_1", "down"]),
        ("isolation", "关卧室灯不影响客厅", ["living_on", "bed_on", "bed_off"]),
        ("clarify", "澄清后仅开指定房间的灯", ["which_on", "bed_on"]),
        ("preserve", "越界温度保留上次有效值", ["ac_on", "temperature_16", "temperature_31"]),
    ]:
        cases.append(_compile("SEQ-" + key.upper(), title, plan))
    for key, title, plan, ids, rule in [
        ("reconnect", "重连后复用未送达请求", ["ac_offline", "ac_on"], ["a", "a"], "NET"),
        ("timeout", "超时后重发只生效一次", ["up_timeout", "up", "up"], ["a"] * 3, "NET"),
        ("replay", "延迟重放不回滚中间操作", ["up", "down", "up"], ["a", "b", "a"], "ONCE"),
        ("collision", "相同编号不同指令拒绝执行", ["up", "down"], ["a", "a"], "ONCE"),
        ("fresh", "不同编号的连续调高分别生效", ["up", "up"], ["a", "b"], "ONCE"),
    ]:
        cases.append(_compile("ID-" + key.upper(), title, plan, ids=ids, requirement=rule))
    return cases


def extended_cases() -> list[dict]:
    """Curated follow-up tests, excluded from the historical benchmark."""
    cases = []
    for defect, plan in {
        "ac_off_noop": ["ac_on", "ac_off"],
        "preset_reset": ["temperature_16", "ac_on"],
        "mute_stuck": ["volume_0", "up"],
        "stereo_crosstalk": ["bed_on", "living_off"],
        "stale_timeout": ["up_timeout", "down"],
        "offline_flush": ["ac_offline", "bed_on"],
        "limit_wrap": ["volume_100", "up"],
        "sticky_room": ["living_on", "which_off"],
    }.items():
        record = SPEC["defects"][defect]
        case = _compile("REG-" + defect.upper(), record["symptom"], plan,
                        requirement=record["requirement"])
        case["defect"] = defect
        cases.append(case)
    for key, title, plan in [
        ("living", "客厅灯完整开关周期", ["living_on", "living_off"]),
        ("bed", "卧室灯完整开关周期", ["bed_on", "bed_off"]),
        ("tv", "关闭电视保留耳机降噪", ["anc_on", "tv_on", "tv_off"]),
        ("anc", "关闭耳机降噪不影响电视", ["tv_on", "anc_on", "anc_off"]),
        ("alias", "唤起降噪的两种说法应等效", ["anc_alias", "anc_on", "anc_off"]),
        ("tv_retry", "调节音量后电视开机遇首包丢失", ["volume_1", "tv_jitter"]),
        ("anc_retry", "电视开启期间耳机降噪重试", ["tv_on", "anc_jitter"]),
        ("down_retry", "首包丢失与回执丢失均只调节一次", ["up_retry", "down_jitter"]),
    ]:
        cases.append(_compile("EXT-" + key.upper(), title, plan))
    return cases


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9_]+|[\u4e00-\u9fff]+", unicodedata.normalize("NFKC", text).lower())
    tokens = set()
    for word in words:
        if word.isascii():
            tokens.add(word)
        else:
            tokens.update(word[i:i + 2] for i in range(len(word) - 1))
    return tokens


def retrieve_knowledge(focus: str, limit: int = 4) -> list[dict]:
    """Local lexical search. Boost title matches; ties resolve by stable ID."""
    if type(limit) is not int or limit < 1:
        raise ValueError("limit 必须为正整数")
    query = _tokens(focus)
    hits = []
    for kind, records in (("requirement", RULES), ("defect", SPEC["defects"])):
        for uid, item in records.items():
            name = item.get("name") or item["symptom"]
            text = item.get("description") or item["reproduction"]
            if "min" in item:
                text += f" 范围 {item['min']}–{item['max']}。"
            rule = item.get("requirement", uid)
            score = (8 * len(query & _tokens(uid)) + 3 * len(query & _tokens(name))
                     + len(query & _tokens(text)))
            if score:
                hits.append(dict(id=uid, kind=kind, name=name, text=text, score=score,
                                 requirement=rule))
    return sorted(hits, key=lambda row: (-row["score"], row["id"]))[:limit]


def compile_plans(payload: dict, *, source: str = "plan") -> list[dict]:
    """Reject the entire batch on malformed, duplicate or unconstrained output."""
    if not isinstance(payload, dict) or set(payload) != {"plans"}:
        raise ValueError("需要仅含 plans 的 JSON 对象")
    plans = payload["plans"]
    if not isinstance(plans, list) or not 1 <= len(plans) <= 12:
        raise ValueError("每批允许 1–12 个场景")
    known = [[s["request"] for s in c["steps"]] for c in generate_cases() + extended_cases()]
    batch = []
    for plan in plans:
        if not isinstance(plan, list) or not 2 <= len(plan) <= 6 or not all(
            isinstance(key, str) and key in ACTIONS for key in plan
        ):
            raise ValueError("每个场景需要 2–6 个动作目录中的标识")
        digest = hashlib.sha256(json.dumps(plan).encode()).hexdigest()[:12]
        title = " → ".join(ACTIONS[k].text.strip() or "空白输入" for k in plan)
        case = _compile("PLAN-" + digest, title, plan, source)
        case["plan"] = plan.copy()
        requests = [step["request"] for step in case["steps"]]
        if requests in known:
            raise ValueError("存在与基线或批内重复的场景")
        known.append(requests)
        batch.append(case)
    return batch


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def generate_llm_cases(focus: str = "") -> list[dict]:
    """Call a user-selected Chat Completions endpoint, never execute model code."""
    key, base, model = (os.getenv("ECHOQA_" + name, "").strip()
                        for name in ("API_KEY", "BASE_URL", "MODEL"))
    if not all((key, base, model)):
        raise ValueError("请配置 ECHOQA_API_KEY、ECHOQA_BASE_URL 和 ECHOQA_MODEL")
    url = urlsplit(base)
    local = url.hostname in ("localhost", "127.0.0.1", "::1")
    if (not url.hostname or url.username is not None or url.query or url.fragment
            or not (url.scheme == "https" or (local and url.scheme == "http"))):
        raise ValueError("请使用可信 HTTPS 服务或本机 HTTP 服务")
    matches = retrieve_knowledge(focus)
    if focus.strip() and not matches:
        raise ValueError("未检索到相关需求或缺陷，请尝试其他关键词")
    catalog = {k: [a.text, a.network, a.rule] for k, a in ACTIONS.items()}
    task = (
        '根据模拟设备需求和缺陷，输出 JSON 对象 {"plans":[["动作标识","动作标识"]]}。'
        '生成 5 个不同的 3–6 步跨需求场景，优先覆盖检索结果中的需求和缺陷。'
        '只使用 catalog 的键，避免 baseline 已有序列。不要输出代码、解释或断言。'
    )
    baseline = [[s["request"]["text"] for s in c["steps"]]
                for c in generate_cases() + extended_cases() if len(c["steps"]) >= 3]
    knowledge = dict(initial=SPEC["initial"], matches=matches) if matches else SPEC
    context = json.dumps(dict(spec=knowledge, catalog=catalog, baseline=baseline), ensure_ascii=False)
    body = dict(model=model, messages=[dict(role="system", content=task),
                                       dict(role="user", content=context)], temperature=0)
    request = Request(base.rstrip("/") + "/chat/completions", json.dumps(body).encode(),
                      {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    try:
        with build_opener(_NoRedirect()).open(request, timeout=30) as response:
            raw = response.read(262145)
        if len(raw) > 262144:
            raise ValueError()
        content = json.loads(raw)["choices"][0]["message"]["content"]
        payload = json.loads(content)
    except (OSError, HTTPException, ValueError, KeyError, IndexError, TypeError, RecursionError):
        raise ValueError("模型请求失败或未返回约定 JSON，请检查服务配置与响应格式") from None
    cases = compile_plans(payload, source="llm")
    for case in cases:
        case["retrieved_ids"] = [hit["id"] for hit in matches]
    return cases
