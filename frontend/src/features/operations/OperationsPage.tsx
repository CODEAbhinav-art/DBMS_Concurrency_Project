import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useAuth } from '../../context/AuthContext';
import {
  fetchOperationsOverview,
  triggerExpiryWorker,
  triggerOutboxWorker,
  updateSeatMaintenanceStatus,
} from '../../api/operations';
import { fetchCoachesByTrip, fetchSeatsByCoach, fetchTrips } from '../../api/trips';
import { queryKeys } from '../../api/queryKeys';
import { formatCurrency } from '../../lib/formatters';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { ErrorMessage } from '../../components/ui/ErrorMessage';
import { Skeleton } from '../../components/ui/Skeleton';

export const OperationsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { user, openAuthModal } = useAuth();
  const isOperator = user?.role === 'OPERATOR';
  const [workerNotice, setWorkerNotice] = useState<string | null>(null);
  const [selectedTripId, setSelectedTripId] = useState<string>('');
  const [selectedCoachId, setSelectedCoachId] = useState<string>('');
  const [selectedSeatId, setSelectedSeatId] = useState<string>('');

  const overviewQuery = useQuery({
    queryKey: queryKeys.operations.overview,
    queryFn: fetchOperationsOverview,
    enabled: isOperator,
  });

  const tripsQuery = useQuery({
    queryKey: queryKeys.trips.list({ date: '2026-11-10' }),
    queryFn: () => fetchTrips({ date: '2026-11-10' }),
    enabled: isOperator,
  });

  const activeTripId = selectedTripId || tripsQuery.data?.[0]?.id || '';

  const coachesQuery = useQuery({
    queryKey: queryKeys.trips.coaches(activeTripId),
    queryFn: () => fetchCoachesByTrip(activeTripId),
    enabled: Boolean(isOperator && activeTripId),
  });

  const activeCoach =
    coachesQuery.data?.find((c) => c.id === selectedCoachId) || coachesQuery.data?.[0] || null;

  const seatsQuery = useQuery({
    queryKey: queryKeys.trips.seats(activeTripId, activeCoach?.id),
    queryFn: () => fetchSeatsByCoach(activeTripId, activeCoach!.id, activeCoach!.code),
    enabled: Boolean(isOperator && activeTripId && activeCoach),
  });

  const refreshAll = () => {
    queryClient.invalidateQueries({ queryKey: queryKeys.operations.overview });
    queryClient.invalidateQueries({ queryKey: queryKeys.trips.all });
    queryClient.invalidateQueries({ queryKey: ['my-reservations'] });
    if (activeTripId && activeCoach) {
      queryClient.invalidateQueries({ queryKey: queryKeys.trips.seats(activeTripId, activeCoach.id) });
      queryClient.invalidateQueries({ queryKey: queryKeys.trips.coaches(activeTripId) });
    }
  };

  const expireMutation = useMutation({
    mutationFn: triggerExpiryWorker,
    onSuccess: (res) => {
      setWorkerNotice(`Expiry worker executed: expired ${res.processed} overdue hold(s).`);
      refreshAll();
    },
  });

  const outboxMutation = useMutation({
    mutationFn: triggerOutboxWorker,
    onSuccess: (res) => {
      setWorkerNotice(`Outbox worker executed: published ${res.processed} event(s).`);
      refreshAll();
    },
  });

  const maintenanceMutation = useMutation({
    mutationFn: ({ tripId, seatId, status }: { tripId: string; seatId: string; status: 'AVAILABLE' | 'DISABLED' }) =>
      updateSeatMaintenanceStatus(tripId, seatId, status),
    onSuccess: (res) => {
      setWorkerNotice(res.message);
      refreshAll();
    },
  });

  if (!isOperator) {
    return (
      <section>
        <h1 style={{ marginBottom: 'var(--space-2)' }}>Operations &amp; database invariants</h1>
        <div className="surface-card" style={{ padding: 'var(--space-8)', textAlign: 'center', marginTop: 'var(--space-4)' }}>
          <h2 style={{ fontSize: 'var(--text-lg)', marginBottom: 'var(--space-2)' }}>Operator permissions required</h2>
          <p style={{ color: 'var(--color-text-secondary)', fontSize: 'var(--text-sm)', marginBottom: 'var(--space-5)' }}>
            {user
              ? `Signed in as ${user.email} (${user.role}). System invariant controls, worker triggers, and seat maintenance require the OPERATOR role.`
              : 'Sign in with an OPERATOR account (e.g. operator@seatlock.dev) to inspect live DB invariants and trigger workers.'}
          </p>
          <Button variant="primary" onClick={() => openAuthModal('login')}>
            Sign in as Operator
          </Button>
        </div>
      </section>
    );
  }

  if (overviewQuery.isLoading) {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
        <Skeleton height="120px" />
        <Skeleton height="220px" />
      </div>
    );
  }

  if (overviewQuery.isError || !overviewQuery.data) {
    return (
      <ErrorMessage
        title="Could not load PostgreSQL operations telemetry"
        message={overviewQuery.error instanceof Error ? overviewQuery.error.message : 'Backend error'}
        onRetry={() => overviewQuery.refetch()}
      />
    );
  }

  const data = overviewQuery.data;
  const inv = data.invariants;
  const selectableSeats = (seatsQuery.data || []).filter(
    (s) => s.inventoryStatus === 'AVAILABLE' || s.inventoryStatus === 'DISABLED'
  );
  const targetSeat = selectableSeats.find((s) => s.id === selectedSeatId) || selectableSeats[0] || null;

  return (
    <section>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 'var(--space-4)', marginBottom: 'var(--space-6)' }}>
        <div>
          <h1 style={{ marginBottom: 'var(--space-1)' }}>Operations &amp; database invariants</h1>
          <p style={{ color: 'var(--color-text-secondary)', fontSize: 'var(--text-sm)' }}>
            Live PostgreSQL inventory ledger, hold expiry queue, transactional outbox, and consistency verification.
          </p>
        </div>
        <div style={{ display: 'flex', gap: 'var(--space-2)', flexWrap: 'wrap' }}>
          <Button variant="secondary" size="sm" onClick={refreshAll}>
            Refresh telemetry
          </Button>
          <Button
            variant="primary"
            size="sm"
            isLoading={expireMutation.isPending}
            onClick={() => expireMutation.mutate()}
          >
            Run expiry worker
          </Button>
          <Button
            variant="secondary"
            size="sm"
            isLoading={outboxMutation.isPending}
            onClick={() => outboxMutation.mutate()}
          >
            Flush outbox events
          </Button>
        </div>
      </div>

      {workerNotice && (
        <div
          role="status"
          style={{
            marginBottom: 'var(--space-5)',
            padding: 'var(--space-3) var(--space-4)',
            borderRadius: 'var(--radius-md)',
            backgroundColor: 'var(--color-status-confirmed-bg)',
            border: '1px solid var(--color-status-confirmed-border)',
            color: 'var(--color-status-confirmed-fg)',
            fontSize: 'var(--text-sm)',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
          }}
        >
          <span>{workerNotice}</span>
          <Button variant="ghost" size="sm" onClick={() => setWorkerNotice(null)}>Dismiss</Button>
        </div>
      )}

      {maintenanceMutation.isError && (
        <div
          role="alert"
          style={{
            marginBottom: 'var(--space-5)',
            padding: 'var(--space-3) var(--space-4)',
            borderRadius: 'var(--radius-md)',
            backgroundColor: 'var(--color-status-expired-bg)',
            border: '1px solid var(--color-status-expired-border)',
            color: 'var(--color-status-expired-text)',
            fontSize: 'var(--text-sm)',
          }}
        >
          {maintenanceMutation.error instanceof Error ? maintenanceMutation.error.message : 'Seat update failed'}
        </div>
      )}

      {/* Database Invariant Verification Panel */}
      <div className="surface-card" style={{ padding: 'var(--space-5)', marginBottom: 'var(--space-6)' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 'var(--space-4)', flexWrap: 'wrap', gap: 'var(--space-2)' }}>
          <div>
            <h2 style={{ fontSize: 'var(--text-lg)' }}>Database correctness invariants</h2>
            <div style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
              Verified live against PostgreSQL constraints (<span className="font-mono">uq_active_trip_seat</span> &amp; <span className="font-mono">fk_reservations_trip_seat_inventory</span>)
            </div>
          </div>
          <Badge variant={inv.isHealthy ? 'confirmed' : 'expired'}>
            {inv.isHealthy ? 'ALL INVARIANTS HEALTHY (0 VIOLATIONS)' : 'INVARIANT VIOLATION DETECTED'}
          </Badge>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: 'var(--space-3)' }}>
          {[
            { label: 'Duplicate active holds/bookings', value: inv.duplicateActiveReservations },
            { label: 'Active res vs AVAILABLE seat', value: inv.activeReservationWithAvailableInventory },
            { label: 'HELD expiry mismatch', value: inv.heldInventoryMismatch },
            { label: 'CONFIRMED vs BOOKED mismatch', value: inv.confirmedInventoryMismatch },
            { label: 'Orphan HELD/BOOKED inventory', value: inv.orphanHeldOrBookedInventory },
            { label: 'Overdue holds pending expiry', value: inv.overdueHoldsPendingExpiry, warnIfPositive: true },
          ].map((item) => (
            <div
              key={item.label}
              style={{
                padding: 'var(--space-3)',
                borderRadius: 'var(--radius-md)',
                border: '1px solid var(--color-border-default)',
                backgroundColor: 'var(--color-bg-subtle)',
              }}
            >
              <div style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)', marginBottom: '4px' }}>
                {item.label}
              </div>
              <div
                className="font-mono"
                style={{
                  fontSize: 'var(--text-xl)',
                  fontWeight: 'var(--weight-bold)',
                  color:
                    item.value === 0
                      ? 'var(--color-status-confirmed-fg)'
                      : item.warnIfPositive
                        ? 'var(--color-status-held-text)'
                        : 'var(--color-status-expired-text)',
                }}
              >
                {item.value}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Summary Counts Table Grid */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 'var(--space-4)', marginBottom: 'var(--space-6)' }}>
        <div className="surface-card" style={{ padding: 'var(--space-5)' }}>
          <h3 style={{ fontSize: 'var(--text-base)', marginBottom: 'var(--space-3)' }}>Physical seat inventory ({data.inventorySummary.total})</h3>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-2)', fontSize: 'var(--text-sm)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}><span>AVAILABLE</span><strong className="font-mono">{data.inventorySummary.available}</strong></div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}><span>HELD</span><strong className="font-mono">{data.inventorySummary.held}</strong></div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}><span>BOOKED</span><strong className="font-mono">{data.inventorySummary.booked}</strong></div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}><span>DISABLED</span><strong className="font-mono">{data.inventorySummary.disabled}</strong></div>
          </div>
        </div>

        <div className="surface-card" style={{ padding: 'var(--space-5)' }}>
          <h3 style={{ fontSize: 'var(--text-base)', marginBottom: 'var(--space-3)' }}>Reservation lifecycle ({data.reservationSummary.total})</h3>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-2)', fontSize: 'var(--text-sm)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}><span>HELD</span><strong className="font-mono">{data.reservationSummary.held}</strong></div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}><span>CONFIRMED</span><strong className="font-mono">{data.reservationSummary.confirmed}</strong></div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}><span>EXPIRED</span><strong className="font-mono">{data.reservationSummary.expired}</strong></div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}><span>CANCELLED</span><strong className="font-mono">{data.reservationSummary.cancelled}</strong></div>
          </div>
        </div>

        <div className="surface-card" style={{ padding: 'var(--space-5)' }}>
          <h3 style={{ fontSize: 'var(--text-base)', marginBottom: 'var(--space-3)' }}>Payments &amp; transactional outbox</h3>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-2)', fontSize: 'var(--text-sm)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}><span>Payments SUCCEEDED</span><strong className="font-mono">{data.paymentSummary.succeeded}</strong></div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}><span>Payments FAILED / EXPIRED</span><strong className="font-mono">{data.paymentSummary.failed} / {data.paymentSummary.rejectedExpired}</strong></div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}><span>Outbox PENDING</span><strong className="font-mono">{data.outboxSummary.pending}</strong></div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}><span>Outbox PUBLISHED / FAILED</span><strong className="font-mono">{data.outboxSummary.published} / {data.outboxSummary.failed}</strong></div>
          </div>
        </div>
      </div>

      {/* Seat Maintenance Control */}
      <div className="surface-card" style={{ padding: 'var(--space-5)', marginBottom: 'var(--space-6)' }}>
        <h3 style={{ fontSize: 'var(--text-base)', marginBottom: 'var(--space-1)' }}>Seat maintenance control (DISABLED / AVAILABLE)</h3>
        <p style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)', marginBottom: 'var(--space-4)' }}>
          Toggle an unoccupied seat out of service to test PostgreSQL <span className="font-mono">DISABLED</span> rejection in the booking interface. Active <span className="font-mono">HELD</span> / <span className="font-mono">BOOKED</span> seats cannot be modified.
        </p>
        <div style={{ display: 'flex', gap: 'var(--space-3)', flexWrap: 'wrap', alignItems: 'center' }}>
          <select
            aria-label="Maintenance trip"
            value={activeTripId}
            onChange={(e) => { setSelectedTripId(e.target.value); setSelectedCoachId(''); setSelectedSeatId(''); }}
            style={{ width: 'auto', minWidth: '220px' }}
          >
            {(tripsQuery.data || []).map((t) => (
              <option key={t.id} value={t.id}>{t.tripNumber} — {t.name}</option>
            ))}
          </select>

          <select
            aria-label="Maintenance coach"
            value={activeCoach?.id || ''}
            onChange={(e) => { setSelectedCoachId(e.target.value); setSelectedSeatId(''); }}
            style={{ width: 'auto', minWidth: '130px' }}
          >
            {(coachesQuery.data || []).map((c) => (
              <option key={c.id} value={c.id}>Coach {c.code} ({c.coachClass})</option>
            ))}
          </select>

          <select
            aria-label="Maintenance seat"
            value={targetSeat?.id || ''}
            onChange={(e) => setSelectedSeatId(e.target.value)}
            style={{ width: 'auto', minWidth: '170px' }}
          >
            {selectableSeats.map((s) => (
              <option key={s.id} value={s.id}>
                Seat {s.seatNumber} ({s.inventoryStatus})
              </option>
            ))}
          </select>

          {targetSeat && (
            <Button
              variant={targetSeat.inventoryStatus === 'AVAILABLE' ? 'danger' : 'primary'}
              size="sm"
              isLoading={maintenanceMutation.isPending}
              onClick={() =>
                maintenanceMutation.mutate({
                  tripId: activeTripId,
                  seatId: targetSeat.id,
                  status: targetSeat.inventoryStatus === 'AVAILABLE' ? 'DISABLED' : 'AVAILABLE',
                })
              }
            >
              {targetSeat.inventoryStatus === 'AVAILABLE' ? `Disable ${targetSeat.seatNumber}` : `Restore ${targetSeat.seatNumber}`}
            </Button>
          )}
        </div>
      </div>

      {/* Hold Expiry Queue */}
      <div className="surface-card" style={{ padding: 'var(--space-5)', marginBottom: 'var(--space-6)', overflowX: 'auto' }}>
        <h3 style={{ fontSize: 'var(--text-base)', marginBottom: 'var(--space-3)' }}>Active &amp; overdue hold expiry queue ({data.holdQueue.length})</h3>
        {data.holdQueue.length === 0 ? (
          <p style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>No active HELD reservations in queue.</p>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 'var(--text-xs)' }}>
            <thead>
              <tr style={{ borderBottom: '1px solid var(--color-border-default)', textAlign: 'left', color: 'var(--color-text-secondary)' }}>
                <th style={{ padding: '8px' }}>Reference</th>
                <th style={{ padding: '8px' }}>Passenger</th>
                <th style={{ padding: '8px' }}>Train / Seat</th>
                <th style={{ padding: '8px' }}>Expires At</th>
                <th style={{ padding: '8px' }}>Queue State</th>
              </tr>
            </thead>
            <tbody>
              {data.holdQueue.map((h) => (
                <tr key={h.reservationReference} style={{ borderBottom: '1px solid var(--color-border-muted)' }}>
                  <td className="font-mono" style={{ padding: '8px' }}>{h.reservationReference}</td>
                  <td style={{ padding: '8px' }}>{h.passengerName}</td>
                  <td className="font-mono" style={{ padding: '8px' }}>{h.trainNumber} · {h.coachCode}-{h.seatNumber}</td>
                  <td className="font-mono" style={{ padding: '8px' }}>{h.holdExpiresAt ? new Date(h.holdExpiresAt).toLocaleString() : '—'}</td>
                  <td style={{ padding: '8px' }}>
                    <Badge variant={h.isOverdue ? 'expired' : 'held'}>
                      {h.isOverdue ? `Overdue by ${Math.abs(h.secondsRemaining)}s` : `${h.secondsRemaining}s left`}
                    </Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* Recent Payment Attempts & Outbox Events */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(420px, 1fr))', gap: 'var(--space-4)' }}>
        <div className="surface-card" style={{ padding: 'var(--space-5)', overflowX: 'auto' }}>
          <h3 style={{ fontSize: 'var(--text-base)', marginBottom: 'var(--space-3)' }}>Recent payment attempts</h3>
          {data.recentPaymentAttempts.length === 0 ? (
            <p style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>No payment attempts recorded yet.</p>
          ) : (
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 'var(--text-xs)' }}>
              <thead>
                <tr style={{ borderBottom: '1px solid var(--color-border-default)', textAlign: 'left', color: 'var(--color-text-secondary)' }}>
                  <th style={{ padding: '6px' }}>Reservation</th>
                  <th style={{ padding: '6px' }}>Provider Ref</th>
                  <th style={{ padding: '6px' }}>Amount</th>
                  <th style={{ padding: '6px' }}>Status</th>
                </tr>
              </thead>
              <tbody>
                {data.recentPaymentAttempts.map((pa) => (
                  <tr key={pa.id} style={{ borderBottom: '1px solid var(--color-border-muted)' }}>
                    <td className="font-mono" style={{ padding: '6px' }}>{pa.reservationReference}</td>
                    <td className="font-mono" style={{ padding: '6px' }}>{pa.providerReference}</td>
                    <td style={{ padding: '6px' }}>{formatCurrency(pa.amount, pa.currency)}</td>
                    <td style={{ padding: '6px' }}>
                      <Badge variant={pa.status === 'SUCCEEDED' ? 'confirmed' : pa.status === 'FAILED' ? 'held' : 'expired'}>
                        {pa.status}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="surface-card" style={{ padding: 'var(--space-5)', overflowX: 'auto' }}>
          <h3 style={{ fontSize: 'var(--text-base)', marginBottom: 'var(--space-3)' }}>Transactional outbox log</h3>
          {data.recentOutboxEvents.length === 0 ? (
            <p style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>No outbox events recorded yet.</p>
          ) : (
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 'var(--text-xs)' }}>
              <thead>
                <tr style={{ borderBottom: '1px solid var(--color-border-default)', textAlign: 'left', color: 'var(--color-text-secondary)' }}>
                  <th style={{ padding: '6px' }}>Event Type</th>
                  <th style={{ padding: '6px' }}>Aggregate</th>
                  <th style={{ padding: '6px' }}>Retries</th>
                  <th style={{ padding: '6px' }}>Status</th>
                </tr>
              </thead>
              <tbody>
                {data.recentOutboxEvents.map((ev) => (
                  <tr key={ev.id} style={{ borderBottom: '1px solid var(--color-border-muted)' }}>
                    <td className="font-mono" style={{ padding: '6px' }}>{ev.eventType}</td>
                    <td className="font-mono" style={{ padding: '6px' }}>{ev.aggregateId}</td>
                    <td className="font-mono" style={{ padding: '6px' }}>{ev.retryCount}</td>
                    <td style={{ padding: '6px' }}>
                      <Badge variant={ev.processingStatus === 'PUBLISHED' ? 'confirmed' : ev.processingStatus === 'PENDING' ? 'held' : 'expired'}>
                        {ev.processingStatus}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </section>
  );
};
