import React from 'react';
import type {
  BookingDetail,
  FareBreakdown,
  PassengerDraft,
  SegmentSeatItem,
  TrainSearchResultItem,
} from '../../types/railway';
import { Button } from '../../components/ui/Button';
import { HoldCountdown } from './HoldCountdown';
import { formatCurrency } from '../../lib/formatters';

interface BookingSummaryPanelProps {
  selectedTrain: TrainSearchResultItem | null;
  selectedClassCode: string | null;
  fare: FareBreakdown | null;
  passengers: PassengerDraft[];
  assignmentMode: 'AUTO' | 'MANUAL';
  selectedSeats: SegmentSeatItem[];
  activeBooking: BookingDetail | null;
  isHolding: boolean;
  isConfirming: boolean;
  isCancelling: boolean;
  isSignedIn: boolean;
  paymentMethod: string;
  onPaymentMethodChange: (method: string) => void;
  paymentOutcome: 'SUCCESS' | 'FAILURE';
  onPaymentOutcomeChange: (outcome: 'SUCCESS' | 'FAILURE') => void;
  onPlaceHold: () => void;
  onConfirmHold: () => void;
  onReleaseHold: () => void;
  onHoldExpire: () => void;
  onPromptSignIn: () => void;
}

export const BookingSummaryPanel: React.FC<BookingSummaryPanelProps> = ({
  selectedTrain,
  selectedClassCode,
  fare,
  passengers,
  assignmentMode,
  selectedSeats,
  activeBooking,
  isHolding,
  isConfirming,
  isCancelling,
  isSignedIn,
  paymentMethod,
  onPaymentMethodChange,
  paymentOutcome,
  onPaymentOutcomeChange,
  onPlaceHold,
  onConfirmHold,
  onReleaseHold,
  onHoldExpire,
  onPromptSignIn,
}) => {
  const isHeld = activeBooking?.bookingStatus === 'HELD';
  const passengersValid = passengers.every((p) => p.fullName.trim().length >= 2 && p.age >= 1);
  const manualSeatsReady =
    assignmentMode === 'AUTO' || selectedSeats.length === passengers.length;

  return (
    <div
      className="surface-card"
      style={{
        padding: 'var(--space-5)',
        position: 'sticky',
        top: 'calc(56px + var(--space-6))',
        display: 'flex',
        flexDirection: 'column',
        gap: 'var(--space-4)',
      }}
    >
      <div style={{ borderBottom: '1px solid var(--color-border-muted)', paddingBottom: 'var(--space-3)' }}>
        <h3 style={{ fontSize: 'var(--text-lg)' }}>Fare & booking summary</h3>
      </div>

      {isHeld && activeBooking?.holdExpiresAt && (
        <HoldCountdown
          expiresAt={activeBooking.holdExpiresAt}
          seatNumber={activeBooking.passengers.map((p) => `${p.coachCode}-${p.seatNumber}`).join(', ')}
          onExpire={onHoldExpire}
        />
      )}

      {/* Journey Summary */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-2)', fontSize: 'var(--text-sm)' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between' }}>
          <span style={{ color: 'var(--color-text-secondary)' }}>Train</span>
          <span className="font-mono" style={{ fontWeight: 'var(--weight-medium)' }}>
            {selectedTrain ? `${selectedTrain.trainNumber} · ${selectedTrain.trainName}` : '—'}
          </span>
        </div>

        <div style={{ display: 'flex', justifyContent: 'space-between' }}>
          <span style={{ color: 'var(--color-text-secondary)' }}>Segment</span>
          <span className="font-mono" style={{ fontWeight: 'var(--weight-semibold)' }}>
            {selectedTrain
              ? `${selectedTrain.fromStationCode} → ${selectedTrain.toStationCode} (${selectedTrain.distanceKm} km)`
              : '—'}
          </span>
        </div>

        <div style={{ display: 'flex', justifyContent: 'space-between' }}>
          <span style={{ color: 'var(--color-text-secondary)' }}>Class & passengers</span>
          <span className="font-mono">
            {selectedClassCode || '—'} · {passengers.length} pax
          </span>
        </div>

        {activeBooking && (
          <div style={{ display: 'flex', justifyContent: 'space-between' }}>
            <span style={{ color: 'var(--color-text-secondary)' }}>PNR</span>
            <span className="font-mono" style={{ fontWeight: 'var(--weight-semibold)', color: 'var(--color-accent-primary)' }}>
              {activeBooking.pnr}
            </span>
          </div>
        )}
      </div>

      {/* Seat Assignments Preview */}
      <div
        style={{
          padding: 'var(--space-3)',
          backgroundColor: 'var(--color-bg-base)',
          borderRadius: 'var(--radius-lg)',
          border: '1px solid var(--color-border-default)',
          fontSize: 'var(--text-xs)',
        }}
      >
        <div style={{ fontWeight: 'var(--weight-semibold)', color: 'var(--color-text-secondary)', marginBottom: '6px' }}>
          {isHeld ? 'Held Seat Allocations' : assignmentMode === 'AUTO' ? 'Allocation Mode: Automatic Best Fit' : `Selected Seats (${selectedSeats.length}/${passengers.length})`}
        </div>
        {isHeld && activeBooking ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
            {activeBooking.passengers.map((p) => (
              <div key={p.passengerId} style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span>{p.passengerName}</span>
                <span className="font-mono" style={{ fontWeight: 'var(--weight-semibold)' }}>
                  {p.coachCode}-{p.seatNumber} ({p.berthType})
                </span>
              </div>
            ))}
          </div>
        ) : assignmentMode === 'MANUAL' ? (
          selectedSeats.length > 0 ? (
            <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
              {selectedSeats.map((s) => (
                <span
                  key={s.runSeatId}
                  className="font-mono"
                  style={{
                    padding: '2px 8px',
                    backgroundColor: 'var(--color-accent-primary-subtle)',
                    color: 'var(--color-accent-primary)',
                    borderRadius: 'var(--radius-md)',
                    fontWeight: 'var(--weight-semibold)',
                  }}
                >
                  {s.coachCode}-{s.seatNumber} ({s.berthType})
                </span>
              ))}
            </div>
          ) : (
            <span style={{ color: 'var(--color-text-secondary)' }}>
              Click {passengers.length} green seat(s) on the coach layout.
            </span>
          )
        ) : (
          <span style={{ color: 'var(--color-text-secondary)' }}>
            Backend assigns optimal seats matching passenger berth preferences atomically.
          </span>
        )}
      </div>

      {/* Fare Breakdown */}
      {fare && (
        <div
          style={{
            borderTop: '1px solid var(--color-border-muted)',
            paddingTop: 'var(--space-3)',
            display: 'flex',
            flexDirection: 'column',
            gap: '6px',
            fontSize: 'var(--text-xs)',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between' }}>
            <span style={{ color: 'var(--color-text-secondary)' }}>Base fare ({fare.classCode})</span>
            <span className="font-mono">{formatCurrency(fare.baseFare)}</span>
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between' }}>
            <span style={{ color: 'var(--color-text-secondary)' }}>
              Distance ({fare.distanceKm} km × ₹{Number(fare.farePerKm).toFixed(2)})
            </span>
            <span className="font-mono">{formatCurrency(fare.distanceCharge)}</span>
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between' }}>
            <span style={{ color: 'var(--color-text-secondary)' }}>Reservation + Service charge</span>
            <span className="font-mono">{formatCurrency(Number(fare.reservationCharge) + Number(fare.serviceCharge))}</span>
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between' }}>
            <span style={{ color: 'var(--color-text-secondary)' }}>Per passenger × {fare.passengerCount}</span>
            <span className="font-mono">{formatCurrency(fare.perPassengerFare)} × {fare.passengerCount}</span>
          </div>
          <div
            style={{
              borderTop: '1px solid var(--color-border-default)',
              paddingTop: 'var(--space-2)',
              marginTop: 'var(--space-1)',
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'baseline',
            }}
          >
            <span style={{ fontWeight: 'var(--weight-semibold)', fontSize: 'var(--text-sm)' }}>Total payable</span>
            <span className="font-mono" style={{ fontSize: 'var(--text-xl)', fontWeight: 'var(--weight-bold)' }}>
              {formatCurrency(fare.totalAmount)}
            </span>
          </div>
        </div>
      )}

      {/* Actions */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-2)' }}>
        {!isSignedIn ? (
          <Button type="button" variant="primary" size="lg" onClick={onPromptSignIn} style={{ width: '100%' }}>
            Sign in to hold seats
          </Button>
        ) : !isHeld ? (
          <Button
            type="button"
            variant="primary"
            size="lg"
            isLoading={isHolding}
            disabled={!selectedTrain || !selectedClassCode || !passengersValid || !manualSeatsReady}
            onClick={onPlaceHold}
            style={{ width: '100%' }}
          >
            Place 10m hold
          </Button>
        ) : (
          <>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 'var(--space-2)' }}>
              <div>
                <label htmlFor="booking-payment-method">Method</label>
                <select
                  id="booking-payment-method"
                  value={paymentMethod}
                  onChange={(e) => onPaymentMethodChange(e.target.value)}
                >
                  <option value="UPI">UPI</option>
                  <option value="SIMULATED_CARD">Card</option>
                </select>
              </div>
              <div>
                <label htmlFor="booking-payment-outcome">Simulated result</label>
                <select
                  id="booking-payment-outcome"
                  value={paymentOutcome}
                  onChange={(e) => onPaymentOutcomeChange(e.target.value as 'SUCCESS' | 'FAILURE')}
                >
                  <option value="SUCCESS">Approve (SUCCESS)</option>
                  <option value="FAILURE">Decline (FAILURE)</option>
                </select>
              </div>
            </div>

            <Button
              type="button"
              variant={paymentOutcome === 'FAILURE' ? 'danger' : 'secondary'}
              size="lg"
              isLoading={isConfirming}
              onClick={onConfirmHold}
              style={{ width: '100%' }}
            >
              {paymentOutcome === 'FAILURE' ? 'Simulate failed payment' : 'Confirm & pay'}
            </Button>

            <Button
              type="button"
              variant="ghost"
              size="md"
              isLoading={isCancelling}
              onClick={onReleaseHold}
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
