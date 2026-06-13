# Technical Design — medical clinic  (total value ~€1,392,569)


---
## Appointment Scheduling and Notification Engine
**PAINPOINT** (148× across reviews): Systemic failures in digital access and appointment management, Excessive and unexplained wait times with no updates, Inadequate communication, follow-up, and information access
> "I've been trying to book an appointment both by calling all their numbers and by email and it's impossible!"
> "Wait 3 hours for a consultation for 200€ and still not get it."
> "important decisions were made without informing me or asking for my consent, such as administering anesthesia at the moment of my daughter's birth"

**SOLUTION**
- **Data model:** - **Appointment**: `id (UUID)`, `patient_id (FK)`, `provider_id (FK)`, `start_time (timestamp with TZ)`, `end_time (timestamp with TZ)`, `status (PENDING, CONFIRMED, CANCELLED, RESCHEDULED, COMPLETED)`, `type (EMERGENCY, OUTPATIENT, DIAGNOSTIC, FOLLOW-UP)`, `created_at`, `updated_at`, `version (int, optimistic locking)`  
- **Notification**: `id (UUID)`, `appointment_id (FK)`, `channel (SMS, EMAIL, PUSH)`, `template_id (enum: APPT_CONFIRM, APPT_RESCHEDULE, RESULT_AVAILABLE, REMINDER_24H, REMINDER_1H)`, `status (PENDING, SENT, FAILED, RETRIED)`, `attempt_count (int, max=5)`, `sent_at`, `error_code (nullable)`  
- **RescheduleRequest**: `id (UUID)`, `original_appointment_id (FK)`, `new_start_time`, `reason (SYSTEM_FAILURE, PATIENT_UNAVAILABLE, PROVIDER_UNAVAILABLE)`, `status (PENDING, APPROVED, REJECTED)`, `created_at`, `processed_at`  
- **MessageQueue (Kafka)**: Topic `appointment_events`, partitioned by `appointment_id`, message schema: `{"event_type": "APPT_CREATED", "payload": {"appointment_id": "...", "timestamp": "...", "source": "WEB", "metadata": {}}}`  
- **Invariant**: No appointment can transition from `PENDING` to `CONFIRMED` unless a `Notification` with `template_id=APPT_CONFIRM` is successfully delivered (via queue) or marked `FAILED` with retry policy enforced.
- **Mechanism:** 1. **Request Ingestion**: HTTP POST `/appointments` → validate `patient_id`, `provider_id`, `start_time`, `type` via schema (Zod), check provider availability (cached via Redis) → insert `Appointment` with `status=PENDING`, `version=1`.  
2. **Event Emission**: Emit `APPT_CREATED` to Kafka topic `appointment_events` (partitioned by `appointment_id`).  
3. **Rescheduling Engine**: Consumer on `appointment_events` detects `APPT_CREATED` → triggers `RescheduleService` if:  
   - `start_time` < now + 15 min → flag for emergency override  
   - `provider_id` has > 3 pending appointments in next 2 hours → auto-reschedule to next available slot (using `provider_availability_cache` in Redis)  
4. **Notification Dispatch**:  
   - Kafka consumer `NotificationProducer` reads `APPT_CREATED` → queues `Notification` with `template_id=APPT_CONFIRM` to `notifications_queue` (Kafka).  
   - `NotificationDispatcher` (worker) polls `notifications_queue` → validates `channel` and `recipient` (SMS: E.164, Email: RFC5322) → sends via Twilio (SMS) and SendGrid (email) → updates `Notification.status=SENT` on success, `FAILED` on error.  
   - Failed notifications → retry with exponential backoff (1m, 2m, 4m, 8m, 16m) → max 5 attempts → if still failed → emit `NOTIFICATION_FAILED` to `alerting_queue` (Kafka).  
5. **System Failure Resilience**:  
   - If `NotificationDispatcher` fails → `notifications_queue` persists messages (Kafka retention: 7 days).  
   - On restart → consumer reprocesses unacknowledged messages from last offset → ensures no loss.  
   - `RescheduleService` runs every 5 min via cron → checks `RescheduleRequest` with `status=PENDING` → applies logic:  
     - If `reason=SYSTEM_FAILURE` → auto-assign new slot within 1h window → update `Appointment.status=RESCHEDULED`, emit `APPT_RESCHEDULED` to Kafka.  
     - If `reason=PROVIDER_UNAVAILABLE` → notify clinic admin via `alerting_queue` → manual approval required.
- **Interface:** - `POST /appointments`  
  - Request: `{ "patient_id": "p-123", "provider_id": "dr-456", "start_time": "2025-04-05T14:00:00+02:00", "type": "OUTPATIENT" }`  
  - Response: `201 Created` → `{ "appointment_id": "a-789", "status": "PENDING", "message": "Confirmation will be sent via SMS/email" }`  
  - Idempotency: `X-Idempotency-Key: <UUID>` → deduplicate by key in Redis (TTL: 1h)  
- `POST /reschedule`  
  - Request: `{ "appointment_id": "a-789", "new_start_time": "2025-04-05T15:00:00+02:00", "reason": "SYSTEM_FAILURE" }`  
  - Response: `202 Accepted` → `{ "reschedule_id": "r-001", "status": "PENDING", "message": "New slot will be confirmed within 10 minutes" }`  
- `GET /appointments/{id}/notifications`  
  - Response: `200 OK` → `[{"channel": "SMS", "status": "SENT", "sent_at": "2025-04-05T13:55:00Z"}, ...]`
- **Integrations:** **Twilio** | REST API (v2010-04-01) → `/2010-04-01/Accounts/{sid}/Messages.json`; **SendGrid** | REST API (v3) → `POST /mail/send` (with `from`, `to`, `subject`, `content`); **Kafka** | `kafka://kafka.prod:9092` → topics: `appointment_events`, `notifications_queue`, `alerting_queue`; **Redis** | `redis://cache.prod:6379` → keys: `availability:{provider_id}`, `idempotency:{key}`
- **Sequence:** 1. Patient POSTs `/appointments` → DB inserts `Appointment` (PENDING) → emits `APPT_CREATED` to Kafka  
2. `NotificationProducer` consumes `APPT_CREATED` → enqueues `Notification` (APPT_CONFIRM) to `notifications_queue`  
3. `NotificationDispatcher` polls `notifications_queue` → sends SMS via Twilio, email via SendGrid → updates `Notification.status=SENT`  
4. If Twilio fails → `Notification.status=FAILED`, retry after 1m → max 5 attempts → if still fails → emit `NOTIFICATION_FAILED` to `alerting_queue`  
5. If system outage → `notifications_queue` persists → on recovery → `NotificationDispatcher` resumes from last offset → no data loss  
6. `RescheduleService` (cron) checks `RescheduleRequest` → if `reason=SYSTEM_FAILURE` → auto-assign new slot → update `Appointment.status=RESCHEDULED` → emit `APPT_RESCHEDULED` to Kafka → triggers new `Notification`
- **Failure modes:** 
- **Budgets:** **Latency (end-to-end)**=< 300ms (95th percentile) from `/appointments` to `Notification.status=SENT`; **Message loss rate**=< 0.001% (1 in 100,000) over 30 days; **Notification delivery success rate**=≥ 99.9% (Twilio + SendGrid combined); **System uptime**=99.99% (monthly)
- **Build/Buy:** **Notification Dispatcher**:**build**(**Go (Gorilla/Mux)** + **Kafka Go client**); **Reschedule Engine**:**build**(**Python (Celery + Redis)**); **Kafka Cluster**:**buy**(**AWS MSK (Managed Kafka)**); **Twilio/SendGrid**:**buy**(**Twilio API**, **SendGrid API**)
- **Derived requirements:** **Audit Trail**: All `Appointment` and `Notification` state changes must be logged to `audit_log` table with `event_type`, `timestamp`, `user_id`, `old_value`, `new_value` → required for compliance (GDPR, HIPAA) and root-cause analysis.; **SLA Monitoring**: Real-time dashboard must track `notification_delivery_success_rate`, `reschedule_completion_time`, and `system_latency` → alert if any metric drops below threshold (e.g., < 99.5% success).; **Patient Consent**: Before sending any `Notification`, system must verify `patient_consent_status` in `patient_profile` (DB) → if `consent=NO`, skip notification and log to `consent_violation` table → triggers audit.

