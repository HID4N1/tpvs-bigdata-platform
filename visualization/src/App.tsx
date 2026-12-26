import { useCallback, useEffect, useMemo, useState } from "react";

type DashboardData = {
  kpis: {
    revenue_mad: number;
    ffs_count: number;
    mission_count: number;
  };
  revenue: Array<{ date: string; zone: string; revenue_mad: number }>;
  settlements: Array<{ status: string; count: number; outstanding_mad: number }>;
  machines: Array<{
    serial_number: string;
    status: string;
    total_ffs_uploaded: number;
    deleted_ffs_count: number;
    total_revenue_mad: number;
    invalid_duration_count: number;
  }>;
  anomalies: Array<{
    id: string;
    mission_date: string;
    machine: string;
    grand_total: number;
    settlement_status: string;
    anomaly_score: number;
  }>;
  anomaly_count: number;
  scored_count: number;
};

const zoneColors = ["#55d6be", "#8a7dff", "#ffae57", "#f06f9b", "#59a6ff"];

function money(value: number): string {
  return new Intl.NumberFormat("fr-MA", {
    style: "currency",
    currency: "MAD",
    maximumFractionDigits: 0,
  }).format(value);
}

function number(value: number): string {
  return new Intl.NumberFormat("fr-MA").format(value);
}

function RevenueChart({ rows }: { rows: DashboardData["revenue"] }) {
  const { dates, series, maxValue } = useMemo(() => {
    const dateList = [...new Set(rows.map((row) => row.date))].sort();
    const zones = [...new Set(rows.map((row) => row.zone))].sort();
    const max = Math.max(1, ...rows.map((row) => row.revenue_mad));
    return {
      dates: dateList,
      maxValue: max,
      series: zones.map((zone, index) => {
        const values = dateList.map(
          (date) =>
            rows.find((row) => row.date === date && row.zone === zone)
              ?.revenue_mad ?? 0,
        );
        const points = values.map((value, pointIndex) => {
          const x = 44 + (pointIndex * 610) / Math.max(1, dateList.length - 1);
          const y = 206 - (value / max) * 170;
          return `${pointIndex === 0 ? "M" : "L"}${x},${y}`;
        });
        return { zone, color: zoneColors[index % zoneColors.length], path: points.join(" ") };
      }),
    };
  }, [rows]);

  if (dates.length === 0) {
    return <div className="empty-chart">Aucune donnée de revenu disponible.</div>;
  }

  const labels = [0, Math.floor((dates.length - 1) / 2), dates.length - 1];

  return (
    <div className="chart-wrap">
      <svg className="revenue-chart" viewBox="0 0 690 250" role="img" aria-label="Revenus quotidiens par zone">
        {[0, 0.5, 1].map((fraction) => {
          const y = 206 - fraction * 170;
          return (
            <g key={fraction}>
              <line x1="44" x2="654" y1={y} y2={y} className="grid-line" />
              <text x="36" y={y + 4} textAnchor="end" className="axis-label">
                {number(maxValue * fraction)}
              </text>
            </g>
          );
        })}
        {series.map((item) => (
          <path
            key={item.zone}
            d={item.path}
            fill="none"
            stroke={item.color}
            strokeWidth="2.5"
            strokeLinejoin="round"
            strokeLinecap="round"
          />
        ))}
        {labels.map((index) => (
          <text
            key={index}
            x={44 + (index * 610) / Math.max(1, dates.length - 1)}
            y="232"
            textAnchor={index === 0 ? "start" : index === dates.length - 1 ? "end" : "middle"}
            className="axis-label"
          >
            {new Date(`${dates[index]}T00:00:00`).toLocaleDateString("fr-FR", {
              day: "2-digit",
              month: "short",
            })}
          </text>
        ))}
      </svg>
      <div className="legend">
        {series.map((item) => (
          <span key={item.zone}>
            <i style={{ backgroundColor: item.color }} />
            {item.zone}
          </span>
        ))}
      </div>
    </div>
  );
}

