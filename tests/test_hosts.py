"""Host discovery regression tests (2026-12-23 four-host verification).

Codex: real CLI debug prompt-input listed the skill from
~/.codex/skills (and project .codex/.agents roots).
Gemini CLI: bundle + official docs use ~/.gemini/skills and
.gemini/skills — previously missing from discovery.
DSH: rank order verified against real host source
(project .dsh=100 < project .agents=200 < ~/.dsh=400 <
~/.agents=500, lower wins).
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import triggercheck as tc  # noqa: E402
discover_roots, scan_paths, analyze = (tc.discover_roots,
                                       tc.scan_paths, tc.analyze)


def _skill(root, name, desc):
    d = os.path.join(root, name)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "SKILL.md"), "w") as f:
        f.write(f"---\nname: {name}\ndescription: {desc}\n---\n# {name}\n")


class TestHostDiscovery(unittest.TestCase):
    def test_gemini_roots_discovered(self):
        with tempfile.TemporaryDirectory() as home, \
                tempfile.TemporaryDirectory() as cwd:
            labels = {r["label"] for r in discover_roots(home, cwd)}
            self.assertIn("gemini", labels)
            self.assertIn("project-gemini", labels)

    def test_all_host_roots_present(self):
        with tempfile.TemporaryDirectory() as home, \
                tempfile.TemporaryDirectory() as cwd:
            labels = {r["label"] for r in discover_roots(home, cwd)}
            for want in ("claude-code", "codex", "gemini", "dsh",
                         "agents", "project-claude", "project-codex",
                         "project-gemini", "project-dsh",
                         "project-agents"):
                self.assertIn(want, labels)

    def test_dsh_shadowing_winner(self):
        with tempfile.TemporaryDirectory() as home, \
                tempfile.TemporaryDirectory() as cwd:
            _skill(os.path.join(home, ".dsh/skills"), "dup",
                   "Global dup skill for shadowing rank test.")
            _skill(os.path.join(cwd, ".dsh/skills"), "dup",
                   "Project dup skill for shadowing rank test.")
            roots = [r for r in discover_roots(home, cwd) if r["exists"]]
            skills, _ = scan_paths(roots)
            result = analyze(skills)
            shadow = result["checks"]["shadowing"]
            self.assertEqual(len(shadow), 1)
            self.assertIn("project-dsh", shadow[0]["note"])
            self.assertIn("loads", shadow[0]["note"])


    def test_dsh_home_env_override(self):
        # Real host 0.3.0-rc.2 headless run: user root is
        # $DSH_HOME/skills, agents root $DSH_AGENTS_HOME/skills.
        with tempfile.TemporaryDirectory() as dsh_home, \
                tempfile.TemporaryDirectory() as agents_home, \
                tempfile.TemporaryDirectory() as cwd:
            old = {k: os.environ.get(k)
                   for k in ("DSH_HOME", "DSH_AGENTS_HOME")}
            os.environ["DSH_HOME"] = dsh_home
            os.environ["DSH_AGENTS_HOME"] = agents_home
            try:
                roots = {r["label"]: r["path"]
                         for r in discover_roots(cwd=cwd)}
                self.assertEqual(roots["dsh"],
                                 os.path.join(dsh_home, "skills"))
                self.assertEqual(roots["agents"],
                                 os.path.join(agents_home, "skills"))
                # explicit home (tests) beats the environment
                roots = {r["label"]: r["path"] for r in
                         discover_roots(home="/nonexistent-home",
                                        cwd=cwd)}
                self.assertEqual(
                    roots["dsh"],
                    os.path.join("/nonexistent-home", ".dsh/skills"))
            finally:
                for k, v in old.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v


if __name__ == "__main__":
    unittest.main()
