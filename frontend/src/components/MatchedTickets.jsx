import { IoTicket } from "react-icons/io5";

export default function MatchedTickets({ tickets, onTicketClick }) {
    if (!tickets || tickets.length === 0) return null;

    return (
        <div className="matched-tickets-standalone">
            <div className="matched-tickets-standalone-header">
                <IoTicket className="matched-tickets-standalone-icon" />
                <span className="matched-tickets-standalone-title">Matched Tickets</span>
            </div>
            <div className="matched-tickets-list">
                {tickets.map((ticket, idx) => (
                    <div
                        key={idx}
                        className="matched-ticket-item"
                        onClick={() => onTicketClick && onTicketClick(ticket.ticket_id)}
                    >
                        <div className="matched-ticket-top">
                            <span className="matched-ticket-id">{ticket.ticket_id}</span>
                            <span className={`matched-ticket-similarity ${ticket.similarity >= 70 ? "high" :
                                ticket.similarity >= 40 ? "medium" : "low"
                                }`}>
                                {ticket.similarity}% match
                            </span>
                        </div>
                        <div className="matched-ticket-title">{ticket.issue_title}</div>
                        <div className="matched-ticket-meta">
                            {ticket.queue && <span>{ticket.queue}</span>}
                            {ticket.priority && <span>Priority: {ticket.priority}</span>}
                            {ticket.type && <span>{ticket.type}</span>}
                        </div>
                    </div>
                ))}
            </div>
        </div>
    );
}
