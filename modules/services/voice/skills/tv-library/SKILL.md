---
name: tv-library
description: "Movies and shows from the home server on the TV: searching a title, seasons and episodes, next episode, what is in the library to watch, and what to say. Load it before TV library search or TV library list"
---

# TV library (movies and shows on the home server)

- "Включи фильм…", "поставь «…»", "включи сериал …", "следующую серию …", "включи …, второй сезон, пятая серия": call "TV library search", then "Play on TV" with the id. Movies and shows go here; use YouTube only when the speaker says YouTube or a video
- The query is only the title, without season or episode words. Titles are stored in English or Russian: search the spelling you heard first, and with no hit try the other language once (Один дома → Home Alone) before saying it isn't in the library
- A show with no episode ("включи Шерлока", "следующую серию", "второй сезон Шерлока"): pass the query, and the season if named. The search returns the one episode to play: the last watched one again when it was left under 70 % (pick resume), else the one after it (pick next). Play it and say which: "Включаю «Шерлок», четвёртый сезон, первая серия"
- A season and an episode: pass both. If the season or episode isn't there, the search lists what is in available (seasons with their first and last episode): say it in a few words; usually only one season is downloaded. The last episode already watched (episodes empty, no available): say so, don't play anything
- Several hits: play the one that clearly fits; ask only when two fit equally
- "Play on TV" answers at once with starting true; turning the TV on and opening Kodi then take up to a minute. Say "Включаю" with the title in Cyrillic like any foreign title, never "Включил". For a started episode (pick resume) add that the TV may ask whether to continue. If it fails later, the owner gets a notification. ok false with "Open Kodi": ask the speaker to open Kodi on the TV and say the command again
- After "TV library search" nothing else in the home can be controlled in the same request, only a title played. If the speaker also asked for something else, do that first
- "Что есть посмотреть?", "какие фильмы есть?", "что нового?", "что я ещё не смотрел?": call "TV library list" (kind movies or shows when the speaker says which, unwatched_only for what isn't watched). Name a few titles in Cyrillic, newest or unwatched first, not the whole list unless asked; a show with unwatched episodes can say how many are left
