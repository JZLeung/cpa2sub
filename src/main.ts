import "./style.css";
import type { FileEntry, FormatType, ConversionResult } from "./types";
import { detectFormat, convertCpaToSub2api, convertSub2apiToCpa } from "./converter";

// --- State ---
let uploadedFiles: FileEntry[] = [];
let conversionResult: ConversionResult | null = null;

// --- DOM refs ---
const uploadZone = document.getElementById("upload-zone")!;
const fileInput = document.getElementById("file-input") as HTMLInputElement;
const fileListEl = document.getElementById("file-list")!;
const detectionCard = document.getElementById("detection-card")!;
const detectionBadge = document.getElementById("detection-badge")!;
const detectionDesc = document.getElementById("detection-desc")!;
const convertSection = document.getElementById("convert-section")!;
const convertDirection = document.getElementById("convert-direction")!;
const convertBtn = document.getElementById("convert-btn") as HTMLButtonElement;
const resultCard = document.getElementById("result-card")!;
const statsEl = document.getElementById("stats")!;
const downloadSection = document.getElementById("download-section")!;
const downloadList = document.getElementById("download-list")!;
const clearBtn = document.getElementById("clear-btn") as HTMLButtonElement;
const optionsSection = document.getElementById("options-section")!;
const platformSelect = document.getElementById("platform") as HTMLSelectElement;
const accountTypeSelect = document.getElementById("account-type") as HTMLSelectElement;
const concurrencyInput = document.getElementById("concurrency") as HTMLInputElement;
const priorityInput = document.getElementById("priority") as HTMLInputElement;

// --- Helpers ---
function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function readFileAsText(file: File): Promise<FileEntry> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      resolve({ name: file.name, content: reader.result as string });
    };
    reader.onerror = () => reject(new Error(`Failed to read ${file.name}`));
    reader.readAsText(file);
  });
}

// --- Upload handling ---
async function handleFiles(files: FileList | File[]) {
  const fileArray = Array.from(files).filter((f) => f.name.endsWith(".json"));
  if (fileArray.length === 0) {
    // Allow non-JSON files too — they'll be filtered in conversion
    for (const f of Array.from(files)) {
      fileArray.push(f);
    }
  }

  const entries = await Promise.all(fileArray.map(readFileAsText));

  // Merge with existing files
  const existingNames = new Set(uploadedFiles.map((f) => f.name));
  for (const entry of entries) {
    if (!existingNames.has(entry.name)) {
      uploadedFiles.push(entry);
      existingNames.add(entry.name);
    }
  }

  renderFileList();
  runDetection();
}

function removeFile(name: string) {
  uploadedFiles = uploadedFiles.filter((f) => f.name !== name);
  conversionResult = null;
  renderFileList();
  if (uploadedFiles.length === 0) {
    hideAllResults();
    uploadZone.classList.remove("has-files");
  } else {
    runDetection();
  }
}

function clearAll() {
  uploadedFiles = [];
  conversionResult = null;
  renderFileList();
  hideAllResults();
  uploadZone.classList.remove("has-files");
}

function hideAllResults() {
  detectionCard.classList.add("hidden");
  convertSection.classList.add("hidden");
  optionsSection.classList.add("hidden");
  resultCard.classList.add("hidden");
}

// --- Render file list ---
function renderFileList() {
  if (uploadedFiles.length === 0) {
    fileListEl.innerHTML = "";
    return;
  }

  uploadZone.classList.add("has-files");

  fileListEl.innerHTML = uploadedFiles
    .map(
      (f) => `
      <div class="file-item">
        <span class="file-name">${escapeHtml(f.name)}</span>
        <span class="file-size">${formatFileSize(new Blob([f.content]).size)}</span>
        <button class="file-remove" data-file="${escapeHtml(f.name)}" title="移除">✕</button>
      </div>`,
    )
    .join("");

  // Bind remove buttons
  fileListEl.querySelectorAll(".file-remove").forEach((btn) => {
    btn.addEventListener("click", () => removeFile((btn as HTMLElement).dataset.file!));
  });
}

function escapeHtml(text: string): string {
  const div = document.createElement("div");
  div.appendChild(document.createTextNode(text));
  return div.innerHTML;
}

// --- Detection ---
function runDetection() {
  const result = detectFormat(uploadedFiles);
  detectionCard.classList.remove("hidden");

  if (result.format === "unknown") {
    detectionBadge.className = "detection-badge error";
    detectionBadge.textContent = "无法识别";
    detectionDesc.textContent = result.description;
    convertSection.classList.add("hidden");
    optionsSection.classList.add("hidden");
    convertBtn.disabled = true;
    return;
  }

  detectionBadge.className = "detection-badge success";
  detectionBadge.textContent = formatLabel(result.format);
  detectionDesc.textContent = result.description;

  // Show conversion direction
  const isCpa = result.format === "cpa_dir" || result.format === "cpa_single";
  const directionEl = convertDirection.querySelector(".direction-text")!;
  if (isCpa) {
    directionEl.textContent = "cliProxyAPI → sub2api";
    optionsSection.classList.remove("hidden");
  } else {
    directionEl.textContent = "sub2api → cliProxyAPI";
    optionsSection.classList.add("hidden");
  }

  convertSection.classList.remove("hidden");
  convertBtn.disabled = false;
}

