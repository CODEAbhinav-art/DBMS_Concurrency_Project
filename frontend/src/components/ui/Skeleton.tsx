import React from 'react';

interface SkeletonProps {
  width?: string | number;
  height?: string | number;
  borderRadius?: string;
  style?: React.CSSProperties;
  className?: string;
}

export const Skeleton: React.FC<SkeletonProps> = ({
  width = '100%',
  height = '16px',
  borderRadius = 'var(--radius-md)',
  style,
}) => {
  return (
    <div
      style={{
        width,
        height,
        borderRadius,
        background: 'linear-gradient(90deg, var(--color-skeleton-base) 25%, var(--color-skeleton-wave) 50%, var(--color-skeleton-base) 75%)',
        backgroundSize: '400px 100%',
        animation: 'shimmer 1.5s ease-in-out infinite',
        ...style,
      }}
    >
      <style>
        {`@keyframes shimmer { 0% { background-position: -400px 0; } 100% { background-position: 400px 0; } }`}
      </style>
    </div>
  );
};
