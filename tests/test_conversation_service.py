
import pytest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.database import Base
from app.db.models import User, Conversation, ChatMessage
from app.services.conversation_service import ConversationService


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )

    Base.metadata.create_all(bind=engine)

    session = TestingSessionLocal()

    yield session

    session.close()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture
def users(db):
    user_a = User(
        username="user_a",
        hashed_password="hashed-a",
        role="public",
    )
    user_b = User(
        username="user_b",
        hashed_password="hashed-b",
        role="public",
    )

    db.add_all([user_a, user_b])
    db.commit()

    db.refresh(user_a)
    db.refresh(user_b)

    return user_a, user_b


def test_create_conversation(db, users):
    user_a, _ = users
    service = ConversationService(db)

    conversation = service.create_conversation(
        user_id=user_a.id,
        title="Leave policy questions",
    )

    assert conversation.id is not None
    assert conversation.user_id == user_a.id
    assert conversation.title == "Leave policy questions"


def test_blank_title_uses_default(db, users):
    user_a, _ = users
    service = ConversationService(db)

    conversation = service.create_conversation(
        user_id=user_a.id,
        title="   ",
    )

    assert conversation.title == "New chat"


def test_list_conversations_is_user_scoped(db, users):
    user_a, user_b = users
    service = ConversationService(db)

    service.create_conversation(user_a.id, "A chat")
    service.create_conversation(user_b.id, "B chat")

    conversations = service.list_conversations(user_a.id)

    assert len(conversations) == 1
    assert conversations[0].title == "A chat"


def test_user_cannot_read_another_users_conversation(db, users):
    user_a, user_b = users
    service = ConversationService(db)

    conversation = service.create_conversation(
        user_id=user_a.id,
        title="Private chat",
    )

    result = service.get_conversation(
        conversation_id=conversation.id,
        user_id=user_b.id,
    )

    assert result is None


def test_get_messages_for_empty_conversation(db, users):
    user_a, _ = users
    service = ConversationService(db)

    conversation = service.create_conversation(user_a.id)

    messages = service.get_messages(
        conversation_id=conversation.id,
        user_id=user_a.id,
    )

    assert messages == []


def test_delete_conversation(db, users):
    user_a, _ = users
    service = ConversationService(db)

    conversation = service.create_conversation(user_a.id)

    db.add(
        ChatMessage(
            conversation_id=conversation.id,
            role="user",
            content="What is the leave policy?",
        )
    )
    db.commit()

    deleted = service.delete_conversation(
        conversation_id=conversation.id,
        user_id=user_a.id,
    )

    assert deleted is True
    assert db.get(Conversation, conversation.id) is None
    assert (
        db.query(ChatMessage)
        .filter_by(conversation_id=conversation.id)
        .count()
        == 0
    )


def test_user_cannot_delete_another_users_conversation(db, users):
    user_a, user_b = users
    service = ConversationService(db)

    conversation = service.create_conversation(user_a.id)

    deleted = service.delete_conversation(
        conversation_id=conversation.id,
        user_id=user_b.id,
    )

    assert deleted is False
    assert db.get(Conversation, conversation.id) is not None
