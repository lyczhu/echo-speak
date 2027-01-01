import time
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote

from pydantic import BaseModel, Field

from app.adapters.errors import ProviderError
from app.adapters.types import ASRProvider, AssessmentProvider, LLMProvider, TTSProvider
from app.db.chat_repo import ChatRepo
from app.db.models import ChatSession, ChatTurn, Scenario, naive_utcnow
from app.domain.chat import (
    CHAT_PROMPT_VERSION,
    ReplyStream,
    accept_hint,
    chat_config,
    digest,
    extended_limits,
    goal_progress,
    limits_for,
    parse_hint_tail,
    pick_review_items,
    session_stats,
    turn_timeline,
)
from app.domain.coach import COACH_PROMPT_VERSION, analyze_turn
from app.domain.drill import SPEED_BY_LEVEL, can_be_repeat_target, retell_ok, scene_reason
from app.domain.level import ExpressionSession, next_speaking_level
from app.domain.prompts import (
    FREE_OPENING,
    FREE_OPENINGS,
    LEVEL_PROFILES,
    MANUAL_HINT_SYSTEM,
    NUDGE_FALLBACK,
    NUDGE_FALLBACK_ALT,
    NUDGE_SYSTEM,
    OPENING_SYSTEM,
    OPENINGS,
    build_chat_system_prompt,
)
from app.domain.vocab import tokens
from app.domain.weakness import normalize_text
from app.lib.audio import EMPTY_TAKE, MIME, MIN_AUDIO_BYTES, SILENCE_PEAK, peak_of, to_pcm16k
from app.lib.cost import asr_cost, assessment_cost, llm_cost
from app.lib.log import log_provider
from app.settings import settings

# A low-confidence or empty transcript is a retry, not a turn: consuming it would punish the
# learner for what the microphone or the vendor did. An unknown confidence never triggers it.
ASR_MIN_CONFIDENCE = 0.6
GENERIC_FOLLOW_UP = "Sorry, can you say that again?"
CONTEXT_ROUNDS = 6
MAX_HINTS_PER_SESSION = 8
CONFUSION_DROP_AT = 2
# A retake is only worth a chunk when the words are all there and the pronunciation clears the
# same bar a drill retake has to clear.
RETAKE_PASS_SCORE = 80


class Opening(BaseModel):
    text: str = Field(min_length=1, max_length=200)


class Translation(BaseModel):
    zh: str


class ManualHint(BaseModel):
    text: str = Field(min_length=1, max_length=200)


class Nudge(BaseModel):
    text: str = Field(min_length=1, max_length=120)


TRANSLATE_SYSTEM = """Translate the English sentence into natural spoken Chinese.
Match the speaker's tone, keep it short, and do not explain. Output JSON only:
{{"zh": "..."}}"""

# One entry per sentence heard in this process: the same line is translated once, and a tap on the
# button costs nothing after the first time. The cap keeps a long session from growing forever.
_TRANSLATIONS: dict[str, str] = {}
_TRANSLATION_LIMIT = 200


# Last nudge per session: a nudge is played and dropped, so this is the only place the next one
# can learn what was already asked.
_NUDGES: dict[str, str] = {}


