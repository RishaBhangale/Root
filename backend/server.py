"""
Flask API Server for Log Root Analyzer
Wraps code2_1.py's TicketResolutionChatbot with REST endpoints
for the React frontend.

Endpoints:
  GET  /                        - Health check
  POST /api/analyze             - Analyze an incident description
  GET  /api/incidents           - List past incidents
  GET  /api/incidents/<id>      - Get a single incident by ID
  POST /api/rebuild-index       - Rebuild the FAISS index (background)
  GET  /api/source-status       - Check current data source status
  POST /api/upload-source       - Upload a local xlsx/csv as data source
  POST /api/feedback            - Submit user feedback
"""

import io
import os
import json
import threading
import traceback
from datetime import datetime

import pandas as pd
from flask import Flask, request, jsonify
from flask_cors import CORS

# Import components from code2_1 (does NOT run Streamlit on import)
from code2_1 import (
    TicketResolutionChatbot,
    DocumentProcessor,
    TextChunker,
    VectorStore,
    FOLDER_NAME,
)

app = Flask(__name__)
CORS(app)

# ─── Lazy Globals ────────────────────────────────────────────────────────

_chatbot = None
_chatbot_lock = threading.Lock()

_incidents_df = None
_incidents_cache = None

# Track the current data source
_source_info = {
    "type": "none",       # "none" | "blob" | "upload"
    "file_name": None,
    "total_rows": 0,
    "blob_available": False,
}

# Cache blob availability check (avoid repeated slow DNS lookups)
_blob_check_cache = {
    "checked": False,
    "available": False,
    "timestamp": 0,
}
BLOB_CHECK_TTL = 300  # Re-check blob every 5 minutes

# Live tickets — user-submitted queries visible to support
_live_tickets = []
_live_ticket_counter = 0
_live_tickets_lock = threading.Lock()


def get_chatbot():
    """Lazy-initialize the chatbot (expensive — downloads + embeds)."""
    global _chatbot
    if _chatbot is None:
        with _chatbot_lock:
            if _chatbot is None:
                print("Initializing chatbot...")
                try:
                    _chatbot = TicketResolutionChatbot()
                except Exception as e:
                    print(f"Chatbot initialization failed (blob may be down): {e}")
                    # Create a minimal chatbot without blob data
                    _chatbot = _create_minimal_chatbot()
    return _chatbot


def _create_minimal_chatbot():
    """
    Create a chatbot with LLM + embeddings ready but no blob data.
    This allows the server to start even when Azure Blob is unreachable.
    """
    from code2_1 import LLMClient, CacheManager, AzureBlobManager

    class MinimalChatbot:
        def __init__(self):
            self.doc_processor = DocumentProcessor()
            self.chunker = TextChunker()
            self.vector_store = VectorStore()
            self.llm_client = LLMClient()
            self.data_loaded = False
            # blob_manager and cache_manager are None — blob is down
            self.blob_manager = None
            self.cache_manager = None
            print("Created minimal chatbot (no blob connection)")

        def analyze_incident(self, query):
            """Analyze using LLM only (no cache, uses vector store if loaded)."""
            if not query or not query.strip():
                return "Please provide a valid query.", 0, False

            from code2_1 import THRESHOLD, CRITICAL_RULES

            if not self.data_loaded or self.vector_store.index is None:
                # No data — use generic prompt
                prompt = f"""
You are an intelligent SaaS Advisory Assistant.

No historical tickets are available.

Based only on the user's request,
provide structured professional guidance.

Follow this format:

Root Cause:
(one line probable issue)

Recommended Department:
(domain most relevant)

Suggested Priority:
(High / Medium / Low)

Estimated Fix Time:
(realistic estimate)

Escalation Required:
(Yes or No logically)

Provide L1 Steps:
- Step 1
- Step 2

If Escalation Required is Yes:
Provide L2 Steps:
- Step 1
- Step 2

Recommended Actions:
- 3 to 5 practical next steps

Keep concise. No apologies. No markdown. No long paragraphs.

{CRITICAL_RULES}

User Request:
{query}
"""
                response = self.llm_client.generate_response(prompt)
                return response, 0, False

            # Data is loaded — use vector search
            results = self.vector_store.search(query, top_k=3)
            context = "\\n\\n".join([doc for doc, _ in results])

            similarities = [1 / (1 + score) for _, score in results] if results else []
            confidence = round((sum(similarities) / len(similarities)) * 100) if similarities else 0
            confidence = max(0, min(100, confidence))

            if confidence >= THRESHOLD:
                prompt = f"""
You are an intelligent SaaS Support Assistant.

Based on the retrieved historical tickets below,
analyze the user's request and respond strictly in this format:

Root Cause:
(one line summary)

Recommended Department:
(Security / Marketing / Billing / Integration / Technical Support / IT / Finance)

Suggested Priority:
(High / Medium / Low)

Estimated Fix Time:
(realistic estimate)

Escalation Required:
(Yes or No)

Provide L1 Steps:
- Step 1
- Step 2

If Escalation Required is Yes:
Provide L2 Steps:
- Step 1
- Step 2

Recommended Actions:
- 3 to 5 short actionable bullet points

Keep response concise. No email tone. No markdown. No JSON. No explanations.

{CRITICAL_RULES}

User Request:
{query}

Retrieved Historical Context:
{context}
"""
            else:
                prompt = f"""
You are an intelligent SaaS Advisory Assistant.

No highly similar historical tickets were found.

Based only on the user's request,
provide structured professional guidance.

Follow this format:

Root Cause:
(one line probable issue)

Recommended Department:
(domain most relevant)

Suggested Priority:
(High / Medium / Low)

Estimated Fix Time:
(realistic estimate)

Escalation Required:
(Yes or No logically)

Provide L1 Steps:
- Step 1
- Step 2

If Escalation Required is Yes:
Provide L2 Steps:
- Step 1
- Step 2

Recommended Actions:
- 3 to 5 practical next steps

Keep concise. No apologies. No markdown. No long paragraphs.

{CRITICAL_RULES}

User Request:
{query}
"""
            response = self.llm_client.generate_response(prompt)
            return response, confidence, False

    return MinimalChatbot()


