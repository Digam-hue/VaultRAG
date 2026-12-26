from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import Conversation, ChatMessage


class ConversationService:
    """Database operations for user-owned conversations."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create_conversation(
        self,
        user_id: int,
        title: str = "New chat",
    ) -> Conversation:
        clean_title = title.strip() or "New chat"

        conversation = Conversation(
            user_id=user_id,
            title=clean_title[:200],
        )

        self.db.add(conversation)
        self.db.commit()
        self.db.refresh(conversation)

        return conversation

    def list_conversations(
        self,
        user_id: int,
    ) -> list[Conversation]:
        statement = (
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .order_by(
                Conversation.updated_at.desc(),
                Conversation.id.desc(),
            )
        )

        return list(self.db.scalars(statement).all())

    def get_conversation(
        self,
        conversation_id: int,
        user_id: int,
    ) -> Conversation | None:
        statement = (
            select(Conversation)
            .where(
                Conversation.id == conversation_id,
                Conversation.user_id == user_id,
            )
            .options(selectinload(Conversation.messages))
        )

        return self.db.scalars(statement).first()

    def get_messages(
        self,
        conversation_id: int,
        user_id: int,
    ) -> list[ChatMessage] | None:
        conversation = self.get_conversation(
            conversation_id=conversation_id,
            user_id=user_id,
        )

        if conversation is None:
            return None

        return conversation.messages

    def delete_conversation(
        self,
        conversation_id: int,
        user_id: int,
    ) -> bool:
        conversation = self.get_conversation(
            conversation_id=conversation_id,
            user_id=user_id,
        )

        if conversation is None:
            return False

        self.db.delete(conversation)
        self.db.commit()

        return True
    
    def get_recent_history(
        self,
        conversation_id: int,
        user_id: int,
        limit: int = 8,
    ) -> list[dict] | None:
        """
        Return the latest messages in chronological order.
        Return None if the conversation doesn't belong to the user.
        """

        conversation = self.get_conversation(
            conversation_id=conversation_id,
            user_id=user_id,
        )

        if conversation is None:
            return None

        statement = (
            select(ChatMessage)
            .where(
                ChatMessage.conversation_id == conversation_id
            )
            .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
            .limit(limit)
        )

        messages = list(self.db.scalars(statement).all())
        messages.reverse()

        return [
            {
                "role": message.role,
                "content": message.content,
            }
            for message in messages
        ]

    def save_exchange(
        self,
        conversation_id: int,
        user_id: int,
        question: str,
        answer: str,
    ) -> Conversation | None:
        """
        Save a completed user/assistant exchange in one transaction.
        The conversation must belong to the authenticated user.
        """

        conversation = self.get_conversation(
            conversation_id=conversation_id,
            user_id=user_id,
        )

        if conversation is None:
            return None

        now = datetime.now(timezone.utc)

        # Set the title from the first user question.
        if conversation.title == "New chat":
            conversation.title = question.strip()[:200] or "New chat"

        conversation.updated_at = now

        self.db.add_all(
            [
                ChatMessage(
                    conversation_id=conversation.id,
                    role="user",
                    content=question,
                    created_at=now,
                ),
                ChatMessage(
                    conversation_id=conversation.id,
                    role="assistant",
                    content=answer,
                    created_at=now,
                ),
            ]
        )

        self.db.commit()
        self.db.refresh(conversation)

        return conversation

