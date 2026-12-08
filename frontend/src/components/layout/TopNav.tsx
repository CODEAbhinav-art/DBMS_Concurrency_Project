import React from 'react';
import { useAuth } from '../../context/AuthContext';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';

export type NavTab = 'booking' | 'reservations' | 'operations' | 'simulation';

interface TopNavProps {
  activeTab: NavTab;
  onTabChange: (tab: NavTab) => void;
}

function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
  }
  return name.slice(0, 2).toUpperCase() || 'SL';
}

export const TopNav: React.FC<TopNavProps> = ({ activeTab, onTabChange }) => {
  const { user, openAuthModal, signOut } = useAuth();

  return (
    <header
      style={{
        height: '56px',
        backgroundColor: 'var(--color-bg-surface)',
        borderBottom: '1px solid var(--color-border-default)',
        boxShadow: 'var(--shadow-xs)',
        position: 'sticky',
        top: 0,
        zIndex: 'var(--z-sticky)',
        display: 'flex',
        alignItems: 'center',
        padding: '0 var(--space-6)',
      }}
    >
      {/* Brand */}
      <div
        onClick={() => onTabChange('booking')}
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: 'var(--space-2)',
          cursor: 'pointer',
          textDecoration: 'none',
        }}
      >
        <div
          style={{
            width: '28px',
            height: '28px',
            borderRadius: 'var(--radius-lg)',
            backgroundColor: 'var(--color-accent-primary)',
            color: '#FFFFFF',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            fontSize: '13px',
          }}
        >
          🔒
        </div>
        <span
          style={{
            fontSize: 'var(--text-lg)',
            fontWeight: 'var(--weight-bold)',
            color: 'var(--color-text-primary)',
            letterSpacing: '-0.02em',
          }}
        >
          SeatLock
        </span>
      </div>

      {/* Nav links */}
      <nav aria-label="Primary navigation" className="topnav-nav">
        <button
          onClick={() => onTabChange('booking')}
          style={{
            background: activeTab === 'booking' ? 'var(--color-accent-primary-subtle)' : 'transparent',
            color: activeTab === 'booking' ? 'var(--color-accent-primary)' : 'var(--color-text-secondary)',
            fontWeight: activeTab === 'booking' ? 'var(--weight-semibold)' : 'var(--weight-medium)',
            fontSize: 'var(--text-sm)',
            border: 'none',
            borderRadius: 'var(--radius-lg)',
            padding: 'var(--space-2) var(--space-3)',
            cursor: 'pointer',
            whiteSpace: 'nowrap',
            flexShrink: 0,
            transition: 'background var(--duration-fast), color var(--duration-fast)',
          }}
        >
          Book a seat
        </button>

        <button
          onClick={() => onTabChange('reservations')}
          style={{
            background: activeTab === 'reservations' ? 'var(--color-accent-primary-subtle)' : 'transparent',
            color: activeTab === 'reservations' ? 'var(--color-accent-primary)' : 'var(--color-text-secondary)',
            fontWeight: activeTab === 'reservations' ? 'var(--weight-semibold)' : 'var(--weight-medium)',
            fontSize: 'var(--text-sm)',
            border: 'none',
            borderRadius: 'var(--radius-lg)',
            padding: 'var(--space-2) var(--space-3)',
            cursor: 'pointer',
            whiteSpace: 'nowrap',
            flexShrink: 0,
            transition: 'background var(--duration-fast), color var(--duration-fast)',
          }}
        >
          My reservations
        </button>

        <button
          onClick={() => onTabChange('operations')}
          style={{
            background: activeTab === 'operations' ? 'var(--color-accent-primary-subtle)' : 'transparent',
            color: activeTab === 'operations' ? 'var(--color-accent-primary)' : 'var(--color-text-secondary)',
            fontWeight: activeTab === 'operations' ? 'var(--weight-semibold)' : 'var(--weight-medium)',
            fontSize: 'var(--text-sm)',
            border: 'none',
            borderRadius: 'var(--radius-lg)',
            padding: 'var(--space-2) var(--space-3)',
            cursor: 'pointer',
            whiteSpace: 'nowrap',
            flexShrink: 0,
            transition: 'background var(--duration-fast), color var(--duration-fast)',
          }}
        >
          Operations
        </button>

        <button
          onClick={() => onTabChange('simulation')}
          style={{
            background: activeTab === 'simulation' ? 'var(--color-accent-primary-subtle)' : 'transparent',
            color: activeTab === 'simulation' ? 'var(--color-accent-primary)' : 'var(--color-text-secondary)',
            fontWeight: activeTab === 'simulation' ? 'var(--weight-semibold)' : 'var(--weight-medium)',
            fontSize: 'var(--text-sm)',
            border: 'none',
            borderRadius: 'var(--radius-lg)',
            padding: 'var(--space-2) var(--space-3)',
            cursor: 'pointer',
            whiteSpace: 'nowrap',
            flexShrink: 0,
            transition: 'background var(--duration-fast), color var(--duration-fast)',
          }}
        >
          Concurrency lab
        </button>
      </nav>

      {/* Auth user controls */}
      <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 'var(--space-2)', flexShrink: 0 }}>
        {user ? (
          <>
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 'var(--space-2)',
                fontSize: 'var(--text-xs)',
                fontWeight: 'var(--weight-medium)',
                color: 'var(--color-text-primary)',
                backgroundColor: 'var(--color-bg-base)',
                border: '1px solid var(--color-border-default)',
                borderRadius: 'var(--radius-full)',
                padding: '4px 10px 4px 6px',
                flexShrink: 0,
              }}
            >
              <div
                style={{
                  width: '22px',
                  height: '22px',
                  borderRadius: 'var(--radius-full)',
                  backgroundColor: 'var(--color-accent-primary-subtle)',
                  color: 'var(--color-accent-primary)',
                  fontSize: '10px',
                  fontWeight: 'var(--weight-bold)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                {getInitials(user.fullName)}
              </div>
              <span className="user-chip-name">{user.fullName}</span>
              {user.role === 'OPERATOR' && <Badge variant="held">OPERATOR</Badge>}
            </div>
            <Button variant="ghost" size="sm" onClick={() => signOut()}>
              Sign out
            </Button>
          </>
        ) : (
          <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-2)' }}>
            <Button variant="secondary" size="sm" onClick={() => openAuthModal('login')}>
              Sign in
            </Button>
            <Button variant="primary" size="sm" onClick={() => openAuthModal('register')}>
              Register
            </Button>
          </div>
        )}
      </div>
    </header>
  );
};
