import os
import json
import hashlib
import io
import re
import warnings
import time
import unicodedata
from datetime import datetime
from typing import List, Dict, Tuple, Optional, Any
from concurrent.futures import ThreadPoolExecutor, as_completed

warnings.filterwarnings('ignore')

# Core libraries
import pandas as pd
import numpy as np

# Azure Storage
from azure.storage.blob import BlobServiceClient

# Azure AI Inference
from azure.ai.inference import ChatCompletionsClient
from azure.ai.inference.models import SystemMessage, UserMessage
from azure.core.credentials import AzureKeyCredential

# Sentence Transformers for embeddings
from sentence_transformers import SentenceTransformer

# Document processing libraries
import PyPDF2
from docx import Document

# FAISS
import faiss

# Streamlit
import streamlit as st

# Configuration from .env
from dotenv import load_dotenv
load_dotenv()

STORAGE_ACCOUNT_NAME = os.getenv("STORAGE_ACCOUNT_NAME", "c5aidqmadlsuae")
CONTAINER_NAME = os.getenv("CONTAINER_NAME", "data")
FOLDER_NAME = os.getenv("FOLDER_NAME", "ticket")
CACHE_FOLDER_NAME = os.getenv("CACHE_FOLDER_NAME", "ticket_cache")
SAS_TOKEN = os.getenv("SAS_TOKEN", "")

# Azure AI Configuration
AZURE_ENDPOINT = os.getenv("AZURE_ENDPOINT", "")
AZURE_API_KEY = os.getenv("AZURE_API_KEY", "")
MODEL_NAME = os.getenv("MODEL_NAME", "Llama-3.3-70B-Instruct")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")

# Processing Parameters
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", 1200))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", 200))
TOP_K = int(os.getenv("TOP_K", 10))
EMBEDDING_BATCH_SIZE = int(os.getenv("EMBEDDING_BATCH_SIZE", 32))
REQUEST_TIMEOUT = int(os.getenv("REQUEST_TIMEOUT", 120))
THRESHOLD = int(os.getenv("THRESHOLD", 65))
MAX_WORKERS = int(os.getenv("MAX_WORKERS", 8))  # For parallel processing


CRITICAL_RULES = """
CRITICAL RULES:
- Base answer primarily on the PROVIDED CONTEXT
- Do NOT hallucinate or invent information
- If context doesn't contain enough info, clearly state what's missing
- Be specific and actionable
- Use technical terminology appropriately
- If uncertain, explicitly mention your uncertainty
"""


class AzureBlobManager:
    """Manages Azure Blob Storage operations"""
    
    def __init__(self):
        try:
            self.blob_service_client = BlobServiceClient(
                account_url=f"https://{STORAGE_ACCOUNT_NAME}.blob.core.windows.net",
                credential=SAS_TOKEN
            )
            self.container_client = self.blob_service_client.get_container_client(CONTAINER_NAME)
            print(f"Connected to Azure Storage: {STORAGE_ACCOUNT_NAME}/{CONTAINER_NAME}")
        except Exception as e:
            print(f"Failed to connect to Azure Storage: {e}")
            raise
    
    def list_files_in_folder(self, folder_name: str) -> List[str]:
        """List all files in a specific folder"""
        try:
            blobs = self.container_client.list_blobs(name_starts_with=folder_name)
            files = [blob.name for blob in blobs if not blob.name.endswith('/')]
            return files
        except Exception as e:
            print(f"Error listing files in {folder_name}: {e}")
            return []
    
    def download_blob(self, blob_name: str) -> Optional[bytes]:
        """Download a blob as bytes"""
        try:
            blob_client = self.container_client.get_blob_client(blob_name)
            return blob_client.download_blob().readall()
        except Exception as e:
            print(f"Error downloading {blob_name}: {e}")
            return None
    
    def upload_blob(self, blob_name: str, data: bytes, overwrite: bool = True) -> bool:
        """Upload data to blob"""
        try:
            blob_client = self.container_client.get_blob_client(blob_name)
            blob_client.upload_blob(data, overwrite=overwrite)
            return True
        except Exception as e:
            print(f"Error uploading {blob_name}: {e}")
            return False
    
    def blob_exists(self, blob_name: str) -> bool:
        """Check if blob exists"""
        try:
            blob_client = self.container_client.get_blob_client(blob_name)
            return blob_client.exists()
        except Exception as e:
            return False