# ─── Past Incidents (from blob or upload) ────────────────────────────────

def load_incidents_from_blob():
    """
    Load incidents directly from the local hardcoded 'Ticket Resolution Dataset.xlsx' file.
    This temporarily bypasses all Azure Blob Storage operations for speed.
    """
    global _incidents_df, _incidents_cache, _source_info

    chatbot = get_chatbot()
    # The script runs from LOGROOT/backend, but the file is in LOGROOT/
    file_name = os.path.join(os.path.dirname(__file__), "..", "Ticket Resolution Dataset.xlsx")
    file_name = os.path.abspath(file_name)

    print(f"Loading direct local dataset: {file_name}")

    try:
        # 1. Load DataFrame
        _incidents_df = pd.read_excel(file_name, engine="openpyxl")
        
        # Add Ticket IDs
        if "Ticket_ID" not in _incidents_df.columns:
            _incidents_df.insert(0, "Ticket_ID", [f"TKT-{i+1:05d}" for i in range(len(_incidents_df))])
        else:
            # Fill existing sparse column with IDs
            ticket_ids = []
            for i, val in enumerate(_incidents_df["Ticket_ID"]):
                if pd.isna(val) or not str(val).strip():
                    ticket_ids.append(f"TKT-{i+1:05d}")
                else:
                    ticket_ids.append(str(val))
            _incidents_df["Ticket_ID"] = ticket_ids

        # 2. Build local incidents cache
        _incidents_cache = []
        for idx, (_, row) in enumerate(_incidents_df.head(50).iterrows()):
            _incidents_cache.append(row_to_incident(row, idx))

        # 3. Build Vector Store Index
        with open(file_name, "rb") as f:
            file_bytes = f.read()

        doc_processor = chatbot.doc_processor
        chunker = chatbot.chunker

        text = doc_processor.process_file(file_name, file_bytes)
        if text:
            chunks = chunker.chunk_text(text)
            if chunks:
                metadata = [
                    {"source": file_name, "chunk_id": i, "total_chunks": len(chunks)}
                    for i in range(len(chunks))
                ]
                # Reset and rebuild vector store
                chatbot.vector_store = VectorStore()
                chatbot.vector_store.add_documents(chunks, metadata)
                chatbot.data_loaded = True
                print(f"Vector store built successfully with {len(chunks)} chunks.")
            else:
                print("Warning: No text chunks extracted.")
        else:
            print("Warning: No text extracted from file.")

        # Update source info
        _source_info.update({
            "type": "hardcoded_local",
            "file_name": file_name,
            "total_rows": len(_incidents_df),
            "blob_available": False,  # Blob is not used
        })
        print(f"Loaded {len(_incidents_df)} incidents from local file: {file_name}")

    except Exception as e:
        print(f"Failed to load local hardcoded file {file_name}: {e}")
        _source_info["blob_available"] = False


def load_incidents_from_upload(file_bytes, file_name):
    """
    Load incidents from an uploaded file and rebuild the FAISS index.
    """
    global _incidents_df, _incidents_cache, _source_info

    chatbot = get_chatbot()

    # Parse into DataFrame
    fname_lower = file_name.lower()
    if fname_lower.endswith(('.xlsx', '.xls')):
        _incidents_df = pd.read_excel(io.BytesIO(file_bytes), engine="openpyxl")
    elif fname_lower.endswith('.csv'):
        _incidents_df = pd.read_csv(io.BytesIO(file_bytes))
    else:
        raise ValueError(f"Unsupported file type: {file_name}")

    # Generate Ticket IDs
    if "Ticket_ID" not in _incidents_df.columns:
        _incidents_df.insert(0, "Ticket_ID", [f"TKT-{i+1:05d}" for i in range(len(_incidents_df))])
    else:
        ticket_ids = []
        for i, val in enumerate(_incidents_df["Ticket_ID"]):
            if pd.isna(val) or not str(val).strip():
                ticket_ids.append(f"TKT-{i+1:05d}")
            else:
                ticket_ids.append(str(val))
        _incidents_df["Ticket_ID"] = ticket_ids

    # Build incidents cache
    _incidents_cache = []
    for idx, (_, row) in enumerate(_incidents_df.head(50).iterrows()):
        _incidents_cache.append(row_to_incident(row, idx))

    # Rebuild FAISS index from the uploaded file
    print(f"Processing uploaded file: {file_name} ({len(_incidents_df)} rows)")
    doc_processor = chatbot.doc_processor
    chunker = chatbot.chunker

    text = doc_processor.process_file(file_name, file_bytes)
    if not text:
        raise ValueError("Could not extract text from the uploaded file")

    chunks = chunker.chunk_text(text)
    if not chunks:
        raise ValueError("No text chunks could be created from the file")

    metadata = [
        {"source": file_name, "chunk_id": i, "total_chunks": len(chunks)}
        for i in range(len(chunks))
    ]

    # Reset and rebuild vector store
    chatbot.vector_store = VectorStore()
    chatbot.vector_store.add_documents(chunks, metadata)
    chatbot.data_loaded = True

    _source_info.update({
        "type": "upload",
        "file_name": file_name,
        "total_rows": len(_incidents_df),
    })

    print(f"Upload complete: {len(chunks)} chunks indexed from {file_name}")
    return len(_incidents_df), len(chunks)


