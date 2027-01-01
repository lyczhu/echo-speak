from pathlib import Path
from urllib.parse import quote

from app.adapters.errors import ProviderError
from app.adapters.types import ASRProvider, AssessmentProvider, LLMProvider, TTSProvider
from app.db.models import Session as DrillSession
from app.db.models import User, naive_utcnow
from app.db.repo import Repo
from app.domain.coach import (
    COACH_PROMPT_VERSION,
    HINT_PROMPT_VERSION,
    FeedbackDraft,
    analyze_turn,
    answer_hint,
)
from app.domain.drill import (
    SPEED_BY_LEVEL,
    can_be_repeat_target,
    echoes_prompt,
    pick_prompt,
    retell_ok,
)
from app.domain.level import next_level, next_speaking_level
from app.domain.weakness import normalize_text, phoneme_key, pick_phoneme
from app.lib.audio import (
    EMPTY_TAKE,
    MIN_AUDIO_BYTES,
    SILENCE_PEAK,
    peak_of,
    silent,
    store_audio,
    to_pcm16k,
)
from app.lib.cost import asr_cost, assessment_cost, llm_cost
from app.lib.log import log_provider

# The daily speaking goal Home measures against; the same 60 s the acceptance uses.
DAILY_GOAL_MS = 60_000


