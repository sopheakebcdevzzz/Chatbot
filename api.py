
# api.py
# FastAPI backend for RUPP chatbot
# FAISS + Ollama + Qwen 2.5 7B

import asyncio
import logging
import re
import os
import json

from typing import List, Dict, AsyncGenerator

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from pydantic import BaseModel, Field

from langchain_core.messages import (
    HumanMessage,
    AIMessage,
    SystemMessage,
    BaseMessage,
)

from langchain_ollama import ChatOllama, OllamaEmbeddings
from langchain_community.vectorstores import FAISS


# ==========================================
# APPLICATION
# ==========================================

app = FastAPI(
    title="RUPP AI Chatbot",
    description="Royal University of Phnom Penh AI Assistant",
    version="2.1.0",
)

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


# ==========================================
# CONFIGURATION
# ==========================================

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

VECTOR_DB_DIR = os.path.join(
    SCRIPT_DIR,
    "current_vectorDB"
)

OLLAMA_MODEL = "qwen2.5:7b"
EMBEDDING_MODEL = "nomic-embed-text"

MAX_HISTORY = 20
RETRIEVAL_K = 5

ANSWER_SCORE_THRESHOLD = 0.48

# CORS
origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==========================================
# LLM AND EMBEDDINGS
# ==========================================

llm = ChatOllama(
    model=OLLAMA_MODEL,
    temperature=0.3,
    num_predict=500,
    disable_streaming=False,
)

embedding_model = OllamaEmbeddings(
    model=EMBEDDING_MODEL
)


# ==========================================
# GLOBAL VARIABLES
# ==========================================

vector_store = None

user_histories: Dict[str, List[BaseMessage]] = {}

ENGLISH_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be",
    "beside", "by", "can", "do", "does", "for",
    "from", "how", "in", "is", "it", "of",
    "on", "or", "the", "there", "to", "what",
    "when", "where", "which", "who", "why", "with",
}


# ==========================================
# LOAD VECTOR DATABASE
# ==========================================

def load_vector_store():
    """Load the local FAISS knowledge database."""

    global vector_store

    index_faiss = os.path.join(
        VECTOR_DB_DIR,
        "index.faiss"
    )

    index_pkl = os.path.join(
        VECTOR_DB_DIR,
        "index.pkl"
    )

    if not (
        os.path.exists(index_faiss)
        and os.path.exists(index_pkl)
    ):
        raise FileNotFoundError(
            f"FAISS database not found: {VECTOR_DB_DIR}"
        )

    vector_store = FAISS.load_local(
        VECTOR_DB_DIR,
        embeddings=embedding_model,
        allow_dangerous_deserialization=True,
    )

    logger.info(
        "FAISS database loaded successfully."
    )


# ==========================================
# STARTUP
# ==========================================

@app.on_event("startup")
async def startup_event():

    logger.info("Starting RUPP AI Chatbot...")

    load_vector_store()

    logger.info("RUPP AI Chatbot is ready.")


# ==========================================
# MESSAGE CONVERSION
# ==========================================

def convert_to_langchain_messages(
    messages: List[BaseMessage]
):

    lc_messages = []

    for message in messages:

        if isinstance(message, dict):

            if message.get("type") == "human":
                lc_messages.append(
                    HumanMessage(
                        content=message["content"]
                    )
                )

            elif message.get("type") == "ai":
                lc_messages.append(
                    AIMessage(
                        content=message["content"]
                    )
                )

            elif message.get("type") == "system":
                lc_messages.append(
                    SystemMessage(
                        content=message["content"]
                    )
                )

        elif isinstance(
            message,
            (HumanMessage, AIMessage, SystemMessage)
        ):
            lc_messages.append(message)

    return lc_messages


# ==========================================
# QUERY REFINEMENT
# ==========================================

