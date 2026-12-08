import React from 'react';
import type { Reservation } from '../../types';
import { formatCurrency, formatDate } from '../../lib/formatters';
import { formatSeatPosition } from '../../lib/seatClassification';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';

interface BookingConfirmationProps {
  reservation: Reservation;
  onBookAnother: () => void;
  onViewReservations?: () => void;
}

export const BookingConfirmation: React.FC<BookingConfirmationProps> = ({
  reservation,
  onBookAnother,
  onViewReservations,
}) => {
  const berthLabel = formatSeatPosition(reservation.seatPosition);

  return (
    <div
      style={{
        maxWidth: '640px',
        margin: '0 auto',
      }}
    >
      <div
        className="surface-card"
        style={{
          padding: 'var(--space-8)',
          boxShadow: 'var(--shadow-md)',
        }}
      >
        {/* Header confirmation icon & badge */}
        <div style={{ textAlign: 'center', marginBottom: 'var(--space-6)' }}>
          <div
            style={{
              width: '48px',
              height: '48px',
              borderRadius: 'var(--radius-full)',
              backgroundColor: 'var(--color-status-confirmed-bg)',
              color: 'var(--color-status-confirmed-fg)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontSize: '22px',
              margin: '0 auto var(--space-3)',
              border: '2px solid var(--color-status-confirmed-border)',
            }}
          >
            ✓
          </div>
          <h2 style={{ fontSize: 'var(--text-2xl)', marginBottom: 'var(--space-1)' }}>
            Reservation confirmed
          </h2>
          <p style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>
            Your seat allocation is confirmed.
          </p>
        </div>

        {/* Reservation ID Block */}
        <div
          style={{
            backgroundColor: 'var(--color-bg-subtle)',
            border: '1px solid var(--color-border-default)',
            borderRadius: 'var(--radius-lg)',
            padding: 'var(--space-4) var(--space-5)',
            textAlign: 'center',
            marginBottom: 'var(--space-6)',
          }}
        >
          <div
            style={{
              fontSize: 'var(--text-xs)',
              fontWeight: 'var(--weight-semibold)',
              color: 'var(--color-text-secondary)',
              textTransform: 'uppercase',
              letterSpacing: '0.05em',
              marginBottom: 'var(--space-1)',
            }}
          >
            Reservation Reference
          </div>
          <div
            className="font-mono"
            style={{
              fontSize: 'var(--text-2xl)',
              fontWeight: 'var(--weight-bold)',
              color: 'var(--color-text-primary)',
              letterSpacing: '-0.02em',
            }}
          >
            {reservation.reservationId}
          </div>
          <div style={{ marginTop: 'var(--space-2)' }}>
            <Badge variant="confirmed">Reservation Status: CONFIRMED</Badge>
          </div>
          <div style={{ marginTop: 'var(--space-2)', fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
            {import.meta.env.VITE_USE_MOCK_DATA !== 'false' ? 'Demo reservation stored in this browser session.' : 'Reservation stored in the project database.'}
          </div>
        </div>

        {/* Journey & Seat Breakdown */}
        <div
          style={{
            display: 'flex',
            flexDirection: 'column',
            gap: 'var(--space-3)',
            borderTop: '1px solid var(--color-border-default)',
            paddingTop: 'var(--space-5)',
            marginBottom: 'var(--space-6)',
            fontSize: 'var(--text-sm)',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between' }}>
            <span style={{ color: 'var(--color-text-secondary)' }}>Passenger</span>
            <span style={{ fontWeight: 'var(--weight-semibold)', color: 'var(--color-text-primary)' }}>
              {reservation.passenger.fullName}
            </span>
          </div>

          <div style={{ display: 'flex', justifyContent: 'space-between' }}>
            <span style={{ color: 'var(--color-text-secondary)' }}>Journey route</span>
            <span style={{ fontWeight: 'var(--weight-medium)', color: 'var(--color-text-primary)' }}>
              {reservation.trip.origin.city} ({reservation.trip.origin.code}) → {reservation.trip.destination.city} ({reservation.trip.destination.code})
            </span>
          </div>

          <div style={{ display: 'flex', justifyContent: 'space-between' }}>
            <span style={{ color: 'var(--color-text-secondary)' }}>Train &amp; Service</span>
            <span className="font-mono" style={{ color: 'var(--color-text-primary)' }}>
              {reservation.trip.tripNumber} — {reservation.trip.name}
            </span>
          </div>

          <div style={{ display: 'flex', justifyContent: 'space-between' }}>
            <span style={{ color: 'var(--color-text-secondary)' }}>Departure date</span>
            <span style={{ color: 'var(--color-text-primary)' }}>
              {formatDate(reservation.trip.departureDate)} at {reservation.trip.departureTime}
            </span>
          </div>

          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span style={{ color: 'var(--color-text-secondary)' }}>Seat allocated</span>
            <span
              className="font-mono"
              style={{
                fontWeight: 'var(--weight-bold)',
                color: 'var(--color-accent-primary)',
                backgroundColor: 'var(--color-accent-primary-subtle)',
                padding: '2px 8px',
                borderRadius: 'var(--radius-md)',
              }}
            >
              Coach {reservation.coachCode} &nbsp;·&nbsp; Seat {reservation.seatNumber} — {berthLabel}
            </span>
          </div>

          <div style={{ display: 'flex', justifyContent: 'space-between' }}>
            <span style={{ color: 'var(--color-text-secondary)' }}>Confirmation timestamp</span>
            <span className="font-mono" style={{ color: 'var(--color-text-secondary)', fontSize: '0.8125rem' }}>
              {reservation.confirmedAt ? new Date(reservation.confirmedAt).toLocaleString() : 'Just now'}
            </span>
          </div>

          {/* Pricing Verification Breakdown */}
          <div style={{ borderTop: '1px solid var(--color-border-muted)', paddingTop: 'var(--space-3)', display: 'flex', flexDirection: 'column', gap: 'var(--space-1)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 'var(--text-xs)' }}>
              <span style={{ color: 'var(--color-text-secondary)' }}>Base journey fare</span>
              <span style={{ color: 'var(--color-text-primary)' }}>
                {formatCurrency(reservation.fareBreakdown.baseFare, reservation.trip.currency)}
              </span>
            </div>
            {reservation.fareBreakdown.berthModifier > 0 && (
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 'var(--text-xs)' }}>
                <span style={{ color: 'var(--color-text-secondary)' }}>Berth preference ({berthLabel})</span>
                <span style={{ color: 'var(--color-text-primary)' }}>
                  +{formatCurrency(reservation.fareBreakdown.berthModifier, reservation.trip.currency)}
                </span>
              </div>
            )}
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 'var(--text-xs)' }}>
              <span style={{ color: 'var(--color-text-secondary)' }}>Reservation fee</span>
              <span style={{ color: 'var(--color-text-primary)' }}>
                {formatCurrency(reservation.fareBreakdown.reservationFee, reservation.trip.currency)}
              </span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 'var(--text-xs)' }}>
              <span style={{ color: 'var(--color-text-secondary)' }}>Service charge</span>
              <span style={{ color: 'var(--color-text-primary)' }}>
                {formatCurrency(reservation.fareBreakdown.serviceFee, reservation.trip.currency)}
              </span>
            </div>
          </div>

          <div style={{ display: 'flex', justifyContent: 'space-between', borderTop: '1px solid var(--color-border-default)', paddingTop: 'var(--space-3)' }}>
            <span style={{ fontWeight: 'var(--weight-semibold)', color: 'var(--color-text-primary)' }}>Payment total</span>
            <span style={{ fontSize: 'var(--text-lg)', fontWeight: 'var(--weight-bold)', color: 'var(--color-status-confirmed-fg)' }}>
              {formatCurrency(reservation.fareBreakdown.total, reservation.trip.currency)} (Simulated gateway)
            </span>
          </div>
        </div>

        {/* Actions */}
        <div style={{ display: 'flex', gap: 'var(--space-3)', flexWrap: 'wrap' }}>
          <Button
            variant="primary"
            onClick={onBookAnother}
            style={{ flex: 1 }}
          >
            Book another journey
          </Button>
          {onViewReservations && (
            <Button
              variant="secondary"
              onClick={onViewReservations}
              style={{ flex: 1 }}
            >
              View in My reservations
            </Button>
          )}
          <Button
            variant="ghost"
            onClick={() => window.print()}
          >
            Print receipt
          </Button>
        </div>
      </div>
    </div>
  );
};
