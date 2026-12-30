"""The alerts' devices, their notification rows, the child helpers and every row's own, Satellite1 light, cube, tree and balcony helpers stay in step"""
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
for alerts_of_parent, parent in (
    ((("repo_alert_device_offline", "to: unavailable"),), "device_offline"),
    ((("repo_alert_battery_low", "not_from:"), ("repo_alert_radiator_valve_battery", "not_from:")), "battery_low"),
):
    seen = set().union(*(watched(alert, end) for alert, end in alerts_of_parent))
    rows = set(children(parent))
    if seen != rows:
        errors.append(f"{parent} alerts only: {sorted(seen - rows)}, {parent} rows only: {sorted(rows - seen)}")
for parent in ("device_offline", "integration_down", "battery_low"):
    for key in children(parent):
        helper = f"notification_{parent}_{re.sub(r'[^a-z0-9]+', '_', key.lower()).strip('_')}:"
        if helper not in package:
            errors.append(f"missing input_text.{helper[:-1]}")
for parent in re.findall(r'"id": "([^"]+)"[^\n]*"level": ', catalog):
    for suffix in ["", *(f"_{re.sub(r'[^a-z0-9]+', '_', key.lower()).strip('_')}" for key in children(parent))]:
        if f"  notification_level_{parent}{suffix}:" not in package:
            errors.append(f"missing input_number.notification_level_{parent}{suffix}")
for item in re.findall(r'\{"id": "([^"]+)"', catalog):
    for helper in (f"notification_{item}:", f"notification_satellite_light_{item}:", f"notification_cube_{item}:", f"notification_tree_{item}:", f"notification_balcony_{item}:"):
        if f"  {helper}" not in package:
            errors.append(f"missing input_text.{helper[:-1]}")
if errors:
    sys.exit("\n".join(errors))
print(f"{len(children('device_offline'))} devices, {len(children('integration_down'))} integrations, {len(children('battery_low'))} batteries: ok")
