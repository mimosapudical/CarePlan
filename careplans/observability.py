"""Metadata-only, no-throw Langfuse boundary for CarePlan."""
from __future__ import annotations
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal
import hashlib, hmac, logging, os, time
from typing import Any, Iterator, Mapping
logger = logging.getLogger(__name__)
_client: Any | None = None
_pid: int | None = None
_attempted = False
def _enabled() -> bool: return os.getenv("CAREPLAN_OBSERVABILITY_ENABLED", "false").lower() in {"1","true","yes"}
def _call(fn):
    try: return fn()
    except Exception:
        logger.warning("careplan_observability: SDK operation failed")
        return None
_safe_sdk_call = _call
def get_observability_client() -> Any | None:
    global _client, _pid, _attempted
    if _pid != os.getpid(): _client, _pid, _attempted = None, os.getpid(), False
    if not _enabled() or _attempted: return _client
    _attempted = True
    if not os.getenv("LANGFUSE_PUBLIC_KEY") or not os.getenv("LANGFUSE_SECRET_KEY"): return None
    try:
        from langfuse import Langfuse
        _client = Langfuse(public_key=os.environ["LANGFUSE_PUBLIC_KEY"], secret_key=os.environ["LANGFUSE_SECRET_KEY"], base_url=os.getenv("LANGFUSE_BASE_URL") or None, environment=os.getenv("LANGFUSE_TRACING_ENVIRONMENT", "development"), timeout=int(os.getenv("CAREPLAN_OBSERVABILITY_TIMEOUT_SECONDS", "2")), should_export_span=lambda span: getattr(span, "name", "").startswith("careplan."))
    except Exception: logger.warning("careplan_observability: client initialization unavailable")
    return _client
@dataclass
class SafeObservation:
    raw: Any | None = None
    def update(self, *, metadata: Mapping[str, Any] | None = None, **fields: Any) -> None:
        if self.raw is not None: _call(lambda: self.raw.update(**({**({"metadata":dict(metadata)} if metadata is not None else {}), **{k:v for k,v in fields.items() if k in {"usage_details","cost_details","level"}}})))
    def end(self) -> None:
        if self.raw is not None: _call(self.raw.end)
    def generation(self, model: str) -> "SafeObservation":
        return SafeObservation(_call(lambda: self.raw.start_observation(name="careplan.gemini.generate", as_type="generation", model=model, model_parameters={"temperature":.2}, metadata={"provider":"google_vertex_ai"})) if self.raw else None)
def _correlation(value: str) -> str | None:
    key=os.getenv("CAREPLAN_TELEMETRY_CORRELATION_KEY")
    return hmac.new(key.encode(), value.encode(), hashlib.sha256).hexdigest() if key else None
@contextmanager
def workflow_observation(*, careplan_id: str, backend: str, automatic_retry: int | None, manual_retry_count: int | None) -> Iterator[SafeObservation]:
    metadata={"application":"careplan","workflow":"careplan.generate","backend":backend,"automatic_retry":automatic_retry,"manual_retry_count":manual_retry_count}
    if (correlation:=_correlation(careplan_id)): metadata["workflow_correlation"]=correlation
    client=get_observability_client(); observation=SafeObservation(_call(lambda: client.start_observation(name="careplan.generate.attempt",as_type="span",metadata=metadata)) if client else None); started=time.monotonic()
    try:
        yield observation
    except Exception:
        observation.update(metadata={"outcome":"failed","failure_category":"workflow_failure","duration_ms":round((time.monotonic()-started)*1000,3)},level="ERROR"); raise
    else: observation.update(metadata={"outcome":"succeeded","duration_ms":round((time.monotonic()-started)*1000,3)})
    finally: observation.end()
@contextmanager
def generation_observation(parent: SafeObservation | None, *, model: str, temperature: float = .2) -> Iterator[SafeObservation]:
    observation=(parent or SafeObservation()).generation(model); started=time.monotonic()
    try: yield observation
    except Exception:
        observation.update(metadata={"outcome":"provider_failure","failure_category":"provider_api_failure","latency_ms":round((time.monotonic()-started)*1000,3)},level="ERROR"); raise
    finally: observation.end()
def extract_gemini_usage(response: Any) -> dict[str,int] | None:
    usage=getattr(response,"usage_metadata",None); result={}
    for target,source in {"input":"prompt_token_count","output":"candidates_token_count","cached_input":"cached_content_token_count","thinking":"thoughts_token_count","total":"total_token_count"}.items():
        if isinstance(value:=getattr(usage,source,None),int) and value>=0: result[target]=value
    return result or None
def estimate_generation_cost(usage: Mapping[str,int] | None, prices: Mapping[str,Decimal | str] | None) -> dict[str,float] | None:
    if not usage or not prices:return None
    return {kind:float(Decimal(usage[kind])*Decimal(str(price))/Decimal(1000000)) for kind,price in prices.items() if kind in usage} or None
def safe_flush() -> None:
    if (client:=get_observability_client()): _call(client.flush)
