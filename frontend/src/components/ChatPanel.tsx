import { useEffect, useRef, useState } from "react";
import { askQuestion, errorMessage } from "../api";
import type { AskResponse } from "../types";
import { AnswerCard } from "./AnswerCard";
import { QuestionForm } from "./QuestionForm";

/** A question and its answer. It is loading until it has a response or an error. */
interface Exchange {
  id: number;
  question: string;
  response?: AskResponse;
  error?: string;
}

/** Each question is independent: the earlier ones stay on screen but are not sent. */
export function ChatPanel() {
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const lastExchange = useRef<HTMLLIElement>(null);
  const isLoading = exchanges.some(isPending);

  // Keep the last question at the top, also when its answer arrives
  useEffect(() => {
    lastExchange.current?.scrollIntoView({ block: "start" });
  }, [exchanges]);

  function ask(question: string) {
    const id = exchanges.length;
    setExchanges((current) => [...current, { id, question }]);
    loadAnswer(id, question);
  }

  function retry(exchange: Exchange) {
    const pending = { id: exchange.id, question: exchange.question };
    replaceExchange(pending);
    loadAnswer(exchange.id, exchange.question);
  }

  async function loadAnswer(id: number, question: string) {
    try {
      const response = await askQuestion(question);
      replaceExchange({ id, question, response });
    } catch (askError) {
      const error = errorMessage(askError);
      replaceExchange({ id, question, error });
    }
  }

  function replaceExchange(updated: Exchange) {
    setExchanges((current) => current.map((exchange) => (exchange.id === updated.id ? updated : exchange)));
  }

  return (
    <main className="chat">
      <ol className="exchanges">
        {exchanges.length === 0 && <li>Ask about the 2025 invoices, the vendors or the procurement policy.</li>}
        {exchanges.map((exchange) => (
          <li key={exchange.id} ref={lastExchange}>
            <p className="question">{exchange.question}</p>
            <ExchangeResult exchange={exchange} disabled={isLoading} onAsk={ask} onRetry={retry} />
          </li>
        ))}
      </ol>
      <QuestionForm disabled={isLoading} onAsk={ask} />
    </main>
  );
}

function isPending(exchange: Exchange): boolean {
  return exchange.response === undefined && exchange.error === undefined;
}

interface ExchangeResultProps {
  exchange: Exchange;
  disabled: boolean;
  onAsk: (question: string) => void;
  onRetry: (exchange: Exchange) => void;
}

function ExchangeResult({ exchange, disabled, onAsk, onRetry }: ExchangeResultProps) {
  if (exchange.response !== undefined) {
    return <AnswerCard response={exchange.response} disabled={disabled} onAsk={onAsk} />;
  }
  if (exchange.error !== undefined) {
    return (
      <div className="error" role="alert">
        <p>{exchange.error}</p>
        <button disabled={disabled} onClick={() => onRetry(exchange)}>
          Retry
        </button>
      </div>
    );
  }
  return <p role="status">Looking for the answer…</p>;
}