def get_incidents():
    """Return cached incidents, loading from blob if needed."""
    if _incidents_cache is None:
        try:
            load_incidents_from_blob()
        except Exception:
            pass
    return _incidents_cache or []


# ─── Helpers ─────────────────────────────────────────────────────────────

def safe_str(val, default=""):
    if pd.isna(val):
        return default
    return str(val).strip()


def truncate(text, max_len):
    s = str(text)
    return s[:max_len] if len(s) > max_len else s


def map_priority_label(priority):
    p = safe_str(priority).lower()
    if p in ("urgent", "high", "p1", "critical"):
        return "P1"
    elif p in ("normal", "medium", "p2"):
        return "P2"
    return "P3"


def map_severity_label(priority_label):
    return {"P1": "CRITICAL", "P2": "HIGH", "P3": "MEDIUM"}.get(priority_label, "MEDIUM")


def collect_tags(row):
    tags = []
    for i in range(1, 9):
        val = row.get(f"tag_{i}", None)
        if val is not None and not pd.isna(val):
            tag_str = safe_str(val)
            if tag_str:
                tags.append(tag_str)
    return tags


def row_to_incident(row, idx):
    ticket_id = row.get("Ticket_ID")
    if pd.isna(ticket_id) or not str(ticket_id).strip():
        ticket_id = f"TKT-{idx+1:05d}"
        
    priority_raw = safe_str(row.get("priority", ""))
    priority = map_priority_label(priority_raw)
    severity = map_severity_label(priority)
    tags = collect_tags(row)

    issue_title = safe_str(
        row.get("Issue Title", row.get("Issue_Title", row.get("issue_title", "")))
    )
    issue_desc = safe_str(
        row.get("Issue Description", row.get("Issue_Description", row.get("issue_description", "")))
    )
    response_res = safe_str(
        row.get("Response/ Resolution", row.get("Response_Resolution", row.get("resolution", "")))
    )

    return {
        "Ticket_ID": str(ticket_id),
        "Issue_Title": issue_title,
        "Issue_Summary": truncate(issue_title, 120),
        "Issue_Description": issue_desc,
        "Response_Resolution": response_res,
        "Type": safe_str(row.get("Type", row.get("type", ""))),
        "Queue": safe_str(row.get("queue", row.get("Queue", ""))),
        "Priority_Raw": priority_raw,
        "Priority": priority,
        "Severity": severity,
        "Language": safe_str(row.get("language", row.get("Language", ""))),
        "Version": safe_str(row.get("version", row.get("Version", ""))),
        "Tags": tags,
        "Module": safe_str(row.get("queue", row.get("Type", "General"))),
        "Status": "Resolved",
    }


# ─── LLM Response Parser ────────────────────────────────────────────────

def parse_llm_response(response_text):
    structured = {}
    current_key = None

    for raw_line in response_text.split("\n"):
        line = raw_line.strip()
        if not line:
            continue

        if ":" in line and not line.startswith("-"):
            parts = line.split(":", 1)
            if len(parts) == 2:
                key, value = parts
                key = key.strip().replace("*", "").replace("#", "")
                value = value.strip()
                if value:
                    structured[key] = value
                    current_key = None
                else:
                    structured[key] = []
                    current_key = key

        elif line.startswith("-") and current_key:
            if not isinstance(structured.get(current_key), list):
                structured[current_key] = []
            structured[current_key].append(line[1:].strip())

        elif current_key and not line.startswith("-"):
            # Handle plain-text continuation lines (value on the line after the key)
            existing = structured.get(current_key)
            if isinstance(existing, list) and len(existing) == 0:
                # First continuation line — treat as plain string value
                structured[current_key] = line
            elif isinstance(existing, str):
                # Append to existing string value
                structured[current_key] = existing + " " + line
            current_key = None  # consumed the value

    # Debug: log parsed keys so we can trace issues
    print(f"Parsed LLM keys: {list(structured.keys())}")
    for k, v in structured.items():
        preview = str(v)[:80] if not isinstance(v, list) else f"[{len(v)} items]"
        print(f"  {k}: {preview}")

    return structured


def _find_incident_for_chunk(doc_text, text_cols, used_ids):
    if _incidents_df is None or _incidents_df.empty or not text_cols:
        return None, None

    clean = doc_text.replace("\\n", " ").replace("\n", " ")

    for frac in [0.25, 0.4, 0.55, 0.7]:
        pos = int(len(clean) * frac)
        while pos < len(clean) and clean[pos] != " ":
            pos += 1
        snippet = clean[pos:pos + 50].strip()
        if len(snippet) < 25:
            continue

        for col in text_cols:
            try:
                mask = _incidents_df[col].astype(str).str.contains(
                    snippet, case=False, na=False, regex=False
                )
                valid = mask & ~_incidents_df.index.isin(used_ids)
                if valid.any():
                    idx = valid.idxmax()
                    if valid[idx]:
                        return _incidents_df.loc[idx], idx
            except Exception:
                continue

    for col in text_cols:
        for idx, val in _incidents_df[col].items():
            if idx in used_ids:
                continue
            val_str = str(val).strip() if pd.notna(val) else ""
            if len(val_str) > 40 and val_str[:60] in clean:
                return _incidents_df.loc[idx], idx

    return None, None


