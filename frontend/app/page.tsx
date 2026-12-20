"use client";

import { useState } from "react";
import Viewer, { PartData } from "../components/Viewer";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

type Info = {
  size_mm: number;
  side_km: number;
  zoom: number;
  exag: number;
  hmax_m: number;
  frame_height_mm: number;
  total_height_mm: number;
  follow_alt: boolean;
  alt_max_m: number | null;
  route_top_mm: number | null;
  relief_top_mm: number;
  min_clearance_mm: number | null;
  triangles: number;
  route_points: number;
};
type Result = {
  job_id: string;
  info: Info;
  parts: PartData[];
  downloads: { threemf: string; stl: string };
};

export default function Home() {
  const [file, setFile] = useState<File | null>(null);
  const [label, setLabel] = useState("");
  const [scale, setScale] = useState("0.8");
  const [detail, setDetail] = useState<"std" | "high">("std");
  const [exag, setExag] = useState("");
  const [width, setWidth] = useState("1.6");
  const [margin, setMargin] = useState("12");
  const [followAlt, setFollowAlt] = useState(true);
  const [relief, setRelief] = useState("12.8");
  const [routeMax, setRouteMax] = useState("36");
  const [gap, setGap] = useState("0");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<Result | null>(null);
  const [over, setOver] = useState(false);

  const pick = (f: File | undefined) => {
    if (!f) return;
    setFile(f);
    setError(null);
    if (!label) setLabel(f.name.replace(/\.[^.]+$/, ""));
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) {
      setError("Scegli prima il file del volo (CSV o KML di Flightradar24).");
      return;
    }
    setBusy(true);
    setError(null);
    const fd = new FormData();
    fd.append("file", file);
    fd.append("label", label || "volo");
    const s = parseFloat(scale);
    fd.append("scale", scale);
    fd.append("res_mm", String(+((detail === "std" ? 0.8 : 0.5) * s).toFixed(3)));
    fd.append("smooth_mm", String(+(0.6 * s).toFixed(3)));
    fd.append("exag", exag || "0");
    fd.append("route_width_mm", width);
    fd.append("margin_pct", margin);
    fd.append("follow_alt", followAlt ? "true" : "false");
    fd.append("relief_mm", relief);
    fd.append("route_max_mm", routeMax);
    fd.append("gap_mm", gap);
    try {
      const r = await fetch(`${API}/api/generate`, { method: "POST", body: fd });
      const body = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(body.detail ?? `Errore ${r.status}`);
      setResult(body as Result);
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(
        msg.includes("Failed to fetch")
          ? "Il backend non risponde su " + (API || window.location.origin) + ". Avvialo con un doppio clic su avvia.bat (e lascia aperta la sua finestra)."
          : msg
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="shell">
      <aside className="panel">
        <h1>Quadro volo 3D</h1>
        <p className="lead">
          Carica la traccia di un volo e ottieni un quadro topografico {Math.round(250 * parseFloat(scale)) / 10}×{Math.round(250 * parseFloat(scale)) / 10} cm, pronto per la stampa multicolore.
        </p>

        <form onSubmit={submit}>
          <label
            className={`drop ${over ? "over" : ""} ${file ? "has" : ""}`}
            onDragOver={(e) => {
              e.preventDefault();
              setOver(true);
            }}
            onDragLeave={() => setOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setOver(false);
              pick(e.dataTransfer.files[0]);
            }}
          >
            <input type="file" accept=".csv,.kml,.gpx" onChange={(e) => pick(e.target.files?.[0])} hidden />
            {file ? (
              <>
                <strong>{file.name}</strong>
                <span>Clicca per cambiare file</span>
              </>
            ) : (
              <>
                <strong>Trascina qui il CSV o il KML</strong>
                <span>esportato dalla pagina del volo su Flightradar24</span>
              </>
            )}
          </label>

          <label className="field">
            Nome del file
            <input value={label} onChange={(e) => setLabel(e.target.value)} placeholder="es. AZ610 2026-10-12" />
          </label>

          <details>
            <summary>Opzioni</summary>
            <label className="field">
              Formato
              <select
                value={scale}
                onChange={(e) => {
                  const v = e.target.value;
                  const s = parseFloat(v);
                  setScale(v);
                  setWidth(String(+(2 * s).toFixed(2)));
                  setRelief(String(+(16 * s).toFixed(1)));
                  setRouteMax(String(+(45 * s).toFixed(1)));
                }}
              >
                <option value="0.8">20×20 cm (80%)</option>
                <option value="1">25×25 cm (100%)</option>
              </select>
            </label>
            <label className="field">
              Dettaglio
              <select value={detail} onChange={(e) => setDetail(e.target.value as "std" | "high")}>
                <option value="std">Standard</option>
                <option value="high">Alto (file più pesante)</option>
              </select>
            </label>
            <label className="field">
              <span>
                <input type="checkbox" checked={followAlt} onChange={(e) => setFollowAlt(e.target.checked)} /> La rotta
                segue la quota di volo
              </span>
            </label>
            <label className="field">
              Altezza del rilievo (mm)
              <input value={relief} onChange={(e) => setRelief(e.target.value)} inputMode="decimal" />
            </label>
            <label className="field">
              Altezza massima della rotta (mm)
              <input value={routeMax} onChange={(e) => setRouteMax(e.target.value)} inputMode="decimal" />
            </label>
            <label className="field">
              Tolleranza rotta incollata (mm per lato; 0 = stampa unica, 0,1–0,2 = rotta stampata a parte)
              <input value={gap} onChange={(e) => setGap(e.target.value)} inputMode="decimal" />
            </label>
            <label className="field">
              Esagerazione verticale (vuoto = automatica)
              <input value={exag} onChange={(e) => setExag(e.target.value)} inputMode="decimal" placeholder="auto" />
            </label>
            <label className="field">
              Larghezza rotta (mm)
              <input value={width} onChange={(e) => setWidth(e.target.value)} inputMode="decimal" />
            </label>
            <label className="field">
              Margine attorno alla rotta (%)
              <input value={margin} onChange={(e) => setMargin(e.target.value)} inputMode="decimal" />
            </label>
          </details>

          <button type="submit" disabled={busy}>
            {busy ? "Sto costruendo il quadro…" : "Genera il quadro"}
          </button>
        </form>

        {error && <p className="error">{error}</p>}

        {result && (
          <section className="result">
            <h2>Pronto</h2>
            <dl>
              <dt>Area</dt>
              <dd>{result.info.side_km} × {result.info.side_km} km</dd>
              <dt>Quota massima</dt>
              <dd>{result.info.hmax_m} m</dd>
              <dt>Esagerazione verticale</dt>
              <dd>×{result.info.exag}</dd>
              <dt>Cornice (fissa)</dt>
              <dd>{result.info.frame_height_mm} mm</dd>
              <dt>Altezza totale</dt>
              <dd>{result.info.total_height_mm} mm</dd>
              {result.info.follow_alt && (
                <>
                  <dt>Quota di crociera</dt>
                  <dd>{result.info.alt_max_m} m → {result.info.route_top_mm} mm</dd>
                </>
              )}
              <dt>Punti della rotta</dt>
              <dd>{result.info.route_points}</dd>
            </dl>
            <div className="actions">
              <a className="btn" href={`${API}${result.downloads.threemf}`} download>
                Scarica 3MF
              </a>
              <a className="btn ghost" href={`${API}${result.downloads.stl}`} download>
                STL separati (zip)
              </a>
            </div>
          </section>
        )}
      </aside>

      <section className="stage">
        {result ? (
          <Viewer parts={result.parts} size={result.info.size_mm} height={result.info.total_height_mm} />
        ) : (
          <div className="empty">
            <p>L&apos;anteprima 3D comparirà qui.</p>
            <p className="hint">
              Su Flightradar24 apri il volo nella cronologia dell&apos;aeromobile e usa i pulsanti CSV o KML.
            </p>
          </div>
        )}
      </section>
    </main>
  );
}
