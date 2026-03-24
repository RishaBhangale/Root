import { useState, useEffect } from "react";
import { getLiveTickets } from "../services/api";

export default function LiveTickets({ onTicketClick }) {
    const [tickets, setTickets] = useState([]);
    const [loading, setLoading] = useState(true);

    // Poll every 3 seconds for near-instant updates
    useEffect(() => {
        fetchTickets();
        const interval = setInterval(fetchTickets, 3000);
        return () => clearInterval(interval);
    }, []);

    async function fetchTickets() {
        try {
            const data = await getLiveTickets();
            setTickets(data);
        } catch {
            // silent
        } finally {
            setLoading(false);
        }
    }

    function timeAgo(isoStr) {
        const diff = Date.now() - new Date(isoStr).getTime();
        const mins = Math.floor(diff / 60000);
        if (mins < 1) return "just now";
        if (mins < 60) return `${mins}m ago`;
        const hrs = Math.floor(mins / 60);
        return `${hrs}h ago`;
    }

    function priorityClass(p) {
        const pl = (p || "medium").toLowerCase();
        if (pl.includes("high") || pl.includes("p1") || pl.includes("critical")) return "lt-priority-high";
        if (pl.includes("low") || pl.includes("p3")) return "lt-priority-low";
        return "lt-priority-medium";
    }

    if (loading) {
        return (
            <div className="lt-section">
                <div className="lt-title-bar">
                    <span className="lt-pulse" />
                    Live Tickets
                </div>
                <div className="lt-loading">Loading…</div>
            </div>
        );
    }

    return (
        <div className="lt-section">
            <div className="lt-title-bar">
                <span className="lt-pulse" />
                Live Tickets
                {tickets.length > 0 && (
                    <span className="lt-count">{tickets.length}</span>
                )}
            </div>

            {tickets.length === 0 ? (
                <div className="lt-empty">No active tickets from end users yet.</div>
            ) : (
                <div className="lt-list">
                    {tickets.map((t) => (
                        <div 
                            key={t.id} 
                            className="lt-card"
                            onClick={() => onTicketClick && onTicketClick(t)}
                            style={{ cursor: "pointer", transition: "all 0.2s ease" }}
                        >
                            <div className="lt-card-header">
                                <span className="lt-id">{t.id}</span>
                                {t.occurrences > 1 && (
                                    <span className="lt-occurrences">×{t.occurrences}</span>
                                )}
                                <span className={`lt-priority ${priorityClass(t.priority)}`}>
                                    {t.priority}
                                </span>
                                <span className="lt-time">{timeAgo(t.timestamp)}</span>
                            </div>
                            <div className="lt-query">{t.query}</div>
                            {t.rootCause && (
                                <div className="lt-root-cause">
                                    <span className="lt-rc-label">AI Root Cause:</span> {t.rootCause}
                                </div>
                            )}
                            <div className="lt-card-footer">
                                <span className="lt-dept">{t.department}</span>
                                <span className="lt-confidence">
                                    Confidence: {t.confidence}%
                                </span>
                                {t.escalation && (
                                    <span className="lt-escalation">ESCALATION</span>
                                )}
                            </div>
                        </div>
                    ))}
                </div>
            )}
        </div>
    );
}