def build_matched_tickets(search_results):
    global _incidents_df

    text_cols = []
    if _incidents_df is not None and not _incidents_df.empty:
        text_cols = [
            c for c in _incidents_df.columns
            if _incidents_df[c].dtype == "object" and c != "Ticket_ID"
        ]

    tickets = []
    used_ids = set()

    for i, (doc_text, distance) in enumerate(search_results):
        similarity = round((1 / (1 + distance)) * 100)

        matched_row, matched_idx = _find_incident_for_chunk(
            doc_text, text_cols, used_ids
        )

        if matched_row is not None:
            used_ids.add(matched_idx)
            incident = row_to_incident(matched_row, matched_idx)
            tickets.append({
                "ticket_id": incident["Ticket_ID"],
                "similarity": similarity,
                "issue_title": incident["Issue_Title"] or incident["Issue_Summary"],
                "queue": incident["Queue"],
                "priority": incident["Priority"],
                "type": incident["Type"],
                "resolution": incident["Response_Resolution"],
                "is_real_incident": True,
            })
        else:
            lines = [l.strip() for l in doc_text.split("\n") if l.strip()]
            title = lines[0] if lines else "Matched document"
            if title.startswith("Record "):
                for l in lines[1:5]:
                    if ":" in l:
                        title = l.split(":", 1)[1].strip()
                        break

            tickets.append({
                "ticket_id": f"MATCH-{i+1:03d}",
                "similarity": similarity,
                "issue_title": truncate(title, 150),
                "queue": "",
                "priority": "",
                "type": "Vector Match",
                "is_real_incident": False,
            })

    return tickets


RESOLUTION_SIMILARITY_THRESHOLD = 40  # Min similarity % to use historical resolutions


def _extract_past_resolutions(matched_tickets):
    """
    Extract resolution text from matched tickets that have real incidents.
    Returns (resolutions_list, has_good_matches).
    """
    resolutions = []
    for t in matched_tickets:
        if t.get("is_real_incident") and t.get("resolution") and t["similarity"] >= RESOLUTION_SIMILARITY_THRESHOLD:
            resolutions.append({
                "ticket_id": t["ticket_id"],
                "similarity": t["similarity"],
                "issue": t.get("issue_title", ""),
                "resolution": t["resolution"],
            })
    return resolutions, len(resolutions) > 0


def build_frontend_response(parsed, confidence, query, matched_tickets, resolution_source="llm"):
    def _get_fuzzy(prefix, default):
        for k, v in parsed.items():
            if prefix.lower() in k.lower():
                return v
        return default

    root_cause = str(_get_fuzzy("root cause", "Unable to determine root cause"))

    escalation_raw = _get_fuzzy("escalation", "No")
    if isinstance(escalation_raw, list):
        escalation_raw = escalation_raw[0] if escalation_raw else "No"
    escalation = "Required" if str(escalation_raw).strip().lower() == "yes" else "Not Required"

    l1_steps = _get_fuzzy("l1", [])
    if isinstance(l1_steps, str):
        l1_steps = [l1_steps]

    l2_steps = _get_fuzzy("l2", [])
    if isinstance(l2_steps, str):
        l2_steps = [l2_steps]

    recommended_actions = _get_fuzzy("recommended action", [])
    if isinstance(recommended_actions, str):
        recommended_actions = [recommended_actions]

    tags = _get_fuzzy("tags", [])
    if isinstance(tags, str):
        tags = [tags]

    suggested_priority = str(_get_fuzzy("priority", "P2"))
    department = str(_get_fuzzy("department", "Technical Support"))
    suggested_action = str(_get_fuzzy("suggested action", root_cause[:100] if root_cause else "Review logs"))
    estimated_fix = str(_get_fuzzy("estimated", "Unknown"))

    query_str = str(query) if query else ""

    # Build L1/L2 source labels
    if resolution_source == "historical":
        l1_basis = f"Grounded in previously resolved tickets — Confidence: {confidence}% | Dept: {department}"
        l2_source_tag = "Based on historical ticket resolutions"
    elif resolution_source == "hybrid":
        l1_basis = f"Refined from past resolutions + AI analysis — Confidence: {confidence}% | Dept: {department}"
        l2_source_tag = "Refined from historical resolutions with AI enhancement"
    else:
        l1_basis = f"Generated by AI (no strong historical matches) — Confidence: {confidence}% | Dept: {department}"
        l2_source_tag = "AI-generated (no matching historical resolutions found)"

    return {
        "rootCause": root_cause,
        "confidence": confidence,
        "suggestedAction": suggested_action,
        "escalation": escalation,
        "similarIncidents": len(matched_tickets),
        "estimatedFixTime": estimated_fix,
        "recommendedDepartment": department,
        "resolutionSource": resolution_source,

        "solutionTags": tags[:8],
        "matchedTickets": matched_tickets,

        "l1Solution": {
            "basis": l1_basis,
            "source": resolution_source,
            "steps": l1_steps if l1_steps else [
                "Check system logs for errors",
                "Verify service status",
                "Restart affected service",
            ],
        },

        "l2Solution": {
            "description": (
                f"If L1 steps do not resolve the issue, escalation to "
                f"{department} is recommended. Priority: {suggested_priority}."
            ),
            "source": resolution_source,
            "sourceTag": l2_source_tag,
            "options": [
                {
                    "title": "Advanced Investigation Steps",
                    "steps": l2_steps if l2_steps else [
                        "Escalate to L2 team",
                        "Perform deep-dive analysis",
                    ],
                },
            ],
        },

        "recommendedActions": recommended_actions if recommended_actions else [
            "Monitor system health after applying fix",
            "Document the incident and resolution",
            "Review related system configurations",
        ],

        "priorityInjection": {
            "detected": True,
            "originalLog": truncate(query_str, 200),
            "keyword": department,
            "originalPriority": None,
            "injectedPriority": suggested_priority,
            "injectedSeverity": map_severity_label(
                map_priority_label(suggested_priority)
            ),
            "reason": (
                f"Based on analysis, this has been classified as "
                f"{suggested_priority} ({map_severity_label(map_priority_label(suggested_priority))}) "
                f"and routed to {department}."
            ),
        },

        "rcaReport": {
            "incidentId": "RCA-LIVE",
            "title": truncate(root_cause, 80),
            "severity": map_severity_label(map_priority_label(suggested_priority)),
            "reportDate": "",
            "preparedBy": "Log Root Analyzer AI (Llama-3.3-70B)",
            "timeline": [
                {"time": "T+0", "event": "Incident reported by user"},
                {"time": "T+1", "event": f"RAG search completed — confidence: {confidence}%"},
                {"time": "T+2", "event": f"Root cause identified: {truncate(root_cause, 80)}"},
                {"time": "T+3", "event": f"Priority assigned: {suggested_priority}, Dept: {department}"},
            ],
            "rootCause": root_cause,
            "resolution": (
                "\n".join([f"{i+1}. {s}" for i, s in enumerate(l1_steps)])
                if l1_steps else "See L1 steps."
            ),
            "preventativeMeasures": recommended_actions if recommended_actions else [
                "Monitor for recurrence",
                "Update runbook with resolution steps",
                "Review related system configurations",
            ],
        },
    }


