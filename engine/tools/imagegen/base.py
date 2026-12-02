# -*- coding: utf-8 -*-
"""Base class of an image provider. A provider turns items [{id, output_name, prompt, refs}] into pictures."""
import os, re


def env_key(name, root):
    """A key by env name: the project's .env wins over the process environment (same rule as the OpenRouter key)."""
    p = os.path.join(root, ".env")
    k = ""
    if os.path.exists(p):
        for l in open(p, encoding="utf-8"):
            m = re.match(r"\s*%s\s*=\s*(.+?)\s*$" % re.escape(name), l)
            if m:
                k = m.group(1).strip("\"'")
    return k or os.environ.get(name, "").strip()


class Provider:
    name = ""
    label = ""
    key_env = None

    def ready(self, root):
        """(bool, note in Persian). Must never launch or download anything."""
        if self.key_env and not env_key(self.key_env, root):
            return False, "کلید تنظیم نشده"
        return True, ""

    def start(self, root, items):
        raise NotImplementedError

    def status(self):
        return {"state": "idle"}
