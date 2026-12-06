import type {
  GamesResponse,
  MessageResponse,
  CreateUserData,
  SearchBarGameResponse,
  GetGames,
  SimpleMessage,
  LoginData,
  GetUserGames,
  StatusChangeResponse,
  NewPasswordData,
  ChatbotHistoryResponse,
} from '../interfaces/api';
import { AuthUser } from '../interfaces/main';
const API_URL = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000';

function clearClientAuthStorage() {
  if (typeof window === 'undefined') return;

  const hadAuth = Boolean(window.localStorage.getItem('auth_user'));
  window.localStorage.removeItem('auth_user');

  document.cookie.split(';').forEach((cookie) => {
    const name = cookie.split('=')[0].trim();
    if (name) {
      document.cookie = `${name}=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/`;
    }
  });

  if (hadAuth) {
    window.location.replace('/logowanie');
  }
}
async function handleResponse<T>(res: Response): Promise<T> {
  const data = await res.json().catch(() => null);

  if (!res.ok) {
    if (res.status === 401) {
      clearClientAuthStorage();
    }

    const message =
      (data && typeof data === 'object' && 'detail' in data
        ? (data as { detail?: string }).detail
        : null) ?? `Request failed with status ${res.status}`;

    throw Object.assign(new Error(message), { status: res.status });
  }

  return data as T;
}

async function requestWithBody<T>(method: 'POST' | 'PATCH', path: string, body: unknown): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    credentials: 'include',
    cache: 'no-store',
  });

  return handleResponse<T>(res);
}

async function post<T>(path: string, body: unknown): Promise<T> {
  return requestWithBody<T>('POST', path, body);
}

async function patch<T>(path: string, body: unknown): Promise<T> {
  return requestWithBody<T>('PATCH', path, body);
}

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    method: 'GET',
    cache: 'no-store',
    credentials: 'include',
  });

  return handleResponse<T>(res);
}

async function del<T>(path: string): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    method: 'DELETE',
    credentials: 'include',
    cache: 'no-store',
  });

  return handleResponse<T>(res);
}

export const getUserGames = (data: GetUserGames): Promise<GamesResponse> =>
  post<GamesResponse>('/api/get_user_library', data);

export const getGames = (data: GetGames): Promise<GamesResponse> =>
  post<GamesResponse>('/api/get_steam_games', data);

export const sendMessage = (data: unknown): Promise<MessageResponse> =>
  post<MessageResponse>('/api/message', data);

export const createUser = (data: CreateUserData) => post<SimpleMessage>('/api/create_user', data);

export const updatePassword = (data: NewPasswordData) =>
  patch<SimpleMessage>('/api/change_password', data);

export const updateSteamId = (newSteamID: string) =>
  patch<SimpleMessage>('/api/add_steam_id', { steam_id: newSteamID });

export const loadSteamLibrary = (): Promise<SimpleMessage> =>
  post<SimpleMessage>('/api/add_games_from_steam', {});

export const logoutUser = () => del<SimpleMessage>('/api/logout');

export const loginUser = async (data: LoginData): Promise<AuthUser> => {
  await post<SimpleMessage>('/api/login', data);
  return await get<AuthUser>('/api/get_user_info');
};

export const activateAccount = (token: string): Promise<SimpleMessage> =>
  post<SimpleMessage>(`/api/activate_user/${token}`, {});

export const getSearchResults = (filter: string): Promise<SearchBarGameResponse[]> =>
  get<SearchBarGameResponse[]>(`/api/games_search_bar?${new URLSearchParams({ filter })}`);

export const getChatbotHistory = (): Promise<ChatbotHistoryResponse> =>
  get<ChatbotHistoryResponse>(`/api/history`);

export const delChatbotHistory = () => del<{ success: boolean }>('/api/history');

export const loadAtributeListForFilter = async (
  path: string,
  itemName: string,
): Promise<string[]> => {
  const cached = window.localStorage.getItem(itemName);
  if (cached) {
    const parsed = JSON.parse(cached);
    if (Array.isArray(parsed) && parsed.length) return parsed.filter(Boolean);
  }

  const atributesList = await get<string[]>(path);
  window.localStorage.setItem(itemName, JSON.stringify(atributesList));

  return atributesList;
};

export const toggleGameStatus = (
  app_id: number,
  statusToToggle: 'wishlist' | 'library' | 'hidden',
) => {
  const apiMap = {
    wishlist: '/api/toggle_wishlist_game',
    hidden: '/api/toggle_hide_game',
    library: '/api/toggle_library_game',
  };

  return post<StatusChangeResponse>(apiMap[statusToToggle], app_id);
};
