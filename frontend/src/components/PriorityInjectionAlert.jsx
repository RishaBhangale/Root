import { IoWarning } from "react-icons/io5";

export default function PriorityInjectionAlert({ injection }) {
    if (!injection || !injection.detected) return null;

    const severity = injection.injectedSeverity || "MEDIUM";

    return (
        <div className="priority-injection">
            <div className="priority-injection-header">
                <IoWarning className="priority-injection-icon" />
                <span className="priority-injection-title">Priority Injection</span>
                <span
                    className={`severity-badge ${severity.toLowerCase()}`}
                >
                    {severity}
                </span>
            </div>

            <div className="priority-injection-footer">
                <span className="priority-injection-tag missing">
                    No severity tag found
                </span>
                <span className="priority-injection-arrow">→</span>
                <span className="priority-injection-tag injected">
                    Upgraded to {severity}
                </span>
            </div>
        </div>
    );
}
