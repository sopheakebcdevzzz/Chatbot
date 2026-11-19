from langchain_community.vectorstores import FAISS
from langchain_ollama import OllamaEmbeddings

# Initialize embeddings (must be same as used during saving)
#embedding_function = OllamaEmbeddings(model="llama3.1")
embedding_function = OllamaEmbeddings(model="nomic-embed-text")

# Load FAISS index from local storage
vectorstore = FAISS.load_local(
    folder_path="./current_vectorDB",
    embeddings=embedding_function,
    index_name="index" , # default name
     allow_dangerous_deserialization=True
)

# Access stored documents
stored_docs = vectorstore.docstore._dict  # internal dictionary

# Print each document
for i, doc in stored_docs.items():
    print(f"Document {i}:")
    print(f"  Question: {doc.page_content}")
    print(f"  Answer: {doc.metadata.get('answer', 'No answer')}")
    print("-" * 60)

print("total doc=", len(stored_docs))