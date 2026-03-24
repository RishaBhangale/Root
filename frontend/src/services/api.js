const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:5000/api";

/**
 * Analyze an incident description.
 * POST /api/analyze
 */
export async function analyzeIncident(description, role = "support", ticketId = null) {
    const payload = { description, role };
    if (ticketId) payload.ticketId = ticketId;

    const response = await fetch(`${API_BASE}/analyze`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
    });

    if (!response.ok) {
        throw new Error(`Analysis failed: ${response.statusText}`);
    }

    return response.json();
}

/**
 * Fetch all past incidents.
 * GET /api/incidents
 */
export async function getIncidents() {
    const response = await fetch(`${API_BASE}/incidents`);

    if (!response.ok) {
        throw new Error(`Failed to fetch incidents: ${response.statusText}`);
    }

    return response.json();
}

/**
 * Fetch a single incident by Ticket_ID.
 * GET /api/incidents/:id
 */
export async function getIncidentById(ticketId) {
    const response = await fetch(`${API_BASE}/incidents/${ticketId}`);

    if (!response.ok) {
        throw new Error(`Failed to fetch incident: ${response.statusText}`);
    }

    return response.json();
}

/**
 * Check current data source status.
 * GET /api/source-status
 */
export async function getSourceStatus() {
    const response = await fetch(`${API_BASE}/source-status`);

    if (!response.ok) {
        throw new Error(`Failed to fetch source status: ${response.statusText}`);
    }

    return response.json();
}

/**
 * Upload a local file as data source.
 * POST /api/upload-source
 */
export async function uploadSource(file) {
    const formData = new FormData();
    formData.append("file", file);

    const response = await fetch(`${API_BASE}/upload-source`, {
        method: "POST",
        body: formData,
    });

    if (!response.ok) {
        const err = await response.json().catch(() => ({}));
        throw new Error(err.error || `Upload failed: ${response.statusText}`);
    }

    return response.json();
}

/**
 * Submit feedback on whether the solution helped.
 * POST /api/feedback
 */
export async function submitFeedback(ticketId, query, resolved, role, stepsShown = [], result = null) {
    const response = await fetch(`${API_BASE}/feedback`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            ticketId,
            query,
            resolved,
            role,
            steps_shown: stepsShown,
            result: result
        }),
    });

    if (!response.ok) {
        throw new Error(`Feedback submission failed: ${response.statusText}`);
    }

    return response.json();
}

/**
 * Fetch live tickets submitted by end users.
 * GET /api/live-tickets
 */
export async function getLiveTickets() {
    const response = await fetch(`${API_BASE}/live-tickets`);

    if (!response.ok) {
        throw new Error(`Failed to fetch live tickets: ${response.statusText}`);
    }

    return response.json();
}

/**
 * Submit feedback from a support engineer (L1/L2 selection).
 * POST /api/support-resolve
 */
export async function submitSupportResolution(ticketId, resolved, resolutionType, result = null) {
    const response = await fetch(`${API_BASE}/support-resolve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            ticketId,
            resolved,
            resolutionType,
            result
        }),
    });

    if (!response.ok) {
        throw new Error(`Support resolution submission failed: ${response.statusText}`);
    }

    return response.json();
}
