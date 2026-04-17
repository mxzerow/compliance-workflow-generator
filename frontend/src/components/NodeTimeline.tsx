interface Props {
  nodeStatuses: Record<string, { status: string; summary?: string }>;
}

const NODES: Array<{ key: string; label: string }> = [
  { key: 'scanner', label: 'Scan' },
  { key: 'interpreter', label: 'Interpret' },
  { key: 'clarification', label: 'Clarify' },
  { key: 'risk', label: 'Risk' },
  { key: 'reviewer', label: 'Review' },
];

function dotColor(status: string | undefined): string {
  if (status === 'complete') return '#16a34a';
  if (status === 'awaiting_clarification') return '#d97706';
  if (status === 'failed' || status === 'error') return '#dc2626';
  if (status === 'running') return '#2563eb';
  return '#d1d5db';
}

export default function NodeTimeline({ nodeStatuses }: Props) {
  return (
    <div style={{ display: 'flex', alignItems: 'flex-start', marginBottom: 32 }}>
      {NODES.map((node, i) => {
        const ns = nodeStatuses[node.key];
        const color = dotColor(ns?.status);
        const done = ns?.status === 'complete';
        return (
          <div key={node.key} style={{ display: 'flex', alignItems: 'flex-start', flex: 1 }}>
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', flex: 1 }}>
              <div style={{
                width: 32, height: 32, borderRadius: '50%',
                background: color, color: '#fff',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                fontSize: 13, fontWeight: 700, flexShrink: 0,
              }}>
                {done ? '✓' : i + 1}
              </div>
              <span style={{ fontSize: 11, color: '#6b7280', marginTop: 6, textAlign: 'center' as const }}>
                {node.label}
              </span>
            </div>
            {i < NODES.length - 1 && (
              <div style={{ height: 2, flex: 1, background: '#e5e7eb', marginTop: 15, flexShrink: 0 }} />
            )}
          </div>
        );
      })}
    </div>
  );
}