class DocumentProcessor:
    """Processes different document types into text"""
    
    @staticmethod
    def clean_text(text: str) -> str:
        """Clean and normalize text"""
        text = re.sub(r'\s+', ' ', text)
        text = re.sub(r'[^\w\s\.\,\!\?\-\:\;\(\)\"\'\/]', '', text)
        return text.strip()
    
    def process_csv(self, content: bytes) -> str:
        """Process CSV file"""
        try:
            df = pd.read_csv(io.BytesIO(content), low_memory=False)
            text_parts = []
            
            # Limit to first 500 records to prevent memory issues
            max_records = 500
            total_records = min(len(df), max_records)
            
            for idx in range(total_records):
                row = df.iloc[idx]
                row_text = f"Ticket Record {idx + 1}:\n"
                for col in df.columns:
                    if pd.notna(row[col]) and str(row[col]).strip():
                        # Truncate very long values
                        value = str(row[col])
                        if len(value) > 500:
                            value = value[:500] + "..."
                        row_text += f"{col}: {value}\n"
                text_parts.append(row_text)
            
            if len(df) > max_records:
                text_parts.append(f"\n[Note: Showing first {max_records} of {len(df)} total records]")
            
            return "\n\n".join(text_parts)
        except Exception as e:
            print(f"Error processing CSV: {e}")
            return ""
    
    def process_xlsx(self, content: bytes) -> str:
        """Process Excel file"""
        try:
            sheets_dict = pd.read_excel(io.BytesIO(content), sheet_name=None)
            all_text = []
            
            for sheet_name, df in sheets_dict.items():
                text_parts = []
                for idx, row in df.iterrows():
                    row_text = f"Record {idx + 1} (Sheet: {sheet_name}):\n"
                    for col in df.columns:
                        if pd.notna(row[col]) and str(row[col]).strip():
                            row_text += f"{col}: {str(row[col])}\n"
                    text_parts.append(row_text)
                    
                    if len(text_parts) >= 500:
                        break
                
                all_text.extend(text_parts)
            
            return "\n\n".join(all_text)
        except Exception as e:
            print(f"Error processing XLSX: {e}")
            return ""
    
    def process_pdf(self, content: bytes) -> str:
        """Process PDF file"""
        try:
            pdf_reader = PyPDF2.PdfReader(io.BytesIO(content))
            text_parts = []
            
            for page_num, page in enumerate(pdf_reader.pages):
                text = page.extract_text()
                if text.strip():
                    text_parts.append(f"Page {page_num + 1}:\n{text}")
            
            return "\n\n".join(text_parts)
        except Exception as e:
            print(f"Error processing PDF: {e}")
            return ""
    
    def process_docx(self, content: bytes) -> str:
        """Process DOCX file"""
        try:
            doc = Document(io.BytesIO(content))
            text_parts = []
            
            for para in doc.paragraphs:
                if para.text.strip():
                    text_parts.append(para.text)
            
            for table in doc.tables:
                for row in table.rows:
                    row_text = " | ".join([cell.text.strip() for cell in row.cells])
                    if row_text.strip():
                        text_parts.append(row_text)
            
            return "\n\n".join(text_parts)
        except Exception as e:
            print(f"Error processing DOCX: {e}")
            return ""
    
    def process_txt(self, content: bytes) -> str:
        """Process TXT file"""
        try:
            return content.decode('utf-8', errors='ignore')
        except Exception as e:
            print(f"Error processing TXT: {e}")
            return ""
    
    def process_file(self, file_name: str, content: bytes) -> str:
        """Process file based on extension"""
        ext = file_name.lower().split('.')[-1]
        
        processors = {
            'csv': self.process_csv,
            'xlsx': self.process_xlsx,
            'xls': self.process_xlsx,
            'pdf': self.process_pdf,
            'docx': self.process_docx,
            'doc': self.process_docx,
            'txt': self.process_txt
        }
        
        processor = processors.get(ext)
        if processor:
            text = processor(content)
            return self.clean_text(text)
        else:
            print(f"Unsupported file type: {ext}")
            return ""