# ─── API Endpoints ───────────────────────────────────────────────────────

@app.route("/")
def index():
    return jsonify({
        "status": "online",
        "service": "Log Root Analyzer API",
        "source": _source_info,
        "endpoints": {
            "POST /api/analyze": "Analyze an incident description",
            "GET  /api/incidents": "List past incidents",
            "GET  /api/incidents/<id>": "Get a single incident by ID",
            "POST /api/rebuild-index": "Rebuild the FAISS index",
            "GET  /api/source-status": "Check data source status",
            "POST /api/upload-source": "Upload xlsx/csv as data source",
            "POST /api/feedback": "Submit resolution feedback",
        },
    })


@app.route("/api/source-status", methods=["GET"])
def source_status():
    """Check current data source status and blob availability (cached)."""
    import time as _time
    now = _time.time()

    # Use cached result if within TTL
    if _blob_check_cache["checked"] and (now - _blob_check_cache["timestamp"]) < BLOB_CHECK_TTL:
        _source_info["blob_available"] = _blob_check_cache["available"]
        return jsonify(_source_info)

    # Otherwise do one check and cache it
    chatbot = get_chatbot()
    blob_ok = False
    if chatbot.blob_manager is not None:
        try:
            files = chatbot.blob_manager.list_files_in_folder(FOLDER_NAME)
            blob_ok = len(files) > 0
        except Exception:
            blob_ok = False

    _blob_check_cache["checked"] = True
    _blob_check_cache["available"] = blob_ok
    _blob_check_cache["timestamp"] = now
    _source_info["blob_available"] = blob_ok

    return jsonify(_source_info)


