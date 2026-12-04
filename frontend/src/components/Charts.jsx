import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { LEVEL_COLORS, STATUS_LABELS, formatNumber, formatTime, paddedDomain } from "../lib/format.js";
import { PALETTE } from "../theme.js";

const AXIS = { stroke: PALETTE.muted, fontSize: 12, tickLine: false };
const GRID = <CartesianGrid stroke={PALETTE.line} strokeDasharray="3 3" vertical={false} />;
const TOOLTIP = {
  contentStyle: { background: PALETTE.panel2, border: `1px solid ${PALETTE.line}`, borderRadius: 8 },
  labelStyle: { color: PALETTE.text },
  cursor: { fill: "rgba(232, 255, 90, 0.06)" },
};
const STATUS_COLORS = { available: PALETTE.ok, reserved: PALETTE.info, disabled: PALETTE.neutral };

function ChartCard({ title, sub, footer, label, children }) {
  return (
    <article className="panel chart">
      <h2>{title}</h2>
      {sub && <p className="panel-sub">{sub}</p>}
      <div className="chart-body" role="img" aria-label={label}>
        <ResponsiveContainer width="100%" height="100%">{children}</ResponsiveContainer>
      </div>
      {footer}
    </article>
  );
}

function EmptyHistory({ title, message }) {
  return (
    <article className="panel chart">
      <h2>{title}</h2>
      <p className="empty">{message}</p>
    </article>
  );
}

const describe = (rows, key = "label") =>
  rows.map((r) => `${r[key]} : ${formatNumber(r.count)}`).join(", ");

export function DistributionCharts({ overview }) {
  const statuses = overview.status_breakdown.map((s) => ({ ...s, label: STATUS_LABELS[s.status] }));
  return (
    <>
      <ChartCard title="Niveaux de batterie" sub="Tranches de 10 %"
                 label={`Véhicules par tranche de batterie. ${describe(overview.battery_distribution)}`}>
        <BarChart data={overview.battery_distribution}>
          {GRID}
          <XAxis dataKey="label" {...AXIS} interval={0} angle={-30} textAnchor="end" height={48} />
          <YAxis {...AXIS} allowDecimals={false} width={44} />
          <Tooltip {...TOOLTIP} formatter={(v) => [formatNumber(v), "véhicules"]} />
          <Bar isAnimationActive={false} dataKey="count" radius={[4, 4, 0, 0]}>
            {overview.battery_distribution.map((b) => <Cell key={b.label} fill={LEVEL_COLORS[b.level]} />)}
          </Bar>
        </BarChart>
      </ChartCard>

      <ChartCard title="Distribution des autonomies" sub="Tranches de 10 km"
                 label={`Véhicules par tranche d'autonomie. ${describe(overview.range_distribution)}`}>
        <BarChart data={overview.range_distribution}>
          {GRID}
          <XAxis dataKey="label" {...AXIS} interval={0} angle={-30} textAnchor="end" height={48} />
          <YAxis {...AXIS} allowDecimals={false} width={44} />
          <Tooltip {...TOOLTIP} formatter={(v) => [formatNumber(v), "véhicules"]} />
          <Bar isAnimationActive={false} dataKey="count" fill={PALETTE.info} radius={[4, 4, 0, 0]} />
        </BarChart>
      </ChartCard>

      <ChartCard
        title="Répartition des statuts"
        sub="Désactivé prime sur réservé"
        label={`Répartition des statuts. ${describe(statuses)}`}
        footer={(
          <ul className="chart-legend">
            {statuses.map((s) => (
              <li key={s.status}>
                <span className="swatch" style={{ background: STATUS_COLORS[s.status] }} />
                {s.label}
                <strong>{formatNumber(s.count)}</strong>
              </li>
            ))}
          </ul>
        )}
      >
        <PieChart>
          <Tooltip {...TOOLTIP} formatter={(v, name) => [formatNumber(v), name]} />
          <Pie isAnimationActive={false} data={statuses} dataKey="count" nameKey="label"
               innerRadius="58%" outerRadius="82%" paddingAngle={2} stroke={PALETTE.panel}>
            {statuses.map((s) => <Cell key={s.status} fill={STATUS_COLORS[s.status]} />)}
          </Pie>
        </PieChart>
      </ChartCard>
    </>
  );
}

