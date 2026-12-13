"""Finds passages by their words, in English and Chinese. The text is compared directly: Chinese has no spaces, and many
of its words have only two characters."""
import math
import re

MOST = 5
LEAST_SHARE = 0.34  # of the weight of the question
USUAL = frozenset("""a about after an and any are as at be been before by can could did do does for from had has have how i if in
into is it its may me more most must my need no not of off on or our out please should show so some tell than that the their them
then there these they this to up us use was we were what when where which who why will with would you your""".split())
USUAL_PAIRS = frozenset("""什么 怎么 怎样 如何 为什 多少 多久 哪些 哪个 是否 可以 应该 需要 一个 我们 他们 这个 那个 的时 时候 以及 或者
请问 有没 没有 之前 之后""".split())
PARTICLES = frozenset("的了吗呢吧是在和与或把被将为对从到要会能有时个")


def stem(word):
    for end in ("ings", "ing", "ies", "es", "ed", "s"):
        if word.endswith(end) and len(word) - len(end) >= 3:
            return word[:-len(end)] + ("y" if end == "ies" else "")
    return word.rstrip("e") if len(word) > 4 else word


def words(text):
    """The words of a question: English ones by their stem, Chinese ones as pairs of characters."""
    found = {stem(word) for word in re.findall(r"[a-z0-9]+(?:[-.][a-z0-9]+)*", text.lower()) if word not in USUAL and len(word) > 1}
    for run in re.findall(r"[\u4e00-\u9fff]+", text):
        parts = [run] if len(run) == 1 else re.split("|".join(sorted(USUAL_PAIRS)), run)  # no pair across a usual word
        pairs = {part[place:place + 2] for part in parts for place in range(max(1, len(part) - 1))}
        found |= {pair for pair in pairs if len(pair) == min(2, len(run)) and not set(pair) & PARTICLES}
    return found


def _has(word, text, stems):
    return word in text if "\u4e00" <= word[0] <= "\u9fff" else word in stems


def find(question, passages, more=()):
    """The passages that fit best, the best first. more: other wordings of the question. Each one is searched by itself."""
    prepared = [(passage, passage["words"], {stem(word) for word in re.findall(
        r"[a-z0-9]+(?:[-.][a-z0-9]+)*", passage["words"].lower())}, passage["title"], ) for passage in passages]
    best = {}
    for wording in (question, *more):
        wanted = words(wording)
        weights = {word: math.log(1 + len(prepared) / (1 + sum(_has(word, text, stems) for _, text, stems, _ in prepared)))
                   for word in wanted}
        for word in wanted:  # a pair of characters that is found nowhere is often the end of one word and the start of the next
            if "\u4e00" <= word[0] <= "\u9fff" and not any(word in text for _, text, _, _ in prepared):
                weights[word] /= 3
        total = sum(weights.values())
        for place, (passage, text, stems, title) in enumerate(prepared):
            hits = [word for word in wanted if _has(word, text, stems)]
            share = sum(weights[word] for word in hits) / total if total else 0
            if share >= LEAST_SHARE:
                named = sum(weights[word] for word in hits if _has(word, title, words(title))) / total
                best[place] = max(best.get(place, 0), share + named / 2)
    return [passages[place] for place in sorted(best, key=lambda place: (-best[place], place))[:MOST]]
