// -- Market Map shared types --

export interface MarketCompany {
  id: string;
  name: string;
  name_aliases: string[] | null;
  country: string;
  website: string | null;
  verticals: string[];
  company_type: string;
  tier: string;
  employee_count_range: string | null;
  revenue_range: string | null;
  linkedin_url: string | null;
  description: string | null;
  tags: string[] | null;
  logo_url: string | null;
  is_existing_customer: boolean;
  relationship_type: string | null;
  promoted_to_sales_at: string | null;
  sales_distributor_id: string | null;
  facilities_count?: number;
  chemistry_edges_count?: number;
  best_confidence?: string;
  primary_location?: string | null;
  created_at: string;
  updated_at: string;
}

export interface MarketFacility {
  id: string;
  company_id: string;
  name: string;
  address: string | null;
  city: string | null;
  state_province: string | null;
  country: string;
  latitude: number | null;
  longitude: number | null;
  facility_type: string;
  gmp_status: string | null;
  chemistry_edges_count?: number;
}

export interface MarketLicense {
  id: string;
  facility_id: string;
  license_type: string;
  license_number: string | null;
  regulator_url: string | null;
  issued_date: string | null;
  expiry_date: string | null;
  status: string;
}

export interface MarketChemistryEdge {
  id: string;
  facility_id: string;
  molecule_id: string | null;
  family_id: string;
  confidence: string;
  usage_context: string | null;
  estimated_volume_kg: number | null;
  first_seen_at: string;
  last_confirmed_at: string;
  molecule_name?: string;
  family_name?: string;
  evidence?: MarketEvidence[];
}

export interface MarketEvidence {
  id: string;
  chemistry_edge_id: string;
  source_type: string;
  source_id: string | null;
  source_url: string | null;
  excerpt: string | null;
  extracted_at: string;
}

export interface MarketChemistryFamily {
  id: string;
  name: string;
  description: string | null;
  hs_codes: string[] | null;
  molecule_count?: number;
  edge_count?: number;
}

export interface MarketChemistryMolecule {
  id: string;
  family_id: string;
  cas_number: string;
  iupac_name: string | null;
  common_names: string[] | null;
  molecular_formula: string | null;
  family_name?: string;
  edge_count?: number;
}

export interface MarketRepCandidate {
  id: string;
  full_name: string;
  first_name: string | null;
  last_name: string | null;
  job_title: string | null;
  headline: string | null;
  company_name: string | null;
  company_domain: string | null;
  email: string | null;
  personal_email: string | null;
  linkedin_url: string | null;
  mobile_number: string | null;
  city: string | null;
  state_province: string | null;
  country: string | null;
  vertical_fit: string[] | null;
  source_type: string;
  graduation_year: number | null;
  estimated_age: number | null;
  retirement_tier: string | null;
  contact_score: number;
  title_score: number;
  source_score: number;
  geo_score: number;
  retirement_bonus: number;
  final_score: number;
  status: string;
  converted_contact_id: string | null;
  found_at: string;
  last_contacted_at: string | null;
}

// Map-specific RA type (subset of MarketRepCandidate for map rendering)
export interface MapRA {
  id: string;
  full_name: string;
  job_title: string | null;
  company_name: string | null;
  company_domain: string | null;
  company_type: string;
  verticals: string[];
  latitude: number | null;
  longitude: number | null;
  city: string | null;
  state: string | null;
  linkedin_url: string | null;
  seniority_level: string | null;
  title_score: number;
  final_score: number;
}

export interface RadiusFacility {
  id: string;
  facility_name: string;
  city: string | null;
  state: string | null;
  latitude: number;
  longitude: number;
  company_id: string;
  company_name: string;
  verticals: string[];
  tier: string;
  distance_km: number;
  chemistry_families: string[];
}

export interface RadiusResult {
  rep: {
    id: string;
    full_name: string;
    job_title: string | null;
    company_name: string | null;
    latitude: number;
    longitude: number;
  };
  radius_km: number;
  facilities: RadiusFacility[];
  total_customers: number;
  total_facilities: number;
}

export interface MarketRepCompanyLink {
  id: string;
  rep_id: string;
  company_id: string;
  facility_id: string | null;
  distance_km: number;
  match_score: number;
  is_primary: boolean;
  company_name?: string;
  company_country?: string;
  chemistry_summary?: string;
  best_confidence?: string;
}

