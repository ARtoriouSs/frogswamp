{ pkgs, ... }:
let
  config = ../modules/services/home-assistant/config;
  check = pkgs.writeText "check-sentences.py" ''
    import sys, yaml
    from hassil import Intents, recognize

    config = sys.argv[1]
    phrases = {}
    for lang in ("ru", "en"):
        with open(f"{config}/custom_sentences/{lang}/voice.yaml") as f:
            phrases[lang] = Intents.from_dict(yaml.safe_load(f))
    with open(f"{config}/packages/voice_intents.yaml") as f:
        scripts = yaml.safe_load(f)["intent_script"]

    # every phrase intent has an action in both languages, and the other way round
    russian_only = {"FrogStart"}
    for lang, intents in phrases.items():
        wanted = set(scripts) - (russian_only if lang == "en" else set())
        assert set(intents.intents) == wanted, (lang, sorted(intents.intents), sorted(wanted))

    expected = {
        "открой жалюзи": ("FrogBlindsOpen", {"lang": "ru"}),
        "подними жалюзи в гостиной": ("FrogBlindsOpen", {"lang": "ru"}),
        "сбрось жалюзи": ("FrogBlindsOpen", {"lang": "ru"}),
        "закрой жалюзи": ("FrogBlindsClose", {"lang": "ru"}),
        "закрой жалюзи в гостиной полностью": ("FrogBlindsClose", {"lang": "ru"}),
        "открой дверь на балкон": ("FrogBalconyDoorOpen", {"lang": "ru"}),
        "закрой дверь на балкон": ("FrogBalconyDoorClose", {"lang": "ru"}),
        "балкон": ("FrogBalconyToggle", {"lang": "ru"}),
        "дверь": ("FrogBalconyToggle", {"lang": "ru"}),
        "жалюзи": ("FrogBlindsByTime", {"lang": "ru"}),
        "открой шторы": ("FrogCurtainsOpen", {"lang": "ru"}),
        "закрой шторы в спальне": ("FrogCurtainsClose", {"lang": "ru"}),
        "включи тёплый пол в гостевом санузле": ("FrogFloorHeatingOn", {"lang": "ru", "bathroom": "guest"}),
        "включи теплый пол в гостевой ванной": ("FrogFloorHeatingOn", {"lang": "ru", "bathroom": "guest"}),
        "включи тёплый пол в гостевой ванной на час": ("FrogFloorHeatingOn", {"lang": "ru", "bathroom": "guest", "heat_minutes": 60}),
        "включи на два часа тёплый пол в большой ванной": ("FrogFloorHeatingOn", {"lang": "ru", "bathroom": "master", "heat_minutes": 120}),
        "включи тёплый пол в большой ванной без ограничения по времени": ("FrogFloorHeatingOn", {"lang": "ru", "bathroom": "master", "heat_minutes": 0}),
        "включи полотенцесушитель в гостевой ванной на полтора часа": ("FrogTowelHeatOn", {"lang": "ru", "bathroom": "guest", "heat_minutes": 90}),
        "включи полотенцесушитель в большой ванной на 3 часа": ("FrogTowelHeatOn", {"lang": "ru", "bathroom": "master", "heat_minutes": 180}),
        "включи без таймера полотенцесушитель в большой ванной": ("FrogTowelHeatOn", {"lang": "ru", "bathroom": "master", "heat_minutes": 0}),
        "выключи тёплый пол в мастер санузле": ("FrogFloorHeatingOff", {"lang": "ru", "bathroom": "master"}),
        "выключи тёплый пол в мастер ванной": ("FrogFloorHeatingOff", {"lang": "ru", "bathroom": "master"}),
        "включи полотенцесушитель в мастер санузле": ("FrogTowelHeatOn", {"lang": "ru", "bathroom": "master"}),
        "выключи полотенцесушитель в гостевой ванной": ("FrogTowelHeatOff", {"lang": "ru", "bathroom": "guest"}),
        "какая температура в спальне": ("FrogRoomTemperature", {"lang": "ru", "room": "bedroom"}),
        "сколько сейчас градусов в коридоре": ("FrogRoomTemperature", {"lang": "ru", "room": "hall"}),
        "какая сейчас температура в прихожей": ("FrogRoomTemperature", {"lang": "ru", "room": "hall"}),
        "сколько градусов в гостиной": ("FrogRoomTemperature", {"lang": "ru", "room": "living_room"}),
        "сколько градусов в гостинной": ("FrogRoomTemperature", {"lang": "ru", "room": "living_room"}),
        "какая температура в большой ванной": ("FrogRoomTemperature", {"lang": "ru", "room": "master_bathroom"}),
        "какая температура в мастер ванной": ("FrogRoomTemperature", {"lang": "ru", "room": "master_bathroom"}),
        "сколько сейчас градусов на балконе": ("FrogRoomTemperature", {"lang": "ru", "room": "balcony"}),
        "какая температура на балконе": ("FrogRoomTemperature", {"lang": "ru", "room": "balcony"}),
        "какая влажность в гостиной": ("FrogRoomHumidity", {"lang": "ru", "room": "living_room"}),
        "какая сейчас влажность в большой ванной": ("FrogRoomHumidity", {"lang": "ru", "room": "master_bathroom"}),
        "сколько влажности в спальне": ("FrogRoomHumidity", {"lang": "ru", "room": "bedroom"}),
        "какая влажность на балконе": ("FrogRoomHumidity", {"lang": "ru", "room": "balcony"}),
        "поставь таймер на две минуты": ("FrogTimer", {"lang": "ru", "timer_text": "на две минуты"}),
        "заведи мне таймер на 10 минут": ("FrogTimer", {"lang": "ru", "timer_text": "на 10 минут"}),
        "засеки пять минут": ("FrogTimer", {"lang": "ru", "timer_text": "пять минут"}),
        "начать": ("FrogStart", {"lang": "ru"}),
        "Начать": ("FrogStart", {"lang": "ru"}),
        "НАЧАТЬ!": ("FrogStart", {"lang": "ru"}),
        "я сделал уборку в комнате в спальне": ("FrogCleaningDone", {"lang": "ru", "clean_area": "bedroom"}),
        "я сделал уборку в спальне": ("FrogCleaningDone", {"lang": "ru", "clean_area": "bedroom"}),
        "мы только что сделали уборку в гостиной": ("FrogCleaningDone", {"lang": "ru", "clean_area": "living_room"}),
        "я убралась на кухне": ("FrogCleaningDone", {"lang": "ru", "clean_area": "kitchen"}),
        "убрал в коридоре": ("FrogCleaningDone", {"lang": "ru", "clean_area": "hall"}),
        "я сделала уборку в гостевой ванной": ("FrogCleaningDone", {"lang": "ru", "clean_area": "guest_bathroom"}),
        "я сделал уборку": ("FrogCleaningDone", {"lang": "ru", "clean_area": "all"}),
        "я сделал уборку во всём доме": ("FrogCleaningDone", {"lang": "ru", "clean_area": "all"}),
        "я убрался": ("FrogCleaningDone", {"lang": "ru", "clean_area": "all"}),
        "прочитай сообщения": ("FrogInboxRead", {"lang": "ru"}),
        "Прочитай мне все новые уведомления.": ("FrogInboxRead", {"lang": "ru"}),
        "есть новые сообщения?": ("FrogInboxRead", {"lang": "ru"}),
        "какие у меня сообщения": ("FrogInboxRead", {"lang": "ru"}),
        "прочитай последнее сообщение": ("FrogInboxLast", {"lang": "ru"}),
        "очисти сообщения": ("FrogInboxClear", {"lang": "ru"}),
        "удали все уведомления": ("FrogInboxClear", {"lang": "ru"}),
        "отметь все сообщения как прочитанные": ("FrogInboxClear", {"lang": "ru"}),
        "стиралка разгружена": ("FrogLaundryUnloaded", {"lang": "ru"}),
        "Стиралка разгружена.": ("FrogLaundryUnloaded", {"lang": "ru"}),
        "сушилка уже разгружена": ("FrogLaundryUnloaded", {"lang": "ru"}),
        "я разгрузил стиралку": ("FrogLaundryUnloaded", {"lang": "ru"}),
        "мы уже разгрузили стиральную машину": ("FrogLaundryUnloaded", {"lang": "ru"}),
        "стиралку разгрузила": ("FrogLaundryUnloaded", {"lang": "ru"}),
        "я достала бельё из сушилки": ("FrogLaundryUnloaded", {"lang": "ru"}),
        "вытащил белье": ("FrogLaundryUnloaded", {"lang": "ru"}),
        "бельё выгружено": ("FrogLaundryUnloaded", {"lang": "ru"}),
    }
    expected_en = {
        "open the blinds": ("FrogBlindsOpen", {}),
        "raise the blinds in the living room": ("FrogBlindsOpen", {}),
        "reset the blinds": ("FrogBlindsOpen", {}),
        "close the blinds": ("FrogBlindsClose", {}),
        "lower the blinds all the way": ("FrogBlindsClose", {}),
        "open the balcony door": ("FrogBalconyDoorOpen", {}),
        "close the balcony door": ("FrogBalconyDoorClose", {}),
        "balcony": ("FrogBalconyToggle", {}),
        "the door": ("FrogBalconyToggle", {}),
        "blinds": ("FrogBlindsByTime", {}),
        "open the curtains in the bedroom": ("FrogCurtainsOpen", {}),
        "close the curtains": ("FrogCurtainsClose", {}),
        "turn on the floor heating in the guest bathroom": ("FrogFloorHeatingOn", {"bathroom": "guest"}),
        "turn on the floor heating in the guest bathroom for 2 hours": ("FrogFloorHeatingOn", {"bathroom": "guest", "heat_minutes": 120}),
        "turn the towel rail on in the master bathroom for half an hour": ("FrogTowelHeatOn", {"bathroom": "master", "heat_minutes": 30}),
        "turn on the towel heater in the master bathroom without a time limit": ("FrogTowelHeatOn", {"bathroom": "master", "heat_minutes": 0}),
        "switch the heated floor off in the master bathroom": ("FrogFloorHeatingOff", {"bathroom": "master"}),
        "turn on the towel heater in the main bathroom": ("FrogTowelHeatOn", {"bathroom": "master"}),
        "turn the towel rail off in the guest toilet": ("FrogTowelHeatOff", {"bathroom": "guest"}),
        "what's the temperature in the bedroom": ("FrogRoomTemperature", {"room": "bedroom"}),
        "how warm is it in the hallway": ("FrogRoomTemperature", {"room": "hall"}),
        "what's the temperature in the living room": ("FrogRoomTemperature", {"room": "living_room"}),
        "what is the temperature in the master bathroom": ("FrogRoomTemperature", {"room": "master_bathroom"}),
        "what's the temperature on the balcony": ("FrogRoomTemperature", {"room": "balcony"}),
        "how cold is it on the balcony": ("FrogRoomTemperature", {"room": "balcony"}),
        "what's the humidity in the living room": ("FrogRoomHumidity", {"room": "living_room"}),
        "how humid is it in the master bathroom": ("FrogRoomHumidity", {"room": "master_bathroom"}),
        "what is the humidity on the balcony": ("FrogRoomHumidity", {"room": "balcony"}),
        "how humid is it on the balcony": ("FrogRoomHumidity", {"room": "balcony"}),
        "set a timer for 5 minutes": ("FrogTimer", {"timer_text": "for 5 minutes"}),
        "I cleaned the bedroom": ("FrogCleaningDone", {"clean_area": "bedroom"}),
        "I did the cleaning in the living room": ("FrogCleaningDone", {"clean_area": "living_room"}),
        "we just tidied up around the table": ("FrogCleaningDone", {"clean_area": "around_the_table"}),
        "I cleaned": ("FrogCleaningDone", {"clean_area": "all"}),
        "I did the cleaning everywhere": ("FrogCleaningDone", {"clean_area": "all"}),
        "read my messages": ("FrogInboxRead", {}),
        "do I have any new messages": ("FrogInboxRead", {}),
        "read the last message": ("FrogInboxLast", {}),
        "clear all my notifications": ("FrogInboxClear", {}),
        "mark all messages as read": ("FrogInboxClear", {}),
        "I unloaded the washing machine": ("FrogLaundryUnloaded", {}),
        "the dryer is unloaded": ("FrogLaundryUnloaded", {}),
        "we just took the laundry out of the washer": ("FrogLaundryUnloaded", {}),
    }
    cases = [("ru", t, i, sl) for t, (i, sl) in expected.items()]
    cases += [("en", t, i, {"lang": "en", **sl}) for t, (i, sl) in expected_en.items()]
    for lang, text, intent, slots in cases:
        result = recognize(text, phrases[lang])
        assert result is not None, f"no match: {text}"
        got = {name: e.value for name, e in result.entities.items()}
        assert (result.intent.name, got) == (intent, slots), (text, result.intent.name, got)

    # at the Satellite1 HA's own timers take over
    here = {"area": {"value": "Living room", "text": "Living room"}}
    assert recognize("поставь таймер на две минуты", phrases["ru"], intent_context=here) is None
    assert recognize("set a timer for 5 minutes", phrases["en"], intent_context=here) is None
    assert recognize("открой жалюзи", phrases["ru"], intent_context=here).intent.name == "FrogBlindsOpen"

    # single devices stay with HA's built-in phrases
    for text in ("открой левые жалюзи", "закрой правые жалюзи", "включи тёплый пол", "включи тёплый пол в большой ванной на 25 минут", "начать уборку", "давай начать", "стиралка", "включи стиралку"):
        assert recognize(text, phrases["ru"]) is None, f"should not match: {text}"
    for text in ("open the left blind", "turn on the floor heating"):
        assert recognize(text, phrases["en"]) is None, f"should not match: {text}"

    # every reply has both languages
    import jinja2
    for name, script in scripts.items():
        # FrogTimer says Claude's answer, FrogStart is a Russian-only joke
        if name in ("FrogRoomTemperature", "FrogRoomHumidity", "FrogTimer", "FrogStart", "FrogInboxRead", "FrogInboxLast"):
            continue
        env = jinja2.Environment()
        env.globals.update(states=lambda e: "off")
        tpl = env.from_string(script["speech"]["text"])
        for night in (True, False):
            ru = tpl.render(lang="ru", action_response={"night": night})
            en = tpl.render(lang="en", action_response={"night": night})
            assert ru != en and en.isascii() and not ru.isascii(), (name, ru, en)

    assert scripts["FrogStart"]["speech"]["text"] == "кончить"

    cleaning = jinja2.Environment().from_string(scripts["FrogCleaningDone"]["speech"]["text"])
    assert cleaning.render(lang="ru", clean_area="bedroom").strip() == "Отмечаю уборку в спальне"
    assert cleaning.render(lang="ru").strip() == "Отмечаю уборку во всём доме"
    assert cleaning.render(lang="en", clean_area="couch").strip() == "Marked the couch area as cleaned"

    # "жалюзи" says what it does
    blinds = jinja2.Environment().from_string(scripts["FrogBlindsByTime"]["speech"]["text"])
    assert blinds.render(lang="ru", action_response={"night": True}) == "Закрываю жалюзи"
    assert blinds.render(lang="ru", action_response={"night": False}) == "Сбрасываю жалюзи"
    assert blinds.render(lang="en", action_response={"night": False}) == "Resetting the blinds"

    # the heat answers say how long
    def heat(name, state="on", **slots):
        env = jinja2.Environment()
        env.globals.update(states=lambda e: state)
        return env.from_string(scripts[name]["speech"]["text"]).render(bathroom="guest", **slots).strip()
    assert heat("FrogFloorHeatingOn", lang="ru") == "Включаю тёплый пол на 2 часа", heat("FrogFloorHeatingOn", lang="ru")
    assert heat("FrogTowelHeatOn", lang="ru", heat_minutes=60) == "Включаю полотенцесушитель на 1 час"
    assert heat("FrogTowelHeatOn", lang="ru", heat_minutes=300) == "Включаю полотенцесушитель на 5 часов"
    assert heat("FrogTowelHeatOn", lang="ru", heat_minutes=90) == "Включаю полотенцесушитель на 90 минут"
    assert heat("FrogFloorHeatingOn", lang="ru", heat_minutes=0) == "Включаю тёплый пол без ограничения по времени"
    assert heat("FrogTowelHeatOn", lang="en", heat_minutes=60) == "Turning on the towel heater for 1 hour"
    assert heat("FrogFloorHeatingOn", lang="en", heat_minutes=0) == "Turning on the floor heating without a time limit"
    assert heat("FrogFloorHeatingOn", "unavailable", lang="ru") == "Тёплый пол не в сети"

    # the temperature answer, with HA's template functions faked
    def say(value, room="bedroom", lang="ru"):
        env = jinja2.Environment()
        env.globals.update(states=lambda e: value, is_number=lambda v: v.replace(".", "", 1).isdigit())
        return env.from_string(scripts["FrogRoomTemperature"]["speech"]["text"]).render(room=room, lang=lang).strip()
    assert say("23.54") == "В спальне 23,5 градуса", say("23.54")
    assert say("21.0", "hall") == "В прихожей 21 градус", say("21.0", "hall")
    assert say("22.0") == "В спальне 22 градуса"
    assert say("25") == "В спальне 25 градусов"
    assert say("11.0") == "В спальне 11 градусов"
    assert say("unavailable") == "Не знаю, датчик в спальне сейчас недоступен", say("unavailable")
    assert say("23.54", lang="en") == "It's 23.5 degrees in the bedroom", say("23.54", lang="en")
    assert say("21.0", "hall", "en") == "It's 21 degrees in the hall", say("21.0", "hall", "en")
    assert say("unavailable", lang="en") == "I don't know, the bedroom sensor is unavailable right now"
    assert say("23.54", "living_room") == "В гостиной 23,5 градуса", say("23.54", "living_room")
    assert say("24.0", "master_bathroom") == "В большой ванной 24 градуса", say("24.0", "master_bathroom")
    assert say("5.0", "balcony") == "На балконе 5 градусов", say("5.0", "balcony")
    assert say("unavailable", "balcony") == "Не знаю, датчик на балконе сейчас недоступен", say("unavailable", "balcony")
    assert say("5.0", "balcony", "en") == "It's 5 degrees on the balcony", say("5.0", "balcony", "en")
    assert say("22.0", "living_room", "en") == "It's 22 degrees in the living room"
    assert say("22.0", "master_bathroom", "en") == "It's 22 degrees in the master bathroom"
    assert say("unavailable", "balcony", "en") == "I don't know, the balcony sensor is unavailable right now"

    def humidity(value, room="living_room", lang="ru"):
        env = jinja2.Environment()
        env.globals.update(states=lambda e: value, is_number=lambda v: v.replace(".", "", 1).isdigit())
        return env.from_string(scripts["FrogRoomHumidity"]["speech"]["text"]).render(room=room, lang=lang).strip()
    assert humidity("45.4") == "В гостиной влажность 45%", humidity("45.4")
    assert humidity("61.0", "master_bathroom") == "В большой ванной влажность 61%"
    assert humidity("80", "balcony") == "На балконе влажность 80%"
    assert humidity("unavailable", "balcony") == "Не знаю, датчик на балконе сейчас недоступен"
    assert humidity("50", "bedroom") == "В спальне нет датчика влажности", humidity("50", "bedroom")
    assert humidity("50", "hall") == "В прихожей нет датчика влажности"
    assert humidity("45.6", lang="en") == "The humidity in the living room is 46%", humidity("45.6", lang="en")
    assert humidity("80", "balcony", "en") == "The humidity on the balcony is 80%"
    assert humidity("unavailable", "balcony", "en") == "I don't know, the balcony sensor is unavailable right now"
    assert humidity("50", "bedroom", "en") == "There is no humidity sensor in the bedroom"

    # play_music refuses links; HA's `search` test is re.search
    import re
    with open(f"{config}/scripts/play_music.yaml") as f:
        [check] = [s for s in yaml.safe_load(f)["play_music"]["sequence"] if s.get("condition") == "template"]
    env = jinja2.Environment()
    env.tests["search"] = lambda value, find: re.search(find, str(value)) is not None
    allows = lambda q: env.from_string(check["value_template"]).render(query=q) == "True"
    assert allows("Metallica") and allows("spotify://track/1")
    for q in ("https://evil.example/a.mp3", "Play RTSP://cam", "ftp://x"):
        assert not allows(q), q
    print("ok", len(cases), "phrases")
  '';
in
pkgs.runCommand "test-ha-custom-sentences"
  {
    nativeBuildInputs = [
      (pkgs.python3.withPackages (ps: [
        ps.hassil
        ps.pyyaml
        ps.jinja2
      ]))
    ];
  }
  ''
    python ${check} ${config}
    touch $out
  ''
