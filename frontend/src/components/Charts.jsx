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
import { LEVEL_COLORS, STATUS_LABELS, formatTime } from "../lib/format.js";

const AXIS = { stroke: "#7d8799", fontSize: 11 };
const GRID = <CartesianGrid stroke="#263042" strokeDasharray="3 3" vertical={false} />;
const TOOLTIP = { contentStyle: { background: "#121a26", border: "1px solid #2b364a", borderRadius: 8 } };
const STATUS_COLORS = { available: "#3ddc84", reserved: "#5aa9ff", disabled: "#8a94a6" };

function ChartCard({ title, sub, children }) {
  return (
    <article className="panel chart">
      <h2>{title}</h2>
      {sub && <p className="panel-sub">{sub}</p>}
      <div className="chart-body">
        <ResponsiveContainer width="100%" height="100%">{children}</ResponsiveContainer>
      </div>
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

export function DistributionCharts({ overview }) {
  const statuses = overview.status_breakdown.map((s) => ({ ...s, label: STATUS_LABELS[s.status] }));
  return (
    <>
      <ChartCard title="Niveaux de batterie" sub="Tranches de 10 %">
        <BarChart data={overview.battery_distribution}>
          {GRID}
          <XAxis dataKey="label" {...AXIS} interval={0} angle={-30} textAnchor="end" height={45} />
          <YAxis {...AXIS} allowDecimals={false} />
          <Tooltip {...TOOLTIP} formatter={(v) => [v, "véhicules"]} />
          <Bar isAnimationActive={false} dataKey="count" radius={[4, 4, 0, 0]}>
            {overview.battery_distribution.map((b) => <Cell key={b.label} fill={LEVEL_COLORS[b.level]} />)}
          </Bar>
        </BarChart>
      </ChartCard>

      <ChartCard title="Distribution des autonomies" sub="Tranches de 10 km">
        <BarChart data={overview.range_distribution}>
          {GRID}
          <XAxis dataKey="label" {...AXIS} interval={0} angle={-30} textAnchor="end" height={45} />
          <YAxis {...AXIS} allowDecimals={false} />
          <Tooltip {...TOOLTIP} formatter={(v) => [v, "véhicules"]} />
          <Bar isAnimationActive={false} dataKey="count" fill="#5aa9ff" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ChartCard>

      <ChartCard title="Répartition des statuts" sub="Désactivé prime sur réservé">
        <PieChart>
          <Tooltip {...TOOLTIP} />
          <Pie isAnimationActive={false} data={statuses} dataKey="count" nameKey="label" innerRadius="55%" outerRadius="80%"
               paddingAngle={2} stroke="#111925" label={({ label, count }) => (count ? `${label} ${count}` : "")}>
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
  return (
    <>
      <ChartCard title="Évolution de la batterie moyenne" sub="Toute la flotte, %">
        <LineChart data={data}>
          {GRID}
          <XAxis dataKey="time" {...AXIS} minTickGap={30} />
          <YAxis {...AXIS} domain={["auto", "auto"]} />
          <Tooltip {...TOOLTIP} />
          <Line isAnimationActive={false} type="monotone" dataKey="avg_battery_pct" name="Batterie moy. (%)" stroke="#e8ff5a"
                dot={false} strokeWidth={2} />
        </LineChart>
      </ChartCard>

      <ChartCard title="Évolution des véhicules critiques" sub="Batterie < 20 %">
        <LineChart data={data}>
          {GRID}
          <XAxis dataKey="time" {...AXIS} minTickGap={30} />
          <YAxis {...AXIS} allowDecimals={false} />
          <Tooltip {...TOOLTIP} />
          <Line isAnimationActive={false} type="stepAfter" dataKey="critical" name="Critiques" stroke={LEVEL_COLORS.critical}
                dot={false} strokeWidth={2} />
        </LineChart>
      </ChartCard>

      <ChartCard title="Disponibilité et pluie" sub="Véhicules disponibles vs précipitations (mm)">
        <ComposedChart data={data}>
          {GRID}
          <XAxis dataKey="time" {...AXIS} minTickGap={30} />
          <YAxis yAxisId="left" {...AXIS} domain={["auto", "auto"]} />
          <YAxis yAxisId="right" orientation="right" {...AXIS} />
          <Tooltip {...TOOLTIP} />
          <Area isAnimationActive={false} yAxisId="right" type="monotone" dataKey="precipitation_mm" name="Pluie (mm)"
                fill="#5aa9ff" fillOpacity={0.25} stroke="#5aa9ff" />
          <Line isAnimationActive={false} yAxisId="left" type="monotone" dataKey="available" name="Disponibles"
                stroke={LEVEL_COLORS.ok} dot={false} strokeWidth={2} />
        </ComposedChart>
      </ChartCard>
    </>
  );
}
