import React, { useEffect, useState } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider, useAuth } from './context/AuthContext';
import { AppShell } from './components/layout/AppShell';
import type { NavTab } from './components/layout/TopNav';
import { BookingPage } from './features/booking/BookingPage';
import { ReservationsPage } from './features/booking/ReservationsPage';
import { AdminPanel } from './features/admin/AdminPanel';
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

const AppContent: React.FC = () => {
  const { user } = useAuth();
  const [activeTab, setActiveTab] = useState<NavTab>('booking');

  useEffect(() => {
    if (activeTab === 'admin' && user?.role !== 'ADMIN') {
      setActiveTab('booking');
    }
  }, [activeTab, user?.role]);

  return (
    <AppShell activeTab={activeTab} onTabChange={setActiveTab}>
      {activeTab === 'booking' && (
        <BookingPage onNavigateToReservations={() => setActiveTab('reservations')} />
      )}

      {activeTab === 'reservations' && <ReservationsPage />}

      {activeTab === 'admin' && user?.role === 'ADMIN' && <AdminPanel />}
    </AppShell>
  );
};

export const App: React.FC = () => {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <AppContent />
      </AuthProvider>
    </QueryClientProvider>
  );
};

export default App;
