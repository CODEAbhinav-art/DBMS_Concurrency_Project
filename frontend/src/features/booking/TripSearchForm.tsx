import React, { useState } from 'react';
import { Button } from '../../components/ui/Button';
import type { TravelClass } from '../../types';

interface TripSearchFormProps {
  onSearch: (params: { origin: string; destination: string; date: string; travelClass?: TravelClass }) => void;
  isLoading?: boolean;
}

export const TripSearchForm: React.FC<TripSearchFormProps> = ({ onSearch, isLoading }) => {
  const [origin, setOrigin] = useState('NDLS');
  const [destination, setDestination] = useState('MMCT');
  const [date, setDate] = useState('2026-11-10');
  const [travelClass, setTravelClass] = useState<TravelClass>('2A');

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    onSearch({ origin, destination, date, travelClass });
  };

  return (
    <form
      onSubmit={handleSubmit}
      className="surface-card"
      style={{
        padding: 'var(--space-5) var(--space-6)',
        marginBottom: 'var(--space-6)',
      }}
    >
      <div className="trip-search-grid">
        <div>
          <label htmlFor="origin">Departure station</label>
          <select
            id="origin"
            value={origin}
            onChange={(e) => setOrigin(e.target.value)}
          >
            <option value="NDLS">New Delhi (NDLS)</option>
            <option value="NZM">Hazrat Nizamuddin (NZM)</option>
            <option value="ALL_DEL">All Delhi Stations (NDLS, NZM)</option>
          </select>
        </div>

        <div>
          <label htmlFor="destination">Destination station</label>
          <select
            id="destination"
            value={destination}
            onChange={(e) => setDestination(e.target.value)}
          >
            <option value="MMCT">Mumbai Central (MMCT)</option>
            <option value="CSMT">Mumbai CSMT (CSMT)</option>
            <option value="ALL_BOM">All Mumbai Stations (MMCT, CSMT)</option>
          </select>
        </div>

        <div>
          <label htmlFor="date">Journey date</label>
          <input
            id="date"
            type="date"
            value={date}
            onChange={(e) => setDate(e.target.value)}
            required
          />
        </div>

        <div>
          <label htmlFor="travelClass">Class</label>
          <select
            id="travelClass"
            value={travelClass}
            onChange={(e) => setTravelClass(e.target.value as TravelClass)}
          >
            <option value="1A">1A — First AC</option>
            <option value="2A">2A — Second AC</option>
            <option value="3A">3A — Third AC</option>
            <option value="CC">CC — AC Chair Car</option>
            <option value="SL">SL — Sleeper</option>
          </select>
        </div>

        <div>
          <Button
            type="submit"
            variant="primary"
            isLoading={isLoading}
            style={{ width: '100%', height: '38px' }}
          >
            Search
          </Button>
        </div>
      </div>
    </form>
  );
};
