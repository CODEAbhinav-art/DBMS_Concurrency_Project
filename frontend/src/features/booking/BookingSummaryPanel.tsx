import React from 'react';
import type { Trip, Seat, ReservationHoldResponse } from '../../types';
import { formatCurrency, formatSeatBerth } from '../../lib/formatters';
import { calculatePricing } from '../../lib/pricing';
import { Button } from '../../components/ui/Button';
import { HoldCountdown } from './HoldCountdown';

interface BookingSummaryPanelProps {
  trip: Trip;
  passengerName?: string | null;
  coachCode: string;
  coachClass?: string;
  selectedSeat: Seat | null;
  activeHold: ReservationHoldResponse | null;
  isLoading?: boolean;
  paymentMethod?: string;
  onPaymentMethodChange?: (method: string) => void;
  paymentOutcome?: 'SUCCESS' | 'FAILURE';
  onPaymentOutcomeChange?: (outcome: 'SUCCESS' | 'FAILURE') => void;
  onPlaceHold: () => void;
  onConfirmBooking: () => void;
  onCancelHold: () => void;
  onHoldExpired: () => void;
}

export const BookingSummaryPanel: React.FC<BookingSummaryPanelProps> = ({
  trip,
  passengerName,
  coachCode,
  coachClass,
  selectedSeat,
  activeHold,
  isLoading,
  paymentMethod = 'SIMULATED_CARD',
  onPaymentMethodChange,
  paymentOutcome = 'SUCCESS',
  onPaymentOutcomeChange,
  onPlaceHold,
  onConfirmBooking,
  onCancelHold,
  onHoldExpired,
}) => {
  // Single source of truth pricing calculation: use active hold or selected seat
  const effectiveModifier = selectedSeat
    ? selectedSeat.priceModifier
    : activeHold
      ? Math.max(0, activeHold.totalFare - trip.baseFare - 150)
      : 0;
  const pricing = calculatePricing(trip.baseFare, effectiveModifier);

  const effectiveSeatNumber = selectedSeat?.seatNumber || activeHold?.seatNumber || null;
  const berth = effectiveSeatNumber ? formatSeatBerth(effectiveSeatNumber) : null;

  return (
    <div
      className="surface-card"
      style={{
        position: 'sticky',
        top: 'calc(56px + var(--space-6))',
        display: 'flex',
        flexDirection: 'column',
      }}
    >
      {/* Header */}
      <div
        style={{
          padding: 'var(--space-4) var(--space-5)',
          borderBottom: '1px solid var(--color-border-default)',
        }}
      >
        <h3 style={{ fontSize: 'var(--text-base)', fontWeight: 'var(--weight-semibold)', color: 'var(--color-text-primary)' }}>
          Booking summary
        </h3>
      </div>

      {/* Active hold countdown if present */}
      {activeHold && (
        <div style={{ padding: '0 var(--space-5)' }}>
          <HoldCountdown
            expiresAt={activeHold.holdExpiresAt}
            seatNumber={activeHold.seatNumber}
            onExpire={onHoldExpired}
          />
        </div>
      )}

      {/* Journey overview */}
      <div
        style={{
          padding: 'var(--space-4) var(--space-5)',
          borderBottom: '1px solid var(--color-border-default)',
          display: 'flex',
          flexDirection: 'column',
          gap: 'var(--space-2)',
          fontSize: 'var(--text-sm)',
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between' }}>
          <span style={{ color: 'var(--color-text-secondary)' }}>Route</span>
          <span style={{ fontWeight: 'var(--weight-medium)', color: 'var(--color-text-primary)' }}>
            {trip.origin.city} ({trip.origin.code}) → {trip.destination.city} ({trip.destination.code})
          </span>
        </div>

        <div style={{ display: 'flex', justifyContent: 'space-between' }}>
          <span style={{ color: 'var(--color-text-secondary)' }}>Train</span>
          <span className="font-mono" style={{ color: 'var(--color-text-primary)', fontSize: '0.8125rem' }}>
            {trip.tripNumber} ({trip.name})
          </span>
        </div>

        <div style={{ display: 'flex', justifyContent: 'space-between' }}>
          <span style={{ color: 'var(--color-text-secondary)' }}>Passenger</span>
          <span style={{ fontWeight: 'var(--weight-medium)', color: passengerName || activeHold ? 'var(--color-text-primary)' : 'var(--color-text-disabled)' }}>
            {activeHold ? activeHold.passenger.fullName : passengerName || 'Not signed in'}
          </span>
        </div>
      </div>

      {/* Seat Allocation Details */}
      <div
        style={{
          padding: 'var(--space-4) var(--space-5)',
          borderBottom: '1px solid var(--color-border-default)',
          display: 'flex',
          flexDirection: 'column',
          gap: 'var(--space-2)',
          fontSize: 'var(--text-sm)',
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <span style={{ color: 'var(--color-text-secondary)' }}>Coach</span>
          <span className="font-mono" style={{ fontWeight: 'var(--weight-semibold)', color: 'var(--color-text-primary)' }}>
            {activeHold ? activeHold.coachCode : coachCode} ({coachClass || trip.travelClass})
          </span>
        </div>

        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <span style={{ color: 'var(--color-text-secondary)' }}>Seat selection</span>
          {effectiveSeatNumber ? (
            <span
              className="font-mono"
              style={{
                fontSize: 'var(--text-xs)',
                fontWeight: 'var(--weight-semibold)',
                backgroundColor: 'var(--color-accent-primary-subtle)',
                color: 'var(--color-accent-primary)',
                border: '1px solid rgba(53, 106, 230, 0.25)',
                padding: '2px var(--space-2)',
                borderRadius: 'var(--radius-md)',
              }}
            >
              {effectiveSeatNumber} — {berth}
            </span>
          ) : (
            <span style={{ color: 'var(--color-text-disabled)', fontStyle: 'italic', fontSize: 'var(--text-xs)' }}>
              None selected
            </span>
          )}
        </div>
      </div>

      {/* Fare Breakdown */}
      <div
        style={{
          padding: 'var(--space-4) var(--space-5)',
          borderBottom: '1px solid var(--color-border-default)',
          display: 'flex',
          flexDirection: 'column',
          gap: 'var(--space-2)',
          fontSize: 'var(--text-sm)',
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between' }}>
          <span style={{ color: 'var(--color-text-secondary)' }}>Base journey fare</span>
          <span style={{ color: 'var(--color-text-primary)' }}>
            {effectiveSeatNumber ? formatCurrency(pricing.baseFare, trip.currency) : '—'}
          </span>
        </div>

        {effectiveSeatNumber && pricing.berthModifier > 0 && (
          <div style={{ display: 'flex', justifyContent: 'space-between' }}>
            <span style={{ color: 'var(--color-text-secondary)' }}>Berth preference ({berth})</span>
            <span style={{ color: 'var(--color-text-primary)' }}>
              +{formatCurrency(pricing.berthModifier, trip.currency)}
            </span>
          </div>
        )}

        <div style={{ display: 'flex', justifyContent: 'space-between' }}>
          <span style={{ color: 'var(--color-text-secondary)' }}>Reservation fee</span>
          <span style={{ color: 'var(--color-text-primary)' }}>
            {effectiveSeatNumber ? formatCurrency(pricing.reservationFee, trip.currency) : '—'}
          </span>
        </div>

        <div style={{ display: 'flex', justifyContent: 'space-between' }}>
          <span style={{ color: 'var(--color-text-secondary)' }}>Service charge</span>
          <span style={{ color: 'var(--color-text-primary)' }}>
            {effectiveSeatNumber ? formatCurrency(pricing.serviceFee, trip.currency) : '—'}
          </span>
        </div>

        {/* Total */}
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            paddingTop: 'var(--space-3)',
            marginTop: 'var(--space-2)',
            borderTop: '1px solid var(--color-border-default)',
          }}
        >
          <span style={{ fontWeight: 'var(--weight-semibold)', color: 'var(--color-text-primary)' }}>
            Total amount
          </span>
          <span
            style={{
              fontSize: 'var(--text-xl)',
              fontWeight: 'var(--weight-bold)',
              color: 'var(--color-text-primary)',
              letterSpacing: '-0.02em',
            }}
          >
            {effectiveSeatNumber ? formatCurrency(pricing.totalFare, trip.currency) : '₹ 0'}
          </span>
        </div>
      </div>

      {/* Action Buttons */}
      <div style={{ padding: 'var(--space-5)', display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
        {!activeHold ? (
          <Button
            variant="primary"
            disabled={!selectedSeat}
            isLoading={isLoading}
            onClick={onPlaceHold}
            style={{ width: '100%' }}
          >
            {!selectedSeat
              ? 'Select a seat to continue'
              : !passengerName
                ? `Sign in to hold ${selectedSeat.seatNumber} (${formatCurrency(pricing.totalFare, trip.currency)}) →`
                : `Place 10m hold on ${selectedSeat.seatNumber} (${formatCurrency(pricing.totalFare, trip.currency)}) →`}
          </Button>
        ) : (
          <>
            <div
              style={{
                display: 'flex',
                flexDirection: 'column',
                gap: 'var(--space-2)',
                padding: 'var(--space-3)',
                backgroundColor: 'var(--color-bg-subtle)',
                border: '1px solid var(--color-border-default)',
                borderRadius: 'var(--radius-md)',
              }}
            >
              <label
                htmlFor="payment-method-select"
                style={{ fontSize: 'var(--text-xs)', fontWeight: 'var(--weight-medium)', color: 'var(--color-text-secondary)' }}
              >
                Payment simulator method &amp; outcome
              </label>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 'var(--space-2)' }}>
                <select
                  id="payment-method-select"
                  value={paymentMethod}
                  onChange={(e) => onPaymentMethodChange?.(e.target.value)}
                  style={{ fontSize: 'var(--text-xs)' }}
                >
                  <option value="SIMULATED_CARD">Card (Test)</option>
                  <option value="SIMULATED_UPI">UPI (Test)</option>
                </select>
                <select
                  id="payment-outcome-select"
                  aria-label="Simulated payment outcome"
                  value={paymentOutcome}
                  onChange={(e) => onPaymentOutcomeChange?.(e.target.value as 'SUCCESS' | 'FAILURE')}
                  style={{ fontSize: 'var(--text-xs)' }}
                >
                  <option value="SUCCESS">Succeed</option>
                  <option value="FAILURE">Fail (HTTP 402)</option>
                </select>
              </div>
            </div>

            <Button
              variant="primary"
              isLoading={isLoading}
              onClick={onConfirmBooking}
              style={{
                width: '100%',
                backgroundColor: paymentOutcome === 'FAILURE' ? 'var(--color-status-held-fg)' : 'var(--color-accent-secondary)',
              }}
            >
              {paymentOutcome === 'FAILURE'
                ? `Simulate failed payment (${formatCurrency(pricing.totalFare, trip.currency)})`
                : `Confirm & pay ${formatCurrency(pricing.totalFare, trip.currency)} →`}
            </Button>
            <Button
              variant="danger"
              size="sm"
              onClick={onCancelHold}
              style={{ width: '100%' }}
            >
              Release hold
            </Button>
          </>
        )}
      </div>
    </div>
  );
};
