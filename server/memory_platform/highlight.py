"""The part of a text that a search matched, in pieces that say which ones to mark (T-03 of search-and-worker).

It works on the final hits only, over the text that the search has already read, and it keeps nothing. PostgreSQL gives the root of each word, with the dictionaries of the
search itself: a word is marked when it or its root is one of the query, so «casa» does not mark «castillo». Pieces and not positions: Python counts characters and a browser
counts UTF-16 units, and an emoji before the match would move the mark.
"""
from collections import Counter
import re
import time
import unicodedata

QUERY_WORDS = 64  # the same as `lexical_query`
MAX_TEXT = 100_000  # characters looked at in one text: the most that a memory has
MAX_ALL = 1_000_000  # and in all the hits of a search: with many long ones, less of each
MAX_FOUND = 500  # candidates of one text for each word of the query
MAX_WORDS = 2_000  # different words that are asked to the database
WINDOW, LEAD = 300, 60  # characters shown, and how many of them go before the first match
SAME_ROOT = """SELECT w.word,ts_lexize('spanish_stem',w.word) AS es,ts_lexize('english_stem',w.word) AS en FROM unnest(%s::text[]) AS w(word)"""
WORD = re.compile(r'[^\W_]+')


def _plain():
    """Each accented letter of Latin and its lower case without accent, one character for another: the positions of the folded text are those of the original."""
    table = {}
    for code in range(0xC0, 0x250):
        base = unicodedata.normalize('NFD', chr(code))[0].lower()
        if len(base) == 1 and base != chr(code):
            table[chr(code)] = base
    return table


PLAIN = _plain()
ACCENTED = re.compile('['+''.join(PLAIN)+']')


def fold(text):
    plain = ACCENTED.sub(lambda match: PLAIN[match.group()], text)
    lower = plain.lower()
    return lower if len(lower) == len(text) else ''.join(one if len(one := char.lower()) == 1 else char for char in plain)


def roots(store, words):
    """`{word: its roots}` in Spanish and in English. An empty set is a word that the search leaves out («de», «the»)."""
    with store.transaction() as c:
        rows = c.execute(SAME_ROOT, (list(words),)).fetchall()
    return {row['word']: set() if row['es'] == [] or row['en'] == [] else {*(row['es'] or ()), *(row['en'] or ())} for row in rows}


class Query:
    """The words of a search and what each one looks like in a text."""

    def __init__(self, q, given):
        asked = list(dict.fromkeys(WORD.findall(fold(q))))[:QUERY_WORDS]
        full = [word for word in asked if given.get(word)]
        self.words = full or asked  # a query of only empty words («de la») marks them as they are
        self.roots = {word: given.get(word) or set() for word in self.words}
        starts = {(shortest := min((*self.roots[word], word), key=len))[:max(3, len(shortest)-1)] for word in self.words}  # one letter less: «studi» is the root of «study»
        self.starts = [start for start in starts if not any(start != other and start.startswith(other) for other in starts)]

    def candidates(self, folded):
        """The words of the text that start as one of the query, in order. `str.find` goes over 100,000 characters some twenty times faster than a pattern."""
        found = []
        for start in self.starts:
            at, seen = folded.find(start), 0
            while at >= 0 and seen < MAX_FOUND:
                if not at or folded[at-1] == '_' or not folded[at-1].isalnum():
                    word = WORD.match(folded, at)
                    if word:
                        found.append((at, word.end(), word.group()))
                        seen, at = seen+1, word.end()-1
                at = folded.find(start, at+1)
        return sorted(found)[:4*MAX_FOUND]

    def meant(self, word, given):
        """The words of the query that this one of the text is."""
        return {asked for asked in self.words if word == asked or self.roots[asked] & given.get(word, set())}


