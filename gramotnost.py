# -*- coding: utf-8 -*-
"""
Грамотность — плагин для AyuGram (Android) / exteraGram.

Перед отправкой исправляет текст исходящих сообщений:
  * частые опечатки и слитные/раздельные написания (офлайн-словарь)
  * необязательная онлайн-проверка орфографии (Яндекс.Спеллер или LanguageTool)
  * пробелы вокруг знаков препинания
  * запятые перед союзами и после вводных слов (эвристики)
  * вопросительные знаки и точка в конце
  * заглавные буквы в начале предложений
"""
import difflib
import re
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

import requests

from base_plugin import BasePlugin, HookResult, HookStrategy
from ui.settings import Divider, EditText, Header, Input, Selector, Switch

__id__ = "gramotnost"
__name__ = "Грамотность"
__description__ = "Исправляет орфографию, ставит запятые, точки и вопросительные знаки в исходящих сообщениях. Много настроек."
__author__ = "Anonymous"
__version__ = "1.0.0"
__icon__ = "exteraPlugins/1"
__category__ = ["chats", "tools"]


# ───────────────────────── Данные ─────────────────────────

LET = "A-Za-zА-Яа-яЁё"
WORD = rf"[{LET}]+(?:-[{LET}]+)*"
WORD_RE = re.compile(WORD)
PUA_RE = re.compile("[\uE000-\uF8FF]")

SPELLER_URL = "https://speller.yandex.net/services/spellservice.json/checkText"
LT_URL = "https://api.languagetool.org/v2/check"
TIMEOUTS = [1, 2, 3, 5]

# Что нельзя трогать: код, разметка, ссылки, почта, @упоминания, #теги, эмодзи, числа с разделителями.
PROTECT_RE = re.compile(
    r"```.*?```"
    r"|`[^`\n]+`"
    r"|\*\*.+?\*\*|__.+?__|~~.+?~~|\|\|.+?\|\|"
    r"|(?:https?://|ftp://|tg://|www\.|t\.me/)\S*[^\s.,!?;:)\]»\"'…]"
    r"|[\w.+-]+@[\w-]+(?:\.[\w-]+)+"
    r"|\b[\w-]+(?:\.[\w-]+)*\.(?:com|ru|org|net|io|app|me|dev|ua|by|kz|su|info|tv|gg|xyz|рф"
    r"|py|txt|jpg|jpeg|png|gif|pdf|apk|zip|rar|mp3|mp4|exe|doc|docx|xlsx|json|js|html|css|cpp|java|kt|rs|md)\b(?:/\S*)?"
    r"|(?<!\w)[@#]\w+"
    r"|[\U00010000-\U0010FFFF]"
    r"|\d+(?:[.,:/-]\d+)+",
    re.S | re.I,
)

