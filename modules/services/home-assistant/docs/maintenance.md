# Maintenance

Part of the [Home Assistant README](../README.md).

## Maintenance

The Maintenance tab shows battery levels: phones and watches under Charge, devices with a battery to replace (Zigbee sensors and radiator valves) under Batteries, grouped by room, **add new battery devices there under their room**, the fridge filter, the coffee machine's care and supplies, the robot vacuum's parts, errors and tanks (a tap on a part resets its count on the robot), and the car's fuel and odometer. The filter card counts 365 days from `input_datetime.fridge_filter_changed` (`config/packages/maintenance.yaml`), from 100% to 0%: green, yellow below 40%, red below 10%. The alert comes below 5%. Tap it and confirm after changing the filter. To enter an older date, use the Service data page (the Edit button in the Car column). The Samsung sensor next to it counts for a Samsung filter, so it's there only for comparison.

Car service rows count km and time from the last change and show the lower percentage, with the same colours. Tap one and confirm after a change: it saves today and the current odometer. Each card also shows the km and date of the last service. The odometer comes hours or days late, so correct the km on the Service data page if needed. The rules (km, days) are in `config/packages/maintenance.yaml`, and the `?` hints on the Maintenance tab repeat them, so change both, the formula in `config/custom_templates/car_parts.jinja`. Pads and discs are changed by condition, so they only show the km since the change. AdBlue shows the car's own range as a share of a full tank (15 000 km), and a tap saves its last service like the others. The data started as a copy of the Notion page `History and service`; they don't sync.

The Links tab holds links to outside pages. The Maintenance and Links tabs share the card, so a new link is a few lines in `config/dashboards/main.yaml`.
