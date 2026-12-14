 # Voice Agent FDE Gateway

Author: Berke Gündoğdu

A real time **Front Door Engineering (FDE) Gateway** for enterprise voice agents, designed to prevent noisy or hallucinated speech to text outputs from reaching downstream CRM and database systems.

The gateway acts as a deterministic validation and routing layer between a voice agent and enterprise systems. It normalizes Turkish speech to text output, resolves noisy department names using fuzzy matching, validates structured payloads, applies confidence based guardrails, and automatically falls back to a human agent when an input cannot be safely resolved.

## Key Features

* 🇹🇷 **Turkish aware text normalization**

  * Handles Turkish characters such as `ş`, `ğ`, `ü`, `ö`, `ç`, and `ı`
  * Removes punctuation and normalizes noisy STT output

* 🔍 **Fuzzy intent/department matching**

  * Uses memory efficient Levenshtein distance
  * Maps noisy speech recognition outputs to deterministic enterprise department enums

* 🛡️ **Real time guardrail gateway**

  * Prevents low confidence voice inputs from reaching downstream systems
  * Automatically triggers human agent fallback for ambiguous inputs

* 📋 **Strict enterprise payload validation**

  * Uses Pydantic schemas
  * Validates phone numbers
  * Enforces confidence score boundaries

* ⚡ **Asynchronous execution**

  * Uses Python `asyncio`
  * Designed around low latency in flight validation and dispatch

* 📊 **Built in benchmark suite**

  * Tests noisy Turkish automotive service calls
  * Tests phonetic ambiguity
  * Tests hallucinated/irrelevant STT outputs

## Architecture

```text
                    Voice Agent / STT
                           │
                           ▼
                 ┌─────────────────────┐
                 │  Raw Voice Output   │
                 └──────────┬──────────┘
                            │
                            ▼
                 ┌─────────────────────┐
                 │ Turkish Normalizer  │
                 │                     │
                 │ • Character mapping│
                 │ • Lowercasing       │
                 │ • Noise removal    │
                 └──────────┬──────────┘
                            │
                            ▼
                 ┌─────────────────────┐
                 │  Fuzzy Slot Matcher │
                 │                     │
                 │ Levenshtein Distance│
                 └──────────┬──────────┘
                            │
                     Confidence Check
                       /           \
                     PASS           FAIL
                      │               │
                      ▼               ▼
             ┌────────────────┐  ┌─────────────────┐
             │ Schema & Phone │  │ Human Agent     │
             │ Validation     │  │ Fallback        │
             └───────┬────────┘  └─────────────────┘
                     │
                     ▼
             ┌────────────────┐
             │ Async Dispatch │
             │ CRM / Webhook  │
             └────────────────┘
```

## Supported Enterprise Departments

The current routing table supports four enterprise intents:

| Department         | Example phrases                                         |
| ------------------ | ------------------------------------------------------- |
| `servis_randevusu` | servis, bakım, periyodik bakım, arıza, onarım randevusu |
| `test_surusu`      | test sürüşü, deneme sürüşü, araç sürüşü, test drive     |
| `fiyat_teklifi`    | fiyat, teklif, kampanya, kredi faizi, satış             |
| `hasar_kaydi`      | hasar, kaza, sigorta, kasko ihbar                       |

These aliases are normalized before fuzzy matching, allowing the system to handle common STT errors such as:

```text
"periyoduk bakim"
        ↓
"periyodik bakim"
        ↓
servis_randevusu
```

## How the Guardrail Works

The gateway uses a deterministic multi stage validation process.

### 1. Normalize the STT output

Turkish specific characters are normalized:

```text
ı → i
ş → s
ğ → g
ü → u
ö → o
ç → c
```

Punctuation is also removed before matching.

### 2. Calculate fuzzy similarity

The normalized department is compared against all known enterprise aliases using **Levenshtein distance**.

A lower distance means the input is closer to a known department.

### 3. Apply the confidence gate

The gateway only accepts a match when:

```text
Levenshtein distance ≤ 3
AND
confidence ≥ 0.70
```

The confidence score is calculated as:

```text
confidence = max(0, 1 - distance / 10)
```

### 4. Validate the enterprise payload

Accepted requests are converted into a strict `EnterpriseVoiceLead` Pydantic model.

The payload contains:

```text
caller_intent
phone_number
resolved_department
confidence_score
raw_transcript
dispatch_timestamp
```

