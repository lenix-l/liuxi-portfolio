export interface Result<T> {
  code: number;
  message: string;
  data: T;
}

export interface LoginResponse {
  token: string;
  userId: number;
  username: string;
  nickname: string;
  permissions: string[];
  menus: string[];
}

export type TicketAction = "ACCEPT" | "SUBMIT" | "APPROVE" | "REJECT" | "TRANSFER";

export interface Ticket {
  id: number;
  ticketNo: string;
  title: string;
  content: string;
  category: string;
  priority: string;
  status: string;
  statusDesc: string;
  creatorId: number;
  assigneeId: number | null;
  version: number;
  aiCategory: string | null;
  aiSuggestion: string | null;
  createdAt: string;
  allowedActions: TicketAction[];
}

export interface PageResult<T> {
  total: number;
  page: number;
  size: number;
  records: T[];
}

const TOKEN_KEY = "ops_ticket_token";
const PERM_KEY = "ops_ticket_permissions";

export function saveSession(login: LoginResponse) {
  localStorage.setItem(TOKEN_KEY, login.token);
  localStorage.setItem(PERM_KEY, JSON.stringify(login.permissions));
}

export function clearSession() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(PERM_KEY);
}

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function getPermissions(): string[] {
  try {
    return JSON.parse(localStorage.getItem(PERM_KEY) ?? "[]") as string[];
  } catch {
    return [];
  }
}

export function hasPermission(code: string): boolean {
  return getPermissions().includes(code);
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  const token = getToken();
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  const resp = await fetch(path, { ...options, headers });
  const body = (await resp.json()) as Result<T>;
  if (!resp.ok || body.code !== 0) {
    if (resp.status === 401) {
      clearSession();
    }
    throw new Error(body.message || `请求失败（${resp.status}）`);
  }
  return body.data;
}

export const api = {
  login: (username: string, password: string) =>
    request<LoginResponse>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  listTickets: (status: string, page: number, size: number) =>
    request<PageResult<Ticket>>(
      `/api/tickets?page=${page}&size=${size}${status ? `&status=${status}` : ""}`
    ),
  createTicket: (payload: { title: string; content: string; priority: string }) =>
    request<Ticket>("/api/tickets", { method: "POST", body: JSON.stringify(payload) }),
  claimTicket: (id: number) => request<Ticket>(`/api/tickets/${id}/claim`, { method: "POST" }),
  executeAction: (id: number, action: TicketAction, remark?: string) =>
    request<Ticket>(`/api/tickets/${id}/actions`, {
      method: "POST",
      body: JSON.stringify({ action, remark }),
    }),
};
