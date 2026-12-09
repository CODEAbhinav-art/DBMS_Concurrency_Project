import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  createAdminTrain,
  fetchAdminTrains,
  toggleAdminTrainStatus,
  updateAdminTrain,
} from '../../api/admin';
import { queryKeys } from '../../api/queryKeys';
import type { AdminTrain } from '../../types/admin';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { ErrorMessage } from '../../components/ui/ErrorMessage';

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

export const AdminTrainsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState('');
  const [editingId, setEditingId] = useState<string | null>(null);
  const [trainNumber, setTrainNumber] = useState('');
  const [trainName, setTrainName] = useState('');
  const [trainType, setTrainType] = useState('SUPERFAST');
  const [isActive, setIsActive] = useState(true);
  const [operatingDays, setOperatingDays] = useState<number[]>([0, 1, 2, 3, 4, 5, 6]);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const { data: trains = [], isLoading } = useQuery({
    queryKey: queryKeys.admin.trains(search),
    queryFn: () => fetchAdminTrains(search),
  });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['admin', 'trains'] });
    queryClient.invalidateQueries({ queryKey: queryKeys.admin.dashboard });
  };

  const resetForm = () => {
    setEditingId(null);
    setTrainNumber('');
    setTrainName('');
    setTrainType('SUPERFAST');
    setIsActive(true);
    setOperatingDays([0, 1, 2, 3, 4, 5, 6]);
  };

  const saveMutation = useMutation({
    mutationFn: () => {
      const payload = { trainNumber, trainName, trainType, isActive, operatingDays };
      return editingId ? updateAdminTrain(editingId, payload) : createAdminTrain(payload);
    },
    onSuccess: (t) => {
      setErrorMsg(null);
      setFeedback(editingId ? `Updated train ${t.trainNumber}.` : `Added train ${t.trainNumber}.`);
      resetForm();
      invalidate();
    },
    onError: (err: Error) => {
      setFeedback(null);
      setErrorMsg(err.message);
    },
  });

  const toggleMutation = useMutation({
    mutationFn: ({ id, nextActive }: { id: string; nextActive: boolean }) =>
      toggleAdminTrainStatus(id, nextActive),
    onSuccess: (t) => {
      setErrorMsg(null);
      setFeedback(`Train ${t.trainNumber} is now ${t.isActive ? 'active' : 'inactive'}.`);
      invalidate();
    },
    onError: (err: Error) => setErrorMsg(err.message),
  });

  const toggleDay = (day: number) => {
    setOperatingDays((prev) =>
      prev.includes(day) ? prev.filter((d) => d !== day) : [...prev, day].sort((a, b) => a - b)
    );
  };

  const startEdit = (t: AdminTrain) => {
    setEditingId(t.trainId);
    setTrainNumber(t.trainNumber);
    setTrainName(t.trainName);
    setTrainType(t.trainType);
    setIsActive(t.isActive);
    setOperatingDays(t.operatingDays);
    setErrorMsg(null);
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
      <div>
        <h2 style={{ fontSize: 'var(--text-2xl)', marginBottom: '4px' }}>Manage Trains</h2>
        <p style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>
          Permanent master train records and operating days of the week.
        </p>
      </div>

      {errorMsg && <ErrorMessage title="Train operation failed" message={errorMsg} />}
      {feedback && (
        <div className="surface-card" style={{ padding: 'var(--space-3) var(--space-4)', borderColor: 'var(--color-status-confirmed-border)', backgroundColor: 'var(--color-status-confirmed-bg)', color: 'var(--color-status-confirmed-text)', fontSize: 'var(--text-sm)' }}>
          {feedback}
        </div>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          saveMutation.mutate();
        }}
        className="surface-card"
        style={{ padding: 'var(--space-5)' }}
      >
        <h3 style={{ fontSize: 'var(--text-base)', marginBottom: 'var(--space-3)' }}>
          {editingId ? 'Edit train' : 'Add train'}
        </h3>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: 'var(--space-3)', alignItems: 'end', marginBottom: 'var(--space-3)' }}>
          <div>
            <label htmlFor="tr-num">Train number</label>
            <input id="tr-num" type="text" required value={trainNumber} onChange={(e) => setTrainNumber(e.target.value.toUpperCase())} placeholder="e.g. 12999" />
          </div>
          <div>
            <label htmlFor="tr-name">Train name</label>
            <input id="tr-name" type="text" required value={trainName} onChange={(e) => setTrainName(e.target.value)} placeholder="Sabarmati Express" />
          </div>
          <div>
            <label htmlFor="tr-type">Train type</label>
            <select id="tr-type" value={trainType} onChange={(e) => setTrainType(e.target.value)}>
              <option value="RAJDHANI">RAJDHANI</option>
              <option value="SHATABDI">SHATABDI</option>
              <option value="SUPERFAST">SUPERFAST</option>
              <option value="EXPRESS">EXPRESS</option>
            </select>
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 'var(--space-3)' }}>
          <div style={{ display: 'flex', gap: 'var(--space-2)', alignItems: 'center', flexWrap: 'wrap' }}>
            <span style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>Runs on:</span>
            {WEEKDAYS.map((label, idx) => {
              const checked = operatingDays.includes(idx);
              return (
                <button
                  key={label}
                  type="button"
                  onClick={() => toggleDay(idx)}
                  style={{
                    padding: '4px 8px',
                    borderRadius: 'var(--radius-md)',
                    border: checked ? '1px solid var(--color-accent-primary)' : '1px solid var(--color-border-default)',
                    backgroundColor: checked ? 'var(--color-accent-primary-subtle)' : 'var(--color-bg-base)',
                    color: checked ? 'var(--color-accent-primary)' : 'var(--color-text-secondary)',
                    fontSize: 'var(--text-xs)',
                    fontWeight: 600,
                    cursor: 'pointer',
                  }}
                >
                  {label}
                </button>
              );
            })}
          </div>

          <div style={{ display: 'flex', gap: 'var(--space-2)' }}>
            <Button type="submit" variant="primary" isLoading={saveMutation.isPending}>
              {editingId ? 'Save changes' : 'Add train'}
            </Button>
            {editingId && (
              <Button type="button" variant="ghost" onClick={resetForm}>
                Cancel
              </Button>
            )}
          </div>
        </div>
      </form>

      <div className="surface-card" style={{ padding: 'var(--space-5)' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 'var(--space-4)', gap: 'var(--space-3)', flexWrap: 'wrap' }}>
          <h3 style={{ fontSize: 'var(--text-base)' }}>Trains ({trains.length})</h3>
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by number or name..."
            style={{ width: '250px' }}
          />
        </div>

        {isLoading ? (
          <div style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>Loading trains...</div>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 'var(--text-xs)' }}>
              <thead>
                <tr style={{ borderBottom: '1px solid var(--color-border-default)', textAlign: 'left', color: 'var(--color-text-secondary)' }}>
                  <th style={{ padding: '8px' }}>Number</th>
                  <th style={{ padding: '8px' }}>Train Name</th>
                  <th style={{ padding: '8px' }}>Type</th>
                  <th style={{ padding: '8px' }}>Weekdays</th>
                  <th style={{ padding: '8px' }}>Routes / Coaches</th>
                  <th style={{ padding: '8px' }}>Status</th>
                  <th style={{ padding: '8px', textAlign: 'right' }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {trains.map((t) => (
                  <tr key={t.trainId} style={{ borderBottom: '1px solid var(--color-border-muted)' }}>
                    <td className="font-mono" style={{ padding: '8px', fontWeight: 700 }}>{t.trainNumber}</td>
                    <td style={{ padding: '8px', fontWeight: 500 }}>{t.trainName}</td>
                    <td style={{ padding: '8px' }}><Badge variant="neutral">{t.trainType}</Badge></td>
                    <td className="font-mono" style={{ padding: '8px' }}>
                      {t.operatingDays.length === 7 ? 'Daily' : t.operatingDays.map((d) => WEEKDAYS[d]).join(', ')}
                    </td>
                    <td className="font-mono" style={{ padding: '8px' }}>{t.routeCount} routes · {t.coachCount} coaches</td>
                    <td style={{ padding: '8px' }}>
                      <Badge variant={t.isActive ? 'confirmed' : 'cancelled'}>
                        {t.isActive ? 'ACTIVE' : 'INACTIVE'}
                      </Badge>
                    </td>
                    <td style={{ padding: '8px', textAlign: 'right' }}>
                      <div style={{ display: 'inline-flex', gap: 'var(--space-2)' }}>
                        <Button size="sm" variant="secondary" onClick={() => startEdit(t)}>Edit</Button>
                        <Button
                          size="sm"
                          variant={t.isActive ? 'ghost' : 'secondary'}
                          onClick={() => toggleMutation.mutate({ id: t.trainId, nextActive: !t.isActive })}
                        >
                          {t.isActive ? 'Deactivate' : 'Activate'}
                        </Button>
                      </div>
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