def pieces(text, marks, start=0, end=None):
    """`text[start:end]` in pieces, with `match` in the marked ones. Put together they are the text as it is."""
    end, out, at = len(text) if end is None else end, [], start
    for first, last in marks:
        if first < start or last > end:
            continue
        if first > at:
            out.append({'text': text[at:first]})
        out.append({'text': text[first:last], 'match': True})
        at = last
    if at < end:
        out.append({'text': text[at:end]})
    return out


def window(text, marks):
    """Where the part to show starts and ends: the one with the most different words of the query, then with the most matches, then the first."""
    best, chosen, inside, last = (0, 0), marks[0][0], Counter(), 0
    for index, (first, end, meant) in enumerate(marks):  # one pass: `inside` has the words of the matches from `index` to `last`
        while last < len(marks) and (last <= index or marks[last][1] <= first+WINDOW-LEAD):
            inside.update(marks[last][2])
            last += 1
        score = (len(inside), last-index)
        if score > best:
            best, chosen = score, first
        inside.subtract(meant)
        for word in meant:
            if not inside[word]:
                del inside[word]
    start = max(0, chosen-LEAD)
    end = min(len(text), max(start+WINDOW, next((last for first, last, _ in marks if first == chosen), 0)))
    start = max(0, min(start, end-WINDOW))
    if start:  # do not start nor end in the middle of a word, unless the word is longer than what is before the match
        space = re.search(r'\s', text[start:chosen])
        start = start+space.end() if space else start
    if end < len(text):
        space = re.search(r'\s\S*$', text[chosen:end])
        end = chosen+space.start() if space and space.start() else end
    return start, end


def shares(lengths, total):
    """How much is looked at in each text so that all together stay within `total`: the short ones whole, and the long ones what is left, in equal parts."""
    out, left = [0]*len(lengths), total
    for done, place in enumerate(sorted(range(len(lengths)), key=lengths.__getitem__)):
        out[place] = min(lengths[place], left//(len(lengths)-done))
        left -= out[place]
    return out


def highlights(store, q, hits, until=None):
    """One `highlight` for each hit, or None for the last ones when `time.monotonic()` gets to `until`. `hits`: `{'title', 'content', 'excerpt', 'more'}`; `excerpt` is what is shown when no word
    matches, and `more` whether there is text before and after it."""
    asked = list(dict.fromkeys(WORD.findall(fold(q))))[:QUERY_WORDS]
    query = Query(q, roots(store, asked) if asked else {})
    # To look for the words is what takes long. It has part of the time, and what it finds is always finished: otherwise a slow machine would do the work and give nothing.
    now = time.monotonic() if until is not None else 0
    stop, read, found = until is not None and now+(until-now)*0.6, [], []
    for hit, looked in zip(hits, shares([min(len(hit['content']), MAX_TEXT) for hit in hits], MAX_ALL)):
        if until is not None and time.monotonic() > stop:
            break
        read.append((hit, hit['title'], hit['content'][:looked]))
        found.append((query.candidates(fold(hit['title'])), query.candidates(fold(read[-1][2]))))
    words = {word for pair in found for some in pair for _, _, word in some}
    unknown = [word for word in words if word not in query.roots][:MAX_WORDS]
    given = {**(roots(store, unknown) if unknown else {}), **query.roots}
    meant = {word: query.meant(word, given) for word in words if word in given}  # one that nobody gave the roots of is none of the query: `query.roots` has those
    out = []
    for (hit, title, content), (in_title, in_content) in zip(read, found):
        titled, marked = ([(first, last, meant[word]) for first, last, word in some if meant.get(word)] for some in (in_title, in_content))
        answer = {'title': pieces(title, [mark[:2] for mark in titled])}
        if marked:
            start, end = window(content, marked)
            answer.update(text=pieces(content, [mark[:2] for mark in marked], start, end), before=start > 0, after=end < len(hit['content']))
        else:
            shown = hit['excerpt'][:WINDOW]
            before, after = hit['more']
            answer.update(text=[{'text': shown}] if shown else [], before=before, after=after or len(shown) < len(hit['excerpt']))
        out.append(answer)
    return out+[None]*(len(hits)-len(out))
