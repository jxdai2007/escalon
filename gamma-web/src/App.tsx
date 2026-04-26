import { useEffect, useState } from "react";
import { Routes, Route, Navigate } from "react-router-dom";
import Sidebar from "./components/Sidebar";
import Toast from "./components/Toast";
import CommandPalette from "./components/CommandPalette";
import LoopListPage from "./routes/LoopList";
import LoopViewerPage from "./routes/LoopViewer";
import NewLoopPage from "./routes/NewLoop";
import RunSimPage from "./routes/RunSim";
import AgentsPage from "./routes/Agents";
import StrategiesPage from "./routes/Strategies";
import RubricsPage from "./routes/Rubrics";
import RunsPage from "./routes/Runs";
import { BakeoffNew } from "./routes/BakeoffNew";
import { BakeoffViewer } from "./routes/BakeoffViewer";
import Start from "./routes/Start";
import AboutPage from "./routes/About";
import PdfMockups from "./routes/PdfMockups";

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
        <Route path="/" element={<Navigate to="/loops" replace />} />
        <Route path="/loops" element={<LoopListPage />} />
        <Route path="/start" element={<Start />} />
        <Route path="/loops/new" element={<NewLoopPage />} />
        <Route path="/loops/:id" element={<LoopViewerPage />} />
        <Route path="/sim" element={<RunSimPage />} />
        <Route path="/sim/:agentId" element={<RunSimPage />} />
        <Route path="/agents" element={<AgentsPage />} />
        <Route path="/strategies" element={<StrategiesPage />} />
        <Route path="/rubrics" element={<RubricsPage />} />
        <Route path="/runs" element={<RunsPage />} />
        <Route path="/about" element={<AboutPage />} />
        <Route path="/bakeoff/new" element={<BakeoffNew />} />
        <Route path="/bakeoff/:bakeoffId" element={<BakeoffViewer />} />
        <Route path="/_pdf-mockups" element={<PdfMockups />} />
        <Route path="*" element={<Navigate to="/loops" replace />} />
      </Routes>
      <Toast />
      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} />
    </div>
  );
}
