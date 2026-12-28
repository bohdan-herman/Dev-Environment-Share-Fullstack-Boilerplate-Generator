import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { describe, expect, it } from 'vitest'

import type { AiState, MyProject, TreeItem } from '../../api/projects'
import { makeMyProject } from '../../test/projects'
import { FileTree } from './FileTree'
import { ProjectCard, ProjectCardSkeletons } from './ProjectCard'
import { buildTree } from './tree'

const ITEMS: TreeItem[] = [
  { path: 'README.md', type: 'file', size: 100 },
  { path: 'src', type: 'dir', size: null },
  { path: 'src/app.py', type: 'file', size: 2048 },
  { path: 'src/utils', type: 'dir', size: null },
  { path: 'src/utils/helpers.py', type: 'file', size: 10 },
  { path: 'docs/index.md', type: 'file', size: 5 }, // složka "docs" chybí – doplní se
  { path: 'Zeta.txt', type: 'file', size: 1 },
]

describe('buildTree', () => {
  it('složí plochý seznam do stromu, složky první a podle abecedy', () => {
    const tree = buildTree(ITEMS)

    expect(tree.map((node) => `${node.type}:${node.name}`)).toEqual([
      'dir:docs',
      'dir:src',
      'file:README.md',
      'file:Zeta.txt',
    ])
    const src = tree[1]
    expect(src.children.map((node) => node.name)).toEqual(['utils', 'app.py'])
    expect(src.children[0].children[0]).toMatchObject({
      name: 'helpers.py',
      path: 'src/utils/helpers.py',
      size: 10,
    })
  })

  it('chybějící nadřazenou složku doplní', () => {
    const docs = buildTree(ITEMS)[0]

    expect(docs).toMatchObject({ name: 'docs', path: 'docs', type: 'dir' })
    expect(docs.children[0].name).toBe('index.md')
  })

  it('prázdný seznam = prázdný strom', () => {
    expect(buildTree([])).toEqual([])
  })
})

describe('FileTree', () => {
  it('zobrazí soubory a velikosti a složky lze rozbalit', async () => {
    render(<FileTree items={ITEMS} />)

    const tree = screen.getByRole('list', { name: 'Struktura repozitáře' })
    expect(within(tree).getByText('README.md')).toBeInTheDocument()
    expect(within(tree).getByText('100 B')).toBeInTheDocument()

    const src = screen.getByText('src/').closest('details') as HTMLDetailsElement
    expect(src.open).toBe(false)
    await userEvent.click(screen.getByText('src/'))
    expect(src.open).toBe(true)
    expect(within(src).getByText('app.py')).toBeInTheDocument()
    expect(within(src).getByText('2,0 kB')).toBeInTheDocument()
  })

  it('prázdný repozitář', () => {
    render(<FileTree items={[]} />)

    expect(screen.getByText('Repozitář je prázdný.')).toBeInTheDocument()
  })
})

function renderCard(project: MyProject) {
  const router = createMemoryRouter(
    [
      {
        path: '/',
        element: (
          <ul>
            <ProjectCard project={project} />
          </ul>
        ),
      },
    ],
    { initialEntries: ['/'] },
  )
  return render(<RouterProvider router={router} />)
}

describe('ProjectCard', () => {
  it('zobrazí název jako odkaz, stav, popis, jazyk, licenci a hvězdy', () => {
    const project = makeMyProject()
    renderCard(project)

    expect(screen.getByRole('link', { name: 'fastapi/typer' })).toHaveAttribute(
      'href',
      `/projects/${project.id}`,
    )
    expect(screen.getByText('Rozpracovaný')).toBeInTheDocument()
    expect(screen.getByText('Typer, build great CLIs.')).toBeInTheDocument()
    expect(screen.getByText('Python')).toBeInTheDocument()
    expect(screen.getByText('MIT')).toBeInTheDocument()
    expect(screen.getByLabelText(/20\s511 hvězd/)).toBeInTheDocument()
  })

  it('při ovládání klávesnicí zvýrazní celou kartu', () => {
    renderCard(makeMyProject())

    // Odkaz nemá vlastní obrys, rámeček dostane karta (Tailwind has-[a:focus-visible]).
    expect(screen.getByRole('listitem').firstElementChild).toHaveClass(
      'has-[a:focus-visible]:ring-2',
    )
  })

  it('bez popisu, jazyka a licence ukáže náhradní texty', () => {
    renderCard(
      makeMyProject('none', { description: null, primary_language: null, license_spdx: null }),
    )

    expect(screen.getByText('Repozitář nemá popis.')).toBeInTheDocument()
    expect(screen.getByText('licence neuvedena')).toBeInTheDocument()
    expect(screen.queryByText('Python')).not.toBeInTheDocument()
  })

  it('zveřejněný projekt má štítek Zveřejněný', () => {
    renderCard(makeMyProject('none', { status: 'published' }))

    expect(screen.getByText('Zveřejněný')).toHaveClass('text-success')
  })

  it.each<[AiState, string, string]>([
    ['none', 'Bez AI analýzy', 'text-fg-subtle'],
    ['running', 'AI analýza probíhá…', 'text-link'],
    ['failed', 'AI analýza se nepovedla', 'text-danger'],
    ['not_runnable', 'Popis od AI, bez spuštění', 'text-fg-muted'],
    ['outdated', 'Konfigurace pro jinou verzi kódu', 'text-fg-muted'],
    ['ready', 'Připraveno ke spuštění', 'text-success'],
  ])('stav analýzy %s popíše textem i barvou', (state, label, className) => {
    renderCard(makeMyProject(state))

    expect(screen.getByText(label)).toHaveClass(className)
  })

  it('zástupné karty ohlásí načítání', () => {
    render(<ProjectCardSkeletons count={2} />)

    expect(screen.getByRole('status')).toHaveTextContent('Načítání projektů…')
  })
})