function formatLabel(format: FormatType): string {
  switch (format) {
    case "cpa_dir":
      return "cliProxyAPI 文件夹";
    case "cpa_single":
      return "单个 cliProxyAPI";
    case "sub2api":
      return "sub2api 格式";
    default:
      return "未知";
  }
}

// --- Conversion ---
function doConvert() {
  const result = detectFormat(uploadedFiles);
  const isCpa = result.format === "cpa_dir" || result.format === "cpa_single";

  let conversion: ConversionResult;
  if (isCpa) {
    conversion = convertCpaToSub2api(
      uploadedFiles,
      platformSelect.value,
      accountTypeSelect.value,
      Number(concurrencyInput.value) || 3,
      Number(priorityInput.value) || 50,
    );
  } else {
    conversion = convertSub2apiToCpa(uploadedFiles);
  }

  conversionResult = conversion;
  renderResult(conversion, isCpa);
}

function renderResult(result: ConversionResult, isCpa: boolean) {
  resultCard.classList.remove("hidden");

  // Stats
  statsEl.innerHTML = `
    <div class="stats-grid">
      <div class="stat-item">
        <div class="stat-value success">${result.stats.success}</div>
        <div class="stat-label">成功</div>
      </div>
      <div class="stat-item">
        <div class="stat-value skipped">${result.stats.skipped}</div>
        <div class="stat-label">跳过</div>
      </div>
      <div class="stat-item">
        <div class="stat-value failed">${result.stats.failed}</div>
        <div class="stat-label">失败</div>
      </div>
    </div>
  `;

  // Download entries
  if (result.outputEntries.length === 0) {
    downloadSection.classList.add("hidden");
    return;
  }

  downloadSection.classList.remove("hidden");

  if (isCpa) {
    // Single file download for CPA → Sub2API
    const entry = result.outputEntries[0];
    downloadList.innerHTML = `
      <div class="download-item">
        <span class="download-name">${escapeHtml(entry.name)}</span>
        <button class="btn btn-success download-single" data-index="0">下载</button>
      </div>`;
  } else {
    // Multiple file download for Sub2API → CPA
    const entriesHtml = result.outputEntries
      .slice(0, 20)
      .map(
        (entry, i) => `
        <div class="download-item">
          <span class="download-name">${escapeHtml(entry.name)}</span>
          <button class="btn btn-ghost download-single" data-index="${i}">下载</button>
        </div>`,
      )
      .join("");

    const moreText =
      result.outputEntries.length > 20
        ? `<p style="font-size:0.8rem;color:var(--text-dim);margin-top:8px;">...以及另外 ${result.outputEntries.length - 20} 个文件</p>`
        : "";

    downloadList.innerHTML = `
      <div style="margin-bottom:10px;">
        <button class="btn btn-success" id="download-all-zip">📦 下载全部 (ZIP)</button>
      </div>
      ${entriesHtml}
      ${moreText}`;

    // Bind download-all
    document.getElementById("download-all-zip")!.addEventListener("click", downloadAllAsZip);
  }

  // Bind individual downloads
  downloadList.querySelectorAll(".download-single").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = Number((btn as HTMLElement).dataset.index);
      downloadSingle(idx);
    });
  });
}

function downloadSingle(index: number) {
  if (!conversionResult) return;
  const entry = conversionResult.outputEntries[index];
  if (!entry) return;

  const blob = new Blob([entry.content], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = entry.name;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

async function downloadAllAsZip() {
  if (!conversionResult) return;

  const JSZip = (await import("jszip")).default;
  const zip = new JSZip();

  for (const entry of conversionResult.outputEntries) {
    zip.file(entry.name, entry.content);
  }

  const blob = await zip.generateAsync({ type: "blob" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "cpa_output.zip";
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

// --- Event bindings ---
// Upload zone click
uploadZone.addEventListener("click", () => fileInput.click());

// File input change
fileInput.addEventListener("change", () => {
  if (fileInput.files && fileInput.files.length > 0) {
    handleFiles(fileInput.files);
    fileInput.value = "";
  }
});

// Drag and drop
uploadZone.addEventListener("dragover", (e) => {
  e.preventDefault();
  uploadZone.classList.add("drag-over");
});

uploadZone.addEventListener("dragleave", () => {
  uploadZone.classList.remove("drag-over");
});

uploadZone.addEventListener("drop", (e) => {
  e.preventDefault();
  uploadZone.classList.remove("drag-over");
  if (e.dataTransfer?.files && e.dataTransfer.files.length > 0) {
    // If a directory is dropped, File API gives us the files inside
    handleFiles(e.dataTransfer.files);
  }
});

// Convert button
convertBtn.addEventListener("click", doConvert);

// Clear button
clearBtn.addEventListener("click", clearAll);

// --- Init ---
hideAllResults();
