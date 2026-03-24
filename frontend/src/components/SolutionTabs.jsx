import { useState } from "react";
import {
    IoConstruct,
    IoCog,
    IoCheckmarkCircle,
    IoDocumentText,
    IoCall,
    IoMail,
    IoThumbsUp,
    IoThumbsDown,
} from "react-icons/io5";
import { submitFeedback } from "../services/api";

export default function SolutionTabs({ result, persona = "support", query = "", onGenerateReport }) {
    const [activeTab, setActiveTab] = useState("actions");
    const [feedbackState, setFeedbackState] = useState(null); // null | "yes" | "no" | "submitting"

    if (!result) return null;

    const isUser = persona === "user";

    // Build tabs based on persona
    const tabs = isUser
        ? [
              { id: "actions", label: "NEXT STEPS", icon: <IoCheckmarkCircle /> },
          ]
        : [
              { id: "actions", label: "RECOMMENDED ACTIONS", icon: <IoCheckmarkCircle /> },
              { id: "l1", label: "L1 QUICK FIX", icon: <IoConstruct /> },
              { id: "l2", label: "L2 ADVANCED", icon: <IoCog /> },
              { id: "report", label: "REPORT", icon: <IoDocumentText /> },
          ];

    const handleTabClick = (tabId) => {
        if (tabId === "report") {
            onGenerateReport?.();
            return;
        }
        setActiveTab(tabId);
    };

    const l2Steps = (result.l2Solution?.options || []).flatMap((opt) => opt.steps || []);

    // Feedback handler (user persona only)
    const handleFeedback = async (resolved) => {
        setFeedbackState("submitting");
        try {
            await submitFeedback(
                result.ticketId,
                query,
                resolved,
                persona,
                result.recommendedActions || [],
                result
            );
            setFeedbackState(resolved ? "yes" : "no");
        } catch {
            setFeedbackState(resolved ? "yes" : "no");
        }
    };

    return (
        <div className="solution-section">
            <div className="solution-card">
                {/* Tab headers */}
                <div className="tabs-header">
                    {tabs.map((tab) => (
                        <button
                            key={tab.id}
                            className={`tab-btn ${activeTab === tab.id ? "active" : ""} ${tab.id === "report" ? "report-tab" : ""}`}
                            onClick={() => handleTabClick(tab.id)}
                        >
                            {tab.icon}
                            {tab.label}
                        </button>
                    ))}
                </div>

                {/* Tab content */}
                <div className="tab-content">
                    {/* L1 Quick Fix (support only) */}
                    {activeTab === "l1" && !isUser && (
                        <div>
                            <div className="tab-basis">
                                {result.l1Solution.basis}
                                <span className={`resolution-source-badge source-${result.l1Solution.source || "llm"}`}>
                                    {result.l1Solution.source === "historical" ? "📂 Historical Tickets" : result.l1Solution.source === "hybrid" ? "🔀 Hybrid" : "🤖 AI Generated"}
                                </span>
                            </div>
                            <ol className="step-list">
                                {result.l1Solution.steps.map((step, idx) => (
                                    <li key={idx}>{step}</li>
                                ))}
                            </ol>
                        </div>
                    )}

                    {/* L2 Advanced (support only) */}
                    {activeTab === "l2" && !isUser && (
                        <div>
                            <div className="l2-description">
                                {result.l2Solution.description}
                                {result.l2Solution.sourceTag && (
                                    <span className={`resolution-source-badge source-${result.l2Solution.source || "llm"}`}>
                                        {result.l2Solution.source === "historical" ? "📂 Historical Tickets" : result.l2Solution.source === "hybrid" ? "🔀 Hybrid" : "🤖 AI Generated"}
                                    </span>
                                )}
                            </div>
                            <ol className="step-list">
                                {l2Steps.map((step, idx) => (
                                    <li key={idx}>{step}</li>
                                ))}
                            </ol>
                        </div>
                    )}

                    {/* Recommended Actions / Next Steps */}
                    {activeTab === "actions" && (
                        <div>
                            <ul className="verify-list">
                                {(result.recommendedActions || []).map((step, idx) => (
                                    <li key={idx}>
                                        <IoCheckmarkCircle className="verify-icon" />
                                        {step}
                                    </li>
                                ))}
                            </ul>

                            {/* USER: "Did this help?" feedback */}
                            {isUser && (
                                <div className="feedback-section">
                                    {feedbackState === null && (
                                        <>
                                            <div className="feedback-question">Did this solve your issue?</div>
                                            <div className="feedback-buttons">
                                                <button
                                                    className="feedback-btn feedback-yes"
                                                    onClick={() => handleFeedback(true)}
                                                >
                                                    <IoThumbsUp /> Yes, resolved
                                                </button>
                                                <button
                                                    className="feedback-btn feedback-no"
                                                    onClick={() => handleFeedback(false)}
                                                >
                                                    <IoThumbsDown /> No, still facing issue
                                                </button>
                                            </div>
                                        </>
                                    )}
                                    {feedbackState === "submitting" && (
                                        <div className="feedback-msg">Submitting feedback…</div>
                                    )}
                                    {feedbackState === "yes" && (
                                        <div className="feedback-msg feedback-msg-success">
                                            ✓ Great! Glad we could help. This has been logged as auto-resolved.
                                        </div>
                                    )}
                                    {feedbackState === "no" && (
                                        <div className="feedback-escalate">
                                            <div className="feedback-msg feedback-msg-escalate">
                                                We're sorry this didn't resolve your issue. Please contact support:
                                            </div>
                                            <div className="contact-us-items">
                                                <div className="contact-us-item">
                                                    <IoCall className="contact-us-icon" />
                                                    <span>+1234567890</span>
                                                </div>
                                                <div className="contact-us-item">
                                                    <IoMail className="contact-us-icon" />
                                                    <span>mailid@support.org</span>
                                                </div>
                                            </div>
                                        </div>
                                    )}
                                </div>
                            )}

                            {/* SUPPORT: Resolution Console */}
                            {!isUser && (
                                <div className="feedback-section support-resolution-console" style={{ marginTop: '2rem', borderTop: '1px solid #eee', paddingTop: '1.5rem' }}>
                                    {feedbackState === null && (
                                        <>
                                            <div className="feedback-question"><strong>Support Console:</strong> Did this ticket get resolved?</div>
                                            <div className="feedback-buttons">
                                                <button
                                                    className="feedback-btn feedback-yes"
                                                    onClick={() => setFeedbackState("awaiting_resolution_type")}
                                                >
                                                    <IoCheckmarkCircle /> Yes, resolved
                                                </button>
                                                <button
                                                    className="feedback-btn feedback-no"
                                                    onClick={() => {
                                                        import("../services/api").then(({ submitSupportResolution }) => {
                                                            submitSupportResolution(result.ticketId, false, null, result);
                                                            setFeedbackState("no");
                                                        });
                                                    }}
                                                >
                                                    <IoConstruct /> No, still unresolved
                                                </button>
                                            </div>
                                        </>
                                    )}
                                    {feedbackState === "awaiting_resolution_type" && (
                                        <div className="resolution-type-selector" style={{ background: '#f8f9fa', padding: '1rem', borderRadius: '8px' }}>
                                            <div style={{ marginBottom: '1rem', fontWeight: '500' }}>Which steps successfully resolved the issue?</div>
                                            <div className="feedback-buttons">
                                                <button 
                                                    className="tab-btn active" 
                                                    onClick={() => {
                                                        setFeedbackState("submitting");
                                                        import("../services/api").then(({ submitSupportResolution }) => {
                                                            submitSupportResolution(result.ticketId, true, "L1", result).then(() => setFeedbackState("resolved"));
                                                        });
                                                    }}>
                                                    L1 Quick Fix
                                                </button>
                                                <button 
                                                    className="tab-btn active" 
                                                    onClick={() => {
                                                        setFeedbackState("submitting");
                                                        import("../services/api").then(({ submitSupportResolution }) => {
                                                            submitSupportResolution(result.ticketId, true, "L2", result).then(() => setFeedbackState("resolved"));
                                                        });
                                                    }}>
                                                    L2 Advanced
                                                </button>
                                            </div>
                                        </div>
                                    )}
                                    {feedbackState === "submitting" && (
                                        <div className="feedback-msg">Updating ticket records...</div>
                                    )}
                                    {feedbackState === "resolved" && (
                                        <div className="feedback-msg feedback-msg-success">
                                            ✓ Ticket closed and attached to source dataset!
                                        </div>
                                    )}
                                    {feedbackState === "no" && (
                                        <div className="feedback-msg feedback-msg-escalate">
                                            ⚠ Marked as Unresolved in records.
                                        </div>
                                    )}
                                </div>
                            )}
                        </div>
                    )}
                </div>
            </div>
        </div>
    );
}
