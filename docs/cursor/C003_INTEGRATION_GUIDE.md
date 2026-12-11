# C003 Integration Guide

## Branch / PR

- Branch: `cursor/c003-permanent-intelligence`
- Base: `cursor/c002-autonomous-engineering` (PR #21)
- Do not modify PR #19/#20/#21 contents directly

## New modules

`permanent_knowledge`, `experience`, `skills`, `mesh`, `startup_intel`, `worker/`, `knowledge/`, `benchmarks/intelligence/`

## Suggested integration order

1. Knowledge + experience stores (read-only APIs)  
2. Startup intelligence report endpoint  
3. Skill registry (owner-gated)  
4. Mesh master loopback APIs  
5. Portable worker packaging  
6. Live mesh only after IT authorization  

## Non-overlap

Does not rewrite Codex `knowledge.py` FTS document store; permanent knowledge is a separate model-independent charter/experience plane.
