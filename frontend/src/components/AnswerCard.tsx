import type { AskResponse } from "../types";
import { EvidenceView } from "./EvidenceView";

const BASIS_LABELS = {
  data: "Based on data",
  policy: "Based on policy",
  both: "Based on data and policy",
  none: "No evidence",
};

interface AnswerCardProps {
  response: AskResponse;
  disabled: boolean;
  onAsk: (question: string) => void;
}

export function AnswerCard({ response, disabled, onAsk }: AnswerCardProps) {
  const cannotAnswer = response.status === "cannot_answer";
  const className = cannotAnswer ? "answer cannot-answer" : "answer";
  return (
    <article className={className}>
      {cannotAnswer && <strong>I can't answer this</strong>}
      <p className="answer-text">{response.text}</p>
      <Warnings warnings={response.warnings} />
      <Suggestions suggestions={response.suggestions} disabled={disabled} onAsk={onAsk} />
      <p className="basis">{BASIS_LABELS[response.basis]}</p>
      <EvidenceView evidence={response.evidence} />
    </article>
  );
}

function Warnings({ warnings }: { warnings: string[] }) {
  if (warnings.length === 0) {
    return null;
  }
  return (
    <div className="warning" role="alert">
      <strong>Check this answer: part of it could not be verified</strong>
      <ul>
        {warnings.map((warning) => (
          <li key={warning}>{warning}</li>
        ))}
      </ul>
    </div>
  );
}

interface SuggestionsProps {
  suggestions: string[];
  disabled: boolean;
  onAsk: (question: string) => void;
}

function Suggestions({ suggestions, disabled, onAsk }: SuggestionsProps) {
  if (suggestions.length === 0) {
    return null;
  }
  return (
    <div className="suggestions">
      <span>You can ask:</span>
      {suggestions.map((suggestion) => (
        <button key={suggestion} disabled={disabled} onClick={() => onAsk(suggestion)}>
          {suggestion}
        </button>
      ))}
    </div>
  );
}
