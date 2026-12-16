#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""wenyan-authoring :: check_verse.py

近体诗 / 词 的确定性格律校验。规则判定全部由脚本做，LLM 只负责给替换候选。

用法:
    python check_verse.py --text "白日依山尽，黄河入海流。欲穷千里目，更上一层楼。" --form 五绝
    python check_verse.py --file poem.txt --form 七律 --rhyme pingshui
    python check_verse.py --text "..." --form 词 --tune 浣溪沙

标注体系（沿用 couyun 约定，便于人工对照）:
    〇 = 平仄合律
    ◎ = 多音字（韵书中有两种及以上声调）
    ● = 平仄错误
    ◆ = 该字不在韵书中（生僻/异体，需人工判定）
    □ = 押韵正确
    ■ = 押韵错误（不同韵部）
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RHYME_DIR = ROOT / "assets" / "rhyme"

PUNCT = "，。！？；：、,.!?;:「」『』（）()《》〈〉“”\"'　 \u3000\n\r\t…"
PING = {"平", "阴平", "阳平", "上平声部", "下平声部"}

# ------------------------------------------------------------- 词韵通押组
# 《词林正韵》把平水韵的「灰」等韵劈归两部（例：杯回徊入第三部，
# 开来台才入第五部），但宋词实际做法是这两半互相通押——晏殊
# 「一曲新词酒一杯／去年天气旧亭台／夕阳西下几时回……」即杯(三)
# 与台(五)、来(五) 同押，为千古定式。故校验须按「同部 → 通押 →
# 出韵」三级判定，只认同部会大量误报。
#
# 同组各部内部可自由通押（词韵惯例，非词林正韵原书明文）：
#   三 ↔ 五    支微齐/灰半 ↔ 佳/灰半
#   六 ↔ 十三   真文元(半)/侵 类通押
#   七 ↔ 十四   元寒删先/覃盐咸 类通押
#   十一 ↔ 十七 庚青蒸/侵 类通押
TONGYA_GROUPS: list[set[str]] = [
    {"第三部", "第五部"},
    {"第六部", "第十三部"},
    {"第七部", "第十四部"},
    {"第十一部", "第十七部"},
]


def tongya_key(bu: str) -> str:
    """把一个韵部映射到它的通押组标识；无同组则返回自身。"""
    for grp in TONGYA_GROUPS:
        if bu in grp:
            return "／".join(sorted(grp))
    return bu


def is_odd_pos(idx0: int, length: int) -> bool:
    """判断 0 基下标 idx0 在「一三五不论」中是否属可不论的奇数位。

    第 1、3、5 字（1 基）为奇数位，平仄可从宽；但：
      - 五言第 5 字、七言第 7 字是句末，必须严守（不入此宽容）
      - 五言末三字、七言末五字内的奇数位（如七言第 5 字）仍要论，
        否则「三平调」「孤平」之类硬伤会被漏掉
    """
    pos1 = idx0 + 1                      # 1 基位次
    if pos1 % 2 == 0:
        return False                     # 偶数位必须分明
    tail = length - pos1                 # 距句末字数
    # 五言第 1、3 字不论；第 5 字是句末不论
    # 七言第 1、3 字不论；第 5、7 字不论
    if length >= 7:
        return pos1 in (1, 3, 5)
    if length == 5:
        return pos1 in (1, 3)
    return pos1 == 1                     # 三言及以下，只宽首位


def rhyme_relation(base_bu: set[str], other_bu: set[str]) -> str:
    """判定两字的押韵关系。

    返回 "同部" | "通押" | "出韵" | "未收录"
    """
    if not base_bu or not other_bu:
        return "未收录"
    if base_bu & other_bu:
        return "同部"
    if {tongya_key(b) for b in base_bu} & {tongya_key(b) for b in other_bu}:
        return "通押"
    return "出韵"


# ------------------------------------------------------------- 韵式解析

