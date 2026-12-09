import React, { useState } from 'react';
import { AdminDashboardPage } from './AdminDashboardPage';
import { AdminStationsPage } from './AdminStationsPage';
import { AdminTrainsPage } from './AdminTrainsPage';
import { AdminRoutesPage } from './AdminRoutesPage';
import { AdminSchedulesPage } from './AdminSchedulesPage';
import { AdminCoachesPage } from './AdminCoachesPage';
import { AdminFaresPage } from './AdminFaresPage';
import { AdminBookingsPage } from './AdminBookingsPage';

export type AdminSection =
  | 'dashboard'
  | 'stations'
  | 'trains'
  | 'routes'
  | 'schedules'
  | 'coaches'
  | 'fares'
  | 'bookings';

const NAV_ITEMS: { id: AdminSection; label: string }[] = [
  { id: 'dashboard', label: 'Dashboard' },
  { id: 'stations', label: 'Stations' },
  { id: 'trains', label: 'Trains' },
  { id: 'routes', label: 'Routes' },
  { id: 'schedules', label: 'Schedules' },
  { id: 'coaches', label: 'Coaches & Seats' },
  { id: 'fares', label: 'Fares' },
  { id: 'bookings', label: 'Bookings' },
];

export const AdminPanel: React.FC = () => {
  const [section, setSection] = useState<AdminSection>('dashboard');

  return (
    <div className="admin-layout-grid">
      <aside aria-label="Admin sections" className="admin-sidebar">
        <div
          style={{
            fontSize: '11px',
            fontWeight: 700,
            textTransform: 'uppercase',
            letterSpacing: '0.06em',
            color: 'var(--color-text-muted)',
            padding: '4px 10px 8px',
          }}
        >
          Railway Admin
        </div>
        <div className="admin-sidebar-list">
          {NAV_ITEMS.map((item) => {
            const active = section === item.id;
            return (
              <button
                key={item.id}
                type="button"
                aria-current={active ? 'page' : undefined}
                onClick={() => setSection(item.id)}
                style={{
                  textAlign: 'left',
                  padding: '8px 12px',
                  borderRadius: 'var(--radius-sm)',
                  fontSize: 'var(--text-sm)',
                  fontWeight: active ? 600 : 500,
                  backgroundColor: active ? 'var(--color-bg-subtle)' : 'transparent',
                  color: active ? 'var(--color-action-primary)' : 'var(--color-text-secondary)',
                  border: active
                    ? '1px solid var(--color-border-default)'
                    : '1px solid transparent',
                  cursor: 'pointer',
                  whiteSpace: 'nowrap',
                }}
              >
                {item.label}
              </button>
            );
          })}
        </div>
      </aside>

      <section style={{ minWidth: 0 }}>
        {section === 'dashboard' && <AdminDashboardPage />}
        {section === 'stations' && <AdminStationsPage />}
        {section === 'trains' && <AdminTrainsPage />}
        {section === 'routes' && <AdminRoutesPage />}
        {section === 'schedules' && <AdminSchedulesPage />}
        {section === 'coaches' && <AdminCoachesPage />}
        {section === 'fares' && <AdminFaresPage />}
        {section === 'bookings' && <AdminBookingsPage />}
      </section>
    </div>
  );
};
