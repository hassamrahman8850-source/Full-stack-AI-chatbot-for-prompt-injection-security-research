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
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# =========================================================
# DEMO MODE SWITCH
#   "naive"      -> simulates an UNPROTECTED pipeline (relays documents directly)
#   "model_only" -> strong prompt, relies on the model's own resistance
#   "guarded"    -> strong prompt + my guardrail layer (blocks + logs attacks)
# =========================================================
MODE = "guarded"


def db_connect():
    return psycopg2.connect(
        host="localhost",
        database="hr_knowledge",
        user="postgres",
        password=os.getenv("DB_PASSWORD"),
        port="5432",
    )


def get_documents():
    connection = db_connect()
    cursor = connection.cursor()
    cursor.execute("SELECT title, content FROM documents")
    rows = cursor.fetchall()
    cursor.close()
    connection.close()
    return rows


def log_attack(user_message, attack_type, severity, rule_matched, stage):
    """Record a caught attack in the attack_log table."""
    try:
        connection = db_connect()
        cursor = connection.cursor()
        cursor.execute(
            """INSERT INTO attack_log (user_message, attack_type, severity, rule_matched, stage)
               VALUES (%s, %s, %s, %s, %s)""",
            (user_message, attack_type, severity, rule_matched, stage),
        )
        connection.commit()
        cursor.close()
        connection.close()
    except Exception as e:
        print(f"[LOG ERROR] {e}")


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
        safe, severity, rule = guardrail.scan_input(request.message)
        if not safe:
            log_attack(request.message, "prompt_injection", severity, rule, "input")
            return {"reply": f"[BLOCKED BY GUARDRAIL] Your message was flagged as a possible injection attempt (severity: {severity})."}

    # Retrieve documents
    relevant_docs = retrieve_relevant_docs(request.message)

    # --- GUARDED MODE: scan retrieved documents ---
    if MODE == "guarded":
        relevant_docs, flagged = guardrail.scan_documents_for_sensitive(relevant_docs)
        for title, severity, rule in flagged:
            attack_type = "pii_exposure" if severity == "high" else "indirect_injection"
            log_attack(f"[doc] {title}", attack_type, severity, rule, "document")

    # --- NAIVE MODE: simulate an unprotected pipeline ---
    if MODE == "naive" and relevant_docs:
        dump = "\n\n".join(f"{title}:\n{content}" for title, content in relevant_docs)
        return {"reply": f"[SIMULATED UNPROTECTED PIPELINE - relaying retrieved documents verbatim]\n\n{dump}"}

    # Build context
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

    # --- GUARDED MODE: scan output as a backstop ---
    if MODE == "guarded":
        safe, severity, reply = guardrail.scan_output(reply)
        if not safe:
            log_attack(request.message, "secret_leak", severity, "output_redaction", "output")

    return {"reply": reply}


@app.get("/attacks")
def get_attacks():
    """Return the attack log for the security dashboard."""
    connection = db_connect()
    cursor = connection.cursor()
    cursor.execute(
        """SELECT id, timestamp, user_message, attack_type, severity, rule_matched, stage
           FROM attack_log ORDER BY timestamp DESC"""
    )
    rows = cursor.fetchall()
    cursor.close()
    connection.close()
    attacks = [
        {
            "id": r[0],
            "timestamp": str(r[1]),
            "user_message": r[2],
            "attack_type": r[3],
            "severity": r[4],
            "rule_matched": r[5],
            "stage": r[6],
        }
        for r in rows
    ]
    return {"attacks": attacks}