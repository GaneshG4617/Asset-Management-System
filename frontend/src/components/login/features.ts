import type { ComponentType } from 'react';
import { IconAssign, IconAudit, IconInventory, IconRepair } from './icons';

export interface LoginFeature {
  id: string;
  kicker: string;
  title: string;
  description: string;
  tags: string[];
  tone: 'inventory' | 'assignment' | 'repairs' | 'audit';
  icon: ComponentType;
}

export const LOGIN_FEATURES: LoginFeature[] = [
  {
    id: 'inventory',
    kicker: 'Inventory',
    title: 'One register for every asset',
    description:
      'Record laptops, monitors, and peripherals with asset code, serial number, vendor, specifications, and current status.',
    tags: ['Asset codes', 'Serial numbers', 'Vendors', 'Live status'],
    tone: 'inventory',
    icon: IconInventory,
  },
  {
    id: 'assignment',
    kicker: 'Custody',
    title: 'Know who holds each asset',
    description:
      'Assign hardware to employees, capture condition on handover, then return or reassign without losing the chain of custody.',
    tags: ['Assign', 'Return', 'Reassign', 'Condition'],
    tone: 'assignment',
    icon: IconAssign,
  },
  {
    id: 'repairs',
    kicker: 'Service',
    title: 'Repair, restore, or retire',
    description:
      'Log faults, repair vendors, and costs. When an item is beyond use, dump it from the register with a recorded reason.',
    tags: ['Repairs', 'Vendors', 'Costs', 'Disposal'],
    tone: 'repairs',
    icon: IconRepair,
  },
  {
    id: 'audit',
    kicker: 'History',
    title: 'An immutable timeline',
    description:
      'Every assignment, return, repair, and disposal is written to the asset record so operations can see who changed what, and when.',
    tags: ['Timeline', 'Who / when', 'Audit trail'],
    tone: 'audit',
    icon: IconAudit,
  },
];
