import { useEffect } from "react";
import {
    IoClose,
    IoDocumentText,
    IoShieldCheckmark,
    IoLayers,
    IoFlag,
    IoLanguage,
    IoGitBranch,
    IoPricetags,
    IoGrid,
    IoConstruct,
    IoText,
} from "react-icons/io5";

export default function IncidentDetailModal({ incident, onClose }) {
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

    if (!incident) return null;

    const severity = incident.Severity || "MEDIUM";

    return (
        <div className="modal-overlay" onClick={onClose}>
            <div className="modal-content" onClick={(e) => e.stopPropagation()}>
                <div className="modal-header">
                    <div className="modal-header-left">
                        <span className="incident-id">{incident.Ticket_ID}</span>
                        <span className={`severity-badge ${severity.toLowerCase()}`}>
                            {severity}
                        </span>
                    </div>
                    <button className="modal-close-btn" onClick={onClose} aria-label="Close">
                        <IoClose />
                    </button>
                </div>

                <div className="modal-body">
                    {/* Issue Title */}
                    <div className="modal-section">
                        <div className="modal-section-title">
                            <IoDocumentText className="modal-section-icon" />
                            Issue Title
                        </div>
                        <div className="modal-section-content">
                            {incident.Issue_Title || incident.Issue_Summary || "N/A"}
                        </div>
                    </div>

                    {/* Issue Description */}
                    <div className="modal-section">
                        <div className="modal-section-title">
                            <IoText className="modal-section-icon" />
                            Issue Description
                        </div>
                        <div className="modal-section-content modal-description">
                            {incident.Issue_Description || "N/A"}
                        </div>
                    </div>

                    {/* Response / Resolution */}
                    <div className="modal-section">
                        <div className="modal-section-title">
                            <IoConstruct className="modal-section-icon" />
                            Response / Resolution
                        </div>
                        <div className="modal-section-content modal-resolution">
                            {incident.Response_Resolution || incident.Resolution_Steps || "N/A"}
                        </div>
                    </div>

                    {/* Metadata Grid - All Excel Fields */}
                    <div className="modal-meta-grid">
                        <div className="modal-meta-item">
                            <IoLayers className="modal-meta-icon" />
                            <span className="modal-meta-label">Type</span>
                            <span className="modal-meta-value">{incident.Type || "N/A"}</span>
                        </div>
                        <div className="modal-meta-item">
                            <IoGrid className="modal-meta-icon" />
                            <span className="modal-meta-label">Queue / Module</span>
                            <span className="modal-meta-value">{incident.Queue || incident.Module || "N/A"}</span>
                        </div>
                        <div className="modal-meta-item">
                            <IoFlag className="modal-meta-icon" />
                            <span className="modal-meta-label">Priority</span>
                            <span className="modal-meta-value">
                                {incident.Priority_Raw || incident.Priority || "N/A"}
                                {incident.Priority && ` (${incident.Priority})`}
                            </span>
                        </div>
                        <div className="modal-meta-item">
                            <IoShieldCheckmark className="modal-meta-icon" />
                            <span className="modal-meta-label">Severity</span>
                            <span className="modal-meta-value">{severity}</span>
                        </div>
                        <div className="modal-meta-item">
                            <IoLanguage className="modal-meta-icon" />
                            <span className="modal-meta-label">Language</span>
                            <span className="modal-meta-value">{incident.Language || "N/A"}</span>
                        </div>
                        <div className="modal-meta-item">
                            <IoGitBranch className="modal-meta-icon" />
                            <span className="modal-meta-label">Version</span>
                            <span className="modal-meta-value">{incident.Version || "N/A"}</span>
                        </div>
                    </div>

                    {/* Tags */}
                    {incident.Tags && incident.Tags.length > 0 && (
                        <div className="modal-section">
                            <div className="modal-section-title">
                                <IoPricetags className="modal-section-icon" />
                                Tags
                            </div>
                            <div className="modal-tags">
                                {incident.Tags.map((tag, idx) => (
                                    <span key={idx} className="modal-tag">{tag}</span>
                                ))}
                            </div>
                        </div>
                    )}
                </div>
            </div>
        </div>
    );
}
