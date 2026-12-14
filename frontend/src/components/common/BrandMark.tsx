import React from 'react';
import { Stethoscope } from 'lucide-react';
import { cn } from '@/lib/utils';

interface BrandMarkProps {
  subtitle?: string;
  className?: string;
  showBadge?: boolean;
}

export const BrandMark: React.FC<BrandMarkProps> = ({
  subtitle = 'Clinical Decision Support System',
  className,
  showBadge = true,
}) => {
  return (
    <div className={cn('flex items-center space-x-3 min-w-0', className)}>
      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-primary text-primary-foreground shadow-sm">
        <Stethoscope className="h-5 w-5" />
      </div>
      <div className="flex flex-col min-w-0">
        <div className="flex items-center space-x-1.5 whitespace-nowrap">
          <span className="font-bold text-lg tracking-tight text-foreground">
            PredictRx
          </span>
          {showBadge && (
            <span className="text-[11px] font-extrabold font-mono text-primary px-1.5 py-0.5 rounded bg-primary/10 border border-primary/20">
              AI
            </span>
          )}
        </div>
        {subtitle && (
          <span className="text-xs text-muted-foreground font-medium truncate leading-tight mt-0.5">
            {subtitle}
          </span>
        )}
      </div>
    </div>
  );
};