# Частые ошибки (ключ — в нижнем регистре). Регистр при замене сохраняется.
TYPOS: Dict[str, str] = {
    "незнаю": "не знаю", "немогу": "не могу", "ненадо": "не надо", "нехочу": "не хочу",
    "несмогу": "не смогу", "непонимаю": "не понимаю", "незачто": "не за что",
    "вообщем": "в общем", "вобщем": "в общем", "вобще": "вообще", "тоесть": "то есть",
    "тоисть": "то есть", "потомучто": "потому что", "всмысле": "в смысле",
    "всеравно": "всё равно", "какбудто": "как будто", "какбы": "как бы", "вродебы": "вроде бы",
    "пожалуста": "пожалуйста", "пожалуйсто": "пожалуйста", "пожалста": "пожалуйста",
    "пожайлуста": "пожалуйста", "пажалуйста": "пожалуйста",
    "спосибо": "спасибо", "спаисбо": "спасибо",
    "здраствуйте": "здравствуйте", "здравсвуйте": "здравствуйте", "здраствуй": "здравствуй",
    "превет": "привет", "прывет": "привет",
    "извеняюсь": "извиняюсь", "извените": "извините", "извени": "извини",
    "извеняй": "извиняй", "извенись": "извинись",
    "сдесь": "здесь", "севодня": "сегодня", "сегоня": "сегодня", "сичас": "сейчас",
    "вседа": "всегда",
    "чтото": "что-то", "ктото": "кто-то", "гдето": "где-то", "както": "как-то",
    "когдато": "когда-то", "кудато": "куда-то", "почемуто": "почему-то",
    "зачемто": "зачем-то", "откудато": "откуда-то", "какойто": "какой-то",
    "какаято": "какая-то", "чейто": "чей-то",
    "чтонибудь": "что-нибудь", "ктонибудь": "кто-нибудь", "гденибудь": "где-нибудь",
    "куданибудь": "куда-нибудь", "когданибудь": "когда-нибудь", "чтолибо": "что-либо",
    "коечто": "кое-что", "коекто": "кое-кто", "коегде": "кое-где",
    "изза": "из-за", "изпод": "из-под", "полюбому": "по-любому",
    "нормално": "нормально", "нармально": "нормально",
    "интерестно": "интересно", "интерисно": "интересно", "интресно": "интересно",
    "следущий": "следующий", "будующий": "будущий",
    "дествительно": "действительно", "действително": "действительно",
    "конешно": "конечно", "канечно": "конечно", "коненчо": "конечно",
    "очинь": "очень", "приезжяй": "приезжай", "приежай": "приезжай",
    "поежай": "поезжай", "подажди": "подожди", "падажди": "подожди",
    "будеш": "будешь", "хочеш": "хочешь", "можеш": "можешь", "знаеш": "знаешь",
    "делаеш": "делаешь", "думаеш": "думаешь", "скажеш": "скажешь", "видиш": "видишь",
    "слышиш": "слышишь", "говориш": "говоришь", "понимаеш": "понимаешь",
    "пойдеш": "пойдешь", "придеш": "придешь", "напишеш": "напишешь",
    "нада": "надо", "толко": "только",
    "незнаешь": "не знаешь", "незнает": "не знает", "незнал": "не знал", "непомню": "не помню",
    "неможешь": "не можешь", "нехочешь": "не хочешь", "неуверен": "не уверен", "неуверена": "не уверена",
}
JOIN_NIBUD_RE = re.compile(
    r"\b(что|кто|где|куда|откуда|когда|почему|зачем|какой|какая|какое|какие|чей|как)[ \t]+(нибудь|либо)\b", re.I)
JOIN_TO_RE = re.compile(
    r"\b(кто|где|куда|откуда|когда|почему|зачем|какой|какая|какое|какие|чей)[ \t]+(то)\b", re.I)
IZ_ZA_RE = re.compile(r"\bиз[ \t]+(за|под)\b", re.I)

# ── запятые ──
PREPS = ["из-за", "из-под", "в", "во", "на", "о", "об", "обо", "к", "ко", "по", "у", "из", "за", "для", "от",
         "до", "про", "над", "под", "при", "через", "без", "между", "перед", "с", "со", "около",
         "среди", "ради", "против", "после", "вокруг"]
PREP_SET = set(PREPS)
BASE_SKIP: Set[str] = {
    "и", "а", "но", "да", "или", "либо", "ну", "так", "вот", "же", "ой", "ах", "эх", "ага",
    "не", "ни", "то", "что", "как", "ещё", "еще", "тоже", "также", "тем", "более",
}
MATRIX: Set[str] = {
    "думаю", "думаешь", "думает", "думал", "думала", "думаем", "знаю", "знаешь", "знает", "знал", "знала",
    "считаю", "считаешь", "считает", "кажется", "казалось", "сказал", "сказала", "сказали", "говорил",
    "говорила", "говорит", "говорят", "уверен", "уверена", "уверены", "понял", "поняла", "понимаю",
    "понимаешь", "вижу", "видишь", "видел", "видела", "слышал", "слышала", "слышу", "надеюсь", "боюсь",
    "жаль", "жалко", "рад", "рада", "помню", "забыл", "забыла", "представь", "представляешь",
    "оказалось", "значит", "ответил", "ответила", "написал", "написала", "пишут", "пишет", "заметил",
    "заметила", "понятно", "ясно", "главное", "видно", "слышно", "известно", "спасибо", "обидно",
    "странно", "важно", "хорошо", "плохо", "здорово", "отлично", "классно", "круто", "скажи", "скажите",
    "напиши", "напишите", "извини", "извините", "прости", "простите", "того", "тому", "уверенно",
}


def _rule(conj: str, skip: Optional[Set[str]] = None, matrix: Optional[Set[str]] = None):
    rx = re.compile(
        rf"(?<![{LET}0-9])(?P<prev>[{LET}0-9]+(?:-[{LET}]+)*)(?P<sp>[ \t]+)(?P<conj>{conj})"
        rf"(?=[ \t]+[{LET}0-9\uE000-\uF8FF])",
        re.I,
    )
    return rx, skip, matrix