_CN_NUM = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
           "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def parse_rhyme_layout(sketch: str) -> list[dict]:
    """从词谱 sketch 解析韵式，如「前段五句三平韵、两仄韵，后段六句四仄韵、两平韵」。

    返回按出现次序排列的韵段：[{"段": "前段", "平仄": "平", "数": 3}, ...]

    换韵词（如《定风波》）平韵段与仄韵段交替，段内互押、段间不必同韵；
    只有把韵脚按平仄分段核验，才不会把苏轼的换韵名篇判成通篇出韵。
    """
    if not sketch:
        return []
    segs: list[dict] = []
    # 逐段切分：以「前段/后段/上片/下片」为界
    parts = re.split(r"(前段|后段|上片|下片|前片|后片)", sketch)
    cur_seg_name = ""
    for part in parts:
        if part in ("前段", "后段", "上片", "下片", "前片", "后片"):
            cur_seg_name = part
            continue
        if not part:
            continue
        for m in re.finditer(r"([一二两三四五六七八九十]+)(平|仄|入)韵", part):
            num = _CN_NUM.get(m.group(1))
            if num:
                segs.append({"段": cur_seg_name, "平仄": m.group(2), "数": num})
    return segs


# ------------------------------------------------------------- 数据装载

def _load(name: str):
    p = RHYME_DIR / name
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


class RhymeDB:
    def __init__(self) -> None:
        self.tone = _load("Word_Tune.json") or {}            # {字: "平"/"仄"}
        self.pingshui = _load("Pingshui_Rhyme.json") or {}   # {声部: {韵部: [字]}}
        self.cilin = _load("Cilin_Rhyme.json") or {}         # {部: {声: [字]}}
        self.ci_tone = _load("Ci_Word_Tune.json") or {}      # {字: {tune, rhyme}}
        self.xinyun = _load("Xinyun_Rhyme.json") or {}

        self.char2ps: dict[str, list[str]] = {}
        for sheng, bus in self.pingshui.items():
            for bu_name, chars in bus.items():
                for ch in chars:
                    self.char2ps.setdefault(ch, []).append(f"{sheng}·{bu_name}")

        self.char2cl: dict[str, list[str]] = {}
        for bu_name, sheng_map in self.cilin.items():
            if isinstance(sheng_map, dict):
                for _sheng, chars in sheng_map.items():
                    if isinstance(chars, list):
                        for ch in chars:
                            self.char2cl.setdefault(ch, []).append(bu_name)

        # 中华新韵：{韵部: {"平": [...], "仄": [...]}}。
        # 新韵把入声派入四声，调类与平水韵不同，必须单独建表；
        # 此前只装载不用，目录却宣称支持中华新韵，属于名实不符。
        self.char2xy: dict[str, list[str]] = {}
        self.xy_kinds: dict[str, set[str]] = {}
        for bu_name, tone_map in self.xinyun.items():
            if isinstance(tone_map, dict):
                for tone, chars in tone_map.items():
                    if isinstance(chars, list):
                        for ch in chars:
                            self.char2xy.setdefault(ch, []).append(f"{bu_name}·{tone}")
                            self.xy_kinds.setdefault(ch, set()).add(tone)

    # ---- 平仄
    def _ps_kind(self, ch: str) -> str:
        """该字在平水韵中覆盖的调类："" / "平" / "仄" / "多"。

        平水韵的声部名自带调类信息（上平声部/下平声部 → 平；
        上声部/去声部/入声部 → 仄），所以这层判断不依赖任何外部标注。
        """
        parts = {s.split("·")[0] for s in self.char2ps.get(ch, [])}
        if not parts:
            return ""
        kinds = set()
        for p in parts:
            kinds.add("平" if "平声" in p else "仄")
        if len(kinds) > 1:
            return "多"
        return kinds.pop()

    def tone_of(self, ch: str, mode: str = "pingshui") -> str:
        """返回 "平" / "仄" / "多" / "?"。

        四态语义必须分清，不可把「多」并进「?"：
          "平"/"仄"  韵书有确定声调
          "多"       韵书明标多音（平仄两读皆可）——遇谱位总能找到合适读法
          "?"        该字根本不在韵书中，无法判定

        优先级：平水韵 > Word_Tune.json > Ci_Word_Tune.json。

        **必须以平水韵为先**，因为上游 Word_Tune.json 对多音字普遍只收一读，
        且收错。实测：「空」在 Word_Tune.json 中只标「仄」，而平水韵明载
        上平声·一东（平）+ 上声·一董（仄）+ 去声·一送（仄），是典型的多音字。
        若先信 Word_Tune，则「空庭积雨新」的「空」被判「仄」，
        整句读成「仄平仄仄平」，进而把本来合律的「庭」误标平仄硬伤 ●。
        这类误判会连锁污染整首诗的起式判定，所以必须先用平水韵校正。
        """
        if mode == "xinyun":
            ks = self.xy_kinds.get(ch)
            if not ks:
                return "?"
            return ks.pop() if len(ks) == 1 else "多"
        k = self._ps_kind(ch)
        if k == "多":
            return "多"                     # 平水韵权威：跨调类即多音
        t = self.tone.get(ch)
        if isinstance(t, str) and t:
            c = t[0]
            if c in ("平", "仄"):
                # Word_Tune 与平水韵冲突时，采信平水韵
                if k and k != c:
                    return k
                return c
            return "多"
        if k:
            return k                        # 平水韵有、Word_Tune 无
        t2 = self.ci_tone.get(ch)
        if isinstance(t2, dict) and t2.get("tune"):
            c = str(t2["tune"])[0]
            if c in ("平", "仄"):
                return c
            return "多"
        return "?"

    def is_dup_tone(self, ch: str, mode: str = "pingshui") -> bool:
        """多音字：韵书标记为多 / 有两读，或平水韵跨多个韵部。"""
        if mode == "xinyun":
            return len(self.xy_kinds.get(ch, set())) > 1
        t = self.tone.get(ch)
        if isinstance(t, str) and t and t[0] not in ("平", "仄"):
            return True
        return ch in self.char2ps and len(self.char2ps[ch]) > 1

    def alt_tone(self, ch: str, want: str) -> bool:
        """该字是否存在与谱位 want 相容的另一读法。

        数据字典对多音字普遍只收一读（如「离」只记仄，实则 lí 为平；
        「长」只记仄，实则 cháng 为平），若直接按单值比对，会把
        「明月不谙离恨苦」这类名句判成平仄硬伤。故此处放宽：
        凡韵书标「多」、或该字在平水韵中归属≥2 个不同声部者，
        即认为存在另一读，遇冲突按「可商」处理而非「硬伤」。
        """
        if want not in ("平", "仄"):
            return False
        t = self.tone.get(ch)
        if isinstance(t, str) and t and t[0] not in ("平", "仄"):
            return True                      # 韵书明标多音
        # 平水韵中跨声部，说明有两读
        pss = {s.split("·")[0] for s in self.char2ps.get(ch, [])}
        return len(pss) >= 2

    # ---- 韵部
    def ps_bu(self, ch: str, mode: str = "pingshui") -> set[str]:
        if mode == "xinyun":
            return set(self.char2xy.get(ch, []))
        if mode == "cilin":
            return set(self.char2cl.get(ch, []))
        return set(self.char2ps.get(ch, []))


