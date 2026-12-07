# Multimodal AI Assistant

A full-stack multimodal AI assistant built with **Next.js (TypeScript)** on the frontend and **FastAPI + PostgreSQL (`pgvector`)** on the backend.

I built this to bring together text chat, PDF question answering (with a proper RAG pipeline), image understanding/generation/editing, and voice interaction into one clean dark-mode workspace.

## Features

- **Auth & Sessions**: Google OAuth, Apple Sign-In, and Email/Password login with persistent HTTP-only cookie sessions and cross-device chat sync.
- **Chat**: Streaming responses over SSE, conversation search, rename/delete, copy, and regenerate.
- **PDF Assistant (RAG)**: Upload PDFs, extract text with PyMuPDF (with `pytesseract` OCR fallback for scanned pages), chunk with overlap, generate embeddings, and store vectors in `pgvector` with per-user isolation and page-number citations.
- **Images**:
  - Analyse uploaded or camera-captured images.
  - Generate images from prompts (enforces a rolling 3-per-24h free-tier limit on the backend; failed runs don't count).
  - Edit uploaded or previously generated images and compare original vs. edited side by side.
- **Voice Mode**: Dedicated voice screen with a live Web Audio API (`AnalyserNode`) orb that reacts to microphone input, plus speech-to-text and text-to-speech.

## Stack

- **Frontend**: Next.js 15, React 19, TypeScript, Tailwind CSS
- **Backend**: Python 3.10+, FastAPI, SQLAlchemy (async), PyMuPDF, Pillow
- **Database**: PostgreSQL 16 + `pgvector`
- **Storage**: Local disk (dev) or S3-compatible object storage (prod)

## Getting Started

### 1. Environment Variables

Backend (`backend/.env`):
```bash
cp backend/.env.example backend/.env
```
Fill in `DATABASE_URL`, `SECRET_KEY`, and your AI provider key (`GEMINI_API_KEY` or `OPENAI_API_KEY`). Add `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` and Apple keys if you want OAuth enabled.

Frontend (`frontend/.env.local`):
```bash
cp frontend/.env.example frontend/.env.local
```

### 2. Run with Docker Compose

```bash
docker compose up --build
```
- Frontend: `http://localhost:3000`
- Backend API & Swagger docs: `http://localhost:8000/docs`

### 3. Run Locally (Without Docker)

**Backend**
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

**Frontend**
```bash
cd frontend
npm install
npm run dev
```

## Tests

```bash
cd backend
pytest -v
```
