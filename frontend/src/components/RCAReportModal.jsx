import { useEffect, useRef } from "react";
import {
    IoClose,
    IoPrint,
    IoTime,
    IoShieldCheckmark,
    IoConstruct,
    IoBulb,
    IoDocumentText,
} from "react-icons/io5";

export default function RCAReportModal({ report, analysisResult, onClose }) {
    const reportRef = useRef(null);

    useEffect(() => {
        const handleKey = (e) => {
            if (e.key === "Escape") onClose();
        };
        document.addEventListener("keydown", handleKey);
        return () => document.removeEventListener("keydown", handleKey);
    }, [onClose]);

    useEffect(() => {
        document.body.style.overflow = "hidden";
        return () => { document.body.style.overflow = ""; };
    }, []);

    if (!report) return null;

    const handlePrint = () => {
        window.print();
    };

    return (
        <div className="modal-overlay" onClick={onClose}>
            <div
                className="rca-modal-content"
                onClick={(e) => e.stopPropagation()}
                ref={reportRef}
            >
                {/* Toolbar (hidden in print) */}
                <div className="rca-toolbar no-print">
                    <div className="rca-toolbar-title">
                        <IoDocumentText />
                        RCA Report
                    </div>
                    <div className="rca-toolbar-actions">
                        <button className="rca-print-btn" onClick={handlePrint}>
                            <IoPrint />
                            Print / Export PDF
                        </button>
                        <button className="modal-close-btn" onClick={onClose} aria-label="Close">
                            <IoClose />
                        </button>
                    </div>
                </div>

                {/* Report Content */}
                <div className="rca-report" id="rca-report-printable">
                    {/* Report Header */}
                    <div className="rca-header">
                        <div className="rca-header-top">
                            <h1 className="rca-report-title">Root Cause Analysis Report</h1>
                            <span className={`severity-badge ${report.severity.toLowerCase()}`}>
                                {report.severity}
                            </span>
                        </div>
                        <div className="rca-header-meta">
                            <span className="rca-meta-item">
                                <strong>Incident:</strong> {report.incidentId}
                            </span>
                            <span className="rca-meta-item">
                                <strong>Title:</strong> {report.title}
                            </span>
                            <span className="rca-meta-item">
                                <strong>Date:</strong> {report.reportDate}
                            </span>
                            <span className="rca-meta-item">
                                <strong>Prepared by:</strong> {report.preparedBy}
                            </span>
                        </div>
                    </div>

                    {/* Section 1: Timeline */}
                    <div className="rca-section">
                        <div className="rca-section-title">
                            <IoTime className="rca-section-icon" />
                            1. Incident Timeline
                        </div>
                        <div className="rca-timeline">
                            {report.timeline.map((entry, idx) => (
                                <div key={idx} className="rca-timeline-entry">
                                    <div className="rca-timeline-dot" />
                                    <div className="rca-timeline-time">{entry.time}</div>
                                    <div className="rca-timeline-event">{entry.event}</div>
                                </div>
                            ))}
                        </div>
                    </div>

                    {/* Section 2: Root Cause */}
                    <div className="rca-section">
                        <div className="rca-section-title">
                            <IoShieldCheckmark className="rca-section-icon" />
                            2. Root Cause
                        </div>
                        <div className="rca-section-body">{report.rootCause}</div>
                        {analysisResult && (
                            <div className="rca-confidence-bar">
                                <span>Confidence: {analysisResult.confidence}%</span>
                                <div className="rca-bar-track">
                                    <div
                                        className="rca-bar-fill"
                                        style={{ width: `${analysisResult.confidence}%` }}
                                    />
                                </div>
                            </div>
                        )}
                    </div>

                    {/* Section 3: Resolution */}
                    <div className="rca-section">
                        <div className="rca-section-title">
                            <IoConstruct className="rca-section-icon" />
                            3. Resolution Steps
                        </div>
                        <div className="rca-section-body rca-resolution">
                            {report.resolution}
                        </div>
                    </div>

                    {/* Section 4: Preventative Measures */}
                    <div className="rca-section">
                        <div className="rca-section-title">
                            <IoBulb className="rca-section-icon" />
                            4. Preventative Measures
                        </div>
                        <ul className="rca-prevent-list">
                            {report.preventativeMeasures.map((measure, idx) => (
                                <li key={idx}>{measure}</li>
                            ))}
                        </ul>
                    </div>

                    {/* Footer */}
                    <div className="rca-footer">
                        <span>Generated by Incident Analyzer AI</span>
                        <span>Report ID: {report.incidentId}-RCA</span>
                    </div>
                </div>
            </div>
        </div>
    );
}
