---
description: Publish an FTD suite to Azure DevOps Test Plans only when the user explicitly asks: read-only prepare, preview, then apply after typed approval.
---

Follow `entrypoints/azure-publish.md` and delegate to the shared core. Run only when the user explicitly asks to publish to Azure DevOps: prepare (read-only) first, show the preview, and apply only after the user approves that exact target. Never run it from `/ftd-azure` or vague Azure wording.