class TextChunker:
    """Chunks text into smaller overlapping pieces"""
    
    @staticmethod
    def chunk_text(text: str, chunk_size: int = CHUNK_SIZE, 
                   overlap: int = CHUNK_OVERLAP) -> List[str]:
        """Split text into overlapping chunks"""
        if not text or not text.strip():
            return []
        
        # Split by double newlines first (paragraphs/records)
        paragraphs = text.split('\n\n')
        chunks = []
        current_chunk = []
        current_length = 0
        
        for para in paragraphs:
            para = para.strip()
            if not para:
                continue
                
            para_length = len(para)
            
            # If single paragraph is too long, split it further
            if para_length > chunk_size * 1.5:
                # Split long paragraph into sentences
                sentences = re.split(r'(?<=[.!?])\s+', para)
                for sentence in sentences:
                    if current_length + len(sentence) > chunk_size and current_chunk:
                        chunk_text = '\\n\\n'.join(current_chunk)
                        chunks.append(chunk_text)
                        
                        # Add overlap
                        if len(chunk_text) > overlap:
                            overlap_text = chunk_text[-overlap:].strip()
                            current_chunk = [overlap_text, sentence]
                            current_length = len(overlap_text) + len(sentence) + 2
                        else:
                            current_chunk = [sentence]
                            current_length = len(sentence)
                    else:
                        current_chunk.append(sentence)
                        current_length += len(sentence) + 2
            elif current_length + para_length > chunk_size and current_chunk:
                chunk_text = '\\n\\n'.join(current_chunk)
                chunks.append(chunk_text)
                
                # Add overlap
                if len(chunk_text) > overlap:
                    overlap_text = chunk_text[-overlap:].strip()
                    current_chunk = [overlap_text, para]
                    current_length = len(overlap_text) + para_length + 2
                else:
                    current_chunk = [para]
                    current_length = para_length
            else:
                current_chunk.append(para)
                current_length += para_length + 2
        
        if current_chunk:
            chunks.append('\\n\\n'.join(current_chunk))
        
        return chunks


class VectorStore:
    """Manages FAISS vector store with optimized batch processing"""
    
    def __init__(self, embedding_model_name: str = EMBEDDING_MODEL):
        print(f"Loading embedding model: {embedding_model_name}")
        self.model = SentenceTransformer(embedding_model_name)
        self.index = None
        self.documents = []
        self.metadata = []
        print(f"Embedding model loaded (dimension: {self.model.get_sentence_embedding_dimension()})")
    
    def add_documents(self, chunks: List[str], metadata: List[Dict]):
        """Add documents to the vector store with optimized batch processing"""
        if not chunks:
            print("No chunks to add")
            return
        
        print(f"Generating embeddings for {len(chunks)} chunks...")
        start_time = time.time()
        
        # Generate embeddings in optimized batches
        all_embeddings = []
        for i in range(0, len(chunks), EMBEDDING_BATCH_SIZE):
            batch = chunks[i:i + EMBEDDING_BATCH_SIZE]
            batch_embeddings = self.model.encode(
                batch, 
                show_progress_bar=False,
                batch_size=EMBEDDING_BATCH_SIZE
            )
            all_embeddings.append(batch_embeddings)
        
        if all_embeddings:
            embeddings_matrix = np.vstack(all_embeddings).astype('float32')
            
            elapsed = time.time() - start_time
            print(f"Embeddings generated in {elapsed:.2f}s ({len(chunks)/elapsed:.1f} chunks/sec)")
            
            # Initialize or update FAISS index
            if self.index is None:
                dimension = embeddings_matrix.shape[1]
                self.index = faiss.IndexFlatL2(dimension)
                print(f"Created FAISS index with dimension {dimension}")
            
            self.index.add(embeddings_matrix)
            self.documents.extend(chunks)
            self.metadata.extend(metadata)
            
            print(f"Added {len(chunks)} documents to vector store (total: {self.index.ntotal})")
    
    def search(self, query: str, top_k: int = TOP_K) -> List[Tuple[str, float]]:
        """Search for similar documents returning (doc, score) tuples"""
        if self.index is None or self.index.ntotal == 0:
            return []
        
        query_embedding = self.model.encode([query]).astype('float32')
        
        k = min(top_k, self.index.ntotal)
        distances, indices = self.index.search(query_embedding, k)
        
        results = []
        for score, idx in zip(distances[0], indices[0]):
            if 0 <= idx < len(self.documents):
                results.append((
                    self.documents[idx],
                    float(score)
                ))
        
        return results


