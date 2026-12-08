import React, { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { queryKeys } from '../../api/queryKeys';
import { fetchTrips, fetchCoachesByTrip, fetchSeatsByCoach, type TripSearchParams } from '../../api/trips';
import {
  createReservationHold,
  confirmReservation,
  cancelReservationHold,
  fetchReservationById,
} from '../../api/reservations';
import { useAuth } from '../../context/AuthContext';
import { getStoredAuthToken } from '../../api/client';
import type { Trip, Coach, Seat, Reservation, ReservationHoldResponse } from '../../types';
import { TripSearchForm } from './TripSearchForm';
import { TripCard } from './TripCard';
import { CoachSelector } from './CoachSelector';
import { SeatLegend } from './SeatLegend';
import { SeatGrid } from './SeatGrid';
import { BookingSummaryPanel } from './BookingSummaryPanel';
import { BookingConfirmation } from './BookingConfirmation';
import { ErrorMessage } from '../../components/ui/ErrorMessage';
import { Skeleton } from '../../components/ui/Skeleton';
import { Button } from '../../components/ui/Button';

const ACTIVE_HOLD_STORAGE_KEY = 'seatlock_active_hold_ref';
const USE_MOCKS = import.meta.env.VITE_USE_MOCK_DATA !== 'false';

function getStoredHoldKey(tripId: string, seatId: string): string {
  const storageKey = `seatlock_hold_idemp_${tripId}_${seatId}`;
  try {
    const existing = window.sessionStorage.getItem(storageKey);
    if (existing) return existing;
    const created = crypto.randomUUID();
    window.sessionStorage.setItem(storageKey, created);
    return created;
  } catch {
    return crypto.randomUUID();
  }
}

function clearStoredHoldKey(tripId: string, seatId: string): void {
  try {
    window.sessionStorage.removeItem(`seatlock_hold_idemp_${tripId}_${seatId}`);
  } catch {
    // Ignore storage access errors
  }
}

interface BookingPageProps {
  onNavigateToReservations?: () => void;
}

export const BookingPage: React.FC<BookingPageProps> = ({
  onNavigateToReservations,
}) => {
  const queryClient = useQueryClient();
  const { user, openAuthModal } = useAuth();

  // Search filter state
  const [searchParams, setSearchParams] = useState<TripSearchParams>({
    origin: 'NDLS',
    destination: 'MMCT',
    date: '2026-11-10',
    travelClass: '2A',
  });

  // Selected trip & coach
  const [selectedTrip, setSelectedTrip] = useState<Trip | null>(null);
  const [selectedCoach, setSelectedCoach] = useState<Coach | null>(null);

  // Selected seat & active reservation hold
  const [selectedSeat, setSelectedSeat] = useState<Seat | null>(null);
  const [activeHold, setActiveHold] = useState<ReservationHoldResponse | null>(null);
  const [confirmedReservation, setConfirmedReservation] = useState<Reservation | null>(null);

  // Payment simulator options
  const [paymentMethod, setPaymentMethod] = useState<string>('SIMULATED_CARD');
  const [paymentOutcome, setPaymentOutcome] = useState<'SUCCESS' | 'FAILURE'>('SUCCESS');

  // Action error message
  const [actionError, setActionError] = useState<string | null>(null);
  const holdKey = React.useRef<{ seatId: string; key: string } | null>(null);
  const restoredHoldChecked = React.useRef<boolean>(false);

  // Clear active hold UI if user signs out
  React.useEffect(() => {
    if (!user) {
      setActiveHold(null);
      setConfirmedReservation(null);
      restoredHoldChecked.current = false;
    }
  }, [user]);

  // Restore any active hold across browser refresh when running against live PostgreSQL and signed in
  React.useEffect(() => {
    if (USE_MOCKS || restoredHoldChecked.current) return;
    if (!getStoredAuthToken() || !user) return;
    restoredHoldChecked.current = true;

    let savedRef: string | null = null;
    try {
      savedRef = window.localStorage.getItem(ACTIVE_HOLD_STORAGE_KEY);
    } catch {
      return;
    }
    if (!savedRef) return;

    fetchReservationById(savedRef)
      .then((res) => {
        const expMs = res.heldExpiresAt ? new Date(res.heldExpiresAt).getTime() : 0;
        if (res.status === 'HELD' && expMs > Date.now()) {
          setSelectedTrip(res.trip);
          setActiveHold({
            reservationId: res.reservationId,
            tripId: res.trip.id,
            seatId: '',
            seatNumber: res.seatNumber,
            coachCode: res.coachCode,
            seatPosition: res.seatPosition,
            passenger: res.passenger,
            status: 'HELD',
            holdExpiresAt: res.heldExpiresAt!,
            totalFare: res.fareBreakdown.total,
            currency: res.trip.currency,
          });
        } else {
          try {
            window.localStorage.removeItem(ACTIVE_HOLD_STORAGE_KEY);
          } catch {
            // Ignore
          }
          if (res.status === 'EXPIRED' || (res.status === 'HELD' && expMs <= Date.now())) {
            setActionError(`Your previous hold (${res.reservationId}) expired and is no longer active.`);
          }
        }
      })
      .catch(() => {
        try {
          window.localStorage.removeItem(ACTIVE_HOLD_STORAGE_KEY);
        } catch {
          // Ignore
        }
      });
  }, [user]);

  // 1. Fetch available trips
  const {
    data: trips = [],
    isLoading: isTripsLoading,
    isError: isTripsError,
    error: tripsError,
    refetch: refetchTrips,
  } = useQuery({
    queryKey: queryKeys.trips.list(searchParams),
    queryFn: () => fetchTrips(searchParams),
  });

  // Auto-select first trip when loaded if current selection is not in the list
  React.useEffect(() => {
    if (trips.length > 0) {
      if (!selectedTrip || !trips.some((t) => t.id === selectedTrip.id)) {
        if (!activeHold) {
          setSelectedTrip(trips[0]);
          setSelectedCoach(null);
          setSelectedSeat(null);
        }
      }
    } else if (!activeHold) {
      setSelectedTrip(null);
      setSelectedCoach(null);
      setSelectedSeat(null);
    }
  }, [trips, selectedTrip, activeHold]);

  // 2. Fetch coaches for selected trip
  const {
    data: coaches = [],
    isLoading: isCoachesLoading,
  } = useQuery({
    queryKey: queryKeys.trips.coaches(selectedTrip?.id || ''),
    queryFn: () => (selectedTrip ? fetchCoachesByTrip(selectedTrip.id) : Promise.resolve([])),
    enabled: Boolean(selectedTrip),
  });

  // Auto-select coach matching activeHold or B2 or first coach
  React.useEffect(() => {
    if (coaches.length > 0 && !selectedCoach) {
      const target = activeHold
        ? coaches.find((c) => c.code === activeHold.coachCode)
        : coaches.find((c) => c.code === 'B2');
      setSelectedCoach(target || coaches[0]);
    }
  }, [coaches, selectedCoach, activeHold]);

  // 3. Fetch seats for the active coach
  const {
    data: seats = [],
    isLoading: isSeatsLoading,
    isError: isSeatsError,
    refetch: refetchSeats,
  } = useQuery({
    queryKey: queryKeys.trips.seats(selectedTrip?.id || '', selectedCoach?.id),
    queryFn: () => {
      if (!selectedTrip || !selectedCoach) return Promise.resolve([]);
      return fetchSeatsByCoach(selectedTrip.id, selectedCoach.id, selectedCoach.code);
    },
    enabled: Boolean(selectedTrip && selectedCoach),
  });

  // Sync selectedSeat object and seatId when activeHold is restored across browser refresh
  React.useEffect(() => {
    if (activeHold && !activeHold.seatId && seats.length > 0) {
      const match = seats.find(
        (s) => s.seatNumber === activeHold.seatNumber && s.coachCode === activeHold.coachCode
      );
      if (match) {
        setSelectedSeat(match);
        setActiveHold((prev) => (prev ? { ...prev, seatId: match.id } : null));
      }
    }
  }, [activeHold, seats]);

  const invalidateInventoryQueries = React.useCallback(() => {
    queryClient.invalidateQueries({ queryKey: queryKeys.trips.all });
    queryClient.invalidateQueries({ queryKey: ['my-reservations'] });
    if (selectedTrip) {
      queryClient.invalidateQueries({ queryKey: queryKeys.trips.coaches(selectedTrip.id) });
      queryClient.invalidateQueries({ queryKey: queryKeys.trips.seats(selectedTrip.id, selectedCoach?.id) });
    }
  }, [queryClient, selectedTrip, selectedCoach]);

  // 4. Hold Mutation
  const holdMutation = useMutation({
    mutationFn: (seat: Seat) => {
      setActionError(null);
      if (!holdKey.current || holdKey.current.seatId !== seat.id) {
        holdKey.current = {
          seatId: seat.id,
          key: getStoredHoldKey(selectedTrip!.id, seat.id),
        };
      }
      return createReservationHold(
        {
          tripId: selectedTrip!.id,
          seatId: seat.id,
          seatNumber: seat.seatNumber,
          coachCode: selectedCoach!.code,
          position: seat.position,
          priceModifier: seat.priceModifier,
          passenger: {
            fullName: user!.fullName,
            email: user!.email,
          },
        },
        holdKey.current.key
      );
    },
    onSuccess: (holdResponse, seat) => {
      clearStoredHoldKey(selectedTrip!.id, seat.id);
      holdKey.current = null;
      setActiveHold(holdResponse);
      setPaymentOutcome('SUCCESS');
      try {
        window.localStorage.setItem(ACTIVE_HOLD_STORAGE_KEY, holdResponse.reservationId);
      } catch {
        // Ignore storage write errors
      }
      invalidateInventoryQueries();
    },
    onError: (err, seat) => {
      // Clear idempotency key on definitive 409/404/400 business rejection; preserve on 5xx/network for safe retry
      const status = (err as { status?: number })?.status ?? 0;
      if (status >= 400 && status < 500) {
        clearStoredHoldKey(selectedTrip!.id, seat.id);
        holdKey.current = null;
      }
      setActionError(err instanceof Error ? err.message : 'Could not reserve hold on seat');
      invalidateInventoryQueries();
    },
  });

  // 5. Confirm Booking Mutation (with payment simulator)
  const confirmMutation = useMutation({
    mutationFn: () => {
      setActionError(null);
      if (!activeHold) throw new Error('No active hold to confirm');
      return confirmReservation(activeHold.reservationId, {
        reservationId: activeHold.reservationId,
        paymentMethod,
        paymentOutcome,
      });
    },
    onSuccess: (reservation) => {
      try {
        window.localStorage.removeItem(ACTIVE_HOLD_STORAGE_KEY);
      } catch {
        // Ignore
      }
      setConfirmedReservation(reservation);
      setActiveHold(null);
      setSelectedSeat(null);
      invalidateInventoryQueries();
    },
    onError: (err) => {
      const status = (err as { status?: number })?.status ?? 0;
      if (status === 410 || status === 404 || status === 409) {
        try {
          window.localStorage.removeItem(ACTIVE_HOLD_STORAGE_KEY);
        } catch {
          // Ignore
        }
        setActiveHold(null);
        setSelectedSeat(null);
      }
      setActionError(err instanceof Error ? err.message : 'Confirmation failed');
      invalidateInventoryQueries();
    },
  });

  // Handlers
  const handleSelectSeat = (seat: Seat) => {
    if (activeHold) return; // Prevent changing seat while hold is active without releasing
    if (seat.id !== selectedSeat?.id) holdKey.current = null;
    if (selectedSeat?.id === seat.id) {
      setSelectedSeat(null);
    } else {
      setSelectedSeat(seat);
    }
  };

  const handlePlaceHold = () => {
    if (!selectedSeat) return;
    if (!user) {
      openAuthModal('login');
      return;
    }
    holdMutation.mutate(selectedSeat);
  };

  const handleCancelHold = async () => {
    if (activeHold) {
      try {
        await cancelReservationHold(activeHold.reservationId);
      } catch (err) {
        setActionError(err instanceof Error ? err.message : 'Could not release hold');
        return;
      }
    }
    try {
      window.localStorage.removeItem(ACTIVE_HOLD_STORAGE_KEY);
    } catch {
      // Ignore
    }
    setActiveHold(null);
    setSelectedSeat(null);
    invalidateInventoryQueries();
  };

  const handleHoldExpired = () => {
    try {
      window.localStorage.removeItem(ACTIVE_HOLD_STORAGE_KEY);
    } catch {
      // Ignore
    }
    setActiveHold(null);
    setSelectedSeat(null);
    setActionError('Your 10-minute hold has expired. Inventory is released automatically or on next claim.');
    invalidateInventoryQueries();
  };

  const handleBookAnother = () => {
    setConfirmedReservation(null);
    setSelectedSeat(null);
    setActiveHold(null);
    invalidateInventoryQueries();
  };

  // If booking is confirmed, display the confirmation screen
  if (confirmedReservation) {
    return (
      <div style={{ paddingTop: 'var(--space-6)' }}>
        <BookingConfirmation
          reservation={confirmedReservation}
          onBookAnother={handleBookAnother}
          onViewReservations={onNavigateToReservations}
        />
      </div>
    );
  }

  return (
    <div>
      {/* Page Header */}
      <div style={{ marginBottom: 'var(--space-6)' }}>
        <h1 style={{ marginBottom: 'var(--space-1)' }}>Customer booking &amp; seat selection</h1>
        <p style={{ color: 'var(--color-text-secondary)', fontSize: 'var(--text-sm)' }}>
          Select journey, inspect real-time coach inventory, and acquire a concurrency-safe hold.
        </p>
      </div>

      {/* Trip Search Bar */}
      <TripSearchForm
        onSearch={(params) => {
          if (activeHold || holdMutation.isPending) {
            setActionError('Release the active hold before searching for another trip.');
            return;
          }
          setSearchParams(params);
        }}
        isLoading={isTripsLoading}
      />

      {/* Action error banner */}
      {actionError && (
        <div
          role="alert"
          style={{
            marginBottom: 'var(--space-6)',
            padding: 'var(--space-4)',
            borderRadius: 'var(--radius-lg)',
            backgroundColor: 'var(--color-status-expired-bg)',
            border: '1px solid var(--color-status-expired-border)',
            color: 'var(--color-status-expired-text)',
            fontSize: 'var(--text-sm)',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
          }}
        >
          <span>{actionError}</span>
          <Button variant="ghost" size="sm" onClick={() => setActionError(null)}>
            Dismiss
          </Button>
        </div>
      )}

      {/* Trips List View */}
      {isTripsLoading && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)', marginBottom: 'var(--space-8)' }}>
          <Skeleton height="88px" />
          <Skeleton height="88px" />
        </div>
      )}

      {isTripsError && (
        <ErrorMessage
          title="Could not retrieve trips"
          message={tripsError instanceof Error ? tripsError.message : 'Network error'}
          onRetry={() => refetchTrips()}
        />
      )}

      {!isTripsLoading && !isTripsError && trips.length === 0 && (
        <div
          className="surface-card"
          style={{
            padding: 'var(--space-6)',
            marginBottom: 'var(--space-6)',
            textAlign: 'center',
            color: 'var(--color-text-secondary)',
          }}
        >
          No scheduled departures matched your search criteria. Try date <span className="font-mono">2026-11-10</span> or All Delhi Stations (<span className="font-mono">ALL_DEL</span>).
        </div>
      )}

      {!isTripsLoading && trips.length > 0 && (
        <div style={{ marginBottom: 'var(--space-8)' }}>
          <div
            style={{
              fontSize: 'var(--text-xs)',
              fontWeight: 'var(--weight-semibold)',
              color: 'var(--color-text-secondary)',
              textTransform: 'uppercase',
              letterSpacing: '0.05em',
              marginBottom: 'var(--space-3)',
            }}
          >
            Available Departures ({trips.length})
          </div>

          {trips.map((trip) => (
            <TripCard
              key={trip.id}
              trip={trip}
              isSelected={trip.id === selectedTrip?.id}
              onSelect={async (t) => {
                if (activeHold) {
                  try {
                    await cancelReservationHold(activeHold.reservationId);
                    try {
                      window.localStorage.removeItem(ACTIVE_HOLD_STORAGE_KEY);
                    } catch {
                      // Ignore
                    }
                  } catch (err) {
                    setActionError(err instanceof Error ? err.message : 'Could not release hold');
                    return;
                  }
                }
                setSelectedTrip(t);
                setSelectedCoach(null);
                setSelectedSeat(null);
                setActiveHold(null);
              }}
            />
          ))}
        </div>
      )}

      {/* Seat Selection & Summary Grid */}
      {selectedTrip && (
        <div
          className="booking-layout-grid"
          style={{
            display: 'grid',
            gridTemplateColumns: '1fr 340px',
            gap: 'var(--space-6)',
            alignItems: 'start',
          }}
        >
          {/* Left Column: Coach Layout & Seat Grid */}
          <div className="surface-card" style={{ padding: 'var(--space-6)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 'var(--space-4)' }}>
              <div>
                <h2 style={{ fontSize: 'var(--text-lg)' }}>Coach seat inventory</h2>
                <div style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)', marginTop: '2px' }}>
                  {selectedTrip.name} &nbsp;·&nbsp; {selectedTrip.tripNumber}
                </div>
              </div>

              {selectedCoach && (
                <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-3)' }}>
                  <span className="font-mono" style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
                    Coach {selectedCoach.code}
                  </span>
                  <Button variant="ghost" size="sm" onClick={() => invalidateInventoryQueries()}>
                    Refresh seats
                  </Button>
                </div>
              )}
            </div>

            {/* Coach Tab Bar */}
            {isCoachesLoading ? (
              <Skeleton height="36px" style={{ marginBottom: 'var(--space-4)' }} />
            ) : (
              <CoachSelector
                coaches={coaches}
                selectedCoachId={selectedCoach?.id || ''}
                onSelectCoach={async (coach) => {
                  if (activeHold) {
                    if (!window.confirm('Changing coach will release your active hold. Continue?')) return;
                    try {
                      await cancelReservationHold(activeHold.reservationId);
                      try {
                        window.localStorage.removeItem(ACTIVE_HOLD_STORAGE_KEY);
                      } catch {
                        // Ignore
                      }
                    } catch (err) {
                      setActionError(err instanceof Error ? err.message : 'Could not release hold');
                      return;
                    }
                    setActiveHold(null);
                  }
                  setSelectedCoach(coach);
                  setSelectedSeat(null);
                }}
              />
            )}

            {/* Visual Legend */}
            <SeatLegend />

            {/* Interactive Seat Grid */}
            {isSeatsError ? (
              <ErrorMessage
                title="Could not load seat map"
                message="Please check your connection and retry."
                onRetry={() => refetchSeats()}
              />
            ) : selectedCoach ? (
              <SeatGrid
                coach={selectedCoach}
                seats={seats}
                selectedSeatId={selectedSeat?.id || activeHold?.seatId || null}
                onSelectSeat={handleSelectSeat}
                isLoading={isSeatsLoading}
              />
            ) : null}
          </div>

          {/* Right Column: Sticky Booking Summary */}
          <div>
            <BookingSummaryPanel
              trip={selectedTrip}
              passengerName={user?.fullName || null}
              coachCode={selectedCoach?.code || 'B2'}
              coachClass={selectedCoach?.coachClass || selectedTrip.travelClass}
              selectedSeat={selectedSeat}
              activeHold={activeHold}
              isLoading={holdMutation.isPending || confirmMutation.isPending}
              paymentMethod={paymentMethod}
              onPaymentMethodChange={setPaymentMethod}
              paymentOutcome={paymentOutcome}
              onPaymentOutcomeChange={setPaymentOutcome}
              onPlaceHold={handlePlaceHold}
              onConfirmBooking={() => confirmMutation.mutate()}
              onCancelHold={handleCancelHold}
              onHoldExpired={handleHoldExpired}
            />
          </div>
        </div>
      )}
    </div>
  );
};
