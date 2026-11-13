# Paperless: account `dopasowanie` for linking mail documents to Firefly III (HOM-171), plus the back link
# to the transaction (HOM-225): custom field `Firefly` (URL), tag `firefly` and the list „Firefly: dokumenty z transakcją”,
# plus the document-link field `Ta sama transakcja`: documents of one transaction link each other (HOM-237).
# Run in CT 101:
#   docker compose -f /opt/paperless/docker-compose.yml exec -T webserver python3 manage.py shell < dopasowanie-schemat.py
# Idempotent: creates missing items only. The account's permissions are reset to PERMS on every run,
# so a permission added by hand in the UI disappears here. Existing field, tag and view stay untouched.
# The token goes to /opt/firefly/sekrety/paperless-dopasowanie (deploy/firefly/README.md, „Dokumenty z poczty”).
import json

from django.contrib.auth.models import Permission, User
from documents.models import (CustomField, Document, MatchingModel, SavedView, SavedViewFilterRule, Tag,
                              Workflow, WorkflowAction, WorkflowTrigger)
from guardian.shortcuts import assign_perm

ACCOUNT = "dopasowanie"
# dokumenty.py looks a file up by its original name, and on a linked document sets only the empty field
# `Firefly`, adds the tag `firefly` and adds links to `Ta sama transakcja` (bulk_edit). change_document covers documents without an owner
# (all mail documents); documents owned by another account stay view only. No delete, no creation.
PERMS = ["view_document", "change_document", "view_customfield", "view_tag"]
WORKFLOW = "Dopasowanie: podgląd dokumentów"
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

user = User.objects.filter(username=ACCOUNT).first()
if user:
    print(f"exists  user {ACCOUNT}")
else:
    user = User.objects.create(username=ACCOUNT)
    user.set_unusable_password()  # token only, no login through the web page
    user.save()
    print(f"created user {ACCOUNT}")
if user.is_superuser or user.is_staff:
    user.is_superuser = user.is_staff = False
    user.save()
    print("removed superuser/staff")
perms = Permission.objects.filter(codename__in=PERMS, content_type__app_label="documents")
missing = set(PERMS) - set(perms.values_list("codename", flat=True))
if missing:
    raise SystemExit(f"unknown permissions: {sorted(missing)}")
user.user_permissions.set(perms)
user.groups.clear()

# Documents added by another account are private: give the account view on each existing one ...
owned = Document.objects.filter(owner__isnull=False).exclude(owner=user)
for doc in owned:
    assign_perm("view_document", user, doc)
print(f"granted view on {owned.count()} owned documents")

# ... and on every new one (same pattern as the ha, terminy and mcp accounts; view only).
if Workflow.objects.filter(name=WORKFLOW).exists():
    print(f"exists  workflow {WORKFLOW}")
else:
    trigger = WorkflowTrigger.objects.create(
        type=WorkflowTrigger.WorkflowTriggerType.DOCUMENT_ADDED, sources=["1", "2", "3", "4"],
        filter_filename="*")
    action = WorkflowAction.objects.create(type=WorkflowAction.WorkflowActionType.ASSIGNMENT)
    action.assign_view_users.add(user)
    workflow = Workflow.objects.create(name=WORKFLOW, order=0, enabled=True)
    workflow.triggers.add(trigger)
    workflow.actions.add(action)
    print(f"created workflow {WORKFLOW}")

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
print("field", field.id, "perms", sorted(user.user_permissions.values_list("codename", flat=True)))