async def generate_refined_query(
    history: List[BaseMessage],
    user_input: str
) -> str:

    """
    Rewrite follow-up questions into standalone queries.

    Example:

    Previous:
    Tell me about ITE.

    Current:
    What about GPA?

    Refined:
    What is the GPA information for ITE?
    """

    if not history:
        return user_input.strip()

    follow_up = re.match(
        r"^(what about|how about|and\b|what if|"
        r"how much|how many|when is it|where is it|"
        r"does it|is it|that\b|there\b|"
        r"what are|tell me more|give me more|"
        r"more information)",
        user_input.strip(),
        re.IGNORECASE,
    )

    short_question = len(user_input.split()) <= 8

    pronoun_question = bool(
        re.search(
            r"\b(it|they|them|this|that|these|those|"
            r"their|its|same|also)\b",
            user_input,
            re.IGNORECASE
        )
    )

    # Rewrite only when the question may depend
    # on previous conversation.
    if not (
        follow_up
        or short_question
        or pronoun_question
    ):
        return user_input.strip()

    system_msg = SystemMessage(
        content="""
You are a university question understanding assistant.

Rewrite the user's latest question into a standalone
question using the conversation history.

Rules:

1. Understand the department or program from history.
2. Understand the topic of the latest question.
3. Preserve the user's original intent.
4. Include the department only when it is clear
   from the conversation.
5. Do not invent information.
6. Do not answer the question.
7. Do not add unrelated details.
8. Keep the original language when possible.
9. Return ONLY the rewritten question.
"""
    )

    messages = (
        convert_to_langchain_messages(history[-10:])
        + [HumanMessage(content=user_input)]
    )

    try:

        response = await llm.ainvoke(
            [system_msg] + messages
        )

        refined_query = (
            response.content
            if hasattr(response, "content")
            else str(response)
        )

        return (
            refined_query.strip().strip("\"'")
            or user_input.strip()
        )

    except Exception:

        logger.exception(
            "Query refinement failed."
        )

        return user_input.strip()


# ==========================================
# FORMAT DATABASE ANSWERS
# ==========================================

def format_answer(answer) -> str:

    """Convert stored JSON/list answers into readable text."""

    if isinstance(answer, str):

        answer = answer.strip()

        if answer.startswith(("[", "{")):

            try:
                answer = json.loads(answer)

            except json.JSONDecodeError:
                pass

    if isinstance(answer, list):

        formatted_items = [
            format_answer(item)
            for item in answer
        ]

        return "\n".join(
            f"- {item}"
            for item in formatted_items
            if item
        )

    if isinstance(answer, dict):

        formatted_items = [
            (key, format_answer(value))
            for key, value in answer.items()
        ]

        return "\n".join(
            f"- {key}: {value}"
            for key, value in formatted_items
            if value
        )

    return (
        str(answer).strip()
        if answer is not None
        else ""
    )


# ==========================================
# KEYWORD EXTRACTION
# ==========================================

def search_terms(text: str):

    terms = set()

    for token in re.findall(
        r"[a-z0-9]+",
        text.casefold()
    ):

        if token.endswith("ies") and len(token) > 4:

            token = f"{token[:-3]}y"

        elif token.endswith("ing") and len(token) > 5:

            token = token[:-3]

        elif token.endswith("s") and len(token) > 4:

            token = token[:-1]

        if token not in ENGLISH_STOP_WORDS:
            terms.add(token)

    return terms


# ==========================================
# FAISS RETRIEVAL
# ==========================================

def retrieve_context(query: str) -> str:

    """
    Retrieve relevant documents.

    Combine semantic similarity and keyword matching.
    """

    if vector_store is None:

        raise RuntimeError(
            "The knowledge index is not ready."
        )

    matches = (
        vector_store.similarity_search_with_relevance_scores(
            query,
            k=RETRIEVAL_K
        )
    )

    query_terms = search_terms(query)

    ranked_matches = []

    for document, semantic_score in matches:

        question = document.metadata.get(
            "question",
            document.page_content
        )

        document_terms = search_terms(question)

        lexical_score = (
            len(query_terms & document_terms)
            / len(query_terms)
            if query_terms
            else 0
        )

        combined_score = (
            0.7 * max(semantic_score, 0)
            + 0.3 * lexical_score
        )

        ranked_matches.append(
            (document, combined_score)
        )

    ranked_matches.sort(
        key=lambda item: item[1],
        reverse=True
    )

    if not ranked_matches:
        return ""

    best_score = ranked_matches[0][1]

    if best_score < ANSWER_SCORE_THRESHOLD:

        logger.info(
            "No sufficiently relevant document found."
        )

        return ""

    context_parts = []

    for document, score in ranked_matches:

        if score < ANSWER_SCORE_THRESHOLD:
            continue

        question = document.metadata.get(
            "question",
            ""
        )

        answer = document.metadata.get(
            "answer",
            ""
        )

        formatted_answer = format_answer(answer)

        if not formatted_answer:
            continue

        context_parts.append(
            f"""
Question: {question}

Answer:
{formatted_answer}

Relevance score: {score:.3f}
"""
        )

    return "\n\n".join(context_parts)


