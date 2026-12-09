from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.services.supabase_rest import SupabaseRestError

RetrievalFailureCategory = Literal[
    "empty_results",
    "missing_sql_function",
    "permission_denied",
    "database_unavailable",
    "invalid_query",
    "unexpected_internal_error",
]


class StrategyDiagnostic(BaseModel):
    model_config = ConfigDict(frozen=True)

    strategy: str
    executed: bool = True
    outcome: Literal["success", "empty_results", "degraded", "failed"] = "success"
    failure_category: RetrievalFailureCategory | None = None
    result_count: int = 0
    latency_ms: float = 0.0
    detail: str | None = None


def classify_supabase_error(error: SupabaseRestError) -> RetrievalFailureCategory:
    code = (error.upstream_code or "").upper()
    if error.status_code == 404 or code in {"PGRST202", "42883"}:
        return "missing_sql_function"
    if error.status_code in {401, 403} or code == "42501":
        return "permission_denied"
    if error.status_code == 400 or code.startswith("22"):
        return "invalid_query"
    if error.status_code in {502, 503, 504} or code in {
        "ConnectError",
        "ReadTimeout",
        "ConnectTimeout",
        "TimeoutException",
    }:
        return "database_unavailable"
    return "unexpected_internal_error"


class DiagnosticSummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    query_intent: str
    retrieval_mode: str
    fallback_used: bool = False
    strategies: list[StrategyDiagnostic] = Field(default_factory=list)
