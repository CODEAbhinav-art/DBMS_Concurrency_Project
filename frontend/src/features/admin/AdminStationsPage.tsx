import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  createAdminStation,
  fetchAdminStations,
  toggleAdminStationStatus,
  updateAdminStation,
} from '../../api/admin';
import { queryKeys } from '../../api/queryKeys';
import type { AdminStation } from '../../types/admin';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { ErrorMessage } from '../../components/ui/ErrorMessage';

export const AdminStationsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState('');
  const [editingId, setEditingId] = useState<string | null>(null);
  const [stationCode, setStationCode] = useState('');
  const [stationName, setStationName] = useState('');
  const [city, setCity] = useState('');
  const [stateName, setStateName] = useState('');
  const [isActive, setIsActive] = useState(true);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const { data: stations = [], isLoading } = useQuery({
    queryKey: queryKeys.admin.stations(search),
    queryFn: () => fetchAdminStations(search),
  });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['admin', 'stations'] });
    queryClient.invalidateQueries({ queryKey: queryKeys.stations });
    queryClient.invalidateQueries({ queryKey: queryKeys.admin.dashboard });
  };

  const resetForm = () => {
    setEditingId(null);
    setStationCode('');
    setStationName('');
    setCity('');
    setStateName('');
    setIsActive(true);
  };

  const saveMutation = useMutation({
    mutationFn: () => {
      const payload = { stationCode, stationName, city, state: stateName, isActive };
      return editingId ? updateAdminStation(editingId, payload) : createAdminStation(payload);
    },
    onSuccess: (st) => {
      setErrorMsg(null);
      setFeedback(editingId ? `Updated station ${st.stationCode}.` : `Added station ${st.stationCode}.`);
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
      toggleAdminStationStatus(id, nextActive),
    onSuccess: (st) => {
      setErrorMsg(null);
      setFeedback(`Station ${st.stationCode} is now ${st.isActive ? 'active' : 'inactive'}.`);
      invalidate();
    },
    onError: (err: Error) => setErrorMsg(err.message),
  });

  const startEdit = (s: AdminStation) => {
    setEditingId(s.stationId);
    setStationCode(s.stationCode);
    setStationName(s.stationName);
    setCity(s.city);
    setStateName(s.state);
    setIsActive(s.isActive);
    setErrorMsg(null);
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
      <div>
        <h2 style={{ fontSize: 'var(--text-2xl)', marginBottom: '4px' }}>Manage Stations</h2>
        <p style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>
          Maintain railway station master codes. Referenced stations are deactivated safely rather than deleted.
        </p>
      </div>

      {errorMsg && <ErrorMessage title="Station validation error" message={errorMsg} />}
      {feedback && (
        <div className="surface-card" style={{ padding: 'var(--space-3) var(--space-4)', borderColor: 'var(--color-status-confirmed-border)', backgroundColor: 'var(--color-status-confirmed-bg)', color: 'var(--color-status-confirmed-text)', fontSize: 'var(--text-sm)' }}>
          {feedback}
        </div>
      )}

      {/* Add / Edit Form */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          saveMutation.mutate();
        }}
        className="surface-card"
        style={{ padding: 'var(--space-5)' }}
      >
        <h3 style={{ fontSize: 'var(--text-base)', marginBottom: 'var(--space-3)' }}>
          {editingId ? 'Edit station' : 'Add station'}
        </h3>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: 'var(--space-3)', alignItems: 'end' }}>
          <div>
            <label htmlFor="st-code">Station code</label>
            <input id="st-code" type="text" required maxLength={10} value={stationCode} onChange={(e) => setStationCode(e.target.value.toUpperCase())} placeholder="e.g. ADI" />
          </div>
          <div>
            <label htmlFor="st-name">Station name</label>
            <input id="st-name" type="text" required value={stationName} onChange={(e) => setStationName(e.target.value)} placeholder="Ahmedabad Junction" />
          </div>
          <div>
            <label htmlFor="st-city">City</label>
            <input id="st-city" type="text" required value={city} onChange={(e) => setCity(e.target.value)} placeholder="Ahmedabad" />
          </div>
          <div>
            <label htmlFor="st-state">State</label>
            <input id="st-state" type="text" required value={stateName} onChange={(e) => setStateName(e.target.value)} placeholder="Gujarat" />
          </div>
          <div style={{ display: 'flex', gap: 'var(--space-2)' }}>
            <Button type="submit" variant="primary" isLoading={saveMutation.isPending}>
              {editingId ? 'Save changes' : 'Add station'}
            </Button>
            {editingId && (
              <Button type="button" variant="ghost" onClick={resetForm}>
                Cancel
              </Button>
            )}
          </div>
        </div>
      </form>

      {/* Station Table */}
      <div className="surface-card" style={{ padding: 'var(--space-5)' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 'var(--space-4)', gap: 'var(--space-3)', flexWrap: 'wrap' }}>
          <h3 style={{ fontSize: 'var(--text-base)' }}>Stations ({stations.length})</h3>
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by code, name, or city..."
            style={{ width: '260px' }}
          />
        </div>

        {isLoading ? (
          <div style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>Loading stations...</div>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 'var(--text-xs)' }}>
              <thead>
                <tr style={{ borderBottom: '1px solid var(--color-border-default)', textAlign: 'left', color: 'var(--color-text-secondary)' }}>
                  <th style={{ padding: '8px' }}>Code</th>
                  <th style={{ padding: '8px' }}>Station Name</th>
                  <th style={{ padding: '8px' }}>City / State</th>
                  <th style={{ padding: '8px' }}>Route Refs</th>
                  <th style={{ padding: '8px' }}>Status</th>
                  <th style={{ padding: '8px', textAlign: 'right' }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {stations.map((s) => (
                  <tr key={s.stationId} style={{ borderBottom: '1px solid var(--color-border-muted)' }}>
                    <td className="font-mono" style={{ padding: '8px', fontWeight: 700 }}>{s.stationCode}</td>
                    <td style={{ padding: '8px', fontWeight: 500 }}>{s.stationName}</td>
                    <td style={{ padding: '8px' }}>{s.city}, {s.state}</td>
                    <td className="font-mono" style={{ padding: '8px' }}>{s.routeStopCount}</td>
                    <td style={{ padding: '8px' }}>
                      <Badge variant={s.isActive ? 'confirmed' : 'cancelled'}>
                        {s.isActive ? 'ACTIVE' : 'INACTIVE'}
                      </Badge>
                    </td>
                    <td style={{ padding: '8px', textAlign: 'right' }}>
                      <div style={{ display: 'inline-flex', gap: 'var(--space-2)' }}>
                        <Button size="sm" variant="secondary" onClick={() => startEdit(s)}>Edit</Button>
                        <Button
                          size="sm"
                          variant={s.isActive ? 'ghost' : 'secondary'}
                          onClick={() => {
                            if (
                              s.isActive &&
                              s.routeStopCount > 0 &&
                              !window.confirm(`Station ${s.stationCode} is used in ${s.routeStopCount} route stop(s). Deactivate it?`)
                            ) {
                              return;
                            }
                            toggleMutation.mutate({ id: s.stationId, nextActive: !s.isActive });
                          }}
                        >
                          {s.isActive ? 'Deactivate' : 'Activate'}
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
