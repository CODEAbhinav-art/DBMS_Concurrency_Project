import React from 'react';
import type { Trip } from '../../types';
import { formatCurrency, formatDuration } from '../../lib/formatters';
import { calculatePricing } from '../../lib/pricing';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';

interface TripCardProps {
  trip: Trip;
  isSelected?: boolean;
  onSelect: (trip: Trip) => void;
}

export const TripCard: React.FC<TripCardProps> = ({ trip, isSelected, onSelect }) => {
  const isAvailable = trip.availableSeats > 0;
  const standardPricing = calculatePricing(trip.baseFare, 0);

  return (
    <div
      className="surface-card trip-card-grid"
      style={{
        padding: 'var(--space-5) var(--space-6)',
        marginBottom: 'var(--space-4)',
        borderColor: isSelected ? 'var(--color-accent-primary)' : 'var(--color-border-default)',
        boxShadow: isSelected ? 'var(--shadow-md)' : 'var(--shadow-sm)',
        transition: 'border-color var(--duration-fast), box-shadow var(--duration-fast)',
      }}
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
        {/* Train title, station codes & class */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-3)', flexWrap: 'wrap' }}>
          <span
            className="font-mono"
            style={{
              fontSize: 'var(--text-sm)',
              fontWeight: 'var(--weight-semibold)',
              color: 'var(--color-text-primary)',
            }}
          >
            {trip.tripNumber}
          </span>
          <span style={{ fontSize: 'var(--text-sm)', fontWeight: 'var(--weight-medium)', color: 'var(--color-text-primary)' }}>
            {trip.name}
          </span>
          <span
            style={{
              fontSize: 'var(--text-xs)',
              fontWeight: 'var(--weight-medium)',
              color: 'var(--color-accent-primary)',
              backgroundColor: 'var(--color-accent-primary-subtle)',
              padding: '2px var(--space-2)',
              borderRadius: 'var(--radius-md)',
            }}
          >
            {trip.travelClass} Class
          </span>
          <span
            className="font-mono"
            style={{
              fontSize: '11px',
              color: 'var(--color-text-secondary)',
              backgroundColor: 'var(--color-bg-subtle)',
              padding: '2px 6px',
              borderRadius: 'var(--radius-sm)',
              border: '1px solid var(--color-border-default)',
            }}
          >
            {trip.origin.code} → {trip.destination.code}
          </span>
        </div>

        {/* Schedule & Route */}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 'var(--space-6)',
            flexWrap: 'wrap',
          }}
        >
          {/* Origin Station */}
          <div>
            <div style={{ fontSize: 'var(--text-xl)', fontWeight: 'var(--weight-semibold)', color: 'var(--color-text-primary)' }}>
              {trip.departureTime}
            </div>
            <div style={{ fontSize: 'var(--text-xs)', fontWeight: 'var(--weight-medium)', color: 'var(--color-text-primary)' }}>
              {trip.origin.name} ({trip.origin.code})
            </div>
            <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
              {trip.origin.city}
            </div>
          </div>

          {/* Route Arrow & Duration */}
          <div
            style={{
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              minWidth: '120px',
            }}
          >
            <span
              className="font-mono"
              style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)', marginBottom: '2px' }}
            >
              {formatDuration(trip.durationMinutes)}
            </span>
            <div
              style={{
                width: '100%',
                height: '1px',
                backgroundColor: 'var(--color-border-strong)',
                position: 'relative',
              }}
            >
              <span
                style={{
                  position: 'absolute',
                  right: '-6px',
                  top: '-10px',
                  color: 'var(--color-text-secondary)',
                  fontSize: '14px',
                }}
              >
                →
              </span>
            </div>
          </div>

          {/* Destination Station */}
          <div>
            <div style={{ fontSize: 'var(--text-xl)', fontWeight: 'var(--weight-semibold)', color: 'var(--color-text-primary)' }}>
              {trip.arrivalTime}
            </div>
            <div style={{ fontSize: 'var(--text-xs)', fontWeight: 'var(--weight-medium)', color: 'var(--color-text-primary)' }}>
              {trip.destination.name} ({trip.destination.code})
            </div>
            <div style={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}>
              {trip.destination.city}
            </div>
          </div>
        </div>
      </div>

      {/* Right column: Availability, Fare, Action */}
      <div className="trip-card-actions">
        <Badge variant={isAvailable ? 'available' : 'expired'}>
          {isAvailable ? `${trip.availableSeats} seats open` : 'Sold out'}
        </Badge>

        <div style={{ textAlign: 'right' }}>
          <div
            style={{
              fontSize: 'var(--text-xl)',
              fontWeight: 'var(--weight-bold)',
              color: 'var(--color-text-primary)',
              letterSpacing: 'var(--tracking-tight)',
            }}
          >
            {formatCurrency(standardPricing.totalFare, trip.currency)}
          </div>
          <div style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
            Base {formatCurrency(trip.baseFare, trip.currency)} + ₹150 fees
          </div>
        </div>

        <Button
          variant={isSelected ? 'secondary' : 'primary'}
          size="sm"
          disabled={!isAvailable}
          onClick={() => onSelect(trip)}
        >
          {isSelected ? 'Selected' : 'Select seats →'}
        </Button>
      </div>
    </div>
  );
};
