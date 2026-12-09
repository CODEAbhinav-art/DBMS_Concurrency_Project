import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { cancelAdminBooking, fetchAdminBookings } from '../../api/admin';
import { queryKeys } from '../../api/queryKeys';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { ErrorMessage } from '../../components/ui/ErrorMessage';
import { formatCurrency } from '../../lib/formatters';

function bookingVariant(status: string): 'confirmed' | 'held' | 'expired' | 'cancelled' {
  if (status === 'CONFIRMED') return 'confirmed';
  if (status === 'HELD') return 'held';
  if (status === 'EXPIRED') return 'expired';
  return 'cancelled';
}

export const AdminBookingsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [pnr, setPnr] = useState('');
  const [trainNumber, setTrainNumber] = useState('');
  const [serviceDate, setServiceDate] = useState('');
  const [status, setStatus] = useState('ALL');
  const [expandedPnr, setExpandedPnr] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const filters = { pnr, trainNumber, date: serviceDate, status };

  const { data: bookings = [], isLoading } = useQuery({
    queryKey: queryKeys.admin.bookings(filters),
    queryFn: () => fetchAdminBookings(filters),
  });

  const cancelMutation = useMutation({
    mutationFn: (targetPnr: string) => cancelAdminBooking(targetPnr),
    onSuccess: (res) => {
      setErrorMsg(null);
      setFeedback(res.message);
      queryClient.invalidateQueries({ queryKey: ['admin', 'bookings'] });
      queryClient.invalidateQueries({ queryKey: queryKeys.admin.dashboard });
      queryClient.invalidateQueries({ queryKey: ['bookings'] });
    },
    onError: (err: Error) => {
      setFeedback(null);
      setErrorMsg(err.message);
    },
  });

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
      <div>
        <h2 style={{ fontSize: 'var(--text-2xl)', marginBottom: '4px' }}>All Bookings &amp; PNRs</h2>
        <p style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>
          Search passenger PNRs, inspect segment allocations &amp; payment attempts, and cancel active bookings cleanly.
        </p>
      </div>

      {errorMsg && <ErrorMessage title="Booking action failed" message={errorMsg} />}
      {feedback && (
        <div
          className="surface-card"
          style={{
            padding: 'var(--space-3) var(--space-4)',
            borderColor: 'var(--color-status-confirmed-border)',
            backgroundColor: 'var(--color-status-confirmed-bg)',
            color: 'var(--color-status-confirmed-text)',
            fontSize: 'var(--text-sm)',
          }}
        >
          {feedback}
        </div>
      )}

      {/* Filters */}
      <div className="surface-card" style={{ padding: 'var(--space-4)' }}>
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))',
            gap: 'var(--space-3)',
          }}
        >
          <div>
            <label htmlFor="ab-pnr">PNR</label>
            <input
              id="ab-pnr"
              type="text"
              value={pnr}
              onChange={(e) => setPnr(e.target.value.toUpperCase())}
              placeholder="e.g. SL..."
            />
          </div>
          <div>
            <label htmlFor="ab-train">Train number</label>
            <input
              id="ab-train"
              type="text"
              value={trainNumber}
              onChange={(e) => setTrainNumber(e.target.value)}
              placeholder="e.g. 12951"
            />
          </div>
          <div>
            <label htmlFor="ab-date">Journey date</label>
            <input
              id="ab-date"
              type="date"
              value={serviceDate}
              onChange={(e) => setServiceDate(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="ab-status">Status</label>
            <select id="ab-status" value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="ALL">All statuses</option>
              <option value="CONFIRMED">CONFIRMED</option>
              <option value="HELD">HELD</option>
              <option value="CANCELLED">CANCELLED</option>
              <option value="EXPIRED">EXPIRED</option>
            </select>
          </div>
        </div>
      </div>

      {/* Results */}
      <div className="surface-card" style={{ padding: 'var(--space-5)' }}>
        <h3 style={{ fontSize: 'var(--text-base)', marginBottom: 'var(--space-3)' }}>
          Matching bookings ({bookings.length})
        </h3>
        {isLoading ? (
          <div style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>
            Loading bookings...
          </div>
        ) : bookings.length === 0 ? (
          <div style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>
            No bookings matched the current filters.
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
            {bookings.map((b) => {
              const isOpen = expandedPnr === b.pnr;
              return (
                <div
                  key={b.bookingId}
                  style={{
                    border: '1px solid var(--color-border-default)',
                    borderRadius: 'var(--radius-md)',
                    padding: 'var(--space-4)',
                    backgroundColor: 'var(--color-bg-surface)',
                  }}
                >
                  <div
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      flexWrap: 'wrap',
                      gap: 'var(--space-3)',
                    }}
                  >
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 'var(--space-3)', alignItems: 'center' }}>
                      <span style={{ fontFamily: 'var(--font-mono)', fontWeight: 700, fontSize: 'var(--text-sm)' }}>
                        {b.pnr}
                      </span>
                      <Badge variant={bookingVariant(b.bookingStatus)}>{b.bookingStatus}</Badge>
                      <span style={{ fontSize: 'var(--text-xs)', fontWeight: 600 }}>
                        {b.trainNumber} · {b.trainName}
                      </span>
                      <span style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
                        {b.fromStationCode} → {b.toStationCode} ({b.serviceDate})
                      </span>
                      <span style={{ fontSize: 'var(--text-xs)', fontFamily: 'var(--font-mono)' }}>
                        {b.classCode} · {b.passengers.length} pax · {formatCurrency(b.fareBreakdown.totalAmount)}
                      </span>
                    </div>

                    <div style={{ display: 'flex', gap: 'var(--space-2)' }}>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => setExpandedPnr(isOpen ? null : b.pnr)}
                      >
                        {isOpen ? 'Hide details' : 'View details'}
                      </Button>
                      {b.canCancel && (
                        <Button
                          size="sm"
                          variant="danger"
                          isLoading={cancelMutation.isPending}
                          onClick={() => {
                            if (
                              window.confirm(
                                `Cancel booking ${b.pnr} (${b.fromStationCode} → ${b.toStationCode}) and release ${b.passengers.length} seat allocation(s)?`
                              )
                            ) {
                              cancelMutation.mutate(b.pnr);
                            }
                          }}
                        >
                          Cancel booking
                        </Button>
                      )}
                    </div>
                  </div>

                  {isOpen && (
                    <div
                      style={{
                        marginTop: 'var(--space-3)',
                        paddingTop: 'var(--space-3)',
                        borderTop: '1px solid var(--color-border-subtle)',
                        display: 'grid',
                        gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))',
                        gap: 'var(--space-4)',
                        fontSize: 'var(--text-xs)',
                      }}
                    >
                      <div>
                        <div style={{ fontWeight: 600, marginBottom: '6px' }}>
                          Passengers &amp; Segment Allocations ([{b.fromStopSequence}, {b.toStopSequence}))
                        </div>
                        <ul style={{ margin: 0, paddingLeft: '16px', display: 'flex', flexDirection: 'column', gap: '4px' }}>
                          {b.passengers.map((p) => (
                            <li key={p.passengerId}>
                              <strong>{p.passengerName}</strong> ({p.age}/{p.gender}) —{' '}
                              <span style={{ fontFamily: 'var(--font-mono)' }}>
                                {p.coachCode}-{p.seatNumber}
                              </span>{' '}
                              ({p.berthType}) · {p.allocationStatus}
                            </li>
                          ))}
                        </ul>
                      </div>

                      <div>
                        <div style={{ fontWeight: 600, marginBottom: '6px' }}>
                          Fare &amp; Payment Attempts
                        </div>
                        <div style={{ color: 'var(--color-text-secondary)', marginBottom: '6px' }}>
                          Distance: {b.distanceKm} km · Base+Distance:{' '}
                          {formatCurrency(
                            Number(b.fareBreakdown.baseFare) + Number(b.fareBreakdown.distanceCharge)
                          )}/pax · Total:{' '}
                          <strong>{formatCurrency(b.fareBreakdown.totalAmount)}</strong>
                        </div>
                        {b.paymentAttempts.length === 0 ? (
                          <div style={{ color: 'var(--color-text-muted)' }}>No payment attempts recorded yet.</div>
                        ) : (
                          <ul style={{ margin: 0, paddingLeft: '16px', display: 'flex', flexDirection: 'column', gap: '3px' }}>
                            {b.paymentAttempts.map((pa) => (
                              <li key={pa.id}>
                                <span style={{ fontFamily: 'var(--font-mono)' }}>{pa.providerReference}</span> ·{' '}
                                {pa.paymentMethod} · {pa.status} · {formatCurrency(pa.amount)}
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
};
