import React, { useEffect, useState } from 'react';
import { useAuth } from '../../context/AuthContext';
import { Button } from '../../components/ui/Button';

const SEEDED_ACCOUNTS = [
  {
    id: 'arjun',
    title: 'Arjun Mehta',
    roleLabel: 'Customer',
    email: 'arjun@example.com',
    pass: 'SeatLock@123',
    buttonText: 'Fill Customer (Arjun)',
  },
  {
    id: 'priya',
    title: 'Priya Sharma',
    roleLabel: 'Customer',
    email: 'priya.sharma@example.com',
    pass: 'SeatLock@123',
    buttonText: 'Fill Customer (Priya)',
  },
  {
    id: 'operator',
    title: 'Station Ops',
    roleLabel: 'Operator',
    email: 'operator@seatlock.dev',
    pass: 'Operator@123',
    buttonText: 'Fill Operator',
  },
] as const;

export const AuthModal: React.FC = () => {
  const {
    isAuthModalOpen,
    closeAuthModal,
    authModalTab,
    signIn,
    register,
  } = useAuth();

  const [tab, setTab] = useState<'login' | 'register'>(authModalTab);
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [phoneNumber, setPhoneNumber] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [selectedPreset, setSelectedPreset] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    setTab(authModalTab);
    setErrorMsg(null);
    setShowPassword(false);
    setSelectedPreset(null);
  }, [authModalTab, isAuthModalOpen]);

  useEffect(() => {
    if (!isAuthModalOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        closeAuthModal();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [isAuthModalOpen, closeAuthModal]);

  if (!isAuthModalOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setIsSubmitting(true);
    try {
      if (tab === 'login') {
        await signIn({ email, password });
      } else {
        await register({
          fullName,
          email,
          phoneNumber: phoneNumber || undefined,
          password,
        });
      }
      setPassword('');
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Authentication failed');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="SeatLock account authentication"
      onClick={(e) => {
        if (e.target === e.currentTarget) {
          closeAuthModal();
        }
      }}
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 'var(--z-modal)',
        backgroundColor: 'var(--color-overlay)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: 'var(--space-4)',
      }}
    >
      <div className="auth-modal-card">
        {/* Left Railway Visual Corridor Panel */}
        <aside className="auth-modal-rail" aria-label="SeatLock corridor context">
          <img
            src="/images/railway-corridor.jpg"
            alt="Express passenger train at architectural railway concourse"
            loading="eager"
            decoding="sync"
            style={{
              position: 'absolute',
              inset: 0,
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              objectPosition: 'center 58%',
            }}
          />

          {/* Top Crisp Brand Tag */}
          <div style={{ position: 'relative', zIndex: 1, padding: 'var(--space-4)' }}>
            <div
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 'var(--space-2)',
                padding: '6px 10px',
                backgroundColor: 'var(--color-bg-surface)',
                border: '1px solid var(--color-border-default)',
                borderRadius: 'var(--radius-lg)',
                boxShadow: 'var(--shadow-sm)',
              }}
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <rect x="4" y="3" width="16" height="15" rx="3" stroke="#356AE6" strokeWidth="2" />
                <path d="M4 11H20" stroke="#356AE6" strokeWidth="1.75" />
                <circle cx="8.5" cy="14.5" r="1.25" fill="#172B4D" />
                <circle cx="15.5" cy="14.5" r="1.25" fill="#172B4D" />
                <path d="M8 18L6 21M16 18L18 21" stroke="#356AE6" strokeWidth="1.75" strokeLinecap="round" />
              </svg>
              <span
                style={{
                  fontSize: 'var(--text-xs)',
                  fontWeight: 'var(--weight-semibold)',
                  color: 'var(--color-text-primary)',
                }}
              >
                SeatLock Rail Desk
              </span>
              <span
                className="font-mono"
                style={{
                  fontSize: '11px',
                  color: 'var(--color-accent-secondary)',
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '4px',
                }}
              >
                <span
                  style={{
                    width: '6px',
                    height: '6px',
                    borderRadius: '9999px',
                    backgroundColor: 'var(--color-accent-secondary)',
                  }}
                />
                ACID
              </span>
            </div>
          </div>

          {/* Bottom Light-Surface Engineering Card */}
          <div className="auth-modal-rail-specs" style={{ position: 'relative', zIndex: 1, padding: 'var(--space-4)' }}>
            <div
              style={{
                backgroundColor: 'var(--color-bg-surface)',
                border: '1px solid var(--color-border-default)',
                borderRadius: 'var(--radius-lg)',
                padding: 'var(--space-4)',
                boxShadow: 'var(--shadow-md)',
              }}
            >
              <div
                className="font-mono"
                style={{
                  fontSize: '11px',
                  color: 'var(--color-accent-primary)',
                  fontWeight: 'var(--weight-medium)',
                  marginBottom: 'var(--space-1)',
                }}
              >
                NDLS 16:55 → MMCT 08:35 · 12951 / 12953
              </div>
              <div
                style={{
                  fontSize: 'var(--text-sm)',
                  fontWeight: 'var(--weight-semibold)',
                  color: 'var(--color-text-primary)',
                  marginBottom: 'var(--space-3)',
                }}
              >
                Concurrency-safe reservation ledger
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-2)', fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
                  <svg width="14" height="14" viewBox="0 0 20 20" fill="none" aria-hidden="true" style={{ flexShrink: 0 }}>
                    <circle cx="10" cy="10" r="8" fill="#ECFDF5" stroke="#0D9488" strokeWidth="1.5" />
                    <path d="M6.5 10.2L8.8 12.5L13.5 7.5" stroke="#0D9488" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                  <span>10-minute exclusive seat holds</span>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-2)', fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)' }}>
                  <svg width="14" height="14" viewBox="0 0 20 20" fill="none" aria-hidden="true" style={{ flexShrink: 0 }}>
                    <circle cx="10" cy="10" r="8" fill="#ECFDF5" stroke="#0D9488" strokeWidth="1.5" />
                    <path d="M6.5 10.2L8.8 12.5L13.5 7.5" stroke="#0D9488" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                  <span>Zero double-allocations via row locking</span>
                </div>
              </div>
            </div>
          </div>
        </aside>

        {/* Right Form Panel */}
        <div className="auth-modal-form">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 'var(--space-3)', marginBottom: 'var(--space-4)' }}>
            <div>
              <h2 style={{ fontSize: 'var(--text-xl)', lineHeight: 'var(--leading-snug)' }}>
                {tab === 'login' ? 'Sign in to SeatLock' : 'Create SeatLock account'}
              </h2>
              <p style={{ fontSize: 'var(--text-xs)', color: 'var(--color-text-secondary)', marginTop: '4px' }}>
                {tab === 'login'
                  ? 'Access seat holds, booking receipts, and operational tools.'
                  : 'Register a passenger profile to reserve berths and confirm tickets.'}
              </p>
            </div>
            <Button variant="ghost" size="sm" onClick={closeAuthModal} aria-label="Close authentication modal">
              Close
            </Button>
          </div>

          {/* Segmented Mode Switcher */}
          <div className="auth-segmented" role="tablist" aria-label="Authentication mode">
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'login'}
              className={`auth-segmented-btn ${tab === 'login' ? 'is-active' : ''}`}
              onClick={() => { setTab('login'); setErrorMsg(null); }}
            >
              Sign in
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === 'register'}
              className={`auth-segmented-btn ${tab === 'register' ? 'is-active' : ''}`}
              onClick={() => { setTab('register'); setErrorMsg(null); }}
            >
              Create account
            </button>
          </div>

          {errorMsg && (
            <div
              role="alert"
              style={{
                marginBottom: 'var(--space-4)',
                padding: 'var(--space-3)',
                borderRadius: 'var(--radius-md)',
                backgroundColor: 'var(--color-status-expired-bg)',
                border: '1px solid var(--color-status-expired-border)',
                color: 'var(--color-status-expired-text)',
                fontSize: 'var(--text-xs)',
              }}
            >
              {errorMsg}
            </div>
          )}

          <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
            {tab === 'register' && (
              <div>
                <label htmlFor="auth-full-name">Full name</label>
                <input
                  id="auth-full-name"
                  type="text"
                  required
                  minLength={2}
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="e.g. Neha Kapoor"
                />
              </div>
            )}

            <div>
              <label htmlFor="auth-email">Email address</label>
              <input
                id="auth-email"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  setSelectedPreset(null);
                }}
                placeholder="you@example.com"
              />
            </div>

            {tab === 'register' && (
              <div>
                <label htmlFor="auth-phone">Phone number (optional)</label>
                <input
                  id="auth-phone"
                  type="tel"
                  autoComplete="tel"
                  value={phoneNumber}
                  onChange={(e) => setPhoneNumber(e.target.value)}
                  placeholder="+91 98765 43210"
                />
              </div>
            )}

            <div>
              <label htmlFor="auth-password">Password</label>
              <div style={{ position: 'relative' }}>
                <input
                  id="auth-password"
                  type={showPassword ? 'text' : 'password'}
                  required
                  autoComplete={tab === 'login' ? 'current-password' : 'new-password'}
                  minLength={tab === 'register' ? 6 : 1}
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value);
                    setSelectedPreset(null);
                  }}
                  placeholder={tab === 'register' ? 'Minimum 6 characters' : 'Enter your password'}
                  style={{ paddingRight: '64px' }}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  style={{
                    position: 'absolute',
                    right: '8px',
                    top: '50%',
                    transform: 'translateY(-50%)',
                    background: 'transparent',
                    border: 'none',
                    color: 'var(--color-text-secondary)',
                    fontSize: 'var(--text-xs)',
                    fontWeight: 'var(--weight-medium)',
                    padding: '4px 6px',
                    cursor: 'pointer',
                  }}
                >
                  {showPassword ? 'Hide' : 'Show'}
                </button>
              </div>
            </div>

            <Button
              type="submit"
              variant="primary"
              isLoading={isSubmitting}
              style={{ marginTop: 'var(--space-2)', height: '40px', width: '100%' }}
            >
              {tab === 'login' ? 'Sign in' : 'Create account & sign in'}
            </Button>
          </form>

          {tab === 'login' && (
            <div
              style={{
                marginTop: 'var(--space-5)',
                paddingTop: 'var(--space-4)',
                borderTop: '1px solid var(--color-border-default)',
              }}
            >
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  marginBottom: 'var(--space-2)',
                  gap: 'var(--space-2)',
                }}
              >
                <span style={{ fontSize: 'var(--text-xs)', fontWeight: 'var(--weight-medium)', color: 'var(--color-text-secondary)' }}>
                  Quick-fill test accounts
                </span>
                <span className="font-mono" style={{ fontSize: '11px', color: 'var(--color-text-disabled)' }}>
                  scrypt · user_sessions
                </span>
              </div>
              <div className="auth-quick-fill-grid">
                {SEEDED_ACCOUNTS.map((acct) => {
                  const isActive = selectedPreset === acct.id;
                  return (
                    <button
                      key={acct.id}
                      type="button"
                      onClick={() => {
                        setEmail(acct.email);
                        setPassword(acct.pass);
                        setSelectedPreset(acct.id);
                        setErrorMsg(null);
                      }}
                      style={{
                        textAlign: 'left',
                        padding: 'var(--space-2) var(--space-3)',
                        borderRadius: 'var(--radius-lg)',
                        border: isActive
                          ? '1px solid var(--color-accent-primary)'
                          : '1px solid var(--color-border-default)',
                        backgroundColor: isActive
                          ? 'var(--color-accent-primary-subtle)'
                          : 'var(--color-bg-base)',
                        cursor: 'pointer',
                        display: 'flex',
                        flexDirection: 'column',
                        gap: '2px',
                        transition: 'border-color var(--duration-fast), background-color var(--duration-fast)',
                      }}
                    >
                      <span
                        style={{
                          fontSize: 'var(--text-xs)',
                          fontWeight: 'var(--weight-semibold)',
                          color: isActive ? 'var(--color-accent-primary-text)' : 'var(--color-text-primary)',
                        }}
                      >
                        {acct.title}
                      </span>
                      <span
                        style={{
                          fontSize: '11px',
                          color: acct.id === 'operator' ? 'var(--color-accent-primary)' : 'var(--color-text-secondary)',
                          fontWeight: 'var(--weight-medium)',
                        }}
                      >
                        {acct.buttonText}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
