import { useState, type FormEvent } from "react";
import { Activity, ClipboardList, Search } from "lucide-react";

type Props = {
  busy: boolean;
  onRecord: (message: string) => Promise<boolean>;
  onConsult: (marketId: string) => Promise<boolean>;
  marcheId?: string;      // marché imposé (fiche marché) : champ en lecture seule
  defaultOpen?: boolean;
};

const fieldClass = "mt-1 w-full rounded-lg border border-line-strong bg-surface px-3 py-2 text-sm focus:border-accent focus:outline-none";

export function ProgressPanel({ busy, onRecord, onConsult, marcheId, defaultOpen = false }: Props) {
  const [open, setOpen] = useState(defaultOpen);
  const [marketId, setMarketId] = useState(marcheId ?? "");
  const [date, setDate] = useState("");
  const [percentage, setPercentage] = useState("");
  const [source, setSource] = useState("");
  const [documentId, setDocumentId] = useState("");
  const [error, setError] = useState("");

  const consult = async () => {
    const market = marketId.trim();
    if (!market) {
      setError("Saisissez la référence du marché à consulter.");
      return;
    }
    setError("");
    await onConsult(market);
  };

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const market = marketId.trim();
    const sourceValue = source.trim();
    const value = Number(percentage);
    if (!market || !date || !percentage || !sourceValue) {
      setError("Renseignez le marché, la date, l'avancement et la source.");
      return;
    }
    if (!Number.isFinite(value) || value < 0 || value > 100) {
      setError("L'avancement doit être un nombre compris entre 0 et 100 %.");
      return;
    }
    if (/[;\r\n]/.test(sourceValue)) {
      setError("La source ne peut pas contenir de point-virgule ni de saut de ligne.");
      return;
    }
    const document = documentId.trim();
    if (document && (!/^\d+$/.test(document) || !Number.isSafeInteger(Number(document)) || Number(document) < 1)) {
      setError("La référence du justificatif doit être un identifiant numérique positif.");
      return;
    }
    setError("");
    const documentField = document ? `; document: ${document}` : "";
    const sent = await onRecord(
      `Enregistrer un relevé d'avancement physique pour ${market}; date: ${date}; ` +
      `avancement: ${value}%; source: ${sourceValue}${documentField}`,
    );
    if (sent) {
      setDate("");
      setPercentage("");
      setSource("");
      setDocumentId("");
    }
  };

  return (
    <div className="mt-4 rounded-xl border border-vert/40 bg-surface-2">
      <button type="button" aria-expanded={open} onClick={() => setOpen((value) => !value)}
        className="flex w-full items-center gap-2 rounded-xl px-3 py-2.5 text-start font-semibold text-bleu-fonce hover:bg-surface-3 dark:text-ink">
        <Activity aria-hidden className="size-4 text-vert" />
        {marcheId ? "Déclarer un relevé d'avancement" : "Suivi physique structuré"}
        <span className="ms-auto text-xs font-normal text-muted">{open ? "Masquer" : "Consulter ou enregistrer"}</span>
      </button>
      {open && (
        <div className="border-t border-line px-3 py-3">
          <p className="mb-3 text-sm text-muted">
            Les relevés restent déclaratifs et non vérifiés. Tout enregistrement attend l'approbation N2 ;
            l'accès au marché est contrôlé par le serveur.
          </p>
          <form onSubmit={submit} noValidate>
            {!marcheId && <>
              <label htmlFor="progress-market" className="block text-sm font-medium">Référence du marché</label>
              <input id="progress-market" dir="ltr" required maxLength={64} value={marketId} onChange={(event) => setMarketId(event.target.value)}
                autoComplete="off" placeholder="Saisir une référence de marché" className={fieldClass} />
            </>}

            <div className={`${marcheId ? "" : "mt-3 "}grid gap-3 sm:grid-cols-2`}>
              <div>
                <label htmlFor="progress-date" className="block text-sm font-medium">Date du relevé</label>
                <input id="progress-date" dir="ltr" type="date" required value={date} onChange={(event) => setDate(event.target.value)}
                  className={fieldClass} />
              </div>
              <div>
                <label htmlFor="progress-percentage" className="block text-sm font-medium">Avancement physique (%)</label>
                <input id="progress-percentage" dir="ltr" type="number" min="0" max="100" step="any" required value={percentage}
                  onChange={(event) => setPercentage(event.target.value)} inputMode="decimal" placeholder="0 à 100"
                  className={fieldClass} />
              </div>
            </div>

            <label htmlFor="progress-source" className="mt-3 block text-sm font-medium">Source de l'information</label>
            <input id="progress-source" dir="auto" required maxLength={1000} value={source}
              onChange={(event) => setSource(event.target.value)} placeholder="Indiquer l'origine de l'information"
              className={fieldClass} />

            <label htmlFor="progress-document" className="mt-3 block text-sm font-medium">
              Justificatif importé (facultatif)
            </label>
            <input id="progress-document" dir="ltr" type="number" min="1" step="1" value={documentId}
              onChange={(event) => setDocumentId(event.target.value)} inputMode="numeric"
              placeholder="Identifiant du document importé" className={fieldClass} />
            <p className="mt-1 text-xs text-muted">Le document doit déjà être importé et associé à ce même marché.</p>

            {error && <p role="alert" className="mt-3 text-sm text-danger">{error}</p>}
            <div className="mt-3 flex flex-wrap gap-2">
              <button type="submit" disabled={busy}
                className="inline-flex items-center gap-2 rounded-lg bg-accent px-3 py-2 text-sm font-medium text-accent-ink hover:opacity-90 disabled:opacity-50">
                <ClipboardList aria-hidden className="size-4" /> Demander l'enregistrement
              </button>
              <button type="button" disabled={busy} onClick={consult}
                className="inline-flex items-center gap-2 rounded-lg border border-line-strong px-3 py-2 text-sm font-medium hover:bg-surface-3 disabled:opacity-50">
                <Search aria-hidden className="size-4" /> Consulter l'historique
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
