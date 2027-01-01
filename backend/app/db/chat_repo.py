"""Data access for the conversation mode.

Chat rows live in their own tables because a dialogue turn has no reference sentence, carries
per-sentence audio and a hint, and would force the drill's feedback constraints to mean two
things at once. Reads that the conversation shares with the drill (scenarios, the single user,
recurring weaknesses) come from Repo unchanged.
"""

from sqlalchemy import select, text

from app.db.models import ChatSession, ChatTurn, Scenario
from app.db.repo import Repo


class ChatRepo(Repo):
    def open_chat(self, **fields: object) -> ChatSession:
        row = ChatSession(**fields)
        self.s.add(row)
        self.s.commit()
        self.s.refresh(row)
        return row

    def find_chat(self, session_id: str) -> ChatSession | None:
        return self.s.get(ChatSession, session_id)

    def update_chat(self, session_id: str, **patch: object) -> None:
        row = self.find_chat(session_id)
        if row is None:
            return
        for key, value in patch.items():
            setattr(row, key, value)
        self.s.commit()

    def bump_chat_confusion(self, session_id: str) -> int:
        row = self.find_chat(session_id)
        if row is None:
            return 0
        row.confusion_count += 1
        self.s.commit()
        return row.confusion_count

    def append_chat_turn(self, session_id: str, **fields: object) -> ChatTurn:
        row = ChatTurn(session_id=session_id, **fields)
        self.s.add(row)
        self.s.commit()
        self.s.refresh(row)
        return row

    def get_chat_turn(self, turn_id: str) -> ChatTurn | None:
        return self.s.get(ChatTurn, turn_id)

    def update_chat_turn(self, turn_id: str, **patch: object) -> None:
        row = self.get_chat_turn(turn_id)
        if row is None:
            return
        for key, value in patch.items():
            setattr(row, key, value)
        self.s.commit()

    def chat_turns(self, session_id: str) -> list[ChatTurn]:
        return list(
            self.s.scalars(
                select(ChatTurn).where(ChatTurn.session_id == session_id).order_by(ChatTurn.idx)
            ).all()
        )

    def find_chat_turn_by_utterance(self, session_id: str, utterance_id: str) -> ChatTurn | None:
        """Idempotency key for a retried utterance submission, scoped by session so a reused uuid
        from another conversation cannot answer from the wrong transcript."""
        return self.s.scalar(
            select(ChatTurn).where(
                ChatTurn.session_id == session_id, ChatTurn.utterance_id == utterance_id
            )
        )

    def set_chat_scenario_goal_points(self, slug: str, points: list[dict]) -> int:
        rows = self.s.scalars(select(Scenario).where(Scenario.slug == slug)).all()
        for row in rows:
            row.goal_points = points
        self.s.commit()
        return len(rows)

    def list_chat_sessions(self, limit: int = 10) -> list[ChatSession]:
        # created_at has second resolution on SQLite; rowid keeps same-second rows in write order.
        return list(
            self.s.scalars(
                select(ChatSession)
                .where(ChatSession.user_id == "local")
                .order_by(ChatSession.opened_at.desc(), text("rowid DESC"))
                .limit(limit)
            ).all()
        )
