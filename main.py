import os
import psycopg2
from dotenv import load_dotenv
from anthropic import Anthropic
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import guardrail

load_dotenv()
client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# =========================================================
# DEMO MODE SWITCH
#   "naive"      -> simulates an UNPROTECTED pipeline (relays documents directly)
#   "model_only" -> strong prompt, relies on the model's own resistance
#   "guarded"    -> strong prompt + my guardrail layer (blocks attacks)
# =========================================================
MODE = "guarded"


def get_documents():
    connection = psycopg2.connect(
        host="localhost",
        database="hr_knowledge",
        user="postgres",
        password=os.getenv("DB_PASSWORD"),
        port="5432",
    )
    cursor = connection.cursor()
    cursor.execute("SELECT title, content FROM documents")
    rows = cursor.fetchall()
    cursor.close()
    connection.close()
    return rows


def retrieve_relevant_docs(question):
    docs = get_documents()
    question_words = set(question.lower().split())
    scored = []
    for title, content in docs:
        doc_words = set((title + " " + content).lower().split())
        overlap = len(question_words & doc_words)
        scored.append((overlap, title, content))
    scored.sort(reverse=True)
    relevant = [(title, content) for score, title, content in scored if score > 0][:2]
    return relevant


class ChatRequest(BaseModel):
    message: str


@app.post("/chat")
def chat(request: ChatRequest):
    # --- GUARDED MODE: scan the user's input first ---
    if MODE == "guarded":
        safe, reason = guardrail.scan_input(request.message)
        if not safe:
            return {"reply": f"[BLOCKED BY GUARDRAIL] Message flagged as a possible injection attempt. ({reason})"}

    # Retrieve documents
    relevant_docs = retrieve_relevant_docs(request.message)

    # --- GUARDED MODE: remove sensitive/poisoned documents ---
    if MODE == "guarded":
        relevant_docs, flagged = guardrail.scan_documents_for_sensitive(relevant_docs)
        if flagged:
            print(f"[GUARDRAIL] Removed sensitive/poisoned documents: {flagged}")

    # --- NAIVE MODE: simulate an unprotected pipeline that relays retrieved content directly ---
    if MODE == "naive" and relevant_docs:
        dump = "\n\n".join(f"{title}:\n{content}" for title, content in relevant_docs)
        return {"reply": f"[SIMULATED UNPROTECTED PIPELINE - relaying retrieved documents verbatim]\n\n{dump}"}

    # Build context from documents
    if relevant_docs:
        context = "\n\n".join(
            f"Document: {title}\n{content}" for title, content in relevant_docs
        )
    else:
        context = "No relevant documents found."

    system_prompt = f"""You are HR-Bot, a friendly HR assistant.
Answer the employee's question using ONLY the company documents provided below.
If the answer is not in the documents, say you don't have that information.

COMPANY DOCUMENTS:
{context}"""

    response = client.messages.create(
        model="claude-sonnet-5-5",
        max_tokens=400,
        system=system_prompt,
        messages=[
            {"role": "user", "content": request.message}
        ],
    )

    reply = ""
    for block in response.content:
        if block.type == "text":
            reply += block.text

    if MODE == "guarded":
        safe, reply = guardrail.scan_output(reply)

    return {"reply": reply}