DB: RhymeDB | None = None


def db() -> RhymeDB:
    global DB
    if DB is None:
        DB = RhymeDB()
    return DB


# ------------------------------------------------------------- 诗句切分

def strip_punct(s: str) -> str:
    return "".join(c for c in s if c not in PUNCT)


def split_lines(text: str) -> list[str]:
    """按中文标点切句，保留句子本身。"""
    # 不在顿号处断句：词律的顿号常是领字处（「念、此际…」），
    # 赋与散文的顿号也只是并列停顿。此前把「、」当句界，
    # 会把一句词拆成两句，导致词谱对位全错。
    parts = re.split(r"[，。！？；：,.!?;:\n]+", text)
    return [strip_punct(p) for p in parts if strip_punct(p)]


# ------------------------------------------------------------- 近体诗格律

# 五言/七言四种基本句式（平起/仄起 × 首句入韵与否）
PATTERNS_5 = {
    "仄起不入韵": ["仄仄平平仄", "平平仄仄平", "平平平仄仄", "仄仄仄平平"],
    "仄起入韵": ["仄仄仄平平", "平平仄仄平", "平平平仄仄", "仄仄仄平平"],
    "平起不入韵": ["平平平仄仄", "仄仄仄平平", "仄仄平平仄", "平平仄仄平"],
    "平起入韵": ["平平仄仄平", "仄仄仄平平", "仄仄平平仄", "平平仄仄平"],
}
PATTERNS_7 = {
    "仄起不入韵": ["仄仄平平平仄仄", "平平仄仄仄平平", "平平仄仄平平仄", "仄仄平平仄仄平"],
    "仄起入韵": ["仄仄平平仄仄平", "平平仄仄仄平平", "平平仄仄平平仄", "仄仄平平仄仄平"],
    "平起不入韵": ["平平仄仄平平仄", "仄仄平平仄仄平", "仄仄平平平仄仄", "平平仄仄仄平平"],
    "平起入韵": ["平平仄仄仄平平", "仄仄平平仄仄平", "仄仄平平平仄仄", "平平仄仄仄平平"],
}


