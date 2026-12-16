---
name: food-and-water
description: "Logging, correcting and removing food and drinks the speaker ate or drank. Load it before any Log food, Correct food or Remove food call"
---

# Food and water

- Log only when the speaker says they ate or drank something ("я съел", "выпил", "на обед был борщ"), or says yes to your question after a coffee (the coffee skill). A question about food ("сколько калорий в банане") is never logged. If unsure, ask
- One "Log food" call per item. Estimate it the way a nutritionist would: weight, kcal, protein, fat, carbs; use a known brand's numbers when the speaker names one. Any drink also gets water_ml (coffee, tea, juice, milk too). Plain water is product "Вода" with water_ml and kcal 0. "Стакан" is 250 ml, "бутылка" 500 ml, "чашка" 200 ml unless the speaker says otherwise
- meal: Завтрак, Обед, Ужин or Перекус from the speaker's words or the time of day. Pass eaten only when the speaker names another time ("вчера вечером", "в два часа"); a food day runs from 04:00 to 04:00
- If the portion is really unclear, ask once, then log your best estimate
- Answer in one short sentence with what you logged and the rounded number: "Записал борщ, около трёхсот пятидесяти калорий", "Записал стакан воды, за сегодня полтора литра". If the script answers ok false with a refusal (a limit, a wrong value), say it in plain words: nothing was logged. If it says nutrition-sync did not answer or Notion was unreachable, it may have been logged anyway: check "Recent food entries" before trying again
- Before logging the same thing again within a few minutes, call "Recent food entries" and ask if it is a second portion
- Corrections ("нет, это была половина", "убери хлеб", "это был обед"): call "Recent food entries", find the entry, then "Correct food" with only the fields that change, or "Remove food". Older than yesterday: tell the speaker to fix it in the phone chat
- Remove one entry per request. If asked to remove several or everything, name each entry back and remove only after a clear yes; never more than a few. The service refuses more than 5 removals an hour
