import type { TreeItem } from '../../api/projects'

export interface TreeNode {
  name: string
  path: string
  type: 'file' | 'dir'
  size: number | null
  children: TreeNode[]
}

/** Převede plochý seznam cest (src/app.py, src) na strom složek a souborů. */
export function buildTree(items: TreeItem[]): TreeNode[] {
  const root: TreeNode = { name: '', path: '', type: 'dir', size: null, children: [] }
  const dirs = new Map<string, TreeNode>([['', root]])

  function ensureDir(path: string): TreeNode {
    const existing = dirs.get(path)
    if (existing) return existing
    const slash = path.lastIndexOf('/')
    const parent = ensureDir(slash === -1 ? '' : path.slice(0, slash))
    const node: TreeNode = {
      name: path.slice(slash + 1),
      path,
      type: 'dir',
      size: null,
      children: [],
    }
    parent.children.push(node)
    dirs.set(path, node)
    return node
  }

  for (const item of items) {
    if (item.type === 'dir') {
      ensureDir(item.path)
      continue
    }
    const slash = item.path.lastIndexOf('/')
    const parent = ensureDir(slash === -1 ? '' : item.path.slice(0, slash))
    parent.children.push({
      name: item.path.slice(slash + 1),
      path: item.path,
      type: 'file',
      size: item.size,
      children: [],
    })
  }

  const sort = (nodes: TreeNode[]) => {
    // Složky před soubory, pak podle abecedy.
    nodes.sort((a, b) =>
      a.type === b.type ? a.name.localeCompare(b.name, 'cs') : a.type === 'dir' ? -1 : 1,
    )
    nodes.forEach((node) => sort(node.children))
  }
  sort(root.children)
  return root.children
}
