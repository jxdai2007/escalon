import React from "react";
import { useParams } from "react-router-dom";
import { useBakeoff } from "../lib/bakeoff";
import { Matrix } from "../components/viewer/Matrix";

export function BakeoffViewer() {
  const { bakeoffId } = useParams<{ bakeoffId: string }>();
  const { data: bakeoff } = useBakeoff(bakeoffId);

  if (!bakeoffId) return <p>Missing id</p>;
  if (!bakeoff) return <p>Loading…</p>;

  return (
    <div>
      <h2>Bake-off {bakeoffId.slice(-8)}</h2>
      <p>Status: <strong>{bakeoff.status}</strong>{" "}
        {bakeoff.progress.total ? `(${bakeoff.progress.completed}/${bakeoff.progress.total})` : null}
      </p>
      {bakeoff.status === "complete" && <Matrix bakeoffId={bakeoffId} />}
      {bakeoff.status === "running" && <p>Running… matrix appears when complete.</p>}
      {bakeoff.status === "error" && <p style={{ color: "red" }}>{bakeoff.error}</p>}
    </div>
  );
}
