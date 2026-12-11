# Experience-Based Learning (C003)

`backend/indus/experience/` stores verified engineering episodes. This does **not** modify model weights.

## Recorded fields

Objective, context, strategy, model, tools, errors, failed approaches, successful solution, verification evidence, resources, status, lessons, confidence, provenance.

## Rules

- `verified=True` forbidden when provenance is `model-unverified*`
- Retrieval prefers verified experiences
- Invalidation / supersede supported

## Usage

Before similar tasks, call `ExperienceStore.retrieve(query, verified_only=True)`.
