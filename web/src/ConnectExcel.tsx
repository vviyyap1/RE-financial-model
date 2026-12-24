import { useState } from "react";
import { api, ApiError, errorText, type Chat } from "./api";

type Props = {
  /** The chat to connect, or null to start one for the workbook. */
  chatId: string | null;
  asking: string | null;
  onConnected: (chat: Chat) => void;
  onClose: () => void;
};

/** Letters as Excel shows them: KQTM-RW. */
const format = (typed: string) => {
  const letters = typed.toUpperCase().replace(/[^A-Z]/g, "").slice(0, 6);
  return letters.length > 4 ? `${letters.slice(0, 4)}-${letters.slice(4)}` : letters;
};

export function ConnectExcel({ chatId, asking, onConnected, onClose }: Props) {
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [question, setQuestion] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const connect = async (move: boolean) => {
    setBusy(true);
    setError(null);
    setQuestion(null);
    try {
      onConnected(await api.connectWorkbook(code, chatId, move));
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) setQuestion(e.message);
      else setError(errorText(e));
    }
    setBusy(false);
  };

  return (
    <form
      className="connect-excel"
      aria-label="Connect Excel"
      onSubmit={(e) => {
        e.preventDefault();
        void connect(false);
      }}
    >
      <h2>{asking ? `${asking} is asking to connect` : "Connect Excel"}</h2>
      <p>
        {asking
          ? "Type the code that Excel shows."
          : "In Excel, open the workbook and choose Deal chat on the Home tab. Then type the code it shows."}{" "}
        {chatId ? "This chat's agent can then read and change that workbook." : "This starts a chat that can read and change that workbook."}
      </p>
      {error && <p role="alert">{error}</p>}
      {question ? (
        <>
          <p role="alert">{question}</p>
          <div className="actions">
            <button type="button" className="button primary" disabled={busy} onClick={() => void connect(true)}>
              Connect here
            </button>
            <button type="button" className="button" onClick={onClose}>
              Cancel
            </button>
          </div>
        </>
      ) : (
        <div className="actions">
          <input
            aria-label="Code from Excel"
            placeholder="XXXX-XX"
            value={code}
            autoComplete="off"
            spellCheck={false}
            onChange={(e) => setCode(format(e.target.value))}
          />
          <button className="button primary" disabled={busy || code.length !== 7}>
            Connect
          </button>
          <button type="button" className="button" onClick={onClose}>
            Not now
          </button>
        </div>
      )}
    </form>
  );
}