export interface MarketRepOutreach {
  id: string;
  rep_id: string;
  channel: string;
  action: string;
  details: string | null;
  performed_by: string | null;
  performed_at: string;
  performer_name?: string;
}

export interface MarketSourceRun {
  id: string;
  source_type: string;
  started_at: string;
  completed_at: string | null;
  status: string;
  rows_fetched: number;
  rows_new: number;
  rows_updated: number;
  error_message: string | null;
}

export interface MarketCandidate {
  id: string;
  source_run_id: string;
  source_type: string;
  raw_name: string;
  raw_address: string | null;
  raw_country: string | null;
  resolved_company_id: string | null;
  resolved_facility_id: string | null;
  resolution_method: string | null;
  resolution_score: number | null;
}

export interface MarketCoverageSnapshot {
  id: string;
  snapshot_date: string;
  vertical: string;
  tier: string;
  country: string;
  companies_count: number;
  facilities_count: number;
  chemistry_edges_count: number;
  confirmed_edges_count: number;
  source_types_active: string[] | null;
}

export interface MarketDashboardStats {
  total_companies: number;
  total_facilities: number;
  total_chemistry_edges: number;
  companies_mtd_delta: number;
  facilities_mtd_delta: number;
  edges_mtd_delta: number;
  coverage_by_vertical_tier: CoverageCell[];
  country_breakdown: CountryRow[];
  recent_source_runs: MarketSourceRun[];
}

export interface CoverageCell {
  vertical: string;
  tier: string;
  companies_count: number;
  target_pct: number;
}

export interface CountryRow {
  country: string;
  companies: number;
  facilities: number;
  confirmed_edges: number;
  probable_edges: number;
}

export interface PromotionCandidate {
  company: MarketCompany;
  chemistry_families: string[];
  best_confidence: string;
  facilities_count: number;
  rule_match_reasons: string[];
}

export interface ApifyCostSummary {
  month: string;
  leads_enriched: number;
  credits_used: number;
  estimated_cost_usd: number;
}

// -- Constants --

export const VERTICALS = ["pharma", "hpc", "ff"] as const;
export const TIERS = ["tier_1", "tier_2", "tier_3"] as const;
export const CONFIDENCE_LEVELS = ["confirmed", "probable", "possible"] as const;
export const COMPANY_TYPES = ["manufacturer", "distributor", "cmo", "brand_owner", "trader"] as const;
export const REP_STATUSES = ["new", "contacted", "interested", "converted", "rejected"] as const;
export const RETIREMENT_TIERS = ["tier_1", "tier_2", "tier_3", "active"] as const;

export const VERTICAL_LABELS: Record<string, string> = {
  pharma: "Pharma",
  hpc: "HPC",
  ff: "F&F",
};

export const TIER_LABELS: Record<string, string> = {
  tier_1: "Tier 1",
  tier_2: "Tier 2",
  tier_3: "Tier 3",
};

export const CONFIDENCE_VARIANTS: Record<string, "success" | "warning" | "default"> = {
  confirmed: "success",
  probable: "warning",
  possible: "default",
};

export const REP_STATUS_VARIANTS: Record<string, "default" | "info" | "warning" | "success" | "error"> = {
  new: "default",
  contacted: "info",
  interested: "warning",
  converted: "success",
  rejected: "error",
};

export const RETIREMENT_TIER_LABELS: Record<string, string> = {
  tier_1: "60+ (Tier 1)",
  tier_2: "55-59 (Tier 2)",
  tier_3: "50-54 (Tier 3)",
  active: "Active (<50)",
};

export const SOURCE_RUN_STATUS_VARIANTS: Record<string, "success" | "warning" | "error" | "info"> = {
  running: "info",
  completed: "success",
  failed: "error",
};

// BU color pills — distinct colors for easy visual identification
export const BU_PILL_COLORS: Record<string, { bg: string; text: string; label: string }> = {
  pharma: { bg: "#DBEAFE", text: "#1E40AF", label: "Pharma" },
  hpc: { bg: "#F3E8FF", text: "#7C3AED", label: "HPC" },
  ff: { bg: "#FEF3C7", text: "#D97706", label: "F&F" },
};

export const RELATIONSHIP_LABELS: Record<string, { label: string; variant: "success" | "warning" | "info" | "default" }> = {
  prospect: { label: "Prospect", variant: "success" },
  competitor: { label: "Competitor", variant: "warning" },
  distributor: { label: "Distributor", variant: "info" },
};