COMMA_RULES = [
    _rule("а", BASE_SKIP),
    _rule("но", BASE_SKIP),
    _rule("зато", BASE_SKIP),
    _rule(r"потому[ \t]+что", BASE_SKIP | {"именно", "только", "лишь", "это", "всё", "все", "затем"}),
    _rule(r"так[ \t]+что", BASE_SKIP | {"именно", "только"}),
    _rule("чтобы|чтоб", BASE_SKIP | {"только", "лишь", "даже", "именно"}),
    _rule("если", BASE_SKIP | {"только", "особенно", "даже", "лишь", "разве", "кроме"}),
    _rule(r"хотя(?![ \t]+бы)", BASE_SKIP),
    _rule("будто|словно", BASE_SKIP),
    _rule(r"как[ \t]+будто", BASE_SKIP),
    _rule("что", matrix=MATRIX),
]

_PREP_ALT = "|".join(sorted((re.escape(p) for p in PREPS), key=len, reverse=True))
_WHICH = r"котор(?:ый|ая|ое|ые|ого|ому|ым|ом|ой|ую|ых|ыми|ою)"
WHICH_PREP_RE = re.compile(
    rf"(?<![{LET}0-9])(?P<prev>[{LET}0-9]+)(?P<sp>[ \t]+)(?P<conj>(?:{_PREP_ALT})[ \t]+{_WHICH})(?![{LET}0-9-])", re.I)
WHICH_RE = re.compile(
    rf"(?<![{LET}0-9])(?P<prev>[{LET}0-9]+)(?P<sp>[ \t]+)(?P<conj>{_WHICH})(?![{LET}0-9-])", re.I)


def _intro_rx(words: List[str], nexts: Optional[str] = None) -> "re.Pattern":
    alt = "|".join(sorted((w.replace(" ", r"[ \t]+") for w in words), key=len, reverse=True))
    tail = rf"(?=[ \t]+(?:{nexts})(?![{LET}0-9-]))" if nexts else rf"(?=[ \t]+[{LET}0-9])"
    return re.compile(
        rf"(?P<pre>(?:^|[.!?…][ \t]+|\n)[ \t]*)(?P<w>{alt})(?![{LET}0-9-]){tail}", re.I | re.M)


_CLAUSE = "я|ты|вы|мы|он|она|они|оно|это|как|что|у|где|кто|можешь|можете|подскажи|подскажите|помоги|помогите|скажи|скажите|есть"
_PRON = "я|ты|вы|мы|он|она|они|оно|это|конечно|давай|давайте|спасибо"
_IMPER = ("помоги|помогите|подожди|подождите|скажи|скажите|ответь|ответьте|дай|дайте|напиши|напишите|"
          "позвони|позвоните|я|ты|вы|мы")
INTRO_RULES = [
    _intro_rx(["кстати", "например", "конечно", "наверное", "наверно", "возможно", "вероятно", "видимо",
               "очевидно", "разумеется", "безусловно", "пожалуй", "впрочем", "итак", "значит",
               "честно говоря", "к сожалению", "к счастью", "по-моему", "по моему", "в общем", "в принципе",
               "на самом деле", "кроме того", "тем не менее", "во-первых", "во-вторых", "в-третьих",
               "с одной стороны", "с другой стороны", "в конце концов", "между прочим",
               "по крайней мере", "в итоге"]),
    _intro_rx(["слушай", "послушай", "смотри", "знаешь", "понимаешь", "представляешь", "представь", "скажи",
               "блин"], "я|ты|вы|мы|он|она|они|это|давай|давайте|как|что|у|там|тут"),
    _intro_rx(["привет", "приветик", "здравствуйте", "здравствуй", "здарова", "хай", "добрый день",
               "добрый вечер", "доброе утро", "доброй ночи"], _CLAUSE),
    _intro_rx(["да", "нет", "ладно", "окей", "ок"], _PRON),
    _intro_rx(["пожалуйста", "извини", "извините", "прости", "простите"], _IMPER),
]

# ── вопросы ──
Q_STRONG = {"кто", "что", "где", "куда", "откуда", "почему", "зачем", "сколько", "отчего", "разве",
            "неужели", "чей", "чья", "чьё", "чьи", "чего", "кому", "кого", "кем", "чем", "чём"}
