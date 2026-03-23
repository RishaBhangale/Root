import { useState } from "react";

export default function PersonaSelector({ onSelect }) {
    const [hovering, setHovering] = useState(null);

    const personas = [
        {
            id: "user",
            icon: (
                <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
                    <circle cx="12" cy="7" r="4" />
                </svg>
            ),
            title: "I need help with an issue",
            description: "Get quick, plain-language guidance and recommended next steps.",
            tag: "End User",
        },
        {
            id: "support",
            icon: (
                <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z" />
                </svg>
            ),
            title: "I'm investigating an incident",
            description: "Full RCA cockpit with L1/L2 steps, matched tickets, history, and reports.",
            tag: "Support Engineer",
        },
    ];

    return (
        <div className="persona-selector-backdrop">
            <div className="persona-selector">
                <div className="persona-header">
                    <img
                        src="https://www.c5i.ai/wp-content/themes/course5iTheme/new-assets/images/c5i-primary-logo.svg"
                        alt="C5i"
                        className="persona-logo"
                    />
                    <h2 className="persona-title">Log Root Analyzer</h2>
                    <p className="persona-subtitle">Choose how you'd like to proceed</p>
                </div>

                <div className="persona-cards">
                    {personas.map((p) => (
                        <button
                            key={p.id}
                            className={`persona-card ${hovering === p.id ? "persona-card-hover" : ""}`}
                            onClick={() => onSelect(p.id)}
                            onMouseEnter={() => setHovering(p.id)}
                            onMouseLeave={() => setHovering(null)}
                        >
                            <span className="persona-card-tag">{p.tag}</span>
                            <span className="persona-card-icon">{p.icon}</span>
                            <span className="persona-card-title">{p.title}</span>
                            <span className="persona-card-desc">{p.description}</span>
                        </button>
                    ))}
                </div>
            </div>
        </div>
    );
}
