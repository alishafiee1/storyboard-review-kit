# -*- coding: utf-8 -*-
"""Google Flow through the existing Chrome automation (flow_api)."""
from .base import Provider


class FlowProvider(Provider):
    name = "flow"
    label = "Flow"

    def cost_per_image(self):
        return 0.0

    def ready(self, root):
        import flow_launch
        if flow_launch.is_port_open():
            return True, "Chrome متصل است"
        return False, "Chrome با Flow باز نیست (از «ساخت با Flow» وصلش کن)"

    def start(self, root, items):
        import flow_api
        return flow_api.start_flow_job({"mode": "download", "only": [i["output_name"] for i in items]}, project_dir=root)

    def status(self):
        import flow_api
        return flow_api.get_flow_status()
