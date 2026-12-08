import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  cancelReservationHold,
  confirmReservation,
  fetchReservationById,
  listReservations,
} from '../../api/reservations';
import { queryKeys } from '../../api/queryKeys';
import { formatCurrency } from '../../lib/formatters';
import { formatSeatPosition } from '../../lib/seatClassification';
import { useAuth } from '../../context/AuthContext';
import type { Reservation, ReservationStatus } from '../../types';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { ErrorMessage } from '../../components/ui/ErrorMessage';
import { Skeleton } from '../../components/ui/Skeleton';

const STATUS_BADGE_MAP: Record<ReservationStatus, 'held' | 'confirmed' | 'expired' | 'cancelled'> = {
  HELD: 'held',
  CONFIRMED: 'confirmed',
  EXPIRED: 'expired',
  CANCELLED: 'cancelled',
};

export function ReservationsPage() {
  const client = useQueryClient();
  const { user, openAuthModal } = useAuth();
  const [statusFilter, setStatusFilter] = useState<'ALL' | ReservationStatus>('ALL');
  const [scope, setScope] = useState<'MINE' | 'ALL'>('MINE');
  const [lookupInput, setLookupInput] = useState('');
  const [lookupResult, setLookupResult] = useState<Reservation | null>(null);
  const [lookupError, setLookupError] = useState<string | null>(null);
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  const includeAll = scope === 'ALL' && user?.role === 'OPERATOR';
  const query = useQuery({
    queryKey: queryKeys.reservations.list(user ? (includeAll ? 'all' : user.id) : 'guest'),
    queryFn: () => listReservations(includeAll),
    enabled: Boolean(user),
  });

  const invalidateAll = () => {
    client.invalidateQueries({ queryKey: ['my-reservations'] });
    client.invalidateQueries({ queryKey: queryKeys.trips.all });
    client.invalidateQueries({ queryKey: queryKeys.operations.overview });
  };

  const release = useMutation({
    mutationFn: cancelReservationHold,
    onSuccess: (res) => {
      setActionMessage(res.message);
      setLookupResult(null);
      invalidateAll();
    },
  });

  const confirm = useMutation({
    mutationFn: ({ id, outcome }: { id: string; outcome: 'SUCCESS' | 'FAILURE' }) =>
      confirmReservation(id, {
        reservationId: id,
        paymentMethod: 'SIMULATED_CARD',
        paymentOutcome: outcome,
      }),
    onSuccess: (res) => {
      setActionMessage(`Reservation ${res.reservationId} confirmed cleanly.`);
      setLookupResult(null);
      invalidateAll();
    },
    onError: () => {
      invalidateAll();
    },
  });

  const handleLookup = async (e: React.FormEvent) => {
    e.preventDefault();
    setLookupError(null);
    setLookupResult(null);
    const trimmed = lookupInput.trim();
    if (!trimmed) return;
    try {
      const found = await fetchReservationById(trimmed);
      setLookupResult(found);
    } catch (err) {
      setLookupError(err instanceof Error ? err.message : `Reservation ${trimmed} not found`);
    }
  };

  const reservations = (query.data || []).filter((r) =>
    statusFilter === 'ALL' ? true : r.status === statusFilter
  );

  const activeError =
    (release.isError && (release.error instanceof Error ? release.error.message : 'Could not release hold.')) ||
    (confirm.isError && (confirm.error instanceof Error ? confirm.error.message : 'Could not confirm reservation.')) ||
    null;

  const renderCard = (r: Reservation) => (
    <article
      className="surface-card"
      key={r.reservationId}
      style={{
        padding: 'var(--space-5)',
        marginTop: 'var(--space-4)',
        display: 'flex',
        flexDirection: 'column',
        gap: 'var(--space-3)',
      }}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 'var(--space-2)' }}>
        <div>
          <h2 style={{ fontSize: 'var(--text-lg)' }}>
            {r.trip.name} <span className="font-mono" style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>({r.trip.tripNumber})</span>
          </h2>
          <div style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)', marginTop: '2px' }}>
            {r.trip.origin.code} → {r.trip.destination.code} &nbsp;·&nbsp; {r.trip.departureDate} at {r.trip.departureTime}
          </div>
        </div>
        <Badge variant={STATUS_BADGE_MAP[r.status]}>{r.status}</Badge>
      </div>

      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
          gap: 'var(--space-3)',
          padding: 'var(--space-3)',
          backgroundColor: 'var(--color-bg-subtle)',
          borderRadius: 'var(--radius-md)',
          fontSize: 'var(--text-xs)',
        }}
      >
        <div>
          <div style={{ color: 'var(--color-text-secondary)' }}>Passenger</div>
          <div style={{ fontWeight: 'var(--weight-medium)', color: 'var(--color-text-primary)' }}>
            {r.passenger.fullName} (<span className="font-mono">{r.passenger.email}</span>)
          </div>
        </div>
        <div>
          <div style={{ color: 'var(--color-text-secondary)' }}>Reference</div>
          <div className="font-mono" style={{ fontWeight: 'var(--weight-semibold)', color: 'var(--color-text-primary)' }}>
            {r.reservationId}
          </div>
        </div>
        <div>
          <div style={{ color: 'var(--color-text-secondary)' }}>Allocation</div>
          <div className="font-mono" style={{ fontWeight: 'var(--weight-semibold)', color: 'var(--color-text-primary)' }}>
            Coach {r.coachCode} · Seat {r.seatNumber} ({formatSeatPosition(r.seatPosition)})
          </div>
        </div>
        <div>
          <div style={{ color: 'var(--color-text-secondary)' }}>Total Fare</div>
          <div style={{ fontWeight: 'var(--weight-semibold)', color: 'var(--color-text-primary)' }}>
            {formatCurrency(r.fareBreakdown.total, r.trip.currency)}
          </div>
        </div>
        <div>
          <div style={{ color: 'var(--color-text-secondary)' }}>Timestamps</div>
          <div className="font-mono" style={{ color: 'var(--color-text-primary)' }}>
            Created {new Date(r.createdAt).toLocaleString()}
          </div>
          {r.heldExpiresAt && r.status === 'HELD' && (
            <div className="font-mono" style={{ color: 'var(--color-status-held-text)' }}>
              Expires {new Date(r.heldExpiresAt).toLocaleString()}
            </div>
          )}
          {r.confirmedAt && (
            <div className="font-mono" style={{ color: 'var(--color-status-confirmed-fg)' }}>
              Confirmed {new Date(r.confirmedAt).toLocaleString()}
            </div>
          )}
        </div>
      </div>

      <div style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
        Breakdown: Base {formatCurrency(r.fareBreakdown.baseFare, r.trip.currency)} + Berth {formatCurrency(r.fareBreakdown.berthModifier, r.trip.currency)} + Reservation {formatCurrency(r.fareBreakdown.reservationFee, r.trip.currency)} + Service {formatCurrency(r.fareBreakdown.serviceFee, r.trip.currency)} = <strong style={{ color: 'var(--color-text-primary)' }}>{formatCurrency(r.fareBreakdown.total, r.trip.currency)}</strong>
      </div>

      {r.paymentAttempts && r.paymentAttempts.length > 0 && (
        <div style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)', borderTop: '1px solid var(--color-border-muted)', paddingTop: 'var(--space-2)' }}>
          <strong>Payment Attempts:</strong>{' '}
          {r.paymentAttempts.map((pa, idx) => (
            <span key={pa.id} className="font-mono">
              {idx > 0 ? ' | ' : ''}
              {pa.providerReference} ({pa.status})
            </span>
          ))}
        </div>
      )}

      {r.status === 'HELD' && (
        <div style={{ display: 'flex', gap: 'var(--space-2)', flexWrap: 'wrap' }}>
          <Button
            variant="primary"
            size="sm"
            isLoading={confirm.isPending}
            onClick={() => confirm.mutate({ id: r.reservationId, outcome: 'SUCCESS' })}
          >
            Confirm &amp; Pay
          </Button>
          <Button
            variant="secondary"
            size="sm"
            isLoading={confirm.isPending}
            onClick={() => confirm.mutate({ id: r.reservationId, outcome: 'FAILURE' })}
          >
            Simulate Payment Failure
          </Button>
          <Button
            variant="danger"
            size="sm"
            isLoading={release.isPending}
            onClick={() => release.mutate(r.reservationId)}
          >
            Release Hold
          </Button>
        </div>
      )}
    </article>
  );

  if (!user) {
    return (
      <section>
        <h1 style={{ marginBottom: 'var(--space-2)' }}>My reservations</h1>
        <div className="surface-card" style={{ padding: 'var(--space-8)', textAlign: 'center', marginTop: 'var(--space-4)' }}>
          <h2 style={{ fontSize: 'var(--text-lg)', marginBottom: 'var(--space-2)' }}>Sign in required</h2>
          <p style={{ color: 'var(--color-text-secondary)', fontSize: 'var(--text-sm)', marginBottom: 'var(--space-5)' }}>
            Reservations are isolated per authenticated account in PostgreSQL. Sign in or register to view and manage your bookings.
          </p>
          <div style={{ display: 'flex', justifyContent: 'center', gap: 'var(--space-3)' }}>
            <Button variant="primary" onClick={() => openAuthModal('login')}>Sign in</Button>
            <Button variant="secondary" onClick={() => openAuthModal('register')}>Create account</Button>
          </div>
        </div>
      </section>
    );
  }

  return (
    <section>
      <div style={{ marginBottom: 'var(--space-6)' }}>
        <h1 style={{ marginBottom: 'var(--space-1)' }}>My reservations</h1>
        <p style={{ color: 'var(--color-text-secondary)', fontSize: 'var(--text-sm)' }}>
          Signed in as <strong>{user.fullName}</strong> (<span className="font-mono">{user.email}</span>). Showing reservations owned by your account.
        </p>
      </div>

      {/* Reference lookup */}
      <form
        onSubmit={handleLookup}
        className="surface-card"
        style={{
          padding: 'var(--space-4) var(--space-5)',
          marginBottom: 'var(--space-5)',
          display: 'flex',
          gap: 'var(--space-3)',
          alignItems: 'center',
          flexWrap: 'wrap',
        }}
      >
        <input
          type="text"
          value={lookupInput}
          onChange={(e) => setLookupInput(e.target.value)}
          placeholder="Lookup by reference (e.g. SL-2026-31587428)"
          aria-label="Lookup reservation by reference"
          style={{ flex: 1, minWidth: '240px' }}
        />
        <Button type="submit" variant="secondary" size="sm">
          Lookup reference
        </Button>
        {lookupResult && (
          <Button type="button" variant="ghost" size="sm" onClick={() => { setLookupResult(null); setLookupInput(''); }}>
            Clear lookup
          </Button>
        )}
      </form>

      {lookupError && (
        <div style={{ marginBottom: 'var(--space-4)' }}>
          <ErrorMessage title="Lookup failed" message={lookupError} />
        </div>
      )}

      {lookupResult && (
        <div style={{ marginBottom: 'var(--space-6)' }}>
          <div style={{ fontSize: 'var(--text-xs)', fontWeight: 'var(--weight-semibold)', color: 'var(--color-accent-primary)', textTransform: 'uppercase' }}>
            Lookup Result
          </div>
          {renderCard(lookupResult)}
        </div>
      )}

      {/* Scope & Status filter pills */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 'var(--space-4)', flexWrap: 'wrap', gap: 'var(--space-2)' }}>
        <div style={{ display: 'flex', gap: 'var(--space-2)', flexWrap: 'wrap' }}>
          {(['ALL', 'HELD', 'CONFIRMED', 'EXPIRED', 'CANCELLED'] as const).map((st) => (
            <Button
              key={st}
              variant={statusFilter === st ? 'primary' : 'secondary'}
              size="sm"
              onClick={() => setStatusFilter(st)}
            >
              {st}
            </Button>
          ))}
        </div>
        {user.role === 'OPERATOR' && (
          <div style={{ display: 'flex', gap: 'var(--space-2)' }}>
            <Button variant={scope === 'MINE' ? 'primary' : 'ghost'} size="sm" onClick={() => setScope('MINE')}>
              My bookings
            </Button>
            <Button variant={scope === 'ALL' ? 'primary' : 'ghost'} size="sm" onClick={() => setScope('ALL')}>
              All passengers (Operator)
            </Button>
          </div>
        )}
      </div>

      {actionMessage && (
        <div
          role="status"
          style={{
            marginBottom: 'var(--space-4)',
            padding: 'var(--space-3) var(--space-4)',
            borderRadius: 'var(--radius-md)',
            backgroundColor: 'var(--color-status-confirmed-bg)',
            border: '1px solid var(--color-status-confirmed-border)',
            color: 'var(--color-status-confirmed-fg)',
            fontSize: 'var(--text-sm)',
          }}
        >
          {actionMessage}
        </div>
      )}

      {activeError && (
        <div
          role="alert"
          style={{
            marginBottom: 'var(--space-4)',
            padding: 'var(--space-3) var(--space-4)',
            borderRadius: 'var(--radius-md)',
            backgroundColor: 'var(--color-status-expired-bg)',
            border: '1px solid var(--color-status-expired-border)',
            color: 'var(--color-status-expired-text)',
            fontSize: 'var(--text-sm)',
          }}
        >
          {activeError}
        </div>
      )}

      {query.isLoading && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
          <Skeleton height="120px" />
          <Skeleton height="120px" />
        </div>
      )}

      {query.isError && (
        <ErrorMessage
          title="Could not load reservations"
          message={query.error instanceof Error ? query.error.message : 'Network error'}
          onRetry={() => query.refetch()}
        />
      )}

      {!query.isLoading && !query.isError && reservations.length === 0 && (
        <div className="surface-card" style={{ padding: 'var(--space-6)', textAlign: 'center', color: 'var(--color-text-secondary)' }}>
          No reservations found for filter <strong>{statusFilter}</strong>.
        </div>
      )}

      {reservations.map(renderCard)}
    </section>
  );
}
