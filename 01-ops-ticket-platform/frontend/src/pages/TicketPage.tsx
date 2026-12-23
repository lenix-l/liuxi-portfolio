import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, hasPermission, type Ticket, type TicketAction } from "../api";

const STATUS_OPTIONS = [
  { value: "", label: "全部状态" },
  { value: "PENDING_ACCEPT", label: "待受理" },
  { value: "PROCESSING", label: "处理中" },
  { value: "PENDING_ACCEPTANCE", label: "待验收" },
  { value: "CLOSED", label: "已关闭" },
  { value: "REJECTED", label: "已驳回" },
];

const ACTION_LABELS: Record<TicketAction, string> = {
  ACCEPT: "领取",
  SUBMIT: "提交验收",
  APPROVE: "验收通过",
  REJECT: "驳回",
  TRANSFER: "转派",
};

export default function TicketPage() {
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [priority, setPriority] = useState("MEDIUM");

  const pageSize = 10;

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const data = await api.listTickets(status, page, pageSize);
      setTickets(data.records);
      setTotal(data.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "加载失败");
    } finally {
      setLoading(false);
    }
  }, [status, page]);

  useEffect(() => {
    void load();
  }, [load]);

  async function onCreate(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      await api.createTicket({ title, content, priority });
      setTitle("");
      setContent("");
      setPriority("MEDIUM");
      setPage(1);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "创建失败");
    }
  }

  async function onAction(ticket: Ticket, action: TicketAction) {
    setError("");
    try {
      if (action === "ACCEPT") {
        await api.claimTicket(ticket.id);
      } else {
        const remark = action === "SUBMIT" ? "已处理完成，提交验收" : undefined;
        await api.executeAction(ticket.id, action, remark);
      }
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "操作失败");
      await load();
    }
  }

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="page">
      <header className="topbar">
        <strong>工单列表</strong>
        <div className="filters">
          <select
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setPage(1);
            }}
          >
            {STATUS_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
          <button className="ghost" onClick={() => void load()}>
            刷新
          </button>
        </div>
      </header>

      {error && <div className="error">{error}</div>}

      {hasPermission("ticket:create") && (
        <form className="card create-form" onSubmit={onCreate}>
          <h3>新建工单</h3>
          <input placeholder="标题，例如：机房核心交换机无法上网" value={title} onChange={(e) => setTitle(e.target.value)} />
          <textarea
            rows={3}
            placeholder="描述现象、影响范围与复现步骤"
            value={content}
            onChange={(e) => setContent(e.target.value)}
          />
          <div className="row">
            <select value={priority} onChange={(e) => setPriority(e.target.value)}>
              <option value="LOW">低</option>
              <option value="MEDIUM">中</option>
              <option value="HIGH">高</option>
              <option value="URGENT">紧急</option>
            </select>
            <button type="submit">提交工单</button>
          </div>
        </form>
      )}

      <div className="card">
        {loading && <p className="muted">加载中…</p>}
        {!loading && tickets.length === 0 && <p className="muted">暂无工单</p>}
        <ul className="ticket-list">
          {tickets.map((t) => (
            <li key={t.id} className="ticket-item">
              <div className="ticket-main">
                <div className="ticket-title">
                  <span className="ticket-no">{t.ticketNo}</span>
                  {t.title}
                  <span className={`badge status-${t.status.toLowerCase()}`}>{t.statusDesc}</span>
                </div>
                <div className="muted small">
                  分类：{t.category} · 优先级：{t.priority}
                  {t.aiSuggestion ? ` · AI 建议：${t.aiSuggestion}` : ""}
                </div>
              </div>
              <div className="actions">
                {t.allowedActions
                  .filter((a) => {
                    if (a === "ACCEPT") return hasPermission("ticket:claim");
                    return hasPermission("ticket:handle");
                  })
                  .map((a) => (
                    <button key={a} onClick={() => void onAction(t, a)}>
                      {ACTION_LABELS[a]}
                    </button>
                  ))}
              </div>
            </li>
          ))}
        </ul>
        <div className="pager">
          <button className="ghost" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
            上一页
          </button>
          <span className="muted">
            第 {page} / {totalPages} 页，共 {total} 条
          </span>
          <button className="ghost" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>
            下一页
          </button>
        </div>
      </div>
    </div>
  );
}
