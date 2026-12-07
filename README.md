# Multimodal AI Assistant

A production-oriented, full-stack multimodal AI assistant inspired by ChatGPT with a dark-first futuristic visual identity (`#151419` near-black charcoal, `#211F28` secondary dark, `#A99AE5` lavender, `#91B5D2` powder blue).

## Capabilities

1. **Welcome & Authentication**:
   - Central realistic 3D AI robot with 6 smoothly orbiting capability icons (respects `prefers-reduced-motion`).
   - Official **Google OAuth 2.0**, **Apple Sign-In**, and **Email + Password** authentication with persistent HTTP-only cookie sessions, account switching, and cross-device conversation sync.
2. **Main Chat Interface**:
   - Collapsible sidebar (desktop/tablet) + mobile drawer with New Chat, Search Conversations, Rename, Delete with confirmation, Settings, and User Account.
   - Server-Sent Events (SSE) streaming responses, Markdown rendering, Copy, and Regenerate.
3. **PDF Assistant (Real RAG Pipeline)**:
   - Upload PDFs with status tracking (`uploading`, `extracting_text`, `processing`, `generating_embeddings`, `ready`, `failed`).
   - PyMuPDF text extraction + `pytesseract` OCR fallback for scanned PDFs -> text cleaning -> semantic chunking with configurable size/overlap -> embeddings -> PostgreSQL + `pgvector` storage with strict per-user isolation.
   - Retrieval + lexical reranking + grounded LLM Q&A with page-number citations and answer styles (`Standard`, `Simple`, `Exam Answer`, `Revision Notes`, `Chapter Summary`).
4. **Image Understanding, Generation & Editing**:
   - Vision Q&A on uploaded or camera-captured images.
   - Image generation with a **backend-enforced free-tier limit of 3 successful generations per rolling 24-hour window** (failed generations do not count).
   - Image editing on uploaded or previously generated images with Original vs. Edited comparison.
5. **Voice Assistant**:
   - Dedicated near-black voice screen with a central **audio-level-reactive glowing orb** driven by Web Audio API (`AnalyserNode`), Speech-to-Text, AI response, and Text-to-Speech.

---

## Project Structure

```text
pdf chatbot/
├── backend/
│   ├── app/
│   │   ├── core/          # Config, database (Postgres + pgvector), security, rate limiting
│   │   ├── models/        # 14 SQLAlchemy PostgreSQL tables
│   │   ├── routers/       # /auth, /users, /conversations, /messages, /files, /pdf, /rag, /images, /voice, /usage, /settings
│   │   ├── schemas/       # Pydantic request/response schemas
│   │   └── services/      # Storage, AI providers, embeddings, PDF/OCR, RAG, image gen/edit, voice, usage
│   ├── tests/             # Pytest integration suite
│   ├── .env.example
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── public/images/     # Central 3D AI robot asset
│   ├── src/
│   │   ├── app/           # Next.js App Router pages & design system
│   │   ├── components/    # RobotOrbitHero, WelcomeAuthScreen, ChatWorkspace, VoiceAssistantModal, SettingsModal
│   │   └── lib/           # API client & TypeScript types
│   ├── .env.example
│   └── Dockerfile
└── docker-compose.yml
```

---

## Quick Start (Docker Compose)

1. Copy `backend/.env.example` to `backend/.env` and fill in your credentials (`SECRET_KEY`, `GEMINI_API_KEY` or `OPENAI_API_KEY`, and optionally `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET` and Apple Sign-In keys).
2. Copy `frontend/.env.example` to `frontend/.env.local`.
3. Run:
   ```bash
   docker compose up --build
   ```
4. Open `http://localhost:3000` (Frontend) and `http://localhost:8000/docs` (FastAPI Swagger).

## Local Development (Without Docker)

### Backend
```bash
cd backend
cp .env.example .env
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

## Running Tests

```bash
cd backend
pytest -v
```