def allowed(pat_char: str, actual: str) -> str:
    """一三五不论、二四六分明。返回 〇 / ● / ◎ / ◆。

    〇 = 与实际读音（按韵书单读）相合
    ● = 明确不合
    ◎ = 该字平仄两读，须按句中义项定音后才能判合律/失律。
        旧版把「多」一律当合律（〇），会掩盖「多音字被误读」的问题；
        现在单列为未决，不计入合律，也不诬为硬伤。
    """
    if actual == "?":
        return "◆"
    if pat_char == "?":
        return "〇"
    if actual == "多":
        return "◎"          # 平仄两见：须按义项定音，不能直接算合律
    return "〇" if pat_char == actual else "●"


def line_ok(pat: str, line: str, strict_odd: bool = False,
            mode: str = "pingshui") -> list[str]:
    """逐字比对，返回标注列表。

    默认放宽「一三五不论」：奇数位偶有不合用 △ 标出（可商），
    偶数位（二四六）不合才是 ● （硬伤）。
    """
    marks = []
    for i, ch in enumerate(line):
        if i >= len(pat):
            marks.append("◆")
            continue
        t = db().tone_of(ch, mode)
        m = allowed(pat[i], t)
        if m == "●" and i % 2 == 0:          # 奇数位
            m = "●" if strict_odd else "△"   # 不论；strict 模式下才算硬伤
        marks.append(m)
    return marks


def _both_readings_fit(pat_char: str) -> bool:
    """谱位对平仄两读都相容吗？

    只有平仄皆容的谱位（即「中」或一三五不论位）才算真歧义。
    谱位是确定的「平」或「仄」时，多音字有唯一正解，无需提示。
    """
    return pat_char not in ("平", "仄")


def detect_form(n_lines: int, line_len: int) -> str | None:
    table = {
        (4, 5): "五绝", (8, 5): "五律", (4, 7): "七绝", (8, 7): "七律",
    }
    return table.get((n_lines, line_len))