function App() {
  const [data, setData] = useState<DashboardData | null>(null);
  const [error, setError] = useState("");
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);

  const refresh = useCallback(async () => {
    try {
      const response = await fetch("/api/dashboard");
      if (!response.ok) {
        throw new Error(`API indisponible (${response.status})`);
      }
      const payload = (await response.json()) as DashboardData;
      setData(payload);
      setError("");
      setUpdatedAt(new Date());
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Erreur de chargement.");
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), 60_000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  if (!data) {
    return (
      <main className="loading-screen">
        <div className="brand-mark">T</div>
        <h1>TPVS Operations</h1>
        <p>{error || "Connexion aux données Gold…"}</p>
        {error && <button onClick={() => void refresh()}>Réessayer</button>}
      </main>
    );
  }

  const unsettled = data.settlements
    .filter((row) => row.status === "unpaid" || row.status === "partial")
    .reduce((sum, row) => sum + row.count, 0);
  const maxSettlement = Math.max(1, ...data.settlements.map((row) => row.count));

  return (
    <main className="dashboard">
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark">T</div>
          <div>
            <span className="eyebrow">TPVS · DATA PLATFORM</span>
            <strong>Operations overview</strong>
          </div>
        </div>
        <div className="topbar-right">
          <span className="live-dot" />
          <span>Gold · données batch</span>
          <button className="refresh-button" onClick={() => void refresh()} aria-label="Actualiser">
            ↻
          </button>
        </div>
      </header>

      <section className="intro">
        <div>
          <p className="eyebrow">TABLEAU DE BORD</p>
          <h1>Vue d’ensemble</h1>
          <p className="subtitle">Performance des opérations, règlements et équipements.</p>
        </div>
        <div className="updated">
          <span className="live-dot" />
          API consultée {updatedAt?.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })}
        </div>
      </section>

      {error && <div className="inline-error">{error} — affichage des dernières données chargées.</div>}

      <section className="kpi-grid" aria-label="Indicateurs clés">
        <article className="kpi-card accent-teal">
          <span className="kpi-label">Chiffre d’affaires total</span>
          <strong>{money(data.kpis.revenue_mad)}</strong>
          <span className="kpi-foot">MAD · toutes zones</span>
          <span className="kpi-icon">↗</span>
        </article>
        <article className="kpi-card accent-violet">
          <span className="kpi-label">Services FFS</span>
          <strong>{number(data.kpis.ffs_count)}</strong>
          <span className="kpi-foot">sur {number(data.kpis.mission_count)} missions</span>
          <span className="kpi-icon">▤</span>
        </article>
        <article className="kpi-card accent-orange">
          <span className="kpi-label">À régler</span>
          <strong>{number(unsettled)}</strong>
          <span className="kpi-foot">impayés ou partiellement réglés</span>
          <span className="kpi-icon">◷</span>
        </article>
        <article className="kpi-card accent-pink">
          <span className="kpi-label">Anomalies signalées</span>
          <strong>{number(data.anomaly_count)}</strong>
          <span className="kpi-foot">sur {number(data.scored_count)} FFS analysés</span>
          <span className="kpi-icon">⌁</span>
        </article>
      </section>

      <section className="content-grid">
        <article className="panel revenue-panel">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">TENDANCE · 30 JOURS</p>
              <h2>Revenus par zone</h2>
            </div>
            <span className="panel-unit">MAD / jour</span>
          </div>
          <RevenueChart rows={data.revenue} />
        </article>

        <article className="panel settlement-panel">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">RAPPROCHEMENT</p>
              <h2>État des règlements</h2>
            </div>
          </div>
          <div className="settlement-list">
            {data.settlements.map((row) => (
              <div className="settlement-row" key={row.status}>
                <div className="settlement-meta">
                  <span><i className={`status-dot ${row.status}`} />{row.status}</span>
                  <strong>{number(row.count)}</strong>
                </div>
                <div className="bar-track">
                  <div
                    className={`bar-fill ${row.status}`}
                    style={{ width: `${(row.count / maxSettlement) * 100}%` }}
                  />
                </div>
                {(row.status === "unpaid" || row.status === "partial") && (
                  <small>Solde ouvert : {money(row.outstanding_mad)}</small>
                )}
              </div>
            ))}
          </div>
          <div className="settlement-total">
            <span>Services non soldés</span>
            <strong>{number(unsettled)}</strong>
          </div>
        </article>

        <article className="panel machine-panel">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">PARC ÉQUIPEMENT</p>
              <h2>Santé des machines</h2>
            </div>
            <span className="count-pill">{data.machines.length} machines</span>
          </div>
          <div className="table-scroll">
            <table>
              <thead>
                <tr><th>Machine</th><th>État</th><th>FFS</th><th>CA</th><th>Durées à revoir</th></tr>
              </thead>
              <tbody>
                {data.machines.map((machine) => (
                  <tr key={machine.serial_number}>
                    <td className="machine-name">{machine.serial_number}</td>
                    <td><span className={`machine-status ${machine.status.toLowerCase()}`}>{machine.status}</span></td>
                    <td>{number(machine.total_ffs_uploaded - machine.deleted_ffs_count)}</td>
                    <td>{money(machine.total_revenue_mad)}</td>
                    <td className={machine.invalid_duration_count > 0 ? "warning-text" : ""}>
                      {number(machine.invalid_duration_count)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </article>

        <article className="panel anomaly-panel">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">DÉTECTION ML · TOP SCORES</p>
              <h2>FFS à examiner</h2>
            </div>
            <span className="alert-pill">{data.anomaly_count} signalées</span>
          </div>
          <div className="anomaly-list">
            {data.anomalies.map((item) => (
              <div className="anomaly-row" key={item.id}>
                <div className="anomaly-rank">{item.anomaly_score.toFixed(2)}</div>
                <div className="anomaly-main">
                  <strong>{item.machine}</strong>
                  <span>{new Date(`${item.mission_date}T00:00:00`).toLocaleDateString("fr-FR")} · {item.settlement_status}</span>
                </div>
                <strong className="anomaly-amount">{money(item.grand_total)}</strong>
              </div>
            ))}
            {data.anomalies.length === 0 && <p className="empty-chart">Aucune anomalie signalée.</p>}
          </div>
        </article>
      </section>

      <footer>TPVS Big Data Platform <span>·</span> Silver → Gold <span>·</span> Relecture API automatique toutes les 60 s</footer>
    </main>
  );
}

export default App;
