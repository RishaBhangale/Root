import { IoWarning } from "react-icons/io5";
import IncidentCard from "./IncidentCard";

export default function PastIncidents({ incidents, onIncidentClick }) {
    return (
        <div className="section-card past-incidents">
            <div className="section-header orange">
                <IoWarning className="section-header-icon" />
                PAST INCIDENTS
            </div>

            <div className="incidents-list">
                {incidents.map((incident) => (
                    <IncidentCard
                        key={incident.Ticket_ID}
                        incident={incident}
                        onClick={onIncidentClick}
                    />
                ))}

                {incidents.length === 0 && (
                    <div style={{ color: "var(--text-muted)", textAlign: "center", padding: "20px" }}>
                        No past incidents found.
                    </div>
                )}
            </div>
        </div>
    );
}