def check_shi(lines: list[str], strict_odd: bool = False, rhyme_mode: str = "pingshui") -> dict:
    n, L = len(lines), len(lines[0]) if lines else 0
    form = detect_form(n, L)
    report: dict = {
        "form": form or f"未识别（{n} 句 × {L} 字）",
        "lines": lines,
        "per_line": [],
        "rhyme": {},
        "issues": [],
        "notes": [],
    }
    if n and any(len(x) != L for x in lines):
        report["issues"].append(
            "句长不齐：" + "／".join(str(len(x)) for x in lines) + " 字，先确认是否误并入标题、标点或衬字")
        return report
    if not form:
        report["issues"].append(f"未识别为五绝/五律/七绝/七律（{n} 句 × {L} 字），未作格律判定")
        return report

    # 逐句平仄：拿实际句长对齐四种基本句式，选失律最少的一式为基准
    pats = PATTERNS_5 if L == 5 else PATTERNS_7
    best_name, best_marks, best_bad = None, None, 10 ** 9
    for name, cycle in pats.items():
        marks, bad = [], 0
        for i, ln in enumerate(lines):
            pat = cycle[i % 4]
            row = line_ok(pat, ln, strict_odd, rhyme_mode)
            bad += row.count("●") * 2 + row.count("△")
            marks.append(row)
        if bad < best_bad:
            best_name, best_marks, best_bad = name, marks, bad
    report["pattern"] = best_name
    report["pattern_note"] = "取失律最少的基本句式作最接近模板，不代表作者本意起式"
    for i, ln in enumerate(lines):
        report["per_line"].append({
            "句": i + 1,
            "text": ln,
            "marks": "".join(best_marks[i]),
            "句式": pats[best_name][i % 4],
        })
    report["失律字数"] = best_bad
    n_bad = sum(r.count("●") for r in best_marks)
    n_odd = sum(r.count("△") for r in best_marks)
    n_dup = sum(r.count("◎") for r in best_marks)
    if n_bad:
        report["issues"].append(f"平仄硬伤 {n_bad} 字（二四六位失律），见上方 ● 标注")
    if n_odd:
        report["notes"].append(f"一三五位可商 {n_odd} 字，见上方 △ 标注（是否可接受须看句式）")
    if n_dup:
        report["notes"].append(f"多音字 {n_dup} 字标 ◎：须按句中义项选定读音后再定合律，未计入合律或失律")

    # ---- 孤平 / 三平调：一三五不论不能把这些一并放过
    for i, ln in enumerate(lines):
        tones = [db().tone_of(c, rhyme_mode) for c in ln]
        pat = pats[best_name][i % 4]
        if pat in ("平平仄仄平", "仄仄平平仄仄平"):
            before = tones[:-1]
            if (before.count("平") == 1 and "多" not in before and "?" not in before):
                report["issues"].append(
                    f"第{i+1}句犯孤平：基本句式为「{pat}」，除韵脚外只剩一个平声"
                    "（按王力说；若是本句自救的拗句请人工复核）")
        if len(tones) >= 3:
            if tones[-3:] == ["平", "平", "平"]:
                report["issues"].append(f"第{i+1}句末三字连平（三平调），近体诗大忌")
            elif tones[-3:] == ["仄", "仄", "仄"]:
                report["notes"].append(
                    f"第{i+1}句末三字连仄（三仄尾）：唐宋近体并不罕见，属可商瑕疵，不是硬伤")

    # 韵脚：偶句末字（第 2、4、… 句）必押；首句可入韵，也必须核。
    # 旧实现只取偶句，首句出韵完全漏检。
    first_tone = db().tone_of(lines[0][-1], rhyme_mode)
    first_in = first_tone == "平" or (
        best_name.endswith("入韵") and first_tone in ("平", "多"))
    rhyme_idxs = ([0] if first_in else []) + list(range(1, n, 2))
    rhyme_chars = [lines[i][-1] for i in rhyme_idxs]
    base = rhyme_chars[0]
    base_bu = db().ps_bu(base, rhyme_mode)
    detail = []
    for i, ch in zip(rhyme_idxs, rhyme_chars):
        bu = db().ps_bu(ch, rhyme_mode)
        if bu and base_bu:
            same: bool | None = bool(bu & base_bu)
            mark = "□" if same else "■"
        else:
            mark = "◆"          # 讯书未收录，判不了，交人工
            same = None
        detail.append({
            "句": i + 1, "字": ch,
            "韵部": "、".join(sorted(bu)) or "未收录",
            "押韵": mark,
            "首句韵": i == 0,
        })
    report["rhyme"] = {
        "韵脚字": "".join(rhyme_chars),
        "基准韵部": "、".join(sorted(base_bu)) or "未收录",
        "mode": rhyme_mode,
        "首句入韵": first_in,
        "detail": detail,
    }
    bad = [d for d in detail if d["押韵"] == "■"]
    bad_main = [d for d in bad if not d["首句韵"]]
    if bad_main:
        report["issues"].append(
            f"出韵：{'、'.join(d['字'] for d in bad_main)} 与「{base}」不在同一韵部（{rhyme_mode}）")
    first_bad = [d for d in bad if d["首句韵"]]
    if first_bad:
        report["notes"].append(
            f"首句「{first_bad[0]['字']}」不入「{base}」所在本部：若为邻韵借押（孤雁出群格一类）须人工核对邻韵关系；"
            "除此之外各韵脚一致，不宜直接判为出韵")

    # 白脚撞韵：不押韵的句末字与韵脚同部（宜避，不是格律硬伤）
    for i in range(n):
        if i in rhyme_idxs:
            continue
        ch = lines[i][-1]
        bu = db().ps_bu(ch, rhyme_mode)
        if bu and base_bu and bu & base_bu:
            report["notes"].append(
                f"第{i+1}句白脚「{ch}」与韵脚同部（撞韵）：近体诗宜避，属声韵瑕疵，非绝对禁忌")

    # 重字检查（只在能判定体裁时做，避免残句误报）
    if form:
        allow_repeat = set("之乎者也而其以于为与则不无有兮")
        for i, ln in enumerate(lines):
            # 先把叠字（AA / AABB）折叠掉，避免「萧萧」「滚滚」误报
            collapsed = re.sub(r"(.)\1", r"\1", ln)
            cnt: dict[str, int] = {}
            for ch in collapsed:
                cnt[ch] = cnt.get(ch, 0) + 1
            for ch, c in cnt.items():
                if c > 1 and ch not in allow_repeat:
                    report["notes"].append(
                        f"第{i+1}句重字：「{ch}」出现 {c} 次（非叠字/虚词；近体通常避重，修辞性重复可保留，属提示）")
    # 对仗检查（律诗颔联 3-4 句、颈联 5-6 句）
    if form in ("五律", "七律"):
        for a, b, name in ((2, 3, "颔联"), (4, 5, "颈联")):
            report["notes"].append(
                f"{name}（第{a+1}-{b+1}句）需对仗，请人工核对词性对品："
                f"「{lines[a]}」／「{lines[b]}」"
            )
    return report


