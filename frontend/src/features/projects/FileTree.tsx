import type { TreeItem } from '../../api/projects'
import { cn } from '../../lib/cn'
import { formatSize } from './format'
import { buildTree, type TreeNode } from './tree'

function Node({ node }: { node: TreeNode }) {
  if (node.type === 'dir') {
    return (
      <li>
        <details>
          <summary className="hover:bg-surface cursor-pointer rounded px-1">
            <span aria-hidden="true">📁 </span>
            {node.name}/
          </summary>
          {node.children.length > 0 && (
            <ul className="border-border ml-4 border-l pl-2">
              {node.children.map((child) => (
                <Node key={child.path} node={child} />
              ))}
            </ul>
          )}
        </details>
      </li>
    )
  }
  return (
    <li className="flex justify-between gap-4 px-1">
      <span className="truncate">
        <span aria-hidden="true">📄 </span>
        {node.name}
      </span>
      <span className="text-fg-subtle shrink-0">{formatSize(node.size)}</span>
    </li>
  )
}

/** Rozbalovací strom souborů repozitáře. `className` přepíše rámeček a výšku seznamu. */
export function FileTree({ items, className }: { items: TreeItem[]; className?: string }) {
  const tree = buildTree(items)
  if (tree.length === 0) {
    return <p className="text-fg-subtle text-sm">Repozitář je prázdný.</p>
  }
  return (
    <ul
      aria-label="Struktura repozitáře"
      className={cn(
        'font-mono text-sm',
        className ?? 'border-border bg-surface-raised max-h-96 overflow-auto rounded-xl border p-3',
      )}
    >
      {tree.map((node) => (
        <Node key={node.path} node={node} />
      ))}
    </ul>
  )
}
