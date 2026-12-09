import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  cancelAdminSchedule,
  fetchAdminRoutes,
  fetchAdminSchedules,
  fetchAdminTrains,
  generateAdminSchedules,
  updateAdminTrainServiceDays,
} from '../../api/admin';
import { queryKeys } from '../../api/queryKeys';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { ErrorMessage } from '../../components/ui/ErrorMessage';

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

function todayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

export const AdminSchedulesPage: React.FC = () => {
  const queryClient = useQueryClient();

  const { data: trains = [] } = useQuery({
    queryKey: queryKeys.admin.trains(''),
    queryFn: () => fetchAdminTrains(),
  });

  const { data: routes = [] } = useQuery({
    queryKey: queryKeys.admin.routes(),
    queryFn: () => fetchAdminRoutes(),
  });

  const [filterTrainId, setFilterTrainId] = useState<string>('');
  const [selectedRouteId, setSelectedRouteId] = useState<string>('');
  const [startDate, setStartDate] = useState<string>(todayIso());
  const [endDate, setEndDate] = useState<string>('');
  const [respectOperatingDays, setRespectOperatingDays] = useState<boolean>(true);

  const [serviceTrainId, setServiceTrainId] = useState<string>('');
  const [operatingDays, setOperatingDays] = useState<number[]>([0, 1, 2, 3, 4, 5, 6]);

  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedRouteId && routes.length > 0) {
      const firstActive = routes.find((r) => r.isActive) ?? routes[0];
      setSelectedRouteId(firstActive.routeId);
    }
  }, [routes, selectedRouteId]);

  useEffect(() => {
    if (!serviceTrainId && trains.length > 0) {
      setServiceTrainId(trains[0].trainId);
      setOperatingDays(trains[0].operatingDays);
    }
  }, [trains, serviceTrainId]);

  const handleSelectServiceTrain = (trainId: string) => {
    setServiceTrainId(trainId);
    const found = trains.find((t) => t.trainId === trainId);
    if (found) setOperatingDays(found.operatingDays);
  };

  const { data: schedules = [], isLoading } = useQuery({
    queryKey: queryKeys.admin.schedules(filterTrainId),
    queryFn: () => fetchAdminSchedules(filterTrainId || undefined),
  });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['admin', 'schedules'] });
    queryClient.invalidateQueries({ queryKey: ['admin', 'trains'] });
    queryClient.invalidateQueries({ queryKey: ['admin', 'routes'] });
    queryClient.invalidateQueries({ queryKey: queryKeys.admin.dashboard });
  };

  const saveServiceDaysMutation = useMutation({
    mutationFn: () => updateAdminTrainServiceDays(serviceTrainId, operatingDays),
    onSuccess: (tr) => {
      setErrorMsg(null);
      setFeedback(`Updated service days for train ${tr.trainNumber}.`);
      invalidate();
    },
    onError: (err: Error) => {
      setFeedback(null);
      setErrorMsg(err.message);
    },
  });

  const generateMutation = useMutation({
    mutationFn: () =>
      generateAdminSchedules({
        routeId: selectedRouteId,
        startDate,
        endDate: endDate.trim() ? endDate.trim() : null,
        respectOperatingDays,
      }),
    onSuccess: (res) => {
      setErrorMsg(null);
      setFeedback(
        `Schedule generation complete: created ${res.createdCount} run(s), skipped ${res.skippedExistingCount} existing.`
      );
      invalidate();
    },
    onError: (err: Error) => {
      setFeedback(null);
      setErrorMsg(err.message);
    },
  });

  const cancelMutation = useMutation({
    mutationFn: (trainRunId: string) => cancelAdminSchedule(trainRunId),
    onSuccess: (run) => {
      setErrorMsg(null);
      setFeedback(`Cancelled train run ${run.trainNumber} on ${run.serviceDate}.`);
      invalidate();
    },
    onError: (err: Error) => {
      setFeedback(null);
      setErrorMsg(err.message);
    },
  });

  const toggleWeekday = (idx: number) => {
    setOperatingDays((prev) =>
      prev.includes(idx) ? prev.filter((d) => d !== idx) : [...prev, idx].sort()
    );
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
      <div>
        <h2 style={{ fontSize: 'var(--text-2xl)', marginBottom: '4px' }}>Train Schedules & Runs</h2>
        <p style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>
          Configure train operating weekdays, generate dated runs with copied stops &amp; run seats, or cancel scheduled runs.
        </p>
      </div>

      {errorMsg && <ErrorMessage title="Schedule operation failed" message={errorMsg} />}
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

      {/* Weekday Service Days Editor */}
      <div className="surface-card" style={{ padding: 'var(--space-5)' }}>
        <h3 style={{ fontSize: 'var(--text-base)', marginBottom: 'var(--space-3)' }}>
          1. Train operating weekdays
        </h3>
        <div style={{ display: 'flex', gap: 'var(--space-3)', flexWrap: 'wrap', alignItems: 'end' }}>
          <div style={{ minWidth: '220px' }}>
            <label htmlFor="sd-train">Train</label>
            <select
              id="sd-train"
              value={serviceTrainId}
              onChange={(e) => handleSelectServiceTrain(e.target.value)}
            >
              {trains.map((t) => (
                <option key={t.trainId} value={t.trainId}>
                  {t.trainNumber} — {t.trainName}
                </option>
              ))}
            </select>
          </div>

          <div style={{ display: 'flex', gap: 'var(--space-2)', flexWrap: 'wrap', paddingBottom: '6px' }}>
            {WEEKDAYS.map((day, idx) => (
              <label
                key={day}
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '5px',
                  fontSize: 'var(--text-xs)',
                  padding: '4px 10px',
                  borderRadius: 'var(--radius-sm)',
                  border: '1px solid var(--color-border-default)',
                  backgroundColor: operatingDays.includes(idx)
                    ? 'var(--color-bg-subtle)'
                    : 'var(--color-bg-surface)',
                  cursor: 'pointer',
                  marginBottom: 0,
                }}
              >
                <input
                  type="checkbox"
                  checked={operatingDays.includes(idx)}
                  onChange={() => toggleWeekday(idx)}
                  style={{ width: 'auto' }}
                />
                {day}
              </label>
            ))}
          </div>

          <Button
            type="button"
            variant="secondary"
            isLoading={saveServiceDaysMutation.isPending}
            disabled={!serviceTrainId}
            onClick={() => saveServiceDaysMutation.mutate()}
          >
            Save weekdays
          </Button>
        </div>
      </div>

      {/* Generate Dated Train Runs */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          generateMutation.mutate();
        }}
        className="surface-card"
        style={{ padding: 'var(--space-5)' }}
      >
        <h3 style={{ fontSize: 'var(--text-base)', marginBottom: 'var(--space-3)' }}>
          2. Generate dated train runs
        </h3>
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))',
            gap: 'var(--space-3)',
            alignItems: 'end',
          }}
        >
          <div style={{ gridColumn: 'span 2' }}>
            <label htmlFor="gen-route">Train route</label>
            <select
              id="gen-route"
              value={selectedRouteId}
              onChange={(e) => setSelectedRouteId(e.target.value)}
              required
            >
              {routes.map((r) => (
                <option key={r.routeId} value={r.routeId}>
                  {r.trainNumber} · {r.routeCode} ({r.stops.length} stops{r.isActive ? '' : ', INACTIVE'})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="gen-start">Start date</label>
            <input
              id="gen-start"
              type="date"
              required
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="gen-end">End date (optional)</label>
            <input
              id="gen-end"
              type="date"
              min={startDate}
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
            />
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-2)' }}>
            <label
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '6px',
                fontSize: 'var(--text-xs)',
                cursor: 'pointer',
              }}
            >
              <input
                type="checkbox"
                checked={respectOperatingDays}
                onChange={(e) => setRespectOperatingDays(e.target.checked)}
                style={{ width: 'auto' }}
              />
              Respect operating weekdays
            </label>
            <Button
              type="submit"
              variant="primary"
              isLoading={generateMutation.isPending}
              disabled={!selectedRouteId}
            >
              Generate runs
            </Button>
          </div>
        </div>
      </form>

      {/* Scheduled Runs Table */}
      <div className="surface-card" style={{ padding: 'var(--space-5)' }}>
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            marginBottom: 'var(--space-4)',
            gap: 'var(--space-3)',
            flexWrap: 'wrap',
          }}
        >
          <h3 style={{ fontSize: 'var(--text-base)' }}>Scheduled train runs ({schedules.length})</h3>
          <select
            aria-label="Filter scheduled runs by train"
            value={filterTrainId}
            onChange={(e) => setFilterTrainId(e.target.value)}
            style={{ width: '250px' }}
          >
            <option value="">All trains</option>
            {trains.map((t) => (
              <option key={t.trainId} value={t.trainId}>
                {t.trainNumber} — {t.trainName}
              </option>
            ))}
          </select>
        </div>

        {isLoading ? (
          <div style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>
            Loading scheduled runs...
          </div>
        ) : schedules.length === 0 ? (
          <div style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>
            No train runs scheduled yet for the selected filter.
          </div>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 'var(--text-xs)' }}>
              <thead>
                <tr
                  style={{
                    borderBottom: '1px solid var(--color-border-default)',
                    textAlign: 'left',
                    color: 'var(--color-text-secondary)',
                  }}
                >
                  <th style={{ padding: '8px 6px' }}>Date</th>
                  <th style={{ padding: '8px 6px' }}>Train</th>
                  <th style={{ padding: '8px 6px' }}>Route</th>
                  <th style={{ padding: '8px 6px' }}>Stops</th>
                  <th style={{ padding: '8px 6px' }}>Run Seats</th>
                  <th style={{ padding: '8px 6px' }}>Active Bookings</th>
                  <th style={{ padding: '8px 6px' }}>Status</th>
                  <th style={{ padding: '8px 6px' }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {schedules.map((run) => (
                  <tr key={run.trainRunId} style={{ borderBottom: '1px solid var(--color-border-subtle)' }}>
                    <td style={{ padding: '10px 6px', fontFamily: 'var(--font-mono)', fontWeight: 600 }}>
                      {run.serviceDate}
                    </td>
                    <td style={{ padding: '10px 6px' }}>
                      <strong>{run.trainNumber}</strong> · {run.trainName}
                    </td>
                    <td style={{ padding: '10px 6px', fontFamily: 'var(--font-mono)' }}>{run.routeCode}</td>
                    <td style={{ padding: '10px 6px', fontFamily: 'var(--font-mono)' }}>{run.stopCount}</td>
                    <td style={{ padding: '10px 6px', fontFamily: 'var(--font-mono)' }}>{run.runSeatCount}</td>
                    <td style={{ padding: '10px 6px', fontFamily: 'var(--font-mono)' }}>{run.activeBookingCount}</td>
                    <td style={{ padding: '10px 6px' }}>
                      <Badge variant={run.status === 'SCHEDULED' ? 'confirmed' : 'cancelled'}>
                        {run.status}
                      </Badge>
                    </td>
                    <td style={{ padding: '10px 6px' }}>
                      {run.status !== 'CANCELLED' ? (
                        <Button
                          size="sm"
                          variant="danger"
                          isLoading={cancelMutation.isPending}
                          onClick={() => {
                            const warn =
                              run.activeBookingCount > 0
                                ? ` This run currently has ${run.activeBookingCount} active booking(s).`
                                : '';
                            if (
                              window.confirm(
                                `Cancel train run ${run.trainNumber} on ${run.serviceDate}?${warn}`
                              )
                            ) {
                              cancelMutation.mutate(run.trainRunId);
                            }
                          }}
                        >
                          Cancel run
                        </Button>
                      ) : (
                        <span style={{ color: 'var(--color-text-disabled)' }}>Cancelled</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
