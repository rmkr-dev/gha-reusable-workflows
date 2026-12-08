import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def find_awk() -> str:
    found = shutil.which("awk")
    if found:
        return found
    git_awk = pathlib.Path(r"E:\Program Files\Git\usr\bin\awk.exe")
    if git_awk.is_file():
        return str(git_awk)
    raise FileNotFoundError("awk executable not found")


class WorkflowContractTests(unittest.TestCase):
    def test_setup_python_project_detects_dev_extra_without_cross_section_leak(self) -> None:
        action_text = (ROOT / ".github" / "actions" / "setup-python-project" / "action.yml").read_text(
            encoding="utf-8"
        )
        match = re.search(r"if python - <<'PY'\n(.*?)\n\s*PY\b", action_text, re.DOTALL)
        self.assertIsNotNone(match, "Could not locate python heredoc snippet in setup-python-project/action.yml")
        snippet = textwrap.dedent(match.group(1))

        cases = [
            (
                '[project]\nname = "demo"\ndescription = "UTF-8 — em-dash"\n\n'
                '[project.optional-dependencies]\ndev = ["pytest"]\n',
                0,
            ),
            (
                '[project]\nname = "demo"\n\n[project.optional-dependencies]\ndocs = ["mkdocs"]\n\n'
                '[tool.custom]\ndev = true\n',
                1,
            ),
            ('[project]\nname = "demo"\n', 1),
        ]
        for toml_body, expected_rc in cases:
            with tempfile.TemporaryDirectory() as tmp:
                (pathlib.Path(tmp) / "pyproject.toml").write_text(toml_body, encoding="utf-8")
                proc = subprocess.run(
                    [sys.executable, "-c", snippet],
                    cwd=tmp,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(
                    proc.returncode,
                    expected_rc,
                    msg=f"Unexpected rc={proc.returncode} stderr={proc.stderr!r} for:\n{toml_body}",
                )

    def test_release_tag_awk_uses_literal_version_prefix(self) -> None:
        wf_text = (ROOT / ".github" / "workflows" / "release-tag.yml").read_text(encoding="utf-8")
        match = re.search(r'awk -v target="## \[\$\{VERSION\}\]" \'\n(.*?)\n\s*\' "\$\{CHANGELOG_PATH\}"', wf_text, re.DOTALL)
        self.assertIsNotNone(match, "Could not locate CHANGELOG awk script in release-tag.yml")
        awk_script = match.group(1)
        awk_bin = find_awk()

        changelog = (
            "## [Unreleased]\n\n- Pending\n\n"
            "## [0a5b2] - 2026-01-01\n\n- Wrong regex wildcard match\n\n"
            "## [0.5.2-rc.1] - 2026-09-13\n\n- RC note\n\n"
            "## [0.5.2] - 2026-09-14\n\n- Exact release note\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            cl_path = pathlib.Path(tmp) / "CHANGELOG.md"
            cl_path.write_text(changelog, encoding="utf-8")

            res = subprocess.run(
                [awk_bin, "-v", "target=## [0.5.2]", awk_script, str(cl_path)],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("- Exact release note", res.stdout)
            self.assertNotIn("Wrong regex wildcard match", res.stdout)
            self.assertNotIn("RC note", res.stdout)

            res_rc = subprocess.run(
                [awk_bin, "-v", "target=## [0.5.2-rc.1]", awk_script, str(cl_path)],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("- RC note", res_rc.stdout)
            self.assertNotIn("- Exact release note", res_rc.stdout)

    def test_codeql_skips_autobuild_when_build_mode_none(self) -> None:
        codeql_text = (ROOT / ".github" / "workflows" / "codeql.yml").read_text(encoding="utf-8")
        self.assertRegex(
            codeql_text,
            r"- name: Autobuild\s+if: inputs\.build-mode != 'none'\s+uses: github/codeql-action/autobuild@v4",
        )


if __name__ == "__main__":
    unittest.main()
