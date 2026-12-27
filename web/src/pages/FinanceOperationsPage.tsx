import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Banknote, ReceiptText, RefreshCw, RotateCcw, Scale, Wallet } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../lib/api";

type Organization={id:string;name:string;org_type:string};
type Invoice={id:string;invoice_type:string;organization_id?:string|null;room_id?:string|null;person_id?:string|null;period?:string|null;description?:string|null;amount_usd:number;paid_amount_usd:number;status:string;due_date?:string|null};
type Payment={id:string;invoice_id:string;amount_usd:number;method:string;usdt_tx_hash?:string|null;bank_reference?:string|null;received_by?:string|null;note?:string|null;paid_at:string};
type Reversal={id:string;payment_id:string;invoice_id:string;amount_usd:number;reason:string;actor_id:string;created_at:string};
type Adjustment={id:string;invoice_id:string;adjustment_type:string;amount_usd:number;previous_amount_usd:number;new_amount_usd:number;reason:string;actor_id:string;created_at:string};
function errorMessage(error:unknown){return error instanceof Error?error.message:"操作失败，请检查服务状态";}
const statusLabels:Record<string,string>={unpaid:"未支付",partially_paid:"部分支付",paid:"已结清",void:"已作废"};
const typeLabels:Record<string,string>={rent:"租金",water:"水费",electricity:"电费",broadband:"宽带",headcount:"人数计费",other:"其他"};
const methodLabels:Record<string,string>={cash:"现金",usdt:"USDT",bank_transfer:"银行转账"};

