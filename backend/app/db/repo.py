from datetime import datetime, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.db.models import (
    ChatSession,
    Chunk,
    FeedbackItem,
    LevelEvent,
    Scenario,
    Turn,
    User,
    Weakness,
    naive_utcnow,
)
from app.db.models import Session as DrillSession
from app.domain.drill import can_be_repeat_target
from app.domain.level import ExpressionSession
from app.domain.sm2 import Sm2State, review
from app.domain.weakness import WeaknessHint, WeaknessKind, normalize_text
from app.lib.time import local_day_start_utc, to_local

# Product-defined domain order; alphabetical tie-breaking would not reflect priority.
DOMAIN_ORDER = {"daily": 0, "dev": 1, "client": 2, "job": 3}


class Repo:
    def __init__(self, session: Session) -> None:
        self.s = session

    # scenario
    def find_scenario_by_slug(self, slug: str) -> Scenario | None:
        return self.s.scalar(select(Scenario).where(Scenario.slug == slug))

    def find_scenario_by_id(self, scenario_id: str) -> Scenario | None:
        return self.s.get(Scenario, scenario_id)

    def list_scenarios(self) -> list[Scenario]:
        return sorted(
            self.s.scalars(select(Scenario)).all(),
            key=lambda row: (DOMAIN_ORDER.get(row.domain, 9), row.slug),
        )

    def rank_scenarios(self, pool: list[str] | None = None) -> list[tuple[Scenario, dict]]:
        """Every candidate scene, best next first, with the evidence that ranked it. The scene left
        alone the longest leads, whichever mode touched it last; due chunks and weakness only break
        a tie, because as a rank of their own they pinned the same scenes to the top for good."""
        scenarios = self.list_scenarios()
        if pool:
            wanted = set(pool)
            scenarios = [row for row in scenarios if row.slug in wanted]
        if not scenarios:
            return []
        due = self.due_scenario_slugs()
        practiced = self.last_practiced_by_slug()
        ranked: list[tuple[tuple, Scenario, dict]] = []
        for scenario in scenarios:
            last = self.latest_session(scenario.id)
            weakness = self.session_weakness_count(last.id) if last else 0
            evidence = 0 if scenario.slug in due else 1 if weakness else 2
            last_practiced = practiced.get(scenario.slug)
            key = (
                last_practiced or datetime.min,
                evidence,
                DOMAIN_ORDER.get(scenario.domain, 9),
                scenario.slug,
            )
            ranked.append(
                (
                    key,
                    scenario,
                    {
                        "due": scenario.slug in due,
                        "weakness": weakness,
                        "lastPracticedAt": last_practiced,
                    },
                )
            )
        ranked.sort(key=lambda row: row[0])
        return [(scenario, evidence) for _, scenario, evidence in ranked]

    def pick_scenario(self, pool: list[str] | None = None) -> tuple[Scenario, dict] | None:
        ranked = self.rank_scenarios(pool)
        return ranked[0] if ranked else None

    def last_practiced_by_slug(self) -> dict[str, datetime]:
        """A scene counts as practiced whichever mode touched it: drills and roleplay both leave a
        rest behind, so recency read from one of them alone keeps picking the same scene."""
        rows = self.s.execute(
            select(Scenario.slug, func.max(DrillSession.started_at))
            .join(DrillSession, DrillSession.scenario_id == Scenario.id)
            .group_by(Scenario.slug)
        ).all()
        practiced = {slug: at for slug, at in rows if at is not None}
        chats = self.s.execute(
            select(ChatSession.scenario_slug, func.max(ChatSession.opened_at))
            .where(ChatSession.scenario_slug.is_not(None))
            .group_by(ChatSession.scenario_slug)
        ).all()
        for slug, at in chats:
            if at is not None and at > practiced.get(slug, datetime.min):
                practiced[slug] = at
        return practiced

    def latest_session(self, scenario_id: str) -> DrillSession | None:
        return self.s.scalars(
            select(DrillSession)
            .where(DrillSession.scenario_id == scenario_id)
            .order_by(DrillSession.started_at.desc())
        ).first()

    def due_scenario_slugs(self, now: datetime | None = None) -> set[str]:
        now = now or naive_utcnow()
        rows = self.s.scalars(
            select(Chunk.scenario_slug)
            .where(Chunk.due_at <= now, Chunk.scenario_slug.is_not(None))
            .distinct()
        ).all()
        return set(rows)

    def session_weakness_count(self, session_id: str) -> int:
        """Blocking feedback plus missed retells: the evidence that this scene still needs work."""
        blocking = (
            select(func.count())
            .select_from(FeedbackItem)
            .join(Turn, Turn.id == FeedbackItem.turn_id)
            .where(Turn.session_id == session_id, FeedbackItem.severity == "blocking")
        )
        misses = (
            select(func.count())
            .select_from(Turn)
            .where(
                Turn.session_id == session_id,
                Turn.kind == "listen_retell",
                Turn.retell_ok.is_(False),
            )
        )
        return int(self.s.scalar(blocking) or 0) + int(self.s.scalar(misses) or 0)

    # session
    def insert_session(
        self, *, scenario_id: str | None, difficulty: int, type: str = "scenario"
    ) -> DrillSession:
        row = DrillSession(
            type=type,
            scenario_id=scenario_id,
            difficulty=difficulty,
            opening_level=difficulty,
            status="active",
        )
        self.s.add(row)
        self.s.commit()
        self.s.refresh(row)
        return row

    def find_session(self, session_id: str) -> DrillSession | None:
        return self.s.get(DrillSession, session_id)

    def update_session(self, session_id: str, **patch: object) -> None:
        row = self.s.get(DrillSession, session_id)
        if row is None:
            return
        for key, value in patch.items():
            setattr(row, key, value)
        self.s.commit()

    # turn
    def count_turns(self, session_id: str) -> int:
        statement = select(func.count()).select_from(Turn).where(Turn.session_id == session_id)
        return int(self.s.scalar(statement) or 0)

    def count_sessions_for_scenario(self, scenario_id: str) -> int:
        """Drives prompt rotation: a scenario walks its template list in order, then starts over."""
        statement = (
            select(func.count())
            .select_from(DrillSession)
            .where(DrillSession.scenario_id == scenario_id)
        )
        return int(self.s.scalar(statement) or 0)

    def spoken_ms_today(self) -> int:
        statement = select(func.coalesce(func.sum(Turn.audio_ms), 0)).where(
            Turn.created_at >= local_day_start_utc()
        )
        return int(self.s.scalar(statement) or 0)

    def repeat_target(self, session_id: str) -> str | None:
        """The answer retake must say the sentence the coach proposed for the answer itself.

        Listening misses are read back inside the listening turn, so their feedback never enters
        this pool. Some persisted rows carry a fragment rather than a full sentence, so the
        filter runs on read as well.
        """
        rows = self.s.scalars(
            select(FeedbackItem)
            .join(Turn, Turn.id == FeedbackItem.turn_id)
            .where(
                Turn.session_id == session_id,
                Turn.kind == "speak_answer",
                FeedbackItem.show_in_repeat.is_(True),
            )
            .order_by(FeedbackItem.created_at.desc())
        ).all()
        return next(
            (row.sayable_version for row in rows if can_be_repeat_target(row.sayable_version)),
            None,
        )

    def has_answer_turn(self, session_id: str) -> bool:
        statement = (
            select(func.count())
            .select_from(Turn)
            .where(Turn.session_id == session_id, Turn.kind == "speak_answer")
        )
        return int(self.s.scalar(statement) or 0) > 0

    def active_days_last_week(self) -> int:
        since = naive_utcnow() - timedelta(days=7)
        stamps = self.s.scalars(
            select(DrillSession.started_at).where(DrillSession.started_at >= since)
        ).all()
        return len({to_local(stamp).date() for stamp in stamps})

    def speaking_streak(self) -> int:
        """Consecutive local days with recorded speaking, ending today or yesterday: a day
        not yet practised does not break the run until it is over."""
        stamps = self.s.scalars(select(Turn.created_at).where(Turn.audio_ms > 0)).all()
        days = {to_local(stamp).date() for stamp in stamps}
        cursor = to_local(naive_utcnow()).date()
        if cursor not in days:
            cursor -= timedelta(days=1)
        streak = 0
        while cursor in days:
            streak += 1
            cursor -= timedelta(days=1)
        return streak

    def insert_turn(self, **fields: object) -> Turn:
        row = Turn(**fields)
        self.s.add(row)
        self.s.commit()
        self.s.refresh(row)
        return row

    def find_turn(self, turn_id: str) -> Turn | None:
        return self.s.get(Turn, turn_id)

    def update_turn(self, turn_id: str, **patch: object) -> None:
        row = self.find_turn(turn_id)
        if row is None:
            return
        for key, value in patch.items():
            setattr(row, key, value)
        self.s.commit()

    def last_turn(self, session_id: str) -> Turn | None:
        return self.s.scalars(
            select(Turn).where(Turn.session_id == session_id).order_by(Turn.index.desc())
        ).first()

    def turns_of(self, session_id: str) -> list[Turn]:
        return list(
            self.s.scalars(
                select(Turn).where(Turn.session_id == session_id).order_by(Turn.index)
            ).all()
        )

    # feedback
    def insert_feedback(self, rows: list[dict]) -> None:
        if not rows:
            return
        self.s.add_all([FeedbackItem(**row) for row in rows])
        self.s.commit()

    def feedback_of_turn(self, turn_id: str) -> list[FeedbackItem]:
        return list(
            self.s.scalars(select(FeedbackItem).where(FeedbackItem.turn_id == turn_id)).all()
        )

    # chunk / weakness
    def due_chunks(self, now: datetime | None = None) -> list[Chunk]:
        """Oldest due first: the queue is a schedule, so insertion order must not decide which
        sentence is reviewed next."""
        now = now or naive_utcnow()
        return list(
            self.s.scalars(
                select(Chunk).where(Chunk.due_at <= now).order_by(Chunk.due_at.asc())
            ).all()
        )

    def upsert_chunk(self, **fields: object) -> None:
        """One row per sentence: saying it well again refreshes where it came from, and the
        schedule only moves when a review take actually grades it."""
        text_en = fields.get("text_en")
        row = self.s.scalar(select(Chunk).where(Chunk.text_en == text_en)) if text_en else None
        if row is None:
            self.s.add(Chunk(**fields))
        else:
            row.intent_zh = str(fields.get("intent_zh") or row.intent_zh)
            source = fields.get("source_turn_id")
            if source:
                row.source_turn_id = str(source)
            slug = fields.get("scenario_slug")
            if slug:
                row.scenario_slug = str(slug)
        self.s.commit()

    def find_chunk(self, chunk_id: str) -> Chunk | None:
        return self.s.get(Chunk, chunk_id)

    def chunk_by_text(self, text_en: str) -> Chunk | None:
        return self.s.scalar(select(Chunk).where(Chunk.text_en == text_en))

    def count_chunks(self) -> int:
        return int(self.s.scalar(select(func.count()).select_from(Chunk)) or 0)

    def list_chunks(self, limit: int, offset: int) -> list[Chunk]:
        return list(
            self.s.scalars(
                select(Chunk)
                .order_by(Chunk.created_at.desc(), Chunk.text_en)
                .limit(limit)
                .offset(offset)
            ).all()
        )

    def chunks_of_session(self, session_id: str) -> list[Chunk]:
        """Chunks this session earned: a clean retake stores its turn as the source."""
        turn_ids = select(Turn.id).where(Turn.session_id == session_id)
        return list(
            self.s.scalars(
                select(Chunk).where(Chunk.source_turn_id.in_(turn_ids)).order_by(Chunk.created_at)
            ).all()
        )

    def review_chunk(self, chunk_id: str, quality: int) -> None:
        """Move the chunk's SM-2 state after it was heard and retold, so the same sentence is not
        served again until it is due."""
        row = self.s.get(Chunk, chunk_id)
        if row is None:
            return
        state = review(
            Sm2State(
                ef=row.ef / 100,
                interval=row.interval,
                reps=row.reps,
                lapses=row.lapses,
                due_at=row.due_at,
            ),
            quality,
        )
        row.ef = round(state.ef * 100)
        row.interval = state.interval
        row.reps = state.reps
        row.lapses = state.lapses
        row.due_at = state.due_at
        self.s.commit()

    def bump_weakness(self, kind: WeaknessKind, key: str) -> None:
        row = self.s.scalar(select(Weakness).where(Weakness.kind == kind, Weakness.key == key))
        if row:
            row.evidence_count += 1
            row.last_seen = naive_utcnow()
        else:
            self.s.add(Weakness(kind=kind, key=key))
        self.s.commit()

    def list_weakness(self) -> list[Weakness]:
        return list(self.s.scalars(select(Weakness).order_by(Weakness.evidence_count.desc())).all())

    def source_texts(self) -> dict[str, str]:
        """Normalized key -> original readable text, recovered from turns and chunks for display.

        Weakness keys are normalized for accumulation; the casing and punctuation live in the
        source sentence (a turn's target or a chunk), so the library shows that, not the bare key.
        """
        texts: dict[str, str] = {}
        for (target,) in self.s.execute(
            select(Turn.target_text).where(Turn.target_text.is_not(None))
        ):
            if target:
                texts.setdefault(normalize_text(target), target)
        for (text_en,) in self.s.execute(select(Chunk.text_en)):
            texts.setdefault(normalize_text(text_en), text_en)
        return texts

    def recurring_weaknesses(self, min_count: int = 3, limit: int = 3) -> list[WeaknessHint]:
        rows = self.s.scalars(
            select(Weakness)
            .where(Weakness.evidence_count >= min_count)
            .order_by(Weakness.evidence_count.desc(), Weakness.key.asc())
            .limit(limit)
        ).all()
        return [WeaknessHint(kind=row.kind, key=row.key, count=row.evidence_count) for row in rows]

    # level
    def insert_level_event(self, **fields: object) -> None:
        self.s.add(LevelEvent(**fields))
        self.s.commit()

    def level_history(self) -> list[LevelEvent]:
        # created_at has second resolution on SQLite; rowid keeps same-second events in write order.
        return list(
            self.s.scalars(
                select(LevelEvent).order_by(LevelEvent.created_at.desc(), text("rowid DESC"))
            ).all()
        )

    def session_had_listening_drop(self, session_id: str) -> bool:
        """Whether this session already slowed its audio below the level it opened at."""
        session = self.find_session(session_id)
        if session is None:
            return False
        opening = session.opening_level if session.opening_level is not None else session.difficulty
        return session.difficulty < opening

    def manual_listening_protected(self) -> bool:
        """A manual listening move holds until three consecutive sessions contradict it."""
        manual = self.s.scalar(
            select(LevelEvent)
            .where(LevelEvent.dimension == "listening", LevelEvent.source == "manual")
            .order_by(LevelEvent.created_at.desc(), text("rowid DESC"))
        )
        if manual is None or manual.to_level == manual.from_level:
            return False

        direction = 1 if manual.to_level > manual.from_level else -1
        sessions = self.s.scalars(
            select(DrillSession)
            .where(
                DrillSession.status == "completed",
                DrillSession.ended_at > manual.created_at,
            )
            .order_by(DrillSession.ended_at.desc())
        ).all()
        streak = 0
        for session in sessions:
            turns = self.s.scalars(
                select(Turn).where(
                    Turn.session_id == session.id,
                    Turn.kind == "listen_retell",
                    Turn.retell_ok.is_not(None),
                )
            ).all()
            if not turns:
                break
            rate = 100.0 * sum(1 for turn in turns if turn.retell_ok) / len(turns)
            conflict = (direction > 0 and rate < 50) or (direction < 0 and rate >= 80)
            if not conflict:
                break
            streak += 1
        return streak < 3

    def get_user(self) -> User | None:
        return self.s.get(User, "local")

    def ensure_user(self) -> User:
        """The app is single-user, so the row is created on first read. Without it every caller
        invents its own fallback level and a fresh install reports inconsistent difficulties."""
        user = self.get_user()
        if user is None:
            user = User(id="local", profile={"goalNote": "", "vocabEstimate": 3000})
            self.s.add(user)
            self.s.commit()
            self.s.refresh(user)
        return user

    def mark_onboarded(self, level: int, pool: list[str] | None = None) -> None:
        user = self.ensure_user()
        user.listening_level = level
        user.speaking_level = max(1, level - 1)
        user.onboarded_at = naive_utcnow()
        if pool is not None:
            user.profile = {**(user.profile or {}), "scenarioPool": pool}
        self.s.commit()

    def update_scenario_pool(self, slugs: list[str]) -> None:
        user = self.ensure_user()
        # JSON columns are not mutation-tracked: replace the dict so the write is seen.
        user.profile = {**(user.profile or {}), "scenarioPool": slugs}
        self.s.commit()

    def update_speaking_level(self, level: int) -> None:
        user = self.ensure_user()
        user.speaking_level = level
        self.s.commit()

    def update_listening_level(self, level: int) -> None:
        """Listening drives the audio; expression level has its own calibration."""
        user = self.ensure_user()
        user.listening_level = level
        self.s.commit()

    def update_session_prompt(self, session_id: str, prompt_text: str) -> None:
        session = self.find_session(session_id)
        if session:
            session.prompt_text = prompt_text
            self.s.commit()

    def update_session_hint(self, session_id: str, *, question_zh: str, model_answer: str) -> None:
        """Written once: the hint describes the question the session was built on, so it never
        changes after the first generation."""
        session = self.find_session(session_id)
        if session:
            session.question_zh = question_zh
            session.model_answer = model_answer
            self.s.commit()

    def bump_session_miss(self, session_id: str) -> int:
        session = self.find_session(session_id)
        if session is None:
            return 0
        session.misses += 1
        self.s.commit()
        return session.misses

    def recent_retell_rates(self, limit: int = 2) -> list[float]:
        """Share of successful retells in each of the last finished sessions, oldest first."""
        sessions = self.s.scalars(
            select(DrillSession)
            .where(DrillSession.status == "completed")
            .order_by(DrillSession.ended_at.desc())
            .limit(limit)
        ).all()
        rates: list[float] = []
        for session in reversed(sessions):
            turns = self.s.scalars(select(Turn).where(Turn.session_id == session.id)).all()
            retells = [
                turn.retell_ok
                for turn in turns
                if turn.kind == "listen_retell" and turn.retell_ok is not None
            ]
            if retells:
                rates.append(100.0 * sum(1 for ok in retells if ok) / len(retells))
        return rates

    def recent_expression_stats(self, limit: int = 2) -> list[ExpressionSession]:
        """Wording evidence from the latest finished scenes, oldest first.

        Only the answer and the retake count: a failed retell is a listening miss, and a
        pronunciation miss is the other axis, so neither is evidence about expression.
        """
        sessions = self.s.scalars(
            select(DrillSession)
            .where(DrillSession.type == "scenario", DrillSession.status == "completed")
            .order_by(DrillSession.ended_at.desc())
            .limit(limit)
        ).all()
        stats: list[ExpressionSession] = []
        for session in reversed(sessions):
            turns = self.s.scalars(
                select(Turn).where(
                    Turn.session_id == session.id,
                    Turn.kind.in_(("speak_answer", "repeat_after")),
                )
            ).all()
            if not any(turn.kind == "speak_answer" for turn in turns):
                continue
            turn_ids = [turn.id for turn in turns]
            blocking = 0
            if turn_ids:
                statement = (
                    select(func.count())
                    .select_from(FeedbackItem)
                    .where(
                        FeedbackItem.turn_id.in_(turn_ids),
                        FeedbackItem.severity == "blocking",
                        FeedbackItem.type != "pronunciation",
                    )
                )
                blocking = int(self.s.scalar(statement) or 0)
            repeats = [
                turn
                for turn in turns
                if turn.kind == "repeat_after"
                and turn.index > min(t.index for t in turns if t.kind == "speak_answer")
            ]
            stats.append(
                ExpressionSession(
                    blocking=blocking,
                    repeats=len(repeats),
                    adopted=sum(1 for turn in repeats if turn.retell_ok),
                )
            )
        return stats
