import { IoWarning } from "react-icons/io5";
import { HiLightningBolt } from "react-icons/hi";

export default function ReportIncident({
    description,
    onDescriptionChange,
    onAnalyze,
    isAnalyzing,
}) {
    return (
        <div className="section-card">
            <div className="section-header orange">
                <IoWarning className="section-header-icon" />
                REPORT INCIDENT
            </div>

            <textarea
                className="report-textarea"
                placeholder="Describe the incident... (e.g., 502 errors spiking on /api/users endpoint)"
                value={description}
                onChange={(e) => onDescriptionChange(e.target.value)}
                rows={5}
            />

            <div className="report-actions">
                <button
                    className="analyze-btn"
                    onClick={onAnalyze}
                    disabled={!description.trim() || isAnalyzing}
                >
                    {isAnalyzing ? (
                        <>
                            <span className="spinner" />
                            Analyzing...
                        </>
                    ) : (
                        <>
                            <HiLightningBolt className="btn-icon" />
                            Analyze
                        </>
                    )}
                </button>
            </div>
        </div>
    );
}
