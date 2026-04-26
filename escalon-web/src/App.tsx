import { useEffect, useState } from "react";
import { Routes, Route, Navigate, useParams } from "react-router-dom";
import Sidebar from "./components/Sidebar";
import Toast from "./components/Toast";
import CommandPalette from "./components/CommandPalette";
import Home from "./routes/Home";
import RunsList from "./routes/RunsList";
import RunsHistory from "./routes/RunsHistory";
import RunsNew from "./routes/RunsNew";
import RunViewer from "./routes/RunViewer";
import RunsListSim from "./routes/RunsListSim";
import RunViewerSim from "./routes/RunViewerSim";
import AgentsPage from "./routes/Agents";

function RedirectBakeoffToRun() {
  const { bakeoffId } = useParams();
  return <Navigate to={`/runs/${bakeoffId ?? ""}`} replace />;
}

function RedirectLoopToRun() {
  const { id } = useParams();
  return <Navigate to={`/runs/${id ?? ""}`} replace />;
}

export default function App() {
  const [paletteOpen, setPaletteOpen] = useState(false);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((o) => !o);
      } else if (e.key === "Escape" && paletteOpen) {
        setPaletteOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [paletteOpen]);

  return (
    <div className="app">
      <Sidebar />
      <Routes>
        {/* new IA */}
        <Route path="/" element={<Home />} />
        <Route path="/runs" element={<RunsList />} />
        <Route path="/runs/past" element={<RunsHistory />} />
        <Route path="/runs/new" element={<RunsNew />} />
        <Route path="/runs/sim" element={<RunsListSim />} />
        <Route path="/runs/sim/loop" element={<RunViewerSim />} />
        <Route path="/runs/:id" element={<RunViewer />} />
        <Route path="/agents" element={<AgentsPage />} />

        {/* legacy → new IA redirects */}
        <Route path="/loops" element={<Navigate to="/runs" replace />} />
        <Route path="/loops/new" element={<Navigate to="/runs/new" replace />} />
        <Route path="/loops/:id" element={<RedirectLoopToRun />} />
        <Route path="/about" element={<Navigate to="/" replace />} />
        <Route path="/start" element={<Navigate to="/runs/new" replace />} />
        <Route path="/strategies" element={<Navigate to="/runs" replace />} />
        <Route path="/rubrics" element={<Navigate to="/runs" replace />} />
        <Route path="/sim" element={<Navigate to="/runs" replace />} />
        <Route path="/sim/:agentId" element={<Navigate to="/runs" replace />} />
        <Route path="/bakeoff/new" element={<Navigate to="/runs/new" replace />} />
        <Route path="/bakeoff/:bakeoffId" element={<RedirectBakeoffToRun />} />

        {/* catch-all */}
        <Route path="*" element={<Navigate to="/runs" replace />} />
      </Routes>
      <Toast />
      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} />
    </div>
  );
}
