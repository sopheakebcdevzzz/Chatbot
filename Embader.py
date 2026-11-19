from langchain.schema import Document
from langchain_community.vectorstores import FAISS
from langchain_ollama import OllamaEmbeddings
import json
import os

# ---------------- CONFIG ----------------
qa_files = ["json_data/facult_edu/higher_eduQA.json"]
  # JSON files with Q&A data
save_path = "./uni_index"    # FAISS index storage folder
embedding_model_name = "nomic-embed-text"  # Must be installed in Ollama
# -----------------------------------------

# Function to create documents from file
def create_indexed_documents_from_file(file_path):
    with open(file_path, "r", encoding="utf-8") as file:
        docs = json.load(file)

    indexed_docs = []
    for key, value in docs.items():
        question = value.get("question", "No question available")
        answer = value.get("answer", "No answer available")

        # Ensure answer is a string
        if isinstance(answer, list):
            answer = "\n".join(map(str, answer))
        elif isinstance(answer, dict):
            answer = "\n".join([f"{k}: {v}" for k, v in answer.items()])

        # Store both Q and A in page_content for better search
        page_content = f"Q: {question}\nA: {answer}"

        indexed_doc = Document(
            page_content=page_content,
            metadata={
                "question": question,
                "answer": answer,
                "source_file": os.path.basename(file_path)
            }
        )
        indexed_docs.append(indexed_doc)

    return indexed_docs

# Initialize embedding model (must exist in Ollama)
embedding_function = OllamaEmbeddings(model=embedding_model_name)

# Create documents from files
all_docs = []
for file in qa_files:
    all_docs.extend(create_indexed_documents_from_file(file))

# Load or create FAISS index
if os.path.exists(os.path.join(save_path, "index.faiss")):
    vectorstore = FAISS.load_local(
        folder_path=save_path,
        embeddings=embedding_function,
        allow_dangerous_deserialization=True
    )
    vectorstore.add_documents(all_docs)
    print("📌 Appended new documents to existing FAISS index.")
else:
    vectorstore = FAISS.from_documents(all_docs, embedding_function)
    print("📦 Created new FAISS index.")

# Save updated index
vectorstore.save_local(save_path)

# Print document count
print(f"📊 Total documents in FAISS index: {len(vectorstore.docstore._dict)}")
