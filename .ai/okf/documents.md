---
type: Module
description: Moved: the Paperless-ngx card is now the service folder .ai/modules/paperless/.
domain: papers-and-money
status: deprecated
superseded_by: ../modules/paperless/card.md
generated: {by: claude-code/homelab, at: 2026-12-11T12:00:22Z}
---
# Documents: moved

The Paperless-ngx card lives in `.ai/modules/paperless/card.md` (HOM-380), with generated facts in `generated.md` next to it. Read those; this file is only a pointer.
The Paperless stack is now module [paperless](okf:modules/paperless) (contract, events, agent, deploy; HOM-939).
Procedures (module paperless): [asn-labels](../modules/paperless/skills/asn-labels/SKILL.md), [converter-errors](../modules/paperless/skills/converter-errors/SKILL.md), [pdf-password](../modules/paperless/skills/pdf-password/SKILL.md), [scan-shrink](../modules/paperless/skills/scan-shrink/SKILL.md), [document-schema](../modules/paperless/skills/document-schema/SKILL.md), [service-account](../modules/paperless/skills/service-account/SKILL.md); the `terminy` ones are listed in [paperless-terminy](paperless-terminy.md).
