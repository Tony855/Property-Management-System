import { useCallback, useEffect, useMemo, useState, type ChangeEvent } from "react";
import { FileSpreadsheet, RefreshCw, Upload, Search, CheckCircle2, Ban } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../lib/api";

type Organization = { id: string; name: string; org_type: string };
type ImportBatch = { id: string; organization_id: string; source_file_name: string; file_sha256: string; row_count: number; total_credits_usd: number; total_debits_usd: number; status: string; imported_at: string };
type StatementLine = { id: string; line_number: number; transaction_date: string; amount_usd: number; direction: string; counterparty?: string | null; reference?: string | null; description?: string | null; reconciliation_status: string; matched_payment_id?: string | null };
type Suggestion = { id: string; line_id: string; payment_id: string; invoice_id?: string | null; confidence_score: number; match_reason: string; latest_decision?: string | null };
type ParsedLine = { line_number: number; transaction_date: string; amount_usd: string; direction: "CREDIT" | "DEBIT"; counterparty?: string; reference?: string; description?: string; raw_payload: Record<string, string> };

function parseCsv(source: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [], cell = "", quoted = false;
  for (let i = 0; i < source.length; i++) {
    const ch = source[i];
    if (quoted) {
      if (ch === '"' && source[i + 1] === '"') { cell += '"'; i++; }
      else if (ch === '"') quoted = false;
      else cell += ch;
    } else if (ch === '"') quoted = true;
    else if (ch === ",") { row.push(cell); cell = ""; }
    else if (ch === "\n") { row.push(cell.replace(/\r$/, "")); rows.push(row); row = []; cell = ""; }
    else cell += ch;
  }
  if (quoted) throw new Error("CSV 文件包含未闭合的引号");
  if (cell.length || row.length) { row.push(cell.replace(/\r$/, "")); rows.push(row); }
  return rows.filter(r => r.some(v => v.trim().length));
}

function parseDate(value: string): string {
  const v = value.trim();
  if (/^\d{4}-\d{2}-\d{2}$/.test(v)) return v;
  const dmy = v.match(/^(\d{1,2})[/.](\d{1,2})[/.](\d{4})$/);
  if (dmy) {
    const iso = `${dmy[3]}-${dmy[2].padStart(2, "0")}-${dmy[1].padStart(2, "0")}`;
    const checked = new Date(iso + "T00:00:00Z");
    if (Number.isNaN(checked.getTime()) || checked.toISOString().slice(0, 10) !== iso) throw new Error(`流水日期无效：${v}`);
    return iso;
  }
  const parsed = new Date(v);
  if (Number.isNaN(parsed.getTime())) throw new Error(`无法识别流水日期：${v}`);
  return parsed.toISOString().slice(0, 10);
}

function normalizeDirection(value: string, amount: number): "CREDIT" | "DEBIT" {
  const v = value.trim().toLowerCase();
  if (["credit", "cr", "in", "deposit", "入账", "收入", "贷"].includes(v)) return "CREDIT";
  if (["debit", "dr", "out", "withdrawal", "出账", "支出", "借"].includes(v)) return "DEBIT";
  if (!v && amount < 0) return "DEBIT";
  if (!v && amount > 0) return "CREDIT";
  throw new Error(`无法识别收支方向：${value}`);
}