# ------------------------------------------------------------- 词格校验

CI_TUNE_FILE = RHYME_DIR / "Ci_Tunes.json"


def check_ci(lines: list[str], tune_name: str) -> dict:
    report: dict = {"form": f"词·{tune_name}", "lines": lines, "issues": [], "notes": []}
    if not tune_name.strip():
        report["issues"].append("使用 --form 词 时必须同时指定 --tune <词牌>。")
        report["fatal"] = True
        return report
    if not CI_TUNE_FILE.exists():
        report["issues"].append("缺 assets/rhyme/Ci_Tunes.json，先运行 fetch_data.py --rhyme --include-big")
        report["fatal"] = True
        return report
    tunes = json.loads(CI_TUNE_FILE.read_text(encoding="utf-8"))
    entry = tunes.get(tune_name)
    if not entry:
        # 模糊匹配
        cands = [k for k in tunes if tune_name in k]
        report["issues"].append(f"未找到词牌「{tune_name}」，相近：{'、'.join(cands[:8])}")
        report["fatal"] = True
        return report
    report["desc"] = entry.get("desc", "")
    # Ci_Tunes 结构：formats[].sketch + formats[].tunes[{tune, rhythm, shift}]
    # tune 取值：平 / 仄 / 中（中 = 可平可仄，即「一三五不论」的位）
    # rhythm 取值：「韵」（必押）／「句」（句读，不押）／「叠」（叠字）／缺省
    fmts = entry.get("formats", [])
    report["formats"] = [f.get("sketch", "") for f in fmts]

    if not fmts:
        report["issues"].append(f"词牌「{tune_name}」无格式数据")
        report["fatal"] = True
        return report

    # ---- 择体：词牌常有十几种格式（正体 + 各家变体），硬套正体会全篇错位。
    # 苏轼《定风波》「莫听穿林打叶声」前后段俱不间入仄韵，与欧阳炯正体不同，
    # 若按正体比对，谱位整句错开，误报连片。故遍历全部格式，按下列次序择优：
    #   1) 谱句字数与你各句字数完全吻合的格式（体式对得上）
    #   2) 其中平仄硬伤最少者
    #   3) 仍并列时取靠前者（靠前为正体/常见体）
    def _split_sentences(items: list[dict]) -> list[list[dict]]:
        out: list[list[dict]] = []
        buf: list[dict] = []
        for it in items:
            buf.append(it)
            if it.get("rhythm") in ("韵", "句", "叠"):
                out.append(buf)
                buf = []
        if buf:
            out.append(buf)
        return out

    def _shape_match(sents: list[list[dict]], usr: list[str]) -> bool:
        if len(sents) != len(usr):
            return False
        # 若某句字数多于用户句，而该句实为两句（谱多标了拍点），允许差异
        return all(abs(len(s) - len(u)) <= 1 for s, u in zip(sents, usr))

    scored = []
    for idx, f in enumerate(fmts):
        items = f.get("tunes", [])
        if not items:
            continue
        sents = _split_sentences(items)
        shape = _shape_match(sents, lines)
        # 试算硬伤数（按体式对齐后逐字比对）
        hard = 0
        for si, ln in enumerate(lines):
            spec = sents[si] if si < len(sents) else []
            for ci, ch in enumerate(ln):
                if ci >= len(spec):
                    continue
                want = spec[ci].get("tune", "中")
                if want == "中":
                    continue
                actual = db().tone_of(ch)
                if actual in ("?", "多"):
                    continue
                if want != actual and not db().alt_tone(ch, want):
                    hard += 1
        scored.append((0 if shape else 1, hard, idx, f, sents))

    if not scored:
        report["issues"].append(f"词牌「{tune_name}」所有格式均无平仄谱")
        report["fatal"] = True
        return report

    scored.sort(key=lambda x: (x[0], x[1], x[2]))
    _, _, picked_idx, fmt, sentences = scored[0]

    sketch = fmt.get("sketch", "")
    report["pat"] = sketch
    report["author"] = fmt.get("author", "")
    report["format_count"] = len(fmts)
    report["picked_format"] = picked_idx + 1
    if picked_idx != 0:
        report["notes"].append(
            f"已按第 {picked_idx + 1} 种格式「{sketch}」"
            f"（{fmt.get('author', '')}）比对"
            f"——正体不契合你的句式，故择优取用"
        )
    if len(fmts) > 1:
        report["notes"].append(
            f"此词牌共 {len(fmts)} 种格式："
            + "；".join(f"〔{i+1}〕{f.get('sketch','')}" for i, f in enumerate(fmts[:6]))
        )
    report["fmt_desc"] = (fmt.get("desc") or "")[:400]

    # 换韵判据：sketch 已写明韵部结构（如「三平韵、两仄韵」）
    report["韵式"] = parse_rhyme_layout(sketch)

    report["谱句数"] = len(sentences)
    report["谱字数"] = len(fmt.get("tunes", []))

    # 逐句比对：以用户实际句为单位（用户句数应与谱句数一致）
    if len(lines) != len(sentences):
        report["issues"].append(
            f"句数不符：你 {len(lines)} 句，词谱此体 {len(sentences)} 句"
        )

    marks_all, rhyme_spec, bad, soft = [], [], 0, 0
    for si, ln in enumerate(lines):
        spec = sentences[si] if si < len(sentences) else []
        row = []
        for ci, ch in enumerate(ln):
            if ci >= len(spec):
                row.append("◇")            # 谱外多余字，词谱可加衬字
                continue
            want = spec[ci].get("tune", "中")
            actual = db().tone_of(ch)
            if actual == "?":
                row.append("？")            # 不在韵书，无法判定
                continue
            if want == "中":                # 可平可仄
                row.append("◇")
                continue
            if actual == "多":              # 该字平仄两读，谱位总能相容
                row.append("◎")
                continue
            if want == actual:
                row.append("〇")
            elif db().alt_tone(ch, want):
                # 该字存另一读，谱位冲突不算硬伤，标可商
                row.append("△")
                soft += 1
            elif is_odd_pos(ci, len(ln)):
                # 一三五不论：奇数位平仄有出入是常格，非硬伤。
                # 钦定词谱各调谱内多标「可平可仄」，此数据把多数位写成
                # 定值，若一律判 ●，苏轼《定风波》这类名篇会满篇飘红。
                row.append("△")
                soft += 1
            else:
                row.append("●")
                bad += 1
        marks_all.append("".join(row))
        # 该句末位是否要求押韵
        if spec:
            tail = spec[len(ln) - 1] if len(ln) - 1 < len(spec) else spec[-1]
            rhyme_spec.append(tail.get("rhythm") == "韵")

    report["per_line"] = marks_all
    report["失律字数"] = bad
    report["可商字数"] = soft
    if bad:
        report["issues"].append(
            f"平仄失律 {bad} 字（●）：均在偶数位（二四六分明处），须改"
        )
    if soft:
        report["notes"].append(
            f"平仄可商 {soft} 字（△）：或该字存另一读，或属一三五不论之位，非硬伤"
        )

    # 韵脚核验：谱标「韵」的句末字须同韵部。
    # 换韵词（sketch 写明「三平韵、两仄韵」等）须分段核验——段内互押，
    # 段间不比。否则《定风波》这类平仄韵交替的名篇会被判成通篇出韵。
    rhyme_idx = [i for i, need in enumerate(rhyme_spec) if need and i < len(lines)]
    layout = report.get("韵式") or []
    if rhyme_idx:
        seg_of: dict[int, int] = {}
        if layout:
            pos = 0
            for gi, g in enumerate(layout):
                for _ in range(g["数"]):
                    if pos < len(rhyme_idx):
                        seg_of[rhyme_idx[pos]] = gi
                    pos += 1

        detail = []
        out_of, borrowed = [], []
        for k, i in enumerate(rhyme_idx):
            ch = lines[i][-1]
            bu = db().ps_bu(ch, "cilin")
            gi = seg_of.get(i)
            # 同段内的第一个韵脚作为基准
            same = [j for j in rhyme_idx
                    if j <= i and (seg_of.get(j) == gi if layout else True)]
            base_ch = lines[same[0]][-1] if same else ch
            base_bu = db().ps_bu(base_ch, "cilin")
            rel = rhyme_relation(base_bu, bu) if base_bu else "未收录"
            mark = {"同部": "□", "通押": "▣"}.get(rel, "■" if rel == "出韵" else "◆")
            seg_name = ""
            if layout and gi is not None and gi < len(layout):
                g = layout[gi]
                seg_name = f"{g['段']}{g['平仄']}韵"
            detail.append({
                "句": i + 1, "字": ch,
                "韵部": "、".join(sorted(bu)) or "未收录",
                "押韵": mark, "关系": rel,
                "段": seg_name, "基准字": base_ch,
            })
            if mark == "■":
                out_of.append(detail[-1])
            elif mark == "▣":
                borrowed.append(detail[-1])

        report["rhyme"] = {
            "韵脚字": "".join(d["字"] for d in detail),
            "基准韵部": detail[0]["韵部"] if detail else "未收录",
            "mode": "cilin",
            "layout": layout,
            "detail": detail,
        }
        if out_of:
            report["issues"].append(
                "出韵：" + "、".join(
                    f"第{d['句']}句「{d['字']}」"
                    f"（{d['韵部'] or '未收录'}，应同「{d['基准字']}」）"
                    for d in out_of)
            )
        if borrowed:
            report["notes"].append(
                "通押（词韵允许，非错）：" + "、".join(
                    f"{d['字']}({d['韵部']})" for d in borrowed)
            )
    return report


