import { useState, type FormEvent } from 'react'
import { Check, GitBranch, Play } from 'lucide-react'
import { AlertBanner, Button, Card, CardHeader, Input } from './ui'

interface CollectPanelProps {
  onCollect: (frameworkCode: string, repo: string) => Promise<void>
  loading: boolean
  error?: string | null
  lastRunFeedback?: string | null
}

const FRAMEWORKS = [
  {
    code: 'ISO27001',
    label: 'ISO27001 (6 controls)',
    summary: 'ISO/IEC 27001:2022 Annex A baseline controls',
  },
  {
    code: 'DPDP2023',
    label: 'DPDP2023 (5 controls)',
    summary: 'India Digital Personal Data Protection Act 2023',
  },
]

export default function CollectPanel({
  onCollect,
  loading,
  error = null,
  lastRunFeedback = null,
}: CollectPanelProps) {
  const [framework, setFramework] = useState('ISO27001')
  const [repo, setRepo] = useState('test/demo-repo')

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    await onCollect(framework, repo.trim() || 'test/demo-repo')
  }

  return (
    <Card className="h-full flex flex-col justify-between">
      <div>
        <CardHeader
          title="Run Audit"
          subtitle="Collect repository evidence and evaluate controls against a rule pack."
          icon={<Play className="w-4 h-4" />}
        />

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-2">
            <span className="block text-xs font-semibold text-obsidian/80 uppercase tracking-wider">
              Framework
            </span>
            <div className="grid grid-cols-1 gap-2">
              {FRAMEWORKS.map((fw) => {
                const selected = framework === fw.code
                return (
                  <button
                    key={fw.code}
                    type="button"
                    disabled={loading}
                    onClick={() => setFramework(fw.code)}
                    aria-pressed={selected}
                    className={`text-left px-3.5 py-2.5 rounded-md border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:opacity-60 ${
                      selected
                        ? 'bg-obsidian text-surface border-obsidian'
                        : 'bg-pearl text-obsidian border-obsidian/15 hover:border-accent'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold">{fw.label}</span>
                      {selected && (
                        <Check className="w-4 h-4 text-cream shrink-0" />
                      )}
                    </div>
                    <p
                      className={`text-[11px] mt-0.5 ${
                        selected ? 'text-surface/75' : 'text-obsidian/60'
                      }`}
                    >
                      {fw.summary}
                    </p>
                  </button>
                )
              })}
            </div>
          </div>

          <Input
            id="repo-input"
            label="GitHub Repository"
            type="text"
            value={repo}
            disabled={loading}
            onChange={(e) => setRepo(e.target.value)}
            placeholder="owner/repository"
            leftIcon={<GitBranch className="w-3.5 h-3.5" />}
            helperText="Target repository identifier in owner/repo format."
          />

          {error && <AlertBanner tone="error" message={error} />}
          {!error && lastRunFeedback && (
            <AlertBanner tone="success" message={lastRunFeedback} />
          )}

          <Button
            type="submit"
            variant="primary"
            fullWidth
            loading={loading}
            leftIcon={<Play className="w-3.5 h-3.5" />}
          >
            {loading ? 'Running...' : 'Collect & Evaluate'}
          </Button>
        </form>
      </div>

      <div className="pt-3 mt-4 border-t border-obsidian/10">
        <p className="text-xs text-obsidian/60 leading-relaxed">
          Mock mode — no GitHub token required. Each run collects proof, computes
          risk scores, and seals entries into the ledger.
        </p>
      </div>
    </Card>
  )
}
