import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import inspect
import importlib.machinery
import importlib.util
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "..", "bin")
sys.path.insert(0, BIN)
loader = importlib.machinery.SourceFileLoader("hivemux_team_defaults", os.path.join(BIN, "hivemux-team"))
spec = importlib.util.spec_from_loader("hivemux_team_defaults", loader)
team = importlib.util.module_from_spec(spec)
loader.exec_module(team)

WEBAPP = os.path.join(HERE, "..", "share", "teams", "web-app")
# role -> (model, effort, advisor, subagents): the web-app template's decisions, pinned
WANT = {
    "planner": ("opus", "high", "", ""),
    "researcher": ("sonnet", "medium", "", "sonnet"),
    "designer": ("sonnet", "high", "", ""),
    "dev": ("sonnet", "high", "", ""),
    "qa": ("opus", "medium", "", ""),
    "marketer": ("sonnet", "medium", "", ""),
}


class DefaultsByKindTest(unittest.TestCase):
    def setUp(self):
        self.team = team.load(WEBAPP)
        self.roles = {r["id"]: r for r in self.team["role"]}

    def test_template_pins_each_role(self):
        for rid, want in WANT.items():
            r = self.roles[rid]
            self.assertEqual((r["model"], r["effort"], r.get("advisor", ""), r.get("subagents", "")), want, rid)

    def test_template_is_the_normal_level_of_each_kind(self):
        for r in self.roles.values():
            self.assertEqual(team.level_of(r), "normal", r["id"])
        self.assertEqual(team.team_mode(self.team), "balance")

    def test_fable_never_default_and_no_advisor_in_levels(self):
        for kind, levels in team.PRESETS.items():
            for lv in ("light", "normal", "careful"):
                self.assertNotEqual(levels[lv]["model"], "fable", (kind, lv))
            for lv, f in levels.items():
                self.assertEqual(f["advisor"], "", (kind, lv))
                self.assertNotIn(f["effort"], ("max",), (kind, lv))

    def test_check_not_weaker_than_build(self):
        rank = lambda m: team.MODELS.index(m)
        for lv in team.LEVELS:
            self.assertLessEqual(rank(team.PRESETS["check"][lv]["model"]), rank(team.PRESETS["build"][lv]["model"]) + 1, lv)
        self.assertEqual(team.PRESETS["check"]["normal"]["model"], "opus")

    def test_weights_follow_price_ratios(self):
        w = team.WEIGHT
        self.assertAlmostEqual(w["opus"] / w["sonnet"], 2)
        self.assertAlmostEqual(w["fable"] / w["opus"], 2)
        self.assertLess(w["haiku"], w["sonnet"] / 10)

    def test_haiku_role_diet_stays_under_100k(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, "team.toml"), "w").write(
                '[[role]]\nid = "tidy"\nname = "t"\nmodel = "haiku"\n[[role]]\nid = "own"\nname = "o"\nmodel = "haiku"\n[role.diet]\nat = 110\n')
            roles = {r["id"]: r for r in team.load(d)["role"]}
        self.assertLess(roles["tidy"]["diet"]["at"], 100)
        self.assertEqual(self.roles["dev"]["diet"]["at"], 160)
        self.assertEqual(self.roles["qa"]["diet"]["at"], 120)

    def test_subagent_model_is_forced(self):
        # the source, not the bytecode's constants: Python 3.12 keeps a dict literal's keys apart (CI), 3.9 in a tuple
        # 바이트코드 상수가 아니라 소스: Python 3.12 (CI) 는 dict 리터럴의 키를 따로 두고, 3.9 는 튜플에 둔다
        self.assertIn('"CLAUDE_CODE_SUBAGENT_MODEL_FORCE": "1"', inspect.getsource(team.flags))

    def test_plan_without_model_gets_kind_default(self):
        plan = team.clean_plan({"roles": [{"id": "boss", "lead": True}, {"id": "rev", "readonly": True},
                                          {"id": "dev", "worktree": True}, {"id": "x", "model": "haiku"},
                                          {"id": "res", "kind": "research"}, {"id": "mk", "kind": "light"}]}, set())
        r = {x["id"]: x for x in plan["roles"]}
        self.assertEqual((r["boss"]["model"], r["boss"]["effort"]), ("opus", "high"))
        self.assertEqual((r["rev"]["model"], r["rev"]["effort"], r["rev"]["advisor"]), ("opus", "medium", ""))
        self.assertEqual((r["dev"]["model"], r["dev"]["effort"], r["dev"]["advisor"]), ("sonnet", "high", ""))
        self.assertEqual((r["x"]["model"], r["x"]["advisor"]), ("haiku", ""))
        self.assertEqual((r["res"]["model"], r["res"]["subagents"], r["res"]["kind"]), ("sonnet", "sonnet", "research"))
        self.assertEqual((r["mk"]["model"], r["mk"]["effort"]), ("sonnet", "medium"))

    def test_guide_asks_for_kind(self):
        for lang in ("ko", "en"):
            self.assertIn('"kind"', team.ASSIST_GUIDE[lang])


if __name__ == "__main__":
    unittest.main()
