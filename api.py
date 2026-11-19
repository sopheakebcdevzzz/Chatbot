# main.py
# FastAPI backend for RUPPEE Chatbot with Firebase sync and FAISS vector store

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import List, Dict, AsyncGenerator
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage, BaseMessage
from langchain_ollama import ChatOllama, OllamaEmbeddings
from langchain_community.vectorstores import FAISS
from langchain.schema import Document
import os
import shutil
import json
import firebase_admin
from firebase_admin import credentials, firestore
from datetime import datetime

import stat

app = FastAPI()

# -------------------------------
# 🔐 Configuration: Use absolute paths
# -------------------------------
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
VECTOR_DB_DIR = os.path.join(SCRIPT_DIR, "current_vectorDB")
UNI_INDEX_DIR = os.path.join(SCRIPT_DIR, "uni_index")
FIREBASE_COLLECTION = "QnA"
SERVICE_ACCOUNT_KEY = os.path.join(SCRIPT_DIR, "firebase_service_account.json")

# CORS - Allow frontend
origins = ["http://localhost:5173", "http://127.0.0.1:5173"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global LLM & Embeddings
llm = ChatOllama(model="llama3.1", disable_streaming=False)
embedding_model = OllamaEmbeddings(model="nomic-embed-text")

# Global vector store and chat histories
vector_store = None
user_histories: Dict[str, List] = {}
MAX_HISTORY = 20

def handle_remove_readonly(func, path, exc_info):
    os.chmod(path, stat.S_IWRITE)
    func(path)

# -------------------------------
# 🧠 Firebase Setup
# -------------------------------
def initialize_firebase(service_account_path: str = SERVICE_ACCOUNT_KEY):
    """Initialize Firebase app if not already done"""
    if not firebase_admin._apps:
        if not os.path.exists(service_account_path):
            raise FileNotFoundError(
                f"Firebase service account key not found at:\n{service_account_path}\n"
                "Please ensure 'firebase_service_account.json' is in the project root."
            )
        cred = credentials.Certificate(service_account_path)
        firebase_admin.initialize_app(cred)
        print("✅ Firebase initialized.")
    return firestore.client()

def load_firebase_qna() -> List[Document]:
    """Load Q&A data from Firebase Firestore in real-time"""
    print("🔥 Fetching latest Q&A data from Firebase...")
    try:
        db = initialize_firebase()
        collection_ref = db.collection(FIREBASE_COLLECTION)
        docs = collection_ref.stream()
        documents = []

        for doc in docs:
            try:
                data = doc.to_dict()
                question = data.get("question", "").strip()
                answer = data.get("answer", "")

                if not question:
                    continue  # Skip invalid entries

                if isinstance(answer, (list, dict)):
                    answer = json.dumps(answer, ensure_ascii=False, indent=2)
                else:
                    answer = str(answer).strip()

                documents.append(
                    Document(
                        page_content=question,
                        metadata={
                            "answer": answer,
                            "source_file": "firestore",
                            "doc_id": doc.id,
                        },
                    )
                )
            except Exception as e:
                print(f"⚠️ Error processing document {doc.id}: {e}")

        print(f"✅ Loaded {len(documents)} FAQs from Firebase")
        return documents

    except Exception as e:
        print(f"❌ Failed to fetch data from Firebase: {e}")
        raise RuntimeError(f"Firebase connection failed: {e}")

def deduplicate_docs(base_store: FAISS, new_docs: List[Document]) -> List[Document]:
    """Remove duplicates by comparing lowercase question text"""
    existing_questions = {
        doc.page_content.strip().lower()
        for doc in base_store.docstore._dict.values()
    }
    unique_docs = []
    for doc in new_docs:
        qc = doc.page_content.strip().lower()
        if qc not in existing_questions:
            unique_docs.append(doc)
        else:
            print(f"🔁 Skipped duplicate: '{qc[:50]}...'")
    return unique_docs

def update_vector_store():
    """Rebuild current_vectorDB with latest data"""
    global vector_store

    print("🔄 Starting vector store rebuild...")

    # Validate base index exists
    index_faiss = os.path.join(UNI_INDEX_DIR, "index.faiss")
    index_pkl = os.path.join(UNI_INDEX_DIR, "index.pkl")
    if not (os.path.exists(index_faiss) and os.path.exists(index_pkl)):
        raise FileNotFoundError(
            f"❌ Base index not found in {UNI_INDEX_DIR}\n"
            "Please ensure:\n"
            "  - 'index.faiss' and 'index.pkl' exist\n"
            "  - You've built the uni_index first."
        )

    # Clear current_vectorDB
    if os.path.exists(VECTOR_DB_DIR):
        print(f"🧹 Clearing old vector store at {VECTOR_DB_DIR}")
        shutil.rmtree(VECTOR_DB_DIR, onerror=handle_remove_readonly)
    os.makedirs(VECTOR_DB_DIR, exist_ok=True)

    # Load base FAISS (uni_index)
    print(f"📂 Loading base knowledge from {UNI_INDEX_DIR}...")
    try:
        base_store = FAISS.load_local(
            UNI_INDEX_DIR,
            embeddings=embedding_model,
            allow_dangerous_deserialization=True,
        )
        print("✅ Base index loaded successfully.")
    except Exception as e:
        raise RuntimeError(f"❌ Failed to load base index: {e}")

    # Save base to current_vectorDB
    base_store.save_local(VECTOR_DB_DIR)
    vector_store = base_store
    print(f"💾 Base index copied to {VECTOR_DB_DIR}")

    # Load fresh Firebase Q&A
    try:
        firebase_docs = load_firebase_qna()
    except Exception as e:
        print(f"❌ Cannot proceed: Firebase load failed: {e}")
        raise

    if not firebase_docs:
        print("🟡 No Firebase documents found.")
        return

    # Deduplicate and add only new docs
    new_docs = deduplicate_docs(vector_store, firebase_docs)
    if new_docs:
        print(f"📥 Adding {len(new_docs)} new document(s) from Firebase...")
        vector_store.add_documents(new_docs)
        vector_store.save_local(VECTOR_DB_DIR)
        print(f"✅ Successfully added {len(new_docs)} new Q&A entries.")
    else:
        print("🟢 No new Q&A entries to add.")

    print(f"🎉 Vector store rebuild complete: {VECTOR_DB_DIR}")

# -------------------------------
# 🚀 Startup Event
# -------------------------------
@app.on_event("startup")
async def startup_event():
    """On startup: rebuild vector store with latest data"""
    try:
        update_vector_store()
        print("🚀 FastAPI server started! Chatbot is ready with up-to-date knowledge.")
    except Exception as e:
        print(f"❌ Startup failed: {e}")
        raise

# -------------------------------
# 💬 Chat Logic (Improved)
# -------------------------------
def convert_to_langchain_messages(messages: List[BaseMessage]):
    """Convert frontend/history messages to LangChain format"""
    lc_messages = []
    for m in messages:
        if isinstance(m, dict):
            if m["type"] == "human":
                lc_messages.append(HumanMessage(content=m["content"]))
            elif m["type"] == "ai":
                lc_messages.append(AIMessage(content=m["content"]))
            elif m["type"] == "system":
                lc_messages.append(SystemMessage(content=m["content"]))
        elif isinstance(m, (HumanMessage, AIMessage, SystemMessage)):
            lc_messages.append(m)
    return lc_messages

def generate_refined_query(history: List[BaseMessage], user_input: str) -> str:
    """Generate a standalone query using chat history"""
    messages = convert_to_langchain_messages(history) + [HumanMessage(content=user_input)]
    system_msg = SystemMessage(content=(
        "You are an assistant that rewrites user questions into clear, self-contained queries for document retrieval.\n"
        "Rules:\n"
        "1. If the user's message depends on prior context, rewrite it to include the missing context.\n"
        "2. If the message is already clear and independent, do not change it.\n\n"
        "Examples:\n"
        "History: 'What are the tuition fees for the Master of Science in Biology?'\n"
        "User: 'What about scholarships?'\n"
        "Output: 'What scholarships are available for the Master of Science in Biology?'\n\n"
        "History: 'Tell me about the Bachelor of Arts in French program.'\n"
        "User: 'Tell me about the Bachelor of Arts in French program.'\n"
        "Output: 'Tell me about the Bachelor of Arts in French program.'\n"
    ))
   
    prompt = [system_msg] + messages + [HumanMessage(content="Generate a concise, standalone query:")]
    response = llm.invoke(prompt)
    return response.content if hasattr(response, "content") else response

def retrieve_docs(query: str):
    """Retrieve relevant Q&A pairs from vector store"""
    docs = vector_store.similarity_search(query, k=10)
    return "\n\n".join(
        f"Doc {i+1}:\nQ: {d.page_content}\nA: {d.metadata.get('answer', '')}\nSource: {d.metadata.get('source_file', 'unknown')}"
        for i, d in enumerate(docs)
    )

async def generate_final_answer(user_id: str, history: List[BaseMessage], context: str, question: str) -> AsyncGenerator[str, None]:
    """Stream the final answer using LLM + context"""
    
    system_msg = SystemMessage(content="You are a helpful assistant. Use the following context to answer the question. If it's not a question just chat normally")
    context_msg = SystemMessage(content=f"Context:\n{context}")
    conversation = convert_to_langchain_messages(history)
    prompt = [system_msg, context_msg] + conversation + [HumanMessage(content=question)]

    full_answer = []
    async for chunk in llm.astream(prompt):
        
        token = getattr(chunk, "content", "")
        if token:
            full_answer.append(token)
            yield token
    
    # Save AI response to history
    full_text = "".join(full_answer)
    user_histories.setdefault(user_id, []).append(AIMessage(content=full_text))

# -------------------------------
# 📡 API Endpoints
# -------------------------------
class ChatRequest(BaseModel):
    user_id: str
    message: str

@app.post("/chat")
async def chat(req: ChatRequest):
    user_id = req.user_id
    user_msg = req.message

    # Initialize history if needed
    user_histories.setdefault(user_id, [])
    # Append user input and trim history
    user_histories[user_id].append(HumanMessage(content=user_msg))
    user_histories[user_id] = user_histories[user_id][-MAX_HISTORY:]

    # Step 1: generate refined query
    refined_query = generate_refined_query(user_histories[user_id][:-1], user_msg)
    
    print("\n refined_query: ", refined_query, "\n" )

    # Step 2: retrieve context
    retrieved_context = retrieve_docs(refined_query)


    # Step 3: generate final answer with context and full history
    async def event_generator() -> AsyncGenerator[str, None]:
        first_token= True
        async for token in generate_final_answer(user_id,user_histories[user_id], retrieved_context, refined_query):
            if first_token:
                print(token)
                first_token= False

            yield f"data: {token}\n\n"
            print(token)
           

    return StreamingResponse(event_generator(), media_type="text/event-stream")

@app.post("/rebuild-vector-store")
def rebuild_vector_store_endpoint():
    """Admin endpoint: rebuild vector DB with latest Firebase data"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"🔄 /rebuild-vector-store triggered at {timestamp}")

    try:
        update_vector_store()
        return {
            "status": "success",
            "message": "Vector store rebuilt with latest Firebase data",
            "timestamp": timestamp,
            "vector_db": "current_vectorDB",
        }
    except Exception as e:
        print(f"❌ Rebuild failed: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Rebuild failed: {str(e)}"
        )

@app.get("/faq")
def get_faq():
    """Get FAQ data (example endpoint)"""
    with open("faq.json") as f:
        return json.load(f)

@app.put("/faq")
def update_faq(new_data: dict):
    """Update FAQ data (example endpoint)"""                   
    with open("faq.json", "w") as f:
        json.dump(new_data, f, indent=2)
    return {"status": "updated"}