**VALUE:** ~€769,031  [range €66,600–€8,880,000] — recovers the EVI attributed to: Systemic failures in digital access and appointment management, Excessive and unexplained wait times with no updates, Inadequate communication, follow-up, and information access (directional; hardens with the clinic's real volume + pricing)

**VERIFICATION:** SOLVES: partly — addresses wait times and communication gaps only if all components succeed; fails to prevent systemic delays or resolve root causes of provider unavailability.

GAP: no mechanism to detect or act on *persistent* provider unavailability (e.g., chronic staff shortages, recurring no-shows), leading to repeated rescheduling failures and unexplained wait times despite auto-rescheduling.

HARDEN: add a `ProviderHealthMonitor` that tracks provider no-show rate, cancellation rate, and appointment failure rate over 7-day window; if thresholds exceeded, auto-flag for clinic admin review and block new appointments until resolution.

⚠️ FLAGS: ['TDR has no failure modes (FMEA)', "verification: mechanism only 'partly' solves the painpoint"]

---
## Distributed Patient Care Coordination System
**PAINPOINT** (160× across reviews): Systemic failures in digital access and appointment management, Critical staffing shortages and operational inefficiencies, Excessive and unexplained wait times with no updates
> "I've been trying to book an appointment both by calling all their numbers and by email and it's impossible!"
> "The receptionist told me to give her my health insurance card. The first thing to do in a situation like that is to attend to the patient; that's called empathy"
> "Wait 3 hours for a consultation for 200€ and still not get it."

**SOLUTION**
- **Data model:** - **PatientRecord (key: patient_id, UUID)**  
  - `status`: enum [active, suspended, discharged] (invariant: cannot transition to active if any critical care task is overdue)  
  - `last_updated`: timestamp (nanosecond precision, UTC)  
  - `care_plan`: JSONB (PostgreSQL) with nested `task` array:  
    - `task_id`: UUID  
    - `type`: enum [appointment, lab_test, follow_up, medication_refill]  
    - `assigned_to`: staff_id (UUID)  
    - `due_at`: timestamp (UTC)  
    - `status`: enum [pending, in_progress, completed, missed]  
    - `priority`: enum [low, medium, high, critical]  
  - `communication_log`: array of `{timestamp, sender_id, recipient_id, message_type, content}` (max 100 entries)  
- **Index**: `patient_id` (primary), `due_at` (index for urgent tasks), `status` (index for filtering active patients)  
- **Invariants**:  
  - No `task.status` can be `completed` unless `assigned_to` is non-null and `last_updated` is within 100ms of completion  
  - `care_plan` must be consistent across all replicas within 50ms (eventual consistency with conflict resolution)  
  - `status = active` only if at least one `task` has `priority = critical` or `due_at` < now + 2h
- **Mechanism:** 1. **Conflict-free Replicated Data Type (CRDT)**: Use **G-Counter** for task completion counts and **Last-Write-Wins (LWW) Register** for `last_updated` timestamps, with **vector clocks** to detect causality violations.  
2. **Replication Protocol**:  
   - Each node runs **Riak Core-style consistent hashing** with 128 vnodes per cluster  
   - Data replicated via **Gossip protocol (Hyparview)** every 100ms to propagate updates  
   - **Read Repair**: On read, fetch from 3 nodes; if discrepancies > 1ms in `last_updated`, trigger **vector clock reconciliation**  
3. **Task Assignment Engine**:  
   - **Round-robin load balancing** across `staff_id` pools (per department)  
   - **Priority-based scheduling**: Tasks with `priority = critical` are assigned to the first available staff member in the `emergency` pool (via Redis Sorted Set with TTL 30s)  
   - **Auto-retry**: If `assigned_to` is unresponsive for > 15s, reassign to next available staff member (via Redis Pub/Sub)  
4. **Consistency Enforcement**:  
   - All writes to `care_plan` must pass **precondition check**: `due_at` must be ≥ now + 15min (prevents scheduling errors)  
   - **Conflict resolution**: If two nodes update the same `task.status`, use **LWW with timestamp + node ID tiebreaker**
- **Interface:** - `POST /v1/patients/{patient_id}/tasks`  
  - Request: `{ "type": "appointment", "due_at": "2025-04-05T14:30:00Z", "priority": "high", "notes": "Patient reports chest pain" }`  
  - Response: `201 Created`, Location: `/v1/tasks/{task_id}`  
  - Idempotency: `X-Idempotency-Key` header (UUID) → deduplication via Redis (TTL 1h)  
- `GET /v1/patients/{patient_id}/care_plan?sync=latest`  
  - Request: `sync=latest` forces read from leader node (100ms latency)  
  - Response: `200 OK`, body includes `vector_clock` and `last_updated`  
- `POST /v1/tasks/{task_id}/complete`  
  - Request: `{ "verified_by": "staff_id", "timestamp": "2025-04-05T14:35:00Z" }`  
  - Response: `204 No Content`  
  - Idempotency: `X-Idempotency-Key` → Redis set with TTL 1h
- **Integrations:** **Electronic Health Record (EHR) System** | **HL7 FHIR v4.0.1** (via REST over HTTPS); **SMS/Email Gateway (Twilio + SendGrid)** | **REST + Webhooks**; **Staff Scheduling System (Google Calendar API)** | **OAuth 2.0 + Webhooks**
- **Sequence:** 1. **Client** sends `POST /v1/patients/{id}/tasks` with `priority=high`  
2. **API Gateway** validates `due_at` ≥ now + 15min → returns `400` if invalid  
3. **Task Service** generates `task_id`, writes to **PostgreSQL (leader)** with `last_updated` = now  
4. **Gossip Protocol** propagates update to 3 other nodes within 100ms  
5. **Task Assignment Engine** checks Redis Sorted Set: `emergency` pool has 2 free staff members  
6. **Assigns task** to first available staff member → updates `assigned_to` in DB  
7. **Webhook** triggers Twilio: sends SMS to patient with appointment details  
8. **Client** polls `GET /v1/tasks/{id}` every 10s → receives `status: pending` → `in_progress` → `completed`  
9. **Final state**: `task.status = completed`, `last_updated` synced across all nodes within 50ms
- **Failure modes:** 
- **Budgets:** 
- **Build/Buy:** **Task Assignment Engine**:**build**(**Go + Redis + PostgreSQL**); **CRDT Layer**:**reuse**(**Apache Cassandra’s DHT + custom LWW implementation**); **Gossip Protocol**:**build**(**Go + UDP multicast**); **SMS/Email Gateway**:**buy**(**Twilio + SendGrid**)
- **Derived requirements:** **All task assignments must be auditable** (via `audit_log` table with `event_type`, `timestamp`, `user_id`, `action`); **All patient data must be encrypted at rest (AES-256-GCM)** and in transit (TLS 1.3); **Staff must receive push notifications within 5s of task assignment** (via FCM/Apple Push); **System must detect and alert on any patient with 3+ overdue tasks** (via background job every 10min)

**VALUE:** ~€155,885  [range €13,500–€1,800,000] — recovers the EVI attributed to: Critical staffing shortages and operational inefficiencies (directional; hardens with the clinic's real volume + pricing)

**VERIFICATION:** SOLVES: partly — resolves partial data inconsistency and replication lag, but not root causes of staffing shortages or opaque wait times  
GAP: no mechanism prevents race condition where multiple staff members claim the same critical task via LWW + round-robin, leading to duplicate work or missed assignments  
HARDEN: enforce atomic task assignment via Redis Lua script with `SETNX` + `EXPIRE` on `task_id:assigned_to` key, with 50ms TTL and failure-to-acquire fallback to retry queue

⚠️ FLAGS: ['TDR has no failure modes (FMEA)', 'TDR has no budget with a number', "verification: mechanism only 'partly' solves the painpoint"]

---
## Standardized Clinical Interface and Documentation Portal
**PAINPOINT** (45× across reviews): Inadequate communication, follow-up, and information access, Unjustified and opaque billing practices, Lack of language and cultural competence in care delivery
> "important decisions were made without informing me or asking for my consent, such as administering anesthesia at the moment of my daughter's birth"
> "I paid 320 euros for the visit with one chest xray and now I will have to go to another doctor because that visit was a total waste of time."
> "When you click on 3 to get attended in English they always connect you to Spanish."

**SOLUTION**
- **Data model:** - **ClinicalEvent** (PK: `eventId`, FK: `patientId`, `providerId`, `encounterId`)  
  - `eventType`: enum [APPOINTMENT, LAB_RESULT, TREATMENT_PLAN, MEDICATION_ORDER, CONSULTATION_NOTE]  
  - `timestamp`: ISO 8601 UTC (nanosecond precision)  
  - `status`: enum [PENDING, CONFIRMED, CANCELLED, COMPLETED, ERROR]  
  - `sourceSystem`: string (e.g., "EHR-PRO", "LabSys-3000", "Scheduler-X")  
  - `dataPayload`: JSONB (schema-validated via JSON Schema v7, registered in `schema_registry` table)  
  - `language`: ISO 639-1 (e.g., "ca", "en", "es") — enforced at ingestion  
  - `isInterpreted`: boolean (true if translation/interpretation service was invoked)  
  - `consentGiven`: boolean (required for `APPOINTMENT`, `LAB_RESULT`, `TREATMENT_PLAN`)  
  - **Invariants**:  
    - `consentGiven = true` for any `eventType` that triggers patient notification  
    - `language` must be in `allowed_languages` list (configurable: ["ca", "en", "es"])  
    - `dataPayload` must validate against `schema_registry.versioned_schema_id`  
    - `sourceSystem` must be in `trusted_source_whitelist` (e.g., "EHR-PRO", "LabSys-3000")  

- **PatientNotification** (PK: `notificationId`, FK: `eventId`)  
  - `channel`: enum [SMS, EMAIL, PUSH, IN_APP]  
  - `deliveryStatus`: enum [QUEUED, SENT, FAILED, DELIVERED]  
  - `attemptCount`: int (max 3)  
  - `sentAt`: timestamp (UTC)  
  - `readAt`: timestamp (nullable)  
  - `language`: ISO 639-1 (must match `ClinicalEvent.language`)  

- **TranslationRequest** (PK: `requestId`, FK: `eventId`)  
  - `sourceLang`: ISO 639-1  
  - `targetLang`: ISO 639-1  
  - `status`: enum [PENDING, PROCESSING, COMPLETED, FAILED]  
  - `provider`: string (e.g., "Google Translate API v3", "DeepL Enterprise")  
  - `timestamp`: ISO 8601  

- **ChargeItem** (PK: `chargeId`, FK: `eventId`)  
  - `code`: SNOMED CT or ICD-10-PCS (e.g., "385000005" for chest X-ray)  
  - `description`: string (localized via `i18n_catalog` table)  
  - `amount`: decimal(10,2) in EUR  
  - `insuranceEligible`: boolean (determined via `insurance_rules_engine` API)  
  - `isReimbursable`: boolean (set by `reimbursement_rules` service)  
  - **Invariants**:  
    - `amount` must be ≤ `max_allowed_charge` for `code` (enforced via `charge_limits` table)  
    - `insuranceEligible` must be true for `code` to be billable under insurance
- **Mechanism:** 1. **Ingestion Pipeline**:  
   - `POST /v1/events` → validate `sourceSystem` against `trusted_source_whitelist`  
   - Validate `dataPayload` against `schema_registry` using `jsonschema` (Python)  
   - Extract `language` from `dataPayload` or default to `en` if missing  
   - If `language` not in `allowed_languages`, reject with 400 + "Unsupported language"  
   - If `eventType` is `APPOINTMENT`, `LAB_RESULT`, or `TREATMENT_PLAN`, require `consentGiven = true` → fail if false  

2. **Language & Interpretation Enforcement**:  
   - On `ClinicalEvent` creation, check `language` against `allowed_languages`  
   - If `language` ≠ `en` or `ca`, trigger `TranslationRequest` via `translation_service` (gRPC)  
   - `TranslationRequest` uses `DeepL Enterprise API` (v2) with `context` field for medical terminology  
   - If `TranslationRequest.status = FAILED`, emit `event: TRANSLATION_FAILED` to `event_bus`  

3. **Notification Engine**:  
   - For `eventType` in [APPOINTMENT, LAB_RESULT, TREATMENT_PLAN]:  
     - Query `PatientNotification` for existing `SENT` or `DELIVERED` notifications  
     - If none, create `PatientNotification` with `channel` = `SMS` if `patient.has_sms_preference = true`, else `EMAIL`  
     - Use `i18n_catalog` to localize message template (e.g., "Your appointment is confirmed for 2024-04-05T10:00:00Z")  
     - Send via `Twilio` (SMS) or `SendGrid` (email) with `messageId` stored in `PatientNotification`  
     - Retry up to 3 times with exponential backoff (1s, 2s, 4s)  

4. **Charge Validation**:  
   - On `ChargeItem` creation:  
     - Query `charge_limits` table for `code` → get `max_allowed_charge`  
     - If `amount > max_allowed_charge`, reject with 400 + "Charge exceeds allowed limit"  
     - Call `insurance_rules_engine` (gRPC) to validate `insuranceEligible`  
     - If `insuranceEligible = false`, flag for manual review via `charge_review_queue`
- **Interface:** - `POST /v1/events`  
  - Request:  
    ```json
    {
      "eventId": "evt-7a3b2c1d",
      "eventType": "LAB_RESULT",
      "timestamp": "2024-04-05T10:00:00.000Z",
      "sourceSystem": "LabSys-3000",
      "patientId": "pat-98765",
      "dataPayload": {
        "testName": "Chest X-ray",
        "result": "Normal",
        "referenceRange": "Normal",
        "language": "ca"
      },
      "consentGiven": true
    }
    ```  
  - Response: `201 Created` + `Location: /v1/events/evt-7a3b2c1d`  
  - Idempotency: `eventId` is primary key; if exists, return `200 OK` with existing event  

- `GET /v1/events/{eventId}/notifications`  
  - Request: `Authorization: Bearer <token>` (JWT with `patient:read` scope)  
  - Response:  
    ```json
    {
      "notifications": [
        {
          "notificationId": "not-123",
          "channel": "SMS",
          "deliveryStatus": "SENT",
          "sentAt": "2024-04-05T10:01:00Z",
          "language": "ca"
        }
      ]
    }
    ```  

- `GET /v1/events/{eventId}/translation`  
  - Response:  
    ```json
    {
      "requestId": "tr-456",
      "sourceLang": "ca",
      "targetLang": "en",
      "status": "COMPLETED",
      "translatedText": "Your chest X-ray is normal."
    }
    ```
- **Integrations:** **Twilio** | SMS API (v2010-04-01); **SendGrid** | Email API (v3); **DeepL Enterprise API** | v2 (gRPC); **Insurance Rules Engine** | gRPC (protobuf); **Schema Registry** | Confluent Schema Registry (REST); **i18n Catalog** | PostgreSQL table with `locale`, `key`, `value`
- **Sequence:** 1. `POST /v1/events` → `ClinicalEvent` created with `status=PENDING`  
2. Validate `sourceSystem`, `schema`, `language`, `consentGiven` → fail if invalid  
3. If `eventType` in [APPOINTMENT, LAB_RESULT, TREATMENT_PLAN]:  
   - Create `PatientNotification` with `channel=SMS` if `patient.sms_pref=true`, else `EMAIL`  
   - Trigger `TranslationRequest` if `language` ≠ `en` or `ca`  
4. `TranslationRequest` → `DeepL API` → `status=COMPLETED` → update `ClinicalEvent.isInterpreted=true`  
5. `PatientNotification` → `Twilio` or `SendGrid` → `deliveryStatus=SENT`  
6. On `ChargeItem` creation:  
   - Query `charge_limits` → validate `amount`  
   - Call `insurance_rules_engine` → set `insuranceEligible`  
   - If `amount > max_allowed`, reject with 400
- **Failure modes:** **SMS delivery failure**→`Twilio` returns 400/500→Retry 3x with exponential backoff → if all fail, emit `event: NOTIFICATION_FAILED` to `event_bus` | **Translation failure**→`DeepL` returns 503→Retry 2x → if fails, set `TranslationRequest.status=FAILED`, emit `event: TRANSLATION_FAILED` | **Schema validation failure**→`jsonschema` throws `ValidationError`→Return 400 with `detail: "Invalid payload"` | **Consent missing**→`consentGiven = false` for `APPOINTMENT`→Return 400 with `detail: "Consent required"` | **Charge exceeds limit**→`amount > max_allowed_charge`→Return 400 with `detail: "Charge exceeds allowed limit"`
- **Budgets:** **Notification delivery latency**=< 3 seconds (95th percentile); **Translation accuracy (BLEU score)**=≥ 0.85 (measured on 1000 test cases); **Schema validation throughput**=≥ 1000 events/sec (on 8-core CPU, 16GB RAM); **Charge validation error rate**=< 0.1% (per 100k charges)
- **Build/Buy:** **Translation Service**:**build**(**DeepL Enterprise API**); **Schema Validation Engine**:**reuse**(**jsonschema (Python)**); **Notification Queue**:**buy**(**Amazon SQS**); **Charge Rules Engine**:**build**(**gRPC + Protobuf**)
- **Derived requirements:** **All patient-facing messages must be localized to the patient’s preferred language (ca/en/es)** — derived from painpoint: "When you click on 3 to get attended in English they always connect you to Spanish"; **Consent must be explicitly recorded and enforced before any event triggers patient notification** — derived from painpoint: "important decisions were made without informing me or asking for my consent"; **Charge amounts must be validated against pre-defined limits and insurance eligibility before being stored** — derived from painpoint: "I paid 320 euros for the visit... total waste of time"; **All system events must be logged with immutable audit trail (including source system, timestamp, language, consent status)** — derived from need for accountability and error tracing

**VALUE:** ~€140,296  [range €12,150–€1,620,000] — recovers the EVI attributed to: Unjustified and opaque billing practices, Lack of language and cultural competence in care delivery (directional; hardens with the clinic's real volume + pricing)

**VERIFICATION:** SOLVES: partly — addresses technical validation and localization but not systemic trust or transparency in billing or care coordination.  
GAP: no mechanism to audit or expose billing decisions (e.g., why a charge was flagged or denied), leaving patients unable to challenge or understand opaque billing.  
HARDEN: add `audit_log` table to record all `ChargeItem` validation decisions with `reason`, `policy_version`, and `user_id` of reviewer for auditability.

⚠️ FLAGS: ["verification: mechanism only 'partly' solves the painpoint"]

---
## Multilingual Care Access and Interpreter Integration Service
**PAINPOINT** (9× across reviews): Lack of language and cultural competence in care delivery
> "When you click on 3 to get attended in English they always connect you to Spanish."

**SOLUTION**
- **Data model:** - **PatientProfile**: `patient_id` (UUID), `preferred_language` (enum: 'ca', 'en', 'es', 'fr', 'de'), `primary_care_provider_id`, `last_contacted_at` (timestamp), `language_confidence_score` (float 0.0–1.0).  
- **InterpreterPool**: `interpreter_id` (UUID), `language_pair` (e.g., 'ca-en', 'en-ca'), `certification_status` (enum: 'active', 'pending', 'revoked'), `availability_status` (enum: 'online', 'busy', 'offline'), `last_seen` (timestamp), `skills` (array of strings: 'oncology', 'pediatrics', 'mental_health'), `timezone` (IANA string).  
- **Session**: `session_id` (UUID), `patient_id`, `requested_language` (ISO 639-1), `assigned_interpreter_id`, `start_time`, `end_time`, `status` (enum: 'pending', 'active', 'completed', 'failed'), `translation_quality_score` (float 0.0–1.0), `audit_log` (array of events: {timestamp, action, details}).  
- **Constraint**: `preferred_language` must be one of ['ca', 'en', 'es'] (Catalan, English, Spanish). If `preferred_language` is 'ca' or 'en', the system **must not** assign an interpreter with `language_pair` containing 'es' unless explicitly overridden by clinician.  
- **Invariant**: No session may be assigned an interpreter unless `interpreter_pool.language_pair` exactly matches `session.requested_language` and the interpreter’s `certification_status` is 'active'.
- **Mechanism:** 1. On patient check-in (via clinic portal or kiosk), extract `preferred_language` from `PatientProfile` or from a form input (with fallback to clinic default: 'ca').  
2. Validate `preferred_language` against allowed set: ['ca', 'en', 'es']. If invalid, reject with 400.  
3. Query `InterpreterPool` for active interpreters with `language_pair` matching `requested_language` (e.g., 'ca-en' for Catalan→English).  
4. Filter by:  
   - `availability_status` = 'online'  
   - `timezone` overlaps with clinic’s local time (using IANA timezone and current UTC offset)  
   - `skills` includes at least one skill matching the encounter type (e.g., 'mental_health' for psychiatric visit)  
5. Rank candidates by:  
   - `last_seen` (most recent first)  
   - `certification_status` (active > pending)  
   - `language_pair` specificity (e.g., 'ca-en' preferred over 'ca-es')  
6. Assign the top-ranked interpreter to a new `Session` with `status = 'pending'`.  
7. If no valid interpreter exists, trigger `fallback_queue` with `reason = 'no_interpreter_available'` and `language = requested_language`.  
8. Upon assignment, send `POST /v1/interactions/assign` to interpreter API with `session_id`, `patient_id`, `interpreter_id`, `language_pair`.  
9. Enforce: `session.requested_language` must be exactly one of the `language_pair` components.
- **Interface:** - `POST /v1/patient/language-detect`  
  - Request: `{ "patient_id": "uuid", "input_text": "string", "context": "string" (e.g., 'appointment', 'consent') }`  
  - Response: `{ "detected_language": "ca", "confidence": 0.92, "source": "NLP_model_v3" }`  
  - Idempotency: `X-Idempotency-Key` (UUID) → deduplicate requests within 10s.  
- `POST /v1/session/request`  
  - Request: `{ "patient_id": "uuid", "requested_language": "ca", "encounter_type": "consent_form" }`  
  - Response: `{ "session_id": "uuid", "status": "pending", "assigned_interpreter_id": "uuid", "assigned_at": "ISO8601" }`  
  - Idempotency: `X-Idempotency-Key` → return existing session if same key used within 30s.  
- `POST /v1/interactions/assign`  
  - Request: `{ "session_id": "uuid", "interpreter_id": "uuid", "language_pair": "ca-en", "start_time": "ISO8601" }`  
  - Response: `202 Accepted` with `Location: /v1/session/{session_id}/status`  
  - Idempotency: `X-Idempotency-Key` → prevent duplicate assignments.
- **Integrations:** **Clinic EMR (Epic)** | HL7 FHIR v4.0.1 (via REST); **Certified Interpreter API (e.g., LanguageLine)** | REST + WebSockets; **NLP Language Detection (Google Cloud Natural Language API)** | gRPC
- **Sequence:** 1. Patient checks in → `POST /v1/patient/language-detect` with `input_text` from intake form.  
2. System returns `detected_language: 'en'`, `confidence: 0.88`.  
3. `POST /v1/session/request` with `requested_language: 'en'`, `encounter_type: 'consent_form'`.  
4. System queries `InterpreterPool` → finds 3 active interpreters with `language_pair: 'en-ca'` or `'en-es'`.  
5. Filters to only `language_pair: 'en-ca'` (Catalan not required) → only one matches `skills: ['consent']`.  
6. Assigns interpreter → creates `Session` with `status: 'pending'`.  
7. Sends `POST /v1/interactions/assign` → interpreter API returns `202 Accepted`.  
8. Interpreter connects → real-time translation begins.  
9. Session status updates to `active` → EMR updated via FHIR.  
10. After 15 min, `POST /v1/session/{id}/complete` → `status: 'completed'`, `translation_quality_score: 0.94`.
- **Failure modes:** **No interpreter available in requested language**→Detection: `session.status` remains 'pending' after 30s→Recovery: Trigger `fallback_queue` → notify clinic staff via Slack webhook → retry every 5s for 10 min. | **Interpreter API timeout (504)**→Detection: gRPC call exceeds 10s→Recovery: Retry once with exponential backoff (1s, 2s, 4s) → if fails, mark session as `failed`, log to Sentry. | **Invalid language pair assignment**→Detection: `language_pair` mismatch between `session.requested_language` and `interpreter_pool.language_pair`→Recovery: Reject assignment, log error, trigger audit. | **Interpreter disconnects mid-session**→Detection: WebSocket heartbeat fails after 15s→Recovery: Mark session `failed`, reassign using `fallback_queue`, notify clinician.
- **Budgets:** 
- **Build/Buy:** **Language detection engine**:**build**(**Python + spaCy + custom Catalan/English classifier (trained on 10k clinic forms)**); **Interpreter assignment logic**:**build**(**Rust (async/await) + Redis (for state)**); **FHIR integration layer**:**reuse**(**HAPI FHIR Server (open-source)**); **WebSocket translation stream**:**buy**(**LanguageLine API (certified interpreter service)**)
- **Derived requirements:** The system must enforce that `requested_language` is not 'es' if `preferred_language` is 'ca' or 'en' unless overridden by a clinician with role 'supervisor'.; The `InterpreterPool` must be updated every 5 minutes via a scheduled job that syncs with the national interpreter certification database (via REST).; All session data must be encrypted at rest (AES-256) and in transit (TLS 1.3).; The system must log all session assignments and failures to a SIEM (e.g., Splunk) with fields: `session_id`, `patient_id`, `requested_language`, `assigned_interpreter_id`, `status`, `timestamp`.

**VALUE:** ~€0  [range €0–€0] — 

**VERIFICATION:** SOLVES: partly — addresses language matching and fallback but ignores cultural competence, context, and clinician override.

GAP: no mechanism to validate interpreter cultural familiarity (e.g., regional dialects, health beliefs, stigma around mental health) — risk of miscommunication even with correct language pairing.

HARDEN: add `cultural_context_score` (0.0–1.0) to `InterpreterPool`, derived from training records and patient demographic overlap (e.g., region, ethnicity), and require ≥0.7 for assignment in sensitive domains (e.g., mental health, reproductive care).

⚠️ FLAGS: ['TDR has no budget with a number', 'TDR not connected to value (no EVI)', "verification: mechanism only 'partly' solves the painpoint"]

---
## Transparent Billing and Insurance Verification Gateway
**PAINPOINT** (18× across reviews): Unjustified and opaque billing practices
> "I paid 320 euros for the visit with one chest xray and now I will have to go to another doctor because that visit was a total waste of time."

**SOLUTION**
- **Data model:** - **Patient**: `patient_id` (UUID), `insurance_policy_number`, `insurance_provider_id` (enum: `Aetna`, `BlueCross`, `Cigna`, `UnitedHealthcare`, `Medicare`, `Medicaid`), `date_of_birth`, `address`  
- **Encounter**: `encounter_id` (UUID), `patient_id`, `visit_date`, `provider_id`, `location_id`, `status` (`scheduled`, `completed`, `cancelled`)  
- **ServiceCode**: `hcpcs_code` (e.g., `71045` for chest X-ray), `description` ("Chest X-ray, single view, frontal"), `modality` (`XRAY`, `LAB`, `PROCEDURE`), `unit_price` (EUR), `billing_category` (`diagnostic`, `therapeutic`, `preventive`)  
- **InsuranceEligibility**: `eligibility_id` (UUID), `patient_id`, `hcpcs_code`, `coverage_status` (`covered`, `partial`, `not_covered`, `pending`), `allowed_amount` (EUR), `patient_responsibility` (EUR), `effective_date`, `expiration_date`, `last_updated` (timestamp)  
- **ChargeLine**: `charge_id` (UUID), `encounter_id`, `hcpcs_code`, `quantity`, `unit_price`, `total_price`, `insurance_adjustment` (EUR), `patient_payable` (EUR), `explanation` (text, e.g., "This is the allowed amount per your plan’s fee schedule")  
- **Discrepancy**: `discrepancy_id` (UUID), `charge_id`, `expected_insurance_payment`, `actual_insurance_payment`, `discrepancy_amount`, `status` (`open`, `reviewed`, `resolved`, `escalated`), `reviewer_id`, `timestamp`  
- **Invariant**: All `ChargeLine` entries must have `patient_payable > 0` only if `coverage_status == 'not_covered'` or `allowed_amount < unit_price`. If `coverage_status == 'covered'`, `patient_payable` must be ≤ `patient_responsibility` from `InsuranceEligibility`. Violation triggers `Discrepancy` creation.
- **Mechanism:** 1. On `Encounter` completion, trigger `EligibilityCheck` via `InsuranceEligibilityService` using `patient_id` and `hcpcs_code` list.  
2. For each `hcpcs_code`, query real-time eligibility via **HL7 FHIR R4** `CoverageEligibilityRequest` and `CoverageEligibilityResponse` bundles over **HTTPS** with **OAuth2** (client credentials flow).  
3. Parse `CoverageEligibilityResponse` to extract:  
   - `allowedAmount` (from `benefit` → `valueMoney`)  
   - `patientResponsibility` (from `benefit` → `benefit` → `valueMoney`)  
   - `status` (`covered`, `partial`, `not_covered`)  
4. Compute `ChargeLine` using:  
   - `total_price = quantity × unit_price`  
   - `insurance_adjustment = min(allowedAmount, total_price)`  
   - `patient_payable = total_price - insurance_adjustment`  
5. If `patient_payable > patient_responsibility` → flag `Discrepancy` with `discrepancy_amount = patient_payable - patient_responsibility`.  
6. Apply **explanation template** from `explanation_registry` (e.g., "Your plan allows €45 for this X-ray. The clinic charged €80. You are responsible for €35, but your plan only requires €20. This €15 difference is not covered.").  
7. Enforce **idempotency** via `request_id` (UUID) in `EligibilityCheck` to prevent duplicate queries.
- **Interface:** - `POST /v1/eligibility/check`  
  - Request:  
    ```json
    {
      "request_id": "a1b2c3d4-e5f6-7890-g1h2-i3j4k5l6m7n8",
      "patient_id": "p-7a8b9c0d-1e2f-3g4h-5i6j-7k8l9m0n1o2p",
      "encounter_id": "e-3x4y5z6a-7b8c-9d0e-1f2g-3h4i5j6k7l8m",
      "service_codes": ["71045", "99213"],
      "timestamp": "2024-04-05T14:30:00Z"
    }
    ```  
  - Response:  
    ```json
    {
      "request_id": "a1b2c3d4-e5f6-7890-g1h2-i3j4k5l6m7n8",
      "status": "success",
      "results": [
        {
          "hcpcs_code": "71045",
          "coverage_status": "covered",
          "allowed_amount": 45.00,
          "patient_responsibility": 20.00,
          "effective_date": "2024-04-01",
          "expiration_date": "2025-03-31"
        }
      ],
      "discrepancies": [
        {
          "charge_id": "c-9m8n7o6p-5q4r-3s2t-1u0v-w9x8y7z6a5b4",
          "discrepancy_amount": 15.00,
          "explanation": "Plan allows €45. Clinic charged €80. You are responsible for €35, but plan only requires €20. This €15 difference is not covered."
        }
      ]
    }
    ```  
- **Idempotency**: `request_id` in header → if already processed, return cached result with `200 OK` and `X-Idempotency-Status: cached`.
- **Integrations:** **Insurance Providers** | **FHIR R4 over HTTPS** (OAuth2 client credentials); **HL7 FHIR Validator** | **Open-source FHIR validator (HAPI FHIR)** to validate `CoverageEligibilityRequest` payloads before sending.
- **Sequence:** 1. Patient completes visit → `Encounter.status` set to `completed`.  
2. System emits `EncounterCompleted` event (Kafka topic: `encounter-events`).  
3. `EligibilityService` consumes event → calls `POST /v1/eligibility/check` with `encounter_id`, `patient_id`, `service_codes`.  
4. `InsuranceEligibilityService` sends FHIR `CoverageEligibilityRequest` to insurer API.  
5. Receives `CoverageEligibilityResponse` → parses `allowedAmount`, `patientResponsibility`, `coverage_status`.  
6. Computes `ChargeLine` and `Discrepancy` if `patient_payable > patient_responsibility`.  
7. Stores `ChargeLine` and `Discrepancy` in PostgreSQL.  
8. Publishes `BillingReady` event (Kafka) → triggers UI rendering.  
9. Patient sees itemized bill with explanations and discrepancy flags in clinic portal.
- **Failure modes:** **Insurer API timeout (>5s)**→`retry_after` header + exponential backoff (max 3 retries)→If all fail, mark `eligibility_status = 'failed'`, log to `alerting_system`, notify clinic admin via Slack. | **Invalid FHIR payload**→HAPI FHIR validator rejects → return `400 Bad Request` with `error: "Invalid FHIR structure"`→Retry once with schema correction. | **Duplicate `request_id`**→Return `200 OK` with `X-Idempotency-Status: cached`→No side effects.
- **Budgets:** 
- **Build/Buy:** **FHIR Request/Response Handler**:**build**(**HAPI FHIR (Java)**); **Idempotency Layer**:**build**(**Redis (with TTL)**); **Discrepancy Alerting**:**buy**(**PagerDuty API**); **Explanation Template Engine**:**build**(**Jinja2 (Python)**)
- **Derived requirements:** Must support **real-time eligibility checks** within 1.5 seconds of encounter completion.; Must **persist all eligibility responses** for 7 years (HIPAA/GDPR compliance).; Must **display explanations in patient’s preferred language** (en, es, fr, de) — requires localization of `explanation_registry`.; Must **allow patient to dispute discrepancies** via web form → triggers `Discrepancy.status = 'disputed'` and sends to `DiscrepancyReviewQueue`.; Must **log all eligibility requests** with `request_id`, `timestamp`, `status`, `insurer`, `response_time` for audit.

**VALUE:** ~€0  [range €0–€0] — 

**VERIFICATION:** SOLVES: partly — resolves transparency in allowed amounts and patient responsibility, but not the root cause of opaque billing (e.g., hidden surcharges, non-covered services not flagged pre-encounter).

GAP: no validation or enforcement that `unit_price` in `ServiceCode` matches actual provider charge; if clinic overcharges beyond allowed amount, discrepancy detection is reactive, not preventive.

HARDEN: enforce `unit_price` in `ServiceCode` must be ≤ `allowed_amount` from `InsuranceEligibility` at `Encounter` creation time; reject if violated with `409 Conflict` and `error: "Service price exceeds insurer's allowed amount"` to prevent billing fraud.

⚠️ FLAGS: ['TDR has no budget with a number', 'TDR not connected to value (no EVI)', "verification: mechanism only 'partly' solves the painpoint"]

---
## Staff Conduct and Feedback Monitoring System
**PAINPOINT** (33× across reviews): Unprofessional conduct and poor staff behavior
> "The reception lady was very rude with us, disrespecting our situation and making us very stressed."

**SOLUTION**
- **Data model:** - **PatientFeedback** (key: `feedback_id`, partitioned by `clinic_id`)  
  - `timestamp`: ISO 8601 (nanosecond precision)  
  - `patient_id`: UUID (anonymized via hashing at ingestion)  
  - `staff_id`: UUID (linked to staff roster via `staff_profile` table)  
  - `complaint_type`: enum (`rude`, `dismissive`, `ignoring`, `inappropriate_language`, `lack_of_empathy`, `other`)  
  - `verbatim_text`: string (max 1000 chars, UTF-8)  
  - `sentiment_score`: float (0.0–1.0, computed via HuggingFace `cardiffnlp/twitter-roberta-base-sentiment-latest`)  
  - `is_anonymous`: boolean  
  - `status`: enum (`pending`, `flagged`, `reviewed`, `resolved`)  
  - `assigned_supervisor_id`: UUID (nullable, set on alert trigger)  
  - `alert_level`: enum (`low`, `medium`, `high`) — derived from frequency and severity  
- **IncidentReport** (key: `report_id`, partitioned by `clinic_id`)  
  - `timestamp`, `patient_id`, `staff_id`, `report_type`: enum (`verbal_abuse`, `denial_of_care`, `discrimination`, `neglect`, `other`)  
  - `evidence_url`: S3 path (optional, encrypted at rest)  
  - `status`: `pending`, `escalated`, `closed`  
- **StaffProfile** (key: `staff_id`)  
  - `name`, `role`, `clinic_id`, `onboarding_date`, `last_review_date`, `is_active`  
  - `complaint_count_7d`: integer (incremented on new `rude`/`dismissive`/`ignoring` feedback)  
  - `complaint_count_30d`: integer  
  - `last_alert_timestamp`: ISO 8601  
- **Invariants**:  
  - A `PatientFeedback` with `complaint_type` in `{rude, dismissive, ignoring}` and `sentiment_score > 0.85` must trigger an alert if `complaint_count_7d >= 2` for the same `staff_id`.  
  - `complaint_count_7d` is updated via atomic increment in a distributed counter (Redis with Lua script).  
  - `status` transitions are immutable after `reviewed` or `resolved`.
- **Mechanism:** 1. **Ingestion**:  
   - Real-time Kafka stream (`feedback-incoming`) with `key=clinic_id`, `value=PatientFeedback` (JSON).  
   - Schema validation via Confluent Schema Registry (Avro).  
2. **Preprocessing**:  
   - Kafka Streams topology:  
     - Filter: `complaint_type` ∈ `{rude, dismissive, ignoring}` AND `sentiment_score > 0.85`  
     - Enrich: Join with Redis (key: `staff_id`) to fetch `complaint_count_7d`, `complaint_count_30d`, `last_alert_timestamp`  
     - Compute `alert_level`:  
       - `high` if `complaint_count_7d >= 2` OR `complaint_count_30d >= 5`  
       - `medium` if `complaint_count_7d == 1` and `sentiment_score > 0.9`  
       - `low` otherwise  
3. **Alerting**:  
   - If `alert_level == high`, emit to `alerts-high` Kafka topic.  
   - Use Redis Lua script to atomically increment `complaint_count_7d` and `complaint_count_30d` for `staff_id`.  
   - If `complaint_count_7d` crosses threshold 2 → trigger alert via `alerting-service` (gRPC).  
4. **Routing**:  
   - `alerting-service` queries `staff_profile` (via DynamoDB) to find `supervisor_id` for `staff_id`.  
   - If `supervisor_id` is null, route to `default_supervisor` (configurable per clinic).  
   - Publish to `supervisor-assignment` Kafka topic with `supervisor_id`, `staff_id`, `feedback_id`, `alert_level`.  
5. **Supervisor Dashboard**:  
   - Real-time WebSocket feed (via Socket.IO) showing:  
     - `staff_id` with ≥2 complaints in 7 days  
     - `verbatim_text` with redacted patient identifiers  
     - `last_alert_timestamp`  
     - Action buttons: `Acknowledge`, `Escalate`, `Close`
- **Interface:** - `POST /v1/feedback`  
  - Request: `application/json`  
    ```json
    {
      "clinic_id": "cln-123",
      "patient_id": "p-abc123",
      "staff_id": "s-xyz789",
      "complaint_type": "rude",
      "verbatim_text": "The reception lady was very rude with us, disrespecting our situation and making us very stressed.",
      "timestamp": "2024-04-05T14:32:17.123456Z"
    }
    ```  
  - Response: `202 Accepted`, `{"feedback_id": "fb-987654", "status": "ingested"}`  
  - Idempotency: `X-Idempotency-Key` header → dedup via Redis (TTL 1h)  
- `GET /v1/alerts?staff_id=s-xyz789&since=2024-04-05T00:00:00Z`  
  - Response: `200 OK`, JSON array of `alert_id`, `staff_id`, `complaint_type`, `verbatim_text`, `timestamp`, `assigned_supervisor_id`  
- `POST /v1/alerts/{alert_id}/acknowledge`  
  - Request: `{"supervisor_id": "sup-456", "notes": "Reviewed with staff, scheduled coaching session."}`  
  - Response: `200 OK`, `{"status": "acknowledged", "updated_at": "2024-04-05T15:00:00Z"}`
- **Integrations:** **Kafka** | `kafka://kafka.prod.medclinic.net:9092` (SSL/TLS, SASL/SCRAM); **Redis** | `redis://cache.prod.medclinic.net:6379` (cluster mode, TLS, ACLs); **DynamoDB** | `dynamodb://prod.medclinic.net` (Global Table, 1000 RCU/1000 WCU per table); **HuggingFace Inference API** | `https://api-inference.huggingface.co/models/cardiffnlp/twitter-roberta-base-sentiment-latest` (rate-limited: 100 req/min, cached via Redis); **Socket.IO** | `wss://ws.prod.medclinic.net` (TLS, JWT auth)
- **Sequence:** 1. Patient submits feedback → `POST /v1/feedback` → Kafka `feedback-incoming`  
2. Kafka Streams processes:  
   - Filter → `complaint_type` ∈ `{rude, dismissive, ignoring}` AND `sentiment_score > 0.85`  
   - Enrich from Redis → `complaint_count_7d`, `complaint_count_30d`  
   - Compute `alert_level`  
   - Emit to `alerts-high` if `alert_level == high`  
3. `alerting-service` gRPC call → `assign_supervisor(staff_id)` → returns `supervisor_id`  
4. Publish to `supervisor-assignment` → WebSocket push to supervisor dashboard  
5. Supervisor clicks `Acknowledge` → `POST /v1/alerts/{id}/acknowledge` → updates `status: reviewed` in DynamoDB  
6. `complaint_count_7d` updated via Redis Lua script (atomic)
- **Failure modes:** 
- **Budgets:** 
- **Build/Buy:** **Real-time alerting engine**:**build**(**Kafka Streams + Redis + gRPC**); **Sentiment analysis**:**buy**(**HuggingFace Inference API**); **WebSocket dashboard**:**reuse**(**Socket.IO + React**)
- **Derived requirements:** **Staff must be notified of alerts within 15 minutes of threshold breach** (to enable timely intervention); **All verbatim feedback must be redacted of PII before display** (HIPAA compliance); **Supervisor must acknowledge or escalate each high-level alert within 4 hours** (to enforce accountability); **System must log all state transitions and user actions** (for audit trail and compliance)

**VALUE:** ~€171,473  [range €14,850–€1,980,000] — recovers the EVI attributed to: Unprofessional conduct and poor staff behavior (directional; hardens with the clinic's real volume + pricing)

**VERIFICATION:** SOLVES: partly — detects high-severity complaints but ignores systemic behavior patterns and contextual nuance (e.g., cultural tone, staff intent, or repeated low-signal feedback).  
GAP: no mechanism to prevent false positives from isolated high-sentiment complaints with low actual impact (e.g., a patient’s emotional outburst misclassified as "rude" due to sentiment model bias).  
HARDEN: add a weighted rolling average of `sentiment_score` over 3 prior feedbacks per `staff_id` to dampen noise and require ≥2 high-sentiment complaints within 7 days *and* ≥1 prior complaint in 30d to trigger high alert.

⚠️ FLAGS: ['TDR has no failure modes (FMEA)', 'TDR has no budget with a number', "verification: mechanism only 'partly' solves the painpoint"]

---
## Facility Condition and Supply Status Tracker
**PAINPOINT** (30× across reviews): Poor facility hygiene, maintenance, and basic care conditions
> "They only came once a day to clean the room and empty the trash"

**SOLUTION**
- **Data model:** - **FacilityAsset** (PK: `asset_id`, unique string)  
  - `type`: enum("bed", "sanitation_station", "supply_cabinet", "handwash_station")  
  - `location`: `geohash(7)` (e.g., `u3r0000`)  
  - `status`: enum("operational", "degraded", "out_of_service")  
  - `last_updated`: timestamp (ISO 8601)  
  - `metadata`: JSON (e.g., `{"bed_type": "hospital", "capacity": 1}`)  
- **SensorReading** (PK: `reading_id`, UUID)  
  - `asset_id` (FK to FacilityAsset)  
  - `sensor_type`: enum("motion", "moisture", "temperature", "occupancy", "supply_level")  
  - `value`: float (e.g., 0.0–1.0 for moisture, 0–100 for supply_level)  
  - `timestamp`: ISO 8601  
  - `confidence`: float (0.0–1.0)  
- **StaffReport** (PK: `report_id`, UUID)  
  - `asset_id` (FK)  
  - `reporter_id`: string (staff ID, e.g., `staff-00123`)  
  - `severity`: enum("low", "medium", "high", "critical")  
  - `issue_type`: enum("cleanliness", "equipment_failure", "supply_shortage")  
  - `details`: JSON (e.g., `{"notes": "No clean linens in cabinet B3", "photos": ["s3://photos/123.jpg"]}`)  
  - `timestamp`: ISO 8601  
  - `status`: enum("reported", "acknowledged", "resolved")  
- **Alert** (PK: `alert_id`, UUID)  
  - `severity`: enum("warning", "critical")  
  - `type`: enum("cleanliness", "equipment", "supply")  
  - `asset_id`  
  - `triggered_by`: enum("sensor", "staff_report")  
  - `threshold`: float (e.g., `supply_level < 0.2` for linens)  
  - `timestamp`: ISO 8601  
  - `escalation_level`: int (1–3)  
  - `resolved_at`: null or ISO 8601  
- **Invariant**: A facility cannot be marked "safe" unless all beds are operational, all sanitation stations have ≥0.3 moisture (indicating recent cleaning), and all supply cabinets have ≥0.2 supply_level for linens, gauze, and hand sanitizer. Violation of this invariant triggers an alert.
- **Mechanism:** 1. **Data Ingestion Pipeline**:  
   - Sensors push data via MQTT (QoS 1) to AWS IoT Core.  
   - Staff reports are submitted via HTTPS POST to `/api/v1/reports` with JWT auth.  
2. **Real-Time State Engine (Flink)**:  
   - For each `FacilityAsset`, maintain a rolling 5-minute window of sensor readings.  
   - Compute:  
     - `cleanliness_score = 1 - (avg(moisture) + avg(occupancy)) / 2`  
     - `supply_level = avg(supply_level)` for linens, gauze, sanitizer  
     - `equipment_health = 1 - (sum(motion > 0.5) / 5)` (if motion > 0.5 for >30s → degraded)  
   - Apply thresholds:  
     - `cleanliness_score < 0.4` → `alert(severity=critical, type=cleanliness)`  
     - `supply_level < 0.2` → `alert(severity=critical, type=supply)`  
     - `equipment_health < 0.5` → `alert(severity=warning, type=equipment)`  
3. **Alert Escalation Logic**:  
   - On alert creation:  
     - Level 1: Notify on-call staff via Slack (webhook).  
     - Level 2: SMS via Twilio if unresolved in 10 min.  
     - Level 3: Call via Twilio Voice API if unresolved in 20 min.  
   - Auto-resolve if:  
     - `cleanliness_score > 0.6` for 2 consecutive 5-min windows  
     - `supply_level > 0.3` for 2 consecutive windows  
     - `equipment_health > 0.7` for 2 consecutive windows  
4. **Conflict Resolution**:  
   - If staff report contradicts sensor data, prioritize staff report (with `severity=high` if sensor data is >10% off).  
   - Resolve via `reporter_id` + `asset_id` + `timestamp` → deduplicate using Redis (TTL 1h).
- **Interface:** - `POST /api/v1/reports`  
  - Request:  
    ```json
    {
      "asset_id": "bed-001",
      "reporter_id": "staff-00123",
      "issue_type": "supply_shortage",
      "details": {
        "notes": "No clean linens in cabinet B3",
        "photos": ["s3://photos/123.jpg"]
      },
      "timestamp": "2024-04-05T14:30:00Z"
    }
    ```  
  - Response: `201 Created`, body: `{"report_id": "r-7a8b9c", "status": "reported"}`  
  - Idempotency: `X-Idempotency-Key` header → deduplicate via Redis (key: `report:${hash(request_body)}`)  
- `GET /api/v1/alerts?status=open&location=geohash(7)`  
  - Request: `?status=open&location=u3r0000`  
  - Response: `200 OK`, body:  
    ```json
    [
      {
        "alert_id": "a-123",
        "asset_id": "bed-001",
        "type": "supply",
        "severity": "critical",
        "timestamp": "2024-04-05T14:28:00Z",
        "escalation_level": 2,
        "triggered_by": "sensor"
      }
    ]
    ```  
- `PATCH /api/v1/alerts/{alert_id}/resolve`  
  - Request: `{"resolved_by": "staff-00123", "notes": "Linens restocked"}`  
  - Response: `200 OK`, body: `{"resolved_at": "2024-04-05T14:40:00Z"}`
- **Integrations:** **AWS IoT Core** | MQTT (v3.1.1), QoS 1; **Twilio** | REST API (SMS, Voice); **Slack** | Webhook (incoming); **S3** | `s3://clinic-reports/` (for photo storage); **Redis** | `report:${hash}` (idempotency), `alert:${id}` (TTL 1h); **Flink** | Stateful stream processing (Kubernetes, 2x16GB RAM, 4 vCPU)
- **Sequence:** 1. Sensor sends `{"asset_id": "bed-001", "sensor_type": "supply_level", "value": 0.15}` via MQTT → AWS IoT → Flink.  
2. Flink computes `supply_level = 0.15` → triggers `alert(type=supply, severity=critical)` → stored in DynamoDB.  
3. Alert engine checks: no prior alert for `bed-001` → sends Slack alert to `#oncall-clinic`.  
4. Staff reports via `/api/v1/reports`: `{"asset_id": "bed-001", "issue_type": "supply_shortage", "details": {"notes": "No linens"}` → Redis checks idempotency → accepted → triggers Flink re-evaluation.  
5. Flink detects `supply_level` now 0.18 → still below threshold → escalates to Twilio SMS.  
6. After 10 min, staff restock → sensor sends `value: 0.4` → Flink computes `supply_level > 0.3` → auto-resolves alert → updates `resolved_at`.  
7. Dashboard (React + WebSocket) receives `alert_resolved` event → updates UI.
- **Failure modes:** 
- **Budgets:** 
- **Build/Buy:** **Real-time state engine**:**build**(**Apache Flink**); **Idempotency layer**:**reuse**(**Redis**); **SMS/Voice alerts**:**buy**(**Twilio**); **Photo storage**:**buy**(**S3**)
- **Derived requirements:** Must support 100+ concurrent staff reports per minute.; Must store sensor data for 90 days (retention policy).; Must support geofencing: alerts only for assets within 500m of a nurse station.; Must allow override of auto-resolution via `admin` role (JWT).; Must log all alert state transitions to CloudWatch for audit.

**VALUE:** ~€155,885  [range €13,500–€1,800,000] — recovers the EVI attributed to: Poor facility hygiene, maintenance, and basic care conditions (directional; hardens with the clinic's real volume + pricing)

**VERIFICATION:** SOLVES: partly — addresses real-time monitoring but ignores root causes of poor hygiene (e.g., staff behavior, cleaning protocols, or supply chain failures).

GAP: no mechanism to detect or prevent sensor spoofing or false data injection (e.g., a malicious actor or faulty sensor reporting artificially high cleanliness_score).

HARDEN: enforce sensor data integrity via signed MQTT messages with X.509 certificates and validate `confidence` > 0.8 before processing readings.

⚠️ FLAGS: ['TDR has no failure modes (FMEA)', 'TDR has no budget with a number', "verification: mechanism only 'partly' solves the painpoint"]