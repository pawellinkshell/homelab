# Paperless: service account with fixed permissions and a view workflow for new documents (HOM-629;
# replaces the copies ha-schemat.py, mcp-schemat.py, paperless-konto.py and the account
# part of dopasowanie-schemat.py). The env variable KONTO picks a profile from PROFILES below.
# Run in CT 101 (agent from CT 103: ssh docker '<command>' < .ai/modules/paperless/kod/konto-podgladu.py):
#   cd /opt/paperless && docker compose exec -T -e KONTO=ha webserver python3 manage.py shell < konto-podgladu.py
# Idempotent: creates missing items only. The account's permissions are reset to the profile on every run,
# so a permission added by hand in the UI disappears here. An existing workflow only gets the change user added (CHANGE profiles).
# Tokens are created separately: .ai/modules/paperless/kod/README.md („Home Assistant”, „Serwer MCP”),
# .ai/modules/firefly/kod/README.md („Dokumenty z poczty”), .ai/platform/engine/bramka/kod/README.md („Wdrożenie”).
import os

from django.contrib.auth.models import Permission, User
from documents.models import Document, Workflow, WorkflowAction, WorkflowTrigger
from guardian.shortcuts import assign_perm

VIEW_ALL = ["view_document", "view_note", "view_tag", "view_correspondent", "view_documenttype",
            "view_customfield", "view_storagepath", "view_savedview"]
PROFILES = {
    # Home Assistant integration paperless_ngx (HOM-164). Counters only: HA reads /api/statistics and
    # /api/remote_version. No staff: the diagnostic sensors (/api/status) stay unavailable on purpose.
    "ha": (["view_document", "view_tag", "view_correspondent", "view_documenttype"],
           "Home Assistant: podgląd liczników"),
    # MCP server (HOM-165). View only: no change_*, add_*, delete_*; no mail, workflows, users,
    # share links or tasks.
    "mcp": (VIEW_ALL, "MCP: podgląd dokumentów"),
    # Agent read-only gate in CT 108 (HOM-233). Same view-only list as mcp.
    "bramka": (VIEW_ALL, "Bramka agentów: podgląd dokumentów"),
    # Firefly III linking (HOM-171, HOM-225, HOM-237): dokumenty.py sets only the empty field `Firefly`,
    # the tag `firefly` and links in `Ta sama transakcja` (bulk_edit). change_document alone covers only
    # documents without an owner; mail documents have one (HOM-1969), so CHANGE accounts also get change
    # on each owned document and in the workflow (without it link_contracts skips every new contract).
    # Field, tag and saved view: dopasowanie-schemat.py.
    "dopasowanie": (["view_document", "change_document", "view_customfield", "view_tag"],
                    "Dopasowanie: podgląd dokumentów"),
    # Deadline sidecar `terminy` (HOM-163): change documents (custom fields, and since HOM-166 title,
    # type, correspondent, tags and notes; only empty things, see uzupelnij.py), create correspondents.
    # No delete, no tag or type creation, no settings. Fields and tags: terminy-schemat.py.
    "terminy": (["view_document", "change_document", "view_customfield", "view_documenttype", "view_tag",
                 "view_correspondent", "add_correspondent", "view_note", "add_note"],
                "Terminy: dostęp do dokumentów"),
}

ACCOUNT = os.environ.get("KONTO", "")
if ACCOUNT not in PROFILES:
    raise SystemExit(f"KONTO={ACCOUNT!r}: expected one of {sorted(PROFILES)}")
PERMS, WORKFLOW = PROFILES[ACCOUNT]
CHANGE = "change_document" in PERMS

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
before = set(user.user_permissions.values_list("codename", flat=True))
user.user_permissions.set(perms)
user.groups.clear()
print("perms unchanged" if before == set(PERMS) else f"perms reset (were {sorted(before)})")

# Documents added by another account are private: give the account view on each existing one ...
owned = Document.objects.filter(owner__isnull=False).exclude(owner=user)
for doc in owned:
    assign_perm("view_document", user, doc)
    if CHANGE:
        assign_perm("change_document", user, doc)
print(f"granted {'view+change' if CHANGE else 'view'} on {owned.count()} owned documents")

# ... and on every new one (same pattern as the Homepage account).
existing = Workflow.objects.filter(name=WORKFLOW).first()
if existing:
    print(f"exists  workflow {WORKFLOW}")
    if CHANGE:
        for action in existing.actions.all():
            action.assign_change_users.add(user)
        print("workflow assigns change too")
else:
    trigger = WorkflowTrigger.objects.create(
        type=WorkflowTrigger.WorkflowTriggerType.DOCUMENT_ADDED, sources=["1", "2", "3", "4"],
        filter_filename="*")
    action = WorkflowAction.objects.create(type=WorkflowAction.WorkflowActionType.ASSIGNMENT)
    action.assign_view_users.add(user)
    if CHANGE:
        action.assign_change_users.add(user)
    workflow = Workflow.objects.create(name=WORKFLOW, order=0, enabled=True)
    workflow.triggers.add(trigger)
    workflow.actions.add(action)
    print(f"created workflow {WORKFLOW}")

print("perms", sorted(user.user_permissions.values_list("codename", flat=True)))
