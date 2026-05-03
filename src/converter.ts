import type {
  CliProxyApiAccount,
  Sub2ApiAccount,
  Sub2ApiCredentials,
  Sub2ApiExport,
  DetectionResult,
  FileEntry,
  ConversionResult,
  ConversionStats,
} from "./types";

// ============== Time Conversion ==============

function isoToUnix(isoStr: string): number | null {
  if (!isoStr) return null;
  const date = new Date(isoStr);
  if (isNaN(date.getTime())) return null;
  return Math.floor(date.getTime() / 1000);
}

function unixToIso(unixTs: number | null | undefined): string {
  if (unixTs == null) return "";
  try {
    const date = new Date(unixTs * 1000);
    return date.toISOString().replace(/\.\d{3}Z$/, "Z");
  } catch {
    return "";
  }
}

// ============== Field Mappings ==============

const CPA_TO_CREDENTIALS_MAPPING: Record<string, string> = {
  access_token: "access_token",
  id_token: "id_token",
  refresh_token: "refresh_token",
  account_id: "chatgpt_account_id",
  email: "email",
};

const CPA_SPECIAL_FIELDS = new Set(["expired"]);

const CPA_TO_EXTRA_FIELDS = new Set([
  "password", "source", "type", "disabled", "mailbox", "mail_provider",
  "health_status", "backup_written", "cpa_sync_status", "created_at",
  "last_cpa_sync_at", "last_cpa_sync_error", "last_probe_at",
  "last_probe_detail", "last_probe_result", "last_probe_status_code",
  "last_refresh",
]);

// ============== Conversion Functions ==============

export function cpaToSub2api(
  cpaData: CliProxyApiAccount,
  name: string,
  platform = "openai",
  accountType = "oauth",
  concurrency = 3,
  priority = 50,
): Sub2ApiAccount {
  const credentials: Sub2ApiCredentials = {};
  const extra: Record<string, unknown> = {};

  // Map credential fields
  for (const [cpaKey, subKey] of Object.entries(CPA_TO_CREDENTIALS_MAPPING)) {
    const val = cpaData[cpaKey];
    if (val != null && val !== "") {
      (credentials as Record<string, unknown>)[subKey] = val;
    }
  }

  // Special: expired -> expires_at
  if (cpaData.expired) {
    const expiresAt = isoToUnix(cpaData.expired);
    if (expiresAt != null) {
      credentials.expires_at = expiresAt;
    }
  }

  // Remaining fields into extra
  const mappedKeys = new Set([
    ...Object.keys(CPA_TO_CREDENTIALS_MAPPING),
    ...CPA_SPECIAL_FIELDS,
    ...CPA_TO_EXTRA_FIELDS,
  ]);
  for (const [key, value] of Object.entries(cpaData)) {
    if (!mappedKeys.has(key) && value != null && value !== "") {
      extra[key] = value;
    }
  }

  return {
    name,
    platform,
    type: accountType,
    credentials,
    extra,
    concurrency,
    priority,
    rate_multiplier: 1,
    auto_pause_on_expired: true,
  };
}

export function sub2apiToCpa(account: Sub2ApiAccount): CliProxyApiAccount {
  const cpaData: CliProxyApiAccount = {};
  const credentials = account.credentials ?? {};
  const extra = account.extra ?? {};

  // Reverse map credential fields
  for (const [subKey, cpaKey] of Object.entries(CPA_TO_CREDENTIALS_MAPPING)) {
    const val = (credentials as Record<string, unknown>)[cpaKey];
    if (val != null) {
      cpaData[subKey] = val;
    }
  }

  // Special: expires_at -> expired
  if (credentials.expires_at != null) {
    cpaData.expired = unixToIso(credentials.expires_at);
  }

  // Flatten extra fields
  for (const [key, value] of Object.entries(extra)) {
    if (!(key in cpaData)) {
      cpaData[key] = value;
    }
  }

  return cpaData;
}

// ============== Format Detection ==============

/**
 * Detect format from uploaded files.
 * Multiple files → cpa_dir
 * Single file: check content for "accounts" array (sub2api) or access_token (cpa_single)
 */
