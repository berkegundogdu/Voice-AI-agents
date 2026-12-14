import re
import time
import asyncio
from typing import Dict, Any, Optional, Tuple, List
from pydantic import BaseModel, Field, field_validator


# ==========================================
# 1. Phonetic & Turkish-Aware Fuzzy Engine
# ==========================================
def normalize_turkish_text(text: str) -> str:
    """Normalizes Turkish specific characters and trims noisy STT tokens."""
    char_map = {
        'ı': 'i', 'İ': 'i', 'I': 'i',
        'ş': 's', 'Ş': 's',
        'ğ': 'g', 'Ğ': 'g',
        'ü': 'u', 'Ü': 'u',
        'ö': 'o', 'Ö': 'o',
        'ç': 'c', 'Ç': 'c'
    }
    lowered = text.lower().strip()
    for tr_char, en_char in char_map.items():
        lowered = lowered.replace(tr_char, en_char)
    # Remove noise punctuation
    return re.sub(r"[^\w\s]", "", lowered)


def levenshtein_distance(s1: str, s2: str) -> int:
    """Memory-optimized dynamic programming calculation for fuzzy slot matching."""
    if len(s1) < len(s2):
        return levenshtein_distance(s2, s1)
    if len(s2) == 0:
        return len(s1)

    previous_row = range(len(s2) + 1)
    for i, c1 in enumerate(s1):
        current_row = [i + 1]
        for j, c2 in enumerate(s2):
            insertions = previous_row[j + 1] + 1
            deletions = current_row[j] + 1
            substitutions = previous_row[j] + (c1 != c2)
            current_row.append(min(insertions, deletions, substitutions))
        previous_row = current_row
    return previous_row[-1]


# ==========================================
# 2. Strict Enterprise Payload Schemas
# ==========================================
class EnterpriseVoiceLead(BaseModel):
    caller_intent: str
    phone_number: str
    resolved_department: str
    confidence_score: float = Field(ge=0.0, le=1.0)
    raw_transcript: str
    dispatch_timestamp: float = Field(default_factory=time.time)

    @field_validator("phone_number")
    @classmethod
    def sanitize_phone_number(cls, v: str) -> str:
        cleaned = re.sub(r"[^\d+]", "", v)
        if len(cleaned) < 10:
            raise ValueError("Phone number must have at least 10 valid digits.")
        return cleaned


