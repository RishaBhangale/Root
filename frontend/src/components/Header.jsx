const Icons = {
  File: (p) => (
    <svg {...p} xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <polyline points="14 2 14 8 20 8" />
      <line x1="12" y1="18" x2="12" y2="12" />
      <line x1="9" y1="15" x2="12" y2="12" />
      <line x1="15" y1="15" x2="12" y2="12" />
    </svg>
  ),
  Search: (p) => (
    <svg {...p} xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="11" cy="11" r="8" />
      <line x1="21" y1="21" x2="16.65" y2="16.65" />
    </svg>
  ),
  Activity: (p) => (
    <svg {...p} xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" />
    </svg>
  ),
  Download: (p) => (
    <svg {...p} xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
      <polyline points="7 10 12 15 17 10" />
      <line x1="12" y1="15" x2="12" y2="3" />
    </svg>
  )
};

export default function Header({ persona, onSwitchPersona }) {
    const isUser = persona === "user";

    return (
        <header className="hero-header">
            {/* decorative circles */}
            <div className="hero-circle hero-circle-1" />
            <div className="hero-circle hero-circle-2" />

            <div className="hero-content">
                {/* C5i Logo */}
                <div className="hero-logo">
                    <img
                        src="https://www.c5i.ai/wp-content/themes/course5iTheme/new-assets/images/c5i-primary-logo.svg"
                        alt="C5i"
                        className="hero-logo-img"
                    />
                </div>

                {/* Vertical divider */}
                <div className="hero-divider" />

                {/* Title + pills */}
                <div className="hero-text">
                    <h1 className="hero-title">Log Root Analyzer</h1>
                    <div className="hero-pills">
                        <span className="hero-pill">
                            <span style={{ color: "#A78BFA", display: "flex" }}><Icons.File width={12} height={12} /></span>
                            Paste Incident Logs
                        </span>
                        <span className="hero-pill">
                            <span style={{ color: "#A78BFA", display: "flex" }}><Icons.Search width={12} height={12} /></span>
                            AI Root Cause Analysis
                        </span>
                        <span className="hero-pill">
                            <span style={{ color: "#A78BFA", display: "flex" }}><Icons.Activity width={12} height={12} /></span>
                            L1 / L2 Resolution Steps
                        </span>
                        <span className="hero-pill">
                            <span style={{ color: "#A78BFA", display: "flex" }}><Icons.Download width={12} height={12} /></span>
                            Matched Tickets
                        </span>
                    </div>
                </div>

                {/* Profile / Persona Controls */}
                {persona && (
                    <div className="hero-profile">
                        <span className={`hero-persona-badge ${isUser ? "user" : "support"}`}>
                            {isUser ? "End User" : "Support Engineer"}
                        </span>
                        <button className="hero-switch-btn" onClick={onSwitchPersona}>
                            Switch
                        </button>
                    </div>
                )}
            </div>
        </header>
    );
}
