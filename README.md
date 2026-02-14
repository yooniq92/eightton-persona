# Eightton Persona

Review learning and RAG-based context retrieval service for AI-assisted development.

## Overview

- Stores HITL (Human-In-The-Loop) review records with auto-generated summaries and embeddings
- Provides RAG-based context search for finding relevant past reviews
- Extracts development rules from accumulated feedback using LLM

## Build & Deploy

```bash
make build    # Build container image
make deploy   # Apply k8s manifests
make restart  # Rolling restart
make all      # Build + deploy + restart
```