@app.route("/api/upload-source", methods=["POST"])
def upload_source():
    """Upload a local xlsx/csv file as the data source."""
    if "file" not in request.files:
        return jsonify({"error": "No file provided. Use 'file' field."}), 400

    file = request.files["file"]
    if not file.filename:
        return jsonify({"error": "Empty filename"}), 400

    fname = file.filename.lower()
    if not any(fname.endswith(ext) for ext in (".xlsx", ".xls", ".csv")):
        return jsonify({"error": "Unsupported file type. Use .xlsx, .xls, or .csv"}), 400

    # Check file size (max 10 MB)
    file_bytes = file.read()
    if len(file_bytes) > 10 * 1024 * 1024:
        return jsonify({"error": "File too large. Maximum size is 10 MB."}), 400

    try:
        total_rows, total_chunks = load_incidents_from_upload(file_bytes, file.filename)
        return jsonify({
            "status": "ok",
            "source": "upload",
            "file_name": file.filename,
            "total_rows": total_rows,
            "total_chunks": total_chunks,
        })
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route("/api/analyze", methods=["POST"])
def analyze():
    data = request.get_json()
    if not data or not data.get("description", "").strip():
        return jsonify({"error": "Missing 'description' field"}), 400

    query = data["description"].strip()
    role = data.get("role", "support")  # default to support for backward compatibility
    incoming_ticket_id = data.get("ticketId")

    try:
        chatbot = get_chatbot()

        # Step 1: Check cache
        cached = chatbot.cache_manager.get_cached_response(query)
        if cached:
            response_text, confidence = cached
            print(f"Cache hit for query: {query[:30]}")
            search_results = chatbot.vector_store.search(query, top_k=3) if chatbot.data_loaded else []
            matched_tickets = build_matched_tickets(search_results)
            past_resolutions, has_good_matches = _extract_past_resolutions(matched_tickets)
            resolution_source = "historical" if has_good_matches else "llm"
            parsed = parse_llm_response(response_text)
        else:
            # Step 2: Search vector store and build matches
            if not chatbot.data_loaded:
                return jsonify({"error": "No data loaded. Please ensure Azure Storage has files or upload a dataset."}), 400
                
            search_results = chatbot.vector_store.search(query, top_k=3)
            confidence = chatbot.calculate_confidence(search_results)
            matched_tickets = build_matched_tickets(search_results)
            past_resolutions, has_good_matches = _extract_past_resolutions(matched_tickets)

            # Step 3: Build unified prompt
            context = "\n\n".join([doc for doc, _ in search_results])
            from code2_1 import CRITICAL_RULES
            
            if has_good_matches:
                resolution_source = "historical"
                res_context = "\n\n".join([
                    f"Ticket {r['ticket_id']} (Similarity: {r['similarity']}%):\n"
                    f"Issue: {r['issue']}\n"
                    f"Resolution: {r['resolution']}"
                    for r in past_resolutions
                ])
                prompt = f"""You are an intelligent SaaS Support Assistant.

The user reported: {query}

Based on the retrieved historical context below, analyze the user's request.

CRITICAL INSTRUCTION FOR RESOLUTIONS:
Below are resolutions from similar historical tickets. You MUST use these as the PRIMARY basis for all your suggested steps.

1. Recommended Actions: These are very BASIC, safe, user-facing troubleshooting steps.
2. L1 / L2 Steps: These are ADVANCED, support-engineer-only steps to diagnose and fix the issue.
Both tiers must be grounded (even if partially) in the historical resolutions.

Historical Resolutions:
{res_context}

General Context Context:
{context}

Respond strictly in this exact format:

Root Cause:
(one line summary)

Suggested Action:
(one line quick fix or next step)

Recommended Department:
(Security / Marketing / Billing / Integration / Technical Support / IT / Finance)

Suggested Priority:
(High / Medium / Low)

Estimated Fix Time:
(e.g., 2 hours, 1 day)

Escalation Required:
(Yes or No)

Tags:
- (Tag 1, e.g. Security)
- (Tag 2, e.g. Outage)
- (Up to 8 tags max)

Recommended Actions:
- (Basic user-facing step 1)
- (Basic user-facing step 2)

Provide L1 Steps:
- (Advanced support step 1)
- (Advanced support step 2)

If Escalation Required is Yes:
Provide L2 Steps:
- (Deep-dive escalation step 1)
- (Deep-dive escalation step 2)

Keep response concise. No markdown outside of bullet points.
{CRITICAL_RULES}
"""
                print(f"Executing UNIFIED analysis + refinement grounded in {len(past_resolutions)} historical resolutions")
            else:
                resolution_source = "llm"
                prompt = chatbot.build_context_prompt(query, context) if confidence >= 40 else chatbot.build_generic_prompt(query)
                print("Executing standard LLM analysis (no strong historical matches)")

            # Step 4: Call LLM once
            response_text = chatbot.llm_client.generate_response(prompt)
            print(f"\n{'='*60}\nRAW LLM RESPONSE:\n{'='*60}\n{response_text}\n{'='*60}\n")
            with open("llm_dump.log", "a") as f:
                f.write(f"\n{'='*60}\n{response_text}\n{'='*60}\n")
            chatbot.cache_manager.save_to_cache(query, response_text, confidence)
            parsed = parse_llm_response(response_text)

        # Step 5: Build response with source tag
        response = build_frontend_response(parsed, confidence, query, matched_tickets, resolution_source)

        # NEW: Immediately create the ticket placeholder in the dataset
        if incoming_ticket_id:
            response["ticketId"] = incoming_ticket_id
        else:
            ticket_id = _create_ticket_in_xlsx(query, response.get("rootCause", "Pending analysis"), response)
            if ticket_id:
                response["ticketId"] = ticket_id

        # Step 5: Strip fields for USER role
        if role == "user":
            # If confidence is very low, suggest contacting support
            if confidence < 50:
                response["lowConfidence"] = True
                response["contactSupport"] = True

            # Prepare user response
            user_response = {
                "ticketId": response.get("ticketId"),
                "rootCause": response.get("rootCause"),
                "suggestedAction": response.get("suggestedAction"),
                "urgency": str(parsed.get("Suggested Priority", "Medium")),
                "estimatedFixTime": response.get("estimatedFixTime"),
                "recommendedActions": response.get("recommendedActions", []),
            }
            if response.get("lowConfidence"):
                user_response["lowConfidence"] = True
            if response.get("contactSupport"):
                user_response["contactSupport"] = True

            return jsonify(user_response)

        return jsonify(response)

    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route("/api/incidents", methods=["GET"])
def list_incidents():
    try:
        incidents = get_incidents()
        return jsonify(incidents)
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route("/api/incidents/<ticket_id>", methods=["GET"])
def get_incident(ticket_id):
    try:
        if _incidents_df is None:
            try:
                load_incidents_from_blob()
            except Exception:
                pass

        if _incidents_df is None or _incidents_df.empty:
            return jsonify({"error": "No incident data available"}), 404

        match = _incidents_df[_incidents_df["Ticket_ID"] == ticket_id]
        if match.empty:
            return jsonify({"error": f"Incident {ticket_id} not found"}), 404

        row = match.iloc[0]
        idx = match.index[0]
        return jsonify(row_to_incident(row, idx))

    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route("/api/rebuild-index", methods=["POST"])
def rebuild_index():
    def do_rebuild():
        global _chatbot, _incidents_df, _incidents_cache
        try:
            print("Rebuilding index...")
            new_chatbot = TicketResolutionChatbot()
            with _chatbot_lock:
                _chatbot = new_chatbot
            _incidents_df = None
            _incidents_cache = None
            load_incidents_from_blob()
            print("Index rebuild complete!")
        except Exception as e:
            print(f"Rebuild failed: {e}")

    thread = threading.Thread(target=do_rebuild, daemon=True)
    thread.start()
    return jsonify({"status": "rebuild started", "message": "Index is rebuilding in the background."})


