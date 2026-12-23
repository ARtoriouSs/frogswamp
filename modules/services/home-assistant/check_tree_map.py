"""Fails when the Twinkly tree's effects and the balcony lights' tree table differ: every effect needs its
input_select.balcony_lights_tree_<effect> helper, a trigger in the Match the tree automation and a row on the
Light & media tab"""

import re
import sys

import yaml


class Loader(yaml.SafeLoader):
    pass


Loader.add_multi_constructor("!", lambda loader, suffix, node: None)


def slug(text):
    return re.sub(r"^_+|_+$", "", re.sub(r"[^a-z0-9]+", "_", text.lower()))


def load(path):
    with open(path) as file:
        return yaml.load(file, Loader=Loader)


config = sys.argv[1]
effects = [name for name in load(f"{config}/packages/twinkly.yaml")["input_select"]["twinkly_effect"]["options"] if name != "Off"]
wanted = {f"input_select.balcony_lights_tree_{slug(name)}" for name in effects}

helpers = {f"input_select.{key}" for key in load(f"{config}/packages/balcony_lights.yaml")["input_select"] if key.startswith("balcony_lights_tree_")}

automation = next(item for item in load(f"{config}/automations/balcony_lights.yaml") if item["id"] == "repo_balcony_lights_tree_match")
triggered = set()
for trigger in automation["triggers"]:
    ids = trigger.get("entity_id", [])
    triggered.update(ids if isinstance(ids, list) else [ids])
triggered = {entity for entity in triggered if entity.startswith("input_select.balcony_lights_tree_")}

with open(f"{config}/dashboards/main.yaml") as file:
    rows = set(re.findall(r"entity: (input_select\.balcony_lights_tree_[a-z0-9_]+)", file.read()))

problems = []
for name, found in (("helper in packages/balcony_lights.yaml", helpers), ("trigger of repo_balcony_lights_tree_match", triggered), ("row on the Light & media tab", rows)):
    for entity in sorted(wanted - found):
        problems.append(f"missing {name}: {entity}")
    for entity in sorted(found - wanted):
        problems.append(f"{name} for no tree effect: {entity}")

if problems:
    print("tree-map: the tree's effects and the balcony lights' tree table differ", file=sys.stderr)
    print("\n".join(problems), file=sys.stderr)
    sys.exit(1)
print(f"tree-map: {len(effects)} tree effects, table matches")
