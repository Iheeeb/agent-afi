import { useState } from "react";
import { api, type ValidationResult } from "../api";

export function ValidationDecisionControls({ validationId, onResult }: {
  validationId: string; onResult: (result: ValidationResult) => void;
}) {
  const [motif, setMotif] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const decide = async (approuve: boolean) => {
    setBusy(true);
    setError("");
    try {
      const result = await api<ValidationResult>(`/api/validations/${encodeURIComponent(validationId)}`, {
        approuve,
        motif: motif.trim() || undefined,
      });
      onResult(result);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mt-3 space-y-2">
      <label className="block text-sm">
        <span className="font-medium">Motif de la décision (facultatif)</span>
        <textarea dir="auto" value={motif} onChange={(e) => setMotif(e.target.value)} disabled={busy} rows={2}
          className="mt-1 w-full resize-y rounded-lg border border-line-strong bg-surface-2 px-3 py-2 text-sm disabled:opacity-60" />
      </label>
      <div className="flex flex-wrap gap-2">
        <button type="button" disabled={busy} onClick={() => decide(true)}
          className="rounded-lg bg-accent px-3 py-1.5 text-sm font-medium text-accent-ink hover:opacity-90 disabled:opacity-50">
          {busy ? "Traitement…" : "Approuver"}
        </button>
        <button type="button" disabled={busy} onClick={() => decide(false)}
          className="rounded-lg border border-line-strong px-3 py-1.5 text-sm font-medium text-danger hover:bg-surface-3 disabled:opacity-50">
          Refuser
        </button>
      </div>
      {error && <p role="alert" dir="auto" className="text-sm text-danger">{error}</p>}
    </div>
  );
}
