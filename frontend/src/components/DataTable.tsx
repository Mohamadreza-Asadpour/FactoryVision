import type { ReactNode } from 'react';

export interface Column<T> {
  key: string;
  header: ReactNode;
  render?: (row: T) => ReactNode;
  className?: string;
  headerClassName?: string;
}

interface DataTableProps<T> {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T, index: number) => string;
  onRowClick?: (row: T) => void;
  className?: string;
  maxHeight?: string;
  emptyState?: ReactNode;
}

/** Simple generic dense table with sticky header and scroll container. */
export function DataTable<T>({
  columns,
  rows,
  rowKey,
  onRowClick,
  className = '',
  maxHeight,
  emptyState,
}: DataTableProps<T>): JSX.Element {
  const scrollClass = maxHeight !== undefined ? `${maxHeight} overflow-y-auto` : '';
  return (
    <div className={`w-full min-w-0 ${scrollClass} ${className}`}>
      {rows.length === 0 && emptyState !== undefined ? (
        emptyState
      ) : (
        <table className="w-full text-sm border-collapse">
          <thead>
            <tr className="border-b border-edge">
              {columns.map((col) => (
                <th
                  key={col.key}
                  scope="col"
                  className={`text-left text-[10px] font-semibold uppercase tracking-wider text-mute px-3 py-2 whitespace-nowrap bg-panel sticky top-0 z-10 ${col.headerClassName ?? ''}`}
                >
                  {col.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, i) => (
              <tr
                key={rowKey(row, i)}
                onClick={onRowClick !== undefined ? () => onRowClick(row) : undefined}
                className={`border-b border-edge/60 transition-colors last:border-b-0 ${
                  onRowClick !== undefined ? 'cursor-pointer hover:bg-edge/30' : ''
                }`}
              >
                {columns.map((col) => (
                  <td key={col.key} className={`px-3 py-2 text-ink align-middle ${col.className ?? ''}`}>
                    {col.render !== undefined ? col.render(row) : String((row as Record<string, unknown>)[col.key] ?? '—')}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
