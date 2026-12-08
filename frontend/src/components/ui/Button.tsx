import React from 'react';
import { Spinner } from './Spinner';

export type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger';
export type ButtonSize = 'sm' | 'md' | 'lg';

interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  isLoading?: boolean;
  leftIcon?: React.ReactNode;
  rightIcon?: React.ReactNode;
}

export const Button: React.FC<ButtonProps> = ({
  variant = 'secondary',
  size = 'md',
  isLoading = false,
  leftIcon,
  rightIcon,
  disabled,
  children,
  style,
  ...props
}) => {
  const isActuallyDisabled = disabled || isLoading;

  let height = '36px';
  let padding = '0 var(--space-4)';
  let fontSize = 'var(--text-sm)';

  if (size === 'sm') {
    height = '30px';
    padding = '0 var(--space-3)';
    fontSize = 'var(--text-xs)';
  } else if (size === 'lg') {
    height = '42px';
    padding = '0 var(--space-6)';
    fontSize = 'var(--text-base)';
  }

  let bg = 'var(--color-bg-surface)';
  let color = 'var(--color-text-primary)';
  let border = '1px solid var(--color-border-default)';

  if (variant === 'primary') {
    bg = isActuallyDisabled ? 'var(--color-bg-muted)' : 'var(--color-accent-primary)';
    color = isActuallyDisabled ? 'var(--color-text-disabled)' : 'var(--color-text-inverse)';
    border = 'none';
  } else if (variant === 'ghost') {
    bg = 'transparent';
    color = 'var(--color-text-secondary)';
    border = 'none';
  } else if (variant === 'danger') {
    bg = 'var(--color-bg-surface)';
    color = 'var(--color-status-expired-text)';
    border = '1px solid var(--color-status-expired-border)';
  }

  return (
    <button
      {...props}
      disabled={isActuallyDisabled}
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        justifyContent: 'center',
        gap: 'var(--space-2)',
        height,
        padding,
        fontSize,
        fontWeight: 'var(--weight-medium)',
        backgroundColor: bg,
        color,
        border,
        borderRadius: 'var(--radius-lg)',
        cursor: isActuallyDisabled ? 'not-allowed' : 'pointer',
        transition: 'background-color var(--duration-fast), border-color var(--duration-fast), opacity var(--duration-fast)',
        opacity: isActuallyDisabled && variant !== 'primary' ? 0.6 : 1,
        userSelect: 'none',
        ...style,
      }}
    >
      {isLoading && <Spinner size="sm" color={variant === 'primary' ? '#FFFFFF' : 'var(--color-accent-primary)'} />}
      {!isLoading && leftIcon}
      <span>{children}</span>
      {!isLoading && rightIcon}
    </button>
  );
};
