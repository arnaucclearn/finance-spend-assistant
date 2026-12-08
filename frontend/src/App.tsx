import { ChatPanel } from "./components/ChatPanel";
import { SummaryPanel } from "./components/SummaryPanel";

/** The two panels load and fail independently. */
export function App() {
  return (
    <div className="app">
      <SummaryPanel />
      <ChatPanel />
    </div>
  );
}