Q_MEDIUM = {"как", "какой", "какая", "какое", "какие", "каких", "каким", "какую", "когда", "каков",
            "каково", "каковы"}
MED_NEXT = {"дела", "жизнь", "называется", "пройти", "добраться", "успехи", "настроение", "самочувствие",
            "там", "у", "поживаешь", "поживаете"}
SECOND = {"ты", "вы", "тебе", "тебя", "вам", "вас", "твой", "твоя", "твоё", "твои", "ваш", "ваша", "ваше",
          "ваши", "тобой", "вами"}
LEAD = {"а", "и", "но", "ну", "так", "же", "вот", "ой", "блин", "слушай", "короче"}
PREFIX_OK = {
    "привет", "приветик", "здравствуйте", "здравствуй", "здарова", "хай", "добрый", "день", "вечер", "доброе",
    "утро", "доброй", "ночи", "да", "нет", "ладно", "окей", "ок", "ну", "слушай", "слушайте", "послушай",
    "блин", "эй", "короче",
}
TAG_RE = re.compile(r",\s*(?:да|правда|верно|не так ли|не правда ли)\s*$")
EN_WH = {"what", "where", "when", "why", "how", "who", "whom", "whose", "which"}
EN_AUX = {"do", "does", "did", "is", "are", "was", "were", "can", "could", "will", "would", "should",
          "have", "has"}
EN_PRON = {"i", "you", "he", "she", "it", "we", "they", "there", "this", "that"}
TERMINAL_RE = re.compile(r"[.!?…][»”\")\]]*$")

ABBR = {"т", "д", "п", "е", "г", "гг", "ул", "др", "руб", "тыс", "млн", "им", "см", "напр", "пр", "стр",
        "рис", "мин", "сек", "ч", "ст", "вв", "кв", "обл", "проф", "доц", "англ", "рус", "etc", "vs",
        "mr", "mrs", "dr"}


# ───────────────────────── Обработка текста ─────────────────────────

def _protect(text: str) -> Tuple[str, List[str]]:
    spans: List[str] = []

    def repl(m):
        spans.append(m.group(0))
        return chr(0xE000 + len(spans) - 1)

    return PROTECT_RE.sub(repl, text), spans


def _restore(text: str, spans: List[str]) -> str:
    return PUA_RE.sub(lambda m: spans[ord(m.group(0)) - 0xE000] if ord(m.group(0)) - 0xE000 < len(spans)
                      else "", text)


def _match_case(src: str, dst: str) -> str:
    if len(src) > 1 and src.isupper():
        return dst.upper()
    if src[:1].isupper():
        return dst[:1].upper() + dst[1:]
    return dst


def _parse_words(raw: str) -> Set[str]:
    return {w.strip().lower() for w in re.split(r"[\n,;]+", raw or "") if w.strip()}


