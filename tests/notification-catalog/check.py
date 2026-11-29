"""The alerts' devices, their notification rows and the child helpers stay in step"""
import re
import sys

config = sys.argv[1]
alerts = open(f"{config}/automations/alerts.yaml").read()
catalog = open(f"{config}/custom_templates/notifications.jinja").read()
package = open(f"{config}/packages/notifications.yaml").read()


def watched(alert, end):
    block = alerts.split(f"- id: {alert}", 1)[1].split(end, 1)[0]
    return set(re.findall(r"^\s+- ([a-z_]+\.[a-z0-9_]+)\s*$", block, re.M))


def children(parent):
    part = catalog.split(f'"id": "{parent}"', 1)[1].split('{"id":', 1)[0]
    return re.findall(r'"key": "([^"]+)"', part)


errors = []
for alert, end, parent in (
    ("repo_alert_device_offline", "to: unavailable", "device_offline"),
    ("repo_alert_radiator_valve_battery", "not_from:", "radiator_valve_battery"),
    ("repo_alert_battery_low", "not_from:", "battery_low"),
):
    seen, rows = watched(alert, end), set(children(parent))
    if seen != rows:
        errors.append(f"{alert} only: {sorted(seen - rows)}, {parent} rows only: {sorted(rows - seen)}")
for parent in ("device_offline", "integration_down", "radiator_valve_battery", "battery_low"):
    for key in children(parent):
        helper = f"notification_{parent}_{re.sub(r'[^a-z0-9]+', '_', key.lower()).strip('_')}:"
        if helper not in package:
            errors.append(f"missing input_text.{helper[:-1]}")
if errors:
    sys.exit("\n".join(errors))
print(f"{len(children('device_offline'))} devices, {len(children('integration_down'))} integrations, {len(children('battery_low'))} batteries: ok")
