import React, { useState } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider } from './context/AuthContext';
import { AppShell } from './components/layout/AppShell';
import type { NavTab } from './components/layout/TopNav';
import { BookingPage } from './features/booking/BookingPage';
import { ReservationsPage } from './features/booking/ReservationsPage';
import { OperationsPage } from './features/operations/OperationsPage';
import { ConcurrencyLabPage } from './features/concurrency/ConcurrencyLabPage';
import './styles/global.css';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 1000 * 30, // 30 seconds
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

export const App: React.FC = () => {
  const [activeTab, setActiveTab] = useState<NavTab>('booking');

  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <AppShell activeTab={activeTab} onTabChange={setActiveTab}>
          {activeTab === 'booking' && (
            <BookingPage onNavigateToReservations={() => setActiveTab('reservations')} />
          )}

          {activeTab === 'reservations' && <ReservationsPage />}

          {activeTab === 'operations' && <OperationsPage />}

          {activeTab === 'simulation' && <ConcurrencyLabPage />}
        </AppShell>
      </AuthProvider>
    </QueryClientProvider>
  );
};

export default App;
