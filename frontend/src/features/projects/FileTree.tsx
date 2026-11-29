import type { TreeItem } from '../../api/projects'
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

/** Rozbalovací strom souborů repozitáře. */
export function FileTree({ items }: { items: TreeItem[] }) {
  const tree = buildTree(items)
  if (tree.length === 0) {
    return <p className="text-fg-subtle text-sm">Repozitář je prázdný.</p>
  }
  return (
    <ul
      aria-label="Struktura repozitáře"
      className="border-border bg-surface-raised max-h-96 overflow-auto rounded-xl border p-3 font-mono text-sm"
    >
      {tree.map((node) => (
        <Node key={node.path} node={node} />
      ))}
    </ul>
  )
}