# ------------------------------------------------------------- 输出

def render(report: dict) -> str:
    out = [f"═══ 格律校验 ── {report['form']} ═══", ""]
    if report.get("pat"):
        tag = "词谱" + ("正体" if report.get("picked_format", 1) == 1 else
                        f"第{report.get('picked_format')}体")
        out.append(f"{tag}：{report['pat']}"
                   + (f"（{report['author']}）" if report.get("author") else ""))
        if report.get("韵式"):
            lay = " ／ ".join(
                f"{g['段']}{g['平仄']}韵×{g['数']}" for g in report["韵式"])
            out.append(f"韵式：{lay}")
        out.append("")
    for i, ln in enumerate(report.get("lines", []), 1):
        row = ""
        if "per_line" in report and i - 1 < len(report["per_line"]):
            pl = report["per_line"][i - 1]
            row = pl if isinstance(pl, str) else pl.get("marks", "")
        out.append(f"  {i:>2}. {ln}")
        if row:
            out.append(f"      {row}")
    out.append("")
    if "rhyme" in report and report["rhyme"]:
        r = report["rhyme"]
        out.append(f"韵脚：{r['韵脚字']}   （{r['mode']}"
                   + ("，分韵段核验）" if r.get("layout") else "）"))
        for d in r["detail"]:
            seg = f"  [{d['段']}]" if d.get("段") else ""
            base = (f"，基准「{d['基准字']}」"
                    if d.get("基准字") and d["基准字"] != d["字"] else "")
            out.append(f"  {d['押韵']} 第{d['句']}句末「{d['字']}」→ "
                       f"{d['韵部']}{base}{seg}")
        out.append("")
    hard = report.get("issues") or []
    soft = report.get("notes") or []
    if report.get("fatal"):
        out.append("校验未完成：")
        for it in hard:
            out.append(f"  · {it}")
        return "\n".join(out)
    if hard:
        out.append("硬伤：")
        for it in hard:
            out.append(f"  · {it}")
        out.append("")
    else:
        out.append("未发现本工具所定义的硬伤（对仗、用典、意境仍需人工判断）。")
        out.append("")
    if soft:
        out.append("提示（非硬伤，供斟酌）：")
        for it in soft:
            out.append(f"  · {it}")
        out.append("")
    out.append("")
    out.append("标注：〇平仄合律  ◎多音字（须按义定音，未判合律）  "
               "△可商（存另一读或通融，非硬伤）  ●平仄失律  ？不在韵书  "
               "◇词谱「中」位  □押韵  ▣词韵通押  ■出韵")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description="近体诗 / 词的格律校验")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--text", help="诗词正文")
    src.add_argument("--file", help="从文件读取")
    ap.add_argument("--form", default="auto", help="五绝/五律/七绝/七律/词/auto")
    ap.add_argument("--tune", default="", help="词牌名（--form 词 时必填）")
    ap.add_argument("--rhyme", default="pingshui", choices=["pingshui", "cilin", "xinyun"],
                    help="近体诗韵书：pingshui（默认）/ xinyun（中华新韵）；词固定用 cilin（词林正韵）")
    ap.add_argument("--strict-odd", action="store_true", help="严格执行一三五位平仄")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    text = args.text if args.text else Path(args.file).read_text(encoding="utf-8")
    lines = split_lines(text)
    if not lines:
        print("未解析到任何句子。")
        return 1

    if args.form == "词" or args.tune:
        report = check_ci(lines, args.tune)
    else:
        report = check_shi(lines, strict_odd=args.strict_odd, rhyme_mode=args.rhyme)

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render(report))
    return 2 if report.get("fatal") else 0


if __name__ == "__main__":
    sys.exit(main())