Phone numbers are sanitized and must contain at least 10 valid digits.

### 5. Fallback when unsafe

If the department cannot be confidently resolved:

```text
FALLBACK_TRIGGERED
        ↓
TRANSFER_TO_HUMAN_AGENT
```

This prevents ambiguous STT output from being blindly sent to downstream enterprise systems.

## Example

A noisy Turkish voice transcript:

```text
"iyi gunler yillik periyoduk bakim randevusu almak istiyordum"
```

may produce the noisy slot:

```text
"periyoduk bakim"
```

The fuzzy matcher resolves this to:

```text
servis_randevusu
```

and generates a validated enterprise payload.

For an irrelevant STT output such as:

```text
"alakasiz_konu_123"
```

the gateway rejects the request and triggers:

```text
TRANSFER_TO_HUMAN_AGENT
```

## Running the Project

### Requirements

* Python 3.10+
* Pydantic 2.x

Install the dependency:

```bash
pip install pydantic
```

### Run the benchmark

```bash
python fde_engine.py
```

The script executes the built-in benchmark suite and prints the execution status and latency for each scenario.

## Benchmark Scenarios

The included test bench contains three scenarios:

### 1. Noisy Automotive Service Call

Tests Turkish STT errors and fuzzy matching:

```text
"iyi gunler yillik periyoduk bakim randevusu almak istiyordum"
```

Expected behavior:

```text
SUCCESS
→ servis_randevusu
```

### 2. Test Drive / Phonetic Ambiguity

Tests a slightly corrupted department slot:

```text
"deneme surusuu"
```

Expected behavior:

```text
SUCCESS
→ test_surusu
```

### 3. Ambiguous / Hallucinatory STT Output

Tests an input that cannot be safely mapped:

```text
"alakasiz_konu_123"
```

Expected behavior:

```text
FALLBACK_TRIGGERED
→ TRANSFER_TO_HUMAN_AGENT
```

## Project Structure

```text
.
├── fde_engine.py
└── README.md
```

The current implementation is intentionally self-contained so the FDE gateway, validation logic, routing table, and benchmark suite can be evaluated from a single Python file.

## Design Principles

### Deterministic over probabilistic

The voice agent may be probabilistic, but the final enterprise routing decision should be deterministic.

The gateway therefore provides a controlled boundary between:

```text
Probabilistic Voice Agent
          ↓
Deterministic FDE Layer
          ↓
Enterprise Systems
```

### Fail safely

When the system is uncertain, it does not attempt to guess the user's department.

Instead, it returns:

```text
FALLBACK_TRIGGERED
```

and routes the request to a human agent.

### Validate before dispatch

Enterprise payloads are validated before simulated downstream dispatch.

This creates a safety boundary that can later sit in front of systems such as:

* CRM
* PostgreSQL
* Webhooks
* Enterprise APIs
* Customer-service platforms

## Performance

The gateway measures execution latency using `time.perf_counter()` and reports:

```text
latency_ms
```

The current benchmark also includes an asynchronous simulated dispatch stage using `asyncio`.

The latency numbers printed by the benchmark are **environment-dependent measurements**, not fixed performance guarantees.

## Extending the Gateway

Additional departments can be added to the routing table:

```python
self.enterprise_routing_table = {
    "servis_randevusu": [
        "servis",
        "bakim",
        "periyodik bakim"
    ],
    "test_surusu": [
        "test surusu",
        "deneme surusu"
    ],
    "new_department": [
        "alias 1",
        "alias 2"
    ]
}
```

The same fuzzy matching and confidence gating pipeline will automatically apply to the new department.

## Future Improvements

Potential production extensions include:

* Replace the in memory routing table with a configuration service
* Add configurable confidence thresholds per intent
* Add structured logging and observability
* Add distributed tracing
* Connect the dispatch layer to a real CRM API
* Add retry policies and circuit breakers
* Add comprehensive unit and integration tests
* Add metrics for false positive and false negative routing
* Introduce more advanced phonetic matching for Turkish speech
* Add authentication and authorization for downstream enterprise APIs

## Disclaimer

This repository is a prototype implementation of an FDE gateway.

The CRM/database dispatch is simulated for benchmarking purposes. It does not directly connect to Salesforce, PostgreSQL, or other production enterprise systems.

## License

Add your preferred license before publishing this repository.

