import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  Cell,
} from 'recharts';

interface DetectionMethodItem {
  method: string;
  count: number;
  color?: string;
}

interface DetectionMethodsChartProps {
  data: DetectionMethodItem[];
  height?: number;
}

const DEFAULT_COLORS: Record<string, string> = {
  RULE: '#3b82f6',
  STATISTICAL: '#8b5cf6',
  ML: '#06b6d4',
  CONTRACT: '#f59e0b',
  SUPERVISED_FEEDBACK: '#10b981',
  SUPERVISED: '#10b981',
};

const CLIENT_METHOD_NAMES: Record<string, string> = {
  RULE: 'Policy Alert',
  STATISTICAL: 'Activity Spike',
  ML: 'AI Pattern',
  CONTRACT: 'Vendor Contract',
  SUPERVISED: 'Supervised Feedback',
  SUPERVISED_FEEDBACK: 'Supervised Feedback',
};

export function DetectionMethodsChart({ data, height = 260 }: DetectionMethodsChartProps) {
  const total = data.reduce((acc, curr) => acc + curr.count, 0);

  if (total === 0) {
    return (
      <div
        style={{ height, display: 'flex', alignItems: 'center', justifyContent: 'center' }}
        className="text-muted text-sm"
      >
        No detection method statistics
      </div>
    );
  }

  return (
    <div style={{ width: '100%', height }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          layout="vertical"
          data={data}
          margin={{ top: 10, right: 20, left: 30, bottom: 5 }}
        >
          <XAxis type="number" stroke="#64748b" fontSize={11} tickLine={false} axisLine={false} />
          <YAxis
            type="category"
            dataKey="method"
            stroke="#94a3b8"
            fontSize={11}
            tickLine={false}
            axisLine={false}
            tickFormatter={(val) => CLIENT_METHOD_NAMES[val] || val}
            width={105}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: '#1e293b',
              border: '1px solid #334155',
              borderRadius: '8px',
              fontSize: '12px',
              color: '#f1f5f9',
            }}
            formatter={(value) => [value, 'Flagged Incidents']}
            labelFormatter={(label) => (typeof label === 'string' && CLIENT_METHOD_NAMES[label]) || String(label || '')}
          />
          <Bar dataKey="count" radius={[0, 4, 4, 0]}>
            {data.map((entry, index) => (
              <Cell
                key={`bar-${index}`}
                fill={entry.color || DEFAULT_COLORS[entry.method] || '#3b82f6'}
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