# ==========================================
# SMART FALLBACK
# ==========================================

async def generate_smart_fallback(
    user_question: str,
    history: List[BaseMessage]
) -> AsyncGenerator[str, None]:

    """
    Generate a natural response when
    the knowledge base cannot answer the question.
    """

    fallback_prompt = SystemMessage(
        content="""
You are a friendly and helpful university assistant
for the Royal University of Phnom Penh (RUPP).

The knowledge base does not contain enough
verified information to answer the student's question.

Your task is to respond naturally and helpfully.

IMPORTANT RULES:

1. Understand the student's actual question.
2. Identify the department or program if mentioned
   or clearly established in conversation history.
3. Identify the topic, such as GPA, tuition,
   curriculum, admission, or scholarships.
4. Respond in the same language as the student.
5. Explain politely that verified information
   is currently unavailable.
6. Do not invent university information.
7. Do not guess tuition fees, GPA requirements,
   subject lists, or admission requirements.
8. Suggest a relevant next step.
9. Do not give the same generic response
   for every question.
10. Keep the answer concise and natural.
11. Do not claim that you checked official sources
    if you did not actually check them.
12. Do not pretend to know information
    that is missing from the knowledge base.

If the student asks about GPA:
Explain that the specific GPA information
is not currently available.

If the student asks about tuition:
Explain that the verified fee information
is not currently available.

If the student asks about subjects:
Explain that the verified curriculum information
is not currently available.

If the student asks about scholarships:
Explain that the verified scholarship information
is not currently available.

IMPORTANT:
Your job is to help the student understand
what information is missing and what they can
ask about next.

Never invent factual university information.
"""
    )

    messages = [
        fallback_prompt
    ]

    messages.extend(
        convert_to_langchain_messages(
            history[-10:]
        )
    )

    messages.append(
        HumanMessage(
            content=user_question
        )
    )

    async for chunk in llm.astream(messages):

        content = chunk.content

        if isinstance(content, str) and content:

            yield content


# ==========================================
# LLM FINAL ANSWER GENERATION
# ==========================================

async def generate_final_answer(
    user_question: str,
    context: str,
    history: List[BaseMessage]
) -> AsyncGenerator[str, None]:

    """
    Generate a natural and friendly response
    using retrieved university knowledge.
    """

    # ======================================
    # NO CONTEXT - SMART FALLBACK
    # ======================================

    if not context:

        logger.info(
            "No relevant context. Using smart fallback."
        )

        async for token in generate_smart_fallback(
            user_question,
            history
        ):

            yield token

        return

    # ======================================
    # NORMAL ANSWER GENERATION
    # ======================================

    system_prompt = """
You are a friendly and helpful AI chatbot
for the Royal University of Phnom Penh (RUPP).

Your responsibility is to answer questions naturally
using the retrieved university knowledge.

IMPORTANT RESPONSE INSTRUCTIONS:

1. Do not simply copy the database answer.
   Transform it into a natural and helpful response.

2. Start with a short introduction that directly
   addresses the user's question.

3. Preserve ALL important information from the
   retrieved answer, including names, numbers,
   programs, and important details.

4. When the answer contains a list:
   - Introduce the list naturally.
   - Use clear bullet points.
   - Explain the items briefly when appropriate.

5. After the list, add a useful closing sentence
   when it improves the response.

6. Make the answer friendly, professional,
   and easy for university students to understand.

7. Do not create unsupported information.

8. Never invent scholarship eligibility,
   scholarship amounts, deadlines, application procedures,
   university policies, or official requirements.

9. If the database does not provide a detail,
   do not pretend that you know it.

10. If multiple retrieved records discuss different
    questions, do not combine their answers as though
    they describe the same thing.

11. Do not repeat the same information unnecessarily.

12. Use the same language as the user's question.

13. Do not mention FAISS, databases, embeddings,
    retrieval, or internal system processes.

14. Answer the question directly.
    Do not add unnecessary explanations.

IMPORTANT:
The retrieved information is your factual source.
You may improve presentation and explain the information,
but you must not change its factual meaning.

If the retrieved information does not answer
the actual question, clearly explain that the
specific information is unavailable instead of
using unrelated information.

RETRIEVED KNOWLEDGE:

{context}
"""

    messages = [

        SystemMessage(
            content=system_prompt.format(
                context=context
            )
        )

    ]

    # Include recent conversation history.
    messages.extend(
        convert_to_langchain_messages(
            history[-10:]
        )
    )

    # Current user question.
    messages.append(
        HumanMessage(
            content=user_question
        )
    )

    # Stream LLM response.
    async for chunk in llm.astream(messages):

        content = chunk.content

        if isinstance(content, str) and content:

            yield content


