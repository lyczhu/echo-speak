from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def new_id() -> str:
    return str(uuid.uuid4())


def naive_utcnow() -> datetime:
    """Naive UTC, matching what the DateTime columns store: SQLite keeps no timezone."""
    return datetime.now(UTC).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class OwnedMixin(TimestampMixin):
    # Single-user now; the column exists so multi-user later does not need a migration.
    user_id: Mapped[str] = mapped_column(String, default="local", nullable=False)


class User(TimestampMixin, Base):
    __tablename__ = "user"

    id: Mapped[str] = mapped_column(String, primary_key=True)  # always 'local'
    profile: Mapped[dict] = mapped_column(JSON, default=dict)
    listening_level: Mapped[int] = mapped_column(Integer, default=2)
    speaking_level: Mapped[int] = mapped_column(Integer, default=2)
    onboarded_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Material(OwnedMixin, Base):
    __tablename__ = "material"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String)  # email / diagram / text / scenario_pack
    title: Mapped[str] = mapped_column(String)
    raw_text: Mapped[str | None] = mapped_column(String, nullable=True)
    file_path: Mapped[str | None] = mapped_column(String, nullable=True)
    parsed: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    parse_source: Mapped[str | None] = mapped_column(String, nullable=True)


class Scenario(OwnedMixin, Base):
    __tablename__ = "scenario"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    slug: Mapped[str] = mapped_column(String, unique=True)
    domain: Mapped[str] = mapped_column(String)  # daily / dev / client / job
    title_en: Mapped[str | None] = mapped_column(String, nullable=True)
    role_prompt: Mapped[str] = mapped_column(String)
    goal: Mapped[str] = mapped_column(String)
    chunk_seeds: Mapped[list] = mapped_column(JSON, default=list)
    prompts: Mapped[list] = mapped_column(JSON, default=list)
    # 1-3 English must-say points per scene; roleplay goals are judged against these.
    goal_points: Mapped[list] = mapped_column(JSON, default=list)


class Session(OwnedMixin, Base):
    __tablename__ = "session"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    # material_drill / scenario / diagram_explain / conversation
    type: Mapped[str] = mapped_column(String)
    material_id: Mapped[str | None] = mapped_column(ForeignKey("material.id"), nullable=True)
    scenario_id: Mapped[str | None] = mapped_column(ForeignKey("scenario.id"), nullable=True)
    difficulty: Mapped[int] = mapped_column(Integer)
    # The level this session opened at; an in-session slowdown is difficulty < opening_level.
    opening_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # "I don't understand" taps in this session; two of them slow this session down.
    misses: Mapped[int] = mapped_column(Integer, default=0)
    # The sentence this session was actually built on; retelling is judged against it.
    prompt_text: Mapped[str | None] = mapped_column(String, nullable=True)
    # Hints are generated once per session when the learner asks for them.
    question_zh: Mapped[str | None] = mapped_column(String, nullable=True)
    model_answer: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, default="active")
    started_at: Mapped[datetime] = mapped_column(DateTime, default=naive_utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Turn(OwnedMixin, Base):
    __tablename__ = "turn"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    session_id: Mapped[str] = mapped_column(ForeignKey("session.id"), index=True)
    index: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String)  # listen_retell / speak_answer / repeat_after
    audio_path: Mapped[str | None] = mapped_column(String, nullable=True)
    audio_mime: Mapped[str | None] = mapped_column(String, nullable=True)
    audio_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    transcript: Mapped[str | None] = mapped_column(String, nullable=True)
    transcript_edited: Mapped[bool] = mapped_column(Boolean, default=False)
    target_text: Mapped[str | None] = mapped_column(String, nullable=True)
    retell_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    assessment: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    analyze_pending: Mapped[bool] = mapped_column(Boolean, default=False)
    # The learner read the reference answer instead of answering on their own; only the
    # pronunciation of that take is judged.
    assisted: Mapped[bool] = mapped_column(Boolean, default=False)
    tts_audio_path: Mapped[str | None] = mapped_column(String, nullable=True)


class FeedbackItem(OwnedMixin, Base):
    __tablename__ = "feedback_item"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    turn_id: Mapped[str] = mapped_column(ForeignKey("turn.id"), index=True)
    type: Mapped[str] = mapped_column(String)  # pronunciation / grammar / chunk / fluency
    severity: Mapped[str] = mapped_column(String)  # blocking / noticeable / polish
    span: Mapped[str | None] = mapped_column(String, nullable=True)
    sayable_version: Mapped[str] = mapped_column(String)
    advanced_version: Mapped[str | None] = mapped_column(String, nullable=True)
    reason_zh: Mapped[str] = mapped_column(String)
    level_tag: Mapped[str] = mapped_column(String)  # i / i+1 / i+2
    show_in_repeat: Mapped[bool] = mapped_column(Boolean, default=False)


