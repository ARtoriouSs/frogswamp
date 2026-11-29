"""The offline alert's devices, the Device offline rows and the child helpers stay in step"""
import re
import sys

config = sys.argv[1]
alerts = open(f"{config}/automations/alerts.yaml").read()
catalog = open(f"{config}/custom_templates/notifications.jinja").read()
package = open(f"{config}/packages/notifications.yaml").read()

block = alerts.split("- id: repo_alert_device_offline", 1)[1].split("to: unavailable", 1)[0]
watched = set(re.findall(r"^\s+- ([a-z_]+\.[a-z0-9_]+)\s*$", block, re.M))


def children(parent):
    part = catalog.split(f'"id": "{parent}"', 1)[1].split('{"id":', 1)[0]
    return re.findall(r'"key": "([^"]+)"', part)


rows = set(children("device_offline"))
errors = []
if watched != rows:
    errors.append(f"offline alert only: {sorted(watched - rows)}, Device offline rows only: {sorted(rows - watched)}")
for parent in ("device_offline", "integration_down"):
    for key in children(parent):
        helper = f"notification_{parent}_{re.sub(r'[^a-z0-9]+', '_', key.lower()).strip('_')}:"
        if helper not in package:
            errors.append(f"missing input_text.{helper[:-1]}")
if errors:
    sys.exit("\n".join(errors))
print(f"{len(rows)} devices, {len(children('integration_down'))} integrations: ok")
