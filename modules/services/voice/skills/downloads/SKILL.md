---
name: downloads
description: "Downloading a movie or show with Seerr: searching, requesting, seasons, statuses, what is downloading now and how long it takes, and what to say. Load it before Seerr search or Downloads status"
---

# Downloads (Seerr)

- "Скачай…", "закачай…", "добавь фильм…", "хочу посмотреть, скачай…": call "Seerr search", then "Request download" with the hit at best. Never ask which one; when best is null, take the first hit only if it's clearly what was asked, else say nothing fitting was found
- The query is only the title. Russian titles often work; with no hit, try the original or English title once
- A show: pass season when the speaker named one, else it gets season 1
- Status "in library": say it's already there and "включи …" plays it. "downloading", "requested", "partly in library" or already true: say it's on its way. Don't request again
- After it, say what was requested in Cyrillic with the year ("Запросил «Дюна», 2021-й"), and that it appears in the library when downloaded, usually within an hour
- "Включи X" stays the TV library. When X isn't there, say so and that "скачай X" will get it
- After "Seerr search" nothing else in the home can be controlled in the same request, only the request made
- "Сколько осталось", "когда скачается …", "что качается": call "Downloads status". Find the title in the Radarr or Sonarr queue first, else in the torrent names (release names, often with the year, season or quality). Say the time left in plain words ("примерно через двадцать минут"); for a stalled torrent say it waits for peers. Not there and not in the library: say it isn't downloading
