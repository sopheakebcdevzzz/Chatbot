# RUPP AI Chatbot 🎓

An AI-powered chatbot for the **Royal University of Phnom Penh (RUPP)**. It helps students find information about university departments, academic programs, tuition fees, admissions, and other university-related topics.

The project uses a React frontend, FastAPI backend, Ollama local AI models, LangChain, and FAISS vector database.

---

## 🚀 Technology Stack

### Frontend
- React.js
- Vite
- React Markdown
- JavaScript
- CSS

### Backend
- Python 3.12
- FastAPI
- Uvicorn
- LangChain

### AI Models
- Qwen 2.5 7B — Chat model
- Nomic Embed Text — Embedding model
- Ollama — Local AI model runtime

### Vector Database
- FAISS — Semantic search and document retrieval
- JSON — Knowledge base storage

---

## 📁 Project Structure

```text
Chatbot/
│
├── api.py
├── build_vector.py
├── requirements.txt
├── README.md
├── .gitignore
│
├── json_data/
│   ├── facult_egineer/
│   ├── facult_edu/
│   ├── facult_development/
│   └── ...
│
├── current_vectorDB/
│   ├── index.faiss
│   └── index.pkl
│
└── frontend/
    ├── package.json
    ├── package-lock.json
    ├── index.html
    ├── public/
    │   ├── Royal_University_of_Phnom_Penh.html
    │   └── message-dots-2_36W.png
    │
    └── src/
        ├── App.jsx
        ├── App.css
        ├── ChatbotPopup.jsx
        └── ChatbotPopup.css
```

*Note: This is the expected project structure. Adjust folder names to match your actual repository.*

---

# 💻 Installation on a New Ubuntu Computer

## 1. Install Git

```bash
sudo apt update

sudo apt install git -y
```

Check Git:

```bash
git --version
```

## 2. Clone the Repository

```bash
mkdir -p ~/dev

cd ~/dev

git clone https://github.com/sopheakebcdevzzz/Chatbot.git

cd Chatbot
```

## 3. Install Python

Install Python and virtual environment tools:

```bash
sudo apt install python3 python3-pip python3-venv -y
```

Check Python:

```bash
python3 --version
```

Python 3.12 is recommended.

## 4. Create Python Virtual Environment

From the project root:

```bash
python3 -m venv venv

source venv/bin/activate
```

Upgrade pip:

```bash
pip install --upgrade pip
```

## 5. Install Backend Dependencies

```bash
pip install -r requirements.txt
```

If `requirements.txt` does not exist, generate it on the original computer:

```bash
pip freeze > requirements.txt
```

Commit and push it to GitHub.

---

# 🤖 Install Ollama

Ollama runs the AI models locally.

Official website:

https://ollama.com/

Install on Ubuntu:

```bash
curl -fsSL https://ollama.com/install.sh | sh
```

Check Ollama:

```bash
ollama --version
```

## Download AI Models

Download the chat model:

```bash
ollama pull qwen2.5:7b
```

Download the embedding model:

```bash
ollama pull nomic-embed-text
```

Check installed models:

```bash
ollama list
```

Expected models:

```text
qwen2.5:7b
nomic-embed-text
```

Make sure the Ollama service is running:

```bash
sudo systemctl status ollama
```

---

# 🗄️ FAISS Vector Database

The chatbot uses FAISS to retrieve relevant information from JSON knowledge files.

## Option 1: Use Existing FAISS Database

If your GitHub repository includes:

```text
current_vectorDB/
├── index.faiss
└── index.pkl
```

The backend can load the existing vector database.

## Option 2: Rebuild FAISS Database

If you did not upload the FAISS database, rebuild it from your JSON data.

Make sure Ollama is running and the embedding model is installed.

From the project root:

```bash
python build_vector.py
```

The generated database should contain:

```text
current_vectorDB/
├── index.faiss
└── index.pkl
```

**Important:** The actual output location and command depend on the implementation of `build_vector.py`.

Do not rebuild the database unless needed. You can reuse an existing compatible FAISS database.

---

# ⚙️ Backend Configuration

The backend uses FastAPI.

## Start FastAPI

From the project root:

```bash
cd ~/dev/Chatbot

source venv/bin/activate

python3 -m uvicorn api:app --host 0.0.0.0 --port 8001 --reload
```