class CacheManager:
    """Manages query response caching with normalization"""
    
    def __init__(self, blob_manager: AzureBlobManager):
        self.blob_manager = blob_manager
        self.local_cache = {}
        self.blob_available = False  # Hardcoded to False to bypass Azure Blob Storage for now
        print("Cache manager initialized")
    
    @staticmethod
    def get_query_hash(query: str) -> str:
        """
        Generate hash for normalized query.
        Handles font sensitivity and case sensitivity using unicode normalization.
        """
        # Normalize unicode characters to NFKD form (handles compatibility characters, fonts, etc.)
        normalized = unicodedata.normalize('NFKD', query)
        # Convert to lowercase and strip whitespace
        normalized = normalized.lower().strip()
        # Remove extra whitespace
        normalized = re.sub(r'\s+', ' ', normalized)
        
        return hashlib.md5(normalized.encode('utf-8')).hexdigest()
    
    def get_cached_response(self, query: str) -> Optional[Tuple[str, int]]:
        """Get cached response if exists"""
        query_hash = self.get_query_hash(query)
        
        # Check local cache first
        if query_hash in self.local_cache:
            print(f"Cache hit (local): {query_hash[:8]}...")
            data = self.local_cache[query_hash]
            return data.get('response'), data.get('confidence', 0)
        
        # Skip blob check if blob is unavailable
        if not self.blob_available:
            return None
        
        # Check blob storage
        cache_blob_name = f"{CACHE_FOLDER_NAME}/{query_hash}.json"
        
        if self.blob_manager.blob_exists(cache_blob_name):
            try:
                content = self.blob_manager.download_blob(cache_blob_name)
                if content:
                    cached_data = json.loads(content.decode('utf-8'))
                    self.local_cache[query_hash] = cached_data
                    print(f"Cache hit (blob): {query_hash[:8]}...")
                    return cached_data.get('response'), cached_data.get('confidence', 0)
            except Exception as e:
                print(f"Error loading cache: {e}")
                self.blob_available = False
        
        return None
    
    def save_to_cache(self, query: str, response: str, confidence: int) -> bool:
        """Save response to cache"""
        query_hash = self.get_query_hash(query)
        
        cache_data = {
            'query': query,
            'query_hash': query_hash,
            'response': response,
            'confidence': confidence,
            'cached_at': datetime.now().isoformat()
        }
        
        # Save to local cache
        self.local_cache[query_hash] = cache_data
        
        # Skip blob upload if blob is unavailable
        if not self.blob_available:
            return True
        
        # Save to blob storage
        cache_blob_name = f"{CACHE_FOLDER_NAME}/{query_hash}.json"
        try:
            json_data = json.dumps(cache_data, indent=2, ensure_ascii=False).encode('utf-8')
            success = self.blob_manager.upload_blob(cache_blob_name, json_data)
            if success:
                print(f"Cached response: {query_hash[:8]}...")
            return success
        except Exception as e:
            print(f"Error uploading cache to blob: {e}")
            self.blob_available = False
            return True  # Still saved locally


class LLMClient:
    """Client for Azure AI Llama model"""
    
    def __init__(self):
        self.azure_client = ChatCompletionsClient(
            endpoint=AZURE_ENDPOINT,
            credential=AzureKeyCredential(AZURE_API_KEY),
            api_version="2024-05-01-preview"
        )
        self.model = MODEL_NAME
        print(f"LLM client initialized: {MODEL_NAME}")
    
    def generate_response(self, prompt: str, system_prompt: str = None, 
                         max_tokens: int = 2000, temperature: float = 0.2) -> str:
        """Generate response from LLM"""
        messages = []
        messages.append(UserMessage(content=prompt))
        
        try:
            response = self.azure_client.complete(
                messages=messages,
                model=self.model,
                temperature=temperature,
                max_tokens=max_tokens,
                timeout=REQUEST_TIMEOUT
            )
            return response.choices[0].message.content.strip()
            
        except Exception as e:
            return f"Error calling LLM: {str(e)}"


