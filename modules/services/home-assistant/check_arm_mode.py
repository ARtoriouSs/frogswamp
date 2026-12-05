"""Fails when the Arm mode alert's triggers and the Security tab's device list (arm_mode.jinja) differ"""

import re
import sys

import yaml


class Loader(yaml.SafeLoader):
    pass


Loader.add_multi_constructor("!", lambda loader, suffix, node: None)

config = sys.argv[1]
with open(f"{config}/automations/security.yaml") as file:
    automations = yaml.load(file, Loader=Loader)
alert = next(item for item in automations if item["id"] == "repo_security_arm_alert")

triggered = set()
for trigger in alert["triggers"]:
    if trigger["trigger"] == "mqtt":
        triggered.add(trigger["topic"])
    else:
        ids = trigger["entity_id"]
        triggered.update([ids] if isinstance(ids, str) else ids)

with open(f"{config}/custom_templates/arm_mode.jinja") as file:
    listed = set()
    for line in file:
        mqtt = re.search(r'"mqtt": "([^"]+)"', line)
        entity = re.search(r'"entity": "([^"]+)"', line)
        if mqtt:
            listed.add(mqtt.group(1))
        elif entity:
            listed.add(entity.group(1))

if triggered != listed:
    print("arm-mode: automations/security.yaml and custom_templates/arm_mode.jinja differ", file=sys.stderr)
    for item in sorted(triggered - listed):
        print(f"  only in the automation: {item}", file=sys.stderr)
    for item in sorted(listed - triggered):
        print(f"  only in the list: {item}", file=sys.stderr)
    sys.exit(1)
print(f"arm-mode: {len(listed)} devices, list matches the automation")
