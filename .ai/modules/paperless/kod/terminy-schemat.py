# Paperless: custom fields, step tags, OCR workflow and view for deadlines from documents
# (HOM-163, Claude step HOM-166, OCR step HOM-167). The account `terminy` comes from
# konto-podgladu.py (KONTO=terminy, HOM-1959).
# Run in CT 101:
#   docker compose -f /opt/paperless/docker-compose.yml exec -T webserver python3 manage.py shell < terminy-schemat.py
# Idempotent: creates missing items only. Existing items (also ones the owner edited in the UI) stay untouched.
# The token for the account is created separately (.ai/modules/paperless/kod/README.md, „Terminy z dokumentów”).
import json

from django.contrib.auth.models import User
from documents.models import (CustomField, MatchingModel, SavedView, SavedViewFilterRule, Tag,
                              Workflow, WorkflowAction, WorkflowTrigger)

# Stable option ids: terminy.py still reads the id for each label from the API.
AKCJE = [("oplacic", "opłacić"), ("odnowic", "odnowić"), ("wypowiedziec", "wypowiedzieć"),
         ("odpowiedziec", "odpowiedzieć"), ("sprawdzic", "sprawdzić")]
FIELDS = [
    ("Termin", "date", {}),
    ("Akcja", "select", {"select_options": [{"id": i, "label": label} for i, label in AKCJE]}),
    ("Kwota", "monetary", {"default_currency": "PLN"}),
    ("Załatwione", "boolean", {}),
]
# Tags of the Claude step (HOM-166). Matching "none": only terminy.py and uzupelnij.py set them.
TAGS = [("do-claude", "#9e9e9e"), ("uzupełnione-claude", "#7e57c2"), ("do-decyzji", "#ff9800"),
        # OCR step (HOM-167): ocr-ai is set by the workflow below or by the owner, ocr_ai.py swaps it
        ("ocr-ai", "#26a69a"), ("ocr-ai-gotowe", "#00796b")]
WORKFLOW = "Terminy: dostęp do dokumentów"
# Tags ocr-ai at consumption: iPhone photos (IMG_*, *.heic; consume folder, API upload, web
# upload) and everything in the import folder consume/notatki. Paperless matches these
# patterns case-insensitively; triggers of one workflow are alternatives.
OCR_WORKFLOW = "OCR AI: zdjęcia i notatki"
OCR_TRIGGERS = [{"filter_filename": "IMG_*", "sources": ["1", "2", "4"]},
                {"filter_filename": "*.heic", "sources": ["1", "2", "4"]},
                {"filter_path": "*/notatki/*", "sources": ["1"]}]
VIEW = "Terminy otwarte"

ids = {}
for name, data_type, extra in FIELDS:
    field = CustomField.objects.filter(name__iexact=name).first()
    if field:
        print(f"exists  field {name}")
    else:
        field = CustomField.objects.create(name=name, data_type=data_type, extra_data=extra)
        print(f"created field {name}")
    ids[name] = field.id

for name, color in TAGS:
    if Tag.objects.filter(name__iexact=name).exists():
        print(f"exists  tag {name}")
    else:
        Tag.objects.create(name=name, color=color, matching_algorithm=MatchingModel.MATCH_NONE)
        print(f"created tag {name}")
# OCR step (HOM-167): which new documents get ocr-ai. Created once; the owner may edit it in the UI.
if Workflow.objects.filter(name=OCR_WORKFLOW).exists():
    print(f"exists  workflow {OCR_WORKFLOW}")
else:
    action = WorkflowAction.objects.create(type=WorkflowAction.WorkflowActionType.ASSIGNMENT)
    action.assign_tags.add(Tag.objects.get(name="ocr-ai"))
    workflow = Workflow.objects.create(name=OCR_WORKFLOW, order=1, enabled=True)
    for spec in OCR_TRIGGERS:
        workflow.triggers.add(WorkflowTrigger.objects.create(
            type=WorkflowTrigger.WorkflowTriggerType.CONSUMPTION, **spec))
    workflow.actions.add(action)
    print(f"created workflow {OCR_WORKFLOW}")

# A list for the owner: documents with a deadline that are not marked as done, nearest first.
admin = User.objects.filter(is_superuser=True).order_by("id").first()
if SavedView.objects.filter(name=VIEW).exists():
    print(f"exists  view {VIEW}")
elif admin:
    query = ["AND", [[ids["Termin"], "exists", True],
                     ["OR", [[ids["Załatwione"], "exists", False], [ids["Załatwione"], "exact", False]]]]]
    view = SavedView.objects.create(
        owner=admin, name=VIEW, sort_field=f"custom_field_{ids['Termin']}", sort_reverse=False,
        display_fields=["title", "correspondent", "documenttype"]
        + [f"custom_field_{ids[n]}" for n in ("Termin", "Akcja", "Kwota", "Załatwione")])
    # 42 = "custom fields query" (SavedViewFilterRule.rule_type choices, Paperless 3.4)
    SavedViewFilterRule.objects.create(saved_view=view, rule_type=42, value=json.dumps(query))
    print(f"created view {VIEW}")
print("fields", ids)
