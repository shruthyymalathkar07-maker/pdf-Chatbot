# PDF & Multimodal Chatbot

A full-stack AI assistant built with Next.js and FastAPI. It supports regular chat, PDF question-answering using a RAG pipeline, image analysis, image generation/editing, and voice input/output.

## Features

- **Authentication**: Google OAuth, Apple Sign-In, and email/password login with persistent sessions.
- **Chat**: Streaming responses, conversation history, search, rename, delete, copy, and regenerate.
- **PDF Q&A (RAG)**: Upload PDFs, extract text (with OCR fallback for scanned pages), chunk and embed into PostgreSQL (`pgvector`), and ask questions with page-level source citations.
- **Images**: Upload or capture images to ask questions about them, generate new images (limited to 3 per 24 hours per user on the free tier), and edit existing or generated images.
- **Voice Mode**: Microphone input with an audio-reactive UI, speech-to-text, and optional text-to-speech replies.

## Stack

- **Frontend**: Next.js (App Router), TypeScript, Tailwind CSS
- **Backend**: Python, FastAPI, SQLAlchemy (async)
- **Database**: PostgreSQL with `pgvector`
- **Storage**: Local disk (dev) or S3-compatible object storage

## Project Layout

- `backend/` — FastAPI app, database models, RAG pipeline, AI service wrappers, and pytest suite
- `frontend/` — Next.js app, UI components, and API client
- `docker-compose.yml` — Postgres (`pgvector`), backend, and frontend services

## Setup

### 1. Environment variables

Copy the example env files and add your own keys:

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```

In `backend/.env`, set at minimum:
- `DATABASE_URL`
- `SECRET_KEY`
- `GEMINI_API_KEY` or `OPENAI_API_KEY` (depending on which provider you use)
- Optional OAuth keys if enabling Google or Apple sign-in (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `APPLE_CLIENT_ID`, etc.)

### 2. Run with Docker

```bash
docker compose up --build
```

- Frontend: `http://localhost:3000`
- Backend API docs: `http://localhost:8000/docs`

### 3. Run locally without Docker

**Backend:**

```bash
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

**Frontend:**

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
