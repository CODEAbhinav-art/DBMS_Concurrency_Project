import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { fetchTrainRunRoute } from '../../api/railway';
import { queryKeys } from '../../api/queryKeys';
import type { TrainSearchResultItem } from '../../types/railway';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { formatCurrency } from '../../lib/formatters';

interface TrainResultsCardProps {
  train: TrainSearchResultItem;
  selectedClassCode: string | null;
  isSelectedRun: boolean;
  onSelectRunAndClass: (train: TrainSearchResultItem, classCode: string) => void;
}

function formatIstClock(iso: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  return d.toLocaleTimeString('en-IN', {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
    timeZone: 'Asia/Kolkata',
  });
}

function formatIstShortDate(iso: string): string {
  const d = new Date(iso);
  return d.toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'short',
    timeZone: 'Asia/Kolkata',
  });
}

function formatDuration(minutes: number): string {
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return `${h}h ${m.toString().padStart(2, '0')}m`;
}

export const TrainResultsCard: React.FC<TrainResultsCardProps> = ({
  train,
  selectedClassCode,
  isSelectedRun,
  onSelectRunAndClass,
}) => {
  const [showRoute, setShowRoute] = useState(false);

  const { data: routeData, isLoading: isRouteLoading } = useQuery({
    queryKey: queryKeys.trainRoute(train.trainRunId, train.fromStationCode, train.toStationCode),
    queryFn: () => fetchTrainRunRoute(train.trainRunId, train.fromStationCode, train.toStationCode),
    enabled: showRoute,
  });

  return (
    <div
      className="surface-card"
      style={{
        padding: 'var(--space-5)',
        borderColor: isSelectedRun ? 'var(--color-accent-primary)' : 'var(--color-border-default)',
        boxShadow: isSelectedRun ? '0 0 0 1px var(--color-accent-primary)' : 'var(--shadow-sm)',
      }}
    >
      {/* Header Row */}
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
        <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-3)', flexWrap: 'wrap' }}>
          <span
            className="font-mono"
            style={{
              fontSize: 'var(--text-sm)',
              fontWeight: 'var(--weight-semibold)',
              color: 'var(--color-accent-primary)',
              backgroundColor: 'var(--color-accent-primary-subtle)',
              padding: '3px 8px',
              borderRadius: 'var(--radius-md)',
            }}
          >
            {train.trainNumber}
          </span>
          <h3 style={{ fontSize: 'var(--text-lg)' }}>{train.trainName}</h3>
          <Badge variant="neutral">{train.trainType}</Badge>
          <span className="font-mono" style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
            {train.distanceKm} km segment
          </span>
        </div>

        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={() => setShowRoute((prev) => !prev)}
        >
          {showRoute ? 'Hide route' : 'View route & stops'}
        </Button>
      </div>

      {/* Timing Corridor Row */}
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: '1fr auto 1fr',
          gap: 'var(--space-4)',
          alignItems: 'center',
          padding: 'var(--space-3) var(--space-4)',
          backgroundColor: 'var(--color-bg-base)',
          borderRadius: 'var(--radius-lg)',
          border: '1px solid var(--color-border-default)',
          marginBottom: 'var(--space-4)',
        }}
      >
        <div>
          <div className="font-mono" style={{ fontSize: 'var(--text-xl)', fontWeight: 'var(--weight-bold)', color: 'var(--color-text-primary)' }}>
            {formatIstClock(train.departureAt)}
          </div>
          <div style={{ fontSize: 'var(--text-sm)', fontWeight: 'var(--weight-medium)', color: 'var(--color-text-primary)' }}>
            {train.fromStationCode} · {train.fromStationName}
          </div>
          <div style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
            {formatIstShortDate(train.departureAt)} (Stop #{train.fromStopSequence})
          </div>
        </div>

        <div style={{ textAlign: 'center', padding: '0 var(--space-3)' }}>
          <div className="font-mono" style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)', marginBottom: '4px' }}>
            {formatDuration(train.durationMinutes)}
          </div>
          <div style={{ width: '110px', height: '1px', backgroundColor: 'var(--color-border-strong)', margin: '0 auto' }} />
          <div className="font-mono" style={{ fontSize: '11px', color: 'var(--color-text-disabled)', marginTop: '4px' }}>
            [{train.fromStopSequence} → {train.toStopSequence})
          </div>
        </div>

        <div style={{ textAlign: 'right' }}>
          <div className="font-mono" style={{ fontSize: 'var(--text-xl)', fontWeight: 'var(--weight-bold)', color: 'var(--color-text-primary)' }}>
            {formatIstClock(train.arrivalAt)}
          </div>
          <div style={{ fontSize: 'var(--text-sm)', fontWeight: 'var(--weight-medium)', color: 'var(--color-text-primary)' }}>
            {train.toStationCode} · {train.toStationName}
          </div>
          <div style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
            {formatIstShortDate(train.arrivalAt)} (Stop #{train.toStopSequence})
          </div>
        </div>
      </div>

      {/* Segment-Specific Class Cards */}
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fill, minmax(170px, 1fr))',
          gap: 'var(--space-3)',
        }}
      >
        {train.classes.map((cls) => {
          const isActiveClass = isSelectedRun && selectedClassCode === cls.classCode;
          const isAvail = cls.availableSeats > 0;
          return (
            <button
              key={cls.classCode}
              type="button"
              onClick={() => onSelectRunAndClass(train, cls.classCode)}
              style={{
                textAlign: 'left',
                padding: 'var(--space-3)',
                borderRadius: 'var(--radius-lg)',
                border: isActiveClass
                  ? '1.5px solid var(--color-accent-primary)'
                  : '1px solid var(--color-border-default)',
                backgroundColor: isActiveClass
                  ? 'var(--color-accent-primary-subtle)'
                  : 'var(--color-bg-surface)',
                cursor: 'pointer',
                display: 'flex',
                flexDirection: 'column',
                gap: '4px',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontWeight: 'var(--weight-semibold)', fontSize: 'var(--text-sm)', color: 'var(--color-text-primary)' }}>
                  {cls.classCode}
                </span>
                <span className="font-mono" style={{ fontSize: 'var(--text-sm)', fontWeight: 'var(--weight-semibold)', color: 'var(--color-text-primary)' }}>
                  {formatCurrency(cls.startingFare)}
                </span>
              </div>
              <div style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
                {cls.className}
              </div>
              <div
                className="font-mono"
                style={{
                  fontSize: 'var(--text-xs)',
                  fontWeight: 'var(--weight-medium)',
                  color: isAvail ? 'var(--color-status-available-fg)' : 'var(--color-status-expired-fg)',
                  marginTop: '2px',
                }}
              >
                {isAvail ? `AVL ${cls.availableSeats} / ${cls.totalSeats}` : 'FULL ON SEGMENT'}
              </div>
            </button>
          );
        })}
      </div>

      {/* Expandable Route Stops Table */}
      {showRoute && (
        <div
          style={{
            marginTop: 'var(--space-4)',
            paddingTop: 'var(--space-4)',
            borderTop: '1px solid var(--color-border-default)',
          }}
        >
          <div style={{ fontSize: 'var(--text-xs)', fontWeight: 'var(--weight-semibold)', color: 'var(--color-text-secondary)', marginBottom: 'var(--space-2)' }}>
            Complete Train Route ({train.trainNumber} · Service Date {train.serviceDate})
          </div>
          {isRouteLoading || !routeData ? (
            <div style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>Loading timetable...</div>
          ) : (
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 'var(--text-xs)' }}>
                <thead>
                  <tr style={{ borderBottom: '1px solid var(--color-border-default)', textAlign: 'left', color: 'var(--color-text-secondary)' }}>
                    <th style={{ padding: '6px 8px' }}>Seq</th>
                    <th style={{ padding: '6px 8px' }}>Station</th>
                    <th style={{ padding: '6px 8px' }}>Arrival</th>
                    <th style={{ padding: '6px 8px' }}>Departure</th>
                    <th style={{ padding: '6px 8px' }}>Day</th>
                    <th style={{ padding: '6px 8px' }}>Distance</th>
                    <th style={{ padding: '6px 8px' }}>Segment</th>
                  </tr>
                </thead>
                <tbody>
                  {routeData.stops.map((st) => {
                    const inSegment =
                      st.stopSequence >= train.fromStopSequence &&
                      st.stopSequence <= train.toStopSequence;
                    return (
                      <tr
                        key={st.stopSequence}
                        style={{
                          borderBottom: '1px solid var(--color-border-muted)',
                          backgroundColor: st.isBoardingStop || st.isAlightingStop
                            ? 'var(--color-accent-primary-subtle)'
                            : inSegment
                            ? '#F8FAFC'
                            : 'transparent',
                        }}
                      >
                        <td className="font-mono" style={{ padding: '6px 8px' }}>#{st.stopSequence}</td>
                        <td style={{ padding: '6px 8px', fontWeight: st.isBoardingStop || st.isAlightingStop ? 600 : 400 }}>
                          <span className="font-mono">{st.stationCode}</span> — {st.stationName}
                        </td>
                        <td className="font-mono" style={{ padding: '6px 8px' }}>{formatIstClock(st.arrivalAt)}</td>
                        <td className="font-mono" style={{ padding: '6px 8px' }}>{formatIstClock(st.departureAt)}</td>
                        <td className="font-mono" style={{ padding: '6px 8px' }}>Day {st.dayNumber}</td>
                        <td className="font-mono" style={{ padding: '6px 8px' }}>{st.distanceFromOrigin} km</td>
                        <td style={{ padding: '6px 8px' }}>
                          {st.isBoardingStop && <Badge variant="confirmed">Board</Badge>}
                          {st.isAlightingStop && <Badge variant="held">Alight</Badge>}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
