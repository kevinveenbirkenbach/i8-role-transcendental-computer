import contextlib
import io
import json

from transcendental_computer import cli

from .._case import FILES


class Steered:
    def write_settings(self):
        self.etc = self.home / "etc"
        self.etc.mkdir()
        self.file = self.etc / "settings.toml"
        text = (FILES / "settings.toml").read_text("utf-8")
        self.shipped = text.replace(
            "/var/lib/transcendental-computer", str(self.home / "state")
        )
        self.file.write_text(self.shipped, encoding="utf-8")

    def steer(self, *words):
        """
        Args:
            words: behind the command.

        Returns:
            The exit code and the answer.
        """
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = cli.main([str(self.etc), "steer", *words])
        return code, json.loads(said.getvalue())

    def good(self, *words):
        code, answer = self.steer(*words)
        self.assertEqual((code, answer["ok"]), (0, True), answer)
        return answer

    def refused(self, *words):
        """
        Args:
            words: behind the command, which must change nothing.

        Returns:
            The sentence.
        """
        before = self.file.read_bytes()
        code, answer = self.steer(*words)
        self.assertNotEqual(code, 0, words)
        self.assertEqual(answer.keys(), {"ok", "sentence"})
        self.assertFalse(answer["ok"])
        self.assertNotIn("\n", answer["sentence"])
        self.assertEqual(self.file.read_bytes(), before)
        return answer["sentence"]

    def log(self):
        path = self.home / "state/work/steering.log"
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text("utf-8").splitlines()]
