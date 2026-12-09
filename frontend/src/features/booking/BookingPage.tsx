import React, { useEffect, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  cancelBooking,
  confirmBookingHold,
  createBookingHold,
  fetchBookingByPnr,
  fetchCoachClasses,
  fetchRunAvailability,
  fetchStations,
  searchTrains,
  type JourneySearchParams,
} from '../../api/railway';
import { queryKeys } from '../../api/queryKeys';
import { getStoredAuthToken } from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import type {
  BookingDetail,
  PassengerDraft,
  SegmentSeatItem,
  TrainSearchResultItem,
} from '../../types/railway';
import { JourneySearchForm } from './JourneySearchForm';
import { TrainResultsCard } from './TrainResultsCard';
import { SegmentSeatGrid } from './SegmentSeatGrid';
import { PassengerListEditor } from './PassengerListEditor';
import { BookingSummaryPanel } from './BookingSummaryPanel';
import { BookingConfirmation } from './BookingConfirmation';
import { SeatLegend } from './SeatLegend';
import { ErrorMessage } from '../../components/ui/ErrorMessage';
import { Skeleton } from '../../components/ui/Skeleton';
import { Button } from '../../components/ui/Button';

const ACTIVE_PNR_KEY = 'seatlock_active_pnr';

function getStoredBookingIdempKey(scope: string): string {
  const storageKey = `seatlock_pnr_idemp_${scope}`;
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

function clearStoredBookingIdempKey(scope: string): void {
  try {
    window.sessionStorage.removeItem(`seatlock_pnr_idemp_${scope}`);
  } catch {
    // ignore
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

  const [searchParams, setSearchParams] = useState<JourneySearchParams>({
    from: 'NDLS',
    to: 'MMCT',
    date: '2026-11-10',
    travelClass: 'ALL',
  });

  const [selectedTrain, setSelectedTrain] = useState<TrainSearchResultItem | null>(null);
  const [selectedClassCode, setSelectedClassCode] = useState<string | null>(null);
  const [selectedCoachCode, setSelectedCoachCode] = useState<string | null>(null);

  const [assignmentMode, setAssignmentMode] = useState<'AUTO' | 'MANUAL'>('MANUAL');
  const [selectedSeats, setSelectedSeats] = useState<SegmentSeatItem[]>([]);
  const [passengers, setPassengers] = useState<PassengerDraft[]>([
    { fullName: '', age: 28, gender: 'MALE', berthPreference: 'LOWER' },
  ]);

  const [activeBooking, setActiveBooking] = useState<BookingDetail | null>(null);
  const [confirmedBooking, setConfirmedBooking] = useState<BookingDetail | null>(null);

  const [paymentMethod, setPaymentMethod] = useState<string>('UPI');
  const [paymentOutcome, setPaymentOutcome] = useState<'SUCCESS' | 'FAILURE'>('SUCCESS');
  const [actionError, setActionError] = useState<string | null>(null);
  const restoredChecked = useRef(false);
  const idempScopeRef = useRef<string>('');

  // Populate initial passenger name from authenticated profile if empty
  useEffect(() => {
    if (user && passengers.length === 1 && !passengers[0].fullName.trim()) {
      setPassengers((prev) => [{ ...prev[0], fullName: user.fullName }]);
    }
    if (!user) {
      setActiveBooking(null);
      setConfirmedBooking(null);
      restoredChecked.current = false;
    }
  }, [user]);

  // Recover active PNR hold on page refresh
  useEffect(() => {
    if (!user || !getStoredAuthToken() || restoredChecked.current) return;
    restoredChecked.current = true;

    let savedPnr: string | null = null;
    try {
      savedPnr = window.localStorage.getItem(ACTIVE_PNR_KEY);
    } catch {
      savedPnr = null;
    }
    if (!savedPnr) return;

    fetchBookingByPnr(savedPnr)
      .then((bk) => {
        if (bk.bookingStatus === 'HELD') {
          setActiveBooking(bk);
          setSelectedClassCode(bk.classCode);
        } else {
          window.localStorage.removeItem(ACTIVE_PNR_KEY);
        }
      })
      .catch(() => {
        try {
          window.localStorage.removeItem(ACTIVE_PNR_KEY);
        } catch {
          // ignore
        }
      });
  }, [user]);

  const { data: stations = [] } = useQuery({
    queryKey: queryKeys.stations,
    queryFn: fetchStations,
  });

  const { data: classes = [] } = useQuery({
    queryKey: queryKeys.classes,
    queryFn: fetchCoachClasses,
  });

  const {
    data: trainResults = [],
    isLoading: isSearching,
    isError: isSearchError,
    refetch: refetchSearch,
  } = useQuery({
    queryKey: queryKeys.trainSearch(searchParams),
    queryFn: () => searchTrains(searchParams),
  });

  // Auto-select first train & class cleanly when results arrive
  useEffect(() => {
    if (trainResults.length === 0) {
      setSelectedTrain(null);
      setSelectedClassCode(null);
      return;
    }
    const stillExists = selectedTrain
      ? trainResults.find((t) => t.trainRunId === selectedTrain.trainRunId)
      : null;
    if (!stillExists) {
      const first = trainResults[0];
      setSelectedTrain(first);
      const preferred =
        searchParams.travelClass && searchParams.travelClass !== 'ALL'
          ? first.classes.find((c) => c.classCode === searchParams.travelClass)
          : first.classes.find((c) => c.classCode === '2A') || first.classes[0];
      setSelectedClassCode(preferred?.classCode || first.classes[0]?.classCode || null);
      setSelectedCoachCode(null);
      setSelectedSeats([]);
    }
  }, [trainResults, searchParams.travelClass]);

  const {
    data: availability,
    isLoading: isAvailabilityLoading,
    refetch: refetchAvailability,
  } = useQuery({
    queryKey: queryKeys.runAvailability(
      selectedTrain?.trainRunId || '',
      selectedTrain?.fromStationCode || searchParams.from,
      selectedTrain?.toStationCode || searchParams.to,
      selectedClassCode || '2A',
      passengers.length
    ),
    queryFn: () =>
      fetchRunAvailability({
        trainRunId: selectedTrain!.trainRunId,
        from: selectedTrain!.fromStationCode,
        to: selectedTrain!.toStationCode,
        travelClass: selectedClassCode!,
        passengers: passengers.length,
      }),
    enabled: !!selectedTrain && !!selectedClassCode,
  });

  useEffect(() => {
    if (availability?.coaches && availability.coaches.length > 0) {
      const match = availability.coaches.find((c) => c.coachCode === selectedCoachCode);
      if (!match) {
        setSelectedCoachCode(availability.coaches[0].coachCode);
      }
    }
  }, [availability, selectedCoachCode]);

  const activeCoach =
    availability?.coaches.find((c) => c.coachCode === selectedCoachCode) ||
    availability?.coaches[0] ||
    null;

  const holdMutation = useMutation({
    mutationFn: () => {
      if (!selectedTrain || !selectedClassCode) {
        throw new Error('Select a train and travel class first.');
      }
      const scope = `${selectedTrain.trainRunId}_${selectedTrain.fromStationCode}_${selectedTrain.toStationCode}_${selectedClassCode}_${passengers.length}`;
      idempScopeRef.current = scope;
      const idempKey = getStoredBookingIdempKey(scope);
      return createBookingHold(
        {
          trainRunId: selectedTrain.trainRunId,
          fromStationCode: selectedTrain.fromStationCode,
          toStationCode: selectedTrain.toStationCode,
          classCode: selectedClassCode,
          passengers: passengers.map((p) => ({
            ...p,
            berthPreference: p.berthPreference === 'NONE' ? undefined : p.berthPreference,
          })),
          preferredRunSeatIds:
            assignmentMode === 'MANUAL' ? selectedSeats.map((s) => s.runSeatId) : undefined,
        },
        idempKey
      );
    },
    onSuccess: (bk) => {
      setActionError(null);
      setActiveBooking(bk);
      try {
        window.localStorage.setItem(ACTIVE_PNR_KEY, bk.pnr);
      } catch {
        // ignore
      }
      queryClient.invalidateQueries({ queryKey: queryKeys.trainSearch(searchParams) });
      refetchAvailability();
    },
    onError: (err: Error) => {
      setActionError(err.message);
      clearStoredBookingIdempKey(idempScopeRef.current);
      refetchAvailability();
    },
  });

  const confirmMutation = useMutation({
    mutationFn: () => {
      if (!activeBooking) throw new Error('No active hold found.');
      return confirmBookingHold(activeBooking.pnr, {
        paymentMethod,
        simulatedOutcome: paymentOutcome,
      });
    },
    onSuccess: (confirmed) => {
      setActionError(null);
      setConfirmedBooking(confirmed);
      setActiveBooking(null);
      setSelectedSeats([]);
      clearStoredBookingIdempKey(idempScopeRef.current);
      try {
        window.localStorage.removeItem(ACTIVE_PNR_KEY);
      } catch {
        // ignore
      }
      queryClient.invalidateQueries({ queryKey: queryKeys.bookings.all });
      queryClient.invalidateQueries({ queryKey: queryKeys.trainSearch(searchParams) });
      refetchAvailability();
    },
    onError: (err: Error) => {
      setActionError(err.message);
      if (err.message.toLowerCase().includes('expired')) {
        setActiveBooking(null);
        try {
          window.localStorage.removeItem(ACTIVE_PNR_KEY);
        } catch {
          // ignore
        }
        refetchAvailability();
      }
    },
  });

  const cancelMutation = useMutation({
    mutationFn: () => {
      if (!activeBooking) throw new Error('No active hold.');
      return cancelBooking(activeBooking.pnr);
    },
    onSuccess: () => {
      setActionError(null);
      setActiveBooking(null);
      setSelectedSeats([]);
      clearStoredBookingIdempKey(idempScopeRef.current);
      try {
        window.localStorage.removeItem(ACTIVE_PNR_KEY);
      } catch {
        // ignore
      }
      queryClient.invalidateQueries({ queryKey: queryKeys.bookings.all });
      queryClient.invalidateQueries({ queryKey: queryKeys.trainSearch(searchParams) });
      refetchAvailability();
    },
    onError: (err: Error) => setActionError(err.message),
  });

  const handleToggleSeat = (seat: SegmentSeatItem) => {
    setActionError(null);
    setSelectedSeats((prev) => {
      const exists = prev.some((s) => s.runSeatId === seat.runSeatId);
      if (exists) {
        return prev.filter((s) => s.runSeatId !== seat.runSeatId);
      }
      if (prev.length >= passengers.length) {
        // Replace oldest selected seat smoothly when clicking a new seat for 1 passenger
        return [...prev.slice(1), seat];
      }
      return [...prev, seat];
    });
  };

  if (confirmedBooking) {
    return (
      <BookingConfirmation
        booking={confirmedBooking}
        onStartNewBooking={() => setConfirmedBooking(null)}
        onViewBookings={() => {
          setConfirmedBooking(null);
          onNavigateToReservations?.();
        }}
      />
    );
  }

  return (
    <div>
      <div style={{ marginBottom: 'var(--space-6)' }}>
        <h1 style={{ marginBottom: 'var(--space-1)' }}>Route-based railway reservation</h1>
        <p style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>
          Search any boarding and destination pair along a train route. Seats are held and allocated strictly for your segment{' '}
          <span className="font-mono">[from, to)</span>.
        </p>
      </div>

      {stations.length > 0 && (
        <JourneySearchForm
          stations={stations}
          classes={classes}
          initialParams={searchParams}
          onSearch={(p) => {
            setActionError(null);
            setSelectedSeats([]);
            setSearchParams(p);
          }}
          isLoading={isSearching}
        />
      )}

      {actionError && (
        <ErrorMessage
          title="Reservation request rejected"
          message={actionError}
          style={{ marginBottom: 'var(--space-4)' }}
        />
      )}

      {isSearchError && (
        <ErrorMessage
          title="Failed to search trains"
          message="Could not reach PostgreSQL schedule endpoints."
          onRetry={() => refetchSearch()}
          style={{ marginBottom: 'var(--space-4)' }}
        />
      )}

      {/* Search Results */}
      <div style={{ marginBottom: 'var(--space-6)' }}>
        <div style={{ fontSize: 'var(--text-xs)', fontWeight: 'var(--weight-semibold)', color: 'var(--color-text-secondary)', marginBottom: 'var(--space-3)' }}>
          OPERATING TRAINS ({searchParams.from} → {searchParams.to} · {searchParams.date} · {trainResults.length} FOUND)
        </div>
        {isSearching ? (
          <Skeleton width="100%" height="150px" />
        ) : trainResults.length === 0 ? (
          <div className="surface-card" style={{ padding: 'var(--space-6)', fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>
            No active train runs operate from <span className="font-mono">{searchParams.from}</span> to{' '}
            <span className="font-mono">{searchParams.to}</span> on <span className="font-mono">{searchParams.date}</span>.
            Try seeded route stops like <span className="font-mono">NDLS → RTM</span>, <span className="font-mono">RTM → MMCT</span>, or{' '}
            <span className="font-mono">KOTA → BRC</span> on <span className="font-mono">2026-11-10</span>.
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
            {trainResults.map((tr) => (
              <TrainResultsCard
                key={tr.trainRunId}
                train={tr}
                isSelectedRun={selectedTrain?.trainRunId === tr.trainRunId}
                selectedClassCode={selectedTrain?.trainRunId === tr.trainRunId ? selectedClassCode : null}
                onSelectRunAndClass={(chosenTrain, clsCode) => {
                  setActionError(null);
                  setSelectedTrain(chosenTrain);
                  setSelectedClassCode(clsCode);
                  setSelectedCoachCode(null);
                  setSelectedSeats([]);
                }}
              />
            ))}
          </div>
        )}
      </div>

      {/* Coach Grid + Passengers + Summary */}
      {(selectedTrain || activeBooking) && (
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: '1fr 350px',
            gap: 'var(--space-6)',
            alignItems: 'start',
          }}
          className="booking-layout-grid"
        >
          <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
            <PassengerListEditor
              passengers={passengers}
              disabled={activeBooking?.bookingStatus === 'HELD'}
              onChange={(next) => {
                setPassengers(next);
                setSelectedSeats((prev) => prev.slice(0, next.length));
              }}
            />

            {availability && (
              <div className="surface-card" style={{ padding: 'var(--space-5)' }}>
                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    flexWrap: 'wrap',
                    gap: 'var(--space-3)',
                    marginBottom: 'var(--space-4)',
                  }}
                >
                  <div>
                    <h3 style={{ fontSize: 'var(--text-lg)' }}>
                      Segment seat availability ({availability.fromStationCode} → {availability.toStationCode})
                    </h3>
                    <p style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
                      {availability.trainNumber} · Class {availability.classCode} ·{' '}
                      <span className="font-mono">{availability.availableSeats} available</span> / {availability.totalSeats} total
                    </p>
                  </div>

                  <div style={{ display: 'flex', gap: 'var(--space-2)' }}>
                    <Button
                      type="button"
                      size="sm"
                      variant={assignmentMode === 'MANUAL' ? 'primary' : 'secondary'}
                      disabled={activeBooking?.bookingStatus === 'HELD'}
                      onClick={() => setAssignmentMode('MANUAL')}
                    >
                      Manual select
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant={assignmentMode === 'AUTO' ? 'primary' : 'secondary'}
                      disabled={activeBooking?.bookingStatus === 'HELD'}
                      onClick={() => {
                        setAssignmentMode('AUTO');
                        setSelectedSeats([]);
                      }}
                    >
                      Auto-assign
                    </Button>
                  </div>
                </div>

                {/* Coach Tabs */}
                <div style={{ display: 'flex', gap: 'var(--space-2)', flexWrap: 'wrap', marginBottom: 'var(--space-4)' }}>
                  {availability.coaches.map((c) => {
                    const active = activeCoach?.coachCode === c.coachCode;
                    return (
                      <button
                        key={c.coachId}
                        type="button"
                        role="tab"
                        aria-selected={active}
                        onClick={() => setSelectedCoachCode(c.coachCode)}
                        style={{
                          padding: '6px 12px',
                          borderRadius: 'var(--radius-lg)',
                          border: active
                            ? '1.5px solid var(--color-accent-primary)'
                            : '1px solid var(--color-border-default)',
                          backgroundColor: active
                            ? 'var(--color-accent-primary-subtle)'
                            : 'var(--color-bg-base)',
                          cursor: 'pointer',
                          fontSize: 'var(--text-xs)',
                          fontWeight: 'var(--weight-semibold)',
                          color: active ? 'var(--color-accent-primary)' : 'var(--color-text-primary)',
                        }}
                      >
                        <span className="font-mono">{c.coachCode}</span> ({c.classCode}) ·{' '}
                        <span className="font-mono">{c.availableSeats} avail</span>
                      </button>
                    );
                  })}
                </div>

                <SeatLegend />

                {activeCoach && assignmentMode === 'MANUAL' && (
                  <div style={{ marginTop: 'var(--space-4)' }}>
                    <SegmentSeatGrid
                      coach={activeCoach}
                      selectedRunSeatIds={selectedSeats.map((s) => s.runSeatId)}
                      onToggleSeat={handleToggleSeat}
                      isLoading={isAvailabilityLoading}
                    />
                  </div>
                )}

                {assignmentMode === 'AUTO' && (
                  <div
                    style={{
                      marginTop: 'var(--space-4)',
                      padding: 'var(--space-4)',
                      backgroundColor: 'var(--color-bg-base)',
                      border: '1px solid var(--color-border-default)',
                      borderRadius: 'var(--radius-lg)',
                      fontSize: 'var(--text-sm)',
                      color: 'var(--color-text-secondary)',
                    }}
                  >
                    Automatic allocation is active: PostgreSQL locks candidate seats on <span className="font-mono">{availability.classCode}</span> and assigns best-matching berths with zero segment overlap.
                  </div>
                )}
              </div>
            )}
          </div>

          <BookingSummaryPanel
            selectedTrain={selectedTrain}
            selectedClassCode={selectedClassCode}
            fare={activeBooking?.fareBreakdown || availability?.fare || null}
            passengers={passengers}
            assignmentMode={assignmentMode}
            selectedSeats={selectedSeats}
            activeBooking={activeBooking}
            isHolding={holdMutation.isPending}
            isConfirming={confirmMutation.isPending}
            isCancelling={cancelMutation.isPending}
            isSignedIn={Boolean(user)}
            paymentMethod={paymentMethod}
            onPaymentMethodChange={setPaymentMethod}
            paymentOutcome={paymentOutcome}
            onPaymentOutcomeChange={setPaymentOutcome}
            onPlaceHold={() => holdMutation.mutate()}
            onConfirmHold={() => confirmMutation.mutate()}
            onReleaseHold={() => cancelMutation.mutate()}
            onHoldExpire={() => {
              setActiveBooking(null);
              refetchAvailability();
            }}
            onPromptSignIn={() => openAuthModal('login')}
          />
        </div>
      )}
    </div>
  );
};
