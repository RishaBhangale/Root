import { useState, useRef, useEffect } from "react";
import { getSourceStatus, uploadSource } from "../services/api";

export default function DataSourceSelector({ onSourceReady }) {
    const [status, setStatus] = useState(null);
    const [loading, setLoading] = useState(true);
    const [uploading, setUploading] = useState(false);
    const [uploadResult, setUploadResult] = useState(null);
    const [error, setError] = useState(null);
    const [dragOver, setDragOver] = useState(false);
    const fileInputRef = useRef(null);

    // Check source status on mount
    useEffect(() => {
        checkStatus();
    }, []);

    async function checkStatus() {
        setLoading(true);
        try {
            const s = await getSourceStatus();
            setStatus(s);
            // If data is already loaded (blob or previous upload), auto-proceed
            if (s.type !== "none" && s.total_rows > 0) {
                onSourceReady(s);
            }
        } catch {
            setStatus({ type: "none", blob_available: false, total_rows: 0 });
        } finally {
            setLoading(false);
        }
    }

    async function handleFile(file) {
        if (!file) return;
        const fname = file.name.toLowerCase();
        if (!fname.endsWith(".xlsx") && !fname.endsWith(".xls") && !fname.endsWith(".csv")) {
            setError("Please upload a .xlsx, .xls, or .csv file");
            return;
        }
        if (file.size > 10 * 1024 * 1024) {
            setError("File too large. Maximum size is 10 MB.");
            return;
        }

        setUploading(true);
        setError(null);
        setUploadResult(null);
        try {
            const result = await uploadSource(file);
            setUploadResult(result);
            setStatus({ type: "upload", file_name: result.file_name, total_rows: result.total_rows, blob_available: status?.blob_available });
            // Auto-proceed after successful upload
            setTimeout(() => onSourceReady(result), 1200);
        } catch (err) {
            setError(err.message || "Upload failed");
        } finally {
            setUploading(false);
        }
    }

    function handleDrop(e) {
        e.preventDefault();
        setDragOver(false);
        const file = e.dataTransfer.files[0];
        handleFile(file);
    }

    function useBlob() {
        if (status?.blob_available && status?.total_rows > 0) {
            onSourceReady(status);
        }
    }

    if (loading) {
        return (
            <div className="ds-card">
                <div className="ds-loading">
                    <div className="ds-spinner" />
                    <span>Checking data source…</span>
                </div>
            </div>
        );
    }

    return (
        <div className="ds-card">
            <h3 className="ds-title">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <ellipse cx="12" cy="5" rx="9" ry="3" />
                    <path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3" />
                    <path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5" />
                </svg>
                Select Data Source
            </h3>

            <div className="ds-options">
                {/* Option 1: Azure Blob */}
                <div className={`ds-option ${status?.blob_available && status?.total_rows > 0 ? "" : "ds-option-disabled"}`}>
                    <div className="ds-option-header">
                        <span className={`ds-status-dot ${status?.blob_available ? "ds-dot-green" : "ds-dot-red"}`} />
                        <span className="ds-option-label">Default Knowledge Base</span>
                    </div>
                    <p className="ds-option-desc">
                        {status?.blob_available
                            ? `Azure Blob — ${status.total_rows} records loaded`
                            : "Azure Blob Storage is currently unavailable"
                        }
                    </p>
                    {status?.blob_available && status?.total_rows > 0 && (
                        <button className="ds-btn ds-btn-outline" onClick={useBlob}>
                            Use Blob Data
                        </button>
                    )}
                </div>

                {/* Divider */}
                <div className="ds-divider">
                    <span>OR</span>
                </div>

                {/* Option 2: Upload */}
                <div className="ds-option">
                    <div
                        className={`ds-dropzone ${dragOver ? "ds-dropzone-active" : ""} ${uploading ? "ds-dropzone-uploading" : ""}`}
                        onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
                        onDragLeave={() => setDragOver(false)}
                        onDrop={handleDrop}
                        onClick={() => fileInputRef.current?.click()}
                    >
                        <input
                            ref={fileInputRef}
                            type="file"
                            accept=".xlsx,.xls,.csv"
                            style={{ display: "none" }}
                            onChange={(e) => handleFile(e.target.files[0])}
                        />
                        {uploading ? (
                            <div className="ds-uploading-state">
                                <div className="ds-spinner" />
                                <span>Processing file & building index…</span>
                            </div>
                        ) : uploadResult ? (
                            <div className="ds-upload-success">
                                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#16a34a" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                                    <polyline points="20 6 9 17 4 12" />
                                </svg>
                                <span>{uploadResult.file_name} — {uploadResult.total_rows} rows, {uploadResult.total_chunks} chunks indexed</span>
                            </div>
                        ) : (
                            <>
                                <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
                                    <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                                    <polyline points="14 2 14 8 20 8" />
                                    <line x1="12" y1="18" x2="12" y2="12" />
                                    <line x1="9" y1="15" x2="12" y2="12" />
                                    <line x1="15" y1="15" x2="12" y2="12" />
                                </svg>
                                <span className="ds-dropzone-text">Drag & drop your file here</span>
                                <span className="ds-dropzone-hint">or click to browse</span>
                                <span className="ds-dropzone-formats">.xlsx, .xls, .csv · Max 10 MB</span>
                            </>
                        )}
                    </div>
                </div>
            </div>

            {error && <div className="ds-error">{error}</div>}
        </div>
    );
}