export function FinanceOperationsPage(){
  const {session}=useAuth();
  const token=session?.kind==="tenant"?session.token:"";
  const canManage=session?.kind==="tenant"&&["TENANT_OWNER","TENANT_ADMIN"].includes(session.role);
  const [organizations,setOrganizations]=useState<Organization[]>([]);
  const [invoices,setInvoices]=useState<Invoice[]>([]);
  const [payments,setPayments]=useState<Payment[]>([]);
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState("");
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const [statusFilter,setStatusFilter]=useState("all");
  const [typeFilter,setTypeFilter]=useState("all");
  const [paymentInvoiceId,setPaymentInvoiceId]=useState("");
  const [adjustmentInvoiceId,setAdjustmentInvoiceId]=useState("");
  const [selectedPaymentId,setSelectedPaymentId]=useState("");
  const [paymentAmount,setPaymentAmount]=useState("");
  const [paymentMethod,setPaymentMethod]=useState("cash");
  const [usdtHash,setUsdtHash]=useState("");
  const [bankReference,setBankReference]=useState("");
  const [receivedBy,setReceivedBy]=useState("");
  const [paymentNote,setPaymentNote]=useState("");
  const [reverseAmount,setReverseAmount]=useState("");
  const [reverseReason,setReverseReason]=useState("");
  const [adjustmentType,setAdjustmentType]=useState("CREDIT");
  const [adjustmentAmount,setAdjustmentAmount]=useState("");
  const [adjustmentReason,setAdjustmentReason]=useState("");
  const [headcountOrg,setHeadcountOrg]=useState("");
  const [headcountPeriod,setHeadcountPeriod]=useState(()=>new Date().toISOString().slice(0,7));
  const [headcountDue,setHeadcountDue]=useState("");
  const [reversals,setReversals]=useState<Reversal[]>([]);
  const [adjustments,setAdjustments]=useState<Adjustment[]>([]);

  const invoiceById=useMemo(()=>Object.fromEntries(invoices.map(x=>[x.id,x])),[invoices]);
  const selectedPaymentInvoice=invoiceById[paymentInvoiceId] as Invoice|undefined;
  const selectedAdjustmentInvoice=invoiceById[adjustmentInvoiceId] as Invoice|undefined;
  const selectedPayment=payments.find(x=>x.id===selectedPaymentId);
  const filteredInvoices=useMemo(()=>invoices.filter(x=>(statusFilter==="all"||x.status.toLowerCase()===statusFilter)&&(typeFilter==="all"||x.invoice_type.toLowerCase()===typeFilter)),[invoices,statusFilter,typeFilter]);
  const unpaidInvoices=useMemo(()=>invoices.filter(x=>["unpaid","partially_paid"].includes(x.status.toLowerCase())&&Number(x.amount_usd)>Number(x.paid_amount_usd)),[invoices]);
  const eligibleHeadcountOrgs=organizations.filter(x=>["company","dormitory"].includes(x.org_type.toLowerCase()));

  const loadData=useCallback(async()=>{
    if(!token)return;
    const [orgs,bills,paid]=await Promise.all([
      apiRequest<Organization[]>("/organizations",token),
      apiRequest<Invoice[]>("/invoices",token),
      apiRequest<Payment[]>("/payments",token),
    ]);
    setOrganizations(orgs);setInvoices(bills);setPayments(paid);
    setPaymentInvoiceId(current=>bills.some(x=>x.id===current&&["unpaid","partially_paid"].includes(x.status.toLowerCase()))?current:bills.find(x=>["unpaid","partially_paid"].includes(x.status.toLowerCase()))?.id||"");
    setAdjustmentInvoiceId(current=>bills.some(x=>x.id===current&&x.invoice_type.toLowerCase()!=="broadband")?current:bills.find(x=>x.invoice_type.toLowerCase()!=="broadband"&&x.status.toLowerCase()!=="void")?.id||"");
    setHeadcountOrg(current=>orgs.some(x=>x.id===current)?current:orgs.find(x=>["company","dormitory"].includes(x.org_type.toLowerCase()))?.id||"");
  },[token]);

  useEffect(()=>{let active=true;loadData().catch(e=>{if(active)setError(errorMessage(e));}).finally(()=>{if(active)setLoading(false);});return()=>{active=false;};},[loadData]);

  async function refreshAfter(success:string){
    await loadData();setNotice(success);
  }

  function submitPayment(event:FormEvent){
    event.preventDefault();
    const amount=Number(paymentAmount);
    const selectedInvoice=selectedPaymentInvoice;
    const balance=selectedInvoice?Number(selectedInvoice.amount_usd)-Number(selectedInvoice.paid_amount_usd):0;
    const selectedInvoice=selectedPaymentInvoice;
    const balance=selectedInvoice?Number(selectedInvoice.amount_usd)-Number(selectedInvoice.paid_amount_usd):0;
    if(!selectedInvoice||!Number.isFinite(amount)||amount<=0||amount>balance){setError("支付金额必须大于 0 且不能超过账单未付余额。");return;}
    if(paymentMethod==="usdt"&&!usdtHash.trim()){setError("USDT 支付必须填写链上交易哈希。");return;}
    if(paymentMethod==="bank_transfer"&&!bankReference.trim()){setError("银行转账必须填写银行流水参考号。");return;}
    setBusy("payment");setError("");setNotice("");
    apiRequest("/payments",token,{method:"POST",body:JSON.stringify({
      invoice_id:selectedInvoice.id,amount_usd:amount,method:paymentMethod,
      usdt_tx_hash:paymentMethod==="usdt"?usdtHash.trim():null,
      bank_reference:paymentMethod==="bank_transfer"?bankReference.trim():null,
      received_by:receivedBy.trim()||null,note:paymentNote.trim()||null,
    })}).then(()=>refreshAfter("支付已登记，账单余额和状态已刷新。"))
      .then(()=>{setPaymentAmount("");setUsdtHash("");setBankReference("");setPaymentNote("");})
      .catch(e=>setError(errorMessage(e))).finally(()=>setBusy(""));
  }

  function submitReversal(event:FormEvent){
    event.preventDefault();
    const amount=Number(reverseAmount);
    if(!selectedPayment||!Number.isFinite(amount)||amount<=0||reverseReason.trim().length<3){setError("请选择支付记录，冲正金额必须大于 0，原因至少 3 个字符。");return;}
    setBusy("reversal");setError("");setNotice("");
    apiRequest<Reversal>(`/payments/${selectedPayment.id}/reversals`,token,{method:"POST",body:JSON.stringify({amount_usd:amount,reason:reverseReason.trim()})})
      .then(async result=>{setReversals(v=>[...v,result]);await refreshAfter("支付冲正已登记，原支付记录保留且账单余额已重算。");setReverseAmount("");setReverseReason("");})
      .catch(e=>setError(errorMessage(e))).finally(()=>setBusy(""));
  }

  function submitAdjustment(event:FormEvent){
    event.preventDefault();
    const amount=Number(adjustmentAmount);
    const selectedInvoice=selectedAdjustmentInvoice;
    if(!selectedInvoice||!Number.isFinite(amount)||amount<=0||adjustmentReason.trim().length<3){setError("请选择账单，调整金额必须大于 0，原因至少 3 个字符。");return;}
    if(selectedInvoice.invoice_type.toLowerCase()==="broadband"){setError("宽带账单暂不支持人工调整。");return;}
    setBusy("adjustment");setError("");setNotice("");
    apiRequest<Adjustment>(`/invoices/${selectedInvoice.id}/adjustments`,token,{method:"POST",body:JSON.stringify({adjustment_type:adjustmentType,amount_usd:amount,reason:adjustmentReason.trim()})})
      .then(async result=>{setAdjustments(v=>[...v,result]);await refreshAfter("账单调整已登记，调整前后金额及原因已留痕。");setAdjustmentAmount("");setAdjustmentReason("");})
      .catch(e=>setError(errorMessage(e))).finally(()=>setBusy(""));
  }

  async function generateHeadcount(event:FormEvent){
    event.preventDefault();
    if(!headcountOrg||!/^\d{4}-\d{2}$/.test(headcountPeriod)){setError("请选择公司/宿舍组织并填写 YYYY-MM 账期。");return;}
    setBusy("headcount");setError("");setNotice("");
    try{await apiRequest("/headcount-billing",token,{method:"POST",body:JSON.stringify({organization_id:headcountOrg,period:headcountPeriod,due_date:headcountDue||null})});await refreshAfter("按人数账单已生成。");}
    catch(e){setError(errorMessage(e));}
    finally{setBusy("");}
  }

  async function loadReversals(paymentId:string){
    setSelectedPaymentId(paymentId);setReversals([]);setBusy("history");
    try{const rows=await apiRequest<Reversal[]>(`/payments/${paymentId}/reversals`,token);setReversals(rows);}
    catch(e){setError(errorMessage(e));}
    finally{setBusy("");}
  }
  async function loadAdjustments(invoiceId:string){
    setAdjustmentInvoiceId(invoiceId);setAdjustments([]);setBusy("history");
    try{const rows=await apiRequest<Adjustment[]>(`/invoices/${invoiceId}/adjustments`,token);setAdjustments(rows);}
    catch(e){setError(errorMessage(e));}
    finally{setBusy("");}
  }

  return <div className="page-stack finance-operations-page">
    <div className="page-heading"><div><span className="eyebrow">FINANCE OPERATIONS</span><h1>财务收款与账单管理</h1><p>统一查看账单、登记收款、处理支付冲正和审计调整。</p></div><button className="button button-ghost" disabled={!!busy||loading} onClick={()=>{setLoading(true);loadData().catch(e=>setError(errorMessage(e))).finally(()=>setLoading(false));}}><RefreshCw size={15}/>刷新</button></div>
    {error&&<div className="alert alert-error" role="alert">{error}</div>}
    {notice&&<div className="alert alert-success" role="status">{notice}</div>}
    <div className="stat-grid">
      <div className="stat-card"><ReceiptText size={18}/><span>账单数量</span><strong>{invoices.length}</strong></div>
      <div className="stat-card"><Wallet size={18}/><span>待收余额（USD）</span><strong>{invoices.reduce((n,x)=>n+Math.max(0,Number(x.amount_usd)-Number(x.paid_amount_usd)),0).toFixed(2)}</strong></div>
      <div className="stat-card"><Banknote size={18}/><span>支付笔数</span><strong>{payments.length}</strong></div>
    </div>
    {canManage&&<div className="finance-forms-grid">
      <section className="panel"><div className="panel-heading"><h2><Wallet size={18}/>登记账单收款</h2></div><form className="finance-form" onSubmit={submitPayment}>
        <label>待收账单<select value={paymentInvoiceId} onChange={e=>{setPaymentInvoiceId(e.target.value);const inv=invoiceById[e.target.value];setPaymentAmount(inv?String(Math.max(0,Number(inv.amount_usd)-Number(inv.paid_amount_usd)).toFixed(2)):"");}} required><option value="">选择未结清账单</option>{unpaidInvoices.map(x=><option key={x.id} value={x.id}>{x.id.slice(0,12)} · {typeLabels[x.invoice_type.toLowerCase()]||x.invoice_type} · 余额 ${(Number(x.amount_usd)-Number(x.paid_amount_usd)).toFixed(2)}</option>)}</select></label>
        {selectedPaymentInvoice&&<small>账单总额 ${Number(selectedPaymentInvoice.amount_usd).toFixed(2)} · 已付 ${Number(selectedPaymentInvoice.paid_amount_usd).toFixed(2)} · 待收 ${(Number(selectedPaymentInvoice.amount_usd)-Number(selectedPaymentInvoice.paid_amount_usd)).toFixed(2)}</small>}
        <label>支付金额（USD）<input type="number" min="0.01" step="0.01" value={paymentAmount} onChange={e=>setPaymentAmount(e.target.value)} required/></label>
        <label>支付方式<select value={paymentMethod} onChange={e=>setPaymentMethod(e.target.value)}><option value="cash">现金</option><option value="bank_transfer">银行转账</option><option value="usdt">USDT</option></select></label>
        {paymentMethod==="bank_transfer"&&<label>银行流水参考号<input value={bankReference} onChange={e=>setBankReference(e.target.value)} maxLength={160} required/></label>}
        {paymentMethod==="usdt"&&<label>USDT 链上交易哈希<input value={usdtHash} onChange={e=>setUsdtHash(e.target.value)} required/></label>}
        <label>收款人<input value={receivedBy} onChange={e=>setReceivedBy(e.target.value)} maxLength={100}/></label>
        <label>备注<input value={paymentNote} onChange={e=>setPaymentNote(e.target.value)} maxLength={500}/></label>
        <button className="button button-primary" type="submit" disabled={!!busy||!paymentInvoiceId}>{busy==="payment"?"登记中…":"登记收款"}</button>
      </form></section>
      <section className="panel"><div className="panel-heading"><h2><Scale size={18}/>账单金额调整</h2></div><form className="finance-form" onSubmit={submitAdjustment}>
        <label>账单<select value={adjustmentInvoiceId} onChange={e=>setAdjustmentInvoiceId(e.target.value)} required><option value="">选择账单</option>{invoices.filter(x=>x.invoice_type.toLowerCase()!=="broadband"&&x.status.toLowerCase()!=="void").map(x=><option key={x.id} value={x.id}>{x.id.slice(0,12)} · {typeLabels[x.invoice_type.toLowerCase()]||x.invoice_type}</option>)}</select></label>
        <label>调整类型<select value={adjustmentType} onChange={e=>setAdjustmentType(e.target.value)}><option value="CREDIT">减免（CREDIT）</option><option value="DEBIT">补收（DEBIT）</option></select></label>
        <label>调整金额（USD）<input type="number" min="0.01" step="0.01" value={adjustmentAmount} onChange={e=>setAdjustmentAmount(e.target.value)} required/></label>
        <label>调整原因<input value={adjustmentReason} onChange={e=>setAdjustmentReason(e.target.value)} minLength={3} maxLength={500} required/></label>
        <button className="button button-primary" type="submit" disabled={!!busy||!adjustmentInvoiceId||selectedAdjustmentInvoice?.invoice_type.toLowerCase()==="broadband"}>提交审计调整</button>
        <small>宽带账单暂不支持人工调整；减免金额不能使账单低于已入账金额。</small>
      </form></section>
      <section className="panel"><div className="panel-heading"><h2><RotateCcw size={18}/>支付冲正/退款</h2></div><form className="finance-form" onSubmit={submitReversal}>
        <label>支付记录<select value={selectedPaymentId} onChange={e=>setSelectedPaymentId(e.target.value)} required><option value="">选择支付记录</option>{payments.filter(x=>invoiceById[x.invoice_id]?.invoice_type.toLowerCase()!=="broadband").map(x=><option key={x.id} value={x.id}>{x.id.slice(0,12)} · ${Number(x.amount_usd).toFixed(2)} · {methodLabels[x.method.toLowerCase()]||x.method}</option>)}</select></label>
        <label>冲正金额（USD）<input type="number" min="0.01" step="0.01" value={reverseAmount} onChange={e=>setReverseAmount(e.target.value)} required/></label>
        <label>冲正原因<input value={reverseReason} onChange={e=>setReverseReason(e.target.value)} minLength={3} maxLength={500} required/></label>
        <button className="button button-primary" type="submit" disabled={!!busy||!selectedPaymentId}>登记冲正</button>
        <small>原支付记录不会被删除或修改；宽带退款暂不开放，避免服务权益未同步冲回。</small>
      </form></section>
      <section className="panel"><div className="panel-heading"><h2><ReceiptText size={18}/>公司/宿舍人数账单</h2></div><form className="finance-form" onSubmit={generateHeadcount}>
        <label>组织<select value={headcountOrg} onChange={e=>setHeadcountOrg(e.target.value)} required><option value="">选择公司/宿舍</option>{eligibleHeadcountOrgs.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
        <label>账期<input type="month" value={headcountPeriod} onChange={e=>setHeadcountPeriod(e.target.value)} required/></label>
        <label>到期日<input type="date" value={headcountDue} onChange={e=>setHeadcountDue(e.target.value)}/></label>
        <button className="button button-primary" type="submit" disabled={!!busy||!headcountOrg}>生成按人数账单</button>
      </form></section>
    </div>}
    <section className="panel"><div className="panel-heading"><h2><ReceiptText size={18}/>账单列表</h2><span className="muted">{filteredInvoices.length} 条</span></div>
      <div className="finance-filters"><label>状态<select value={statusFilter} onChange={e=>setStatusFilter(e.target.value)}><option value="all">全部</option><option value="unpaid">未支付</option><option value="partially_paid">部分支付</option><option value="paid">已结清</option><option value="void">已作废</option></select></label><label>类型<select value={typeFilter} onChange={e=>setTypeFilter(e.target.value)}><option value="all">全部类型</option>{Object.entries(typeLabels).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label></div>
      {loading?<div className="loading">正在加载账单…</div>:<div className="table-scroll"><table className="finance-table"><thead><tr><th>账单</th><th>类型/说明</th><th>账期</th><th>金额</th><th>已支付</th><th>待收</th><th>状态</th><th>到期日</th><th>审计</th></tr></thead><tbody>{filteredInvoices.map(x=><tr key={x.id}><td>{x.id.slice(0,12)}</td><td>{typeLabels[x.invoice_type.toLowerCase()]||x.invoice_type}<small>{x.description||"—"}</small></td><td>{x.period||"—"}</td><td>{Number(x.amount_usd).toFixed(2)}</td><td>{Number(x.paid_amount_usd).toFixed(2)}</td><td>{Math.max(0,Number(x.amount_usd)-Number(x.paid_amount_usd)).toFixed(2)}</td><td>{statusLabels[x.status.toLowerCase()]||x.status}</td><td>{x.due_date||"—"}</td><td><button className="button button-ghost button-small" disabled={!!busy} onClick={()=>void loadAdjustments(x.id)}>调整历史</button></td></tr>)}{filteredInvoices.length===0&&<tr><td colSpan={9} className="empty-cell">暂无账单记录。</td></tr>}</tbody></table></div>}
      {adjustments.length>0&&<div className="finance-history"><strong>账单调整记录</strong>{adjustments.map(x=><div key={x.id}>{x.adjustment_type} · ${Number(x.amount_usd).toFixed(2)} · ${Number(x.previous_amount_usd).toFixed(2)} → ${Number(x.new_amount_usd).toFixed(2)} · {x.reason}</div>)}</div>}
    </section>
    <section className="panel"><div className="panel-heading"><h2><Banknote size={18}/>支付记录</h2><span className="muted">{payments.length} 笔</span></div><div className="table-scroll"><table className="finance-table"><thead><tr><th>支付</th><th>账单</th><th>方式</th><th>金额</th><th>参考号/交易哈希</th><th>收款时间</th><th>冲正历史</th></tr></thead><tbody>{payments.map(x=><tr key={x.id}><td>{x.id.slice(0,12)}</td><td>{x.invoice_id.slice(0,12)}</td><td>{methodLabels[x.method.toLowerCase()]||x.method}</td><td>{Number(x.amount_usd).toFixed(2)}</td><td>{x.bank_reference||x.usdt_tx_hash||"—"}</td><td>{new Date(x.paid_at).toLocaleString()}</td><td><button className="button button-ghost button-small" disabled={!!busy} onClick={()=>void loadReversals(x.id)}>查看冲正</button></td></tr>)}{payments.length===0&&<tr><td colSpan={7} className="empty-cell">暂无支付记录。</td></tr>}</tbody></table></div>
      {reversals.length>0&&<div className="finance-history"><strong>支付冲正记录</strong>{reversals.map(x=><div key={x.id}>${Number(x.amount_usd).toFixed(2)} · {x.reason} · {new Date(x.created_at).toLocaleString()}</div>)}</div>}
    </section>
    {!canManage&&<div className="notice">当前账号可查看授权范围内的账单与支付记录；收款、冲正、账单调整和人数计费操作需要租户管理员权限。</div>}
  </div>;
}
