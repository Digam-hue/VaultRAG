
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.authentication import CurrentUser
from app.db.database import get_db
from app.db.models import Conversation, ChatMessage
from app.services.conversation_service import ConversationService


router = APIRouter(
    prefix="/conversations",
    tags=["Conversations"],
)


class ConversationCreate(BaseModel):
    title: str = Field(
        default="New chat",
        min_length=1,
        max_length=200,
    )


class ConversationRead(BaseModel):
    id: int
    title: str
    created_at: datetime
    updated_at: datetime
    message_count: int


class ChatMessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    created_at: datetime


def serialize_conversation(
    conversation: Conversation,
) -> dict:
    return {
        "id": conversation.id,
        "title": conversation.title,
        "created_at": conversation.created_at,
        "updated_at": conversation.updated_at,
        "message_count": len(conversation.messages),
    }


@router.post(
    "",
    response_model=ConversationRead,
    status_code=status.HTTP_201_CREATED,
)
def create_conversation(
    request: ConversationCreate,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    service = ConversationService(db)

    conversation = service.create_conversation(
        user_id=current_user.id,
        title=request.title,
    )

    return serialize_conversation(conversation)


@router.get(
    "",
    response_model=list[ConversationRead],
)
def list_conversations(
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    service = ConversationService(db)

    conversations = service.list_conversations(
        user_id=current_user.id,
    )

    return [
        serialize_conversation(conversation)
        for conversation in conversations
    ]


@router.get(
    "/{conversation_id}/messages",
    response_model=list[ChatMessageRead],
)
def get_conversation_messages(
    conversation_id: int,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    service = ConversationService(db)

    messages = service.get_messages(
        conversation_id=conversation_id,
        user_id=current_user.id,
    )

    if messages is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )

    return messages


@router.delete(
    "/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_conversation(
    conversation_id: int,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    service = ConversationService(db)

    deleted = service.delete_conversation(
        conversation_id=conversation_id,
        user_id=current_user.id,
    )

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )

    return None