class TicketResolutionChatbot:
    """Main chatbot orchestrator"""
    
    def __init__(self):
        print("\n" + "="*70)
        print("Initializing Ticket Resolution Chatbot")
        print("="*70 + "\n")
        
        # Initialize components
        self.blob_manager = AzureBlobManager()
        self.doc_processor = DocumentProcessor()
        self.chunker = TextChunker()
        self.vector_store = VectorStore()
        self.cache_manager = CacheManager(self.blob_manager)
        self.llm_client = LLMClient()
        
        # Load data
        self.data_loaded = False
        self.load_and_index_data()
    
    def process_single_file(self, file_name: str) -> List[Tuple[str, Dict]]:
        """Worker function to process a single file"""
        try:
            # Download file
            content = self.blob_manager.download_blob(file_name)
            if not content:
                return []
            
            # Process based on file type
            text = self.doc_processor.process_file(file_name, content)
            if not text:
                return []
            
            # Chunk text
            chunks = self.chunker.chunk_text(text)
            
            # Create metadata for each chunk
            file_results = []
            for i, chunk in enumerate(chunks):
                metadata = {
                    'source': file_name,
                    'chunk_id': i,
                    'total_chunks': len(chunks),
                    'timestamp': datetime.now().isoformat()
                }
                file_results.append((chunk, metadata))
            
            print(f"  Processed {file_name}: {len(chunks)} chunks")
            return file_results
            
        except Exception as e:
            print(f"Error processing {file_name}: {e}")
            return []

    def load_and_index_data(self):
        """Load all files from Azure and index them using batch processing"""
        print(f"\nLoading files from: {FOLDER_NAME}/")
        files = self.blob_manager.list_files_in_folder(FOLDER_NAME)
        
        if not files:
            print(f"No files found in {FOLDER_NAME}/")
            return
        
        print(f"Found {len(files)} files. Starting batch processing...")
        
        all_chunks = []
        all_metadata = []
        
        # Use ThreadPoolExecutor for parallel file processing
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            future_to_file = {executor.submit(self.process_single_file, f): f for f in files}
            
            for future in as_completed(future_to_file):
                file_results = future.result()
                for chunk, metadata in file_results:
                    all_chunks.append(chunk)
                    all_metadata.append(metadata)
        
        # Index in vector store
        if all_chunks:
            print(f"\nTotal chunks extracted: {len(all_chunks)}")
            # VectorStore already handles batch embedding generation internally
            self.vector_store.add_documents(all_chunks, all_metadata)
            self.data_loaded = True
            print("\nData loading and indexing complete!\n")
        else:
            print("\nNo data to index\n")

    def calculate_confidence(self, results: List[Tuple[str, float]]) -> int:
        """
        FAISS returns distance score.
        Lower distance = more similar.
        Convert to bounded similarity between 0-100.
        """
        if not results:
            return 0

        scores = [score for _, score in results]

        # Convert distance to similarity safely
        similarities = [1 / (1 + score) for score in scores]
        
        if not similarities:
            return 0

        avg_similarity = sum(similarities) / len(similarities)

        confidence = round(avg_similarity * 100)

        # Safety clamp
        if confidence < 0:
            confidence = 0
        if confidence > 100:
            confidence = 100

        return confidence

    def build_context_prompt(self, query: str, context: str) -> str:
        return f"""
You are an intelligent SaaS Support Assistant.

CRITICAL INSTRUCTION FOR RESOLUTIONS:
Below are resolutions from similar historical tickets. You MUST use these as the PRIMARY basis for all your suggested steps.

1. Recommended Actions: These are very BASIC, safe, user-facing troubleshooting steps.
2. L1 / L2 Steps: These are ADVANCED, support-engineer-only steps to diagnose and fix the issue.
Both tiers must be grounded (even if partially) in the historical resolutions.

Based on the retrieved historical tickets below,
analyze the user's request and respond strictly in this format:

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

Keep response concise.
No email tone.
No markdown.
No JSON.
No explanations.

{CRITICAL_RULES}

User Request:
{query}

Retrieved Historical Context:
{context}
"""

    def build_generic_prompt(self, query: str) -> str:
        return f"""
You are an intelligent SaaS Advisory Assistant.

No highly similar historical tickets were found.

Based only on the user's request, provide structured professional guidance.

CRITICAL INSTRUCTION FOR RESOLUTIONS:
You MUST structure your suggested steps into these two tiers:
1. Recommended Actions: Very BASIC, safe, user-facing troubleshooting steps.
2. L1 / L2 Steps: ADVANCED, support-engineer-only steps to diagnose and fix the issue.

Follow this exact format:

Root Cause:
(one line probable issue)

Suggested Action:
(one line quick fix or next step)

Recommended Department:
(domain most relevant)

Suggested Priority:
(High / Medium / Low)

Estimated Fix Time:
(e.g., 2 hours, 1 day)

Escalation Required:
(Yes or No logically)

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

Keep concise.
No apologies.
No markdown.
No long paragraphs.

{CRITICAL_RULES}

User Request:
{query}
"""

    def analyze_incident(self, query: str) -> Tuple[str, int, bool]:
        """
        Analyze a single incident query.
        Returns: (response, confidence, from_cache)
        """
        if not query or not query.strip():
            return "Please provide a valid query.", 0, False

        # Step 1: Check cache
        cached = self.cache_manager.get_cached_response(query)
        if cached:
            response, confidence = cached
            return response, confidence, True

        if not self.data_loaded:
             return "No data loaded. Please ensure Azure Storage has files.", 0, False

        # Step 2: Search vector store
        # Logic matches rag_engine.py
        results = self.vector_store.search(query, top_k=3)
        
        context = "\\n\\n".join([doc for doc, _ in results])
        confidence = self.calculate_confidence(results)

        # Step 3: Build Prompt
        if confidence >= THRESHOLD:
            prompt = self.build_context_prompt(query, context)
        else:
            prompt = self.build_generic_prompt(query)

        # Step 4: Call LLM
        response = self.llm_client.generate_response(prompt)

        # Step 5: Save to cache
        self.cache_manager.save_to_cache(query, response, confidence)

        return response, confidence, False


