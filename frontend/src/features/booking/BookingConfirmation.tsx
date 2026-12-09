import React from 'react';
import type { BookingDetail } from '../../types/railway';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { formatCurrency } from '../../lib/formatters';

interface BookingConfirmationProps {
  booking: BookingDetail;
  onStartNewBooking: () => void;
  onViewBookings: () => void;
}

export const BookingConfirmation: React.FC<BookingConfirmationProps> = ({
  booking,
  onStartNewBooking,
  onViewBookings,
}) => {
  return (
    <div style={{ maxWidth: '720px', margin: 'var(--space-6) auto' }}>
      <div className="surface-card" style={{ padding: 'var(--space-8)' }}>
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'flex-start',
            flexWrap: 'wrap',
            gap: 'var(--space-4)',
            borderBottom: '1px solid var(--color-border-muted)',
            paddingBottom: 'var(--space-5)',
            marginBottom: 'var(--space-5)',
          }}
        >
          <div>
            <Badge variant="confirmed">Booking Status: {booking.bookingStatus}</Badge>
            <h2 style={{ fontSize: 'var(--text-2xl)', marginTop: 'var(--space-2)' }}>
              E-Ticket Confirmed
            </h2>
            <p style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
              Segment allocations committed in PostgreSQL with non-overlapping interval guarantees.
            </p>
          </div>
          <div style={{ textAlign: 'right' }}>
            <div style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>PNR Number</div>
            <div className="font-mono" style={{ fontSize: 'var(--text-xl)', fontWeight: 'var(--weight-bold)', color: 'var(--color-accent-primary)' }}>
              {booking.pnr}
            </div>
          </div>
        </div>

        {/* Train & Journey Summary */}
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
            gap: 'var(--space-4)',
            padding: 'var(--space-4)',
            backgroundColor: 'var(--color-bg-base)',
            borderRadius: 'var(--radius-lg)',
            border: '1px solid var(--color-border-default)',
            marginBottom: 'var(--space-5)',
          }}
        >
          <div>
            <div style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>Train</div>
            <div className="font-mono" style={{ fontWeight: 'var(--weight-semibold)' }}>
              {booking.trainNumber} · {booking.trainName}
            </div>
          </div>
          <div>
            <div style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>Journey Segment</div>
            <div className="font-mono" style={{ fontWeight: 'var(--weight-semibold)' }}>
              {booking.fromStationCode} → {booking.toStationCode} ({booking.distanceKm} km)
            </div>
          </div>
          <div>
            <div style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>Class & Date</div>
            <div className="font-mono" style={{ fontWeight: 'var(--weight-semibold)' }}>
              {booking.classCode} ({booking.className}) · {booking.serviceDate}
            </div>
          </div>
        </div>

        {/* Passengers & Allocated Berths */}
        <h3 style={{ fontSize: 'var(--text-base)', marginBottom: 'var(--space-3)' }}>Passenger Seat Allocations</h3>
        <div style={{ overflowX: 'auto', marginBottom: 'var(--space-5)' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 'var(--text-sm)' }}>
            <thead>
              <tr style={{ borderBottom: '1px solid var(--color-border-default)', textAlign: 'left', color: 'var(--color-text-secondary)', fontSize: 'var(--text-xs)' }}>
                <th style={{ padding: '8px' }}>#</th>
                <th style={{ padding: '8px' }}>Passenger</th>
                <th style={{ padding: '8px' }}>Age / Gender</th>
                <th style={{ padding: '8px' }}>Coach / Seat</th>
                <th style={{ padding: '8px' }}>Berth</th>
              </tr>
            </thead>
            <tbody>
              {booking.passengers.map((p) => (
                <tr key={p.passengerId} style={{ borderBottom: '1px solid var(--color-border-muted)' }}>
                  <td className="font-mono" style={{ padding: '8px' }}>{p.passengerNumber}</td>
                  <td style={{ padding: '8px', fontWeight: 'var(--weight-medium)' }}>{p.passengerName}</td>
                  <td className="font-mono" style={{ padding: '8px' }}>{p.age} · {p.gender}</td>
                  <td className="font-mono" style={{ padding: '8px', fontWeight: 'var(--weight-bold)', color: 'var(--color-accent-primary)' }}>
                    {p.coachCode}-{p.seatNumber}
                  </td>
                  <td className="font-mono" style={{ padding: '8px' }}>{p.berthType}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Fare Paid & Actions */}
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            padding: 'var(--space-4)',
            backgroundColor: 'var(--color-status-confirmed-bg)',
            border: '1px solid var(--color-status-confirmed-border)',
            borderRadius: 'var(--radius-lg)',
            marginBottom: 'var(--space-5)',
          }}
        >
          <div>
            <div style={{ fontSize: 'var(--text-xs)', color: 'var(--color-status-confirmed-text)' }}>
              Total Fare Paid ({booking.passengers.length} passenger{booking.passengers.length > 1 ? 's' : ''})
            </div>
            <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
              Confirmed: {booking.confirmedAt ? new Date(booking.confirmedAt).toLocaleString('en-IN') : '—'}
            </div>
          </div>
          <div className="font-mono" style={{ fontSize: 'var(--text-2xl)', fontWeight: 'var(--weight-bold)', color: 'var(--color-status-confirmed-text)' }}>
            {formatCurrency(booking.fareBreakdown.totalAmount)}
          </div>
        </div>

        <div style={{ display: 'flex', gap: 'var(--space-3)', flexWrap: 'wrap' }}>
          <Button variant="primary" onClick={onViewBookings}>
            View in My bookings
          </Button>
          <Button variant="secondary" onClick={() => window.print()}>
            Print / Save ticket
          </Button>
          <Button variant="ghost" onClick={onStartNewBooking}>
            Book another journey
          </Button>
        </div>
      </div>
    </div>
  );
};
