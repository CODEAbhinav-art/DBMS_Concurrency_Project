import React, { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { useAuth } from '../../context/AuthContext';
import { runConcurrencySimulation } from '../../api/concurrency';
import type {
  ConcurrencyStrategy,
  SimulationMode,
} from '../../types';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { ErrorMessage } from '../../components/ui/ErrorMessage';

export const ConcurrencyLabPage: React.FC = () => {
  const { user, openAuthModal } = useAuth();
  const [mode, setMode] = useState<SimulationMode>('hot_seat');
  const [strategy, setStrategy] = useState<ConcurrencyStrategy>('select_for_update');
  const [concurrency, setConcurrency] = useState<number>(50);
  const [seatCount, setSeatCount] = useState<number>(1);

  const mutation = useMutation({
    mutationFn: runConcurrencySimulation,
  });

  if (!user) {
    return (
      <section>
        <h1 style={{ marginBottom: 'var(--space-2)' }}>Concurrency &amp; isolation lab</h1>
        <div className="surface-card" style={{ padding: 'var(--space-8)', textAlign: 'center', marginTop: 'var(--space-4)' }}>
          <h2 style={{ fontSize: 'var(--text-lg)', marginBottom: 'var(--space-2)' }}>Sign in required</h2>
          <p style={{ color: 'var(--color-text-secondary)', fontSize: 'var(--text-sm)', marginBottom: 'var(--space-5)' }}>
            Sign in or create an account to dispatch live multi-threaded PostgreSQL contention experiments.
          </p>
          <div style={{ display: 'flex', justifyContent: 'center', gap: 'var(--space-3)' }}>
            <Button variant="primary" onClick={() => openAuthModal('login')}>Sign in</Button>
            <Button variant="secondary" onClick={() => openAuthModal('register')}>Create account</Button>
          </div>
        </div>
      </section>
    );
  }

  const handleRun = (e: React.FormEvent) => {
    e.preventDefault();
    const effectiveSeats = mode === 'hot_seat' || mode === 'idempotency_storm' ? 1 : seatCount;
    mutation.mutate({
      mode,
      strategy,
      concurrency,
      seatCount: effectiveSeats,
    });
  };

  return (
    <section>
      <div style={{ marginBottom: 'var(--space-6)' }}>
        <h1 style={{ marginBottom: 'var(--space-1)' }}>Concurrency &amp; isolation lab</h1>
        <p style={{ color: 'var(--color-text-secondary)', fontSize: 'var(--text-sm)' }}>
          Dispatch real multi-threaded PostgreSQL 17 contention experiments synchronized via <span className="font-mono">threading.Barrier</span> and verify zero double-allocations.
        </p>
      </div>

      {/* Configuration Form */}
      <form
        onSubmit={handleRun}
        className="surface-card"
        style={{
          padding: 'var(--space-5) var(--space-6)',
          marginBottom: 'var(--space-6)',
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))',
          gap: 'var(--space-4)',
          alignItems: 'end',
        }}
      >
        <div>
          <label htmlFor="lab-mode">Experiment mode</label>
          <select
            id="lab-mode"
            value={mode}
            onChange={(e) => {
              const next = e.target.value as SimulationMode;
              setMode(next);
              if (next === 'hot_seat') setSeatCount(1);
              if (next === 'compare_strategies' && seatCount === 1) setSeatCount(1);
            }}
          >
            <option value="hot_seat">Single Hot-Seat Race (1 seat)</option>
            <option value="idempotency_storm">Idempotency Retry Storm (Shared Key)</option>
            <option value="compare_strategies">Compare All 3 PG Strategies</option>
          </select>
        </div>

        <div>
          <label htmlFor="lab-strategy">Locking / Isolation strategy</label>
          <select
            id="lab-strategy"
            value={strategy}
            disabled={mode === 'compare_strategies'}
            onChange={(e) => setStrategy(e.target.value as ConcurrencyStrategy)}
          >
            <option value="select_for_update">READ COMMITTED + SELECT FOR UPDATE</option>
            <option value="conditional_update">READ COMMITTED + Conditional UPDATE</option>
            <option value="serializable">SERIALIZABLE + Bounded Retry</option>
          </select>
        </div>

        <div>
          <label htmlFor="lab-concurrency">Concurrent threads</label>
          <select
            id="lab-concurrency"
            value={concurrency}
            onChange={(e) => setConcurrency(Number(e.target.value))}
          >
            <option value={10}>10 threads</option>
            <option value={25}>25 threads</option>
            <option value={50}>50 threads</option>
          </select>
        </div>

        {mode === 'compare_strategies' && (
          <div>
            <label htmlFor="lab-seats">Contested seats pool</label>
            <select
              id="lab-seats"
              value={seatCount}
              onChange={(e) => setSeatCount(Number(e.target.value))}
            >
              <option value={1}>1 Hot Seat (Max Contention)</option>
              <option value={5}>5 Seats (Moderate Contention)</option>
              <option value={20}>20 Seats (Low Contention)</option>
            </select>
          </div>
        )}

        <div>
          <Button type="submit" variant="primary" isLoading={mutation.isPending} style={{ width: '100%' }}>
            {mutation.isPending ? 'Running PostgreSQL contention...' : 'Run live experiment'}
          </Button>
        </div>
      </form>

      {mutation.isError && (
        <div style={{ marginBottom: 'var(--space-6)' }}>
          <ErrorMessage
            title="Experiment execution failed"
            message={mutation.error instanceof Error ? mutation.error.message : 'Backend error'}
          />
        </div>
      )}

      {/* Results */}
      {mutation.data && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-6)' }}>
          {/* Invariant Banner */}
          <div className="surface-card" style={{ padding: 'var(--space-5)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 'var(--space-3)' }}>
            <div>
              <div className="font-mono" style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
                {mutation.data.databaseEngine}
              </div>
              <div style={{ fontSize: 'var(--text-sm)', color: 'var(--color-text-primary)', marginTop: '2px' }}>
                {mutation.data.isolationNote}
              </div>
            </div>
            <Badge variant={mutation.data.invariantPassed ? 'confirmed' : 'expired'}>
              {mutation.data.invariantPassed ? 'INVARIANT VERIFIED: 0 DOUBLE BOOKINGS' : 'INVARIANT FAILURE'}
            </Badge>
          </div>

          {/* Strategy Comparison Table */}
          <div className="surface-card" style={{ padding: 'var(--space-5)', overflowX: 'auto' }}>
            <h2 style={{ fontSize: 'var(--text-lg)', marginBottom: 'var(--space-3)' }}>
              Measured PostgreSQL results
            </h2>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 'var(--text-xs)' }}>
              <thead>
                <tr style={{ borderBottom: '1px solid var(--color-border-default)', textAlign: 'left', color: 'var(--color-text-secondary)' }}>
                  <th style={{ padding: '8px' }}>Strategy</th>
                  <th style={{ padding: '8px' }}>201 Created</th>
                  <th style={{ padding: '8px' }}>Unique Bookings</th>
                  <th style={{ padding: '8px' }}>409 Conflicts</th>
                  <th style={{ padding: '8px' }}>Retries</th>
                  <th style={{ padding: '8px' }}>Throughput</th>
                  <th style={{ padding: '8px' }}>p50 / p95 / p99 (ms)</th>
                  <th style={{ padding: '8px' }}>Dup Active</th>
                </tr>
              </thead>
              <tbody>
                {mutation.data.results.map((r) => (
                  <tr key={r.strategy} style={{ borderBottom: '1px solid var(--color-border-muted)' }}>
                    <td style={{ padding: '8px', fontWeight: 'var(--weight-semibold)' }}>{r.strategyLabel}</td>
                    <td className="font-mono" style={{ padding: '8px', color: 'var(--color-status-confirmed-fg)' }}>{r.successCount}</td>
                    <td className="font-mono" style={{ padding: '8px', fontWeight: 'var(--weight-bold)' }}>{r.uniqueReservationsCreated}</td>
                    <td className="font-mono" style={{ padding: '8px', color: 'var(--color-status-held-text)' }}>{r.conflictCount}</td>
                    <td className="font-mono" style={{ padding: '8px' }}>{r.totalRetries}</td>
                    <td className="font-mono" style={{ padding: '8px' }}>{r.throughputRps} req/s</td>
                    <td className="font-mono" style={{ padding: '8px' }}>{r.p50Ms} / {r.p95Ms} / {r.p99Ms}</td>
                    <td className="font-mono" style={{ padding: '8px', color: r.duplicateActiveReservations === 0 ? 'var(--color-status-confirmed-fg)' : 'var(--color-status-expired-text)' }}>
                      {r.duplicateActiveReservations}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Per-Strategy Latency Bar & Thread Sample */}
          {mutation.data.results.map((r) => {
            const maxLat = Math.max(r.maxMs, 1);
            return (
              <div key={r.strategy} className="surface-card" style={{ padding: 'var(--space-5)' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 'var(--space-2)', marginBottom: 'var(--space-4)' }}>
                  <div>
                    <h3 style={{ fontSize: 'var(--text-base)' }}>{r.strategyLabel}</h3>
                    <div className="font-mono" style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
                      Wall time: {r.wallTimeMs} ms · Min: {r.minMs} ms · Max: {r.maxMs} ms
                      {r.winnerRef ? ` · Winner Ref: ${r.winnerRef}` : ''}
                    </div>
                  </div>
                  <Badge variant="confirmed">
                    {r.uniqueReservationsCreated} Unique / {r.conflictCount} Rejected
                  </Badge>
                </div>

                {/* Lightweight CSS Latency Bars (First 25 Threads) */}
                <div style={{ fontSize: 'var(--text-xs)', fontWeight: 'var(--weight-medium)', color: 'var(--color-text-secondary)', marginBottom: 'var(--space-2)' }}>
                  Worker thread latency &amp; outcome sample (showing {r.threadSample.length} of {r.totalRequests} concurrent PostgreSQL sessions):
                </div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                  {r.threadSample.map((t) => {
                    const widthPct = Math.max(4, Math.round((t.latencyMs / maxLat) * 100));
                    const barColor =
                      t.outcome === 'SUCCESS'
                        ? 'var(--color-accent-secondary)'
                        : t.outcome === 'CONFLICT'
                          ? 'var(--color-accent-primary)'
                          : 'var(--color-status-expired-fg)';
                    return (
                      <div key={t.workerIndex} style={{ display: 'grid', gridTemplateColumns: '68px 92px 1fr 110px', gap: '8px', alignItems: 'center', fontSize: '11px' }}>
                        <span className="font-mono" style={{ color: 'var(--color-text-secondary)' }}>Thread #{t.workerIndex}</span>
                        <span
                          className="font-mono"
                          style={{
                            color: t.outcome === 'SUCCESS' ? 'var(--color-status-confirmed-fg)' : 'var(--color-text-secondary)',
                            fontWeight: t.outcome === 'SUCCESS' ? 'var(--weight-bold)' : 'var(--weight-regular)',
                          }}
                        >
                          {t.outcome}
                        </span>
                        <div style={{ backgroundColor: 'var(--color-bg-subtle)', borderRadius: '3px', height: '10px', overflow: 'hidden' }}>
                          <div style={{ width: `${widthPct}%`, height: '100%', backgroundColor: barColor }} />
                        </div>
                        <span className="font-mono" style={{ textAlign: 'right', color: 'var(--color-text-secondary)' }}>
                          {t.latencyMs} ms{t.retries > 0 ? ` (${t.retries}r)` : ''}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
};
