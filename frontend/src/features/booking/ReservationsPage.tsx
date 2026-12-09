import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  cancelBooking,
  confirmBookingHold,
  fetchBookingByPnr,
  fetchBookings,
} from '../../api/railway';
import { queryKeys } from '../../api/queryKeys';
import { useAuth } from '../../context/AuthContext';
import type { BookingDetail } from '../../types/railway';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { ErrorMessage } from '../../components/ui/ErrorMessage';
import { Skeleton } from '../../components/ui/Skeleton';
import { HoldCountdown } from './HoldCountdown';
import { formatCurrency } from '../../lib/formatters';

function getBadgeVariant(status: string): 'held' | 'confirmed' | 'expired' | 'cancelled' {
  switch (status) {
    case 'HELD':
      return 'held';
    case 'CONFIRMED':
      return 'confirmed';
    case 'EXPIRED':
      return 'expired';
    default:
      return 'cancelled';
  }
}

export const ReservationsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { user, openAuthModal } = useAuth();
  const isOperator = user?.role === 'OPERATOR' || user?.role === 'ADMIN';

  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [scopeAll, setScopeAll] = useState<boolean>(false);
  const [lookupPnr, setLookupPnr] = useState<string>('');
  const [searchedBooking, setSearchedBooking] = useState<BookingDetail | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);

  const {
    data: bookings = [],
    isLoading,
    isError,
    refetch,
  } = useQuery({
    queryKey: queryKeys.bookings.list(statusFilter, scopeAll && isOperator ? 'all' : 'self'),
    queryFn: () =>
      fetchBookings({
        status: statusFilter,
        scope: scopeAll && isOperator ? 'all' : undefined,
      }),
    enabled: Boolean(user),
  });

  const lookupMutation = useMutation({
    mutationFn: (pnr: string) => fetchBookingByPnr(pnr),
    onSuccess: (bk) => {
      setActionError(null);
      setSearchedBooking(bk);
    },
    onError: (err: Error) => {
      setSearchedBooking(null);
      setActionError(err.message);
    },
  });

  const confirmMutation = useMutation({
    mutationFn: ({ pnr, outcome }: { pnr: string; outcome: 'SUCCESS' | 'FAILURE' }) =>
      confirmBookingHold(pnr, { paymentMethod: 'UPI', simulatedOutcome: outcome }),
    onSuccess: (bk) => {
      setActionError(null);
      setActionSuccess(`PNR ${bk.pnr} confirmed cleanly.`);
      if (searchedBooking?.pnr === bk.pnr) setSearchedBooking(bk);
      queryClient.invalidateQueries({ queryKey: queryKeys.bookings.all });
      refetch();
    },
    onError: (err: Error) => {
      setActionSuccess(null);
      setActionError(err.message);
      refetch();
    },
  });

  const cancelMutation = useMutation({
    mutationFn: (pnr: string) => cancelBooking(pnr),
    onSuccess: (res) => {
      setActionError(null);
      setActionSuccess(res.message);
      setSearchedBooking(null);
      queryClient.invalidateQueries({ queryKey: queryKeys.bookings.all });
      refetch();
    },
    onError: (err: Error) => {
      setActionSuccess(null);
      setActionError(err.message);
      refetch();
    },
  });

  if (!user) {
    return (
      <section>
        <h1 style={{ marginBottom: 'var(--space-2)' }}>My bookings</h1>
        <div className="surface-card" style={{ padding: 'var(--space-8)', textAlign: 'center', marginTop: 'var(--space-4)' }}>
          <h2 style={{ fontSize: 'var(--text-lg)', marginBottom: 'var(--space-2)' }}>Sign in to view your PNRs</h2>
          <p style={{ color: 'var(--color-text-secondary)', fontSize: 'var(--text-sm)', marginBottom: 'var(--space-5)' }}>
            Sign in or register an account to inspect your route-based PNR bookings, seat allocations, and payment attempts.
          </p>
          <div style={{ display: 'flex', justifyContent: 'center', gap: 'var(--space-3)' }}>
            <Button variant="primary" onClick={() => openAuthModal('login')}>Sign in</Button>
            <Button variant="secondary" onClick={() => openAuthModal('register')}>Create account</Button>
          </div>
        </div>
      </section>
    );
  }

  const displayedList = searchedBooking ? [searchedBooking] : bookings;

  return (
    <section>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 'var(--space-4)', marginBottom: 'var(--space-6)' }}>
        <div>
          <h1 style={{ marginBottom: 'var(--space-1)' }}>My bookings (PNR ledger)</h1>
          <p style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>
            Inspect route segments, per-passenger seat allocations, payment attempts, or cancel bookings.
          </p>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (lookupPnr.trim()) lookupMutation.mutate(lookupPnr.trim());
          }}
          style={{ display: 'flex', gap: 'var(--space-2)', alignItems: 'center' }}
        >
          <input
            type="text"
            value={lookupPnr}
            onChange={(e) => setLookupPnr(e.target.value)}
            placeholder="Lookup PNR (e.g. PNR20260001)"
            style={{ width: '210px' }}
          />
          <Button type="submit" variant="secondary" size="sm" isLoading={lookupMutation.isPending}>
            Lookup PNR
          </Button>
          {searchedBooking && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => {
                setSearchedBooking(null);
                setLookupPnr('');
              }}
            >
              Clear
            </Button>
          )}
        </form>
      </div>

      {/* Filters */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 'var(--space-3)', marginBottom: 'var(--space-5)' }}>
        <div style={{ display: 'flex', gap: 'var(--space-2)', flexWrap: 'wrap' }}>
          {['ALL', 'HELD', 'CONFIRMED', 'EXPIRED', 'CANCELLED'].map((st) => (
            <Button
              key={st}
              type="button"
              size="sm"
              variant={statusFilter === st ? 'primary' : 'secondary'}
              onClick={() => {
                setSearchedBooking(null);
                setStatusFilter(st);
              }}
            >
              {st === 'ALL' ? 'All statuses' : st}
            </Button>
          ))}
        </div>

        {isOperator && (
          <Button
            type="button"
            size="sm"
            variant={scopeAll ? 'primary' : 'secondary'}
            onClick={() => setScopeAll((p) => !p)}
          >
            {scopeAll ? 'Showing all platform PNRs' : 'Show all users (Operator)'}
          </Button>
        )}
      </div>

      {actionError && (
        <ErrorMessage
          title="Booking action failed"
          message={actionError}
          style={{ marginBottom: 'var(--space-4)' }}
        />
      )}

      {actionSuccess && (
        <div
          role="status"
          style={{
            marginBottom: 'var(--space-4)',
            padding: 'var(--space-3) var(--space-4)',
            borderRadius: 'var(--radius-md)',
            backgroundColor: 'var(--color-status-confirmed-bg)',
            border: '1px solid var(--color-status-confirmed-border)',
            color: 'var(--color-status-confirmed-text)',
            fontSize: 'var(--text-sm)',
            display: 'flex',
            justifyContent: 'space-between',
          }}
        >
          <span>{actionSuccess}</span>
          <Button variant="ghost" size="sm" onClick={() => setActionSuccess(null)}>Dismiss</Button>
        </div>
      )}

      {isError && (
        <ErrorMessage
          title="Could not load bookings"
          message="Failed to query /api/v1/bookings."
          onRetry={() => refetch()}
          style={{ marginBottom: 'var(--space-4)' }}
        />
      )}

      {isLoading ? (
        <Skeleton width="100%" height="220px" />
      ) : displayedList.length === 0 ? (
        <div className="surface-card" style={{ padding: 'var(--space-8)', textAlign: 'center', fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>
          No PNR bookings found for the selected filter.
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
          {displayedList.map((bk) => (
            <div key={bk.bookingId} className="surface-card" style={{ padding: 'var(--space-5)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 'var(--space-3)', marginBottom: 'var(--space-4)' }}>
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-2)', flexWrap: 'wrap' }}>
                    <span className="font-mono" style={{ fontSize: 'var(--text-base)', fontWeight: 'var(--weight-bold)', color: 'var(--color-accent-primary)' }}>
                      {bk.pnr}
                    </span>
                    <Badge variant={getBadgeVariant(bk.bookingStatus)}>{bk.bookingStatus}</Badge>
                    <span className="font-mono" style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
                      {bk.trainNumber} · {bk.trainName} ({bk.classCode})
                    </span>
                  </div>
                  <div style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-primary)', marginTop: '6px' }}>
                    <span className="font-mono" style={{ fontWeight: 'var(--weight-semibold)' }}>
                      {bk.fromStationCode} → {bk.toStationCode}
                    </span>{' '}
                    <span style={{ color: 'var(--color-text-secondary)' }}>
                      · Stop #{bk.fromStopSequence} to #{bk.toStopSequence} · {bk.distanceKm} km · Date {bk.serviceDate}
                    </span>
                  </div>
                </div>

                <div style={{ textAlign: 'right' }}>
                  <div className="font-mono" style={{ fontSize: 'var(--text-lg)', fontWeight: 'var(--weight-bold)' }}>
                    {formatCurrency(bk.fareBreakdown.totalAmount)}
                  </div>
                  <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
                    {bk.passengers.length} passenger{bk.passengers.length > 1 ? 's' : ''}
                  </div>
                </div>
              </div>

              {bk.bookingStatus === 'HELD' && bk.holdExpiresAt && (
                <div style={{ marginBottom: 'var(--space-4)' }}>
                  <HoldCountdown
                    expiresAt={bk.holdExpiresAt}
                    seatNumber={bk.passengers.map((p) => `${p.coachCode}-${p.seatNumber}`).join(', ')}
                    onExpire={() => refetch()}
                  />
                </div>
              )}

              {/* Passengers & Seat Allocations */}
              <div style={{ overflowX: 'auto', marginBottom: 'var(--space-4)' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 'var(--text-xs)' }}>
                  <thead>
                    <tr style={{ borderBottom: '1px solid var(--color-border-default)', textAlign: 'left', color: 'var(--color-text-secondary)' }}>
                      <th style={{ padding: '6px 8px' }}>#</th>
                      <th style={{ padding: '6px 8px' }}>Passenger</th>
                      <th style={{ padding: '6px 8px' }}>Age / Gender</th>
                      <th style={{ padding: '6px 8px' }}>Allocated Seat</th>
                      <th style={{ padding: '6px 8px' }}>Berth</th>
                      <th style={{ padding: '6px 8px' }}>Allocation State</th>
                    </tr>
                  </thead>
                  <tbody>
                    {bk.passengers.map((p) => (
                      <tr key={p.passengerId} style={{ borderBottom: '1px solid var(--color-border-muted)' }}>
                        <td className="font-mono" style={{ padding: '6px 8px' }}>{p.passengerNumber}</td>
                        <td style={{ padding: '6px 8px', fontWeight: 'var(--weight-medium)' }}>{p.passengerName}</td>
                        <td className="font-mono" style={{ padding: '6px 8px' }}>{p.age} · {p.gender}</td>
                        <td className="font-mono" style={{ padding: '6px 8px', fontWeight: 'var(--weight-bold)', color: 'var(--color-accent-primary)' }}>
                          {p.coachCode}-{p.seatNumber}
                        </td>
                        <td className="font-mono" style={{ padding: '6px 8px' }}>{p.berthType}</td>
                        <td style={{ padding: '6px 8px' }}>
                          <Badge variant={getBadgeVariant(p.allocationStatus)}>{p.allocationStatus}</Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Payment Attempts */}
              {bk.paymentAttempts.length > 0 && (
                <div style={{ marginBottom: 'var(--space-4)', fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
                  <strong>Payment Attempts:</strong>{' '}
                  {bk.paymentAttempts.map((pa, idx) => (
                    <span key={pa.id} className="font-mono">
                      {idx > 0 ? ' | ' : ''}
                      {pa.status} ({pa.paymentMethod} · {pa.providerReference})
                    </span>
                  ))}
                </div>
              )}

              {/* Actions */}
              {bk.canCancel && (
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 'var(--space-3)', paddingTop: 'var(--space-3)', borderTop: '1px solid var(--color-border-muted)' }}>
                  <span style={{ fontSize: '11px', color: 'var(--color-text-secondary)', maxWidth: '460px' }}>
                    {bk.cancellationPolicy}
                  </span>
                  <div style={{ display: 'flex', gap: 'var(--space-2)', flexWrap: 'wrap' }}>
                    {bk.bookingStatus === 'HELD' && (
                      <>
                        <Button
                          size="sm"
                          variant="secondary"
                          isLoading={confirmMutation.isPending}
                          onClick={() => confirmMutation.mutate({ pnr: bk.pnr, outcome: 'SUCCESS' })}
                        >
                          Confirm &amp; pay
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          isLoading={confirmMutation.isPending}
                          onClick={() => confirmMutation.mutate({ pnr: bk.pnr, outcome: 'FAILURE' })}
                        >
                          Simulate payment fail
                        </Button>
                      </>
                    )}
                    <Button
                      size="sm"
                      variant="danger"
                      isLoading={cancelMutation.isPending}
                      onClick={() => cancelMutation.mutate(bk.pnr)}
                    >
                      {bk.bookingStatus === 'HELD' ? 'Release hold' : 'Cancel booking'}
                    </Button>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </section>
  );
};
