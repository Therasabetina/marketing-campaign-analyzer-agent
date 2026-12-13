# Agent Architecture & Guidelines

## Overview
This project implements an autonomous **Marketing Campaign Analyzer & Budget Planning Agent** designed to evaluate campaign performance issues, retrieve historical evidence, and generate structured budget allocation plans.

## Core Agent Workflow
1. **Evidence Retrieval (`code/tools.py`):** Queries case-specific historical records while strictly respecting the `as_of` cutoff timestamp to prevent data leakage.
2. **Issue Diagnosis & Budget Planning (`code/agent.py`):** Analyzes eligible channels, audiences, primary KPIs, and secondary constraints to produce structured JSON budget allocations, creative recommendations, and A/B test proposals.
3. **Batch Execution (`code/run.py`):** Runs end-to-end inference across campaign requests and outputs validated structured records.
4. **Quality Verification (`code/evaluator.py`):** Validates budget reconciliation, constraint compliance, metric accuracy, and citation grounding.

## Decision Rules
- **Temporal Integrity:** Only use evidence available on or before the request's `as_of` date.
- **Budget Reconciliation:** Ensure allocated spend plus unallocated budget reconciles accurately to the client's available budget and secondary limits.
- **Grounded Recommendations:** Cite supporting historical records for every metric, comparison finding, and creative or test recommendation.