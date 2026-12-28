import type { AiState, MyProject, ProjectDetail } from '../api/projects'
import { TEST_USER } from './utils'

/** Testovací projekt – detail tak, jak ho vrací backend. */
export function makeProject(overrides: Partial<ProjectDetail> = {}): ProjectDetail {
  return {
    id: 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',
    owner_id: TEST_USER.id,
    repo_url: 'https://github.com/fastapi/typer',
    repo_owner: 'fastapi',
    repo_name: 'typer',
    full_name: 'fastapi/typer',
    description: 'Typer, build great CLIs.',
    primary_language: 'Python',
    license_spdx: 'MIT',
    stars: 20511,
    status: 'draft',
    created_at: '2026-11-22T10:00:00Z',
    updated_at: '2026-11-22T10:00:00Z',
    default_branch: 'master',
    branch: 'master',
    commit_sha: '3f2a9c1e7b4d5a6f8e9d0c1b2a3f4e5d6c7b8a90',
    commit_message: 'Oprava nápovědy příkazů',
    commit_author: 'Sebastián Ramírez',
    commit_date: '2026-11-30T18:45:00Z',
    commit_url: 'https://github.com/fastapi/typer/commit/3f2a9c1e7b4d5a6f8e9d0c1b2a3f4e5d6c7b8a90',
    synced_at: '2026-12-01T09:00:00Z',
    sync_error: null,
    next_sync_at: '2026-12-01T15:00:00Z',
    file_tree: [
      { path: 'README.md', type: 'file', size: 14500 },
      { path: 'typer', type: 'dir', size: null },
      { path: 'typer/main.py', type: 'file', size: 2000 },
    ],
    key_files: [
      { path: 'README.md', size: 14500, truncated: false, skipped: null },
      { path: 'pyproject.toml', size: 6100, truncated: true, skipped: null },
      { path: 'logo.png', size: 5_000_000, truncated: false, skipped: 'too_large' },
    ],
    tree_truncated: false,
    ai_summary: null,
    ...overrides,
  }
}

/** Vlastní projekt tak, jak ho vrací seznam projektů. */
export function makeMyProject(
  ai_state: AiState = 'none',
  overrides: Partial<ProjectDetail> = {},
): MyProject {
  return { ...makeProject(overrides), ai_state }
}
