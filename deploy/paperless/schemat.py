# Paperless document schema (HOM-107): document types and tags approved by the owner 2026-11-09.
# Run in CT 101:
#   docker compose -f /opt/paperless/docker-compose.yml exec -T webserver python3 manage.py shell < schemat.py
# Idempotent: creates missing items only. Existing items (also ones the owner edited in the UI) stay untouched.
# Matching: regex on the OCR text (case-insensitive) where a phrase is typical for the kind of
# document; "auto" (Paperless learns from the owner's corrections) where no phrase is reliable;
# none for state tags the owner sets by hand.
from django.contrib.auth.models import User
from documents.models import DocumentType, MatchingModel, SavedView, Tag, UiSettings

REGEX = MatchingModel.MATCH_REGEX
AUTO = MatchingModel.MATCH_AUTO
NONE = MatchingModel.MATCH_NONE

TYPES = [
    ("Faktura", REGEX, r"\bfaktura\s+(vat|nr|korygująca)\b|\binvoice\s+(no|number)\b"),
    ("Rachunek/paragon", REGEX, r"\bparagon\s+fiskalny\b|\brachunek\s+nr\b"),
    ("Umowa", REGEX, r"^\W*umowa\b|\bumowa\s+(nr|o|najmu|kupna|sprzedaży|zlecenia|dzierżawy|pożyczki|kredytu)\b"),
    ("Aneks", REGEX, r"\baneks\s+(nr\b|do\s+umowy)"),
    ("Wyciąg bankowy", REGEX, r"\bwyciąg\w*\s+(bankow\w*|z\s+rachunku|nr)\b"),
    ("Polisa", REGEX, r"\bpolis[aąy]\b"),
    ("Zaświadczenie", REGEX, r"\bzaświadczenie\b"),
    ("Decyzja/pismo urzędowe", AUTO, ""),
    ("PIT/podatki", REGEX, r"\bPIT-\d+\w*\b|\bzeznanie\s+podatkowe\b"),
    ("Dokumentacja medyczna", REGEX, r"\bkarta\s+informacyjna\b|\bwynik\w*\s+bada\w*|\bepikryza\b|\bopis\s+bada\w*"),
    ("Recepta/skierowanie", REGEX, r"\brecept[aęy]\b|\bskierowanie\b"),
    ("Gwarancja/instrukcja", REGEX, r"\bkarta\s+gwarancyjna\b|\binstrukcj\w*\s+(obsługi|użytkowania)\b|\buser\s+manual\b|\bwarranty\b"),
    ("Świadectwo/dyplom", REGEX, r"\bświadectwo\b|\bdyplom\w*\b"),
    ("Inne", NONE, ""),
]

TAGS = [
    # Areas
    ("dom", AUTO, ""),
    ("mieszkanie-media", REGEX, r"\benergi\w*\s+elektryczn\w*|\bpaliw\w*\s+gazow\w*|\bwod\w*\s+i\s+ściek\w*|\bdostęp\w*\s+do\s+internetu\b"),
    ("auto", REGEX, r"\bsamoch\w*|\bpojazd\w*|\bnumer\s+rejestracyjny\b|\bnr\s+rej\w*"),
    ("finanse", AUTO, ""),
    ("praca", REGEX, r"\bpracodawc\w*|\bumow\w*\s+o\s+prac\w*|\bświadectw\w*\s+pracy\b|\bPIT-11\b|\bpasek\s+wynagrodzeni\w*"),
    ("zdrowie", REGEX, r"\bpacjent\w*|\blekarz\w*|\bprzychodni\w*|\bNFZ\b"),
    ("ubezpieczenia", REGEX, r"\bubezpiecz\w*|\bpolis[aąy]\b"),
    ("urzędy", REGEX, r"\burz[ąę]d\w*\s+(skarbow|miasta|gminy|miejski|wojewódzki)\w*|\bstarostw\w*|\bZUS\b"),
    ("zakupy-gwarancje", REGEX, r"\bparagon\s+fiskalny\b|\bkarta\s+gwarancyjna\b"),
    ("edukacja", REGEX, r"\bszkoł\w*|\buczelni\w*|\bdyplom\w*|\bświadectw\w*\s+ukończenia\b|\bcertyfikat\w*"),
    # State (set by hand; skrzynka is the inbox tag every new document gets)
    ("skrzynka", NONE, ""),
    ("do-zapłaty", NONE, ""),
    ("do-zrobienia", NONE, ""),
    ("ważne", NONE, ""),
]

INBOX = "skrzynka"


def ensure(model, name, algorithm, match, **extra):
    obj = model.objects.filter(name__iexact=name).first()
    if obj:
        print(f"exists  {model.__name__} {name}")
        return
    model.objects.create(name=name, matching_algorithm=algorithm, match=match, is_insensitive=True, **extra)
    print(f"created {model.__name__} {name}")


for name, algorithm, match in TYPES:
    ensure(DocumentType, name, algorithm, match)
for name, algorithm, match in TAGS:
    ensure(Tag, name, algorithm, match, **({"is_inbox_tag": True} if name == INBOX else {}))
print("types", DocumentType.objects.count(), "tags", Tag.objects.count(), "inbox", list(Tag.objects.filter(is_inbox_tag=True).values_list("name", flat=True)))

# HOM-414: the owner's list by document date (newest first) on the dashboard and in the sidebar.
# Created once; afterwards the owner may change or hide it in the UI and the script leaves it.
VIEW = "Dokumenty wg daty"
admin = User.objects.filter(is_superuser=True).order_by("id").first()
if SavedView.objects.filter(name=VIEW).exists():
    print(f"exists  view {VIEW}")
elif admin:
    view = SavedView.objects.create(owner=admin, name=VIEW, sort_field="created", sort_reverse=True,
                                    display_fields=["title", "created", "correspondent", "documenttype", "tag"])
    # Paperless 3.x keeps dashboard/sidebar visibility in the user's UI settings
    ui, _ = UiSettings.objects.get_or_create(user=admin, defaults={"settings": {}})
    ustawienia = dict(ui.settings if isinstance(ui.settings, dict) else {})
    widoki = dict(ustawienia.get("saved_views") or {})
    for klucz in ("dashboard_views_visible_ids", "sidebar_views_visible_ids"):
        widoki[klucz] = sorted({int(i) for i in widoki.get(klucz) or [] if str(i).isdigit()} | {view.id})
    ustawienia["saved_views"] = widoki
    ui.settings = ustawienia
    ui.save(update_fields=["settings"])
    print(f"created view {VIEW} (dashboard + sidebar of {admin.username})")