async function parseStatementFile(file: File): Promise<{ lines: ParsedLine[]; sha256: string }> {
  if (file.size > 5 * 1024 * 1024) throw new Error("CSV 文件不能超过 5 MB");
  const bytes = await file.arrayBuffer();
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  const sha256 = Array.from(new Uint8Array(digest)).map(x => x.toString(16).padStart(2, "0")).join("");
  const text = (await file.text()).replace(/^\uFEFF/, "");
  const rows = parseCsv(text);
  if (rows.length < 2) throw new Error("CSV 至少需要一行表头和一行流水数据");
  const headers = rows[0].map(x => x.trim().toLowerCase());
  const find = (...keys: string[]) => headers.findIndex(h => keys.includes(h));
  const dateIndex = find("date", "transaction_date", "交易日期", "日期");
  const amountIndex = find("amount", "amount_usd", "金额", "交易金额");
  const directionIndex = find("direction", "type", "收支方向", "收支");
  const counterpartyIndex = find("counterparty", "name", "对方户名", "交易对方");
  const referenceIndex = find("reference", "bank_reference", "流水号", "参考号", "交易参考");
  const descriptionIndex = find("description", "备注", "摘要", "用途");
  if (dateIndex < 0 || amountIndex < 0) throw new Error("CSV 必须包含 date/交易日期 和 amount/金额 两列");
  const lines = rows.slice(1).map((values, index) => {
    const raw_payload: Record<string, string> = {};
    headers.forEach((header, i) => { raw_payload[header || `column_${i + 1}`] = values[i] || ""; });
    const rawAmount = (values[amountIndex] || "").replace(/[,$\s]/g, "");
    const amount = Number(rawAmount);
    if (!Number.isFinite(amount) || amount === 0 || Math.abs(amount * 100 - Math.round(amount * 100)) > 0.000001) throw new Error(`第 ${index + 2} 行金额无效（只支持两位小数）`);
    const direction = normalizeDirection(directionIndex >= 0 ? values[directionIndex] || "" : "", amount);
    return {
      line_number: index + 2,
      transaction_date: parseDate(values[dateIndex] || ""),
      amount_usd: Math.abs(amount).toFixed(2),
      direction,
      counterparty: counterpartyIndex >= 0 ? values[counterpartyIndex]?.trim() : undefined,
      reference: referenceIndex >= 0 ? values[referenceIndex]?.trim() : undefined,
      description: descriptionIndex >= 0 ? values[descriptionIndex]?.trim() : undefined,
      raw_payload,
    };
  });
  if (!lines.length || lines.length > 5000) throw new Error("流水行数必须为 1–5000 行");
  return { lines, sha256 };
}

function errorText(error: unknown) { return error instanceof Error ? error.message : "操作失败"; }

