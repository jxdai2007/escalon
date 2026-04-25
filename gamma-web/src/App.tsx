import { Routes, Route, Navigate } from "react-router-dom";
import Sidebar from "./components/Sidebar";
import Toast from "./components/Toast";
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

export default function App() {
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
        <Route path="/bakeoff/new" element={<BakeoffNew />} />
        <Route path="/bakeoff/:bakeoffId" element={<BakeoffViewer />} />
        <Route path="*" element={<Navigate to="/loops" replace />} />
      </Routes>
      <Toast />
    </div>
  );
}