class ChatService:
    def __init__(
        self,
        repo: ChatRepo,
        asr: ASRProvider,
        assessment: AssessmentProvider | None,
        tts: TTSProvider,
        llm: LLMProvider,
        hotwords: list[str] | None = None,
    ) -> None:
        self.repo = repo
        self.asr = asr
        self.assessment = assessment
        self.tts = tts
        self.llm = llm
        self.hotwords = hotwords or []

    def open(self, mode: str = "roleplay", scenario_slug: str | None = None) -> dict:
        """The band is read from the user, never from the client: the reply length and the audio
        speed are the two things a learner would be tempted to tune downwards."""
        if mode not in ("roleplay", "free"):
            raise ValueError(f"unknown mode {mode}")
        scenario = self._scenario_for(mode, scenario_slug)
        user = self.repo.ensure_user()
        level = min(user.speaking_level or 2, 3)
        config = chat_config(level)
        soft, hard = limits_for(mode)
        opens_at = naive_utcnow()
        free_index = self._free_chat_count()
        session = self.repo.open_chat(
            mode=mode,
            scenario_slug=scenario.slug if scenario else None,
            level=level,
            rate=config["rate"],
            goal_points=list(scenario.goal_points or []) if scenario else [],
            soft_limit_sec=soft,
            hard_limit_sec=hard,
            opened_at=opens_at,
            ends_at=opens_at + timedelta(seconds=hard),
        )
        opening = self._opening(scenario, free_index)
        # The opening line is the AI's first turn: the review and a replay both read it back.
        self.repo.append_chat_turn(session.id, idx=0, role="ai", reply=opening)
        url = self._audio_url(opening, config["rate"])
        return {
            "sessionId": session.id,
            "mode": mode,
            "scenarioSlug": session.scenario_slug,
            "scenarioTitleZh": scenario.goal if scenario else "自由对话",
            "personaZh": scenario.role_prompt if scenario else "",
            "goalZh": scenario.goal if scenario else "",
            "openingText": opening,
            "openingAudioUrl": url,
            "audioUnavailable": url == "",
            "level": level,
            "vadStopMs": config["vadStopMs"],
            "softLimitSec": soft,
            "hardLimitSec": hard,
            "endsAt": f"{session.ends_at.isoformat()}Z",
            "challengePoints": list(session.goal_points or []),
            "goalProgress": {"done": 0, "total": len(session.goal_points or [])},
            "extended": bool(session.extended),
        }

    def extend(self, session_id: str) -> dict:
        """One extension per session: it moves both limits and the deadline, so the timer keeps
        counting from the same opening moment instead of restarting."""
        session = self.repo.find_chat(session_id)
        if session is None:
            raise ValueError(f"unknown session {session_id}")
        if session.extended:
            raise ValueError("只能延长一次")
        soft, hard = extended_limits(session.mode, session.soft_limit_sec, session.hard_limit_sec)
        ends_at = session.opened_at + timedelta(seconds=hard)
        self.repo.update_chat(
            session_id,
            extended=True,
            soft_limit_sec=soft,
            hard_limit_sec=hard,
            ends_at=ends_at,
        )
        return {
            "softLimitSec": soft,
            "hardLimitSec": hard,
            "endsAt": f"{ends_at.isoformat()}Z",
            "extended": True,
        }

    def submit(
        self,
        *,
        session_id: str,
        audio: bytes,
        ext: str,
        duration_ms: int,
        utterance_id: str,
    ) -> dict:
        """One spoken sentence in, one reply out. The whole reply is collected before it is stored,
        so a resent utteranceId replays the same events instead of paying the providers twice."""
        session = self.repo.find_chat(session_id)
        if session is None:
            raise ValueError(f"unknown session {session_id}")
        existing = self.repo.find_chat_turn_by_utterance(session_id, utterance_id)
        if existing is not None:
            return self._replay(session, existing)
        if len(audio) < MIN_AUDIO_BYTES:
            raise ValueError(EMPTY_TAKE)

        idx = self._next_idx(session_id)
        # The clip is written before the providers run: a take the vendor rejects is still the
        # learner's audio, and without it neither a retry nor a diagnosis is possible.
        path, _mime = self._store_chat_audio(session_id, audio, ext, idx)
        with log_provider(
            self.repo.s,
            provider=self.asr.name,
            model=self.asr.model,
            input_units=len(audio),
            cost_estimate=asr_cost(len(audio)),
        ):
            try:
                result = self.asr.transcribe(audio, ext=ext, hotwords=self.hotwords)
            except ProviderError as exc:
                # The vendor answers 400 for audio it cannot make words out of (bad key or a real
                # outage land on other codes). That is the learner's cue to try again, not a
                # service outage, and it must not consume a turn.
                if exc.code != "400":
                    raise
                return self._retry(session, "", None)

        heard = result.text.strip()
        low = result.confidence is not None and result.confidence < ASR_MIN_CONFIDENCE
        if low or not heard:
            return self._retry(session, heard, result.confidence)

        started = time.perf_counter()
        user_turn = self.repo.append_chat_turn(
            session_id,
            idx=idx,
            role="user",
            utterance_id=utterance_id,
            audio_path=str(path),
            audio_ms=duration_ms,
            transcript=heard,
            asr_conf=result.confidence,
            prompt_version=CHAT_PROMPT_VERSION,
        )

        seen = self._seen_spans(session_id)
        system = build_chat_system_prompt(
            self._persona(session), self._goal(session), session.level, sorted(seen)
        )
        pieces, _failed = self._stream_reply(session_id, system)
        stream = ReplyStream()
        sentences: list[str] = []
        for piece in pieces:
            sentences.extend(stream.feed(piece))
        tail, raw_hint = stream.finish()
        if tail.strip():
            sentences.append(tail.strip())
        hint = (
            accept_hint(
                raw_hint,
                heard,
                seen,
                max_len_ratio=LEVEL_PROFILES[session.level]["max_len_ratio"],
            )
            if len(seen) < MAX_HINTS_PER_SESSION
            else None
        )

        ai_turn = self.repo.append_chat_turn(
            session_id,
            idx=self._next_idx(session_id),
            role="ai",
            reply=stream.body(),
            latency_ms=int((time.perf_counter() - started) * 1000),
            prompt_version=CHAT_PROMPT_VERSION,
        )
        turns_now, spoken_now = session.turn_count + 1, session.spoken_ms + duration_ms
        self.repo.update_chat(session_id, turn_count=turns_now, spoken_ms=spoken_now)
        if hint:
            self.repo.update_chat_turn(user_turn.id, hint=hint)

        progress = goal_progress(list(session.goal_points or []), self._user_texts(session_id))
        reached, total = sum(progress), len(progress)
        events = [
            {
                "event": "asr",
                "data": {"text": heard, "confidence": result.confidence, "turnId": user_turn.id},
            }
        ]
        if hint:
            events.append({"event": "hint", "data": hint})
        events.extend(self._reply_events(sentences, session.rate))
        events.append(
            {
                "event": "turn_end",
                "data": {
                    "turnId": ai_turn.id,
                    "audioMs": duration_ms,
                    "goalProgress": {"done": reached, "total": total},
                },
            }
        )
        return {
            "turnId": user_turn.id,
            "asr": {"text": heard, "confidence": result.confidence},
            "events": events,
            "turnCount": turns_now,
            "spokenMs": spoken_now,
            "reached": reached,
            "total": total,
            "finished": False,
        }

    def mark_interrupted(self, session_id: str) -> dict:
        """The learner talked over the reply: the half that played still counts as the AI's turn,
        its full text stays for the review."""
        turns = self.repo.chat_turns(session_id)
        last = next((turn for turn in reversed(turns) if turn.role == "ai"), None)
        if last is None:
            raise ValueError("还没有可打断的回复")
        self.repo.update_chat_turn(last.id, interrupted=True)
        return {"turnId": last.id, "transcript": last.reply or "", "interrupted": True}

    def translate(self, text: str) -> dict:
        """The Chinese line behind the 「译」 button. A line the partner said is the only thing
        translated, so the prompt stays a single sentence and the cache key is the text itself."""
        cleaned = (text or "").strip()
        if not cleaned:
            raise ValueError("没有可翻译的句子")
        if cleaned in _TRANSLATIONS:
            return {"zh": _TRANSLATIONS[cleaned]}
        with log_provider(
            self.repo.s,
            provider=self.llm.name,
            model=self.llm.model,
            prompt_version=CHAT_PROMPT_VERSION,
        ) as record:
            got = self.llm.json(TRANSLATE_SYSTEM, cleaned, Translation)
            self._record_llm_usage(record)
        zh = got.zh.strip()
        if not zh:
            raise ValueError("翻译结果为空")
        if len(_TRANSLATIONS) >= _TRANSLATION_LIMIT:
            _TRANSLATIONS.clear()
        _TRANSLATIONS[cleaned] = zh
        return {"zh": zh}

    def hint(self, session_id: str) -> dict:
        """A line the learner can read back. It is counted and never stored as a turn: the review
        must be able to tell prompted speech from unprompted, and a prompt has no answer to grade."""
        session = self.repo.find_chat(session_id)
        if session is None:
            raise ValueError(f"unknown session {session_id}")
        turns = self.repo.chat_turns(session_id)
        last_ai = next((turn for turn in reversed(turns) if turn.role == "ai" and turn.reply), None)
        if last_ai is None:
            raise ValueError("还没有可提示的句子")
        cap = chat_config(session.level)["maxWords"]
        with log_provider(
            self.repo.s,
            provider=self.llm.name,
            model=self.llm.model,
            prompt_version=CHAT_PROMPT_VERSION,
        ) as record:
            got = self.llm.json(
                MANUAL_HINT_SYSTEM.format(max_words=cap),
                f"Goal: {self._goal(session)}\nPartner said: {last_ai.reply}",
                ManualHint,
            )
            self._record_llm_usage(record)
        sayable = got.text.strip()
        if not can_be_repeat_target(sayable) or len(tokens(sayable)) > cap + 2:
            raise ValueError("提示句不可用，请再说一次")
        self.repo.update_chat(session_id, hint_used=session.hint_used + 1)
        return {"sayable": sayable, "reasonZh": "照着说这句就行"}

    def nudge(self, session_id: str) -> dict:
        """One shorter question after ten silent seconds. It is played and dropped: a nudge is not
        a turn, so it never enters the history or the review."""
        session = self.repo.find_chat(session_id)
        if session is None:
            raise ValueError(f"unknown session {session_id}")
        turns = self.repo.chat_turns(session_id)
        last_ai = next((turn for turn in reversed(turns) if turn.role == "ai" and turn.reply), None)
        if last_ai is None:
            raise ValueError("还没有可追问的句子")
        cap = chat_config(session.level)["maxWords"]
        text = NUDGE_FALLBACK
        try:
            with log_provider(
                self.repo.s,
                provider=self.llm.name,
                model=self.llm.model,
                prompt_version=CHAT_PROMPT_VERSION,
            ) as record:
                previous = _NUDGES.get(session_id)
                asked = f"\nDo not repeat: {previous}" if previous else ""
                got = self.llm.json(
                    NUDGE_SYSTEM.format(max_words=max(4, cap // 2)),
                    f"Partner said: {last_ai.reply}{asked}",
                    Nudge,
                )
                self._record_llm_usage(record)
            candidate = got.text.strip()
            # Shorter than the line it follows is the one rule the server can check; the prompt
            # keeps the vocabulary the learner has already heard.
            if (
                candidate
                and candidate != previous
                and len(tokens(candidate)) < len(tokens(last_ai.reply or ""))
            ):
                text = candidate
        except ProviderError:
            text = NUDGE_FALLBACK
        if text == previous:
            text = NUDGE_FALLBACK_ALT
        _NUDGES[session_id] = text
        url = self._audio_url(text, session.rate)
        return {"text": text, "audioUrl": url, "audioUnavailable": url == ""}

    def report_confusion(self, session_id: str) -> dict:
        """Two taps slow this conversation's audio only. The persistent level moves at settle time
        from the review evidence, never from a learner pushing back on one sentence."""
        session = self.repo.find_chat(session_id)
        if session is None:
            raise ValueError(f"unknown session {session_id}")
        count = self.repo.bump_chat_confusion(session_id)
        if count < CONFUSION_DROP_AT or not session.scenario_slug:
            return {"confusionCount": count, "rate": session.rate, "slow": False}
        slower = SPEED_BY_LEVEL[max(1, session.level - 1)]
        if slower >= session.rate:
            return {"confusionCount": count, "rate": session.rate, "slow": False}
        self.repo.update_chat(session_id, rate=slower)
        return {"confusionCount": count, "rate": slower, "slow": True}

    def edit_turn(self, turn_id: str, text: str) -> dict:
        """A corrected transcript changes what the review reads, never the reply already spoken."""
        turn = self.repo.get_chat_turn(turn_id)
        if turn is None:
            raise ValueError(f"unknown turn {turn_id}")
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("修正后的文本不能为空")
        self.repo.update_chat_turn(turn_id, transcript=cleaned, transcript_edited=True)
        return {"transcript": cleaned, "transcriptEdited": True}

    def close(self, session_id: str, *, reason: str = "user") -> dict:
        """Closing answers the turn list at once; the sentence-by-sentence analysis runs behind it
        so leaving the page can never wait on a provider."""
        session = self.repo.find_chat(session_id)
        if session is None:
            raise ValueError(f"unknown session {session_id}")
        turns = self.repo.chat_turns(session_id)
        if session.closed_at is not None:
            return {"turns": self._turn_rows(turns), "reviewStatus": session.review_status}
        self.repo.update_chat(session_id, closed_at=naive_utcnow(), review_status="pending")
        return {"turns": self._turn_rows(turns), "reviewStatus": "pending"}

    def store_review(self, session_id: str) -> bool:
        """Background stage: every user sentence gets the full coach pass, which catches what the
        in-stream hint tail could not (it only carries blocking items). A provider failure leaves
        the flag as `failed` so an offline rerun can pick it up."""
        session = self.repo.find_chat(session_id)
        if session is None:
            raise ValueError(f"unknown session {session_id}")
        turns = self.repo.chat_turns(session_id)
        recurring = self.repo.recurring_weaknesses()
        analysed: list[dict] = []
        try:
            for turn in (row for row in turns if row.role == "user"):
                if not turn.transcript:
                    continue
                with log_provider(
                    self.repo.s,
                    provider=self.llm.name,
                    model=self.llm.model,
                    prompt_version=COACH_PROMPT_VERSION,
                ) as record:
                    drafts = analyze_turn(
                        turn.transcript, session.level, self.llm, weaknesses=recurring
                    )
                    self._record_llm_usage(record)
                analysed.append(
                    {
                        "idx": turn.idx,
                        "transcript": turn.transcript,
                        "hint": turn.hint,
                        "errors": [draft.model_dump() for draft in drafts],
                    }
                )
        except Exception:  # noqa: BLE001
            self.repo.update_chat(session_id, review_status="failed")
            return False

        items = pick_review_items(
            analysed, [{"key": row.key, "count": row.count} for row in recurring], 3
        )
        blocking = sum(
            1 for row in analysed for error in row["errors"] if error["severity"] == "blocking"
        )
        reached = goal_progress(
            list(session.goal_points or []), [row["transcript"] for row in analysed]
        )
        self.repo.update_chat(
            session_id,
            review_status="ready",
            review_json={
                "items": items,
                "sentences": analysed[:5],
                "goal": {
                    "done": sum(reached),
                    "total": len(reached),
                    "points": [
                        {**point, "done": flag}
                        for point, flag in zip(session.goal_points or [], reached)
                    ],
                },
                "stats": session_stats(
                    {"turn_count": session.turn_count, "spoken_ms": session.spoken_ms},
                    [{"role": "user", "transcript": row["transcript"]} for row in analysed],
                    blocking=blocking,
                ),
                "said": [row["transcript"] for row in analysed][:8],
                "timeline": turn_timeline(analysed, list(session.goal_points or [])),
                # Filled by retake: the chunks this session actually mastered.
                "chunks": [],
            },
        )
        self.settle_level(blocking, session_id=session_id)
        return True

    def settle_level(self, blocking: int, *, session_id: str = "") -> None:
        """Chat is the third evidence source for expression only: understanding is measured by the
        listening turn, not by a conversation the AI keeps simplifying."""
        user = self.repo.ensure_user()
        level, reason = next_speaking_level(
            user.speaking_level,
            [ExpressionSession(blocking=blocking, repeats=0, adopted=0)],
            listening=user.listening_level,
        )
        level = min(level, user.listening_level)
        if level == user.speaking_level or reason == "none":
            return
        self.repo.update_speaking_level(level)
        self.repo.insert_level_event(
            dimension="speaking",
            from_level=user.speaking_level,
            to_level=level,
            source="auto",
            reason=reason,
            session_id=session_id,
        )

    def review(self, session_id: str) -> dict:
        session = self.repo.find_chat(session_id)
        if session is None:
            raise ValueError(f"unknown session {session_id}")
        return {
            "reviewStatus": session.review_status,
            "review": session.review_json,
            "turns": self._turn_rows(self.repo.chat_turns(session_id)),
        }

    def retake(
        self, *, session_id: str, item_index: int, audio: bytes, ext: str, duration_ms: int
    ) -> dict:
        """A passed retake turns the sentence into a chunk and moves its review schedule; a missed
        one changes nothing, so a bad microphone never costs the learner a phrase."""
        session = self.repo.find_chat(session_id)
        if session is None:
            raise ValueError(f"unknown session {session_id}")
        review_body = dict(session.review_json or {})
        items = [dict(row) for row in review_body.get("items", [])]
        if not 0 <= item_index < len(items):
            raise ValueError("unknown retake item")
        if len(audio) < MIN_AUDIO_BYTES:
            raise ValueError(EMPTY_TAKE)
        item = items[item_index]
        target = str(item.get("sayable") or "")
        if not target or item.get("done"):
            raise ValueError("unknown retake item")

        result = self.asr.transcribe(audio, ext=ext, hotwords=self.hotwords)
        pcm = to_pcm16k(audio, ext)
        if peak_of(pcm) < SILENCE_PEAK:
            raise ValueError(EMPTY_TAKE)
        assessment = None
        unavailable = False
        with log_provider(
            self.repo.s,
            provider=self.assessment.name,
            model=self.assessment.model,
            input_units=len(pcm) // 32_000,
            cost_estimate=assessment_cost(),
        ):
            try:
                assessment = self.assessment.assess_sentence(pcm, target)
            except ProviderError:
                unavailable = True

        retold = retell_ok(result.text, target, min_coverage=1.0)
        score = assessment.overall if assessment else None
        passed = bool(retold and score is not None and score >= RETAKE_PASS_SCORE)
        idx = self._next_idx(session_id)
        path, _mime = self._store_chat_audio(session_id, audio, ext, idx)
        self.repo.append_chat_turn(
            session_id,
            idx=idx,
            role="user",
            audio_path=str(path),
            audio_ms=duration_ms,
            transcript=result.text,
            hint={"span": item.get("span"), "sayable": target, "kind": "retake"},
            prompt_version=CHAT_PROMPT_VERSION,
        )
        if passed:
            scenario = self.repo.find_scenario_by_slug(session.scenario_slug or "")
            self.repo.upsert_chunk(
                text_en=target,
                intent_zh=str(item.get("reasonZh") or "对话重说"),
                scenario_slug=scenario.slug if scenario else None,
            )
            chunk = self.repo.chunk_by_text(target)
            if chunk is not None:
                # A chunk the learner already owns has to move on the schedule, or the same
                # sentence keeps coming back for a retake they keep passing.
                self.repo.review_chunk(chunk.id, quality=4)
            item["done"] = True
            review_body["items"] = items
            kept = list(review_body.get("chunks") or [])
            if target not in kept:
                kept.append(target)
            review_body["chunks"] = kept
            self.repo.update_chat(session_id, review_json=review_body)
        elif not retold and item.get("severity") == "blocking":
            self.repo.bump_weakness("missing_chunk", normalize_text(target))
        return {
            "score": score,
            "passed": passed,
            "retellOk": retold,
            "chunkSaved": passed,
            "audioUnavailable": unavailable,
            "item": item,
        }

    def recent(self, limit: int = 10) -> dict:
        scenarios = {row.slug: row for row in self.repo.list_scenarios()}
        items = []
        for row in self.repo.list_chat_sessions(limit):
            scenario = scenarios.get(row.scenario_slug or "")
            pending = sum(
                1 for item in (row.review_json or {}).get("items", []) if not item.get("done")
            )
            items.append(
                {
                    "sessionId": row.id,
                    "mode": row.mode,
                    "scenarioTitleZh": scenario.goal if scenario else "自由对话",
                    "scenarioTitleEn": (scenario.title_en or "") if scenario else "",
                    "openedAt": row.opened_at.isoformat(),
                    "spokenMs": row.spoken_ms,
                    "turnCount": row.turn_count,
                    "reviewStatus": row.review_status,
                    "pendingRetell": pending,
                }
            )
        return {"items": items}

    def _scenario_for(self, mode: str, scenario_slug: str | None) -> Scenario | None:
        if mode == "free":
            return None
        slug = scenario_slug or self._default_scenario()
        scenario = self.repo.find_scenario_by_slug(slug) if slug else None
        if scenario is None:
            raise ValueError(f"unknown scenario {slug}" if scenario_slug else "没有可聊的场景")
        return scenario

    def _scenario_pool(self) -> list[str]:
        return [
            slug
            for slug in (self.repo.ensure_user().profile or {}).get("scenarioPool") or []
            if isinstance(slug, str)
        ]

    def scenarios(self) -> dict:
        """The drawer's list: the learner's own pool ranked first, everything else folded behind
        'more scenes' so a pool of eight is not buried under the whole library."""
        pool = self._scenario_pool()
        now = naive_utcnow()
        items = [
            self._scene_card(row, evidence, now)
            for row, evidence in self.repo.rank_scenarios(pool or None)
        ]
        pooled = set(pool)
        more = (
            [
                self._scene_card(row, evidence, now)
                for row, evidence in self.repo.rank_scenarios(None)
                if row.slug not in pooled
            ]
            if pool
            else []
        )
        return {
            "defaultSlug": items[0]["slug"] if items else None,
            "pool": pool,
            "items": items,
            "more": more,
        }

    @staticmethod
    def _scene_card(scenario: Scenario, evidence: dict, now: datetime) -> dict:
        return {
            "slug": scenario.slug,
            "domain": scenario.domain,
            "titleZh": scenario.goal,
            "titleEn": scenario.title_en or "",
            "roleZh": scenario.role_prompt,
            "goalZh": scenario.goal,
            "challengePoints": list(scenario.goal_points or []),
            "reasonZh": scene_reason(evidence, now),
        }

    def _default_scenario(self) -> str | None:
        picked = self.repo.pick_scenario(self._scenario_pool() or None)
        return picked[0].slug if picked else None

    def _free_chat_count(self) -> int:
        return sum(1 for row in self.repo.list_chat_sessions(50) if row.mode == "free")

    def _opening(self, scenario: Scenario | None, free_index: int = 0) -> str:
        """The first line comes from the model so it names the scene; a provider failure falls
        back to the domain's fixed line because an empty screen would strand the learner."""
        if scenario is None:
            return FREE_OPENINGS[free_index % len(FREE_OPENINGS)]
        try:
            with log_provider(
                self.repo.s,
                provider=self.llm.name,
                model=self.llm.model,
                prompt_version=CHAT_PROMPT_VERSION,
            ) as record:
                got = self.llm.json(
                    OPENING_SYSTEM.format(domain=scenario.domain),
                    f"{scenario.role_prompt}\nGoal: {scenario.goal}",
                    Opening,
                )
                usage = getattr(self.llm, "last_usage", None)
                if usage:
                    record["input_units"] = usage[0] + usage[1]
                    record["cost_estimate"] = llm_cost(usage[0], usage[1])
            return got.text
        except Exception:  # noqa: BLE001
            return OPENINGS.get(scenario.domain, FREE_OPENING)

    def _audio_url(self, text: str, rate: float) -> str:
        """The clip is synthesised now so the first sound is ready when the page paints; the URL
        points at the cache entry rather than a copy."""
        try:
            self.tts.speak(text, rate=rate)
        except ProviderError:
            return ""
        return f"/api/tts?text={quote(text)}&rate={rate}"

    def _turn_rows(self, turns: list[ChatTurn]) -> list[dict]:
        return [
            {
                "idx": turn.idx,
                "role": turn.role,
                "transcript": turn.transcript if turn.role == "user" else turn.reply,
                "transcriptEdited": turn.transcript_edited,
                "audioUrl": self._chat_audio_url(turn),
                "hint": turn.hint,
                "interrupted": turn.interrupted,
            }
            for turn in turns
        ]

    def _chat_audio_url(self, turn: ChatTurn) -> str:
        if not turn.audio_path:
            return ""
        # Chat clips sit in their own folder under the audio root the app already serves.
        try:
            relative = Path(turn.audio_path).relative_to(settings.data_dir / "audio")
        except ValueError:
            return ""
        return f"/api/audio/{relative.as_posix()}"

    def _retry(self, session: ChatSession, text: str, confidence: float | None) -> dict:
        """Nothing is stored: the client re-records and resends under the same utteranceId."""
        return {
            "turnId": "",
            "asr": {"text": text, "confidence": confidence},
            "events": [
                {
                    "event": "asr",
                    "data": {"text": text, "confidence": confidence, "retry": True},
                }
            ],
            "turnCount": session.turn_count,
            "spokenMs": session.spoken_ms,
            "reached": 0,
            "total": len(session.goal_points or []),
            "finished": True,
        }

    def _reply_events(self, sentences: list[str], rate: float) -> list[dict]:
        events = []
        for sentence in sentences:
            url = self._audio_url(sentence, rate)
            events.append(
                {
                    "event": "reply",
                    "data": {"text": sentence, "audioUrl": url, "audioUnavailable": url == ""},
                }
            )
        return events

    def _next_idx(self, session_id: str) -> int:
        turns = self.repo.chat_turns(session_id)
        return turns[-1].idx + 1 if turns else 0

    def _store_chat_audio(self, session_id: str, audio: bytes, ext: str, idx: int):
        # Chat clips live in their own folder so the drill pruning script cannot see them, and the
        # file name is the turn index the review replays by.
        target = settings.data_dir / "audio" / "chat" / session_id
        target.mkdir(parents=True, exist_ok=True)
        path = target / f"{idx}.{ext}"
        path.write_bytes(audio)
        return path, MIME.get(ext, "application/octet-stream")

    def _seen_spans(self, session_id: str) -> set[str]:
        spans = set()
        for turn in self.repo.chat_turns(session_id):
            if turn.role == "user" and isinstance(turn.hint, dict):
                spans.add(str(turn.hint.get("span") or "").lower())
        return {span for span in spans if span}

    def _persona(self, session: ChatSession) -> str:
        scenario = self.repo.find_scenario_by_slug(session.scenario_slug or "")
        return scenario.role_prompt if scenario else "a friendly English language partner"

    def _goal(self, session: ChatSession) -> str:
        scenario = self.repo.find_scenario_by_slug(session.scenario_slug or "")
        return scenario.goal if scenario else "chat about anything the learner brings up"

    def _user_texts(self, session_id: str) -> list[str]:
        return [
            turn.transcript or ""
            for turn in self.repo.chat_turns(session_id)
            if turn.role == "user" and turn.transcript
        ]

    def _stream_reply(self, session_id: str, system: str) -> tuple[list[str], bool]:
        """Collect the deltas, retrying once: a dropped stream would otherwise leave the learner
        with no line to answer."""
        messages, older = self._history(session_id)
        if older:
            system = f"{system}\n\nEarlier rounds: {digest(older)}"
        for _attempt in range(2):
            try:
                with log_provider(
                    self.repo.s,
                    provider=self.llm.name,
                    model=self.llm.model,
                    prompt_version=CHAT_PROMPT_VERSION,
                ) as record:
                    pieces = list(self.llm.stream(system, messages, temperature=0.7))
                    self._record_llm_usage(record)
                if pieces:
                    return pieces, False
            except ProviderError:
                continue
        return [GENERIC_FOLLOW_UP], True

    def _record_llm_usage(self, record: dict) -> None:
        usage = getattr(self.llm, "last_usage", None)
        if usage:
            record["input_units"] = usage[0] + usage[1]
            record["cost_estimate"] = llm_cost(usage[0], usage[1])

    def _history(self, session_id: str) -> tuple[list[dict], list[tuple[str, str]]]:
        """The recent rounds travel as messages; anything older is one digested line so the reply
        the learner waits for does not queue behind a second model call."""
        turns = self.repo.chat_turns(session_id)
        pairs = [
            ("user", turn.transcript or "") if turn.role == "user" else ("ai", turn.reply or "")
            for turn in turns
            if (turn.transcript or turn.reply)
        ]
        keep = CONTEXT_ROUNDS * 2
        older, recent = pairs[:-keep], pairs[-keep:]
        messages = [
            {"role": "user" if role == "user" else "assistant", "content": text}
            for role, text in recent
        ]
        return messages, older

    def _replay(self, session: ChatSession, user_turn: ChatTurn) -> dict:
        """A resent utteranceId returns what was already produced: the providers are not called
        twice for one sentence the learner only sent once. The stored reply is re-split with the
        same domain helper, so a replay cannot drift from the first response."""
        turns = self.repo.chat_turns(session.id)
        position = next(index for index, turn in enumerate(turns) if turn.id == user_turn.id)
        ai_turn = next((turn for turn in turns[position:] if turn.role == "ai"), None)
        body, _raw = parse_hint_tail(ai_turn.reply or "") if ai_turn else ("", None)
        stream = ReplyStream()
        sentences = stream.feed(body)
        tail, _ = stream.finish()
        if tail:
            sentences.append(tail)
        events = [
            {
                "event": "asr",
                "data": {
                    "text": user_turn.transcript or "",
                    "confidence": user_turn.asr_conf,
                    "turnId": user_turn.id,
                },
            }
        ]
        if user_turn.hint:
            events.append({"event": "hint", "data": user_turn.hint})
        events.extend(self._reply_events(sentences, session.rate))
        events.append(
            {
                "event": "turn_end",
                "data": {
                    "turnId": ai_turn.id if ai_turn else "",
                    "audioMs": user_turn.audio_ms or 0,
                },
            }
        )
        return {
            "turnId": user_turn.id,
            "asr": {"text": user_turn.transcript or "", "confidence": user_turn.asr_conf},
            "events": events,
            "turnCount": session.turn_count,
            "spokenMs": session.spoken_ms,
            "reached": 0,
            "total": len(session.goal_points or []),
            "finished": False,
        }