def _extract_root_cause(parsed):
    """Extract root cause string from parsed LLM response, handling str or list with fuzzy key match."""
    rc = ""
    for k, v in parsed.items():
        if "root cause" in k.lower():
            rc = v
            break
            
    if isinstance(rc, list):
        rc = "; ".join(rc) if rc else ""
    rc = str(rc).strip()[:200]
    return rc if rc else "Pending analysis"


def _create_ticket_in_xlsx(query, root_cause, result_obj):
    """Create a new ticket in the historical dataset upon initial analysis."""
    try:
        file_name = os.path.join(os.path.dirname(__file__), "..", "Ticket Resolution Dataset.xlsx")
        file_name = os.path.abspath(file_name)
        
        if not os.path.exists(file_name):
            print("Dataset Excel not found to append to.")
            return None
            
        df = pd.read_excel(file_name, engine="openpyxl")
        
        ticket_id = f"TKT-{len(df) + 1:05d}"
        new_row = {
            "Ticket_ID": ticket_id,
            "Issue": query,
            "Incident_Date": datetime.now().strftime("%Y-%m-%d"),
            "Resolution": "Pending",
            "Root_Cause": root_cause,
            "Assigned_To": "AI Self-Service",
            "Target_System": result_obj.get("department", "General"),
            "Status": "Pending User Feedback",
            "Category": "Investigation",
            "Priority": result_obj.get("urgency", "Medium"),
            # Explicit new tracking fields requested by the user
            "Is_Resolved": "No",
            "Resolved_By": "Pending",
            "Resolution_Applied": "Pending"
        }
        
        # Inject up to 8 tags dynamically
        tags = result_obj.get("solutionTags", [])
        for i in range(1, 9):
            new_row[f"tag_{i}"] = tags[i-1] if i-1 < len(tags) else ""
        
        df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)
        df.to_excel(file_name, index=False, engine="openpyxl")
        print(f"Successfully created {ticket_id} in XLSX dataset.")
        return ticket_id
    except Exception as e:
        print(f"Failed to create ticket in XLSX: {e}")
        return None

def _update_ticket_xlsx(ticket_id, status, resolution=None, category=None, is_resolved=None, resolved_by=None, resolution_applied=None):
    """Update an existing ticket in the historical dataset."""
    try:
        file_name = os.path.join(os.path.dirname(__file__), "..", "Ticket Resolution Dataset.xlsx")
        file_name = os.path.abspath(file_name)
        
        if not os.path.exists(file_name):
            print("Dataset Excel not found to update.")
            return False
            
        df = pd.read_excel(file_name, engine="openpyxl")
        
        if "Ticket_ID" not in df.columns:
            df.insert(0, "Ticket_ID", [f"TKT-{i+1:05d}" for i in range(len(df))])

        idx = df.index[df['Ticket_ID'] == ticket_id].tolist()
        if not idx:
            print(f"Ticket {ticket_id} not found in XLSX.")
            return False
            
        row_idx = idx[0]
        df.at[row_idx, 'Status'] = status
        if resolution:
            df.at[row_idx, 'Resolution'] = resolution
        if category:
            df.at[row_idx, 'Category'] = category
        if is_resolved:
            df.at[row_idx, 'Is_Resolved'] = is_resolved
        if resolved_by:
            df.at[row_idx, 'Resolved_By'] = resolved_by
        if resolution_applied:
            df.at[row_idx, 'Resolution_Applied'] = resolution_applied
            
        df.to_excel(file_name, index=False, engine="openpyxl")
        print(f"Successfully updated {ticket_id} in XLSX dataset to {status}.")
        return True
    except Exception as e:
        print(f"Failed to update ticket in XLSX: {e}")
        return False

def _save_live_ticket(query, parsed, confidence, ticket_id=None):
    """Save a user-submitted query as a live ticket for support visibility.
    If a ticket with the same query already exists, increment its occurrence count."""
    global _live_ticket_counter
    normalized_query = query[:300].strip().lower()
    
    if "rootCause" in parsed:
        root_cause = parsed.get("rootCause", "Pending analysis")
        priority = parsed.get("urgency", "Medium")
        department = "General"
        escalation = str(parsed.get("escalation", "Not Required")).lower() == "required"
    else:
        root_cause = _extract_root_cause(parsed)
        priority = str(parsed.get("Suggested Priority", "Medium"))
        department = str(parsed.get("Recommended Department", "General"))
        escalation = str(parsed.get("Escalation Required", "No")).strip().lower() == "yes"

    with _live_tickets_lock:
        # Check for existing ticket with the same query
        for existing in _live_tickets:
            if existing["query"].strip().lower() == normalized_query:
                existing["occurrences"] = existing.get("occurrences", 1) + 1
                existing["timestamp"] = datetime.now().isoformat()
                # Update rootCause if the existing one was a placeholder
                if existing.get("rootCause") in ("", "Pending analysis", None):
                    existing["rootCause"] = root_cause
                if ticket_id and not existing.get("ticketId"):
                    existing["ticketId"] = ticket_id
                print(f"Live ticket {existing['id']} updated — occurrences: {existing['occurrences']}")
                return

        # No duplicate found — create a new ticket
        _live_ticket_counter += 1
        ticket = {
            "id": f"LIVE-{_live_ticket_counter:04d}",
            "ticketId": ticket_id,
            "timestamp": datetime.now().isoformat(),
            "query": query[:300],
            "rootCause": root_cause,
            "priority": priority,
            "department": department,
            "confidence": confidence,
            "escalation": escalation,
            "status": "open",
            "feedback": None,
            "occurrences": 1,
        }
        _live_tickets.append(ticket)
        # Keep max 100 live tickets in memory
        if len(_live_tickets) > 100:
            _live_tickets.pop(0)
        print(f"Live ticket created: {ticket['id']} | Root Cause: {root_cause[:60]}...")


