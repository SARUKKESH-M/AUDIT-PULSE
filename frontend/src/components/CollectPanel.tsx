import { useState, type FormEvent } from 'react'
import { Loader2, Play } from 'lucide-react'

interface CollectPanelProps {
  onCollect: (frameworkCode: string, repo: string) => Promise<void>
  loading: boolean
}

const FRAMEWORKS = [
  { code: 'ISO27001', label: 'ISO27001 (6 controls)' },
  { code: 'DPDP2023', label: 'DPDP2023 (5 controls)' },
]

export default function CollectPanel({ onCollect, loading }: CollectPanelProps) {
  const [framework, setFramework] = useState('ISO27001')
  const [repo, setRepo] = useState('test/demo-repo')

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    await onCollect(framework, repo.trim() || 'test/demo-repo')
  }

  return (
    <section className="bg-paper rounded-lg shadow-sm p-6 border border-edge">
      <div className="flex items-center justify-between mb-2">
        <h2 className="text-sm font-semibold text-muted uppercase tracking-wide">
          Run Audit
        </h2>
        <Play className="w-4 h-4 text-amber" />
      </div>

      <p className="text-sm text-muted mb-4">
        Collect evidence and evaluate controls against a framework.
      </p>

      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <span className="block text-xs font-semibold text-navy uppercase tracking-wide mb-2">
            Framework
          </span>
          <div className="grid grid-cols-1 gap-2">
            {FRAMEWORKS.map((fw) => {
              const selected = framework === fw.code
              return (
                <button
                  key={fw.code}
                  type="button"
                  onClick={() => setFramework(fw.code)}
                  className={`text-left px-3 py-2 rounded border text-sm font-medium transition-colors ${
                    selected
                      ? 'bg-navy text-white border-navy'
                      : 'bg-cream text-navy border-edge hover:border-amber'
                  }`}
                >
                  {fw.label}
                </button>
              )
            })}
          </div>
        </div>

        <div>
          <label
            htmlFor="repo-input"
            className="block text-xs font-semibold text-navy uppercase tracking-wide mb-1.5"
          >
            GitHub Repository
          </label>
          <input
            id="repo-input"
            type="text"
            value={repo}
            onChange={(e) => setRepo(e.target.value)}
            placeholder="owner/repository"
            className="w-full px-3 py-2 rounded border border-edge bg-cream text-navy text-sm focus:outline-none focus:border-amber"
          />
        </div>

        <button
          type="submit"
          disabled={loading}
          className="w-full inline-flex items-center justify-center gap-2 bg-amber text-white font-semibold px-4 py-2 rounded hover:bg-amber/90 disabled:opacity-50 transition-colors"
        >
          {loading ? (
            <>
              <Loader2 className="w-4 h-4 animate-spin" />
              Running...
            </>
          ) : (
            'Collect & Evaluate'
          )}
        </button>

        <p className="text-xs text-muted">
          Mock mode — no GitHub token required.
        </p>
      </form>
    </section>
  )
}
