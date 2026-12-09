import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { fetchAdminFares, updateAdminFare } from '../../api/admin';
import { queryKeys } from '../../api/queryKeys';
import type { AdminFareRule } from '../../types/admin';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { ErrorMessage } from '../../components/ui/ErrorMessage';
import { formatCurrency } from '../../lib/formatters';

export const AdminFaresPage: React.FC = () => {
  const queryClient = useQueryClient();

  const { data: fares = [], isLoading } = useQuery({
    queryKey: queryKeys.admin.fares,
    queryFn: fetchAdminFares,
  });

  const [editingRule, setEditingRule] = useState<AdminFareRule | null>(null);
  const [baseFare, setBaseFare] = useState<number>(0);
  const [farePerKm, setFarePerKm] = useState<number>(0);
  const [reservationCharge, setReservationCharge] = useState<number>(0);
  const [serviceCharge, setServiceCharge] = useState<number>(0);
  const [effectiveFrom, setEffectiveFrom] = useState<string>('');
  const [effectiveUntil, setEffectiveUntil] = useState<string>('');
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const startEdit = (rule: AdminFareRule) => {
    setEditingRule(rule);
    setBaseFare(Number(rule.baseFare));
    setFarePerKm(Number(rule.farePerKm));
    setReservationCharge(Number(rule.reservationCharge));
    setServiceCharge(Number(rule.serviceCharge));
    setEffectiveFrom(rule.effectiveFrom);
    setEffectiveUntil(rule.effectiveUntil ?? '');
    setErrorMsg(null);
  };

  const saveMutation = useMutation({
    mutationFn: () => {
      if (!editingRule) throw new Error('No fare rule selected');
      return updateAdminFare(editingRule.fareRuleId, {
        baseFare,
        farePerKm,
        reservationCharge,
        serviceCharge,
        effectiveFrom,
        effectiveUntil: effectiveUntil.trim() ? effectiveUntil.trim() : null,
      });
    },
    onSuccess: (updated) => {
      setErrorMsg(null);
      setFeedback(
        `Updated fare rule for ${updated.classCode} (${updated.className}). Existing bookings retain their original snapshot.`
      );
      setEditingRule(null);
      queryClient.invalidateQueries({ queryKey: queryKeys.admin.fares });
    },
    onError: (err: Error) => {
      setFeedback(null);
      setErrorMsg(err.message);
    },
  });

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)' }}>
      <div>
        <h2 style={{ fontSize: 'var(--text-2xl)', marginBottom: '4px' }}>Fare Rules</h2>
        <p style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>
          Configure base fare, per-km distance rate, reservation charge, and service fee per travel class.
          Existing confirmed or held bookings keep their booked fare snapshot.
        </p>
      </div>

      {errorMsg && <ErrorMessage title="Fare update failed" message={errorMsg} />}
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

      {editingRule && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            saveMutation.mutate();
          }}
          className="surface-card"
          style={{ padding: 'var(--space-5)' }}
        >
          <h3 style={{ fontSize: 'var(--text-base)', marginBottom: 'var(--space-3)' }}>
            Edit fare rule · {editingRule.classCode} ({editingRule.className})
          </h3>
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(145px, 1fr))',
              gap: 'var(--space-3)',
              alignItems: 'end',
            }}
          >
            <div>
              <label htmlFor="f-base">Base fare (INR)</label>
              <input
                id="f-base"
                type="number"
                step="0.01"
                min={0}
                required
                value={baseFare}
                onChange={(e) => setBaseFare(Number(e.target.value))}
              />
            </div>
            <div>
              <label htmlFor="f-km">Rate per km (INR)</label>
              <input
                id="f-km"
                type="number"
                step="0.01"
                min={0}
                required
                value={farePerKm}
                onChange={(e) => setFarePerKm(Number(e.target.value))}
              />
            </div>
            <div>
              <label htmlFor="f-res">Reservation charge</label>
              <input
                id="f-res"
                type="number"
                step="0.01"
                min={0}
                required
                value={reservationCharge}
                onChange={(e) => setReservationCharge(Number(e.target.value))}
              />
            </div>
            <div>
              <label htmlFor="f-svc">Service charge</label>
              <input
                id="f-svc"
                type="number"
                step="0.01"
                min={0}
                required
                value={serviceCharge}
                onChange={(e) => setServiceCharge(Number(e.target.value))}
              />
            </div>
            <div>
              <label htmlFor="f-from">Effective from</label>
              <input
                id="f-from"
                type="date"
                required
                value={effectiveFrom}
                onChange={(e) => setEffectiveFrom(e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="f-until">Effective until</label>
              <input
                id="f-until"
                type="date"
                value={effectiveUntil}
                onChange={(e) => setEffectiveUntil(e.target.value)}
              />
            </div>
            <div style={{ display: 'flex', gap: 'var(--space-2)' }}>
              <Button type="submit" variant="primary" isLoading={saveMutation.isPending}>
                Save fare
              </Button>
              <Button type="button" variant="ghost" onClick={() => setEditingRule(null)}>
                Cancel
              </Button>
            </div>
          </div>
        </form>
      )}

      <div className="surface-card" style={{ padding: 'var(--space-5)' }}>
        <h3 style={{ fontSize: 'var(--text-base)', marginBottom: 'var(--space-3)' }}>
          Configured class fare rules ({fares.length})
        </h3>
        {isLoading ? (
          <div style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-secondary)' }}>
            Loading fare rules...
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
                  <th style={{ padding: '8px 6px' }}>Class</th>
                  <th style={{ padding: '8px 6px' }}>Base Fare</th>
                  <th style={{ padding: '8px 6px' }}>Per Km</th>
                  <th style={{ padding: '8px 6px' }}>Reservation</th>
                  <th style={{ padding: '8px 6px' }}>Service</th>
                  <th style={{ padding: '8px 6px' }}>Sample 500km (1 pax)</th>
                  <th style={{ padding: '8px 6px' }}>Effective From</th>
                  <th style={{ padding: '8px 6px' }}>Action</th>
                </tr>
              </thead>
              <tbody>
                {fares.map((f) => {
                  const base = Number(f.baseFare);
                  const perKm = Number(f.farePerKm);
                  const resFee = Number(f.reservationCharge);
                  const svcFee = Number(f.serviceCharge);
                  const sampleTotal = base + 500 * perKm + resFee + svcFee;
                  return (
                    <tr key={f.fareRuleId} style={{ borderBottom: '1px solid var(--color-border-subtle)' }}>
                      <td style={{ padding: '10px 6px' }}>
                        <Badge variant="neutral">{f.classCode}</Badge>{' '}
                        <span style={{ color: 'var(--color-text-secondary)' }}>{f.className}</span>
                      </td>
                      <td style={{ padding: '10px 6px', fontFamily: 'var(--font-mono)' }}>
                        {formatCurrency(base)}
                      </td>
                      <td style={{ padding: '10px 6px', fontFamily: 'var(--font-mono)' }}>
                        INR {perKm.toFixed(2)}/km
                      </td>
                      <td style={{ padding: '10px 6px', fontFamily: 'var(--font-mono)' }}>
                        {formatCurrency(resFee)}
                      </td>
                      <td style={{ padding: '10px 6px', fontFamily: 'var(--font-mono)' }}>
                        {formatCurrency(svcFee)}
                      </td>
                      <td style={{ padding: '10px 6px', fontFamily: 'var(--font-mono)', fontWeight: 600 }}>
                        {formatCurrency(sampleTotal)}
                      </td>
                      <td style={{ padding: '10px 6px', fontFamily: 'var(--font-mono)' }}>
                        {f.effectiveFrom}
                        {f.effectiveUntil ? ` → ${f.effectiveUntil}` : ''}
                      </td>
                      <td style={{ padding: '10px 6px' }}>
                        <Button size="sm" variant="secondary" onClick={() => startEdit(f)}>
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
    </div>
  );
};
