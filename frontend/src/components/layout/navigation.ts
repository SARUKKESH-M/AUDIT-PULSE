import type { LucideIcon } from 'lucide-react'
import {
  AlertTriangle,
  BookOpen,
  CheckSquare,
  ClipboardCheck,
  FileBarChart2,
  FolderLock,
  GitMerge,
  LayoutDashboard,
  ShieldCheck,
  UserCog,
} from 'lucide-react'

export type NavSectionKey =
  | 'overview'
  | 'audits'
  | 'frameworks'
  | 'mappings'
  | 'evidence'
  | 'ledger'
  | 'risk'
  | 'approvals'
  | 'reports'
  | 'settings'

export interface NavItem {
  key: NavSectionKey
  label: string
  group: 'WORKSPACE' | 'ACCOUNT'
  icon: LucideIcon
  description: string
  implementedInUi02: boolean
}

export const NAV_ITEMS: NavItem[] = [
  {
    key: 'overview',
    label: 'Overview',
    group: 'WORKSPACE',
    icon: LayoutDashboard,
    description:
      'Continuous posture summary, trust score, run history, and compliance checks.',
    implementedInUi02: true,
  },
  {
    key: 'audits',
    label: 'Audits & Checks',
    group: 'WORKSPACE',
    icon: ClipboardCheck,
    description:
      'Searchable compliance checks, evidence inspection, mappings, approvals, and drift analysis.',
    implementedInUi02: true,
  },
  {
    key: 'frameworks',
    label: 'Frameworks',
    group: 'WORKSPACE',
    icon: BookOpen,
    description:
      'ISO/IEC 27001:2022 and India DPDP Act 2023 rule packs and control catalogs.',
    implementedInUi02: true,
  },
  {
    key: 'mappings',
    label: 'Control Mappings',
    group: 'WORKSPACE',
    icon: GitMerge,
    description:
      'Cross-framework equivalence mappings enabling one-proof, multi-law reuse.',
    implementedInUi02: true,
  },
  {
    key: 'evidence',
    label: 'Evidence Center',
    group: 'WORKSPACE',
    icon: FolderLock,
    description:
      'Collected GitHub & policy artifacts with SHA-256 content fingerprints.',
    implementedInUi02: true,
  },
  {
    key: 'ledger',
    label: 'Evidence Ledger',
    group: 'WORKSPACE',
    icon: ShieldCheck,
    description:
      'Hash-chained append-only JSONL ledger explorer and Merkle integrity verifier.',
    implementedInUi02: true,
  },
  {
    key: 'risk',
    label: 'Risk Management',
    group: 'WORKSPACE',
    icon: AlertTriangle,
    description:
      'Severity matrix, likelihood × impact scoring, ownership, and due dates.',
    implementedInUi02: true,
  },
  {
    key: 'approvals',
    label: 'Approvals',
    group: 'WORKSPACE',
    icon: CheckSquare,
    description:
      'Human-in-the-loop auditor sign-offs and tamper-evident decision trail.',
    implementedInUi02: true,
  },
  {
    key: 'reports',
    label: 'Reports',
    group: 'WORKSPACE',
    icon: FileBarChart2,
    description:
      'Auditor-ready CSV evidence packages and formatted PDF compliance reports.',
    implementedInUi02: true,
  },
  {
    key: 'settings',
    label: 'Settings / Profile',
    group: 'ACCOUNT',
    icon: UserCog,
    description:
      'Authenticated Google session identity and active workspace posture details.',
    implementedInUi02: true,
  },
]