# ---------------------------
# Streamlit Interface
# ---------------------------
def main():
    st.set_page_config(layout="wide", page_title="Root Cause Analysis")
    st.title("Root Cause Analysis")

    # Initialize Chatbot (Cached Resource)
    @st.cache_resource(show_spinner="Connecting to Azure Storage and building index...")
    def get_chatbot():
        return TicketResolutionChatbot()

    try:
        chatbot = get_chatbot()
    except Exception as e:
        st.error(f"Failed to initialize chatbot: {e}")
        return

    # Check for shareable link query param
    query_params = st.query_params
    prefilled_query = query_params.get("q", "")

    query = st.text_area("Enter your issue", value=prefilled_query)

    if st.button("Analyze"):
        if not query:
            st.warning("Please enter a query.")
        else:
            start_time = time.time()

            with st.spinner("Analyzing..."):
                response, confidence, from_cache = chatbot.analyze_incident(query)

            elapsed = round(time.time() - start_time, 2)

            # Store results in session state
            st.session_state["last_query"] = query
            st.session_state["last_response"] = response
            st.session_state["last_confidence"] = confidence
            st.session_state["last_from_cache"] = from_cache
            st.session_state["last_elapsed"] = elapsed

    # Display results if available
    if "last_response" in st.session_state:
        response = st.session_state["last_response"]
        confidence = st.session_state["last_confidence"]
        from_cache = st.session_state.get("last_from_cache", False)

        if from_cache:
            st.caption("⚡ Result retrieved from cache")

        # -----------------------------
        # SAFE STRUCTURED PARSER
        # -----------------------------
        structured = {}
        current_key = None
        
        # Use simple newline split
        for raw_line in response.split("\n"):
            line = raw_line.strip()

            if not line:
                continue

            # Section header (has colon, not bullet)
            if ":" in line and not line.startswith("-"):
                parts = line.split(":", 1)
                if len(parts) == 2:
                    key, value = parts
                    key = key.strip().replace('*', '').replace('#', '')
                    value = value.strip()

                    # If value exists inline
                    if value:
                        structured[key] = value
                        current_key = None
                    else:
                        structured[key] = []
                        current_key = key

            # Bullet under section
            elif line.startswith("-") and current_key:
                if not isinstance(structured.get(current_key), list):
                    structured[current_key] = []
                structured[current_key].append(line[1:].strip())

        # -----------------------------
        # UI DISPLAY
        # -----------------------------

        st.markdown("---")

        col1, col2 = st.columns(2)

        col1.markdown("### Root Cause")
        col1.write(structured.get("Root Cause", "Not identified"))

        col2.markdown("### Recommended Department")
        col2.write(structured.get("Recommended Department", "N/A"))
        col2.markdown("### Suggested Priority")
        col2.write(structured.get("Suggested Priority", "N/A"))

        st.markdown("### Recommended Actions")
        actions = structured.get("Recommended Actions", [])
        if isinstance(actions, list):
            for step in actions:
                st.write(f"- {step}")
        else:
            st.write(actions)
            
        st.markdown("""
        **For any additional support reach out to:**  
        📞 PH: +1234567890  
        📧 Mail: mailid@support.org
        """)

        escalation = structured.get("Escalation Required", "No")

        if isinstance(escalation, str) and escalation.lower() == "yes":
            st.error("Escalation Required (L2)")

            st.markdown("### L2 Steps")
            steps = structured.get("Provide L2 Steps", [])
        else:
            st.success("Handled at L1")

            st.markdown("### L1 Steps")
            steps = structured.get("Provide L1 Steps", [])

        if isinstance(steps, list):
            for step in steps:
                st.write(f"- {step}")
        else:
            st.write(steps)

        st.markdown("---")

        # Confidence Score
        st.markdown("### Confidence Score")
        st.write(f"{confidence}%")

if __name__ == "__main__":
    main()
