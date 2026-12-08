import { useState } from "react";
import type { FormEvent } from "react";

const MAX_LENGTH = 500;

interface QuestionFormProps {
  disabled: boolean;
  onAsk: (question: string) => void;
}

export function QuestionForm({ disabled, onAsk }: QuestionFormProps) {
  const [question, setQuestion] = useState("");
  const trimmedQuestion = question.trim();
  const canSend = !disabled && trimmedQuestion !== "";

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!canSend) {
      return;
    }
    onAsk(trimmedQuestion);
    setQuestion("");
  }

  return (
    <form className="question-form" onSubmit={submit}>
      <input
        aria-label="Question"
        placeholder="Ask a question…"
        maxLength={MAX_LENGTH}
        value={question}
        onChange={(event) => setQuestion(event.target.value)}
      />
      <button type="submit" disabled={!canSend}>
        Send
      </button>
    </form>
  );
}
