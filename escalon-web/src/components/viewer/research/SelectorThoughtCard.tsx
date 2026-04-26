import type { SelectorThoughtPayload } from "@/lib/types";

interface Props {
  payload: SelectorThoughtPayload;
}

export function SelectorThoughtCard({ payload }: Props) {
  return (
    <div className="lvr-thought">
      <div className="lvr-thought-head">
        <span className="lvr-iter">{payload.iter_n}</span>
        <span className="lvr-step">step {payload.step}</span>
      </div>
      <div className="lvr-thought-body">{payload.content}</div>
    </div>
  );
}