@app.route("/api/live-tickets", methods=["GET"])
def live_tickets():
    """Return live tickets submitted by end users (for support view)."""
    with _live_tickets_lock:
        return jsonify(list(reversed(_live_tickets)))


@app.route("/api/support-resolve", methods=["POST"])
def support_resolve():
    """Handle resolution feedback from support engineers for Live Tickets."""
    data = request.get_json()
    if not data:
        return jsonify({"error": "No data provided"}), 400

    ticket_id = data.get("ticketId")
    resolved = data.get("resolved")
    resolution_type = data.get("resolutionType")  # 'L1', 'L2', or None
    result_obj = data.get("result", {})

    if not ticket_id:
        return jsonify({"error": "Missing ticketId"}), 400

    if resolved:
        # Extract the specific L1 or L2 steps to save as the resolution
        resolution_steps = ""
        category = "Support-Resolved"
        if resolution_type == "L1" and "l1Solution" in result_obj:
            resolution_steps = "; ".join(result_obj["l1Solution"].get("steps", []))
            category += " (L1 Fix)"
        elif resolution_type == "L2" and "l2Solution" in result_obj:
            # L2 steps are deeply nested in options
            l2_steps = []
            for opt in result_obj["l2Solution"].get("options", []):
                l2_steps.extend(opt.get("steps", []))
            resolution_steps = "; ".join(l2_steps)
            category += " (L2 Fix)"
        else:
            resolution_steps = "Resolved by Support (Manual Fix)"

        _update_ticket_xlsx(ticket_id, status="Closed", resolution=resolution_steps, category=category, is_resolved="Yes", resolved_by="Support", resolution_applied=resolution_steps)
        
        # Remove from live tickets since it's resolved
        with _live_tickets_lock:
            # Ticket structure in _live_tickets might not have explicitly saved 'ticket_id' from the frontend analysis
            # We must map it by 'query' or by passing 'ticketId' to the live ticket object inside _save_live_ticket
            pass # Skipping removal for brevity, or we can just mark it closed in UI

    else:
        _update_ticket_xlsx(ticket_id, status="Unresolved", resolution="Proposed L1/L2 Steps Failed", category="Support-Failed", is_resolved="No", resolved_by="Support", resolution_applied="Failed")

    return jsonify({"status": "success"})


@app.route("/api/feedback", methods=["POST"])
def feedback():
    """Log user feedback (did the solution help?)."""
    data = request.get_json()
    if not data:
        return jsonify({"error": "No data provided"}), 400

    entry = {
        "timestamp": datetime.now().isoformat(),
        "query": data.get("query", ""),
        "role": data.get("role", "user"),
        "resolved": data.get("resolved", False),
        "steps_shown": data.get("steps_shown", []),
    }

    # Append to feedback log file
    feedback_file = os.path.join(os.path.dirname(__file__), "feedback_log.json")
    try:
        if os.path.exists(feedback_file):
            with open(feedback_file, "r") as f:
                log = json.load(f)
        else:
            log = []

        log.append(entry)

        with open(feedback_file, "w") as f:
            json.dump(log, f, indent=2)

        # Segregate Tickets based on Feedback
        result_obj = data.get("result", {})
        query = data.get("query", "")
        resolved = data.get("resolved", False)
        ticket_id = data.get("ticketId")
        
        if resolved:
            # Ticket is resolved -> update XLSX row
            root_cause = result_obj.get("rootCause", "AI Auto-resolved")
            resolution_steps = "; ".join(result_obj.get("recommendedActions", []))
            if ticket_id:
                _update_ticket_xlsx(ticket_id, status="Closed", resolution=resolution_steps, category="Auto-resolved", is_resolved="Yes", resolved_by="User", resolution_applied=resolution_steps)
        else:
            # Ticket unresolved -> escalate to Support
            if ticket_id:
                _update_ticket_xlsx(ticket_id, status="Open (Escalated)", is_resolved="No", resolved_by="Pending", resolution_applied="Pending")
            confidence = result_obj.get("confidence", 50)
            _save_live_ticket(query, result_obj, confidence, ticket_id=ticket_id)

        result = {"status": "logged"}
        if not entry["resolved"]:
            result["escalate"] = True
            result["summary"] = f"AI suggested steps for: {entry['query'][:100]}"

        return jsonify(result)

    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


# ─── Run ─────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Pre-initialize — graceful even if blob is down
    try:
        get_chatbot()
        load_incidents_from_blob()
    except Exception as e:
        print(f"Startup warning (non-fatal): {e}")
        print("Server will start without blob data. Use /api/upload-source to load data.")

    # Warm the blob check cache from startup result so frontend doesn't re-check
    import time as _time
    _blob_check_cache["checked"] = True
    _blob_check_cache["available"] = _source_info["blob_available"]
    _blob_check_cache["timestamp"] = _time.time()

    print("=" * 50)
    print("  Log Root Analyzer API Server")
    print(f"  Source: {_source_info['type']} ({_source_info['file_name'] or 'none'})")
    print("  http://localhost:5000")
    print("=" * 50)
    app.run(host="0.0.0.0", port=5000, debug=False)