export function FinanceReconciliationPage() {
  const { session } = useAuth();
  const token = session?.kind === "tenant" ? session.token : "";
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [organizationId, setOrganizationId] = useState("");
  const [batches, setBatches] = useState<ImportBatch[]>([]);
  const [selectedImportId, setSelectedImportId] = useState("");
  const [lines, setLines] = useState<StatementLine[]>([]);
  const [lineTotal, setLineTotal] = useState(0);
  const [lineOffset, setLineOffset] = useState(0);
  const [suggestions, setSuggestions] = useState<Record<string, Suggestion[]>>({});
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ParsedLine[]>([]);
  const [fileHash, setFileHash] = useState("");
  const [selectedPayment, setSelectedPayment] = useState<Record<string, string>>({});
  const [manualPaymentByLine, setManualPaymentByLine] = useState<Record<string, string>>({});
  const [reason, setReason] = useState("已核对银行原始流水和系统收款记录");
  const [busy, setBusy] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const selectedBatch = useMemo(() => batches.find(x => x.id === selectedImportId), [batches, selectedImportId]);
  const visibleLines = lines;
  const linePageSize = 100;

  const loadOrganizations = useCallback(async () => {
    if (!token) return;
    const result = await apiRequest<Organization[]>("/organizations", token);
    setOrganizations(result);
    setOrganizationId(current => current || result[0]?.id || "");
  }, [token]);

  const loadBatches = useCallback(async () => {
    if (!token || !organizationId) { setBatches([]); return; }
    const result = await apiRequest<{items: ImportBatch[]; total: number}>(`/finance/bank-statements?organization_id=${encodeURIComponent(organizationId)}`, token);
    setBatches(result.items);
    setSelectedImportId(current => result.items.some(x => x.id === current) ? current : result.items[0]?.id || "");
  }, [token, organizationId]);

  const loadLines = useCallback(async () => {
    if (!token || !selectedImportId) { setLines([]); setLineTotal(0); setSuggestions({}); return; }
    const params = new URLSearchParams({ limit: String(linePageSize), offset: String(lineOffset) });
    if (statusFilter !== "ALL") params.set("status", statusFilter);
    const result = await apiRequest<{items: StatementLine[]; total: number}>(`/finance/bank-statements/${selectedImportId}/lines?${params.toString()}`, token);
    if (lineOffset > 0 && lineOffset >= result.total) {
      setLineOffset(Math.max(0, Math.floor((result.total - 1) / linePageSize) * linePageSize));
      return;
    }
    setLines(result.items); setLineTotal(result.total);
    const pendingIds = result.items.filter(x => x.reconciliation_status === "SUGGESTED").map(x => x.id);
    if (!pendingIds.length) { setSuggestions({}); return; }
    const suggestionParams = new URLSearchParams();
    pendingIds.forEach(id => suggestionParams.append("line_ids", id));
    const data = await apiRequest<Suggestion[]>(`/finance/bank-statements/${selectedImportId}/suggestions?${suggestionParams.toString()}`, token);
    const grouped: Record<string, Suggestion[]> = {};
    data.forEach(item => { (grouped[item.line_id] ||= []).push(item); });
    setSuggestions(grouped);
  }, [token, selectedImportId, lineOffset, statusFilter]);

  useEffect(() => {
    setLoading(true);
    loadOrganizations().catch(e => setError(errorText(e))).finally(() => setLoading(false));
  }, [loadOrganizations]);
  useEffect(() => { setSelectedImportId(""); setLineOffset(0); }, [organizationId]);
  useEffect(() => { setLineOffset(0); }, [selectedImportId, statusFilter]);
  useEffect(() => { loadBatches().catch(e => setError(errorText(e))); }, [loadBatches]);
  useEffect(() => { loadLines().catch(e => setError(errorText(e))); }, [loadLines]);

  async function perform(key: string, action: () => Promise<unknown>, success: string, refresh = true): Promise<boolean> {
    setBusy(key); setError(""); setNotice("");
    try {
      await action();
      setNotice(success);
      if (refresh) {
        try { await loadBatches(); await loadLines(); }
        catch (e) { setError("操作已成功，但刷新列表失败：" + errorText(e)); }
      }
      return true;
    } catch (e) { setError(errorText(e)); return false; }
    finally { setBusy(""); }
  }

  async function chooseFile(event: ChangeEvent<HTMLInputElement>) {
    const chosen = event.target.files?.[0] || null;
    setFile(chosen); setPreview([]); setFileHash(""); setError(""); setNotice("");
    if (!chosen) return;
    try {
      const parsed = await parseStatementFile(chosen);
      setPreview(parsed.lines); setFileHash(parsed.sha256);
    } catch (e) { setFile(null); setError(errorText(e)); }
  }

  async function importFile() {
    if (!file || !preview.length || !organizationId || !fileHash) return;
    const imported = await perform("import", () => apiRequest("/finance/bank-statements/import", token, {
      method: "POST", body: JSON.stringify({
        organization_id: organizationId, source_file_name: file.name,
        file_sha256: fileHash, lines: preview,
      }),
    }), "银行流水导入成功");
    if (imported) { setFile(null); setPreview([]); setFileHash(""); }
  }

  async function suggestMatches() {
    if (!selectedImportId) return;
    await perform("suggest", () => apiRequest(`/finance/bank-statements/${selectedImportId}/suggest-matches`, token, { method: "POST" }), "匹配建议已生成");
  }

  async function confirm(line: StatementLine, manualPaymentId?: string) {
    const paymentId = manualPaymentId || selectedPayment[line.id] || manualPaymentByLine[line.id];
    if (!paymentId) { setError("请选择要确认的银行转账支付"); return; }
    await perform("confirm-" + line.id, () => apiRequest(`/finance/bank-statement-lines/${line.id}/confirm`, token, {
      method: "POST", body: JSON.stringify({ payment_id: paymentId, reason }),
    }), "支付匹配已确认");
  }

  async function reject(line: StatementLine, paymentId: string) {
    await perform("reject-" + line.id, () => apiRequest(`/finance/bank-statement-lines/${line.id}/reject`, token, {
      method: "POST", body: JSON.stringify({ payment_id: paymentId, reason }),
    }), "匹配建议已拒绝");
  }

  async function ignore(line: StatementLine) {
    await perform("ignore-" + line.id, () => apiRequest(`/finance/bank-statement-lines/${line.id}/ignore`, token, {
      method: "POST", body: JSON.stringify({ reason }),
    }), "流水已标记忽略");
  }

  if (session?.kind !== "tenant") return null;
  return <div className="page-stack finance-recon-page">
    <div className="page-heading"><div><span className="eyebrow">FINANCE OPERATIONS</span><h1>银行流水与收款对账</h1><p>导入银行 CSV，生成候选支付匹配，再由有权限的财务人员人工确认。</p></div><button className="button button-secondary" onClick={() => { void loadBatches(); void loadLines(); }}><RefreshCw size={16}/>刷新</button></div>
    {loading && <div className="loading">正在加载对账组织…</div>}
    {error && <div className="alert alert-error" role="alert">{error}</div>}
    {notice && <div className="alert alert-success" role="status">{notice}</div>}
    <section className="panel">
      <div className="panel-heading"><div><h2><FileSpreadsheet size={18}/>导入银行流水 CSV</h2><p>支持 UTF-8 CSV；金额必须是 USD。文件在浏览器解析后只提交结构化流水行。</p></div></div>
      <div className="recon-import-grid">
        <label>对账组织<select value={organizationId} onChange={e => setOrganizationId(e.target.value)}><option value="">选择组织</option>{organizations.map(x => <option key={x.id} value={x.id}>{x.name} · {x.org_type}</option>)}</select></label>
        <label className="file-picker"><span>选择 CSV 文件（最大 5 MB）</span><input type="file" accept=".csv,text/csv" onChange={chooseFile}/></label>
      </div>
      {file && <div className="file-summary"><strong>{file.name}</strong><span>{preview.length} 行</span><small>SHA-256：{fileHash}</small></div>}
      {preview.length > 0 && <><div className="table-scroll"><table><thead><tr><th>行号</th><th>日期</th><th>方向</th><th>金额 USD</th><th>对方</th><th>参考号</th></tr></thead><tbody>{preview.slice(0,10).map(x => <tr key={x.line_number}><td>{x.line_number}</td><td>{x.transaction_date}</td><td>{x.direction}</td><td>{x.amount_usd}</td><td>{x.counterparty || "—"}</td><td>{x.reference || "—"}</td></tr>)}</tbody></table></div>{preview.length > 10 && <p className="muted">仅预览前 10 行，导入将提交全部 {preview.length} 行。</p>}<button className="button button-primary" disabled={!organizationId || !!busy} onClick={() => void importFile()}><Upload size={16}/>{busy === "import" ? "导入中…" : "确认导入流水"}</button></>}
    </section>
    <section className="panel">
      <div className="panel-heading"><div><h2>导入批次</h2><p>按组织查看历史文件及对账进度。</p></div><strong>{batches.length} 个批次</strong></div>
      <div className="batch-list">{batches.map(batch => <button key={batch.id} className={selectedImportId === batch.id ? "batch-item selected" : "batch-item"} onClick={() => setSelectedImportId(batch.id)}><span><strong>{batch.source_file_name}</strong><small>{new Date(batch.imported_at).toLocaleString()}</small></span><span className="batch-stats"><b>{batch.status}</b><small>{batch.row_count} 行 · 入账 {Number(batch.total_credits_usd).toFixed(2)} · 出账 {Number(batch.total_debits_usd).toFixed(2)}</small></span></button>)}{batches.length === 0 && <p className="muted">当前组织尚无流水导入记录。</p>}</div>
    </section>
    {selectedBatch && <section className="panel">
      <div className="panel-heading"><div><h2>流水匹配审核</h2><p>{selectedBatch.source_file_name} · {selectedBatch.file_sha256}</p></div><button className="button button-primary" disabled={!!busy} onClick={() => void suggestMatches()}><Search size={16}/>生成匹配建议</button></div>
      <div className="recon-toolbar"><label>状态筛选<select value={statusFilter} onChange={e => { setStatusFilter(e.target.value); setLineOffset(0); }}><option value="ALL">全部</option><option value="UNMATCHED">未匹配</option><option value="SUGGESTED">有建议</option><option value="MATCHED">已匹配</option><option value="IGNORED">已忽略</option></select></label><label>人工审核原因<input value={reason} onChange={e => setReason(e.target.value)} minLength={3}/></label></div>
      <div className="recon-pagination"><button className="button button-ghost button-small" disabled={lineOffset <= 0 || !!busy} onClick={() => setLineOffset(Math.max(0,lineOffset-linePageSize))}>上一页</button><span>显示 {lineTotal ? lineOffset + 1 : 0}–{Math.min(lineOffset + lines.length,lineTotal)} / {lineTotal} 行</span><button className="button button-ghost button-small" disabled={lineOffset + linePageSize >= lineTotal || !!busy} onClick={() => setLineOffset(lineOffset+linePageSize)}>下一页</button></div>
      <div className="table-scroll"><table className="recon-lines"><thead><tr><th>日期 / 行号</th><th>方向</th><th>金额 USD</th><th>交易信息</th><th>状态</th><th>匹配建议 / 操作</th></tr></thead><tbody>{visibleLines.map(line => <tr key={line.id}><td>{line.transaction_date}<small className="table-sub">#{line.line_number}</small></td><td>{line.direction}</td><td>{Number(line.amount_usd).toFixed(2)}</td><td>{line.counterparty || "—"}<small className="table-sub">{line.reference || line.description || ""}</small></td><td>{line.reconciliation_status}</td><td>{line.reconciliation_status === "SUGGESTED" ? <div className="suggestion-actions"><select value={selectedPayment[line.id] || ""} onChange={e => setSelectedPayment(v => ({...v,[line.id]:e.target.value}))}><option value="">选择支付记录</option>{(suggestions[line.id] || []).filter(x => x.latest_decision !== "REJECTED").map(x => <option key={x.payment_id} value={x.payment_id}>{x.payment_id.slice(0,10)} · {x.confidence_score}% · 发票 {x.invoice_id?.slice(0,8) || "—"}</option>)}</select>{(suggestions[line.id] || []).map(x => <small key={x.id}>{x.confidence_score}%：{x.match_reason}{x.latest_decision ? `（${x.latest_decision}）` : ""}</small>)}<div className="button-row"><button className="button button-primary button-small" disabled={!!busy || reason.trim().length < 3} onClick={() => void confirm(line)}><CheckCircle2 size={14}/>确认匹配</button><button className="button button-ghost button-small" disabled={!!busy || reason.trim().length < 3 || !selectedPayment[line.id]} onClick={() => void reject(line,selectedPayment[line.id])}>拒绝建议</button><button className="button button-ghost button-small" disabled={!!busy || reason.trim().length < 3} onClick={() => void ignore(line)}><Ban size={14}/>忽略</button></div></div> : line.reconciliation_status === "UNMATCHED" && line.direction === "CREDIT" ? <div className="suggestion-actions"><input placeholder="手工输入 Payment ID" value={manualPaymentByLine[line.id] || ""} onChange={e => setManualPaymentByLine(v => ({...v,[line.id]:e.target.value}))}/><div className="button-row"><button className="button button-primary button-small" disabled={!!busy || reason.trim().length < 3 || !manualPaymentByLine[line.id]?.trim()} onClick={() => void confirm(line,manualPaymentByLine[line.id])}>人工确认匹配</button><button className="button button-ghost button-small" disabled={!!busy || reason.trim().length < 3} onClick={() => void ignore(line)}><Ban size={14}/>忽略</button></div></div> : line.reconciliation_status === "UNMATCHED" ? <button className="button button-ghost button-small" disabled={!!busy || reason.trim().length < 3} onClick={() => void ignore(line)}><Ban size={14}/>忽略</button> : line.matched_payment_id ? <small>支付 {line.matched_payment_id.slice(0,12)}</small> : "—"}</td></tr>)}{visibleLines.length === 0 && <tr><td colSpan={6} className="muted">没有符合当前筛选条件的流水。</td></tr>}</tbody></table></div>
    </section>}
    <p className="muted">重要：匹配建议不会自动入账。人工确认只关联已登记的 BANK_TRANSFER 支付，不会自动创建收款或修改发票金额。现金、USDT、已全额冲正支付及跨组织支付均不能匹配。</p>
  </div>;
}
