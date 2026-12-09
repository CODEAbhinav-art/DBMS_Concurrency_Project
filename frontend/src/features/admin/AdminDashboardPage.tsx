import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { fetchAdminDashboard } from '../../api/admin';
import { queryKeys } from '../../api/queryKeys';
import { Badge } from '../../components/ui/Badge';
import { ErrorMessage } from '../../components/ui/ErrorMessage';
import { Skeleton } from '../../components/ui/Skeleton';
import { formatCurrency } from '../../lib/formatters';

function statusBadge(status: string): 'held' | 'confirmed' | 'expired' | 'cancelled' {
  if (status === 'CONFIRMED') return 'confirmed';
  if (status === 'HELD') return 'held';
  if (status === 'EXPIRED') return 'expired';
  return 'cancelled';
}

export const AdminDashboardPage: React.FC = () => {
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: queryKeys.admin.dashboard,
    queryFn: fetchAdminDashboard,
  });

  if (isLoading) {
    return <Skeleton width="100%" height="260px" />;
  }
  if (isError || !data) {
    return (
      <ErrorMessage
        title="Could not load admin dashboard"
        message="Ensure PostgreSQL is running and your account has ADMIN role."
        onRetry={() => refetch()}
      />
    );
  }

  const metrics = [
    { label: 'Total Stations', value: data.totalStations, sub: `${data.activeStations} active` },
    { label: 'Total Trains', value: data.totalTrains, sub: `${data.activeTrains} active` },
    { label: 'Active Train Routes', value: data.activeRoutes, sub: 'Directional routes' },
    { label: 'Scheduled Train Runs', value: data.scheduledRuns, sub: 'Dated departures' },
    { label: 'Total Coaches', value: data.totalCoaches, sub: `${data.totalSeats} physical seats` },
    { label: 'Total Bookings (PNRs)', value: data.totalBookings, sub: `${data.heldBookings} currently held` },
    { label: 'Confirmed Bookings', value: data.confirmedBookings, sub: 'Ticketed PNRs' },
    { label: 'Cancelled Bookings', value: data.cancelledBookings, sub: 'Released segments' },
  ];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-6)' }}>
      <div>
        <h2 style={{ fontSize: 'var(--text-2xl)', marginBottom: '4px' }}>Admin Dashboard</h2>
        <p style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>
          Live system state read directly from PostgreSQL master, scheduling, and booking tables.
        </p>
      </div>

      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(195px, 1fr))',
          gap: 'var(--space-4)',
        }}
      >
        {metrics.map((m) => (
          <div key={m.label} className="surface-card" style={{ padding: 'var(--space-4)' }}>
            <div style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)', marginBottom: '6px' }}>
              {m.label}
            </div>
            <div className="font-mono" style={{ fontSize: 'var(--text-2xl)', fontWeight: 'var(--weight-bold)', color: 'var(--color-text-primary)' }}>
              {m.value}
            </div>
            <div style={{ fontSize: '11px', color: 'var(--color-text-disabled)', marginTop: '4px' }}>
              {m.sub}
            </div>
          </div>
        ))}
      </div>

      <div className="surface-card" style={{ padding: 'var(--space-5)' }}>
        <h3 style={{ fontSize: 'var(--text-lg)', marginBottom: 'var(--space-4)' }}>Recent Bookings</h3>
        {data.recentBookings.length === 0 ? (
          <p style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>No PNR bookings recorded yet.</p>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 'var(--text-xs)' }}>
              <thead>
                <tr style={{ borderBottom: '1px solid var(--color-border-default)', textAlign: 'left', color: 'var(--color-text-secondary)' }}>
                  <th style={{ padding: '8px' }}>PNR</th>
                  <th style={{ padding: '8px' }}>Train</th>
                  <th style={{ padding: '8px' }}>Segment</th>
                  <th style={{ padding: '8px' }}>Date</th>
                  <th style={{ padding: '8px' }}>Class / Pax</th>
                  <th style={{ padding: '8px' }}>Status</th>
                  <th style={{ padding: '8px', textAlign: 'right' }}>Amount</th>
                </tr>
              </thead>
              <tbody>
                {data.recentBookings.map((b) => (
                  <tr key={b.bookingId} style={{ borderBottom: '1px solid var(--color-border-muted)' }}>
                    <td className="font-mono" style={{ padding: '8px', fontWeight: 600, color: 'var(--color-accent-primary)' }}>{b.pnr}</td>
                    <td style={{ padding: '8px' }}><span className="font-mono">{b.trainNumber}</span> · {b.trainName}</td>
                    <td className="font-mono" style={{ padding: '8px' }}>{b.fromStationCode} → {b.toStationCode}</td>
                    <td className="font-mono" style={{ padding: '8px' }}>{b.serviceDate}</td>
                    <td className="font-mono" style={{ padding: '8px' }}>{b.classCode} · {b.passengers.length}</td>
                    <td style={{ padding: '8px' }}><Badge variant={statusBadge(b.bookingStatus)}>{b.bookingStatus}</Badge></td>
                    <td className="font-mono" style={{ padding: '8px', textAlign: 'right', fontWeight: 600 }}>{formatCurrency(b.fareBreakdown.totalAmount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
