import type { ReactNode } from 'react'

export interface DataTableColumn<T> {
  key: string
  header: string
  align?: 'left' | 'right'
  className?: string
  render: (row: T) => ReactNode
}

export interface DataTableProps<T> {
  columns: Array<DataTableColumn<T>>
  rows: T[]
  getRowKey: (row: T) => string | number
  selectedKey?: string | number | null
  onRowSelect?: (row: T) => void
  maxHeightClassName?: string
  emptyState?: ReactNode
}

export default function DataTable<T>({
  columns,
  rows,
  getRowKey,
  selectedKey = null,
  onRowSelect,
  maxHeightClassName = '',
  emptyState,
}: DataTableProps<T>) {
  if (rows.length === 0 && emptyState) {
    return <>{emptyState}</>
  }

  return (
    <div
      className={`overflow-x-auto ${maxHeightClassName ? `${maxHeightClassName} overflow-y-auto` : ''}`}
    >
      <table className="w-full text-left border-collapse">
        <thead>
          <tr className="table-sticky-header border-b border-obsidian/15 text-[11px] font-semibold uppercase tracking-wider text-obsidian/60">
            {columns.map((col) => (
              <th
                key={col.key}
                className={`py-2.5 pr-4 last:pr-0 ${
                  col.align === 'right' ? 'text-right' : 'text-left'
                } ${col.className ?? ''}`}
              >
                {col.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => {
            const key = getRowKey(row)
            const isSelected = selectedKey !== null && key === selectedKey
            return (
              <tr
                key={key}
                onClick={onRowSelect ? () => onRowSelect(row) : undefined}
                tabIndex={onRowSelect ? 0 : undefined}
                onKeyDown={
                  onRowSelect
                    ? (e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault()
                          onRowSelect(row)
                        }
                      }
                    : undefined
                }
                className={`border-b border-obsidian/10 align-top transition-colors ${
                  onRowSelect
                    ? 'cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-accent'
                    : ''
                } ${
                  isSelected
                    ? 'bg-accent/8 ring-1 ring-inset ring-accent'
                    : 'odd:bg-pearl/60 even:bg-surface hover:bg-cream/35'
                }`}
              >
                {columns.map((col) => (
                  <td
                    key={col.key}
                    className={`py-3 pr-4 last:pr-0 ${
                      col.align === 'right' ? 'text-right' : 'text-left'
                    } ${col.className ?? ''}`}
                  >
                    {col.render(row)}
                  </td>
                ))}
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
