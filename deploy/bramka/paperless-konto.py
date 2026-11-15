# Paperless: read-only account `bramka` for the agent read-only gate (HOM-233; copy of
# deploy/paperless/mcp-schemat.py with another account and workflow). Run from CT 103:
#   ssh docker 'cd /opt/paperless && docker compose exec -T webserver python3 manage.py shell' < deploy/bramka/paperless-konto.py
# Idempotent: creates missing items only. The account's permissions are reset to PERMS on every run,
# so a permission added by hand in the UI disappears here (read-only stays read-only).
# The owner writes the token into CT 108 /etc/bramka/bramka.env (docs/bramka-podgladu.md, „Wdrożenie”).
from django.contrib.auth.models import Permission, User
from documents.models import Document, Workflow, WorkflowAction, WorkflowTrigger
from guardian.shortcuts import assign_perm

ACCOUNT = "bramka"
# View only. No change_*, add_*, delete_*; no mail, workflows, users, share links or tasks.
PERMS = ["view_document", "view_note", "view_tag", "view_correspondent", "view_documenttype",
         "view_customfield", "view_storagepath", "view_savedview"]
WORKFLOW = "Bramka agentów: podgląd dokumentów"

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

# ... and on every new one (same pattern as the Homepage and terminy accounts; view only).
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

print("perms", sorted(user.user_permissions.values_list("codename", flat=True)))