export function HistoryCharts({ points, error }) {
  if (error || points.length < 2) {
    const message = error
      ? `Historique Cassandra indisponible : ${error}`
      : "Pas encore assez de collectes sur la période (une toutes les 5 min).";
    return (
      <>
        <EmptyHistory title="Évolution de la batterie moyenne" message={message} />
        <EmptyHistory title="Évolution des véhicules critiques" message={message} />
        <EmptyHistory title="Disponibilité et pluie" message={message} />
      </>
    );
  }
  const data = points.map((p) => ({ ...p, time: formatTime(p.captured_at) }));
  const last = data[data.length - 1];
  // Échelles honnêtes : une variation de 0,1 point ne doit pas ressembler à un effondrement
  const batteryDomain = paddedDomain(data.map((p) => p.avg_battery_pct), 10, [0, 100]);
  const availableDomain = paddedDomain(data.map((p) => p.available),
    Math.max(50, Math.round((last.available ?? 0) * 0.05)), [0, Infinity]);
  const maxRain = Math.max(...data.map((p) => p.precipitation_mm ?? 0));

  return (
    <>
      <ChartCard title="Évolution de la batterie moyenne" sub="Toute la flotte, %"
                 label={`Batterie moyenne de ${data[0].avg_battery_pct} % à ${last.avg_battery_pct} % sur la période`}>
        <LineChart data={data}>
          {GRID}
          <XAxis dataKey="time" {...AXIS} minTickGap={30} />
          <YAxis {...AXIS} domain={batteryDomain} width={44} />
          <Tooltip {...TOOLTIP} />
          <Line isAnimationActive={false} type="monotone" dataKey="avg_battery_pct" name="Batterie moy. (%)"
                stroke={PALETTE.accent} dot={false} strokeWidth={2} />
        </LineChart>
      </ChartCard>

      <ChartCard title="Évolution des véhicules critiques" sub="Batterie < 20 %"
                 label={`Véhicules critiques de ${data[0].critical} à ${last.critical} sur la période`}>
        <LineChart data={data}>
          {GRID}
          <XAxis dataKey="time" {...AXIS} minTickGap={30} />
          <YAxis {...AXIS} allowDecimals={false} domain={[0, "auto"]} width={44} />
          <Tooltip {...TOOLTIP} />
          <Line isAnimationActive={false} type="stepAfter" dataKey="critical" name="Critiques"
                stroke={LEVEL_COLORS.critical} dot={false} strokeWidth={2} />
        </LineChart>
      </ChartCard>

      <ChartCard title="Disponibilité et pluie" sub="Véhicules disponibles vs précipitations (mm)"
                 label={`Véhicules disponibles de ${data[0].available} à ${last.available}, pluie jusqu'à ${maxRain} mm`}>
        <ComposedChart data={data}>
          {GRID}
          <XAxis dataKey="time" {...AXIS} minTickGap={30} />
          <YAxis yAxisId="left" {...AXIS} domain={availableDomain} width={52} />
          <YAxis yAxisId="right" orientation="right" {...AXIS} domain={[0, Math.max(2, Math.ceil(maxRain))]}
                 width={32} />
          <Tooltip {...TOOLTIP} />
          <Area isAnimationActive={false} yAxisId="right" type="monotone" dataKey="precipitation_mm"
                name="Pluie (mm)" fill={PALETTE.info} fillOpacity={0.25} stroke={PALETTE.info} />
          <Line isAnimationActive={false} yAxisId="left" type="monotone" dataKey="available" name="Disponibles"
                stroke={LEVEL_COLORS.ok} dot={false} strokeWidth={2} />
        </ComposedChart>
      </ChartCard>
    </>
  );
}
