import React from 'react';
import { AuthModal } from '../../features/auth/AuthModal';
import { DemoBanner } from '../ui/DemoBanner';
import { TopNav, type NavTab } from './TopNav';

interface AppShellProps {
  activeTab: NavTab;
  onTabChange: (tab: NavTab) => void;
  children: React.ReactNode;
}

export const AppShell: React.FC<AppShellProps> = ({
  activeTab,
  onTabChange,
  children,
}) => {
  return (
    <div style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column' }}>
      {import.meta.env.VITE_USE_MOCK_DATA !== 'false' && <DemoBanner />}
      <TopNav activeTab={activeTab} onTabChange={onTabChange} />

      <main
        style={{
          flex: 1,
          maxWidth: 'var(--layout-max-width)',
          width: '100%',
          margin: '0 auto',
          padding: 'var(--space-6) var(--space-6) var(--space-12)',
        }}
      >
        {children}
      </main>

      <AuthModal />
    </div>
  );
};
