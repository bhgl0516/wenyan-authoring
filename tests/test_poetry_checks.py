#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""诗词格律、对偶、辞赋与离线训诂的轻量回归测试。

只断言本仓库工具的结构性行为和已修复的误报案例，不把工具输出当作文学评价。
运行：python tests/test_poetry_checks.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"


def run_script(name: str, *args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return subprocess.run(
        [sys.executable, str(SCRIPTS / name), *args],
        cwd=ROOT,
        env=env,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        timeout=90,
    )


class VerseChecks(unittest.TestCase):
    def test_five_character_quatrain_parses(self) -> None:
        """名篇可通过基本格式检查，且 JSON 结构稳定。"""
        p = run_script(
            "check_verse.py",
            "--text",
            "白日依山尽，黄河入海流。欲穷千里目，更上一层楼。",
            "--json",
        )
        self.assertEqual(p.returncode, 0, p.stderr)
        data = json.loads(p.stdout)
        self.assertEqual(data["form"], "五绝")
        self.assertEqual(len(data["lines"]), 4)
        self.assertEqual(data["issues"], [])
        self.assertNotIn("●", "".join(x["marks"] for x in data["per_line"]))
        self.assertTrue(all(d["押韵"] in "□◆" for d in data["rhyme"]["detail"]))

    def test_ci_huanxisha_multitone_and_rhyme(self) -> None:
        """浣溪沙名篇不应因多音字或词韵关系被报成明显失律/出韵。"""
        p = run_script(
            "check_verse.py",
            "--text",
            "一曲新词酒一杯，去年天气旧亭台。夕阳西下几时回？"
            "无可奈何花落去，似曾相识燕归来。小园香径独徘徊。",
            "--form",
            "词",
            "--tune",
            "浣溪沙",
            "--json",
        )
        self.assertEqual(p.returncode, 0, p.stderr)
        data = json.loads(p.stdout)
        self.assertIn("浣溪沙", data["form"])
        self.assertEqual(data["issues"], [])
        self.assertNotIn("●", "".join(data["per_line"]))
        for d in data["rhyme"]["detail"]:
            self.assertIn(d["押韵"], "□▣")

    def test_ci_unknown_tune_fails_cleanly(self) -> None:
        """不存在的词牌应返回非零信息，而不是伪造一个格律结果。"""
        p = run_script(
            "check_verse.py", "--text", "一二三四五，六七八九十。", "--form", "词",
            "--tune", "此词牌并不存在测试用",
        )
        self.assertNotEqual(p.returncode, 0)


class ParallelAndFu(unittest.TestCase):
    def test_parallel_famous_couplet(self) -> None:
        """杜甫名联：关键位检查有效，提示不等于失对。"""
        p = run_script(
            "check_parallel.py", "--a", "无边落木萧萧下", "--b", "不尽长江滚滚来", "--json"
        )
        self.assertEqual(p.returncode, 0, p.stderr)
        data = json.loads(p.stdout)
        self.assertEqual(len(data), 1)
        item = data[0]
        self.assertTrue(any("字数相等" in s for s in item["结论"]))
        self.assertTrue(any("关键位" in s for s in item["结论"]))
        self.assertGreater(sum(1 for d in item["逐字平仄"] if d["关键"]), 0)
        self.assertFalse(any("✗" in s for s in item["结论"]))

    def test_parallel_four_lines_does_not_guess_middle_couplet(self) -> None:
        """--all 在绝句中不应硬选中间两联。"""
        p = run_script(
            "check_parallel.py", "--text",
            "白日依山尽，黄河入海流。欲穷千里目，更上一层楼。", "--all",
        )
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("不足六句", p.stdout)

    def test_fu_lists_candidates_without_judging_rhyme(self) -> None:
        """辞赋输出应去掉 Markdown 标题，并列出全部末字与韵部候选。"""
        text = (
            "# 秋兴赋\n\n"
            "秋气肃而木落，江山寂以流清。雁南翔而云远，月东升而露明。"
            "于是登高台以望远，临曲水而怀生。\n"
        )
        with tempfile.TemporaryDirectory() as td:
            fp = Path(td) / "赋.txt"
            fp.write_text(text, encoding="utf-8")
            p = run_script("check_fu.py", "--file", str(fp), "--rhyme", "pingshui", "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        data = json.loads(p.stdout)
        self.assertEqual(data["基准"], "pingshui")
        self.assertGreaterEqual(data["段数"], 1)
        stanza = data["段"][0]
        self.assertNotIn("赋", stanza["全部末字"])
        for ch in ("落", "清", "远", "明", "生"):
            self.assertIn(ch, stanza["全部末字"])
        for ch in ("清", "明", "生"):
            self.assertIn(ch, stanza["句末字"])
        self.assertGreater(len(stanza["韵部分组"]), 0)


class OfflineResources(unittest.TestCase):
    @unittest.skipUnless(
        (ROOT / "assets" / "guhanyu" / "guhanyu.json").is_file(),
        "可选的 guhanyu 数据未安装（上游仓库未声明许可，发布版不随库分发）",
    )
    def test_lookup_local_only(self) -> None:
        """离线查询应使用本地 guhanyu，且不要求网络或汉典页面。"""
        p = run_script("lookup.py", "阿", "--sources", "guhanyu", "--no-network", "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        data = json.loads(p.stdout)
        self.assertEqual(data.get("char"), "阿")
        self.assertIn("guhanyu", data.get("sources", {}))

    def test_lookup_rejects_unknown_source(self) -> None:
        p = run_script("lookup.py", "阿", "--sources", "不存在的数据源", "--no-network")
        self.assertNotEqual(p.returncode, 0)

    @unittest.skipUnless(
        list((ROOT / "assets" / "classical" / "division").glob("*.json")),
        "可选的殆知阁分代语料未安装（上游仓库未声明许可，发布版不随库分发）",
    )
    def test_dynasty_reports_corpus_limit(self) -> None:
        """分代统计输出必须说明是本库观察，不能当始见或断代结论。"""
        p = run_script("dynasty.py", "逍遥")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("本库", p.stdout)
        self.assertTrue(("不能" in p.stdout) or ("不代表" in p.stdout) or ("并非" in p.stdout))


if __name__ == "__main__":
    unittest.main(verbosity=2)
