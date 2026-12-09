import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  addAdminCoachSeat,
  createAdminCoach,
  fetchAdminCoaches,
  fetchAdminCoachSeats,
  fetchAdminRunSeats,
  fetchAdminSchedules,
  fetchAdminTrains,
  toggleAdminRunSeatStatus,
  updateAdminCoach,
  updateAdminCoachSeat,
} from '../../api/admin';
import { queryKeys } from '../../api/queryKeys';
import type { AdminCoach, AdminSeat } from '../../types/admin';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { ErrorMessage } from '../../components/ui/ErrorMessage';

const CLASS_CODES = ['1A', '2A', '3A', 'SL', 'CC', '2S'];
const BERTH_TYPES = [
  'LOWER',
  'MIDDLE',
  'UPPER',
  'SIDE_LOWER',
  'SIDE_UPPER',
  'WINDOW',
  'AISLE',
  'MIDDLE_SEAT',
];
const SEAT_POSITIONS = ['WINDOW', 'AISLE', 'MIDDLE'];

export const AdminCoachesPage: React.FC = () => {
  const queryClient = useQueryClient();

  const { data: trains = [] } = useQuery({
    queryKey: queryKeys.admin.trains(''),
    queryFn: () => fetchAdminTrains(),
  });

  const [filterTrainId, setFilterTrainId] = useState<string>('');
  const [editingCoachId, setEditingCoachId] = useState<string | null>(null);
  const [trainId, setTrainId] = useState<string>('');
  const [classCode, setClassCode] = useState<string>('3A');
  const [coachCode, setCoachCode] = useState<string>('');
  const [coachPosition, setCoachPosition] = useState<number>(1);
  const [generateDefaultSeats, setGenerateDefaultSeats] = useState<boolean>(true);

  const [selectedCoachId, setSelectedCoachId] = useState<string>('');
  const [newSeatNumber, setNewSeatNumber] = useState<string>('');
  const [newRowNumber, setNewRowNumber] = useState<number>(1);
  const [newColumnCode, setNewColumnCode] = useState<string>('A');
  const [newBerthType, setNewBerthType] = useState<string>('LOWER');
  const [newPosition, setNewPosition] = useState<string>('WINDOW');

  const [selectedRunId, setSelectedRunId] = useState<string>('');
  const [runSeatCoachFilter, setRunSeatCoachFilter] = useState<string>('ALL');

  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!trainId && trains.length > 0) {
      setTrainId(trains[0].trainId);
    }
  }, [trains, trainId]);

  const { data: coaches = [], isLoading } = useQuery({
    queryKey: queryKeys.admin.coaches(filterTrainId),
    queryFn: () => fetchAdminCoaches(filterTrainId || undefined),
  });

  useEffect(() => {
    if (coaches.length > 0 && !coaches.some((c) => c.coachId === selectedCoachId)) {
      setSelectedCoachId(coaches[0].coachId);
    }
  }, [coaches, selectedCoachId]);

  const { data: coachSeats = [], isLoading: loadingSeats } = useQuery({
    queryKey: queryKeys.admin.coachSeats(selectedCoachId),
    queryFn: () => fetchAdminCoachSeats(selectedCoachId),
    enabled: Boolean(selectedCoachId),
  });

  const { data: schedules = [] } = useQuery({
    queryKey: queryKeys.admin.schedules(''),
    queryFn: () => fetchAdminSchedules(),
  });

  useEffect(() => {
    if (!selectedRunId && schedules.length > 0) {
      const scheduled = schedules.find((s) => s.status === 'SCHEDULED') ?? schedules[0];
      setSelectedRunId(scheduled.trainRunId);
    }
  }, [schedules, selectedRunId]);

  const { data: runSeats = [], isLoading: loadingRunSeats } = useQuery({
    queryKey: queryKeys.admin.runSeats(selectedRunId),
    queryFn: () => fetchAdminRunSeats(selectedRunId),
    enabled: Boolean(selectedRunId),
  });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['admin', 'coaches'] });
    queryClient.invalidateQueries({ queryKey: ['admin', 'trains'] });
    queryClient.invalidateQueries({ queryKey: ['admin', 'run-seats'] });
    queryClient.invalidateQueries({ queryKey: ['admin', 'schedules'] });
    queryClient.invalidateQueries({ queryKey: queryKeys.admin.dashboard });
  };

  const resetCoachForm = () => {
    setEditingCoachId(null);
    setCoachCode('');
    setCoachPosition((coaches.length || 0) + 1);
    setGenerateDefaultSeats(true);
  };

  const saveCoachMutation = useMutation({
    mutationFn: () => {
      if (editingCoachId) {
        return updateAdminCoach(editingCoachId, {
          coachCode: coachCode.trim().toUpperCase(),
          classCode,
          coachPosition,
        });
      }
      return createAdminCoach({
        trainId,
        classCode,
        coachCode: coachCode.trim().toUpperCase(),
        coachPosition,
        generateDefaultSeats,
      });
    },
    onSuccess: (c) => {
      setErrorMsg(null);
      setFeedback(
        editingCoachId
          ? `Updated coach ${c.coachCode} on train ${c.trainNumber}.`
          : `Added coach ${c.coachCode} (${c.seatCount} seats) to train ${c.trainNumber}.`
      );
      setSelectedCoachId(c.coachId);
      resetCoachForm();
      invalidate();
    },
    onError: (err: Error) => {
      setFeedback(null);
      setErrorMsg(err.message);
    },
  });

  const addSeatMutation = useMutation({
    mutationFn: () =>
      addAdminCoachSeat(selectedCoachId, {
        seatNumber: newSeatNumber.trim().toUpperCase(),
        rowNumber: newRowNumber,
        columnCode: newColumnCode.trim().toUpperCase(),
        berthType: newBerthType,
        position: newPosition,
      }),
    onSuccess: (s) => {
      setErrorMsg(null);
      setFeedback(`Added seat ${s.seatNumber} (${s.berthType}).`);
      setNewSeatNumber('');
      queryClient.invalidateQueries({ queryKey: queryKeys.admin.coachSeats(selectedCoachId) });
      invalidate();
    },
    onError: (err: Error) => setErrorMsg(err.message),
  });

  const updateSeatMutation = useMutation({
    mutationFn: (seat: AdminSeat & { nextBerth: string; nextPos: string }) =>
      updateAdminCoachSeat(selectedCoachId, seat.seatId, {
        berthType: seat.nextBerth,
        position: seat.nextPos,
      }),
    onSuccess: (s) => {
      setErrorMsg(null);
      setFeedback(`Updated seat ${s.seatNumber} to ${s.berthType} / ${s.position}.`);
      queryClient.invalidateQueries({ queryKey: queryKeys.admin.coachSeats(selectedCoachId) });
    },
    onError: (err: Error) => setErrorMsg(err.message),
  });

  const toggleRunSeatMutation = useMutation({
    mutationFn: ({ runSeatId, isEnabled }: { runSeatId: string; isEnabled: boolean }) =>
      toggleAdminRunSeatStatus(runSeatId, isEnabled),
    onSuccess: (res) => {
      setErrorMsg(null);
      setFeedback(res.message);
      queryClient.invalidateQueries({ queryKey: queryKeys.admin.runSeats(selectedRunId) });
    },
    onError: (err: Error) => setErrorMsg(err.message),
  });

  const startEditCoach = (c: AdminCoach) => {
    setEditingCoachId(c.coachId);
    setTrainId(c.trainId);
    setClassCode(c.classCode);
    setCoachCode(c.coachCode);
    setCoachPosition(c.coachPosition);
    setErrorMsg(null);
  };

  const runSeatCoaches = Array.from(new Set(runSeats.map((rs) => rs.coachCode)));
  const visibleRunSeats =
    runSeatCoachFilter === 'ALL'
      ? runSeats
      : runSeats.filter((rs) => rs.coachCode === runSeatCoachFilter);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
      <div>
        <h2 style={{ fontSize: 'var(--text-2xl)', marginBottom: '4px' }}>
          Coaches, Seats &amp; Run-Seat Maintenance
        </h2>
        <p style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>
          Manage train coaches, physical seats/berth layouts, and enable or disable dated run seats for maintenance.
        </p>
      </div>

      {errorMsg && <ErrorMessage title="Coach / seat action failed" message={errorMsg} />}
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

      {/* Add / Edit Coach */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          saveCoachMutation.mutate();
        }}
        className="surface-card"
        style={{ padding: 'var(--space-5)' }}
      >
        <h3 style={{ fontSize: 'var(--text-base)', marginBottom: 'var(--space-3)' }}>
          {editingCoachId ? 'Edit coach' : 'Add coach to train'}
        </h3>
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))',
            gap: 'var(--space-3)',
            alignItems: 'end',
          }}
        >
          <div>
            <label htmlFor="c-train">Train</label>
            <select
              id="c-train"
              value={trainId}
              disabled={Boolean(editingCoachId)}
              onChange={(e) => setTrainId(e.target.value)}
            >
              {trains.map((t) => (
                <option key={t.trainId} value={t.trainId}>
                  {t.trainNumber} — {t.trainName}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="c-class">Travel class</label>
            <select
              id="c-class"
              value={classCode}
              onChange={(e) => setClassCode(e.target.value)}
            >
              {CLASS_CODES.map((cc) => (
                <option key={cc} value={cc}>
                  {cc}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="c-code">Coach code</label>
            <input
              id="c-code"
              type="text"
              required
              maxLength={8}
              value={coachCode}
              onChange={(e) => setCoachCode(e.target.value.toUpperCase())}
              placeholder="e.g. B4"
            />
          </div>
          <div>
            <label htmlFor="c-pos">Position</label>
            <input
              id="c-pos"
              type="number"
              min={1}
              required
              value={coachPosition}
              onChange={(e) => setCoachPosition(Number(e.target.value))}
            />
          </div>
          {!editingCoachId && (
            <label
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '6px',
                fontSize: 'var(--text-xs)',
                paddingBottom: '8px',
                cursor: 'pointer',
              }}
            >
              <input
                type="checkbox"
                checked={generateDefaultSeats}
                onChange={(e) => setGenerateDefaultSeats(e.target.checked)}
                style={{ width: 'auto' }}
              />
              Auto-generate default seats
            </label>
          )}
          <div style={{ display: 'flex', gap: 'var(--space-2)' }}>
            <Button type="submit" variant="primary" isLoading={saveCoachMutation.isPending}>
              {editingCoachId ? 'Save coach' : 'Add coach'}
            </Button>
            {editingCoachId && (
              <Button type="button" variant="ghost" onClick={resetCoachForm}>
                Cancel
              </Button>
            )}
          </div>
        </div>
      </form>

      {/* Coaches List + Physical Seats */}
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
          <h3 style={{ fontSize: 'var(--text-base)' }}>Coaches ({coaches.length})</h3>
          <select
            aria-label="Filter coaches by train"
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
            Loading coaches...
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
                  <th style={{ padding: '8px 6px' }}>Train</th>
                  <th style={{ padding: '8px 6px' }}>Coach</th>
                  <th style={{ padding: '8px 6px' }}>Class</th>
                  <th style={{ padding: '8px 6px' }}>Pos</th>
                  <th style={{ padding: '8px 6px' }}>Seats</th>
                  <th style={{ padding: '8px 6px' }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {coaches.map((c) => {
                  const isSelected = c.coachId === selectedCoachId;
                  return (
                    <tr
                      key={c.coachId}
                      style={{
                        borderBottom: '1px solid var(--color-border-subtle)',
                        backgroundColor: isSelected ? 'var(--color-bg-subtle)' : undefined,
                      }}
                    >
                      <td style={{ padding: '8px 6px' }}>
                        <strong>{c.trainNumber}</strong> · {c.trainName}
                      </td>
                      <td style={{ padding: '8px 6px', fontFamily: 'var(--font-mono)', fontWeight: 700 }}>
                        {c.coachCode}
                      </td>
                      <td style={{ padding: '8px 6px' }}>
                        <Badge variant="neutral">{c.classCode}</Badge>
                      </td>
                      <td style={{ padding: '8px 6px', fontFamily: 'var(--font-mono)' }}>{c.coachPosition}</td>
                      <td style={{ padding: '8px 6px', fontFamily: 'var(--font-mono)' }}>{c.seatCount}</td>
                      <td style={{ padding: '8px 6px', display: 'flex', gap: 'var(--space-2)' }}>
                        <Button size="sm" variant="secondary" onClick={() => setSelectedCoachId(c.coachId)}>
                          {isSelected ? 'Inspecting' : 'Inspect seats'}
                        </Button>
                        <Button size="sm" variant="ghost" onClick={() => startEditCoach(c)}>
                          Edit
                        </Button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Physical Seats of Selected Coach */}
      {selectedCoachId && (
        <div className="surface-card" style={{ padding: 'var(--space-5)' }}>
          <h3 style={{ fontSize: 'var(--text-base)', marginBottom: 'var(--space-3)' }}>
            Physical seats in selected coach ({coachSeats.length})
          </h3>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              addSeatMutation.mutate();
            }}
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(120px, 1fr))',
              gap: 'var(--space-2)',
              alignItems: 'end',
              marginBottom: 'var(--space-4)',
            }}
          >
            <div>
              <label htmlFor="s-num">Seat number</label>
              <input
                id="s-num"
                type="text"
                required
                value={newSeatNumber}
                onChange={(e) => setNewSeatNumber(e.target.value.toUpperCase())}
                placeholder="e.g. 73"
              />
            </div>
            <div>
              <label htmlFor="s-row">Row</label>
              <input
                id="s-row"
                type="number"
                min={1}
                required
                value={newRowNumber}
                onChange={(e) => setNewRowNumber(Number(e.target.value))}
              />
            </div>
            <div>
              <label htmlFor="s-col">Column</label>
              <input
                id="s-col"
                type="text"
                maxLength={2}
                required
                value={newColumnCode}
                onChange={(e) => setNewColumnCode(e.target.value.toUpperCase())}
              />
            </div>
            <div>
              <label htmlFor="s-berth">Berth type</label>
              <select
                id="s-berth"
                value={newBerthType}
                onChange={(e) => setNewBerthType(e.target.value)}
              >
                {BERTH_TYPES.map((bt) => (
                  <option key={bt} value={bt}>
                    {bt}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="s-pos">Position</label>
              <select
                id="s-pos"
                value={newPosition}
                onChange={(e) => setNewPosition(e.target.value)}
              >
                {SEAT_POSITIONS.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </div>
            <Button type="submit" variant="secondary" isLoading={addSeatMutation.isPending}>
              Add seat
            </Button>
          </form>

          {loadingSeats ? (
            <div style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
              Loading physical seats...
            </div>
          ) : (
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fill, minmax(155px, 1fr))',
                gap: 'var(--space-2)',
              }}
            >
              {coachSeats.map((s) => (
                <div
                  key={s.seatId}
                  style={{
                    border: '1px solid var(--color-border-default)',
                    borderRadius: 'var(--radius-sm)',
                    padding: '8px',
                    fontSize: 'var(--text-xs)',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: '4px',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontWeight: 700 }}>
                    <span style={{ fontFamily: 'var(--font-mono)' }}>Seat {s.seatNumber}</span>
                    <span style={{ color: 'var(--color-text-muted)' }}>R{s.rowNumber}{s.columnCode}</span>
                  </div>
                  <select
                    aria-label={`Berth type for seat ${s.seatNumber}`}
                    value={s.berthType}
                    onChange={(e) =>
                      updateSeatMutation.mutate({
                        ...s,
                        nextBerth: e.target.value,
                        nextPos: s.position,
                      })
                    }
                    style={{ fontSize: '11px', height: '28px', padding: '2px 4px' }}
                  >
                    {BERTH_TYPES.map((bt) => (
                      <option key={bt} value={bt}>
                        {bt}
                      </option>
                    ))}
                  </select>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Dated Run-Seat Maintenance */}
      <div className="surface-card" style={{ padding: 'var(--space-5)' }}>
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: 'var(--space-3)',
            flexWrap: 'wrap',
            marginBottom: 'var(--space-4)',
          }}
        >
          <div>
            <h3 style={{ fontSize: 'var(--text-base)' }}>Run-seat maintenance</h3>
            <p style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
              Disable or re-enable individual seats on a scheduled train run without modifying master coaches.
            </p>
          </div>
          <div style={{ display: 'flex', gap: 'var(--space-2)', flexWrap: 'wrap' }}>
            <select
              aria-label="Select scheduled train run"
              value={selectedRunId}
              onChange={(e) => {
                setSelectedRunId(e.target.value);
                setRunSeatCoachFilter('ALL');
              }}
              style={{ width: '260px' }}
            >
              {schedules.map((run) => (
                <option key={run.trainRunId} value={run.trainRunId}>
                  {run.serviceDate} · {run.trainNumber} ({run.status})
                </option>
              ))}
            </select>
            <select
              aria-label="Filter run seats by coach"
              value={runSeatCoachFilter}
              onChange={(e) => setRunSeatCoachFilter(e.target.value)}
              style={{ width: '130px' }}
            >
              <option value="ALL">All coaches</option>
              {runSeatCoaches.map((cc) => (
                <option key={cc} value={cc}>
                  Coach {cc}
                </option>
              ))}
            </select>
          </div>
        </div>

        {loadingRunSeats ? (
          <div style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
            Loading run seats...
          </div>
        ) : visibleRunSeats.length === 0 ? (
          <div style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
            No run seats found for the selected run.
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
                  <th style={{ padding: '8px 6px' }}>Coach</th>
                  <th style={{ padding: '8px 6px' }}>Seat</th>
                  <th style={{ padding: '8px 6px' }}>Class</th>
                  <th style={{ padding: '8px 6px' }}>Berth</th>
                  <th style={{ padding: '8px 6px' }}>Active Allocations</th>
                  <th style={{ padding: '8px 6px' }}>Status</th>
                  <th style={{ padding: '8px 6px' }}>Action</th>
                </tr>
              </thead>
              <tbody>
                {visibleRunSeats.slice(0, 80).map((rs) => (
                  <tr key={rs.runSeatId} style={{ borderBottom: '1px solid var(--color-border-subtle)' }}>
                    <td style={{ padding: '8px 6px', fontFamily: 'var(--font-mono)', fontWeight: 600 }}>
                      {rs.coachCode}
                    </td>
                    <td style={{ padding: '8px 6px', fontFamily: 'var(--font-mono)' }}>{rs.seatNumber}</td>
                    <td style={{ padding: '8px 6px' }}>{rs.classCode}</td>
                    <td style={{ padding: '8px 6px' }}>{rs.berthType}</td>
                    <td style={{ padding: '8px 6px', fontFamily: 'var(--font-mono)' }}>
                      {rs.activeAllocationsCount}
                    </td>
                    <td style={{ padding: '8px 6px' }}>
                      <Badge variant={rs.isEnabled ? 'available' : 'disabled'}>
                        {rs.isEnabled ? 'ENABLED' : 'DISABLED'}
                      </Badge>
                    </td>
                    <td style={{ padding: '8px 6px' }}>
                      <Button
                        size="sm"
                        variant={rs.isEnabled ? 'ghost' : 'secondary'}
                        isLoading={toggleRunSeatMutation.isPending}
                        onClick={() =>
                          toggleRunSeatMutation.mutate({
                            runSeatId: rs.runSeatId,
                            isEnabled: !rs.isEnabled,
                          })
                        }
                      >
                        {rs.isEnabled ? 'Disable' : 'Enable'}
                      </Button>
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
