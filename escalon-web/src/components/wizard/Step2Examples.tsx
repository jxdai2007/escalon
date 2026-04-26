import { useState } from "react";

import {
  joinBlankSeparated,
  parseBlankSeparated,
} from "./Step2Examples.parser";

export { parseBlankSeparated } from "./Step2Examples.parser";

interface Props {
  initialGood: string[];
  initialBad: string[];
  onContinue: (good: string[], bad: string[]) => void;
  onBack: () => void;
}

export default function Step2Examples({
  initialGood,
  initialBad,
  onContinue,
  onBack,
}: Props) {
  const [goodText, setGoodText] = useState(joinBlankSeparated(initialGood));
  const [badText, setBadText] = useState(joinBlankSeparated(initialBad));

  const goodList = parseBlankSeparated(goodText);
  const badList = parseBlankSeparated(badText);

  const lowGoodWarning = goodList.length < 3;

  return (
    <div className="wizard-step">
      <h1 className="wizard-h1">show what GOOD and BAD look like</h1>
      <p className="wizard-sub">
        these become style anchors baked into the agent's prompt AND seeds for the rubric
        calibration in step 3. one example per blank line.
      </p>

      <div className="wizard-examples-grid">
        <div className="field">
          <label className="field-label" htmlFor="good-ex">
            examples you like ({goodList.length})
          </label>
          <textarea
            id="good-ex"
            className="textarea"
            rows={10}
            value={goodText}
            placeholder={
              "paste 3+ outputs you'd be happy with.\n" +
              "leave a blank line between each.\n\n" +
              "first one here…\n\nsecond one here…"
            }
            onChange={(e) => setGoodText(e.target.value)}
          />
          {lowGoodWarning && (
            <p className="wizard-helper" style={{ color: "#ffaa00" }}>
              spec recommends ≥3 liked examples for taste-sensitive tasks.
            </p>
          )}
        </div>

        <div className="field">
          <label className="field-label" htmlFor="bad-ex">
            examples you don't like ({badList.length})
          </label>
          <textarea
            id="bad-ex"
            className="textarea"
            rows={10}
            value={badText}
            placeholder={
              "paste 0–5 counter-examples to sharpen the rubric.\n\n" +
              "first one here…\n\nsecond one here…"
            }
            onChange={(e) => setBadText(e.target.value)}
          />
        </div>
      </div>

      <div className="wizard-footer">
        <button type="button" className="btn-secondary" onClick={onBack}>
          ← back
        </button>
        <button
          type="button"
          className="btn-primary"
          onClick={() => onContinue(goodList, badList)}
        >
          continue →
        </button>
      </div>
    </div>
  );
}
