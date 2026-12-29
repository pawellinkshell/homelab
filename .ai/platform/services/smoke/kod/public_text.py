"""Content filter for text a script publishes on GitHub (HOM-2029): the repo is public.

findings(text) names amounts of money, bank account numbers and contract numbers by kind and line
number, never the value, so its result may be printed, logged and published. A script that creates or
edits a PR refuses and sends nothing; an automatic comment or status goes out as `safe(text)`: a
notice instead of the text, so its state stays visible. Standard library only: smoke/kod keeps a copy
(test_instalacja.py compares them).
"""
import re

AMOUNT, ACCOUNT, CONTRACT = "kwota", "numer rachunku", "numer umowy"

_SP = "[ \u00a0\u202f]"  # space, no-break space, narrow no-break space
# Every repeat is bounded: an open one makes the time quadratic, and a PR text has up to 65 000 characters.
_NUMBER = rf"(?<![\w.,/-])\d{{1,3}}(?:{_SP}\d{{3}}){{1,6}}(?:[.,]\d+)?(?!\d)|(?<![\w/])\d(?:[\d.,']{{0,30}}\d)?"
# USD and `$` pass on purpose: here only the cost of agent runs is in USD, and every review comment has one.
_CODE = r"(?:PLN|EUR|GBP|CHF)(?![A-Za-z])"
_SUFFIX = rf"(?:{_CODE}|(?:zł|zl)(?!\w)|złot(?:y|e|ych|ego|ym)(?!\w)|euro(?!\w)|[€£])"
_AMOUNTS = re.compile(
    rf"(?P<a>{_NUMBER})[*_`]{{0,3}}(?:{_SP}|&nbsp;){{0,9}}(?:(?:tys\.?|mln|k){_SP}{{0,9}})?\n?{_SP}{{0,9}}[*_`]{{0,3}}{_SUFFIX}"
    rf"|(?<![A-Za-z])(?:{_CODE}|[€£]){_SP}{{0,9}}[*_`]{{0,3}}(?P<b>\d(?:[\d.,']{{0,30}}\d)?)", re.I)
# Polish account number: 26 digits in one run or grouped 2+4x6 with one kind of separator.
_NRB = re.compile(r"(?<![0-9A-Za-z])(?:PL ?)?(\d{2}([ \u00a0\u202f-]?)\d{4}(?:\2\d{4}){5})(?![0-9A-Za-z])")
_IBAN = re.compile(rf"(?<![0-9A-Za-z])[A-Z]{{2}}\d{{2}}(?:{_SP}?[A-Z0-9]{{4}}){{2,7}}(?:{_SP}?[A-Z0-9]{{1,3}})?(?![0-9A-Za-z])")
_WORD = r"(?:umow\w*|kontrakt\w*|polis(?:a|y|ę|ą|ie)|contracts?|agreements?)"
_NO = r"(?:nr|numer\w*|number|no\.)"
_GAP = r"[\s:.|*_`„\"]{1,8}"
_TOKEN = r"((?=(?:(?:[^\W\d]|[/.-])*\d){4})(?!HOM-|\d{4}-\d\d-\d\d(?!\d)|\d\d?\.\d\d?\.\d{4}(?!\d))[A-Za-z0-9][\w/.-]*)"
_CONTRACTS = re.compile(
    rf"\b{_WORD}\b[^\n.;|]{{0,40}}?\b{_NO}{_GAP}{_TOKEN}"
    rf"|\b{_NO}\s+{_WORD}(?:{_SP}\w+){{0,3}}?{_GAP}{_TOKEN}", re.I)
# Without „nr”: a contract word, a loan word or a lender, at most four words, then a run of 7 or more digits.
# The long run is what keeps dates, IP addresses, issue numbers and line ranges out.
_LENDER = r"(?:ikano|alior|bnp|santander|mbank|pko|pekao|velo|citi|ing)(?:bank)?(?:u|a|ze|em|owi)?"
_LOAN = r"(?:kredyt[^\W\d_]*|pożycz(?:ka|ki|kę|ką|ce|ek)|loans?|umow[^\W\d_]*|kontrakt[^\W\d_]*|polis(?:a|y|ę|ą|ie)|contracts?|agreements?)"
_NOT_RUN = r"(?!(?:runs?|jobs?|commits?|sha|head|main|since|przebieg\w*)(?!\w))"
_DATE = r"20[0-4]\d(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])(?:\d{4}|\d{6})?(?!\d)"  # also the start of a backup stamp
_LONG = (rf"(?<!@)(?-i:(?:[A-Z0-9]{{1,8}}[/-])?[A-Z]{{0,4}}(?!{_DATE})\d{{7,}}"
         r"(?![^\W_])(?!-[0-9a-f]{4}-))")  # neither a git SHA nor a UUID
_BARE_CONTRACTS = re.compile(
    rf"(?<![^\W_])(?:{_LENDER}|{_LOAN})(?![^\W\d_])"
    rf"(?:[/._-]|(?:[^\w/.\n-]+{_NOT_RUN}[\w/.-]+){{0,4}}?[^\w/.\n-]+){_LONG}", re.I)


def _mod97(iban):
    """True for a valid IBAN checksum; int(c, 36) maps A to 10 and Z to 35."""
    return int("".join(str(int(c, 36)) for c in iban[4:] + iban[:4])) % 97 == 1


def _iban(text):
    """A trailing upper-case word may be read as a last group, so shorter readings are tried too."""
    groups = re.split(_SP, text)
    return any(len(s) >= 15 and _mod97(s) for s in ("".join(groups[:n]) for n in range(len(groups), 0, -1)))


def _spans(text):
    for m in _AMOUNTS.finditer(text):
        if re.search("[1-9]", m.group("a") or m.group("b")):  # „0 zł” says nothing about the owner
            yield AMOUNT, m.start()
    for m in _NRB.finditer(text):
        if _mod97("PL" + re.sub(r"\D", "", m.group(1))):
            yield ACCOUNT, m.start()
    for m in _IBAN.finditer(text):
        if _iban(m.group(0)):
            yield ACCOUNT, m.start()
    for pattern in (_CONTRACTS, _BARE_CONTRACTS):
        for m in pattern.finditer(text):
            yield CONTRACT, m.start()


def findings(text):
    """[(kind, line number)] in line order, one per kind and line."""
    text = text or ""
    return sorted({(kind, text.count("\n", 0, at) + 1) for kind, at in _spans(text)}, key=lambda f: (f[1], f[0]))


def describe(found):
    """„kwota (wiersz 3), numer umowy (wiersz 7)”: at most three, to fit a commit status."""
    more = " i %d więcej" % (len(found) - 3) if len(found) > 3 else ""
    return ", ".join("%s (wiersz %d)" % f for f in found[:3]) + more


def safe(text, before="", after=""):
    """The text unchanged, or a notice in its place between the script's own `before` and `after`."""
    found = findings(text)
    return before + "Treść wstrzymana (HOM-2029): " + describe(found) + after if found else text