def _parse_pairs(raw: str) -> List[Tuple[str, str]]:
    pairs = []
    for line in (raw or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        for sep in ("=>", "->", "="):
            if sep in line:
                a, b = line.split(sep, 1)
                a, b = a.strip(), b.strip()
                if a:
                    pairs.append((a, b))
                break
    return pairs


def _apply_replacements(s: str, pairs: List[Tuple[str, str]]) -> str:
    for a, b in pairs:
        rx = re.compile(rf"(?<![{LET}0-9_-]){re.escape(a)}(?![{LET}0-9_-])", re.I)
        s = rx.sub(lambda m, b=b, a=a: _match_case(m.group(0), b) if a.islower() else b, s)
    return s


def _apply_typos(s: str, exc: Set[str]) -> str:
    def fn(m):
        w = m.group(0)
        low = w.lower()
        if low in exc:
            return w
        rep = TYPOS.get(low)
        return _match_case(w, rep) if rep else w

    s = WORD_RE.sub(fn, s)
    s = JOIN_NIBUD_RE.sub(lambda m: f"{m.group(1)}-{m.group(2)}", s)
    s = JOIN_TO_RE.sub(lambda m: f"{m.group(1)}-{m.group(2)}", s)
    s = IZ_ZA_RE.sub(lambda m: f"{m.group(0)[:2]}-{m.group(1)}", s)
    return s


def _remove_repeats(s: str) -> str:
    return re.sub(rf"(?<![{LET}0-9])([{LET}]{{3,}})(?:[ \t]+\1(?![{LET}0-9]))+", r"\1", s, flags=re.I)


def _fix_spacing(s: str) -> str:
    s = re.sub(r"[ \t]{2,}", " ", s)
    s = re.sub(r"[ \t]+([,!?])", r"\1", s)
    s = re.sub(r"[ \t]+(\.{1,3}|…)(?=[ \t\n)\"»]|$)", r"\1", s, flags=re.M)
    s = re.sub(r",{2,}", ",", s)
    s = re.sub(rf"(?<=[{LET}])\.\.(?=[ \t\n]|$)", "...", s, flags=re.M)
    s = re.sub(rf",(?=[{LET}])", ", ", s)
    s = re.sub(rf"([!?]+)(?=[{LET}])", r"\1 ", s)
    s = re.sub(rf"(?<=[{LET}]{{2}})\.(?=[А-ЯЁA-Zа-яё])", ". ", s)
    s = re.sub(rf"(?<=[{LET}])(\.\.\.|…)(?=[{LET}])", r"\1 ", s)
    s = re.sub(r"[ \t]+$", "", s, flags=re.M)
    return s


def _comma_sub(skip: Optional[Set[str]], matrix: Optional[Set[str]]) -> Callable:
    def fn(m):
        prev = m.group("prev").lower()
        if matrix is not None:
            if prev not in matrix:
                return m.group(0)
        elif skip is not None and prev in skip:
            return m.group(0)
        return f"{m.group('prev')},{m.group('sp')}{m.group('conj')}"

    return fn


def _which_sub(m):
    prev = m.group("prev").lower()
    if prev in BASE_SKIP or prev in PREP_SET:
        return m.group(0)
    return f"{m.group('prev')},{m.group('sp')}{m.group('conj')}"


def _add_commas(s: str) -> str:
    for rx in INTRO_RULES:
        s = rx.sub(lambda m: f"{m.group('pre')}{m.group('w')},", s)
    for rx, skip, matrix in COMMA_RULES:
        s = rx.sub(_comma_sub(skip, matrix), s)
    s = WHICH_PREP_RE.sub(_which_sub, s)
    s = WHICH_RE.sub(_which_sub, s)
    return s


def _is_question(line: str, en: bool) -> bool:
    sent = re.split(r"[.!?…]+[ \t]+", line.strip())[-1]
    low = sent.lower()
    if TAG_RE.search(low) and len(WORD_RE.findall(low)) >= 3:
        return True
    m = re.match(r"^\s*([^,]{1,25}),\s+(.+)$", low)
    if m and all(w in PREFIX_OK for w in WORD_RE.findall(m.group(1))):
        low = m.group(2)
    if "," in low:
        return False
    words = [w.lower() for w in WORD_RE.findall(low)]
    while len(words) > 1 and words[0] in LEAD:
        words = words[1:]
    if not words or len(words) > 10:
        return False
    w = words[0]
    nxt = words[1] if len(words) > 1 else ""
    if w in Q_STRONG:
        return True
    if w in Q_MEDIUM:
        return len(words) >= 2 and (nxt in MED_NEXT or any(x in SECOND for x in words[1:]))
    if en:
        if w in EN_WH and nxt not in ("a", "an") and len(words) >= 2:
            return True
        if w in EN_AUX and nxt in EN_PRON and len(words) >= 3:
            return True
    return False


def _period_ok(body: str, mode: int) -> bool:
    if mode <= 0:
        return False
    if not re.search(rf"[{LET}]", body):
        return False
    if mode >= 2:
        return True
    return len(re.findall(rf"[{LET}0-9]+", body)) >= 4


def _end_marks(s: str, cfg: Dict[str, Any]) -> str:
    lines = s.split("\n")
    last_idx = max((i for i, ln in enumerate(lines) if ln.strip()), default=-1)
    for i, line in enumerate(lines):
        body = line.rstrip()
        if not body or TERMINAL_RE.search(body):
            continue
        if not re.search(rf"[{LET}0-9»”]$", body):
            continue
        if cfg["questions"] and _is_question(body, cfg["lang"] == 1):
            lines[i] = body + "?"
        elif i == last_idx and _period_ok(body, cfg["period_mode"]):
            lines[i] = body + "."
    return "\n".join(lines)


def _capitalize(s: str, exc: Set[str], lang: int) -> str:
    chars = list(s)

    def cap_at(i: int):
        m = WORD_RE.match(s, i)
        if not m:
            return
        w = m.group(0)
        if w.lower() in exc or any(c.isupper() for c in w) or not w[0].islower():
            return
        if lang == 0 and re.match(r"[A-Za-z]", w):
            return
        if w.lower() in ABBR and s[m.end():m.end() + 1] == ".":
            return
        chars[i] = chars[i].upper()

    m0 = re.match(rf"[ \t\"«(\[—–-]*(?=[{LET}])", s)
    if m0:
        cap_at(m0.end())
    for m in re.finditer(rf"([.!?])([ \t]+|\n+)(?=[{LET}])", s):
        if m.group(1) == ".":
            pw = re.search(rf"([{LET}]+)$", s[:m.start()])
            if not pw or len(pw.group(1)) < 2 or pw.group(1).lower() in ABBR:
                continue
        cap_at(m.end())
    return "".join(chars)


def _apply_fixes(text: str, fixes: List[Tuple[int, int, str]]) -> str:
    last = len(text) + 1
    for pos, ln, new in sorted(fixes, key=lambda f: f[0], reverse=True):
        if pos + ln > last:
            continue
        text = text[:pos] + new + text[pos + ln:]
        last = pos
    return text


def _word_ok_for_online(word: str, exc: Set[str]) -> bool:
    if len(word) < 3 or word.lower() in exc:
        return False
    if any(ch.isdigit() for ch in word) or PUA_RE.search(word):
        return False
    if word[1:] != word[1:].lower():  # ALLCAPS / camelCase
        return False
    return True


def _speller(text: str, cfg: Dict[str, Any]) -> str:
    langs = "ru" if cfg["lang"] == 0 else "ru,en"
    r = requests.post(SPELLER_URL, data={"text": text, "lang": langs, "options": 6}, timeout=cfg["timeout"])
    r.raise_for_status()
    fixes = []
    for it in r.json():
        word, sug = it.get("word", ""), it.get("s") or []
        pos, ln, code = it.get("pos"), it.get("len"), it.get("code")
        if not sug or pos is None or ln is None or code not in (1, 3):
            continue
        if text[pos:pos + ln] != word or not _word_ok_for_online(word, cfg["exceptions"]):
            continue
        if code == 3 and not cfg["capitalize"]:
            continue
        new = sug[0]
        if code == 1 and difflib.SequenceMatcher(None, word.lower(), new.lower()).ratio() < 0.6:
            continue
        fixes.append((pos, ln, new))
    return _apply_fixes(text, fixes)


def _languagetool(text: str, cfg: Dict[str, Any]) -> str:
    lang = "ru-RU" if cfg["lang"] == 0 else "auto"
    r = requests.post(LT_URL, data={"text": text, "language": lang}, timeout=cfg["timeout"])
    r.raise_for_status()
    fixes = []
    # Эмодзи (символы вне BMP) уже заменены заглушками, поэтому смещения LanguageTool
    # (в UTF-16) совпадают с индексами строки Python.
    for m in r.json().get("matches", []):
        reps = m.get("replacements") or []
        if not reps:
            continue
        off, ln = m.get("offset"), m.get("length")
        piece = text[off:off + ln]
        if not piece or PUA_RE.search(piece) or piece.lower() in cfg["exceptions"]:
            continue
        rule = m.get("rule") or {}
        cat = (rule.get("category") or {}).get("id", "")
        issue = rule.get("issueType", "")
        ok = (
            (cfg["lt_spelling"] and (cat == "TYPOS" or issue == "misspelling"))
            or (cfg["lt_punct"] and cat == "PUNCTUATION")
            or (cfg["lt_grammar"] and cat == "GRAMMAR")
            or (cfg["capitalize"] and cat == "CASING")
        )
        new = reps[0].get("value", "")
        if not ok or not new:
            continue
        if issue == "misspelling" and difflib.SequenceMatcher(None, piece.lower(), new.lower()).ratio() < 0.5:
            continue
        fixes.append((off, ln, new))
    return _apply_fixes(text, fixes)


def online_fix(text: str, cfg: Dict[str, Any]) -> str:
    if cfg["online"] == 1:
        return _speller(text, cfg)
    if cfg["online"] == 2:
        return _languagetool(text, cfg)
    return text


def fix_text(text: str, cfg: Dict[str, Any], online: Optional[Callable[[str, Dict[str, Any]], str]] = None) -> str:
    """Главная функция: принимает исходный текст, возвращает исправленный."""
    if not text or not text.strip():
        return text
    if PUA_RE.search(text) or text.lstrip().startswith((".", "/")):
        return text
    if len(text.strip()) < cfg["min_chars"]:
        return text
    protected, spans = _protect(text)
    if len(spans) > 500:
        return text
    if not re.search(rf"[{LET}]", protected):
        return text
    if re.search(r"[іїєґўІЇЄҐЎ]", protected):  # украинский/белорусский не трогаем
        return text
    if cfg["lang"] == 0 and not re.search(r"[А-Яа-яЁё]", protected):
        return text

    exc = cfg["exceptions"]
    s = protected
    s = _apply_replacements(s, cfg["replacements"])
    if cfg["typos"]:
        s = _apply_typos(s, exc)
    if cfg["repeats"]:
        s = _remove_repeats(s)
    if cfg["spacing"]:
        s = _fix_spacing(s)
    if cfg["commas"]:
        s = _add_commas(s)
    if online is not None and cfg["online"]:
        s = online(s, cfg)
    if cfg["questions"] or cfg["period_mode"]:
        s = _end_marks(s, cfg)
    if cfg["capitalize"]:
        s = _capitalize(s, exc, cfg["lang"])
    return _restore(s, spans)


# ───────────────────────── Плагин ─────────────────────────

class GramotnostPlugin(BasePlugin):
    def on_plugin_load(self):
        self.add_on_send_message_hook()
        self.logger.info("Грамотность загружена")

    # ----- чтение настроек -----
    def _b(self, key: str, default: bool) -> bool:
        return bool(self.get_setting(key, default))

    def _i(self, key: str, default: int) -> int:
        try:
            return int(self.get_setting(key, default))
        except Exception:
            return default

    def _s(self, key: str, default: str = "") -> str:
        v = self.get_setting(key, default)
        return v if isinstance(v, str) else default

    def _config(self) -> Dict[str, Any]:
        return {
            "lang": self._i("lang", 0),
            "min_chars": max(0, self._i("min_chars", 3)),
            "typos": self._b("typos", True),
            "repeats": self._b("repeats", False),
            "online": self._i("online", 0),
            "timeout": TIMEOUTS[min(max(self._i("timeout", 1), 0), len(TIMEOUTS) - 1)],
            "lt_spelling": self._b("lt_spelling", True),
            "lt_punct": self._b("lt_punct", True),
            "lt_grammar": self._b("lt_grammar", False),
            "spacing": self._b("spacing", True),
            "commas": self._b("commas", True),
            "questions": self._b("questions", True),
            "period_mode": self._i("period_mode", 1),
            "capitalize": self._b("capitalize", True),
            "exceptions": _parse_words(self._s("exceptions")),
            "replacements": _parse_pairs(self._s("replacements")),
        }

    # ----- вспомогательное -----
    @staticmethod
    def _has_entities(params: Any) -> bool:
        ents = getattr(params, "entities", None)
        if ents is None:
            return False
        try:
            return len(ents) > 0
        except Exception:
            try:
                return ents.size() > 0
            except Exception:
                return False

    @staticmethod
    def _is_secret_chat(params: Any) -> bool:
        try:
            from org.telegram.messenger import DialogObject
            peer = getattr(params, "peer", None)
            return peer is not None and bool(DialogObject.isEncryptedDialog(int(peer)))
        except Exception:
            return False

    def _online(self, text: str, cfg: Dict[str, Any]) -> str:
        try:
            return online_fix(text, cfg)
        except Exception as e:  # нет сети, таймаут, ошибка сервиса — отправляем без онлайн-правок
            self.logger.debug(f"online check skipped: {e}")
            return text

    def _notify(self, message: str):
        try:
            from android_utils import run_on_ui_thread
            from ui.bulletin import BulletinHelper
            run_on_ui_thread(lambda: BulletinHelper.show_info(message))
        except Exception:
            pass

    # ----- хук отправки -----
    def on_send_message_hook(self, account: int, params: Any) -> HookResult:
        result = HookResult()
        try:
            if not self._b("enabled", True):
                return result
            text = getattr(params, "message", None)
            if not isinstance(text, str) or not text:
                return result

            prefix = self._s("skip_prefix", "~")
            if prefix and text.startswith(prefix):
                rest = text[len(prefix):]
                if rest.strip():
                    params.message = rest
                    result.strategy = HookStrategy.MODIFY
                    result.params = params
                return result

            if self._b("skip_formatted", True) and self._has_entities(params):
                return result

            cfg = self._config()
            if cfg["online"] and self._is_secret_chat(params):
                cfg["online"] = 0
            new_text = fix_text(text, cfg, self._online if cfg["online"] else None)
            if new_text != text and new_text.strip():
                params.message = new_text
                result.strategy = HookStrategy.MODIFY
                result.params = params
                if self._b("notify", False):
                    self._notify("Грамотность: текст исправлен")
        except Exception:
            self.logger.exception("Грамотность: ошибка обработки, сообщение уйдёт как есть")
            return HookResult()
        return result

    # ----- настройки -----
    def _on_test(self, value: str):
        try:
            cfg = self._config()
            cfg["online"] = 0  # проверка здесь — только офлайн
            self._notify(fix_text(value, cfg, None) or "—")
        except Exception:
            self.logger.exception("Грамотность: тест не удался")

    def create_settings(self) -> List[Any]:
        return [
            Header(text="Основное"),
            Switch(key="enabled", text="Включить плагин", default=True,
                   subtext="Исправляет исходящие сообщения перед отправкой"),
            Selector(key="lang", text="Язык текста", default=0,
                     items=["Только русский", "Русский + английский"]),
            Input(key="skip_prefix", text="Префикс «отправить как есть»", default="~",
                  subtext="Сообщение, начатое с этого символа, уйдёт без правок (сам символ удалится). Пусто — выключено"),
            Input(key="min_chars", text="Минимальная длина сообщения", default="3",
                  subtext="Более короткие сообщения не трогаю"),
            Switch(key="skip_formatted", text="Не трогать сообщения с форматированием", default=True,
                   subtext="Жирный, ссылки и т. п. — чтобы не сломать разметку"),
            Switch(key="notify", text="Показывать уведомление об исправлении", default=False),

            Header(text="Орфография"),
            Switch(key="typos", text="Частые опечатки (офлайн)", default=True,
                   subtext="«незнаю» → «не знаю», «пожалуста» → «пожалуйста», «чтото» → «что-то»"),
            Switch(key="repeats", text="Убирать повторы слов", default=False,
                   subtext="«это это» → «это»"),
            Selector(key="online", text="Онлайн-проверка орфографии", default=0,
                     items=["Выкл. (текст не покидает телефон)", "Яндекс.Спеллер", "LanguageTool"]),
            Divider(text="Онлайн-режимы отправляют текст сообщения на сервер сервиса и задерживают отправку "
                         "до таймаута. В секретных чатах не используются."),
            Selector(key="timeout", text="Таймаут сети", default=1, items=["1 сек", "2 сек", "3 сек", "5 сек"]),
            Switch(key="lt_spelling", text="LanguageTool: орфография", default=True),
            Switch(key="lt_punct", text="LanguageTool: пунктуация", default=True),
            Switch(key="lt_grammar", text="LanguageTool: грамматика", default=False),

            Header(text="Пунктуация и оформление"),
            Switch(key="spacing", text="Пробелы вокруг знаков", default=True,
                   subtext="Лишние пробелы, пробел после запятой, «слово ,слово»"),
            Switch(key="commas", text="Расставлять запятые", default=True,
                   subtext="Перед «а», «но», «что», «чтобы», «если», «который» и после вводных слов"),
            Switch(key="questions", text="Ставить вопросительный знак", default=True,
                   subtext="Если предложение начинается с вопросительного слова"),
            Selector(key="period_mode", text="Точка в конце", default=1,
                     items=["Не ставить", "Только в длинных (от 4 слов)", "Всегда"]),
            Switch(key="capitalize", text="Заглавная буква в начале предложений", default=True),

            Header(text="Свои правила"),
            Divider(text="Слова-исключения: по одному в строке (или через запятую). Их не трогаю."),
            EditText(key="exceptions", hint="Например: бро, ахах, имя друга", default="",
                     multiline=True, max_length=3000),
            Divider(text="Свои замены: «неправильно=правильно», по одной паре в строке."),
            EditText(key="replacements", hint="щас=сейчас", default="",
                     multiline=True, max_length=3000),

            Header(text="Проверка"),
            Input(key="test_text", text="Проверить текст", default="",
                  subtext="Введите фразу — покажу результат (только офлайн-правила)",
                  on_change=self._on_test),
        ]