# ==========================================
# 3. FDE Real-time Guardrail Gateway
# ==========================================
class VoiceAgentFDEGateway:
    def __init__(self):
        # Target enterprise CRM endpoints / department schemas
        self.enterprise_routing_table = {
            "servis_randevusu": ["servis", "bakim", "periyodik bakim", "ariza", "onarım randevusu"],
            "test_surusu": ["test surusu", "deneme surusu", "arac surusu", "test drive"],
            "fiyat_teklifi": ["fiyat", "teklif", "kampanya", "kredi faiz", "satis"],
            "hasar_kaydi": ["hasar", "kaza", "sigorta", "kasko ihbar"]
        }
        self.max_allowed_distance = 3

    def match_intent_slot(self, raw_slot: str) -> Tuple[Optional[str], float]:
        """Resolves noisy voice transcript slots into deterministic enterprise enums."""
        normalized_query = normalize_turkish_text(raw_slot)
        best_dept = None
        min_distance = float("inf")

        for dept, aliases in self.enterprise_routing_table.items():
            for alias in aliases:
                norm_alias = normalize_turkish_text(alias)
                dist = levenshtein_distance(normalized_query, norm_alias)
                if dist < min_distance:
                    min_distance = dist
                    best_dept = dept

        if min_distance <= self.max_allowed_distance:
            # Score formula: 1.0 = perfect match
            confidence = max(0.0, 1.0 - (min_distance / 10.0))
            return best_dept, confidence

        return None, 0.0

    async def execute_in_flight_gate(self, extracted_slots: Dict[str, Any], raw_transcript: str) -> Dict[str, Any]:
        """
        Sub-20ms in-flight execution gate:
        - Prevents hallucinations from reaching CRM/DB
        - Triggers instant fallback to human agents on ambiguity
        - Dispatches verified payloads asynchronously
        """
        start_time = time.perf_counter()
        raw_dept = extracted_slots.get("department", "")

        resolved_dept, confidence = self.match_intent_slot(raw_dept)

        # Guardrail Gate 1: Check confidence threshold
        if not resolved_dept or confidence < 0.70:
            elapsed_ms = (time.perf_counter() - start_time) * 1000
            return {
                "status": "FALLBACK_TRIGGERED",
                "action": "TRANSFER_TO_HUMAN_AGENT",
                "reason": f"Noisy voice slot '{raw_dept}' could not be safely mapped.",
                "latency_ms": round(elapsed_ms, 2)
            }

        # Guardrail Gate 2: Schema validation & phone check
        try:
            payload = EnterpriseVoiceLead(
                caller_intent=extracted_slots.get("intent", "general_inquiry"),
                phone_number=extracted_slots.get("phone", ""),
                resolved_department=resolved_dept,
                confidence_score=confidence,
                raw_transcript=raw_transcript
            )

            # Simulated sub-50ms async enterprise CRM dispatch (Salesforce/Postgres/Webhook)
            await asyncio.sleep(0.015)

            elapsed_ms = (time.perf_counter() - start_time) * 1000
            return {
                "status": "SUCCESS",
                "crm_synced": True,
                "payload": payload.model_dump(),
                "latency_ms": round(elapsed_ms, 2)
            }

        except Exception as err:
            elapsed_ms = (time.perf_counter() - start_time) * 1000
            return {
                "status": "VALIDATION_FAILED",
                "action": "RETRY_AUDIO_SLOT_EXTRACTION",
                "error": str(err),
                "latency_ms": round(elapsed_ms, 2)
            }


# ==========================================
# 4. Latency & Reliability Test Bench
# ==========================================
async def run_fde_benchmarks():
    print("=" * 65)
    print("Voice Agent FDE Gateway Performance Benchmark")
    print("=" * 65)

    gateway = VoiceAgentFDEGateway()

    test_cases: List[Dict[str, Any]] = [
        {
            "name": "Noisy Automotive Service Call (Turkish Accent / Typos)",
            "transcript": "iyi gunler yillik periyoduk bakim randevusu almak istiyordum",
            "slots": {"department": "periyoduk bakim", "phone": "05550000000", "intent": "service_booking"}
        },
        {
            "name": "Test Drive Booking (Phonetic Ambiguity)",
            "transcript": "yeni model aracin deneme surusu hakkinda bilgi rica ederim",
            "slots": {"department": "deneme surusuu", "phone": "05321112233", "intent": "test_drive"}
        },
        {
            "name": "Ambiguous / Hallucinatory STT Output (Trigger Fallback)",
            "transcript": "ben garip bir sey soracaktim ama neyse",
            "slots": {"department": "alakasiz_konu_123", "phone": "05320000000", "intent": "unknown"}
        }
    ]

    for tc in test_cases:
        print(f"\n[Scenario]: {tc['name']}")
        print(f" Raw Audio Transcript : \"{tc['transcript']}\"")
        res = await gateway.execute_in_flight_gate(tc['slots'], tc['transcript'])
        print(f" Execution Status     : {res['status']}")
        print(f" Total Gate Latency   : {res['latency_ms']} ms")
        if res['status'] == 'SUCCESS':
            print(
                f" Resolved Department  : {res['payload']['resolved_department']} (Conf: {res['payload']['confidence_score']})")
        else:
            print(f" Fallback Action      : {res['action']} -> {res['reason']}")

    print("\n" + "=" * 65)


if __name__ == "__main__":
    asyncio.run(run_fde_benchmarks())
