import { IoLayers, IoFlag } from "react-icons/io5";

export default function IncidentCard({ incident, onClick }) {
    const severity = incident.Severity || "MEDIUM";
    const severityClass = severity.toLowerCase();

    return (
        <div
            className={`incident-card ${severityClass}`}
            onClick={() => onClick(incident)}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") onClick(incident);
            }}
        >
            <div className="incident-card-header">
                <span className="incident-id">
                    <span className={`severity-dot ${severityClass}`} />
                    {incident.Ticket_ID}
                </span>
                <span className={`severity-badge ${severityClass}`}>
                    {severity}
                </span>
            </div>

            <div className="incident-title">{incident.Issue_Summary}</div>
            <div className="incident-desc">
                {incident.Issue_Description
                    ? incident.Issue_Description.substring(0, 120)
                    : "No description available."}
            </div>

            <div className="incident-meta">
                {incident.Type && (
                    <span className="incident-meta-item">
                        <IoLayers />
                        {incident.Type}
                    </span>
                )}
                {incident.Queue && (
                    <span className="incident-meta-item">
                        <IoFlag />
                        {incident.Queue}
                    </span>
                )}
                {incident.Language && (
                    <span className="incident-meta-item">
                        {incident.Language}
                    </span>
                )}
            </div>
        </div>
    );
}
