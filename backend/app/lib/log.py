import time
from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy.orm import Session

from app.db.models import ProviderLog


@contextmanager
def log_provider(
    session: Session,
    *,
    provider: str,
    model: str,
    input_units: int = 0,
    cost_estimate: int = 0,
    prompt_version: str | None = None,
) -> Generator[dict]:
    started = time.perf_counter()
    # The caller fills usage and cost once the provider answers; the row is written on exit.
    record = {"input_units": input_units, "cost_estimate": cost_estimate}
    try:
        yield record
    finally:
        session.add(
            ProviderLog(
                provider=provider,
                model=model,
                input_units=record["input_units"],
                cost_estimate=record["cost_estimate"],
                latency_ms=int((time.perf_counter() - started) * 1000),
                prompt_version=prompt_version,
            )
        )
        session.commit()
