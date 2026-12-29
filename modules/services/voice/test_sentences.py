import pytest

from sentences import SentenceCutter, sanitize_speech


def run(*chunks):
    cutter = SentenceCutter()
    out = [piece for chunk in chunks for piece in cutter.feed(chunk)]
    return out + cutter.flush()


def test_waits_for_a_finished_sentence():
    cutter = SentenceCutter()
    assert cutter.feed("Готово, свет") == []
    assert cutter.feed(" включён. Что") == ["Готово, свет включён."]
    assert cutter.flush() == ["Что"]


def test_numbers_and_abbreviations_stay_whole():
    cutter = SentenceCutter()
    assert cutter.feed("Сейчас 26.") == []
    assert cutter.feed("7 °C на ул. Wawerska. ") == ["Сейчас 26.7 °C на ул. Wawerska."]


def test_link_split_between_chunks_is_removed():
    cutter = SentenceCutter()
    assert cutter.feed("Смотри [сайт](https://exa") == []
    assert cutter.feed("mple.com/a). ") == ["Смотри сайт."]


def test_link_text_with_a_sentence_end_stays_whole():
    assert run("Вот [Сайт. Главная](https://a.b/c). Да.") == ["Вот Сайт. Главная.", "Да."]


def test_list_numbers_are_not_sentences():
    assert run("Купи:\n1. Молоко.\n2. Хлеб.") == ["Купи: Молоко.", "Хлеб."]


def test_sources_list_ends_the_speech():
    assert run("Завтра дождь. Возьми зонт.\n\nИсточ", "ники:\n- https://a.b\nЕщё. Текст.") == ["Завтра дождь.", "Возьми зонт."]
    assert run("Готово. Источники: разные бывают.") == ["Готово.", "Источники: разные бывают."]


def test_sources_after_a_line_without_a_dot():
    assert run("Завтра дождь. Возьми зонт\n\nИсточники:\n- Гисметео. Погода.\n- Сайт. Ещё.") == ["Завтра дождь.", "Возьми зонт"]


@pytest.mark.parametrize("text", [
    "Возьми зонт, т.е. складной.", "Музей А. С. Пушкина открыт.", "Цена 5 тыс. злотых.", "It opens at 5 p.m. today.",
    "Встреча в 14.30 дома.",
])
def test_abbreviations_and_initials_stay_whole(text):
    assert run(text) == [text]


def test_stops_at_the_limit():
    pieces = run(" ".join(["Очень длинная фраза для проверки."] * 40))
    assert 500 < len(" ".join(pieces)) <= 600
    assert len(run("слово " * 200)[0]) <= 600


@pytest.mark.parametrize("text", [
    "Готово.",
    "**Да.** Смотри https://a.b/c?d=1. Хочешь ещё?",
    "На ул. Wawerska 20 сейчас 26.7 °C. Ветер 5 м/с! Тепло…",
    "Он сказал: «Пойдём.» И пошёл.",
    "- молоко\n- хлеб\n- сыр",
])
def test_same_words_as_the_whole_answer(text):
    assert " ".join(run(*text)) == sanitize_speech(text)
