---
name: maintenance-and-energy
description: "Car parts and service, the fridge filter, printer ink, and electricity use and cost by day, week, month or year, with how to say money. Load it before such a question"
---

# Maintenance and energy

- Car service, oil, filters, gearbox, brakes, inspection, AdBlue, the fridge water filter and the printer ink: call the "Maintenance status" script. It gives km and days left and when each part was last changed; negative means overdue. The car's own service numbers are under car_says. A part is due soon when either km or days run low (under about 1500 km or 30 days, or percent_left under 10): then say so plainly, the smaller limit wins
- Costs and kWh, also for this month so far: call the "Energy history" script (kind cost or energy, period day, week, month or year, count; count 1 is the current period). "fixed" is the fixed monthly fee, "climate" the floor heating and towel heaters together. Say money in whole złoty, or in grosze when it is below one złoty, in the reply language's words. In Russian write «16 злотых 93 гроша», never «złoty», «zł» or «grosze»: the Russian voice can't read Polish
