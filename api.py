
import asyncio
import json
import logging
import os
import re
import time

from typing import Optional, List, Dict, Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from pydantic import BaseModel, Field

from langchain_ollama import ChatOllama, OllamaEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage


# ============================================================
# CONFIGURATION
# ============================================================

VECTOR_DB_DIR = "current_vectorDB"

OLLAMA_BASE_URL = "http://127.0.0.1:11434"

OLLAMA_MODEL = "qwen2.5:7b"

EMBEDDING_MODEL = "nomic-embed-text"

MAX_HISTORY = 20

RETRIEVAL_K = 5

# Lower threshold to avoid rejecting relevant paraphrased questions.
# This is an initial value. Evaluate it against your full dataset.
ANSWER_SCORE_THRESHOLD = 0.40

ENABLE_GROUNDING_CHECK = True

MAX_CONTEXT_DOCUMENTS = 6

MAX_CONTEXT_LENGTH = 9000

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s"
)

logger = logging.getLogger("api")


# ============================================================
# FASTAPI
# ============================================================

app = FastAPI(
    title="RUPP AI Chatbot",
    version="2.4"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# OLLAMA
# ============================================================

llm = ChatOllama(
    model=OLLAMA_MODEL,
    base_url=OLLAMA_BASE_URL,
    temperature=0.2,
    num_predict=500,
)

embeddings = OllamaEmbeddings(
    model=EMBEDDING_MODEL,
    base_url=OLLAMA_BASE_URL,
)


# ============================================================
# GLOBAL VARIABLES
# ============================================================

vector_store = None

user_histories: Dict[str, List] = {}

rag_metrics = {
    "total_requests": 0,
    "retrieval_success": 0,
    "retrieval_failed": 0,
    "grounding_passed": 0,
    "grounding_failed": 0,
    "fallback_used": 0,
}


# ============================================================
# REQUEST MODEL
# ============================================================

class ChatRequest(BaseModel):

    message: Optional[str] = None

    question: Optional[str] = None

    user_id: str = "default"

    history: List[Any] = Field(default_factory=list)


# ============================================================
# LANGUAGE DETECTION
# ============================================================

def detect_language(text: str) -> str:

    if re.search(r"[\u1780-\u17FF]", text):
        return "Khmer"

    return "English"


# ============================================================
# MESSAGE CONVERSION
# ============================================================

def convert_to_langchain_messages(history: List[Any]):

    messages = []

    for item in history[-MAX_HISTORY:]:

        if isinstance(item, dict):

            role = item.get("role", "")
            content = item.get("content", "")

        else:

            role = getattr(item, "role", "")
            content = getattr(item, "content", "")

        if not content:
            continue

        if role in ["user", "human"]:
            messages.append(HumanMessage(content=str(content)))

        elif role in ["assistant", "ai"]:
            messages.append(AIMessage(content=str(content)))

    return messages


# ============================================================
# TEXT NORMALIZATION
# ============================================================

def normalize_text(text: str) -> str:

    text = str(text or "").lower()

    text = re.sub(r"[^\w\s]", " ", text)

    text = re.sub(r"\s+", " ", text)

    return text.strip()


def tokenize(text: str):

    return set(normalize_text(text).split())


# ============================================================
# FOLLOW-UP DETECTION
# ============================================================

FOLLOW_UP_PATTERNS = [
    "how about",
    "what about",
    "and what about",
    "tell me more",
    "more details",
    "explain more",
    "what else",
    "how much",
    "how long",
    "which one",
    "that department",
    "this department",
    "its price",
    "the price",
    "the fee",
    "តើវា",
    "ចុះ",
    "ហើយ",
    "បន្ថែមទៀត",
    "ពន្យល់បន្ថែម",
]


def is_follow_up(question: str) -> bool:

    normalized = normalize_text(question)

    if len(normalized.split()) <= 5:
        return True

    return any(
        pattern in normalized
        for pattern in FOLLOW_UP_PATTERNS
    )


# ============================================================
# QUERY REFINEMENT
# ============================================================

def refine_query(question: str, history: List[Any]) -> str:

    if not history or not is_follow_up(question):
        return question

    try:

        history_messages = convert_to_langchain_messages(history)

        prompt = [
            SystemMessage(
                content="""
You are a search-query rewriting assistant.

Your job is to rewrite a follow-up question into a standalone
search query using the conversation history.

Rules:
- Preserve the user's original intent.
- Preserve department names, program names and important details.
- Do not answer the question.
- Do not invent information.
- Keep the same language as the user's question.
- Return only the rewritten question.
"""
            )
        ]

        prompt.extend(history_messages)

        prompt.append(
            HumanMessage(
                content=f"Rewrite this question: {question}"
            )
        )

        result = llm.invoke(prompt)

        refined = result.content.strip()

        if not refined:
            return question

        logger.info("Query refinement: %s", refined)

        return refined

    except Exception as e:

        logger.warning("Query refinement failed: %s", e)

        return question


# ============================================================
# KEYWORD MATCHING
# ============================================================

STOP_WORDS = {
    "the", "is", "are", "a", "an", "of", "for", "to",
    "in", "at", "on", "and", "or", "can", "you",
    "me", "tell", "about", "please", "what", "how",
    "does", "do", "i", "want", "know"
}


def keyword_score(query: str, document_text: str) -> float:

    query_tokens = tokenize(query)

    document_tokens = tokenize(document_text)

    query_tokens = {
        token for token in query_tokens
        if token not in STOP_WORDS and len(token) > 1
    }

    if not query_tokens:
        return 0.0

    matched = query_tokens.intersection(document_tokens)

    return len(matched) / len(query_tokens)


# ============================================================
# DOCUMENT HELPERS
# ============================================================

def get_document_question(doc) -> str:

    return str(
        doc.metadata.get("question")
        or doc.page_content
        or ""
    )


def get_document_answer(doc) -> str:

    return str(
        doc.metadata.get("answer")
        or ""
    )


def get_document_text(doc) -> str:

    question = get_document_question(doc)

    answer = get_document_answer(doc)

    return f"{question} {answer}"


# ============================================================
# QUERY TYPE DETECTION
# ============================================================

TUITION_KEYWORDS = [
    "price",
    "tuition",
    "fee",
    "fees",
    "cost",
    "study",
    "payment",
    "expensive",
    "ថ្លៃ",
    "តម្លៃ",
    "សិក្សា",
    "បង់ប្រាក់",
]


def is_tuition_question(question: str) -> bool:

    normalized = normalize_text(question)

    return any(
        word in normalized
        for word in TUITION_KEYWORDS
    )


def is_general_bachelor_price_question(question: str) -> bool:

    normalized = normalize_text(question)

    general_terms = [
        "bachelor",
        "bachelor degree",
        "undergraduate",
        "ថ្នាក់បរិញ្ញាបត្រ",
    ]

    specific_department_terms = [
        "ite",
        "engineering",
        "mathematics",
        "physics",
        "department",
        "ដេប៉ាតឺម៉ង់",
        "ជំនាញ",
    ]

    asks_general = any(
        term in normalized
        for term in general_terms
    )

    has_department = any(
        term in normalized
        for term in specific_department_terms
    )

    return (
        asks_general
        and not has_department
        and is_tuition_question(question)
    )


# ============================================================
# VECTOR STORE LOADING
# ============================================================

def load_vector_store():

    global vector_store

    if not os.path.exists(
        os.path.join(VECTOR_DB_DIR, "index.faiss")
    ):

        logger.error(
            "FAISS index not found: %s",
            VECTOR_DB_DIR
        )

        vector_store = None

        return False

    try:

        vector_store = FAISS.load_local(
            VECTOR_DB_DIR,
            embeddings,
            allow_dangerous_deserialization=True
        )

        logger.info(
            "FAISS loaded. Documents: %s",
            vector_store.index.ntotal
        )

        return True

    except Exception:

        logger.exception("Failed to load FAISS")

        vector_store = None

        return False


# ============================================================
# RETRIEVAL
# ============================================================

def retrieve_context(question: str):

    global vector_store

    if vector_store is None:

        logger.warning("Vector store is not loaded.")

        return [], "", 0.0

    try:

        # Retrieve more candidates first.
        # This gives keyword matching a chance to rerank them.
        search_results = (
            vector_store.similarity_search_with_relevance_scores(
                question,
                k=15
            )
        )

        if not search_results:

            return [], "", 0.0

        ranked_results = []

        for doc, semantic_score in search_results:

            semantic_score = float(semantic_score)

            document_text = get_document_text(doc)

            lexical_score = keyword_score(
                question,
                document_text
            )

            # Hybrid ranking.
            hybrid_score = (
                0.75 * semantic_score
                + 0.25 * lexical_score
            )

            # Boost exact department/program matches.
            query_tokens = tokenize(question)

            document_tokens = tokenize(document_text)

            if query_tokens.intersection(document_tokens):

                hybrid_score += 0.03

            hybrid_score = min(hybrid_score, 1.0)

            ranked_results.append(
                (doc, hybrid_score, semantic_score, lexical_score)
            )

        ranked_results.sort(
            key=lambda item: item[1],
            reverse=True
        )

        # Debug all top results before filtering.
        logger.info(
            "\n========== TOP RETRIEVAL DOCUMENTS =========="
        )

        for i, (doc, hybrid, semantic, lexical) in enumerate(
            ranked_results[:10], 1
        ):

            logger.info(
                "\nDocument %s\n"
                "Hybrid score: %.3f\n"
                "Semantic score: %.3f\n"
                "Keyword score: %.3f\n"
                "Question: %s\n"
                "Answer: %s",
                i,
                hybrid,
                semantic,
                lexical,
                get_document_question(doc),
                get_document_answer(doc)
            )

        logger.info(
            "=============================================="
        )

        best_score = ranked_results[0][1]

        # Filter using the hybrid score.
        selected = [
            item
            for item in ranked_results
            if item[1] >= ANSWER_SCORE_THRESHOLD
        ]

        # Keep relevant documents only.
        selected = selected[:RETRIEVAL_K]

        if not selected:

            logger.warning(
                "Retrieval rejected. Best score: %.3f",
                best_score
            )

            return [], "", best_score

        # For a broad tuition question, collect multiple
        # relevant fee records instead of using one random fee.
        if is_general_bachelor_price_question(question):

            tuition_docs = []

            for doc, score, semantic, lexical in ranked_results:

                combined = get_document_text(doc).lower()

                if score < ANSWER_SCORE_THRESHOLD:
                    continue

                if any(
                    word in combined
                    for word in [
                        "tuition",
                        "fee",
                        "fees",
                        "price",
                        "cost",
                        "usd",
                        "$",
                        "ថ្លៃ",
                        "តម្លៃ",
                    ]
                ):

                    tuition_docs.append(
                        (doc, score, semantic, lexical)
                    )

            if tuition_docs:

                selected = tuition_docs[:MAX_CONTEXT_DOCUMENTS]

        # Build context.
        context_parts = []

        used_length = 0

        for i, (doc, score, semantic, lexical) in enumerate(
            selected, 1
        ):

            question_text = get_document_question(doc)

            answer_text = get_document_answer(doc)

            source_files = doc.metadata.get(
                "source_files",
                doc.metadata.get("source_file", "Unknown")
            )

            if isinstance(source_files, list):

                source_files = ", ".join(
                    str(x) for x in source_files
                )

            part = f"""
[DOCUMENT {i}]
Question: {question_text}
Answer: {answer_text}
Source: {source_files}
Relevance: {score:.3f}
"""

            if used_length + len(part) > MAX_CONTEXT_LENGTH:
                break

            context_parts.append(part)

            used_length += len(part)

        context = "\n".join(context_parts)

        logger.info("Top retrieval score: %.3f", best_score)

        logger.info("Retrieved %s documents.", len(context_parts))

        logger.info("Context length: %s", len(context))

        return selected, context, best_score

    except Exception:

        logger.exception("Retrieval error")

        return [], "", 0.0


# ============================================================
# SYSTEM PROMPT
# ============================================================

def build_system_prompt(language: str):

    if language == "Khmer":

        response_language = "Khmer"

    else:

        response_language = "English"

    return f"""
You are the RUPP Student Information Assistant.

Your responsibility is to answer questions about
Royal University of Phnom Penh (RUPP).

RESPONSE LANGUAGE:
- Answer in {response_language}.
- Follow the language used by the user.

IMPORTANT ACCURACY RULES:

1. Use the retrieved knowledge as your factual source.
2. Never invent tuition fees, GPA requirements, admission
   requirements, departments, dates or other university facts.
3. Do not mix information from different departments.
4. Always connect a price or fee to the correct department
   or program.
5. If the context gives different prices for different
   departments, keep each price separate.
6. Never present one department's price as the price
   for every bachelor program.
7. If the user asks a general question and the context
   contains several different program prices, explain
   that prices vary and ask which department they mean.
8. If the requested information is not in the context,
   politely explain that you cannot confirm it.
9. Do not claim that information is unavailable if
   relevant information is present in the context.
10. Do not invent information to make the user happy.

ANSWER STYLE:

- Be friendly, polite and natural.
- Give direct answers.
- Avoid unnecessary long introductions.
- Use bullet points when comparing information.
- Do not repeat the same information.
- Make students feel comfortable asking questions.

IMPORTANT:
The retrieved documents may contain different departments
and programs. Read each document carefully before answering.
"""


# ============================================================
# ANSWER GENERATION
# ============================================================

def generate_answer(
    question: str,
    context: str,
    language: str
) -> str:

    system_prompt = build_system_prompt(language)

    prompt = [
        SystemMessage(content=system_prompt),

        HumanMessage(
            content=f"""
Retrieved Knowledge:

{context}

Student Question:

{question}

Instructions:

Answer the student's question using the retrieved knowledge.

If the question asks about a specific department:
- Find the matching department.
- Use only that department's information.

If the question asks generally about bachelor tuition:
- List the different department prices available in the context.
- Explain that prices depend on the department.
- Ask the student which department they want to study.

If the answer is not available:
- Say that the available knowledge does not confirm it.
- Do not guess.

Give the answer now.
"""
        )
    ]

    response = llm.invoke(prompt)

    return response.content.strip()


# ============================================================
# GROUNDING CHECK
# ============================================================

def check_grounding(
    question: str,
    answer: str,
    context: str
) -> bool:

    if not ENABLE_GROUNDING_CHECK:
        return True

    if not context.strip():
        return False

    try:

        prompt = [
            SystemMessage(
                content="""
You are a strict factual consistency checker.

Compare the proposed answer with the retrieved knowledge.

Return YES if:
- Every factual claim is supported by the context.
- Prices are assigned to the correct departments.
- The answer does not confuse different programs.
- A polite clarification question is appropriate.

Return NO if:
- A price is assigned to the wrong department.
- The answer invents facts.
- The answer contradicts the context.
- Important factual claims are unsupported.

Do not reject an answer just because it uses
polite conversational wording.

Return only YES or NO.
"""
            ),

            HumanMessage(
                content=f"""
Student question:
{question}

Retrieved knowledge:
{context}

Proposed answer:
{answer}

Is the proposed answer factually supported?
"""
            )
        ]

        response = llm.invoke(prompt)

        result = response.content.strip().upper()

        passed = result.startswith("YES")

        if passed:

            rag_metrics["grounding_passed"] += 1

        else:

            rag_metrics["grounding_failed"] += 1

        logger.info(
            "Grounding: %s | response=%s",
            "PASSED" if passed else "FAILED",
            result
        )

        return passed

    except Exception:

        logger.exception("Grounding check failed")

        # Fail closed when verification cannot run.
        return False


# ============================================================
# SAFE FALLBACK
# ============================================================

def generate_smart_fallback(
    question: str,
    context: str,
    language: str
) -> str:

    rag_metrics["fallback_used"] += 1

    if context.strip():

        if language == "Khmer":

            return (
                "ខ្ញុំរកឃើញព័ត៌មានដែលអាចពាក់ព័ន្ធនឹងសំណួររបស់អ្នក "
                "ប៉ុន្តែខ្ញុំមិនទាន់អាចបញ្ជាក់ចម្លើយបានច្បាស់លាស់ទេ។ "
                "តើអ្នកអាចបញ្ជាក់ដេប៉ាតឺម៉ង់ ឬជំនាញដែលអ្នកចង់ដឹងបន្ថែមបានទេ?"
            )

        return (
            "I found some potentially relevant information, "
            "but I cannot confidently confirm the exact answer. "
            "Could you specify the department or program "
            "you are asking about?"
        )

    if language == "Khmer":

        return (
            "សូមអភ័យទោស ខ្ញុំមិនទាន់រកឃើញព័ត៌មានដែលអាចបញ្ជាក់ "
            "ចម្លើយនេះបាននៅក្នុងប្រព័ន្ធទិន្នន័យរបស់ខ្ញុំទេ។ "
            "តើអ្នកអាចបញ្ជាក់សំណួរឱ្យច្បាស់ជាងនេះបានទេ?"
        )

    return (
        "Sorry, I could not find sufficiently relevant "
        "information in the current knowledge base. "
        "Could you provide a little more detail about "
        "the department or program?"
    )


# ============================================================
# FINAL ANSWER
# ============================================================

def generate_final_answer(
    question: str,
    context: str,
    language: str
) -> str:

    if not context.strip():

        return generate_smart_fallback(
            question,
            context,
            language
        )

    try:

        answer = generate_answer(
            question,
            context,
            language
        )

        if not answer:

            return generate_smart_fallback(
                question,
                context,
                language
            )

        grounded = check_grounding(
            question,
            answer,
            context
        )

        if grounded:

            return answer

        logger.warning(
            "Answer rejected by grounding check."
        )

        # Do not return an unverified answer.
        return generate_smart_fallback(
            question,
            context,
            language
        )

    except Exception:

        logger.exception("Answer generation failed")

        return generate_smart_fallback(
            question,
            context,
            language
        )


# ============================================================
# STREAMING
# ============================================================

async def stream_response(answer: str):

    chunk_size = 30

    for i in range(0, len(answer), chunk_size):

        chunk = answer[i:i + chunk_size]

        yield f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"

        await asyncio.sleep(0.01)

    yield "data: [DONE]\n\n"


# ============================================================
# CHAT ENDPOINT
# ============================================================

@app.post("/chat")
async def chat(request: ChatRequest):

    start_time = time.time()

    rag_metrics["total_requests"] += 1

    question = (
        request.message
        or request.question
        or ""
    ).strip()

    if not question:

        raise HTTPException(
            status_code=400,
            detail="Message or question is required."
        )

    user_id = request.user_id

    language = detect_language(question)

    logger.info("Detected language: %s", language)

    logger.info("Original question: %s", question)

    # Use supplied history when available.
    history = request.history or user_histories.get(
        user_id,
        []
    )

    refined_query = await asyncio.to_thread(
        refine_query,
        question,
        history
    )

    logger.info(
        "Refined question: %s",
        refined_query
    )

    # Retrieve documents.
    results, context, score = await asyncio.to_thread(
        retrieve_context,
        refined_query
    )

    has_context = bool(context.strip())

    if has_context:

        rag_metrics["retrieval_success"] += 1

    else:

        rag_metrics["retrieval_failed"] += 1

    elapsed = time.time() - start_time

    logger.info(
        "RAG METRICS | language=%s | time=%.3fs "
        "| score=%.3f | context=%s | query=%s",
        language,
        elapsed,
        score,
        has_context,
        refined_query
    )

    if not has_context:

        logger.info(
            "No reliable context. Using fallback."
        )

    # Generate answer using original question.
    # The refined query is used only for retrieval.
    answer = await asyncio.to_thread(
        generate_final_answer,
        question,
        context,
        language
    )

    logger.info("Generated answer: %s", answer)

    # Save history.
    history.append({
        "role": "user",
        "content": question
    })

    history.append({
        "role": "assistant",
        "content": answer
    })

    user_histories[user_id] = history[-MAX_HISTORY:]

    return StreamingResponse(
        stream_response(answer),
        media_type="text/event-stream"
    )


# ============================================================
# HEALTH ENDPOINT
# ============================================================

@app.get("/health")
async def health():

    return {
        "status": "healthy",
        "model": OLLAMA_MODEL,
        "embedding_model": EMBEDDING_MODEL,
        "vector_store_loaded": vector_store is not None,
        "documents": (
            vector_store.index.ntotal
            if vector_store is not None
            else 0
        )
    }


# ============================================================
# RAG STATISTICS
# ============================================================

@app.get("/rag-stats")
async def get_rag_stats():

    return {
        "metrics": rag_metrics,
        "configuration": {
            "retrieval_k": RETRIEVAL_K,
            "answer_score_threshold": ANSWER_SCORE_THRESHOLD,
            "grounding_check": ENABLE_GROUNDING_CHECK,
            "max_context_documents": MAX_CONTEXT_DOCUMENTS,
        },
        "vector_store": {
            "loaded": vector_store is not None,
            "documents": (
                vector_store.index.ntotal
                if vector_store is not None
                else 0
            )
        }
    }


# ============================================================
# RELOAD VECTOR STORE
# ============================================================

@app.post("/reload-vector-store")
async def reload_vector_store():

    success = await asyncio.to_thread(
        load_vector_store
    )

    if not success:

        raise HTTPException(
            status_code=500,
            detail="Failed to reload vector store."
        )

    return {
        "success": True,
        "message": "Vector store reloaded successfully.",
        "documents": vector_store.index.ntotal
    }


# ============================================================
# BACKWARD COMPATIBILITY
# ============================================================

@app.post("/rebuild-vector-store")
async def rebuild_vector_store():

    # This endpoint reloads the existing index.
    # It does not rebuild the FAISS index.
    return await reload_vector_store()


# ============================================================
# FAQ ENDPOINT
# ============================================================

@app.get("/faqs")
async def get_faqs():

    if vector_store is None:

        raise HTTPException(
            status_code=503,
            detail="Vector store is not loaded."
        )

    try:

        documents = []

        docstore = vector_store.docstore._dict

        for doc in docstore.values():

            documents.append({
                "question": get_document_question(doc),
                "answer": get_document_answer(doc),
                "source": doc.metadata.get(
                    "source_file",
                    ""
                )
            })

        return {
            "total": len(documents),
            "faqs": documents
        }

    except Exception:

        logger.exception("FAQ retrieval failed")

        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve FAQs."
        )


# ============================================================
# STARTUP
# ============================================================

@app.on_event("startup")
async def startup_event():

    logger.info("Starting RUPP AI Chatbot...")

    success = await asyncio.to_thread(
        load_vector_store
    )

    if success:

        logger.info("RUPP AI Chatbot is ready.")

    else:

        logger.warning(
            "Chatbot started without a loaded FAISS index."
        )


# ============================================================
# RUN SERVER
# ============================================================

if __name__ == "__main__":

    import uvicorn

    uvicorn.run(
        "api:app",
        host="0.0.0.0",
        port=8001,
        reload=True
    )
