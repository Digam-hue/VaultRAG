
import os

import httpx
import streamlit as st


# --------------------------------------------------
# Configuration
# --------------------------------------------------

import re

API_BASE_URL = os.getenv(
    "VAULTRAG_API_URL",
    "http://127.0.0.1:8000",
).rstrip("/")

REQUEST_TIMEOUT = 120

st.set_page_config(
    page_title="VaultRAG",
    page_icon="🔐",
    layout="wide",
    initial_sidebar_state="expanded",
)


# --------------------------------------------------
# Styling
# --------------------------------------------------

st.markdown(
    """
    <style>
    .block-container {
        max-width: 1050px;
        padding-top: 2rem;
        padding-bottom: 3rem;
    }

    [data-testid="stSidebar"] {
        border-right: 1px solid rgba(128,128,128,0.2);
    }

    .app-subtitle {
        color: #929292;
        font-size: 0.95rem;
        margin-top: -12px;
    }

    .source-label {
        font-size: 0.85rem;
        color: #929292;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# --------------------------------------------------
# Session state
# --------------------------------------------------

if "token" not in st.session_state:
    st.session_state.token = None

if "user" not in st.session_state:
    st.session_state.user = None

if "messages" not in st.session_state:
    st.session_state.messages = []

if "conversations" not in st.session_state:
    st.session_state.conversations = []

if "conversation_id" not in st.session_state:
    st.session_state.conversation_id = None

if "loaded_conversation_id" not in st.session_state:
    st.session_state.loaded_conversation_id = None
    
if "active_view" not in st.session_state:
    st.session_state.active_view = "chat"
    
    

def auth_headers():
    return {
        "Authorization": f"Bearer {st.session_state.token}"
    }


def clear_session():
    """Clear authentication and all user-specific chat state."""
    st.session_state.token = None
    st.session_state.user = None
    st.session_state.messages = []
    st.session_state.conversations = []
    st.session_state.conversation_id = None
    st.session_state.loaded_conversation_id = None
    st.session_state.active_view = "chat"


def get_error_message(response):
    try:
        payload = response.json()
        return payload.get("detail", response.text)
    except Exception:
        return response.text or "Request failed."


# --------------------------------------------------
# Conversation API
# --------------------------------------------------

def fetch_conversations():
    """Fetch conversations belonging to the authenticated user."""
    try:
        response = httpx.get(
            f"{API_BASE_URL}/conversations",
            headers=auth_headers(),
            timeout=REQUEST_TIMEOUT,
        )

        if response.status_code != 200:
            return None, get_error_message(response)

        return response.json(), None

    except httpx.RequestError:
        return None, "Cannot connect to FastAPI."


def create_conversation():
    """Create a new persistent conversation."""
    try:
        response = httpx.post(
            f"{API_BASE_URL}/conversations",
            headers=auth_headers(),
            json={"title": "New chat"},
            timeout=REQUEST_TIMEOUT,
        )

        if response.status_code != 201:
            return None, get_error_message(response)

        return response.json(), None

    except httpx.RequestError:
        return None, "Cannot connect to FastAPI."


def load_conversation(conversation_id):
    """Load persisted messages and replace the current UI history."""
    try:
        response = httpx.get(
            f"{API_BASE_URL}/conversations/{conversation_id}/messages",
            headers=auth_headers(),
            timeout=REQUEST_TIMEOUT,
        )

        if response.status_code != 200:
            return False, get_error_message(response)

        saved_messages = response.json()

        # The current API persists role/content only.
        # Citation and source metadata are not available after reload.
        st.session_state.messages = [
            {
                "role": message["role"],
                "content": message["content"],
                "sources": [],
                "citations": [],
                "rewritten_question": None,
            }
            for message in saved_messages
        ]

        st.session_state.conversation_id = conversation_id
        st.session_state.loaded_conversation_id = conversation_id

        return True, None

    except httpx.RequestError:
        return False, "Cannot connect to FastAPI."


def fetch_admin_documents():
    """Fetch all indexed documents. Admin authorization is enforced by FastAPI."""
    try:
        response = httpx.get(
            f"{API_BASE_URL}/admin/documents",
            headers=auth_headers(),
            timeout=REQUEST_TIMEOUT,
        )

        if response.status_code != 200:
            return None, get_error_message(response)

        return response.json(), None

    except httpx.RequestError:
        return None, "Cannot connect to FastAPI."


def update_admin_document_access(source, access_level):
    """Update the access level of an indexed document."""
    try:
        response = httpx.patch(
            f"{API_BASE_URL}/admin/documents/access",
            headers=auth_headers(),
            json={
                "source": source,
                "access_level": access_level,
            },
            timeout=REQUEST_TIMEOUT,
        )

        if response.status_code != 200:
            return None, get_error_message(response)

        return response.json(), None

    except httpx.RequestError:
        return None, "Cannot connect to FastAPI."


def delete_admin_document(source):
    """Permanently delete an original document and its indexed chunks."""
    try:
        response = httpx.delete(
            f"{API_BASE_URL}/admin/documents",
            headers=auth_headers(),
            params={"source": source},
            timeout=REQUEST_TIMEOUT,
        )

        if response.status_code != 200:
            return None, get_error_message(response)

        return response.json(), None

    except httpx.RequestError:
        return None, "Cannot connect to FastAPI."


def delete_conversation(conversation_id):
    """Delete a conversation owned by the authenticated user."""
    try:
        response = httpx.delete(
            f"{API_BASE_URL}/conversations/{conversation_id}",
            headers=auth_headers(),
            timeout=REQUEST_TIMEOUT,
        )

        if response.status_code != 204:
            return False, get_error_message(response)

        return True, None

    except httpx.RequestError:
        return False, "Cannot connect to FastAPI."


# --------------------------------------------------
# Authentication
# --------------------------------------------------

def login_user(username, password):
    try:
        response = httpx.post(
            f"{API_BASE_URL}/auth/login",
            data={
                "username": username,
                "password": password,
            },
            timeout=REQUEST_TIMEOUT,
        )

        if response.status_code != 200:
            return False, get_error_message(response)

        payload = response.json()

        st.session_state.token = payload["access_token"]

        user_response = httpx.get(
            f"{API_BASE_URL}/auth/me",
            headers=auth_headers(),
            timeout=REQUEST_TIMEOUT,
        )

        user_response.raise_for_status()

        st.session_state.user = user_response.json()
        st.session_state.messages = []
        st.session_state.conversations = []
        st.session_state.conversation_id = None
        st.session_state.loaded_conversation_id = None

        return True, "Login successful."

    except httpx.RequestError:
        return False, (
            "Cannot connect to FastAPI. "
            "Check that the backend is running."
        )

    except Exception as exc:
        clear_session()
        return False, str(exc)


def register_user(username, email, password):
    payload = {
        "username": username,
        "password": password,
    }

    if email.strip():
        payload["email"] = email.strip()

    try:
        response = httpx.post(
            f"{API_BASE_URL}/auth/register",
            json=payload,
            timeout=REQUEST_TIMEOUT,
        )

        if response.status_code == 201:
            return True, (
                "Registration successful. "
                "You can now log in."
            )

        return False, get_error_message(response)

    except httpx.RequestError:
        return False, (
            "Cannot connect to FastAPI. "
            "Check that the backend is running."
        )


def authentication_screen():
    st.title("🔐 VaultRAG")
    st.markdown(
        '<p class="app-subtitle">'
        "Your permission-aware enterprise knowledge assistant"
        "</p>",
        unsafe_allow_html=True,
    )

    st.divider()

    login_tab, register_tab = st.tabs(
        ["Login", "Create account"]
    )

    with login_tab:
        st.subheader("Welcome back")

        with st.form("login_form"):
            username = st.text_input("Username")
            password = st.text_input(
                "Password",
                type="password",
            )

            submitted = st.form_submit_button(
                "Login",
                use_container_width=True,
            )

        if submitted:
            if not username.strip() or not password:
                st.error("Enter your username and password.")
            else:
                with st.spinner("Signing in..."):
                    success, message = login_user(
                        username.strip(),
                        password,
                    )

                if success:
                    st.success(message)
                    st.rerun()
                else:
                    st.error(message)

    with register_tab:
        st.subheader("Create your account")

        with st.form("register_form"):
            new_username = st.text_input(
                "Username",
                key="register_username",
            )

            email = st.text_input(
                "Email (optional)",
                key="register_email",
            )

            new_password = st.text_input(
                "Password",
                type="password",
                key="register_password",
            )

            confirm_password = st.text_input(
                "Confirm password",
                type="password",
            )

            submitted = st.form_submit_button(
                "Register",
                use_container_width=True,
            )

        if submitted:
            if not new_username.strip():
                st.error("Username is required.")

            elif len(new_username.strip()) < 3:
                st.error("Username must have at least 3 characters.")

            elif len(new_password) < 8:
                st.error("Password must have at least 8 characters.")

            elif new_password != confirm_password:
                st.error("Passwords do not match.")

            else:
                success, message = register_user(
                    new_username.strip(),
                    email,
                    new_password,
                )

                if success:
                    st.success(message)
                else:
                    st.error(message)


# --------------------------------------------------
# File upload
# --------------------------------------------------

def upload_document():
    user = st.session_state.user
    role = user["role"]

    st.subheader("Add knowledge document")

    if role == "public":
        st.info(
            "Your current role can read public documents, "
            "but cannot add documents to the shared knowledge base."
        )
        return

    uploaded_file = st.file_uploader(
        "Choose a document",
        type=["txt", "pdf", "docx", "pptx"],
        key="document_uploader",
    )

    if role == "admin":
        access_level = st.selectbox(
            "Document access level",
            ["public", "hr"],
        )
    else:
        access_level = "hr"
        st.caption("Your uploaded document will be HR-only.")

    if uploaded_file is not None:
        st.caption(
            f"Selected: {uploaded_file.name} "
            f"({uploaded_file.size / 1024:.1f} KB)"
        )

        if st.button(
            "Upload and index",
            use_container_width=True,
        ):
            try:
                with st.spinner(
                    "Uploading, extracting and indexing document..."
                ):
                    response = httpx.post(
                        f"{API_BASE_URL}/ingestion/upload",
                        headers=auth_headers(),
                        data={
                            "access_level": access_level,
                        },
                        files={
                            "file": (
                                uploaded_file.name,
                                uploaded_file.getvalue(),
                                uploaded_file.type
                                or "application/octet-stream",
                            )
                        },
                        timeout=REQUEST_TIMEOUT,
                    )

                if response.status_code in (200, 201):
                    result = response.json()

                    st.success("Document indexed successfully.")

                    st.write(
                        f"**Source:** {result['source']}"
                    )

                    st.write(
                        f"**Chunks indexed:** "
                        f"{result['chunks_indexed']}"
                    )

                else:
                    st.error(get_error_message(response))

            except httpx.RequestError:
                st.error(
                    "Cannot connect to the FastAPI backend."
                )



def render_admin_document_management(user):
    """Render document-management controls for administrators only."""

    if user["role"] != "admin":
        return

    st.divider()
    st.subheader("⚙️ Admin Document Management")

    notice = st.session_state.pop(
        "admin_document_notice",
        None,
    )

    if notice:
        st.success(notice)

    st.caption(
        "View indexed documents, update permissions, "
        "or permanently delete documents."
    )

    documents, error = fetch_admin_documents()

    if error:
        st.error(error)
        return

    if not documents:
        st.info("No indexed documents found.")
        return

    st.write(f"**Indexed documents:** {len(documents)}")

    for document in documents:
        source = document["source"]
        access_level = document["access_level"]
        chunks_count = document["chunks_count"]

        # Each document gets its own expander.
        # There is no outer expander.
        with st.expander(
            f"📄 {source} | {chunks_count} chunks"
        ):
            st.caption(f"Source: {source}")
            st.write(f"**Current access:** {access_level}")
            st.write(f"**Indexed chunks:** {chunks_count}")

            if document.get("content_hash"):
                st.caption(
                    f"Content hash: {document['content_hash']}"
                )

            st.divider()

            # Update access level
            st.markdown("**Change document permissions**")

            with st.form(key=f"access_form_{source}"):
                new_access_level = st.selectbox(
                    "Access level",
                    options=["public", "hr"],
                    index=["public", "hr"].index(access_level),
                    key=f"access_select_{source}",
                )

                update_submitted = st.form_submit_button(
                    "Update access level"
                )

            if update_submitted:
                if new_access_level == access_level:
                    st.info(
                        "The access level is already set to this value."
                    )
                else:
                    with st.spinner("Updating permissions..."):
                        result, update_error = (
                            update_admin_document_access(
                                source,
                                new_access_level,
                            )
                        )

                    if update_error:
                        st.error(update_error)
                    else:
                        st.session_state["admin_document_notice"] = (
                            f"Access updated for {source}: "
                            f"{new_access_level}."
                        )
                        st.rerun()

            st.divider()

            # Permanent deletion
            st.markdown("**Permanently delete document**")

            st.warning(
                "This removes the original stored file and "
                "its indexed Chroma chunks. This operation "
                "cannot normally be undone."
            )

            confirm_delete = st.checkbox(
                f"I understand that {source} will be permanently deleted.",
                key=f"confirm_delete_{source}",
            )

            if st.button(
                "🗑️ Permanently delete document",
                key=f"delete_document_{source}",
                disabled=not confirm_delete,
                type="primary",
            ):
                with st.spinner("Deleting document and indexed chunks..."):
                    result, delete_error = delete_admin_document(
                        source
                    )

                if delete_error:
                    st.error(delete_error)
                else:
                    chunks = result["chunks_affected"]

                    st.session_state.pop(
                        f"confirm_delete_{source}",
                        None,
                    )

                    st.session_state["admin_document_notice"] = (
                        f"Successfully deleted {source} "
                        f"and {chunks} indexed chunks."
                    )

                    st.rerun()

# --------------------------------------------------
# Source display
# --------------------------------------------------

def display_sources(sources):
    if not sources:
        st.caption("No document sources were retrieved.")
        return

    with st.expander(
        f"📚 Retrieved sources ({len(sources)})",
        expanded=False,
    ):
        for index, source in enumerate(sources, start=1):
            metadata = source.get("metadata", {})

            filename = metadata.get(
                "source",
                "Unknown document",
            )

            chunk_id = metadata.get("chunk_id", "N/A")

            page_number = metadata.get("page_number")
            slide_number = metadata.get("slide_number")

            st.markdown(f"**{index}. {filename}**")

            details = [f"Chunk: {chunk_id}"]

            if page_number is not None:
                details.append(f"Page: {page_number}")

            if slide_number is not None:
                details.append(f"Slide: {slide_number}")

            st.caption(" | ".join(details))

            content = source.get("page_content", "")

            if content:
                st.write(content)

            if index != len(sources):
                st.divider()


def link_citations(answer, citations):
    """Convert valid citation markers into clickable links."""

    valid_numbers = {
        str(citation["citation_number"])
        for citation in citations
    }

    def replace_marker(match):
        number = match.group(1)

        if number not in valid_numbers:
            return ""

        return f"[{number}](#citation-{number})"

    return re.sub(
        r"\s*(?:\[|\u3010)(\d+)(?:\]|\u3011)",
        replace_marker,
        answer,
    )
def display_citations(citations):
    """Display the evidence referenced by the answer."""

    if not citations:
        return

    st.markdown("**Cited evidence**")

    for citation in citations:
        number = citation["citation_number"]

        st.markdown(
            f' <a id="citation-{number}"></a>',
            unsafe_allow_html=True,
        )

        st.markdown(
            f"**[{number}] {citation['source']}**"
        )

        details = []

        if citation.get("page_number") is not None:
            details.append(f"Page {citation['page_number']}")

        if citation.get("slide_number") is not None:
            details.append(f"Slide {citation['slide_number']}")

        if citation.get("chunk_id") is not None:
            details.append(f"Chunk {citation['chunk_id']}")

        if details:
            st.caption(" | ".join(details))

        st.write(citation["excerpt"])
        st.divider()

# --------------------------------------------------
# Chat
# --------------------------------------------------


def ask_question(question, conversation_id):
    try:
        response = httpx.post(
            f"{API_BASE_URL}/rag/ask",
            headers=auth_headers(),
            json={
                "question": question,
                "top_k": 5,
                "conversation_id": conversation_id,
            },
            timeout=REQUEST_TIMEOUT,
        )

        if response.status_code != 200:
            return None, get_error_message(response)

        return response.json(), None

    except httpx.RequestError:
        return None, (
            "Cannot connect to FastAPI. "
            "Check that the backend is running."
        )



# --------------------------------------------------
# Conversation sidebar
# --------------------------------------------------

def render_conversation_sidebar(user):
    with st.sidebar:
        st.title("🔐 VaultRAG")

        st.caption(f"Signed in as **{user['username']}**")
        st.caption(f"Role: **{user['role'].upper()}**")

        # Admin-only navigation
        if user["role"] == "admin":

            if st.session_state.active_view == "chat":
                if st.button(
                    "⚙️ Manage Documents",
                    key="open_admin_documents",
                    use_container_width=True,
                    type="primary",
                ):
                    st.session_state.active_view = "admin"
                    st.rerun()

            else:
                if st.button(
                    "💬 Back to Chat",
                    key="back_to_chat",
                    use_container_width=True,
                    type="primary",
                ):
                    st.session_state.active_view = "chat"
                    st.rerun()

        st.divider()

        # Fetch the latest conversation list.
        conversations, error = fetch_conversations()

        if error:
            st.error(error)
            conversations = st.session_state.conversations
        else:
            st.session_state.conversations = conversations

        conversation_ids = {
            conversation["id"]
            for conversation in conversations
        }

        # Reset active chat if it no longer exists.
        active_id = st.session_state.conversation_id

        if active_id is not None and active_id not in conversation_ids:
            st.session_state.conversation_id = None
            st.session_state.loaded_conversation_id = None
            st.session_state.messages = []

        # Automatically restore the most recently updated chat.
        if (
            st.session_state.conversation_id is None
            and conversations
        ):
            latest_id = conversations[0]["id"]

            success, load_error = load_conversation(latest_id)

            if not success:
                st.error(load_error)

        # Create a new persistent conversation.
        if st.button(
            "＋ New chat",
            use_container_width=True,
        ):
            conversation, create_error = create_conversation()

            if create_error:
                st.error(create_error)
            else:
                st.session_state.conversation_id = conversation["id"]
                st.session_state.loaded_conversation_id = conversation["id"]
                st.session_state.messages = []

                st.rerun()

        st.divider()
        st.subheader("Your conversations")

        if not conversations:
            st.caption("No saved conversations yet.")

        for conversation in conversations:
            conversation_id = conversation["id"]
            title = conversation["title"]

            is_active = (
                conversation_id
                == st.session_state.conversation_id
            )

            col_chat, col_delete = st.columns([5, 1])

            with col_chat:
                button_label = (
                    f"● {title}"
                    if is_active
                    else title
                )

                if st.button(
                    button_label,
                    key=f"open_conversation_{conversation_id}",
                    use_container_width=True,
                    type="primary" if is_active else "secondary",
                ):
                    success, load_error = load_conversation(
                        conversation_id
                    )

                    if success:
                        st.rerun()
                    else:
                        st.error(load_error)

            with col_delete:
                if st.button(
                    "🗑️",
                    key=f"delete_conversation_{conversation_id}",
                    help="Delete this conversation",
                ):
                    deleted, delete_error = delete_conversation(
                        conversation_id
                    )

                    if not deleted:
                        st.error(delete_error)
                    else:
                        if (
                            st.session_state.conversation_id
                            == conversation_id
                        ):
                            st.session_state.conversation_id = None
                            st.session_state.loaded_conversation_id = None
                            st.session_state.messages = []

                        st.rerun()

        st.divider()

        # Keep the existing document upload feature unchanged.
        upload_document()

        st.divider()

        if st.button(
            "Logout",
            use_container_width=True,
        ):
            clear_session()
            st.rerun()


def display_chat():
    st.title("VaultRAG")
    st.markdown(
        '<p class="app-subtitle">'
        "Ask questions from your authorized enterprise documents."
        "</p>",
        unsafe_allow_html=True,
    )

    # Display messages loaded from the backend or added in this session.
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            if message["role"] == "assistant":
                citations = message.get("citations", [])

                st.markdown(
                    link_citations(message["content"], citations)
                )

                display_citations(citations)
                display_sources(message.get("sources", []))

                rewritten_question = message.get(
                    "rewritten_question"
                )

                if rewritten_question:
                    with st.expander("Retrieval query"):
                        st.caption(rewritten_question)

            else:
                st.markdown(message["content"])

    question = st.chat_input("Ask VaultRAG a question...")

    if not question:
        return

    # Create a conversation if this is the user's first chat.
    conversation_id = st.session_state.conversation_id

    if conversation_id is None:
        conversation, error = create_conversation()

        if error:
            st.error(error)
            return

        conversation_id = conversation["id"]
        st.session_state.conversation_id = conversation_id
        st.session_state.loaded_conversation_id = conversation_id

        st.session_state.conversations.insert(0, conversation)

    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        with st.spinner("Searching your documents..."):
            result, error = ask_question(
                question=question,
                conversation_id=conversation_id,
            )

        if error:
            st.error(error)

            # Keep the failed attempt visible in this UI session.
            # The backend does not persist failed RAG requests.
            st.session_state.messages.extend(
                [
                    {
                        "role": "user",
                        "content": question,
                    },
                    {
                        "role": "assistant",
                        "content": error,
                        "sources": [],
                        "citations": [],
                    },
                ]
            )

        else:
            answer = result["answer"]
            sources = result.get("sources", [])
            citations = result.get("citations", [])
            rewritten_question = result.get("rewritten_question")

            st.markdown(link_citations(answer, citations))
            display_citations(citations)
            display_sources(sources)

            if rewritten_question:
                with st.expander("Retrieval query"):
                    st.caption(rewritten_question)

            # FastAPI has already persisted this exchange.
            # Add it locally once; do not save it again from Streamlit.
            st.session_state.messages.extend(
                [
                    {
                        "role": "user",
                        "content": question,
                    },
                    {
                        "role": "assistant",
                        "content": answer,
                        "sources": sources,
                        "citations": citations,
                        "rewritten_question": rewritten_question,
                    },
                ]
            )

# --------------------------------------------------
# Main application
# --------------------------------------------------

def main():
    # Validate existing login session with FastAPI.
    if st.session_state.token:
        try:
            response = httpx.get(
                f"{API_BASE_URL}/auth/me",
                headers=auth_headers(),
                timeout=REQUEST_TIMEOUT,
            )

            if response.status_code == 200:
                st.session_state.user = response.json()
            else:
                clear_session()

        except httpx.RequestError:
            st.error(
                "Cannot connect to FastAPI. "
                "Start the backend and refresh this page."
            )
            st.stop()

    if not st.session_state.token:
        authentication_screen()
        return

    user = st.session_state.user
    

    # Prevent non-admin users from accessing the admin view.
    if user["role"] != "admin":
        st.session_state.active_view = "chat"

    render_conversation_sidebar(user)

    if st.session_state.active_view == "admin":
        render_admin_document_management(user)

    else:
        display_chat()


if __name__ == "__main__":
    main()
