# -*- coding: utf-8 -*-
"""Cycle 019: update.py command line, premiere default path."""
import contextlib, io, os, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import update, premiere_export


def run_main(argv):
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(update, "fetch", side_effect=AssertionError("fetch")) as f, \
            mock.patch.object(update, "update") as u, mock.patch.object(update, "new_project") as n, \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = update.main(argv)
    return code, out.getvalue(), err.getvalue(), f, u, n


class UpdateCli(unittest.TestCase):
    def test_help_prints_usage_and_does_nothing(self):
        for a in ("--help", "-h"):
            code, out, err, f, u, n = run_main([a])
            self.assertEqual(code, 0)
            self.assertIn("Usage", out)
            self.assertFalse(f.called or u.called or n.called)

    def test_bad_arguments_exit_2_without_side_effects(self):
        for argv in (["--bogus"], ["x"], ["--new"], ["--new", "a", "b"], ["--help", "x"], ["--check", "x"]):
            code, out, err, f, u, n = run_main(argv)
            self.assertEqual(code, 2, argv)
            self.assertIn("Usage", err)
            self.assertFalse(f.called or u.called or n.called, argv)

    def test_dispatch(self):
        _, _, _, _, u, _ = run_main([])
        u.assert_called_once_with(check=False)
        _, _, _, _, u, _ = run_main(["--check"])
        u.assert_called_once_with(check=True)
        _, _, _, _, _, n = run_main(["--new", "F"])
        n.assert_called_once_with("F")


class PremiereDefault(unittest.TestCase):
    def test_default_out_is_premiere_folder(self):
        with mock.patch.object(premiere_export, "timeline", return_value=[]), mock.patch("os.makedirs"), \
                mock.patch("builtins.open", mock.mock_open()) as o:
            path, _ = premiere_export.build(lang="en")
        self.assertEqual(path, os.path.join(premiere_export.ROOT, "premiere", "premiere_en.xml"))


if __name__ == "__main__":
    unittest.main()
