# Paperless: schema for linking mail documents to Firefly III (HOM-171): the back link to the transaction
# (HOM-225): custom field `Firefly` (URL), tag `firefly` and the list „Firefly: dokumenty z transakcją”,
# plus the document-link field `Ta sama transakcja`: documents of one transaction link each other (HOM-237).
# The account `dopasowanie` comes from konto-podgladu.py (KONTO=dopasowanie, HOM-629). Run in CT 101:
#   cd /opt/paperless && docker compose exec -T -e KONTO=dopasowanie webserver python3 manage.py shell < konto-podgladu.py
#   cd /opt/paperless && docker compose exec -T webserver python3 manage.py shell < dopasowanie-schemat.py
# Idempotent: creates missing items only. Existing field, tag and view stay untouched.
# The token goes to /opt/firefly/sekrety/paperless-dopasowanie (.ai/modules/firefly/kod/README.md, „Dokumenty z poczty”).
import json

from django.contrib.auth.models import User
from documents.models import CustomField, MatchingModel, SavedView, SavedViewFilterRule, Tag

FIELD = "Firefly"
LINKS = "Ta sama transakcja"
TAG = ("firefly", "#e8a33d")
VIEW = "Firefly: dokumenty z transakcją"

field = CustomField.objects.filter(name__iexact=FIELD).first()
if field:
    print(f"exists  field {FIELD}")
else:
    field = CustomField.objects.create(name=FIELD, data_type="url")
    print(f"created field {FIELD}")
# Paperless keeps a documentlink field symmetric: linking A to B also links B to A.
if CustomField.objects.filter(name__iexact=LINKS).exists():
    print(f"exists  field {LINKS}")
else:
    CustomField.objects.create(name=LINKS, data_type="documentlink")
    print(f"created field {LINKS}")
if Tag.objects.filter(name__iexact=TAG[0]).exists():
    print(f"exists  tag {TAG[0]}")
else:
    Tag.objects.create(name=TAG[0], color=TAG[1], matching_algorithm=MatchingModel.MATCH_NONE)
    print(f"created tag {TAG[0]}")

# A list for the owner: documents linked to a transaction, with the link as a column.
admin = User.objects.filter(is_superuser=True).order_by("id").first()
if SavedView.objects.filter(name=VIEW).exists():
    print(f"exists  view {VIEW}")
elif admin:
    view = SavedView.objects.create(
        owner=admin, name=VIEW, sort_field="created", sort_reverse=True,
        display_fields=["title", "created", "correspondent", "tag", f"custom_field_{field.id}"])
    # 42 = "custom fields query" (SavedViewFilterRule.rule_type choices, Paperless 3.4)
    SavedViewFilterRule.objects.create(saved_view=view, rule_type=42,
                                       value=json.dumps(["AND", [[field.id, "exists", True]]]))
    print(f"created view {VIEW}")
print("field", field.id)
