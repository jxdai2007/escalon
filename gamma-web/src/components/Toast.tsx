import { useUIStore } from "@/store/useUIStore";

export default function Toast() {
  const toast = useUIStore((s) => s.toast);
  if (!toast) return null;
  const color =
    toast.kind === "error" ? "var(--color-status-rejected)" :
    toast.kind === "success" ? "var(--color-mint)" :
    "var(--color-accent)";
  return (
    <div className="toast" key={toast.id}>
      <span className="toast-marker" style={{ color }}>●</span>
      <span>{toast.text}</span>
    </div>
  );
}
