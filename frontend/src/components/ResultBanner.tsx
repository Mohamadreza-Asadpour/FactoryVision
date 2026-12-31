import { AlertTriangle, CheckCircle2 } from 'lucide-react';

interface ResultBannerProps {
  result: string;
  reasons?: string[];
  compact?: boolean;
}

/** Big colored PASS/FAIL banner shown under the live inspection canvas. */
export function ResultBanner({ result, reasons, compact = false }: ResultBannerProps): JSX.Element {
  const isPass = result === 'PASS';
  return (
    <div
      role="status"
      aria-label={`Inspection result: ${result}`}
      className={`w-full flex items-center gap-3 border rounded-md font-bold tracking-wide ${
        isPass
          ? 'bg-pass/10 border-pass/50 text-pass'
          : 'bg-fail/10 border-fail/50 text-fail'
      } ${compact ? 'px-3 py-1.5 text-sm' : 'px-4 py-3 text-lg'}`}
    >
      {isPass ? (
        <CheckCircle2 size={compact ? 18 : 26} className="shrink-0" aria-hidden />
      ) : (
        <AlertTriangle size={compact ? 18 : 26} className="shrink-0" aria-hidden />
      )}
      <span className="uppercase">{isPass ? 'PASS' : 'FAIL'}</span>
      {reasons !== undefined && reasons.length > 0 && (
        <ul className={`flex-1 min-w-0 ${compact ? 'text-xs' : 'text-xs'} text-dim font-normal list-disc list-inside truncate`}>
          {reasons.slice(0, 2).map((r) => (
            <li key={r} className="truncate">{r}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
