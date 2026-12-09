import React from 'react';
import type { BerthPreference, PassengerDraft, PassengerGender } from '../../types/railway';
import { Button } from '../../components/ui/Button';

interface PassengerListEditorProps {
  passengers: PassengerDraft[];
  onChange: (passengers: PassengerDraft[]) => void;
  maxPassengers?: number;
  disabled?: boolean;
}

export const PassengerListEditor: React.FC<PassengerListEditorProps> = ({
  passengers,
  onChange,
  maxPassengers = 6,
  disabled = false,
}) => {
  const handleAdd = () => {
    if (passengers.length >= maxPassengers) return;
    onChange([
      ...passengers,
      { fullName: '', age: 28, gender: 'MALE', berthPreference: 'NONE' },
    ]);
  };

  const handleRemove = (index: number) => {
    if (passengers.length <= 1) return;
    onChange(passengers.filter((_, idx) => idx !== index));
  };

  const handleField = <K extends keyof PassengerDraft>(
    index: number,
    key: K,
    value: PassengerDraft[K]
  ) => {
    onChange(
      passengers.map((p, idx) => (idx === index ? { ...p, [key]: value } : p))
    );
  };

  return (
    <div className="surface-card" style={{ padding: 'var(--space-5)' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 'var(--space-4)' }}>
        <div>
          <h3 style={{ fontSize: 'var(--text-base)' }}>Passenger details ({passengers.length} / {maxPassengers})</h3>
          <p style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
            All passengers share one atomic PNR hold (all-or-nothing allocation).
          </p>
        </div>
        <Button
          type="button"
          variant="secondary"
          size="sm"
          disabled={disabled || passengers.length >= maxPassengers}
          onClick={handleAdd}
        >
          + Add passenger
        </Button>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
        {passengers.map((pax, idx) => (
          <div
            key={idx}
            style={{
              display: 'grid',
              gridTemplateColumns: 'minmax(160px, 1.5fr) 84px 112px minmax(120px, 1fr) auto',
              gap: 'var(--space-3)',
              alignItems: 'flex-end',
              padding: 'var(--space-3)',
              backgroundColor: 'var(--color-bg-base)',
              border: '1px solid var(--color-border-default)',
              borderRadius: 'var(--radius-lg)',
            }}
            className="passenger-row-grid"
          >
            <div>
              <label htmlFor={`pax-name-${idx}`}>Passenger #{idx + 1} name</label>
              <input
                id={`pax-name-${idx}`}
                type="text"
                disabled={disabled}
                required
                minLength={2}
                value={pax.fullName}
                onChange={(e) => handleField(idx, 'fullName', e.target.value)}
                placeholder="Full name"
              />
            </div>

            <div>
              <label htmlFor={`pax-age-${idx}`}>Age</label>
              <input
                id={`pax-age-${idx}`}
                type="number"
                disabled={disabled}
                required
                min={1}
                max={120}
                value={pax.age}
                onChange={(e) => handleField(idx, 'age', Math.max(1, Math.min(120, Number(e.target.value) || 1)))}
                style={{
                  height: '38px',
                  padding: '0 var(--space-3)',
                  border: '1px solid var(--color-border-default)',
                  borderRadius: 'var(--radius-lg)',
                  fontSize: 'var(--text-sm)',
                  width: '100%',
                  backgroundColor: 'var(--color-bg-surface)',
                }}
              />
            </div>

            <div>
              <label htmlFor={`pax-gender-${idx}`}>Gender</label>
              <select
                id={`pax-gender-${idx}`}
                disabled={disabled}
                value={pax.gender}
                onChange={(e) => handleField(idx, 'gender', e.target.value as PassengerGender)}
              >
                <option value="MALE">Male</option>
                <option value="FEMALE">Female</option>
                <option value="OTHER">Other</option>
              </select>
            </div>

            <div>
              <label htmlFor={`pax-pref-${idx}`}>Berth preference</label>
              <select
                id={`pax-pref-${idx}`}
                disabled={disabled}
                value={pax.berthPreference || 'NONE'}
                onChange={(e) => handleField(idx, 'berthPreference', e.target.value as BerthPreference)}
              >
                <option value="NONE">No preference</option>
                <option value="LOWER">Lower</option>
                <option value="UPPER">Upper</option>
                <option value="SIDE_LOWER">Side Lower</option>
                <option value="SIDE_UPPER">Side Upper</option>
                <option value="WINDOW">Window</option>
                <option value="AISLE">Aisle</option>
              </select>
            </div>

            <div>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                disabled={disabled || passengers.length <= 1}
                onClick={() => handleRemove(idx)}
                style={{ height: '38px' }}
              >
                Remove
              </Button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
