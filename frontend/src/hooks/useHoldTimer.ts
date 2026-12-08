import { useState, useEffect, useCallback } from 'react';

interface UseHoldTimerResult {
  formattedTime: string;
  secondsRemaining: number;
  totalDurationSeconds: number;
  percentageRemaining: number;
  isExpired: boolean;
  statusColor: 'green' | 'amber' | 'red';
}

const DEFAULT_HOLD_DURATION_SECONDS = 600; // 10 minutes

export function useHoldTimer(
  expiresAt: string | null | undefined,
  onExpire?: () => void
): UseHoldTimerResult {
  const calculateRemaining = useCallback(() => {
    if (!expiresAt) return 0;
    const diff = Math.floor((new Date(expiresAt).getTime() - Date.now()) / 1000);
    return Math.max(0, diff);
  }, [expiresAt]);

  const [secondsRemaining, setSecondsRemaining] = useState<number>(calculateRemaining);

  useEffect(() => {
    setSecondsRemaining(calculateRemaining());

    if (!expiresAt) return;

    const interval = setInterval(() => {
      const remaining = calculateRemaining();
      setSecondsRemaining(remaining);

      if (remaining <= 0) {
        clearInterval(interval);
        if (onExpire) {
          onExpire();
        }
      }
    }, 1000);

    return () => clearInterval(interval);
  }, [expiresAt, calculateRemaining, onExpire]);

  const totalDurationSeconds = DEFAULT_HOLD_DURATION_SECONDS;
  const percentageRemaining = Math.min(100, Math.max(0, (secondsRemaining / totalDurationSeconds) * 100));

  const minutes = Math.floor(secondsRemaining / 60);
  const seconds = secondsRemaining % 60;
  const formattedTime = `${minutes.toString().padStart(2, '0')}:${seconds.toString().padStart(2, '0')}`;

  let statusColor: 'green' | 'amber' | 'red' = 'green';
  if (percentageRemaining <= 30 || secondsRemaining < 120) {
    statusColor = 'red';
  } else if (percentageRemaining <= 60) {
    statusColor = 'amber';
  }

  return {
    formattedTime,
    secondsRemaining,
    totalDurationSeconds,
    percentageRemaining,
    isExpired: Boolean(expiresAt && secondsRemaining <= 0),
    statusColor,
  };
}
