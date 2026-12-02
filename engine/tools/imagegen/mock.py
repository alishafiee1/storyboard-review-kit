# -*- coding: utf-8 -*-
"""Test-only provider: records calls in memory, writes nothing. Registered only when STORYBOARD_IMAGEGEN_MOCK=1."""
from .base import Provider


class MockProvider(Provider):
    name = "mock"
    label = "آزمایشی"
    calls = []

    def start(self, root, items):
        MockProvider.calls.append(list(items))
        return {"ok": True, "state": "done", "items": list(items)}

    def status(self):
        return {"state": "done", "calls": len(MockProvider.calls), "items": [i for c in MockProvider.calls for i in c]}
