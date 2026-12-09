import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  createAdminRoute,
  fetchAdminRoutes,
  fetchAdminStations,
  fetchAdminTrains,
  saveAdminRouteStops,
} from '../../api/admin';
import { queryKeys } from '../../api/queryKeys';
import type { RouteStopDraft } from '../../types/admin';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { ErrorMessage } from '../../components/ui/ErrorMessage';

export const AdminRoutesPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [selectedTrainId, setSelectedTrainId] = useState<string>('');
  const [selectedRouteId, setSelectedRouteId] = useState<string>('');
  const [newRouteCode, setNewRouteCode] = useState('');
  const [effectiveFrom, setEffectiveFrom] = useState('2026-01-01');
  const [stopsDraft, setStopsDraft] = useState<RouteStopDraft[]>([]);
  const [confirmWithRuns, setConfirmWithRuns] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const { data: trains = [] } = useQuery({
    queryKey: queryKeys.admin.trains(),
    queryFn: () => fetchAdminTrains(),
  });
  const { data: stations = [] } = useQuery({
    queryKey: queryKeys.admin.stations(),
    queryFn: () => fetchAdminStations(),
  });

  useEffect(() => {
    if (!selectedTrainId && trains.length > 0) {
      setSelectedTrainId(trains[0].trainId);
    }
  }, [trains, selectedTrainId]);

  const { data: routes = [] } = useQuery({
    queryKey: queryKeys.admin.routes(selectedTrainId || undefined),
    queryFn: () => fetchAdminRoutes(selectedTrainId || undefined),
    enabled: Boolean(selectedTrainId),
  });

  const activeRoute = routes.find((r) => r.routeId === selectedRouteId) || routes[0] || null;

  useEffect(() => {
    if (activeRoute) {
      setSelectedRouteId(activeRoute.routeId);
      setStopsDraft(
        activeRoute.stops.map((s) => ({
          stationId: s.stationId,
          stopSequence: s.stopSequence,
          arrivalTime: s.arrivalTime || '',
          departureTime: s.departureTime || '',
          arrivalDayOffset: s.arrivalDayOffset,
          departureDayOffset: s.departureDayOffset,
          distanceFromOrigin: s.distanceFromOrigin,
        }))
      );
      setConfirmWithRuns(false);
    } else {
      setSelectedRouteId('');
      setStopsDraft([]);
    }
  }, [activeRoute?.routeId, routes.length]);

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['admin', 'routes'] });
    queryClient.invalidateQueries({ queryKey: ['admin', 'trains'] });
    queryClient.invalidateQueries({ queryKey: queryKeys.admin.dashboard });
  };

  const createRouteMutation = useMutation({
    mutationFn: () => {
      if (stations.length < 2) throw new Error('Need at least 2 stations to create a route.');
      return createAdminRoute({
        trainId: selectedTrainId,
        routeCode: newRouteCode,
        effectiveFrom,
        isActive: true,
        stops:
          stopsDraft.length >= 2
            ? stopsDraft
            : [
                {
                  stationId: stations[0].stationId,
                  stopSequence: 1,
                  departureTime: '08:00',
                  arrivalDayOffset: 0,
                  departureDayOffset: 0,
                  distanceFromOrigin: 0,
                },
                {
                  stationId: stations[1].stationId,
                  stopSequence: 2,
                  arrivalTime: '14:00',
                  arrivalDayOffset: 0,
                  departureDayOffset: 0,
                  distanceFromOrigin: 450,
                },
              ],
      });
    },
    onSuccess: (rt) => {
      setErrorMsg(null);
      setFeedback(`Created route ${rt.routeCode}. Edit intermediate stops below and save.`);
      setNewRouteCode('');
      setSelectedRouteId(rt.routeId);
      invalidate();
    },
    onError: (err: Error) => {
      setFeedback(null);
      setErrorMsg(err.message);
    },
  });

  const saveStopsMutation = useMutation({
    mutationFn: () => {
      if (!activeRoute) throw new Error('Select a route first.');
      const normalized = stopsDraft.map((s, idx) => ({
        ...s,
        stopSequence: idx + 1,
        arrivalTime: s.arrivalTime || null,
        departureTime: s.departureTime || null,
      }));
      return saveAdminRouteStops(activeRoute.routeId, normalized, confirmWithRuns);
    },
    onSuccess: (rt) => {
      setErrorMsg(null);
      setFeedback(`Saved ${rt.stops.length} ordered stops on route ${rt.routeCode}.`);
      setConfirmWithRuns(false);
      invalidate();
    },
    onError: (err: Error) => {
      setFeedback(null);
      setErrorMsg(err.message);
    },
  });

  const moveStop = (idx: number, delta: -1 | 1) => {
    const target = idx + delta;
    if (target < 0 || target >= stopsDraft.length) return;
    const copy = [...stopsDraft];
    [copy[idx], copy[target]] = [copy[target], copy[idx]];
    setStopsDraft(copy.map((s, i) => ({ ...s, stopSequence: i + 1 })));
  };

  const addEmptyStop = () => {
    const unused = stations.find((st) => !stopsDraft.some((d) => d.stationId === st.stationId)) || stations[0];
    if (!unused) return;
    const prevDist = stopsDraft.length > 0 ? stopsDraft[stopsDraft.length - 1].distanceFromOrigin : 0;
    setStopsDraft([
      ...stopsDraft,
      {
        stationId: unused.stationId,
        stopSequence: stopsDraft.length + 1,
        arrivalTime: '12:00',
        departureTime: '12:10',
        arrivalDayOffset: 0,
        departureDayOffset: 0,
        distanceFromOrigin: stopsDraft.length === 0 ? 0 : prevDist + 200,
      },
    ]);
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
      <div>
        <h2 style={{ fontSize: 'var(--text-2xl)', marginBottom: '4px' }}>Manage Routes &amp; Stops</h2>
        <p style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>
          Define directional train routes, intermediate station sequences, overnight day offsets, and distances.
        </p>
      </div>

      {errorMsg && <ErrorMessage title="Route validation error" message={errorMsg} />}
      {feedback && (
        <div className="surface-card" style={{ padding: 'var(--space-3) var(--space-4)', borderColor: 'var(--color-status-confirmed-border)', backgroundColor: 'var(--color-status-confirmed-bg)', color: 'var(--color-status-confirmed-text)', fontSize: 'var(--text-sm)' }}>
          {feedback}
        </div>
      )}

      {/* Train & Route Selector + Create New Route */}
      <div className="surface-card" style={{ padding: 'var(--space-5)', display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 'var(--space-3)' }}>
          <div>
            <label htmlFor="rt-train-select">Select train</label>
            <select
              id="rt-train-select"
              value={selectedTrainId}
              onChange={(e) => {
                setSelectedTrainId(e.target.value);
                setSelectedRouteId('');
                setErrorMsg(null);
              }}
            >
              {trains.map((t) => (
                <option key={t.trainId} value={t.trainId}>
                  {t.trainNumber} — {t.trainName}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="rt-route-select">Existing route</label>
            <select
              id="rt-route-select"
              value={activeRoute?.routeId || ''}
              onChange={(e) => setSelectedRouteId(e.target.value)}
            >
              {routes.length === 0 && <option value="">No routes yet</option>}
              {routes.map((r) => (
                <option key={r.routeId} value={r.routeId}>
                  {r.routeCode} ({r.stops.length} stops · {r.runCount} runs)
                </option>
              ))}
            </select>
          </div>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            createRouteMutation.mutate();
          }}
          style={{ display: 'grid', gridTemplateColumns: 'minmax(180px, 1fr) minmax(150px, 0.8fr) auto', gap: 'var(--space-3)', alignItems: 'end', borderTop: '1px solid var(--color-border-muted)', paddingTop: 'var(--space-3)' }}
        >
          <div>
            <label htmlFor="rt-new-code">Create new route code</label>
            <input id="rt-new-code" type="text" required value={newRouteCode} onChange={(e) => setNewRouteCode(e.target.value.toUpperCase())} placeholder="e.g. 12999-UP-2026" />
          </div>
          <div>
            <label htmlFor="rt-eff-from">Effective from</label>
            <input id="rt-eff-from" type="date" required value={effectiveFrom} onChange={(e) => setEffectiveFrom(e.target.value)} />
          </div>
          <Button type="submit" variant="secondary" isLoading={createRouteMutation.isPending}>
            Create route
          </Button>
        </form>
      </div>

      {/* Ordered Stops Editor */}
      {activeRoute && (
        <div className="surface-card" style={{ padding: 'var(--space-5)' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 'var(--space-3)', marginBottom: 'var(--space-4)' }}>
            <div>
              <h3 style={{ fontSize: 'var(--text-lg)' }}>
                Stops on <span className="font-mono">{activeRoute.routeCode}</span>
              </h3>
              <div style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
                Generated dated runs on this route: <strong className="font-mono">{activeRoute.runCount}</strong>
              </div>
            </div>
            <div style={{ display: 'flex', gap: 'var(--space-2)' }}>
              <Button type="button" variant="secondary" size="sm" onClick={addEmptyStop}>
                + Add stop
              </Button>
              <Button type="button" variant="primary" size="sm" isLoading={saveStopsMutation.isPending} onClick={() => saveStopsMutation.mutate()}>
                Save ordered stops
              </Button>
            </div>
          </div>

          {activeRoute.runCount > 0 && (
            <div
              style={{
                marginBottom: 'var(--space-4)',
                padding: 'var(--space-3)',
                borderRadius: 'var(--radius-md)',
                backgroundColor: 'var(--color-status-held-bg)',
                border: '1px solid var(--color-status-held-border)',
                fontSize: 'var(--text-xs)',
                display: 'flex',
                alignItems: 'center',
                gap: 'var(--space-2)',
              }}
            >
              <input
                id="confirm-runs-mod"
                type="checkbox"
                checked={confirmWithRuns}
                onChange={(e) => setConfirmWithRuns(e.target.checked)}
              />
              <label htmlFor="confirm-runs-mod" style={{ margin: 0, color: 'var(--color-status-held-text)', fontWeight: 500 }}>
                This route already has {activeRoute.runCount} scheduled run(s). Historical run snapshots stay preserved; check to allow updating future route stops.
              </label>
            </div>
          )}

          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 'var(--text-xs)' }}>
              <thead>
                <tr style={{ borderBottom: '1px solid var(--color-border-default)', textAlign: 'left', color: 'var(--color-text-secondary)' }}>
                  <th style={{ padding: '6px' }}>Seq</th>
                  <th style={{ padding: '6px' }}>Station</th>
                  <th style={{ padding: '6px' }}>Arrival</th>
                  <th style={{ padding: '6px' }}>Departure</th>
                  <th style={{ padding: '6px' }}>Arr Day+</th>
                  <th style={{ padding: '6px' }}>Dep Day+</th>
                  <th style={{ padding: '6px' }}>Distance (km)</th>
                  <th style={{ padding: '6px', textAlign: 'right' }}>Order / Remove</th>
                </tr>
              </thead>
              <tbody>
                {stopsDraft.map((st, idx) => (
                  <tr key={idx} style={{ borderBottom: '1px solid var(--color-border-muted)' }}>
                    <td className="font-mono" style={{ padding: '6px', fontWeight: 700 }}>
                      #{idx + 1}
                    </td>
                    <td style={{ padding: '6px', minWidth: '180px' }}>
                      <select
                        value={st.stationId}
                        onChange={(e) => {
                          const next = [...stopsDraft];
                          next[idx] = { ...next[idx], stationId: e.target.value };
                          setStopsDraft(next);
                        }}
                      >
                        {stations.map((s) => (
                          <option key={s.stationId} value={s.stationId}>
                            {s.stationCode} — {s.stationName}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td style={{ padding: '6px', minWidth: '95px' }}>
                      <input
                        type="text"
                        placeholder="HH:MM"
                        value={st.arrivalTime || ''}
                        onChange={(e) => {
                          const next = [...stopsDraft];
                          next[idx] = { ...next[idx], arrivalTime: e.target.value };
                          setStopsDraft(next);
                        }}
                      />
                    </td>
                    <td style={{ padding: '6px', minWidth: '95px' }}>
                      <input
                        type="text"
                        placeholder="HH:MM"
                        value={st.departureTime || ''}
                        onChange={(e) => {
                          const next = [...stopsDraft];
                          next[idx] = { ...next[idx], departureTime: e.target.value };
                          setStopsDraft(next);
                        }}
                      />
                    </td>
                    <td style={{ padding: '6px', width: '74px' }}>
                      <input
                        type="number"
                        min={0}
                        max={10}
                        value={st.arrivalDayOffset}
                        onChange={(e) => {
                          const next = [...stopsDraft];
                          next[idx] = { ...next[idx], arrivalDayOffset: Number(e.target.value) || 0 };
                          setStopsDraft(next);
                        }}
                        style={{ width: '64px', height: '38px', padding: '0 8px', border: '1px solid var(--color-border-default)', borderRadius: 'var(--radius-lg)' }}
                      />
                    </td>
                    <td style={{ padding: '6px', width: '74px' }}>
                      <input
                        type="number"
                        min={0}
                        max={10}
                        value={st.departureDayOffset}
                        onChange={(e) => {
                          const next = [...stopsDraft];
                          next[idx] = { ...next[idx], departureDayOffset: Number(e.target.value) || 0 };
                          setStopsDraft(next);
                        }}
                        style={{ width: '64px', height: '38px', padding: '0 8px', border: '1px solid var(--color-border-default)', borderRadius: 'var(--radius-lg)' }}
                      />
                    </td>
                    <td style={{ padding: '6px', width: '100px' }}>
                      <input
                        type="number"
                        min={0}
                        value={st.distanceFromOrigin}
                        onChange={(e) => {
                          const next = [...stopsDraft];
                          next[idx] = { ...next[idx], distanceFromOrigin: Number(e.target.value) || 0 };
                          setStopsDraft(next);
                        }}
                        style={{ width: '90px', height: '38px', padding: '0 8px', border: '1px solid var(--color-border-default)', borderRadius: 'var(--radius-lg)' }}
                      />
                    </td>
                    <td style={{ padding: '6px', textAlign: 'right', whiteSpace: 'nowrap' }}>
                      <div style={{ display: 'inline-flex', gap: '4px' }}>
                        <Button type="button" size="sm" variant="ghost" disabled={idx === 0} onClick={() => moveStop(idx, -1)}>↑</Button>
                        <Button type="button" size="sm" variant="ghost" disabled={idx === stopsDraft.length - 1} onClick={() => moveStop(idx, 1)}>↓</Button>
                        <Button
                          type="button"
                          size="sm"
                          variant="danger"
                          disabled={stopsDraft.length <= 2}
                          onClick={() => setStopsDraft(stopsDraft.filter((_, i) => i !== idx).map((s, i) => ({ ...s, stopSequence: i + 1 })))}
                        >
                          Remove
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {stopsDraft.length >= 2 && (
            <div style={{ marginTop: 'var(--space-3)', fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
              Corridor preview:{' '}
              <Badge variant="neutral">
                {stopsDraft
                  .map((d) => stations.find((s) => s.stationId === d.stationId)?.stationCode || '?')
                  .join(' → ')}
              </Badge>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