class Chunk(OwnedMixin, Base):
    __tablename__ = "chunk"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    text_en: Mapped[str] = mapped_column(String)
    intent_zh: Mapped[str] = mapped_column(String)
    scenario_slug: Mapped[str | None] = mapped_column(String, nullable=True)
    source_turn_id: Mapped[str | None] = mapped_column(ForeignKey("turn.id"), nullable=True)
    # SM-2 state: ef stored as a hundredths integer (250 = 2.50) so comparisons stay exact on SQLite.
    ef: Mapped[int] = mapped_column(Integer, default=250)
    interval: Mapped[int] = mapped_column(Integer, default=0)
    reps: Mapped[int] = mapped_column(Integer, default=0)
    lapses: Mapped[int] = mapped_column(Integer, default=0)
    due_at: Mapped[datetime] = mapped_column(DateTime, default=naive_utcnow)


class Weakness(OwnedMixin, Base):
    __tablename__ = "weakness"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String)  # phoneme / grammar_pattern / missing_chunk
    key: Mapped[str] = mapped_column(String)
    evidence_count: Mapped[int] = mapped_column(Integer, default=1)
    first_seen: Mapped[datetime] = mapped_column(DateTime, default=naive_utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime, default=naive_utcnow)
    ef: Mapped[int] = mapped_column(Integer, default=250)
    interval: Mapped[int] = mapped_column(Integer, default=0)
    due_at: Mapped[datetime] = mapped_column(DateTime, default=naive_utcnow)


class Rubric(OwnedMixin, Base):
    __tablename__ = "rubric"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    material_id: Mapped[str] = mapped_column(ForeignKey("material.id"))
    level: Mapped[str] = mapped_column(String)  # L1 / L2 / L3
    item_key: Mapped[str] = mapped_column(String)
    expectation: Mapped[str] = mapped_column(String)


class LevelEvent(OwnedMixin, Base):
    __tablename__ = "level_event"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    dimension: Mapped[str] = mapped_column(String)  # listening / speaking
    from_level: Mapped[int] = mapped_column(Integer)
    to_level: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String)  # self_select / auto / manual
    reason: Mapped[str] = mapped_column(
        String
    )  # auto_up / auto_down / retell_miss / manual / self_select
    session_id: Mapped[str | None] = mapped_column(String, nullable=True)


class ProviderLog(OwnedMixin, Base):
    __tablename__ = "provider_log"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    provider: Mapped[str] = mapped_column(String)
    model: Mapped[str] = mapped_column(String)
    input_units: Mapped[int] = mapped_column(Integer, default=0)
    cost_estimate: Mapped[int] = mapped_column(Integer, default=0)  # micro-units
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    prompt_version: Mapped[str | None] = mapped_column(String, nullable=True)


class ChatSession(OwnedMixin, Base):
    __tablename__ = "chat_session"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    mode: Mapped[str] = mapped_column(String)  # roleplay / free
    scenario_slug: Mapped[str | None] = mapped_column(String, nullable=True)
    # Frozen at open: the level drives reply length, the rate drives audio speed.
    level: Mapped[int] = mapped_column(Integer)
    rate: Mapped[float] = mapped_column(Float)
    goal_points: Mapped[list] = mapped_column(JSON, default=list)
    soft_limit_sec: Mapped[int] = mapped_column(Integer)
    hard_limit_sec: Mapped[int] = mapped_column(Integer)
    turn_count: Mapped[int] = mapped_column(Integer, default=0)
    spoken_ms: Mapped[int] = mapped_column(Integer, default=0)
    confusion_count: Mapped[int] = mapped_column(Integer, default=0)
    review_status: Mapped[str] = mapped_column(String, default="none")  # none/pending/ready/failed
    review_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # One extension per session: the proposal buys time before the hard stop, never after it.
    extended: Mapped[bool] = mapped_column(Boolean, default=False)
    # A pressed hint is not a turn, so the counter is what keeps prompted speech visible to review.
    hint_used: Mapped[int] = mapped_column(Integer, default=0)
    opened_at: Mapped[datetime] = mapped_column(DateTime, default=naive_utcnow)
    ends_at: Mapped[datetime] = mapped_column(DateTime, default=naive_utcnow)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ChatTurn(OwnedMixin, Base):
    __tablename__ = "chat_turn"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    session_id: Mapped[str] = mapped_column(ForeignKey("chat_session.id"), index=True)
    idx: Mapped[int] = mapped_column(Integer)
    role: Mapped[str] = mapped_column(String)  # user / ai
    # Client-generated so a retried submission replays instead of re-running the providers.
    utterance_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    audio_path: Mapped[str | None] = mapped_column(String, nullable=True)
    audio_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    transcript: Mapped[str | None] = mapped_column(String, nullable=True)
    transcript_edited: Mapped[bool] = mapped_column(Boolean, default=False)
    # What the learner heard, marker already stripped: a replay re-emits these sentences and the
    # parsed hint without calling the providers again.
    reply: Mapped[str | None] = mapped_column(String, nullable=True)
    hint: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    asr_conf: Mapped[float | None] = mapped_column(Float, nullable=True)
    interrupted: Mapped[bool] = mapped_column(Boolean, default=False)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String, nullable=True)
