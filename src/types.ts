export interface CliProxyApiAccount {
  access_token?: string;
  id_token?: string;
  refresh_token?: string;
  account_id?: string;
  email?: string;
  expired?: string;
  [key: string]: unknown;
}

export interface Sub2ApiCredentials {
  access_token?: string;
  id_token?: string;
  refresh_token?: string;
  chatgpt_account_id?: string;
  email?: string;
  expires_at?: number;
}

export interface Sub2ApiAccount {
  name: string;
  platform: string;
  type: string;
  credentials: Sub2ApiCredentials;
  extra: Record<string, unknown>;
  concurrency: number;
  priority: number;
  rate_multiplier: number;
  auto_pause_on_expired: boolean;
}

export interface Sub2ApiExport {
  exported_at: string;
  proxies: unknown[];
  accounts: Sub2ApiAccount[];
}

export type FormatType = "cpa_dir" | "cpa_single" | "sub2api" | "unknown";

export interface DetectionResult {
  format: FormatType;
  description: string;
}

export interface ConversionStats {
  success: number;
  skipped: number;
  failed: number;
}

export interface FileEntry {
  name: string;
  content: string;
}

export interface ConversionResult {
  success: boolean;
  stats: ConversionStats;
  outputEntries: FileEntry[];
  outputFilename?: string;
}