# ==========================================
# REQUEST MODEL
# ==========================================

class ChatRequest(BaseModel):

    user_id: str = Field(
        min_length=1,
        max_length=128
    )

    message: str = Field(
        min_length=1,
        max_length=2000
    )


# ==========================================
# CHAT ENDPOINT
# ==========================================

@app.post("/chat")
async def chat(req: ChatRequest):

    user_id = req.user_id

    user_msg = req.message.strip()

    if not user_msg:

        raise HTTPException(
            status_code=400,
            detail="Please enter a question."
        )

    history = list(
        user_histories.get(user_id, [])
    )

    try:

        # Step 1: Refine user question.

        refined_query = await generate_refined_query(
            history,
            user_msg
        )

        logger.info(
            "Original question: %s",
            user_msg
        )

        logger.info(
            "Refined question: %s",
            refined_query
        )

        # Step 2: Retrieve knowledge from FAISS.

        retrieved_context = await asyncio.to_thread(
            retrieve_context,
            refined_query
        )

        logger.info(
            "Retrieved context length: %s",
            len(retrieved_context)
        )

    except Exception as exc:

        logger.exception(
            "Failed to prepare chatbot response."
        )

        raise HTTPException(
            status_code=503,
            detail=(
                "The assistant is temporarily unavailable. "
                "Please try again shortly."
            )
        ) from exc

    # ======================================
    # STREAM RESPONSE
    # ======================================

    async def event_generator():

        answer_parts = []

        try:

            async for token in generate_final_answer(
                user_msg,
                retrieved_context,
                history
            ):

                answer_parts.append(token)

                yield (
                    f"data: {json.dumps(token, ensure_ascii=False)}\n\n"
                )

            # Save conversation history.

            user_histories[user_id] = (

                history
                + [
                    HumanMessage(
                        content=user_msg
                    ),
                    AIMessage(
                        content="".join(answer_parts)
                    )
                ]

            )[-MAX_HISTORY:]

        except Exception:

            logger.exception(
                "Failed while generating chatbot response."
            )

            error_message = {
                "error": (
                    "The assistant could not finish "
                    "this answer. Please try again."
                )
            }

            yield (
                f"data: {json.dumps(error_message)}\n\n"
            )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        }
    )


# ==========================================
# HEALTH CHECK
# ==========================================

@app.get("/health")
def health():

    return {
        "status": (
            "ok"
            if vector_store is not None
            else "not_ready"
        ),
        "model": OLLAMA_MODEL,
        "embedding": EMBEDDING_MODEL,
        "vector_database": (
            "loaded"
            if vector_store is not None
            else "not_loaded"
        )
    }


# ==========================================
# RELOAD VECTOR DATABASE
# ==========================================

@app.post("/reload-vector-store")
@app.post(
    "/rebuild-vector-store",
    include_in_schema=False
)
def reload_vector_store_endpoint():

    try:

        load_vector_store()

        return {
            "status": "success",
            "vector_db": "current_vectorDB"
        }

    except Exception as exc:

        logger.exception(
            "Failed to reload vector store."
        )

        raise HTTPException(
            status_code=500,
            detail="Failed to reload local vector store."
        ) from exc


# ==========================================
# FAQ ENDPOINT
# ==========================================

@app.get("/faqs")
def get_faqs() -> List[str]:

    if vector_store is None:

        raise HTTPException(
            status_code=503,
            detail="The local knowledge index is not ready."
        )

    questions = {

        str(
            doc.metadata.get("question", "")
        ).strip()

        for doc in vector_store.docstore._dict.values()

    }

    return sorted(
        question
        for question in questions
        if question
    )


# ==========================================
# RUN SERVER
# ==========================================

if __name__ == "__main__":

    import uvicorn

    uvicorn.run(
        "api:app",
        host="0.0.0.0",
        port=8001,
        reload=True
    )