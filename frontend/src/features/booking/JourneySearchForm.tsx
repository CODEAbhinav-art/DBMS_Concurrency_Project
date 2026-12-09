import React, { useState } from 'react';
import type { CoachClassInfo, RailwayStation } from '../../types/railway';
import type { JourneySearchParams } from '../../api/railway';
import { Button } from '../../components/ui/Button';

interface JourneySearchFormProps {
  stations: RailwayStation[];
  classes: CoachClassInfo[];
  initialParams: JourneySearchParams;
  onSearch: (params: JourneySearchParams) => void;
  isLoading?: boolean;
}

export const JourneySearchForm: React.FC<JourneySearchFormProps> = ({
  stations,
  classes,
  initialParams,
  onSearch,
  isLoading = false,
}) => {
  const [fromCode, setFromCode] = useState(initialParams.from);
  const [toCode, setToCode] = useState(initialParams.to);
  const [journeyDate, setJourneyDate] = useState(initialParams.date);
  const [travelClass, setTravelClass] = useState(initialParams.travelClass || 'ALL');
  const [validationError, setValidationError] = useState<string | null>(null);

  const handleSwap = () => {
    setFromCode(toCode);
    setToCode(fromCode);
    setValidationError(null);
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (fromCode === toCode) {
      setValidationError('Boarding and destination stations must differ.');
      return;
    }
    setValidationError(null);
    onSearch({
      from: fromCode,
      to: toCode,
      date: journeyDate,
      travelClass,
    });
  };

  return (
    <form
      onSubmit={handleSubmit}
      className="surface-card"
      style={{ padding: 'var(--space-5)', marginBottom: 'var(--space-6)' }}
    >
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'minmax(180px, 1.3fr) auto minmax(180px, 1.3fr) minmax(145px, 0.9fr) minmax(140px, 0.9fr) auto',
          gap: 'var(--space-3)',
          alignItems: 'flex-end',
        }}
        className="journey-search-grid"
      >
        <div>
          <label htmlFor="search-from-station">From station</label>
          <select
            id="search-from-station"
            value={fromCode}
            onChange={(e) => {
              setFromCode(e.target.value);
              setValidationError(null);
            }}
          >
            {stations.map((s) => (
              <option key={s.stationCode} value={s.stationCode}>
                {s.stationCode} — {s.stationName} ({s.city})
              </option>
            ))}
          </select>
        </div>

        <div>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={handleSwap}
            title="Swap boarding and destination stations"
            aria-label="Swap stations"
            style={{ height: '38px', padding: '0 10px' }}
          >
            ⇄
          </Button>
        </div>

        <div>
          <label htmlFor="search-to-station">To station</label>
          <select
            id="search-to-station"
            value={toCode}
            onChange={(e) => {
              setToCode(e.target.value);
              setValidationError(null);
            }}
          >
            {stations.map((s) => (
              <option key={s.stationCode} value={s.stationCode}>
                {s.stationCode} — {s.stationName} ({s.city})
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="search-journey-date">Journey date</label>
          <input
            id="search-journey-date"
            type="date"
            value={journeyDate}
            onChange={(e) => setJourneyDate(e.target.value)}
            required
          />
        </div>

        <div>
          <label htmlFor="search-travel-class">Travel class</label>
          <select
            id="search-travel-class"
            value={travelClass}
            onChange={(e) => setTravelClass(e.target.value)}
          >
            <option value="ALL">All Classes</option>
            {classes.map((c) => (
              <option key={c.classCode} value={c.classCode}>
                {c.classCode} — {c.className}
              </option>
            ))}
          </select>
        </div>

        <div>
          <Button type="submit" variant="primary" isLoading={isLoading} style={{ height: '38px', whiteSpace: 'nowrap' }}>
            Search trains
          </Button>
        </div>
      </div>

      {validationError && (
        <div
          role="alert"
          style={{
            marginTop: 'var(--space-3)',
            fontSize: 'var(--text-xs)',
            color: 'var(--color-status-expired-text)',
            fontWeight: 'var(--weight-medium)',
          }}
        >
          {validationError}
        </div>
      )}
    </form>
  );
};