class DrillService:
    def __init__(
        self,
        repo: Repo,
        asr: ASRProvider,
        assessment: AssessmentProvider,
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

    # --- session ---
    def start_session(self, scenario_slug: str | None = None) -> DrillSession:
        """A start without a slug continues the rotation inside the user's scene pool."""
        if scenario_slug:
            scenario = self.repo.find_scenario_by_slug(scenario_slug)
        else:
            picked = self._pick_scenario()
            scenario = picked[0] if picked else None
        if scenario is None:
            raise ValueError(
                f"unknown scenario {scenario_slug}" if scenario_slug else "没有可练的场景"
            )
        user = self.repo.ensure_user()
        # The listening turn uses the level the learner picked; the answer turn is graded against
        # speaking_level inside submit_turn, which is one step lower by default.
        return self.repo.insert_session(scenario_id=scenario.id, difficulty=user.listening_level)

    def _scenario_pool(self) -> list[str]:
        profile = self.repo.ensure_user().profile or {}
        return [slug for slug in profile.get("scenarioPool") or [] if isinstance(slug, str)]

    def _pick_scenario(self) -> tuple | None:
        """An empty or stale pool falls back to every scene instead of stranding the learner."""
        pool = self._scenario_pool()
        picked = self.repo.pick_scenario(pool or None)
        if picked is not None:
            return (*picked, not pool)
        if pool:
            picked = self.repo.pick_scenario(None)
            if picked is not None:
                return (*picked, True)
        return None

    def next_scenario_preview(self) -> dict | None:
        """What a slug-less start would open, and why, so Home can say it before the tap."""
        picked = self._pick_scenario()
        if picked is None:
            return None
        scenario, evidence, fallback = picked
        return {
            "slug": scenario.slug,
            "titleZh": scenario.goal,
            "titleEn": scenario.title_en or "",
            "reasonZh": self._pick_reason(evidence),
            "poolFallback": fallback,
        }

    @staticmethod
    def _pick_reason(evidence: dict) -> str:
        if evidence["due"]:
            return "有到期语块，先巩固"
        if evidence["weakness"]:
            return f"上次 {evidence['weakness']} 处薄弱，先补"
        last = evidence["lastPracticedAt"]
        if last is None:
            return "还没练过"
        days = (naive_utcnow() - last).days
        return f"{days} 天没练过" if days >= 1 else "今天练过，轮到其他场景"

    def next_task(self, session_id: str) -> dict:
        session = self.repo.find_session(session_id)
        if session is None:
            raise ValueError(f"unknown session {session_id}")
        scenario = (
            self.repo.find_scenario_by_id(session.scenario_id) if session.scenario_id else None
        )
        last = self.repo.last_turn(session_id)
        if last is None:
            # The current session is already inserted, so subtract it to get "sessions before this one".
            session_index = (
                max(0, self.repo.count_sessions_for_scenario(scenario.id) - 1) if scenario else 0
            )
            prompt_text, _ = pick_prompt(
                scenario.prompts if scenario else [],
                level=session.difficulty,
                session_index=session_index,
            )
            self.repo.update_session_prompt(session_id, prompt_text)
            task = {
                "kind": "listen_retell",
                "promptText": prompt_text,
                "hintZh": "先听，然后说说你听到什么",
            }
        elif last.kind == "listen_retell" and not last.retell_ok:
            task = self._read_aloud_task(session)
        elif last.kind == "repeat_after" and not self.repo.has_answer_turn(session_id):
            # The listening read-aloud gates the answer turn: only a clean reading moves on.
            task = (
                self._answer_task(session, scenario)
                if last.retell_ok
                else self._read_aloud_task(session)
            )
        elif last.kind == "repeat_after" or last.assisted:
            # The retake is the uptake of the answer, and a reading take is an imitation: neither
            # leaves anything to do in this session.
            task = {"kind": "settle", "promptText": "", "hintZh": "这一轮练完了"}
        elif last.kind == "speak_answer":
            target = self.repo.repeat_target(session_id)
            if target:
                task = {
                    "kind": "repeat_after",
                    "promptText": target,
                    "hintZh": "照着改后的版本再说一遍",
                    "targetText": target,
                    "stage": "answer",
                }
            else:
                # Nothing survived the feedback (a good answer, an echo, or only fragments), so
                # there is nothing to say back.
                task = {"kind": "settle", "promptText": "", "hintZh": "这次没有要改的句子"}
        else:
            task = self._answer_task(session, scenario)

        audio_url = ""
        audio_unavailable = False
        if task["promptText"]:
            rate = SPEED_BY_LEVEL[session.difficulty]
            # Render (or hit the cache) before the turn starts: the learner should not meet a
            # silent 加载中 on the first tap, and a provider outage stays a load-time failure.
            try:
                self.tts.speak(task["promptText"], rate=rate)
            except ProviderError:
                # The sentence itself is still a usable task; the client shows it as text.
                audio_unavailable = True
            else:
                # The link names that cache entry, so playing it later leaves no copy behind.
                audio_url = f"/api/tts?text={quote(task['promptText'])}&rate={rate}"
        return {
            **task,
            "sessionId": session_id,
            "aiAudioUrl": audio_url,
            "audioUnavailable": audio_unavailable,
            "difficulty": session.difficulty,
        }

    def _read_aloud_task(self, session: DrillSession) -> dict:
        return {
            "kind": "repeat_after",
            "promptText": session.prompt_text,
            "hintZh": "照着原文读一遍，读对再回答",
            "targetText": session.prompt_text,
            "stage": "listen",
        }

    def _answer_task(self, session: DrillSession, scenario) -> dict:
        session_index = (
            max(0, self.repo.count_sessions_for_scenario(scenario.id) - 1) if scenario else 0
        )
        _, hint_zh = pick_prompt(
            scenario.prompts if scenario else [],
            level=session.difficulty,
            session_index=session_index,
        )
        return {
            "kind": "speak_answer",
            "promptText": session.prompt_text,
            "hintZh": hint_zh or "用你自己的话说",
        }

    # --- hint ---
    def hint(self, session_id: str) -> dict:
        """The answer turn is the only place a hint makes sense: the question has been heard, and
        the learner is stuck on what to say back. Translation and a model answer are generated
        together, once per session, because the question never changes."""
        session = self.repo.find_session(session_id)
        if session is None:
            raise ValueError(f"unknown session {session_id}")
        if not session.prompt_text:
            raise ValueError("还没有要回答的问题")
        if not session.question_zh or not session.model_answer:
            level = self.repo.ensure_user().speaking_level
            with log_provider(
                self.repo.s,
                provider=self.llm.name,
                model=self.llm.model,
                prompt_version=HINT_PROMPT_VERSION,
            ) as record:
                got = answer_hint(session.prompt_text, level, self.llm)
                self._record_llm_usage(record)
            self.repo.update_session_hint(
                session_id, question_zh=got.question_zh, model_answer=got.model_answer
            )
            return {"questionZh": got.question_zh, "modelAnswer": got.model_answer}
        return {"questionZh": session.question_zh, "modelAnswer": session.model_answer}

    # --- turn ---
    def submit_turn(
        self,
        *,
        session_id: str,
        kind: str,
        audio: bytes,
        ext: str,
        duration_ms: int,
        assisted: bool = False,
    ) -> dict:
        """Fast stage: the transcript and the cheap verdicts return now; the coach rewrite and
        the pronunciation score run in complete_analysis so the learner is not held behind them."""
        session = self.repo.find_session(session_id)
        if session is None:
            raise ValueError(f"unknown session {session_id}")
        if len(audio) < MIN_AUDIO_BYTES:
            raise ValueError(EMPTY_TAKE)
        if assisted and kind != "speak_answer":
            raise ValueError("只有回答可以跟读")
        path, mime = store_audio(audio, ext)
        # The repeat target is whatever the server told the learner to say; accepting it from the
        # request would let a client grade itself against a sentence of its own choosing.
        target_text = None
        if kind == "repeat_after":
            if self.repo.has_answer_turn(session_id):
                target_text = self.repo.repeat_target(session_id)
            elif any(
                turn.kind == "listen_retell" and turn.retell_ok is False
                for turn in self.repo.turns_of(session_id)
            ):
                # The listening read-aloud says the heard sentence back; the text is already on
                # screen, so the target is the prompt itself, not a coach rewrite.
                target_text = session.prompt_text
            if not target_text:
                raise ValueError("no feedback item to repeat")
        if assisted:
            # Reading the reference answer is an imitation, so that answer is the sentence to
            # score against; without it the client skipped the hint it claims to have read.
            target_text = session.model_answer
            if not target_text:
                raise ValueError("先看提示再跟读")

        with log_provider(
            self.repo.s,
            provider=self.asr.name,
            model=self.asr.model,
            input_units=len(audio),
            cost_estimate=asr_cost(len(audio)),
        ):
            try:
                asr_result = self.asr.transcribe(audio, ext=ext, hotwords=self.hotwords)
            except ProviderError as exc:
                # A held button sends a valid container with nothing in it, which the provider
                # answers with an error; the learner has to hear that as "try again", not as a
                # server fault.
                if silent(audio, ext):
                    raise ValueError(EMPTY_TAKE) from exc
                raise

        if kind == "repeat_after" or assisted:
            # The assessment would happily score silence; the turn is only worth recording if
            # something was said into it. The transcode is cheap, so the rejection stays immediate.
            pcm = to_pcm16k(audio, ext)
            if peak_of(pcm) < SILENCE_PEAK:
                raise ValueError(EMPTY_TAKE)

        drafts: list[FeedbackDraft] = []
        pending = False
        retell = None
        echo = False
        if kind == "listen_retell":
            # Retelling is a comprehension check, not a correction: it is judged against the prompt
            # the server served, and a miss becomes the one blocking item the repeat turn works on.
            target_text = session.prompt_text
            retell = retell_ok(asr_result.text, target_text or "")
            if not retell:
                self.repo.bump_weakness("fluency", normalize_text(target_text or ""))
                drafts = [
                    FeedbackDraft(
                        type="fluency",
                        severity="blocking",
                        span=target_text or "",
                        sayable_version=target_text or asr_result.text,
                        reason_zh="关键信息没抓住，再听一遍",
                        level_tag="i",
                    )
                ]
        else:
            question = (session.prompt_text or "") if kind == "speak_answer" else ""
            if question and not assisted and echoes_prompt(asr_result.text, question):
                # Reading the question is a failed attempt, not a sentence to rewrite: no coach call,
                # no feedback item, and no repeat target to work on.
                echo = True
            else:
                pending = True
        if kind == "repeat_after":
            # The client gates the listening read-aloud on this verdict; the answer retake only
            # reports it. Both say a known sentence back, so every content word must be present.
            retell = retell_ok(asr_result.text, target_text or "", min_coverage=1.0)

        turn = self.repo.insert_turn(
            session_id=session_id,
            index=self.repo.count_turns(session_id),
            kind=kind,
            audio_path=str(path),
            audio_mime=mime,
            # Recorded speaking time comes from the client; the provider round-trip is logged instead.
            audio_ms=duration_ms,
            transcript=asr_result.text,
            retell_ok=retell,
            target_text=target_text,
            analyze_pending=pending,
            assisted=assisted,
        )
        if drafts:
            self._store_feedback(turn.id, drafts, assisted=False, in_repeat=False)

        return {
            "turnId": turn.id,
            "transcript": asr_result.text,
            # The listening turn hides the sentence while it plays, so the client needs it back to
            # show what was said once the learner has retold.
            "targetText": target_text,
            "retellOk": retell,
            "echo": echo,
            # What the repeat turn would ask for; a pending analysis has not produced it yet.
            "repeatTarget": None if pending else self.repo.repeat_target(session_id),
            "assessment": None,
            "assessmentSkipped": False,
            "analyzePending": pending,
            "feedback": [
                {
                    "type": item.type,
                    "severity": item.severity,
                    "sayableVersion": item.sayable_version,
                    "advancedVersion": item.advanced_version,
                    "reasonZh": item.reason_zh,
                }
                for item in drafts
            ],
        }

    def complete_analysis(self, turn_id: str) -> bool:
        """Background stage: the coach rewrite or the pronunciation score, plus the evidence and
        chunks they earn. A failed coach leaves the flag set for the offline rerun."""
        turn = self.repo.find_turn(turn_id)
        if turn is None:
            raise ValueError(f"unknown turn {turn_id}")
        if not turn.analyze_pending:
            return False
        session = self.repo.find_session(turn.session_id)
        transcript = turn.transcript or ""
        # A repeat belongs to the answer stage only when an answer turn precedes it; the listening
        # read-aloud must not earn answer chunks or answer weaknesses.
        answer_repeat = turn.kind == "repeat_after" and any(
            t.kind == "speak_answer" and t.index < turn.index
            for t in self.repo.turns_of(turn.session_id)
        )

        if turn.kind == "speak_answer" and not turn.assisted:
            question = (session.prompt_text or "") if session else ""
            try:
                with log_provider(
                    self.repo.s,
                    provider=self.llm.name,
                    model=self.llm.model,
                    prompt_version=COACH_PROMPT_VERSION,
                ) as record:
                    drafts = analyze_turn(
                        transcript,
                        self.repo.ensure_user().speaking_level,
                        self.llm,
                        intent=question,
                        weaknesses=self.repo.recurring_weaknesses(),
                    )
                    self._record_llm_usage(record)
            except Exception:  # noqa: BLE001
                return False
            self._store_feedback(turn_id, drafts[:2], assisted=False)
            self.repo.update_turn(turn_id, analyze_pending=False)
            return True

        # A retake or a reading take is judged on pronunciation alone, never rewritten.
        assessment = None
        pitch = None
        if turn.audio_path:
            path = Path(turn.audio_path)
            if path.exists():
                pcm = to_pcm16k(path.read_bytes(), path.suffix.lstrip("."))
                with log_provider(
                    self.repo.s,
                    provider=self.assessment.name,
                    model=self.assessment.model,
                    input_units=len(pcm) // 32_000,
                    cost_estimate=assessment_cost(),
                ):
                    try:
                        assessment = self.assessment.assess_sentence(
                            pcm, turn.target_text or transcript
                        )
                    except ProviderError:
                        # Pronunciation is one axis; a provider outage must not lose the turn.
                        pass
                if assessment is not None:
                    # Sentence mode returns no reference phone, so a misread is found by score alone;
                    # the word and the phone's position are what the feedback and the key can name.
                    pitch = pick_phoneme(
                        [
                            (word.word, word.score, [phone.score for phone in word.phonemes])
                            for word in assessment.words
                        ]
                    )
        pronounced = (
            [
                FeedbackDraft(
                    type="pronunciation",
                    severity="blocking",
                    span=pitch[0],
                    sayable_version=turn.target_text or transcript,
                    reason_zh=f"{pitch[0]} 里有音没读准，放慢再读一遍",
                    level_tag="i",
                )
            ]
            if pitch
            else []
        )
        self._store_feedback(turn_id, pronounced, assisted=turn.assisted)
        if pitch:
            self.repo.bump_weakness("phoneme", phoneme_key(*pitch))
        if (
            answer_repeat
            and turn.target_text
            and not retell_ok(transcript, turn.target_text, min_coverage=1.0)
        ):
            # The learner had the sentence in front of them and still could not say it back;
            # that is a missing phrase, not a pronunciation miss.
            self.repo.bump_weakness("missing_chunk", normalize_text(turn.target_text))
        # A clean repeat is what earns a chunk; storing it on every turn would fill the library
        # with sentences the learner never managed to say. The content check matters because the
        # assessment compares the audio to ref_text even when the learner said something else.
        if (
            answer_repeat
            and not any(item.severity == "blocking" for item in pronounced)
            and retell_ok(transcript, turn.target_text or "", min_coverage=1.0)
        ):
            scenario = (
                self.repo.find_scenario_by_id(session.scenario_id)
                if session and session.scenario_id
                else None
            )
            self.repo.upsert_chunk(
                text_en=turn.target_text or transcript,
                intent_zh="重说通过",
                source_turn_id=turn_id,
                # The slug is what lets the scheduler send the learner back to the scene a
                # chunk came from once it is due.
                scenario_slug=scenario.slug if scenario else None,
            )
        self.repo.update_turn(
            turn_id,
            assessment=assessment.model_dump() if assessment else None,
            analyze_pending=False,
        )
        return True

    def _record_llm_usage(self, record: dict) -> None:
        usage = getattr(self.llm, "last_usage", None)
        if usage:
            record["input_units"] = usage[0] + usage[1]
            record["cost_estimate"] = llm_cost(usage[0], usage[1])

    def _store_feedback(
        self, turn_id: str, chosen: list[FeedbackDraft], *, assisted: bool, in_repeat: bool = True
    ) -> None:
        # Blocking items are what the repeat turn exists for, but a fragment names the fix without
        # giving a sentence to say back, so only targets that pass can_be_repeat_target are marked.
        blocking = [item for item in chosen if item.severity == "blocking"]
        # An assisted take has nothing to say back: the sentence was the reference already. A
        # listening miss is read back inside its own turn, never through the answer repeat pool.
        targetable = (
            []
            if assisted or not in_repeat
            else [
                item
                for item in (blocking or chosen[:1])
                if can_be_repeat_target(item.sayable_version)
            ]
        )
        shown = {id(item) for item in targetable[:2]}
        self.repo.insert_feedback(
            [
                {
                    "turn_id": turn_id,
                    "type": item.type,
                    "severity": item.severity,
                    "span": item.span,
                    "sayable_version": item.sayable_version,
                    "advanced_version": item.advanced_version or None,
                    "reason_zh": item.reason_zh,
                    "level_tag": item.level_tag,
                    "show_in_repeat": id(item) in shown,
                }
                for item in chosen
            ]
        )

    def reanalyze_turn(self, turn_id: str) -> bool:
        """Offline rerun of a saved turn whose analysis failed; returns whether it completed."""
        return self.complete_analysis(turn_id)

    def get_feedback(self, turn_id: str) -> dict:
        turn = self.repo.find_turn(turn_id)
        if turn is None:
            raise ValueError(f"unknown turn {turn_id}")
        return {
            "transcript": turn.transcript,
            "transcriptEdited": turn.transcript_edited,
            "assessment": turn.assessment,
            "assessmentSkipped": (
                turn.assessment is None
                and not turn.analyze_pending
                and (turn.kind in ("repeat_after", "chunk_review") or turn.assisted)
            ),
            "analyzePending": turn.analyze_pending,
            "repeatTarget": self.repo.repeat_target(turn.session_id),
            "remaining": len(self.repo.due_chunks()),
            "items": [
                {
                    "type": row.type,
                    "severity": row.severity,
                    "sayableVersion": row.sayable_version,
                    "advancedVersion": row.advanced_version,
                    "reasonZh": row.reason_zh,
                    "showInRepeat": row.show_in_repeat,
                }
                for row in self.repo.feedback_of_turn(turn_id)
            ],
        }

    def edit_transcript(self, turn_id: str, text: str) -> dict:
        """The learner corrects what ASR heard; the analysis already produced stays as it was."""
        turn = self.repo.find_turn(turn_id)
        if turn is None:
            raise ValueError(f"unknown turn {turn_id}")
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("修正后的文本不能为空")
        # The listening gate judges the transcript against the target, so a correction re-runs
        # that verdict; otherwise a reading the ASR misheard stays locked after being fixed.
        retell = None
        if turn.kind in ("listen_retell", "repeat_after") and turn.target_text:
            # A retell is judged on gist; a read-aloud or retake says a known sentence verbatim.
            coverage = 0.6 if turn.kind == "listen_retell" else 1.0
            retell = retell_ok(cleaned, turn.target_text, min_coverage=coverage)
        self.repo.update_turn(
            turn_id, transcript=cleaned, transcript_edited=True, retell_ok=retell
        )
        return {"transcript": cleaned, "transcriptEdited": True, "retellOk": retell}

    def session_summary(self, session_id: str) -> dict:
        """Everything the result page reviews: each turn with its feedback and recording, plus
        the chunks this session earned."""
        session = self.repo.find_session(session_id)
        if session is None:
            raise ValueError(f"unknown session {session_id}")
        scenario = (
            self.repo.find_scenario_by_id(session.scenario_id) if session.scenario_id else None
        )
        turns = [
            {
                "index": turn.index,
                "kind": turn.kind,
                "transcript": turn.transcript or "",
                "targetText": turn.target_text,
                "retellOk": turn.retell_ok,
                "audioUrl": f"/api/audio/{Path(turn.audio_path).name}" if turn.audio_path else "",
                "feedback": [
                    {
                        "type": row.type,
                        "severity": row.severity,
                        "span": row.span,
                        "sayableVersion": row.sayable_version,
                        "advancedVersion": row.advanced_version,
                        "reasonZh": row.reason_zh,
                    }
                    for row in self.repo.feedback_of_turn(turn.id)
                ],
            }
            for turn in self.repo.turns_of(session_id)
        ]
        return {
            "sessionId": session_id,
            "scenario": {
                "slug": scenario.slug,
                "titleZh": scenario.goal,
                "titleEn": scenario.title_en or "",
            }
            if scenario
            else None,
            "turns": turns,
            "chunks": [
                {"textEn": row.text_en, "intentZh": row.intent_zh}
                for row in self.repo.chunks_of_session(session_id)
            ],
        }

    # --- settle ---
    def _drop_session_rate(self, session: DrillSession) -> None:
        """Slower audio for this session only; the persistent level moves at finish. One drop
        per session: further taps must not stack a second slowdown."""
        opening = session.opening_level if session.opening_level is not None else session.difficulty
        if session.difficulty <= 1 or session.difficulty < opening:
            return
        self.repo.update_session(session.id, difficulty=session.difficulty - 1, misses=0)

    def report_misunderstood(self, session_id: str) -> dict:
        """Two taps inside one session slow this session's audio at once; waiting for the session
        to end leaves the learner stuck in audio they cannot follow."""
        session = self.repo.find_session(session_id)
        if session is None:
            raise ValueError(f"unknown session {session_id}")
        if self.repo.bump_session_miss(session_id) >= 2:
            self._drop_session_rate(session)
        return {"difficulty": session.difficulty}

    def finish_session(self, session_id: str) -> dict:
        session = self.repo.find_session(session_id)
        if session is None or session.status == "completed":
            # Finishing twice must not count the same sessions toward another level change.
            user = self.repo.ensure_user()
            return {"dueChunks": len(self.repo.due_chunks()), "level": user.listening_level}
        self.repo.update_session(session_id, status="completed", ended_at=naive_utcnow())
        level = self._settle_levels(session, self.repo.ensure_user())
        return {"dueChunks": len(self.repo.due_chunks()), "level": level}

    def _settle_levels(self, session: DrillSession, user: User) -> int:
        """The only place persistent levels move, so every change can be explained after the
        session from the evidence it read."""
        current = user.listening_level
        if self.repo.session_had_listening_drop(session.id):
            # The learner already needed slower audio here; finish must not punish the same session.
            level = current
        elif self.repo.manual_listening_protected():
            # A manual move stays in force until three consecutive sessions contradict it.
            level = current
        else:
            level, reason = next_level(current, self.repo.recent_retell_rates(2))
            if reason != "none" and level != current:
                self.repo.update_listening_level(level)
                self.repo.insert_level_event(
                    dimension="listening",
                    from_level=current,
                    to_level=level,
                    source="auto",
                    reason="retell_miss" if reason == "auto_down" else reason,
                )

        speaking = user.speaking_level
        speaking_level, speaking_reason = next_speaking_level(
            speaking, self.repo.recent_expression_stats(2), listening=level
        )
        # A listening drop can leave expression above it; the invariant holds after every settle.
        speaking_level = min(speaking_level, level)
        if speaking_level != speaking:
            self.repo.update_speaking_level(speaking_level)
            self.repo.insert_level_event(
                dimension="speaking",
                from_level=speaking,
                to_level=speaking_level,
                source="auto",
                reason=speaking_reason if speaking_reason != "none" else "auto_down",
                session_id=session.id,
            )
        return level

    def library(self) -> dict:
        texts = self.repo.source_texts()
        return {
            "due": [
                {"textEn": row.text_en, "intentZh": row.intent_zh} for row in self.repo.due_chunks()
            ],
            "weak": [
                {
                    "kind": row.kind,
                    "key": row.key,
                    "evidenceCount": row.evidence_count,
                    "text": texts.get(row.key),
                }
                for row in self.repo.list_weakness()
            ],
        }

    def library_chunks(self, limit: int = 20, offset: int = 0) -> dict:
        """The full personal corpus, newest first, one page at a time."""
        return {
            "items": [
                {
                    "textEn": row.text_en,
                    "intentZh": row.intent_zh,
                    "scenarioSlug": row.scenario_slug,
                }
                for row in self.repo.list_chunks(limit, offset)
            ],
            "total": self.repo.count_chunks(),
        }

    # --- level ---
    def settings_view(self) -> dict:
        user = self.repo.ensure_user()
        spoken_today = self.repo.spoken_ms_today()
        return {
            "level": user.listening_level,
            "speakingLevel": user.speaking_level,
            "onboarded": user.onboarded_at is not None,
            "spokenTodayMs": spoken_today,
            "todayDone": spoken_today >= DAILY_GOAL_MS,
            "streakDays": self.repo.speaking_streak(),
            # The home screen decides whether to offer review, so the count travels with the
            # settings it already fetches.
            "dueChunks": len(self.repo.due_chunks()),
            "activeDaysLastWeek": self.repo.active_days_last_week(),
            "history": [
                {
                    "fromLevel": row.from_level,
                    "toLevel": row.to_level,
                    "reason": row.reason,
                    "dimension": row.dimension,
                }
                for row in self.repo.level_history()
            ],
            "scenarioPool": self._scenario_pool(),
            "scenarios": [
                {
                    "slug": row.slug,
                    "domain": row.domain,
                    "titleZh": row.goal,
                    "titleEn": row.title_en or "",
                }
                for row in self.repo.list_scenarios()
            ],
            "nextScenario": self.next_scenario_preview(),
        }

    def update_scenario_pool(self, slugs: list[str]) -> dict:
        known = {row.slug for row in self.repo.list_scenarios()}
        pool = [slug for slug in dict.fromkeys(slugs) if slug in known]
        self.repo.update_scenario_pool(pool)
        return {"scenarioPool": pool}

    def adjust_level(self, manual: str, dimension: str = "listening") -> dict:
        # "Too hard / too easy" moves the axis it names; expression stays at or below listening.
        user = self.repo.ensure_user()
        if dimension == "speaking":
            current = user.speaking_level
            level, reason = next_level(current, [], manual)
            level = min(level, user.listening_level)
            if reason == "none" or level == current:
                return {"level": user.listening_level, "speakingLevel": current}
            self.repo.update_speaking_level(level)
            self.repo.insert_level_event(
                dimension="speaking",
                from_level=current,
                to_level=level,
                source="manual",
                reason="manual",
            )
            return {"level": user.listening_level, "speakingLevel": level}

        current = user.listening_level
        level, reason = next_level(current, [], manual)
        if reason == "none" or level == current:
            return {"level": current, "speakingLevel": user.speaking_level}
        self.repo.update_listening_level(level)
        self.repo.insert_level_event(
            dimension="listening",
            from_level=current,
            to_level=level,
            source="manual",
            reason="manual",
        )
        speaking = user.speaking_level
        if speaking > level:
            self.repo.update_speaking_level(level)
            self.repo.insert_level_event(
                dimension="speaking",
                from_level=speaking,
                to_level=level,
                source="auto",
                reason="auto_down",
            )
        return {"level": level, "speakingLevel": min(speaking, level)}

    def complete_onboard(
        self,
        level: int,
        skipped: bool = False,
        pool: list[str] | None = None,
        recalibrate: bool = False,
    ) -> dict:
        previous = self.repo.ensure_user().listening_level
        if pool is not None:
            known = {row.slug for row in self.repo.list_scenarios()}
            pool = [slug for slug in dict.fromkeys(pool) if slug in known]
        # mark_onboarded resets speaking to listening - 1; a recalibration starts both axes over.
        self.repo.mark_onboarded(level, pool=pool)
        if recalibrate:
            # A fresh manual event keeps the audit trail and restarts the protection count;
            # history is never deleted.
            self.repo.insert_level_event(
                dimension="listening",
                from_level=previous,
                to_level=level,
                source="manual",
                reason="recalibrate",
            )
            return {"ok": True}
        # `source` records who decided, `reason` records why. A skip has to be distinguishable
        # from a real pick, otherwise the history cannot tell "chose Lv1" from "took the default".
        self.repo.insert_level_event(
            dimension="listening",
            from_level=previous,
            to_level=level,
            source="self_select",
            reason="skipped, default D1" if skipped else "self_select",
        )
        return {"ok": True}
