import type { components } from './schema'

type S = components['schemas']
export type Finisher = S['Finisher']
export type ExposureSummary = S['ExposureSummary']
export type StatusBucket = S['StatusBucket']
export type ToyRow = S['ToyRow']
export type ToyDetail = S['ToyDetail']
export type BomLine = S['BomLine']
export type Source = S['Source']
export type SupplierRow = S['SupplierRow']
export type SupplierDetail = S['SupplierDetail']
export type FlagOut = S['FlagOut']
export type FlagPreview = S['FlagPreview']
export type Status = ToyRow['status']
export type ActionPlan = S['ActionPlan']
export type PartSourcing = S['PartSourcing']
export type Alternative = S['Alternative']
export type FlagStatus = FlagOut['status']
export type RetailerNotice = S['RetailerNotice']
export type RelatedSupplier = S['RelatedSupplier']
export type RelatedRisk = S['RelatedRisk']
export type FinisherImpact = S['FinisherImpact']


export type SupplierRiskReport = {
  supplier_id: string
  assessment_date: string
  factory_count: number
  active_flag: number
}

export type ToyRiskReport = {
  finisher_id: string
  toy_id: string
  assessment_date: string
  risk_status: 'CLEAR' | 'POSSIBLE' | 'CONFIRMED'
  affected_part_count: number
}

export type HistoricalTrend = {
  assessment_date: string
  total_toys: number
  clear_toys: number
  possible_toys: number
  confirmed_toys: number
  active_suppliers: number
}

export type AnalyticsReports = {
  supplier_risk: SupplierRiskReport[]
  toy_risk: ToyRiskReport[]
  historical_trends: HistoricalTrend[]
}