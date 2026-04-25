import { Navigate, Route, Routes } from "react-router-dom";
import { Sidebar } from "./components/Sidebar";
import { Header } from "./components/Header";
import LoopList from "./routes/LoopList";
import LoopViewer from "./routes/LoopViewer";
import NewLoop from "./routes/NewLoop";

export default function App() {
  return (
    <div className="flex h-screen w-screen">
      <Sidebar />
      <main className="flex-1 flex flex-col overflow-hidden">
        <Header />
        <Routes>
          <Route path="/" element={<LoopList />} />
          <Route path="/new" element={<NewLoop />} />
          <Route path="/loops/:loopId" element={<LoopViewer />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  );
}
