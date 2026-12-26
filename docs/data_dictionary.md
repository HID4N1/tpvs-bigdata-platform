# Data Dictionary: Historical Seed Data

Describes the six CSV files in `data/seed_historical/`. They cover missions dated **2026-09-01 to 2026-12-25**.

Types, null counts, allowed values and relationships were measured on the files. Business meanings were inferred from column names and values, because the source system's documentation was not available. Uncertain points are listed under [To confirm](#to-confirm).

## Overview

| File | One row per | Rows | Columns |
|---|---|---:|---:|
| [`sample_machines.csv`](#machines) | TPVS machine | 19 | 10 |
| [`sample_missions.csv`](#missions) | Agent mission at a station | 2,394 | 23 |
| [`sample_ffs.csv`](#ffs) | FFS (service sheet) uploaded for a mission | 2,389 | 28 |
| [`sample_transactions.csv`](#transactions) | Payment submitted by an agent to settle FFS | 827 | 33 |
| [`sample_transaction_ffs_links.csv`](#transaction_ffs_links) | Transaction–FFS allocation | 1,908 | 12 |
| [`sample_mission_events.csv`](#mission_events) | Event in a mission's history | 34,413 | 23 |

**Typical flow:** an agent opens a mission on a machine and uploads the FFS. Document AI extracts its contents, and an admin approves or deletes it. The agent then submits a transaction covering one or more FFS, which an admin approves or rejects.

## Relationships

```mermaid
erDiagram
    machines ||--o{ missions : "assigned / confirmed"
    machines ||--o{ ffs : "tpvs_machine_id"
    machines |o--o{ transactions : "tpvs_id"
    missions ||--o| ffs : "mission_id"
    missions ||--o{ mission_events : "mission_id"
    ffs |o--o{ ffs : "duplicate_of_id"
    ffs ||--o{ transaction_ffs_links : "ffs_id"
    transactions ||--o{ transaction_ffs_links : "transaction_id"
```

| Foreign key | References | Nulls | Orphans |
|---|---|---:|---:|
| `missions.assigned_tpvs_id`, `missions.confirmed_tpvs_id` | `machines.id` | 0 | 0 |
| `ffs.tpvs_machine_id` | `machines.id` | 0 | 0 |
| `ffs.mission_id` (unique) | `missions.id` | 0 | 0 |
| `ffs.duplicate_of_id` | `ffs.id` | 2,336 | 0 |
| `transactions.tpvs_id` | `machines.id` | 18 | 0 |
| `transaction_ffs_links.transaction_id` | `transactions.id` | 0 | 0 |
| `transaction_ffs_links.ffs_id` | `ffs.id` | 0 | 0 |
| `mission_events.mission_id` | `missions.id` | 0 | 0 |

There are no agent, agency, user, document or TPVS service files, so `agent_id`, `agency_id`, `actor_id` and `tpvs_service_id` cannot be resolved to a parent table here.

## Conventions

- **Primary key:** `id` (UUID) is unique and non-null in every file.
- **Denormalised columns:** a double underscore marks a value copied from a related record. For example, `agent__badge_number` is the badge number of `agent_id`.
- **Nulls:** exported as empty strings.
- **Timestamps:** ISO 8601 with a UTC offset (`+00:00`), usually with microseconds. **Dates:** `YYYY-MM-DD`.
- **Booleans:** the strings `True` and `False`.
- **Amounts:** decimals with two places. The currency is not stored; free-text notes refer to dirhams (DH / MAD).
- **JSON:** `mission_events.metadata` and `transactions.allocation_review_notes` hold JSON objects.
- **Parsing:** use a real CSV parser. Some quoted text fields contain line breaks, so physical line counts do not equal row counts.

In the tables below, **Nulls** is the number of empty values. "Always null" columns carry no information in this extract.

## machines

| Column | Type | Nulls | Description |
|---|---|---:|---|
| `id` | UUID | 0 | Primary key |
| `serial_number` | string | 0 | Machine serial number, unique. Formats include `010L2DEP01`, `DEP513`, `13V2C1KIO01` |
| `status` | enum | 0 | `assigned` (17), `available` (2) |
| `agent_id` | UUID | 18 | Agent holding the machine; set for one machine only, even though 17 are `assigned` |
| `agent__badge_number` | string | 18 | Badge number of that agent |
| `next_maintenance_date` | date | 19 | Next planned maintenance. Always null |
| `purchase_date` | date | 19 | Purchase date. Always null |
| `notes` | string | 19 | Free text. Always null |
| `created_at` | timestamp | 0 | Record creation |
| `updated_at` | timestamp | 0 | Last update |

Four machines have no missions: `001L2DEP01`, `015L2DEP01`, `03V2C1KIO01` and `13V2C1KIO01`.

## missions

An agent can have several missions on the same day, so (`agent_id`, `mission_date`) is not a key.

| Column | Type | Nulls | Description |
|---|---|---:|---|
| `id` | UUID | 0 | Primary key |
| `title` | string | 0 | Always `<badge number> - <mission_date>`; not unique |
| `description` | string | 2,394 | Always null |
| `agent_id` | UUID | 0 | Agent performing the mission (20 distinct) |
| `agent__badge_number` | string | 0 | Agent badge, format `AGT-NNNN` |
| `zone` | enum | 0 | `Casablanca-Sud`, `Casablanca-Nord`, `Casablanca-Ouest`, `Casablanca-Est` |
| `station` | string | 0 | Station name (28 distinct). `Oulmes` and `Place des Nations Unies` each appear under two zones |
| `agency_id` | UUID | 2,198 | Agency, when the mission is tied to one |
| `agency__code` | string | 2,198 | Agency code: `1` (125), `3` (71) |
| `mission_date` | date | 0 | Mission date |
| `starting_stock` | integer | 0 | Stock at the start. Always `0` |
| `assigned_tpvs_id` | UUID | 0 | Machine assigned to the mission → `machines.id` |
| `assigned_tpvs__serial_number` | string | 0 | Serial number of the assigned machine |
| `confirmed_tpvs_id` | UUID | 0 | Machine confirmed for the mission → `machines.id`. Always equals `assigned_tpvs_id` |
| `confirmed_tpvs__serial_number` | string | 0 | Serial number of the confirmed machine |
| `status` | enum | 0 | `closed` (2,389), `awaiting_validation` (3), `in_progress` (2) |
| `started_at` | timestamp | 0 | Mission start |
| `completed_at` | timestamp | 5 | Mission completion; set only when `closed` |
| `decision` | enum | 5 | `closed` when the mission is closed, otherwise null |
| `decision_date` | timestamp | 5 | Decision time. For most approved FFS it equals `ffs.validated_at`, so it can be later than `completed_at` |
| `admin_note` | string | 2,394 | Always null |
| `created_at` | timestamp | 0 | Record creation |
| `updated_at` | timestamp | 0 | Last update |

## ffs

Each FFS belongs to exactly one mission, and each mission has at most one FFS (five have none). Agent, mission date and machine always match the mission.

| Column | Type | Nulls | Description |
|---|---|---:|---|
| `id` | UUID | 0 | Primary key |
| `service_number` | string | 198 | Service number on the sheet. Null only on some `deleted` rows. Not unique; see [Data quality](#data-quality) |
| `status` | enum | 0 | `approved` (2,101), `deleted` (278), `pending_review` (10) |
| `mission_date` | date | 0 | Copied from the mission |
| `effective_service_date` | date | 17 | Date the service took place; often earlier than `mission_date` |
| `service_open` | timestamp | 18 | Service opening time |
| `service_close` | timestamp | 546 | Service closing time |
| `agent_id` | UUID | 0 | Agent who owns the FFS |
| `agent__badge_number` | string | 0 | Agent badge |
| `tpvs_machine_id` | UUID | 0 | Machine used → `machines.id` |
| `tpvs_machine__serial_number` | string | 0 | Serial number of that machine |
| `agency_id` | UUID | 2,176 | Agency, when applicable. Differs from the mission's agency on 78 rows |
| `agency__code` | string | 2,176 | Agency code: `1` (106), `3` (59), `2` (48) |
| `mission_id` | UUID | 0 | → `missions.id`; unique |
| `tpvs_service_id` | UUID | 0 | TPVS service record; unique. Matches `entity_id` on `tpvs_service` events |
| `declared_total` | decimal | 2,389 | Total declared by the agent. Always null; use `grand_total` |
| `payment_method` | enum | 0 | Always `cash` |
| `remaining_stock` | integer | 0 | Always `0` |
| `source` | enum | 0 | Always `agent_upload` |
| `identity_service_number` | string | 1,726 | Service number used for duplicate detection. Only on rows created from 2026-11-23 |
| `identity_cycle_number` | integer | 1,726 | Cycle, `1` to `5`. Appears to separate reuses of a service number on the same machine |
| `duplicate_of_id` | UUID | 2,336 | Original FFS that this one duplicates → `ffs.id`. Set only on `deleted` rows |
| `validated_at` | timestamp | 288 | Approval time; set only when `approved` |
| `deleted_at` | timestamp | 2,111 | Soft-deletion time; set only when `deleted` |
| `notes` | string | 2,389 | Always null |
| `created_at` | timestamp | 0 | Record creation |
| `updated_at` | timestamp | 0 | Last update |
| `grand_total` | decimal | 12 | Total amount of the FFS (0 to 20,262). Null only on `deleted` rows |

## transactions

| Column | Type | Nulls | Description |
|---|---|---:|---|
| `id` | UUID | 0 | Primary key |
| `agent_id` | UUID | 0 | Agent who submitted the transaction |
| `agent__badge_number` | string | 0 | Agent badge |
| `payment_context` | enum | 0 | `personal` (822), `agency` (5) |
| `agency_id` | UUID | 822 | Agency; set only when `payment_context` is `agency` |
| `agency__code` | string | 822 | Agency code: `1` (3), `3` (2) |
| `tpvs_id` | UUID | 18 | Machine concerned → `machines.id` |
| `tpvs__serial_number` | string | 18 | Serial number of that machine |
| `transaction_type` | enum | 0 | `cash` (705), `transfer` (122) |
| `amount` | decimal | 4 | Amount paid (16 to 318,625). Null on four `rejected` rows |
| `amount_source` | enum | 4 | Origin of `amount`: `document_ai` (811), `admin_confirmed` (11), `admin_override` (1) |
| `admin_confirmed_amount` | decimal | 816 | Amount confirmed by an admin; equals `amount` when set |
| `admin_confirmed_at` | timestamp | 816 | Confirmation time |
| `admin_confirmation_reason` | string | 816 | Free-text reason |
| `manual_override_at` | timestamp | 826 | Time of a manual correction to the extracted amount |
| `manual_override_reason` | string | 826 | Free-text reason |
| `ffs_total_amount` | decimal | 0 | Total of the FFS covered by the transaction |
| `difference` | decimal | 0 | `amount - ffs_total_amount`. Positive: overpaid (79 rows); negative: underpaid (48). Stored as `0` when `amount` is null |
| `expense_payment_amount` | decimal | 0 | Amount explained by expenses. Always `0.00` |
| `unexplained_difference` | decimal | 0 | Equals `max(difference, 0)` on every row, so **underpayments appear as 0**. Use `difference` to find them |
| `financial_effect_applied` | boolean | 0 | Whether the financial effect was applied. `True` exactly when `approved` |
| `financial_effect_applied_at` | timestamp | 75 | When it was applied |
| `financial_effect_reversed` | boolean | 0 | Always `False` |
| `financial_effect_reversed_at` | timestamp | 827 | Always null |
| `financial_effect_reversal_reason` | string | 827 | Always null |
| `allocation_review_required` | boolean | 0 | Whether the allocation needs review; `True` on 3 rows |
| `allocation_review_notes` | JSON | 0 | `{}`, or `ffs_id` and `reason` (`ffs_financial_override`) |
| `status` | enum | 0 | `approved` (752), `rejected` (62), `pending` (13) |
| `validated_at` | timestamp | 13 | Decision time, set for both `approved` and `rejected` |
| `rejection_reason` | string | 765 | Free text; set on all `rejected` rows |
| `notes` | string | 752 | Free text. **May contain personal data**; see [Sensitive data](#sensitive-data) |
| `submitted_at` | timestamp | 0 | Submission time. This file has no `created_at` |
| `updated_at` | timestamp | 0 | Last update |

## transaction_ffs_links

Many-to-many link between transactions and FFS. (`transaction_id`, `ffs_id`) is unique.

| Column | Type | Nulls | Description |
|---|---|---:|---|
| `id` | UUID | 0 | Primary key |
| `transaction_id` | UUID | 0 | → `transactions.id` |
| `transaction__status` | enum | 0 | Transaction status: `approved`, `rejected`, `pending` |
| `ffs_id` | UUID | 0 | → `ffs.id` |
| `ffs__status` | enum | 0 | FFS status. Always `approved` |
| `service_number_snapshot` | string | 0 | FFS service number when linked; differs from the current value on 3 rows |
| `allocated_amount` | decimal | 7 | Part of the transaction allocated to this FFS. Never exceeds `ffs.grand_total` |
| `is_supplemental` | boolean | 0 | Marks a supplemental allocation; `True` on 11 rows |
| `is_active` | boolean | 0 | Whether the link is active. `False` on all links to `rejected` transactions and on 4 to `approved` ones |
| `is_active_settlement` | boolean | 0 | Whether the link counts towards settling the FFS. `True` on 1,770 of the 1,784 active links |
| `created_at` | timestamp | 0 | Record creation |
| `updated_at` | timestamp | 0 | Last update |

**An FFS can be settled in several parts.** 48 FFS have more than one active settlement link. Aggregate the links by `ffs_id` before joining them to `ffs`, or `grand_total` will be counted more than once.

## mission_events

Event log for missions. (`mission_id`, `sequence_number`) is unique, with no gaps.

| Column | Type | Nulls | Description |
|---|---|---:|---|
| `id` | UUID | 0 | Primary key |
| `mission_id` | UUID | 0 | → `missions.id` |
| `mission__mission_date` | date | 0 | Mission date |
| `mission__status` | enum | 0 | Mission status **at export time**, not when the event occurred |
| `mission__station` | string | 0 | Mission station |
| `mission__zone` | enum | 0 | Mission zone |
| `mission__agent_id` | UUID | 0 | Mission agent |
| `mission__agent__badge_number` | string | 0 | Mission agent's badge |
| `sequence_number` | integer | 0 | Position within the mission, starting at 1 (maximum 35) |
| `event_type` | enum | 0 | See [Event types](#event-types) |
| `occurred_at` | timestamp | 0 | When the event occurred |
| `actor_id` | UUID | 7,874 | User who triggered the event; null for `system`. **Never matches `agent_id`**, so it uses a different identifier |
| `actor_role` | enum | 0 | `agent` (23,724), `system` (7,874), `admin` (2,815) |
| `source` | enum | 0 | Component that emitted the event: `agent`, `document_ai`, `system`, `admin` |
| `title` | string | 0 | Readable label, one per `event_type` |
| `description` | string | 34,413 | Always null |
| `entity_type` | enum | 0 | `document`, `tpvs_service`, `mission`, `ffs`, `tpvs_assignment` |
| `entity_id` | UUID | 0 | Entity concerned; interpret using `entity_type` |
| `correlation_id` | UUID | 34,413 | Always null |
| `causation_id` | UUID | 34,413 | Always null |
| `idempotency_key` | string | 2,580 | Deduplication key, unique when set. Usually starts with `<event_type>:<entity_id>`; FFS review, deletion and duplicate events use the prefixes `ffs_review`, `ffs_delete` and `duplicate_ffs`. Treat as opaque |
| `created_at` | timestamp | 0 | When the event was recorded |
| `metadata` | JSON | 0 | Event details; keys depend on `event_type` |

### Event types

| `event_type` | Entity | Source | Events | Main `metadata` keys |
|---|---|---|---:|---|
| `mission_created` | mission | agent | 2,393 | `zone`, `station`, `status`, `agent_id`, `mission_date`, `confirmed_tpvs_id` |
| `mission_started` | mission | agent | 2,393 | `station`, `started_at`, `confirmed_tpvs_id` |
| `mission_status_changed` | mission | agent, admin | 2,237 | `previous_status`, `new_status`, `reason` |
| `tpvs_assignment_created` | tpvs_assignment | agent | 2,393 | `assignment_id`, `assignment_type`, `tpvs_machine_id`, `replaces_assignment_id`, `replacement_reason` |
| `tpvs_assignment_activated` | tpvs_assignment | agent | 2,393 | Same, plus `previous_status`, `new_status` |
| `tpvs_service_created` | tpvs_service | system | 2,393 | `tpvs_service_id`, `assignment_id`, `service_number`, `service_date`, `ffs_generation_status` |
| `tpvs_service_started` | tpvs_service | system | 2,393 | Same, plus `opened_at`, `closed_at`, `previous_status`, `new_status` |
| `tpvs_service_completed` | tpvs_service | system | 2,391 | Same as `tpvs_service_started` |
| `ffs_submitted` | ffs | agent | 2,391 | `ffs_id`, `tpvs_service_id`, `service_number`, `declared_total`, `source`, `uploaded_by_id` |
| `ffs_approved` | ffs | admin | 2,102 | `ffs_id`, `decision`, `admin_note`, `validated_at`, `validated_by_id` |
| `ffs_deleted` | ffs | admin | 279 | `ffs_id`, `reason`, `note`, `previous_status`, `deleted_at`, `deleted_by_id` |
| `ffs_correction_requested` | ffs | admin | 1 | Same as `ffs_approved` |
| `ffs_corrected` | ffs | agent | 1 | `ffs_id`, `service_number`, `declared_total`, `image_was_updated` |
| `duplicate_ffs_detected` | ffs | system | 579 | `candidate_ffs_id`, `existing_ffs_id`, `detection_method`, `findings`, `warnings`, `approval_blockers` |
| `document_ai_queued` | document | document_ai | 2,459 | `document_id`, `ffs_id`, `job_id`, `result_id`, `job_status`, `document_status` |
| `document_ai_processing_started` | document | document_ai | 2,459 | Same as `document_ai_queued` |
| `document_ai_completed` | document | document_ai | 2,407 | Same, plus `recommendation`, `schema_version` |
| `document_ai_recommendation_generated` | document | document_ai | 2,407 | `document_id`, `ffs_id`, `job_id`, `result_id`, `recommendation`, `schema_version` |
| `document_ai_failed` | document | document_ai | 47 | Same as `document_ai_queued`, plus `error`, `exception_class` |
| `ratp_payment_created` | ffs | admin | 59 | `ratp_payment_id`, `ffs_id`, `ffs_ids`, `expected_amount`, `actual_amount`, `difference`, `payment_reference` |
| `ratp_proof_uploaded` | ffs | admin | 59 | Same, without `ffs_ids` |
| `ratp_extraction_started` | ffs | admin | 59 | Same, without `ffs_ids` |
| `ratp_extraction_completed` | ffs | system | 59 | Same, without `ffs_ids` |
| `ratp_amount_matched` | ffs | system | 59 | Same, without `ffs_ids` |

Coded values found in `metadata`:

| Event | Key | Values |
|---|---|---|
| `document_ai_completed` | `recommendation` | `manual_review` (2,119), `correction_required` (225), `missing_fields` (61), `unreadable` (2) |
| `duplicate_ffs_detected` | `detection_method` | `post_ai_identity` (451), `content_hash` (102), `post_ai_identity_reconciled` (26) |
| `ffs_deleted` | `reason` | `duplicate` (260), `agent_error` (13), `invalid_evidence` (5), `other` (1) |
| `document_ai_failed` | `exception_class` | `OperationalError` (30), `ValidationError` (9), `OpenAIProviderSchemaError` (8) |

The 59 FFS with RATP events belong to only 10 payments; one payment covers 50 FFS, and its events repeat the payment's total amount. Do not sum amounts per event: deduplicate on `ratp_payment_id` first. `actual_amount` is null on `ratp_payment_created`.

## Data quality

| Area | Finding | Suggested handling |
|---|---|---|
| `ffs.service_number` | Reused over time: 138 non-deleted rows repeat an earlier machine and number pair | Join on `id`, never on service number |
| `ffs.service_number` | Four non-numeric values: `DEP510`, `59;58`, `B0022453`, `BB157820` | Load as string |
| `ffs.service_open` / `service_close` | 2 rows close before they open; 27 last more than 24 hours, some about a year | Exclude from duration metrics |
| `ffs.effective_service_date` | 19 rows are later than `mission_date`; 10 are more than 30 days earlier | Flag for review |
| `ffs.grand_total` | 17 rows are `0` | Confirm whether valid |
| `ffs` settlement | 382 approved FFS have no active settlement link; 349 of them have no link at all | Do not assume approved means paid |
| `transactions.ffs_total_amount` | Differs from the sum of active links on 103 transactions, 61 of them `rejected` (whose links are inactive) | Reconcile the 36 `approved` and 6 `pending` cases |
| `transactions` | 3 have no FFS link, one of them `approved` | Expect missing matches in joins |
| `transaction_ffs_links` | 4 links join a transaction and an FFS belonging to different agents | Flag for review |
| `mission_events` | One mission (2026-12-25) has no events, and 3 FFS events reference an FFS absent from `sample_ffs.csv` | Probably files exported at slightly different times; tolerate in joins |

Filter `ffs` with `status <> 'deleted'` for business metrics; deleted rows are kept in the file.

## Sensitive data

- **Free text:** `transactions.notes`, `rejection_reason`, `admin_confirmation_reason` and `manual_override_reason`. Some notes name individuals or mention salary and medical expenses.
- **Event metadata:** `mission_events.metadata` contains user identifiers, payment references and free-text notes.
- **Agent identifiers:** `agent_id`, badge numbers and `actor_id` are pseudonymous, but can be linked to a person by anyone with the staff list.

Mask or drop the free-text columns before sharing the files or loading them into widely accessible tables.

## To confirm

1. The expansions of **TPVS** and **FFS**. TPVS denotes the machines; a transaction note calls an FFS a "fiche" (sheet).
2. What **RATP** payments represent, and why they appear only in events.
3. That all amounts are in Moroccan dirhams (MAD).
4. How `identity_cycle_number` is incremented.
5. The difference between `is_active` and `is_active_settlement`.
6. Whether `unexplained_difference` is meant to ignore underpayments.
