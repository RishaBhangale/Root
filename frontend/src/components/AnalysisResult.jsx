import {
    IoSearch,
    IoTrendingUp,
    IoFlash,
    IoShieldCheckmark,
    IoTime,
    IoCopy,
} from "react-icons/io5";

export default function AnalysisResult({ result, persona = "support" }) {
    if (!result) return null;

    const isUser = persona === "user";
    const isEscalationRequired = result.escalation === "Required";

    return (
        <div className="analysis-section">
            <div className="analysis-result-box">
                <div className="analysis-title">
                    {isUser ? "ANALYSIS SUMMARY" : "INCIDENT ANALYSIS RESULT"}
                </div>

                {/* Root Cause */}
                <div className="analysis-field">
                    <IoSearch className="analysis-field-icon search" />
                    <div>
                        <div className="analysis-field-label">
                            {isUser ? "What's happening:" : "Root Cause:"}
                        </div>
                        <div className="analysis-field-value">{result.rootCause}</div>
                    </div>
                </div>

                {/* Confidence + Est Fix Time (support shows confidence, user shows urgency) */}
                <div className="analysis-row">
                    {!isUser && (
                        <div className="analysis-field">
                            <IoTrendingUp className="analysis-field-icon chart" />
                            <div>
                                <span className="analysis-field-label">Confidence: </span>
                                <span className="analysis-field-value" style={{ fontWeight: 700 }}>
                                    {result.confidence}%
                                </span>
                            </div>
                        </div>
                    )}
                    {isUser && result.urgency && (
                        <div className="analysis-field">
                            <IoFlash className="analysis-field-icon bolt" />
                            <div>
                                <span className="analysis-field-label">Urgency: </span>
                                <span className={`urgency-badge urgency-${(result.urgency || "medium").toLowerCase()}`}>
                                    {result.urgency}
                                </span>
                            </div>
                        </div>
                    )}
                    <div className="analysis-field">
                        <IoTime className="analysis-field-icon clock" />
                        <div>
                            <span className="analysis-field-label">Est. Fix: </span>
                            <span className="analysis-field-value">{result.estimatedFixTime}</span>
                        </div>
                    </div>
                </div>

                {/* Suggested Action */}
                <div className="analysis-field">
                    <IoFlash className="analysis-field-icon bolt" />
                    <div>
                        <div className="analysis-field-label">Suggested Action:</div>
                        <div className="analysis-field-value">{result.suggestedAction}</div>
                    </div>
                </div>

                {/* Escalation + Similar (support only shows similar count) */}
                <div className="analysis-row">
                    <div className="analysis-field">
                        <IoShieldCheckmark
                            className={`analysis-field-icon escalation ${isEscalationRequired ? "required" : ""}`}
                        />
                        <div>
                            <span className="analysis-field-label">
                                {isUser ? "Need help? " : "Escalation: "}
                            </span>
                            <span className={`analysis-field-value ${isEscalationRequired ? "red" : "green"}`}>
                                {isUser
                                    ? (isEscalationRequired ? "Contact support recommended" : "Self-resolvable")
                                    : result.escalation
                                }
                            </span>
                        </div>
                    </div>
                    {!isUser && (
                        <div className="analysis-field">
                            <IoCopy className="analysis-field-icon similar" />
                            <div>
                                <span className="analysis-field-label">Similar: </span>
                                <span className="analysis-field-value">
                                    {result.similarIncidents} Found
                                </span>
                            </div>
                        </div>
                    )}
                </div>

                {/* Low confidence warning for user */}
                {isUser && result.lowConfidence && (
                    <div className="low-confidence-warning">
                        ⚠ Our AI has low confidence in this analysis. We recommend contacting support directly.
                    </div>
                )}
            </div>
        </div>
    );
}