Backend address:

```text
http://localhost:8001
```

Health check:

```bash
curl http://localhost:8001/health
```

API documentation:

```text
http://localhost:8001/docs
```

---

# 🌐 Frontend Configuration

The frontend uses React and Vite.

## 1. Install Node.js and npm

Install a supported Node.js LTS version.

Official website:

https://nodejs.org/

Check versions:

```bash
node --version

npm --version
```

## 2. Install Frontend Dependencies

```bash
cd ~/dev/Chatbot/frontend

npm install
```

## 3. Configure Environment Variables

Create `.env` inside the frontend directory:

```bash
nano .env
```

Add:

```env
VITE_API_URL=http://localhost:8001
```

Save the file.

## 4. Start React Frontend

```bash
npm run dev
```

Open:

```text
http://localhost:5173
```

---

# ▶️ Running the Complete Application

You need two terminals.

### Terminal 1: Backend

```bash
cd ~/dev/Chatbot

source venv/bin/activate

python3 -m uvicorn api:app --host 0.0.0.0 --port 8001 --reload
```

### Terminal 2: Frontend

```bash
cd ~/dev/Chatbot/frontend

npm run dev
```

Open the frontend:

```text
http://localhost:5173
```

The chatbot should now be ready.

---

# 🔄 Updating the Project from GitHub

When you update your project from another computer, use:

```bash
cd ~/dev/Chatbot

git pull origin main
```

Update backend dependencies:

```bash
source venv/bin/activate

pip install -r requirements.txt
```

Update frontend dependencies:

```bash
cd frontend

npm install
```

If the JSON knowledge base changes and you need to regenerate FAISS, run the vector-building script.

---

# 📤 Push Changes to GitHub

After making changes:

```bash
cd ~/dev/Chatbot

git add .

git commit -m "Update RUPP chatbot"

git push origin main
```

GitHub repository:

https://github.com/sopheakebcdevzzz/Chatbot

---

# 🔐 Important GitHub Security

Do not push sensitive or unnecessary files.

Recommended `.gitignore`:

```gitignore
# Python
venv/
.venv/
__pycache__/
*.pyc

# Node
node_modules/
dist/

# Environment variables
.env
.env.*

# Logs
*.log

# IDE
.vscode/
.idea/
```

Keep `.env.example` in GitHub to document required environment variables.

Do not upload:
- Passwords
- API keys
- Private credentials
- Personal access tokens

Keep your JSON knowledge base and `build_vector.py` in GitHub if they are intended to be shared with the project.

FAISS files are optional because the vector database can be regenerated from the JSON data.

---

# 🧠 Chatbot Workflow

```text
                 Student
                    |
                    v
              React Frontend
                    |
                    v
                FastAPI
                    |
                    v
           Conversation History
                    |
                    v
            Query Processing
                    |
                    v
             FAISS Retrieval
                    |
                    v
            Relevant JSON Data
                    |
                    v
             Ollama / Qwen
                    |
                    v
             Generated Answer
                    |
                    v
               Student
```

---

# 🛠️ Troubleshooting

### Backend cannot connect to Ollama

Check the service:

```bash
sudo systemctl status ollama
```

Check available models:

```bash
ollama list
```

### FAISS database not found

Check:

```bash
ls -lh current_vectorDB/
```

If the database is missing, rebuild it from your JSON files.

### Frontend cannot connect to backend

Check FastAPI:

```bash
curl http://localhost:8001/health
```

Check frontend `.env`:

```env
VITE_API_URL=http://localhost:8001
```

Restart Vite after changing environment variables.

### Missing Python packages

```bash
source venv/bin/activate

pip install -r requirements.txt
```

### Missing frontend packages

```bash
cd frontend

npm install
```

---

# 📌 Future Improvements

- Better conversation memory
- Improved semantic and keyword retrieval
- Khmer and English language support
- More accurate answer validation
- Source document tracking
- Persistent chat history
- Docker deployment
- CI/CD deployment with Kubernetes

---

## 👨‍💻 Developer

**RUPP AI Chatbot**

GitHub: https://github.com/sopheakebcdevzzz/Chatbot

Built with React, FastAPI, Ollama, LangChain, and FAISS.
