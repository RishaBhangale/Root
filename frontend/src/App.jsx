import { useState, useEffect } from "react";
import "./index.css";

import Header from "./components/Header";
import PersonaSelector from "./components/PersonaSelector";
import DataSourceSelector from "./components/DataSourceSelector";
import ReportIncident from "./components/ReportIncident";
import PastIncidents from "./components/PastIncidents";
import IncidentDetailModal from "./components/IncidentDetailModal";
import PriorityInjectionAlert from "./components/PriorityInjectionAlert";
import AnalysisResult from "./components/AnalysisResult";
import MatchedTickets from "./components/MatchedTickets";
import SolutionTabs from "./components/SolutionTabs";
import RCAReportModal from "./components/RCAReportModal";
import LiveTickets from "./components/LiveTickets";
import { getIncidents, analyzeIncident, getIncidentById } from "./services/api";

function App() {
  // Persona + data source state
  const [persona, setPersona] = useState(null);        // null | "user" | "support"
  const [sourceReady, setSourceReady] = useState(false);

  // Analysis state
  const [incidents, setIncidents] = useState([]);
  const [description, setDescription] = useState("");
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [analysisResult, setAnalysisResult] = useState(null);
  const [analysisError, setAnalysisError] = useState(null);
  const [selectedIncident, setSelectedIncident] = useState(null);
  const [showReport, setShowReport] = useState(false);

  // Load past incidents once source is ready (support only)
  useEffect(() => {
    if (!sourceReady || persona !== "support") return;
    async function loadIncidents() {
      try {
        const data = await getIncidents();
        setIncidents(data);
      } catch (err) {
        console.error("Failed to load incidents:", err);
      }
    }
    loadIncidents();
  }, [sourceReady, persona]);

  // Handle persona selection
  const handlePersonaSelect = (role) => {
    setPersona(role);
  };

  // Handle data source ready
  const handleSourceReady = () => {
    setSourceReady(true);
  };

  // Handle switching persona (back button)
  const handleSwitchPersona = () => {
    setPersona(null);
    setSourceReady(false);
    setAnalysisResult(null);
    setAnalysisError(null);
    setDescription("");
    setIncidents([]);
  };

  // Handle /report slash command
  const handleDescriptionChange = (value) => {
    if (value.trim().toLowerCase() === "/report" && analysisResult) {
      setShowReport(true);
      setDescription("");
      return;
    }
    setDescription(value);
  };

  // Analyze
  const handleAnalyze = async () => {
    if (!description.trim() || isAnalyzing) return;

    setIsAnalyzing(true);
    setAnalysisResult(null);
    setAnalysisError(null);

    try {
      const result = await analyzeIncident(description, persona);
      if (result.error) {
        setAnalysisError(result.error);
      } else {
        setAnalysisResult(result);
      }
    } catch (err) {
      console.error("Analysis failed:", err);
      setAnalysisError(err.message || "Analysis failed. Please check the backend server.");
    } finally {
      setIsAnalyzing(false);
    }
  };

  // Handle clicking a Live Ticket (Support only)
  const handleLiveTicketClick = async (ticket) => {
    if (isAnalyzing) return;
    
    setDescription(ticket.query);
    setIsAnalyzing(true);
    setAnalysisResult(null);
    setAnalysisError(null);

    try {
      const result = await analyzeIncident(ticket.query, persona, ticket.ticketId);
      if (result.error) {
        setAnalysisError(result.error);
      } else {
        // Enforce the original live ticket's backend ID
        if (ticket.ticketId) {
            result.ticketId = ticket.ticketId;
        }
        setAnalysisResult(result);
      }
    } catch (err) {
      console.error("Analysis failed:", err);
      setAnalysisError(err.message || "Analysis failed. Please check the backend server.");
    } finally {
      setIsAnalyzing(false);
    }
  };

  // Incident clicks
  const handleIncidentClick = (incident) => setSelectedIncident(incident);
  const handleMatchedTicketClick = async (ticketId) => {
    try {
      const incident = await getIncidentById(ticketId);
      setSelectedIncident(incident);
    } catch (err) {
      console.error("Failed to fetch incident:", err);
    }
  };

  const handleCloseModal = () => setSelectedIncident(null);
  const handleCloseReport = () => setShowReport(false);
  const handleGenerateReport = () => {
    if (analysisResult?.rcaReport) setShowReport(true);
  };

  // ─── Step 1: Persona Selection ──────────────────────────────
  if (!persona) {
    return <PersonaSelector onSelect={handlePersonaSelect} />;
  }

  // ─── Step 2: Data Source Selection (Bypassed) ───────────────
  // Hardcoded to always be ready
  if (!sourceReady && persona) {
    setSourceReady(true);
  }

  // ─── Step 3: Main Analyzer ─────────────────────────────────
  const isUser = persona === "user";

  return (
    <div className="app-container">
      <Header persona={persona} onSwitchPersona={handleSwitchPersona} />

      <div className={`main-layout ${isUser ? "single-column" : ""}`}>
        {/* Left column: Report + Analysis */}
        <div className="main-content">
          {isUser ? (
            <ReportIncident
              description={description}
              onDescriptionChange={handleDescriptionChange}
              onAnalyze={handleAnalyze}
              isAnalyzing={isAnalyzing}
            />
          ) : (
            <div className={`section-card support-active-ticket ${!description ? 'empty-state' : ''}`}>
              <div className="section-header orange">
                <span className="section-header-icon">🎫</span>
                {description ? "ACTIVE TICKET INVESTIGATION" : "LIVE TICKET QUEUE"}
              </div>
              {description ? (
                <div className="active-ticket-query">{description}</div>
              ) : (
                <div className="active-ticket-empty">
                  Select a live ticket from the queue to begin root cause analysis.
                </div>
              )}
            </div>
          )}

          {analysisError && (
            <div className="analysis-error">
              <strong>⚠ Analysis Error:</strong> {analysisError}
            </div>
          )}

          {analysisResult && (
            <>
              <AnalysisResult result={analysisResult} persona={persona} />
              <SolutionTabs
                result={analysisResult}
                persona={persona}
                query={description}
                onGenerateReport={handleGenerateReport}
              />

              {/* Support-only: Priority Injection */}
              {!isUser && analysisResult.priorityInjection && (
                <PriorityInjectionAlert
                  injection={analysisResult.priorityInjection}
                />
              )}

              {/* Support-only: Matched Tickets */}
              {!isUser && analysisResult.matchedTickets && (
                <MatchedTickets
                  tickets={analysisResult.matchedTickets}
                  onTicketClick={handleMatchedTicketClick}
                />
              )}
            </>
          )}
        </div>

        {/* Right column: Live Tickets + Past Incidents (support only) */}
        {!isUser && (
          <div className="sidebar-column">
            <LiveTickets onTicketClick={handleLiveTicketClick} />
            <PastIncidents
              incidents={incidents}
              onIncidentClick={handleIncidentClick}
            />
          </div>
        )}
      </div>
      {/* Modals */}
      {selectedIncident && (
        <IncidentDetailModal
          incident={selectedIncident}
          onClose={handleCloseModal}
        />
      )}
      {showReport && analysisResult?.rcaReport && (
        <RCAReportModal
          report={analysisResult.rcaReport}
          analysisResult={analysisResult}
          onClose={handleCloseReport}
        />
      )}
    </div>
  );
}

export default App;
