/** Calls to the backend. They throw an Error with a message that can be shown to the analyst. */

import type { AskResponse, Summary } from "./types";

export async function getSummary(): Promise<Summary> {
  const response = await send("/summary");
  return response.json();
}

export async function askQuestion(question: string): Promise<AskResponse> {
  const response = await send("/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
  return response.json();
}

async function send(path: string, options?: RequestInit): Promise<Response> {
  const response = await fetch(path, options).catch(() => null);
  if (response === null) {
    throw new Error("Can't reach the server. Check that it is running.");
  }
  if (!response.ok) {
    const message = await readErrorMessage(response);
    throw new Error(message);
  }
  return response;
}

async function readErrorMessage(response: Response): Promise<string> {
  const body = await response.json().catch(() => null);
  return body?.error?.message ?? "Something went wrong. Check that the server is running.";
}

export function errorMessage(error: unknown): string {
  if (error instanceof Error) {
    return error.message;
  }
  return "Something went wrong.";
}