export function detectFormat(files: FileEntry[]): DetectionResult {
  if (files.length === 0) {
    return { format: "unknown", description: "未上传任何文件" };
  }

  if (files.length > 1) {
    const jsonFiles = files.filter((f) => f.name.endsWith(".json"));
    return {
      format: "cpa_dir",
      description: `cliProxyAPI 文件夹（包含 ${jsonFiles.length} 个 JSON 文件）`,
    };
  }

  const file = files[0];

  if (!file.name.toLowerCase().endsWith(".json")) {
    return { format: "unknown", description: `不支持的文件类型: ${file.name}` };
  }

  try {
    const data = JSON.parse(file.content);
    if (typeof data !== "object" || data === null || Array.isArray(data)) {
      return { format: "unknown", description: "JSON 顶层不是对象" };
    }

    // Detect sub2api: top-level "accounts" key (array)
    if ("accounts" in data && Array.isArray(data.accounts)) {
      return {
        format: "sub2api",
        description: `sub2api 格式文件（包含 ${data.accounts.length} 个账户）`,
      };
    }

    // Detect single CPA file: has access_token or refresh_token
    if ("access_token" in data || "refresh_token" in data) {
      const email = data.email ?? "未知";
      return {
        format: "cpa_single",
        description: `单个 cliProxyAPI 文件（邮箱: ${email}）`,
      };
    }

    return {
      format: "unknown",
      description: "无法识别的 JSON 格式（缺少 accounts 键或 access_token/refresh_token 字段）",
    };
  } catch (e) {
    return { format: "unknown", description: `JSON 解析失败: ${(e as Error).message}` };
  }
}

// ============== Sanitization ==============

function sanitizeFilename(name: string): string {
  const invalidChars = '<>:"/\\|?*';
  let result = name;
  for (const c of invalidChars) {
    result = result.replaceAll(c, "_");
  }
  return result;
}

// ============== High-Level Operations ==============

/**
 * CPA → Sub2API: Merge one or more CPA files into a single Sub2API export
 */
export function convertCpaToSub2api(
  files: FileEntry[],
  platform = "openai",
  accountType = "oauth",
  concurrency = 3,
  priority = 50,
): ConversionResult {
  const stats: ConversionStats = { success: 0, skipped: 0, failed: 0 };
  const accounts: Sub2ApiAccount[] = [];

  for (let i = 0; i < files.length; i++) {
    const file = files[i];
    if (!file.name.toLowerCase().endsWith(".json")) {
      stats.skipped++;
      continue;
    }
    try {
      const cpaData = JSON.parse(file.content) as CliProxyApiAccount;
      const name = cpaData.email ?? file.name.replace(/\.json$/i, "");
      const account = cpaToSub2api(cpaData, name, platform, accountType, concurrency, priority);
      accounts.push(account);
      stats.success++;
    } catch {
      stats.failed++;
    }
  }

  const exportData: Sub2ApiExport = {
    exported_at: new Date().toISOString().replace(/\.\d{3}Z$/, "Z"),
    proxies: [],
    accounts,
  };

  const outputFilename = "sub2api_accounts_import.json";

  return {
    success: stats.failed === 0,
    stats,
    outputEntries: [
      { name: outputFilename, content: JSON.stringify(exportData, null, 2) },
    ],
    outputFilename,
  };
}

/**
 * Sub2API → CPA: Split a Sub2API export into individual CPA files
 */
export function convertSub2apiToCpa(files: FileEntry[]): ConversionResult {
  const stats: ConversionStats = { success: 0, skipped: 0, failed: 0 };
  const outputEntries: FileEntry[] = [];

  if (files.length !== 1) {
    return {
      success: false,
      stats,
      outputEntries: [],
    };
  }

  try {
    const data = JSON.parse(files[0].content) as Sub2ApiExport;
    const accounts = data.accounts ?? [];

    for (let i = 0; i < accounts.length; i++) {
      const account = accounts[i];
      const accountType = account.type ?? "";

      if (accountType !== "oauth") {
        stats.skipped++;
        continue;
      }

      try {
        const cpaData = sub2apiToCpa(account);
        const email = cpaData.email;
        let filename: string;
        if (email) {
          filename = sanitizeFilename(email) + ".json";
        } else {
          filename = `account_${i + 1}.json`;
        }
        outputEntries.push({ name: filename, content: JSON.stringify(cpaData, null, 2) });
        stats.success++;
      } catch {
        stats.failed++;
      }
    }
  } catch {
    stats.failed++;
  }

  return {
    success: stats.failed === 0,
    stats,
    outputEntries,
    outputFilename: "cpa_output",
  };
}
